"""Agent 5: Predictive Intelligence — Empirical Survival Baselines, Safety Nets, Escalation Alerts, and Bottlenecks."""

from __future__ import annotations

import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.audit import log_ai_audit
from app.core.llm import get_llm_client
from app.core.redact import redact_text
from app.core.tracing import observe_agent, record_local_span, trace_span
from app.db.models import (
    Alert,
    BottleneckReport,
    CategoryMaster,
    Department,
    GrievanceHistory,
    Incident,
    RiskAssessment,
    Ticket,
    TicketTimeline,
)
from app.services.events import publish_event

_OPEN_EXCLUDE_STATUSES = frozenset({"CLOSED", "CLOSED_AUTO", "RESOLVED"})
_RESOLVED_HIST = frozenset({"resolved", "closed"})


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(float(sorted_vals[0]), 2)
    idx = (len(sorted_vals) - 1) * pct
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return round(float(sorted_vals[lo]), 2)
    frac = idx - lo
    return round(float(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac), 2)


def _winsorize_p99(vals: list[float]) -> list[float]:
    if len(vals) < 10:
        return sorted(vals)
    s = sorted(vals)
    cap = _percentile(s, 0.99)
    return sorted(min(v, cap) for v in s)


def compute_duration_baselines(db: Session) -> dict[str, Any]:
    """Compute deterministic empirical duration baselines (P50, P75, P90, breach_rate) with back-off."""
    masters = {m.category_id: m for m in db.query(CategoryMaster).all()}
    hist_rows = db.query(GrievanceHistory).all()
    live_resolved = db.query(Ticket).filter(Ticket.resolved_at.isnot(None)).all()

    by_cat: dict[str, list[tuple[float, int]]] = {}
    by_dept: dict[str, list[tuple[float, int]]] = {}
    global_samples: list[tuple[float, int]] = []

    for r in hist_rows:
        if (r.status or "").strip().lower() not in _RESOLVED_HIST:
            continue
        if r.resolution_days is None or r.resolution_days < 0:
            continue
        dur = float(r.resolution_days)
        sla = max(1, int(r.sla_days or 5))
        sample = (dur, sla)
        by_cat.setdefault(r.category_id, []).append(sample)
        by_dept.setdefault(r.department_id, []).append(sample)
        global_samples.append(sample)

    for t in live_resolved:
        if t.resolved_at and t.created_at:
            c = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            res = t.resolved_at if t.resolved_at.tzinfo else t.resolved_at.replace(tzinfo=timezone.utc)
            dur = max(0.0, (res - c).total_seconds() / 86400.0)
            sla = max(1, int(t.sla_days or 5))
            sample = (dur, sla)
            by_cat.setdefault(t.category_id, []).append(sample)
            by_dept.setdefault(t.department_id, []).append(sample)
            global_samples.append(sample)

    global_durs = _winsorize_p99([s[0] for s in global_samples]) if global_samples else []
    global_breach = (
        round(sum(1 for d, s in global_samples if d > s) / len(global_samples), 4)
        if global_samples
        else 0.0
    )

    baselines_list: list[dict[str, Any]] = []
    cat_lookup: dict[str, dict[str, Any]] = {}
    dept_lookup: dict[str, dict[str, Any]] = {}

    for did, samples in by_dept.items():
        durs = _winsorize_p99([s[0] for s in samples])
        br = round(sum(1 for d, s in samples if d > s) / len(samples), 4)
        dept_lookup[did] = {
            "n": len(samples),
            "durations": durs,
            "breach_rate": br,
            "p50": _percentile(durs, 0.50),
            "p75": _percentile(durs, 0.75),
            "p90": _percentile(durs, 0.90),
        }

    for cid, m in sorted(masters.items()):
        samples = by_cat.get(cid, [])
        low_data = False
        eff_samples = samples
        level_used = "category"
        if len(samples) < 8:
            low_data = True
            dept_samples = by_dept.get(m.responsible_department_id, [])
            if len(dept_samples) >= 8:
                eff_samples = dept_samples
                level_used = "department"
            else:
                eff_samples = global_samples
                level_used = "global"

        durs = _winsorize_p99([s[0] for s in eff_samples])
        p50 = _percentile(durs, 0.50)
        p75 = _percentile(durs, 0.75)
        p90 = _percentile(durs, 0.90)
        br = round(sum(1 for d, s in eff_samples if d > s) / len(eff_samples), 4) if eff_samples else global_breach

        entry = {
            "category_id": cid,
            "category": m.category,
            "subcategory": m.subcategory,
            "department": m.responsible_department,
            "department_id": m.responsible_department_id,
            "sample_size_n": len(samples),
            "effective_n": len(eff_samples),
            "level_used": level_used,
            "low_data": low_data,
            "p50_days": p50,
            "p75_days": p75,
            "p90_days": p90,
            "breach_rate": br,
            "sla_days": m.sla_days,
            "durations": durs,
        }
        cat_lookup[cid] = entry
        baselines_list.append({k: v for k, v in entry.items() if k != "durations"})

    return {
        "baselines": baselines_list,
        "by_category": cat_lookup,
        "by_department": dept_lookup,
        "global": {
            "n": len(global_samples),
            "durations": global_durs,
            "breach_rate": global_breach,
            "p50": _percentile(global_durs, 0.50),
            "p75": _percentile(global_durs, 0.75),
            "p90": _percentile(global_durs, 0.90),
        },
    }


def _has_weekend_ahead(now: datetime, deadline: datetime) -> bool:
    if deadline <= now:
        return False
    cur = now
    for _ in range(min(7, max(1, (deadline - now).days + 1))):
        if cur.weekday() in (5, 6):
            return True
        cur += timedelta(days=1)
    return False


@observe_agent(name="predictive_assess_ticket", as_type="evaluator")
def assess_ticket_risk(
    db: Session,
    ticket: Ticket,
    *,
    baselines: dict[str, Any] | None = None,
    now: datetime | None = None,
    persist: bool = True,
    create_alerts: bool = True,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Compute empirical survival risk, transparent odds multipliers, safety nets, and pre-breach alerts."""
    t0 = time.perf_counter()
    cur_now = now or datetime.now(timezone.utc)
    if cur_now.tzinfo is None:
        cur_now = cur_now.replace(tzinfo=timezone.utc)

    created = ticket.created_at if ticket.created_at.tzinfo else ticket.created_at.replace(tzinfo=timezone.utc)
    deadline = ticket.sla_deadline if ticket.sla_deadline.tzinfo else ticket.sla_deadline.replace(tzinfo=timezone.utc)
    sla_days = max(1, int(ticket.sla_days or 5))
    age_days = max(0.0, (cur_now - created).total_seconds() / 86400.0)
    pct_elapsed = age_days / float(sla_days)

    base_bundle = baselines or compute_duration_baselines(db)
    cat_entry = base_bundle["by_category"].get(ticket.category_id)
    if cat_entry is None:
        cat_entry = {
            **base_bundle["global"],
            "sample_size_n": 0,
            "effective_n": base_bundle["global"]["n"],
            "level_used": "global",
            "low_data": True,
            "p50_days": base_bundle["global"]["p50"],
            "p90_days": base_bundle["global"]["p90"],
        }

    durs: list[float] = list(cat_entry.get("durations") or base_bundle["global"]["durations"])
    low_data = bool(cat_entry.get("low_data", False)) or len(durs) == 0
    has_empirical_history = base_bundle["global"]["n"] > 0 and len(durs) > 0
    p_parent = float(base_bundle["global"]["breach_rate"] or 0.0)

    # Empirical survival: P(duration > S | duration > t) when real history exists
    survived_t = [d for d in durs if d > age_days]
    n_t = len(survived_t)
    exceeded_sla = sum(1 for d in survived_t if d > sla_days)
    if has_empirical_history:
        p_base = (exceeded_sla / n_t) if n_t > 0 else float(cat_entry.get("breach_rate") or p_parent)
        p_base = round(max(0.02, min(0.96, p_base)), 4)
        # Empirical Bayes smoothing (m = 5)
        m_prior = 5.0
        p_smooth = round(max(0.02, min(0.96, (exceeded_sla + m_prior * p_parent) / (n_t + m_prior))), 4)
    else:
        # No resolved historical cases in DB yet: derive honest baseline strictly from real elapsed SLA ratio
        p_base = round(max(0.02, min(0.92, pct_elapsed * 0.65)), 4)
        p_smooth = p_base

    # Transparent deterministic odds multipliers
    multipliers: list[dict[str, Any]] = []
    combined_mult = 1.0

    if not ticket.assignee_id and age_days >= 0.5:
        multipliers.append({"signal": "unassigned_delay", "factor": 1.4, "reason": "No duty assignee after 12h+"})
        combined_mult *= 1.4

    latest_evt = (
        db.query(TicketTimeline)
        .filter(TicketTimeline.ticket_id == ticket.ticket_id)
        .order_by(TicketTimeline.created_at.desc())
        .first()
    )
    if latest_evt and latest_evt.created_at:
        evt_dt = latest_evt.created_at if latest_evt.created_at.tzinfo else latest_evt.created_at.replace(tzinfo=timezone.utc)
        stagnant_h = (cur_now - evt_dt).total_seconds() / 3600.0
        if stagnant_h >= 24.0:
            multipliers.append({"signal": "stagnation_24h", "factor": 1.3, "reason": f"No timeline update for {int(stagnant_h)}h"})
            combined_mult *= 1.3

    dept_open = (
        db.query(Ticket)
        .filter(Ticket.department_id == ticket.department_id, Ticket.status.notin_(tuple(_OPEN_EXCLUDE_STATUSES)))
        .count()
    )
    if dept_open >= 6:
        multipliers.append({"signal": "department_backlog", "factor": 1.2, "reason": f"Department open backlog={dept_open}"})
        combined_mult *= 1.2

    if ticket.was_disputed or (ticket.reopen_count or 0) > 0:
        multipliers.append({"signal": "disputed_reopened", "factor": 1.3, "reason": f"Reopened/disputed (count={ticket.reopen_count or 0})"})
        combined_mult *= 1.3

    if ticket.status == "PENDING_CITIZEN":
        multipliers.append({"signal": "clock_paused_citizen", "factor": 0.8, "reason": "SLA clock paused awaiting citizen info"})
        combined_mult *= 0.8
    elif ticket.status == "IN_PROGRESS":
        multipliers.append({"signal": "active_work_in_progress", "factor": 0.85, "reason": "Department work order actively in progress"})
        combined_mult *= 0.85

    if _has_weekend_ahead(cur_now, deadline):
        multipliers.append({"signal": "weekend_ahead", "factor": 1.15, "reason": "Weekend falls inside remaining SLA window"})
        combined_mult *= 1.15

    combined_mult = max(0.5, min(3.0, combined_mult))
    odds = p_smooth / max(1e-6, 1.0 - p_smooth)
    odds_adj = odds * combined_mult
    risk = round(max(0.02, min(0.99, odds_adj / (1.0 + odds_adj))), 4)

    # Risk band + safety-net triggers (P-08)
    if risk >= 0.80 or pct_elapsed >= 0.90:
        band = "CRITICAL"
    elif risk >= 0.60 or pct_elapsed >= 0.75:
        band = "HIGH"
    elif risk >= 0.35 or pct_elapsed >= 0.50:
        band = "WATCH"
    else:
        band = "LOW"

    data_conf = round(max(0.20 if not has_empirical_history else 0.25, min(1.0, (n_t / 30.0) * (0.7 if low_data else 1.0))), 4)
    basis_text = (
        (
            f"Risk {int(round(risk * 100))}% ({band}) · based on {n_t} surviving historical cases "
            f"(level={cat_entry.get('level_used')}, p50={cat_entry.get('p50_days')}d, p90={cat_entry.get('p90_days')}d) · "
            f"SLA elapsed {int(round(pct_elapsed * 100))}%."
        )
        if has_empirical_history
        else f"Risk {int(round(risk * 100))}% ({band}) · computed from live SLA elapsed {int(round(pct_elapsed * 100))}% & active ticket signals (0 historical resolved cases yet)."
    )

    # Escalation level determination
    alert_level: str | None = None
    alert_type = "SLA_RISK"
    if cur_now >= deadline or pct_elapsed >= 1.0:
        alert_level = "BREACH"
        alert_type = "BREACH"
    elif pct_elapsed >= 0.90 or band == "CRITICAL":
        alert_level = "L3"
    elif pct_elapsed >= 0.75 or band == "HIGH":
        alert_level = "L2"
    elif pct_elapsed >= 0.50 or band == "WATCH":
        alert_level = "L1" if pct_elapsed >= 0.50 else "L0"

    explanation = (
        f"{basis_text} Multipliers: {', '.join(m['signal'] for m in multipliers) or 'baseline only'}. "
        f"AI-generated estimate, unverified."
    )
    model_used = "predictive-survival-v1"

    resolved_trace = trace_id or ticket.trace_id
    assessment_id = f"RSK-{uuid.uuid4().hex[:10].upper()}"
    created_alert_id: str | None = None

    with trace_span(
        "predictive_assess_ticket",
        as_type="evaluator",
        trace_id=resolved_trace,
        input_data={"ticket_id": ticket.ticket_id, "pct_elapsed": round(pct_elapsed, 3)},
    ):
        if persist:
            db.add(
                RiskAssessment(
                    assessment_id=assessment_id,
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    risk=risk,
                    band=band,
                    p_base=p_base,
                    p_smooth=p_smooth,
                    multipliers_json=multipliers,
                    data_confidence=data_conf,
                    sample_size_n=n_t,
                    low_data=low_data,
                    basis_text=basis_text,
                    explanation=explanation,
                    model=model_used,
                    trace_id=resolved_trace,
                )
            )

            # P-06: Max 1 open alert per (ticket_id, level)
            if create_alerts and alert_level in {"L1", "L2", "L3", "BREACH"}:
                existing_open = (
                    db.query(Alert)
                    .filter(
                        Alert.ticket_id == ticket.ticket_id,
                        Alert.level == alert_level,
                        Alert.state.in_(("OPEN", "ESCALATED")),
                    )
                    .first()
                )
                if existing_open is None:
                    is_restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
                    title = (
                        f"[{alert_level}] Restricted Case SLA Attention ({ticket.ticket_id})"
                        if is_restricted
                        else f"[{alert_level}] {ticket.category} SLA Risk ({int(round(risk * 100))}%)"
                    )
                    msg = (
                        f"Restricted ticket {ticket.ticket_id} requires supervisor/Sensitive Cell attention ({alert_level})."
                        if is_restricted
                        else explanation
                    )
                    al_id = f"ALR-{uuid.uuid4().hex[:10].upper()}"
                    db.add(
                        Alert(
                            alert_id=al_id,
                            ticket_id=ticket.ticket_id,
                            incident_id=ticket.incident_id,
                            alert_type=alert_type,
                            level=alert_level,
                            state="OPEN",
                            title=title,
                            message=redact_text(msg)[0],
                            trace_id=resolved_trace,
                        )
                    )
                    created_alert_id = al_id
                    publish_event(
                        "alert.escalated",
                        ticket_id=ticket.ticket_id,
                        incident_id=ticket.incident_id,
                        department_id=ticket.department_id,
                        actor="AI_SYSTEM",
                        message=title,
                        restricted=is_restricted,
                        payload={"alert_id": al_id, "level": alert_level, "risk": risk, "band": band},
                    )

            db.flush()
            log_ai_audit(
                db,
                agent="predictive",
                model=model_used,
                confidence=data_conf,
                reasoning=explanation,
                action="SLA_RISK_ALERT" if created_alert_id else "PREDICTIVE_RISK_ASSESSMENT",
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                output_ref=created_alert_id or assessment_id,
                trace_id=resolved_trace,
            )
            record_local_span(
                db,
                trace_id=resolved_trace or "",
                name="predictive_assess_ticket",
                agent="predictive",
                model=model_used,
                confidence=data_conf,
                reasoning=f"Risk {int(round(risk * 100))}% ({band}), level={alert_level}",
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )

    return {
        "assessment_id": assessment_id,
        "ticket_id": ticket.ticket_id,
        "incident_id": ticket.incident_id,
        "risk": risk,
        "band": band,
        "p_base": p_base,
        "p_smooth": p_smooth,
        "multipliers": multipliers,
        "data_confidence": data_conf,
        "sample_size_n": n_t,
        "low_data": low_data,
        "basis_text": basis_text,
        "explanation": explanation,
        "alert_level": alert_level,
        "alert_id": created_alert_id,
        "model": model_used,
    }


def detect_recurrence_hotspots(db: Session, *, lookback_days: int = 90) -> list[dict[str, Any]]:
    """Detect RECURRING_WATCH (>=2) and CHRONIC (>=3 or >=2 with reopen) category+location hotspots."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    incidents = db.query(Incident).filter(Incident.status != "MERGED_ALIAS").all()
    grouped: dict[tuple[str, str], list[Incident]] = {}
    for inc in incidents:
        dt = inc.first_reported_at if inc.first_reported_at.tzinfo else inc.first_reported_at.replace(tzinfo=timezone.utc)
        if dt >= cutoff:
            grouped.setdefault((inc.category_id, inc.location_id), []).append(inc)

    flags: list[dict[str, Any]] = []
    for (cat_id, loc_id), inc_list in grouped.items():
        if len(inc_list) < 2:
            continue
        tids = [i.root_ticket_id for i in inc_list if i.root_ticket_id]
        has_reopen = any(
            db.query(Ticket).filter(Ticket.ticket_id.in_(tids), (Ticket.was_disputed.is_(True)) | (Ticket.reopen_count > 0)).count() > 0
        ) if tids else False
        flag = "CHRONIC" if (len(inc_list) >= 3 or has_reopen) else "RECURRING_WATCH"
        if flag == "CHRONIC":
            for i in inc_list:
                i.is_chronic = True
        flags.append(
            {
                "flag_id": f"REC-{cat_id}-{loc_id}",
                "category_id": cat_id,
                "category": inc_list[0].category,
                "location_id": loc_id,
                "location": inc_list[0].location_label,
                "flag": flag,
                "occurrences": len(inc_list),
                "incident_ids": [i.incident_id for i in inc_list],
            }
        )
    db.flush()
    return flags


@observe_agent(name="predictive_run_scan", as_type="agent")
def run_predictive_scan(
    db: Session,
    *,
    now: datetime | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Scan all open tickets, update risk assessments, trigger pre-breach alerts, and detect chronic hotspots."""
    baselines = compute_duration_baselines(db)
    open_tickets = (
        db.query(Ticket)
        .filter(Ticket.status.notin_(tuple(_OPEN_EXCLUDE_STATUSES)))
        .order_by(Ticket.sla_deadline.asc())
        .all()
    )
    risks: list[dict[str, Any]] = []
    alerts_created = 0
    for ticket in open_tickets:
        res = assess_ticket_risk(
            db,
            ticket,
            baselines=baselines,
            now=now,
            persist=True,
            create_alerts=True,
            trace_id=trace_id or ticket.trace_id,
        )
        risks.append(res)
        if res.get("alert_id"):
            alerts_created += 1

    recurrence_flags = detect_recurrence_hotspots(db)
    db.flush()
    return {
        "scanned_count": len(open_tickets),
        "alerts_created": alerts_created,
        "chronic_count": sum(1 for f in recurrence_flags if f["flag"] == "CHRONIC"),
        "recurrence_flags": recurrence_flags,
        "risks": risks,
    }


@observe_agent(name="predictive_bottleneck_insights", as_type="agent")
def generate_bottleneck_insights(db: Session, *, persist: bool = True) -> list[dict[str, Any]]:
    """Compute department/category bottleneck aggregates and synthesize supervisor insights (unverified)."""
    hist = db.query(GrievanceHistory).all()
    live = db.query(Ticket).all()
    dept_names = {d.department_id: d.department_name for d in db.query(Department).all()}

    dept_stats: dict[str, dict[str, Any]] = {}
    for r in hist:
        st = dept_stats.setdefault(
            r.department_id,
            {
                "department_id": r.department_id,
                "department": dept_names.get(r.department_id, r.department_id),
                "total_hist": 0,
                "breaches": 0,
                "active_backlog": 0,
                "disputes": 0,
                "category": r.category,
            },
        )
        st["total_hist"] += 1
        if r.breached:
            st["breaches"] += 1

    for t in live:
        st = dept_stats.setdefault(
            t.department_id,
            {
                "department_id": t.department_id,
                "department": t.department or dept_names.get(t.department_id, t.department_id),
                "total_hist": 0,
                "breaches": 0,
                "active_backlog": 0,
                "disputes": 0,
                "category": t.category,
            },
        )
        st["department"] = t.department or dept_names.get(t.department_id, t.department_id)
        st["category"] = t.category
        if t.status not in _OPEN_EXCLUDE_STATUSES:
            st["active_backlog"] += 1
        if t.was_disputed or (t.reopen_count or 0) > 0:
            st["disputes"] += 1

    aggregates: list[dict[str, Any]] = []
    for did, st in dept_stats.items():
        br = round(st["breaches"] / max(1, st["total_hist"]), 3)
        aggregates.append({**st, "breach_rate": br, "metric_id": f"M-{did}"})
    aggregates.sort(key=lambda x: (x["active_backlog"], x["breach_rate"]), reverse=True)
    top_aggs = aggregates[:5]
    if not top_aggs:
        return []

    def _fallback_insights() -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        for idx, agg in enumerate(top_aggs, start=1):
            dept_label = agg.get("department") or agg["department_id"]
            items.append(
                {
                    "insight_id": f"INS-{idx:03d}",
                    "department": dept_label,
                    "category": agg.get("category"),
                    "title": f"{dept_label}: {round(agg['breach_rate'] * 100, 1)}% historical breach rate",
                    "summary": (
                        f"Metric {agg['metric_id']}: {agg['active_backlog']} active live backlog tickets with "
                        f"{agg['disputes']} disputed/reopened items and {round(agg['breach_rate'] * 100, 1)}% "
                        f"historical SLA breach rate across {agg['total_hist']} cases."
                    ),
                    "recommendation": "Review unassigned queue aging and allocate backup duty officer capacity.",
                    "breach_rate": agg["breach_rate"],
                    "active_backlog": agg["active_backlog"],
                    "verified": False,
                }
            )
        return {"insights": items}

    llm = get_llm_client("predictive")
    res_json, model_used = llm.generate_json(
        "Summarise top operational bottlenecks from computed metrics ONLY. Never blame individuals. "
        'Return JSON: {"insights": [{"department": "...", "category": "...", "title": "...", "summary": "...", "recommendation": "...", "breach_rate": 0.0, "active_backlog": 0}]}',
        f"Metrics: {top_aggs}",
        temperature=0.2,
        fallback_fn=_fallback_insights,
        fallback_model_name="deterministic-stats-v1",
    )
    raw_insights = res_json.get("insights") or _fallback_insights()["insights"]
    insights: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_insights[:5], start=1):
        insights.append(
            {
                "insight_id": item.get("insight_id") or f"INS-{idx:03d}",
                "department": item.get("department"),
                "category": item.get("category"),
                "title": str(item.get("title") or "Operational Bottleneck"),
                "summary": str(item.get("summary") or ""),
                "recommendation": str(item.get("recommendation") or ""),
                "breach_rate": float(item.get("breach_rate", 0.0)),
                "active_backlog": int(item.get("active_backlog", 0)),
                "model": model_used,
                "verified": False,
            }
        )

    if persist and insights:
        db.add(
            BottleneckReport(
                report_id=f"BOT-{uuid.uuid4().hex[:10].upper()}",
                period="LIVE",
                metrics_json={"top_departments": top_aggs},
                insights_json=insights,
                model=model_used,
            )
        )
        db.flush()
    return insights


def run_backtest(db: Session, *, sample_limit: int = 200) -> dict[str, Any]:
    """Replay historical resolved grievances at 75% SLA to measure pre-breach precision & recall."""
    rows = (
        db.query(GrievanceHistory)
        .filter(GrievanceHistory.resolution_days.isnot(None))
        .limit(sample_limit)
        .all()
    )
    baselines = compute_duration_baselines(db)
    tp = fp = fn = tn = 0
    lead_times: list[float] = []

    for r in rows:
        dur = float(r.resolution_days or 0)
        sla = max(1, int(r.sla_days or 5))
        actual_breach = dur > sla
        t_eval = 0.75 * sla
        if dur <= t_eval:
            # Resolved before 75% checkpoint
            predicted_alert = False
        else:
            cat_b = baselines["by_category"].get(r.category_id, baselines["global"])
            durs = cat_b.get("durations") or baselines["global"]["durations"]
            surv = [d for d in durs if d > t_eval]
            p_surv = (sum(1 for d in surv if d > sla) / len(surv)) if surv else float(cat_b.get("breach_rate", 0.3))
            predicted_alert = p_surv >= 0.35 or t_eval >= 0.75 * sla

        if predicted_alert and actual_breach:
            tp += 1
            lead_times.append(round(sla - t_eval, 2))
        elif predicted_alert and not actual_breach:
            fp += 1
        elif not predicted_alert and actual_breach:
            fn += 1
        else:
            tn += 1

    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    f1 = round(2 * precision * recall / max(1e-6, precision + recall), 4)
    return {
        "evaluated_cases": len(rows),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "median_lead_time_days": _percentile(sorted(lead_times), 0.5) if lead_times else 0.0,
        "alerts_per_100_cases": round(100.0 * (tp + fp) / max(1, len(rows)), 2),
    }
