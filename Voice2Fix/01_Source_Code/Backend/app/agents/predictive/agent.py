"""Agent 5: Predictive Intelligence — Empirical Survival Baselines, Safety Nets, Escalation Alerts, and Bottlenecks."""

from __future__ import annotations

import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.predictive.hotspots import classify_episode_sequence
from app.core.mongo_orm import Session, func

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
    TraceSpanRecord,
)
from app.services.events import publish_event

from .stats import (
    compute_sla_prediction,
    estimate_resolution_time,
    get_historical_profiles,
    invalidate_prediction_cache,
    normalize_locality,
    predict_recurrence_cohorts,
    select_compatible_cohort,
)
from .retrieval import retrieve_hybrid_evidence
from .explainer import generate_prediction_explanation
from .evaluation import run_chronological_backtest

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
    profiles: dict[str, Any] | None = None,
    dept_open_counts: dict[str, int] | None = None,
    now: datetime | None = None,
    persist: bool = True,
    create_alerts: bool = True,
    trace_id: str | None = None,
    include_ai_explanation: bool = False,
    actor_role: str = "officer",
    emit_trace: bool = True,
) -> dict[str, Any]:
    """Compute right-censored Kaplan-Meier SLA risk, conditional resolution estimate, contextual signals, and alerts."""
    t0 = time.perf_counter()
    cur_now = now or datetime.now(timezone.utc)
    if cur_now.tzinfo is None:
        cur_now = cur_now.replace(tzinfo=timezone.utc)

    created = ticket.created_at if ticket.created_at.tzinfo else ticket.created_at.replace(tzinfo=timezone.utc)
    deadline = ticket.sla_deadline if ticket.sla_deadline.tzinfo else ticket.sla_deadline.replace(tzinfo=timezone.utc)
    sla_days = max(1, int(ticket.sla_days or 5))
    age_days = max(0.0, (cur_now - created).total_seconds() / 86400.0)
    pct_elapsed = age_days / float(sla_days)

    prof = profiles or get_historical_profiles(db)
    sla_pred = compute_sla_prediction(ticket=ticket, profiles=prof, now=cur_now)
    res_est = estimate_resolution_time(
        category_id=ticket.category_id,
        category=ticket.category,
        department_id=ticket.department_id,
        sla_days=sla_days,
        age_days=age_days,
        created_at=created,
        profiles=prof,
        is_resolved=sla_pred["sla_state"] in {"RESOLVED_WITHIN_SLA", "RESOLVED_AFTER_SLA"},
    )

    n_t = int(sla_pred["effective_sample_size"] or 0)
    low_data = sla_pred["evidence_quality"] in {"LOW", "INSUFFICIENT"}
    p_base = float(sla_pred["p_survival_km"] if sla_pred["p_survival_km"] is not None else 0.0)
    p_smooth = float(sla_pred["p_smooth"] if sla_pred["p_smooth"] is not None else p_base)

    # Pure calibrated statistical risk — NO arbitrary uncalibrated multipliers modifying probability
    if sla_pred["sla_state"] == "ALREADY_BREACHED":
        risk = 1.0
    elif sla_pred["sla_state"] in {"RESOLVED_WITHIN_SLA", "RESOLVED_AFTER_SLA"}:
        risk = 1.0 if sla_pred["sla_state"] == "RESOLVED_AFTER_SLA" else 0.0
    elif sla_pred["predicted_breach_risk"] is not None:
        risk = float(sla_pred["predicted_breach_risk"])
    else:
        risk = round(max(0.0, min(0.95, pct_elapsed * 0.5)), 4)

    # Live operational signals displayed transparently as uncalibrated contextual factors
    contextual_signals: list[dict[str, Any]] = []
    if not ticket.assignee_id and age_days >= 0.5:
        contextual_signals.append({"signal": "unassigned_delay", "calibrated": False, "detail": "No duty assignee after 12h+"})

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
            contextual_signals.append({"signal": "stagnation_24h", "calibrated": False, "detail": f"No timeline update for {int(stagnant_h)}h"})

    if dept_open_counts is not None:
        dept_open = int(dept_open_counts.get(ticket.department_id, 0))
    else:
        dept_open = (
            db.query(func.count(Ticket.ticket_id))
            .filter(Ticket.department_id == ticket.department_id, Ticket.status.notin_(tuple(_OPEN_EXCLUDE_STATUSES)))
            .scalar()
            or 0
        )
    if dept_open >= 6:
        contextual_signals.append({"signal": "department_backlog", "calibrated": False, "detail": f"Department open backlog={dept_open}"})

    if ticket.was_disputed or (ticket.reopen_count or 0) > 0:
        contextual_signals.append({"signal": "disputed_reopened", "calibrated": False, "detail": f"Reopened/disputed (count={ticket.reopen_count or 0})"})

    if ticket.status == "PENDING_CITIZEN":
        contextual_signals.append({"signal": "clock_paused_citizen", "calibrated": False, "detail": "SLA clock paused awaiting citizen info"})
    elif ticket.status == "IN_PROGRESS":
        contextual_signals.append({"signal": "active_work_in_progress", "calibrated": False, "detail": "Department work order actively in progress"})

    if _has_weekend_ahead(cur_now, deadline):
        contextual_signals.append({"signal": "weekend_ahead", "calibrated": False, "detail": "Weekend falls inside remaining SLA window"})

    # Keep legacy key name populated strictly as contextual notes (never inflating risk)
    multipliers = [{"signal": s["signal"], "factor": 1.0, "calibrated": False, "reason": s["detail"]} for s in contextual_signals]

    # Map explicit SLA state -> legacy alert/risk band
    if sla_pred["sla_state"] == "ALREADY_BREACHED" or pct_elapsed >= 0.90 or risk >= 0.80:
        band = "CRITICAL"
    elif sla_pred["sla_state"] == "PREDICTED_HIGH_RISK" or pct_elapsed >= 0.75 or risk >= 0.65:
        band = "HIGH"
    elif sla_pred["sla_state"] == "PREDICTED_AT_RISK" or pct_elapsed >= 0.50 or risk >= 0.40:
        band = "WATCH"
    else:
        band = "LOW"

    data_conf = round(max(0.15 if low_data else 0.35, min(1.0, n_t / 30.0)), 4)
    basis_text = (
        f"State={sla_pred['sla_state']} · KM breach risk={int(round(risk * 100))}% ({band}) · "
        f"n={n_t} compatible resolved ({sla_pred['fallback_level']}, quality={sla_pred['evidence_quality']}) · "
        f"SLA elapsed {int(round(pct_elapsed * 100))}%."
        if sla_pred["predicted_breach_risk"] is not None
        else f"State={sla_pred['sla_state']} · n={n_t} compatible resolved ({sla_pred['fallback_level']}, quality={sla_pred['evidence_quality']}) · SLA elapsed {int(round(pct_elapsed * 100))}%."
    )

    alert_level: str | None = None
    alert_type = "SLA_RISK"
    if sla_pred["sla_state"] == "ALREADY_BREACHED" or cur_now >= deadline or pct_elapsed >= 1.0:
        alert_level = "BREACH"
        alert_type = "BREACH"
    elif pct_elapsed >= 0.90 or band == "CRITICAL":
        alert_level = "L3"
    elif pct_elapsed >= 0.75 or band == "HIGH":
        alert_level = "L2"
    elif pct_elapsed >= 0.50 or band == "WATCH":
        alert_level = "L1" if pct_elapsed >= 0.50 else "L0"

    is_restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    evidence_pack = retrieve_hybrid_evidence(
        db,
        query_text=ticket.summary_en or ticket.description_scrubbed or "",
        exclude_id=ticket.ticket_id,
        category_id=ticket.category_id,
        category=ticket.category,
        department_id=ticket.department_id,
        taluka=ticket.broad_location_taluka or "",
        locality=ticket.broad_location_locality or ticket.location or "",
        sla_days=sla_days,
        actor_role=actor_role,
        top_k=5,
    ) if (include_ai_explanation or not persist) else {"evidence": [], "degraded": False, "retrieval_mode": "skipped"}

    ai_explanation = None
    if include_ai_explanation and not is_restricted:
        ai_explanation = generate_prediction_explanation(
            ticket_summary=ticket.summary_en or ticket.description_scrubbed or "",
            category=ticket.category,
            subcategory=ticket.subcategory,
            department=ticket.department,
            sla=sla_pred,
            resolution=res_est,
            evidence=evidence_pack["evidence"],
            contextual_signals=contextual_signals,
            language=ticket.language or "en",
        )
        explanation = ai_explanation["officer_summary"]
    else:
        explanation = (
            f"{basis_text} Contextual signals: {', '.join(s['signal'] for s in contextual_signals) or 'none'}. "
            f"Provenance: {sla_pred['data_provenance']}."
        )

    model_used = "predictive-km-survival-v2"

    resolved_trace = trace_id or ticket.trace_id
    assessment_id = f"RSK-{uuid.uuid4().hex[:10].upper()}"
    created_alert_id: str | None = None

    with trace_span(
        "agent_5.predictive_sla",
        as_type="evaluator",
        trace_id=resolved_trace,
        tags=["agent:5", "predictive"],
        input_data={"ticket_id": ticket.ticket_id, "pct_elapsed": round(pct_elapsed, 3)},
        emit=emit_trace,
    ) as _lf_span:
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
            span_summary = f"Risk {int(round(risk * 100))}% ({band}), level={alert_level}"
            last_pred_span = (
                db.query(TraceSpanRecord)
                .filter(
                    TraceSpanRecord.trace_id == (resolved_trace or ""),
                    TraceSpanRecord.agent == "predictive",
                    TraceSpanRecord.name == "predictive_assess_ticket",
                    TraceSpanRecord.created_at <= cur_now,
                )
                .order_by(TraceSpanRecord.created_at.desc())
                .first()
                if resolved_trace
                else None
            )
            risk_changed = (
                last_pred_span is None
                or created_alert_id is not None
                or (last_pred_span.reasoning or "") != span_summary
            )
            if risk_changed:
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
                    reasoning=span_summary,
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    created_at=cur_now,
                )
        _lf_span.update(
            output={
                "risk": round(float(risk), 4),
                "band": band,
                "sample_size_n": n_t,
                "low_data": low_data,
                "alert_level": alert_level,
                "alert_id": created_alert_id,
                "model": model_used,
            }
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
        "contextual_signals": contextual_signals,
        "data_confidence": data_conf,
        "sample_size_n": n_t,
        "low_data": low_data,
        "basis_text": basis_text,
        "explanation": explanation,
        "alert_level": alert_level,
        "alert_id": created_alert_id,
        "model": model_used,
        "sla_state": sla_pred["sla_state"],
        "fallback_level": sla_pred["fallback_level"],
        "evidence_quality": sla_pred["evidence_quality"],
        "historical_breach_rate": sla_pred["historical_breach_rate"],
        "remaining_hours": sla_pred["remaining_hours"],
        "data_provenance": sla_pred["data_provenance"],
        "expected_resolution": res_est,
        "supporting_evidence": evidence_pack["evidence"],
        "retrieval_degraded": evidence_pack["degraded"],
        "ai_explanation": ai_explanation,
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

    all_root_tids = [
        i.root_ticket_id
        for inc_list in grouped.values()
        if len(inc_list) >= 2
        for i in inc_list
        if i.root_ticket_id
    ]
    reopened_root_ids: set[str] = set()
    if all_root_tids:
        reopened_root_ids = {
            row[0]
            for row in db.query(Ticket.ticket_id)
            .filter(
                Ticket.ticket_id.in_(set(all_root_tids)),
                (Ticket.was_disputed.is_(True)) | (Ticket.reopen_count > 0),
            )
            .all()
        }

    flags: list[dict[str, Any]] = []
    for (cat_id, loc_id), inc_list in grouped.items():
        if len(inc_list) < 2:
            continue
        tids = [i.root_ticket_id for i in inc_list if i.root_ticket_id]
        has_reopen = any(tid in reopened_root_ids for tid in tids)
        # Separate incident records close together in time can still be one episode.
        episodes = classify_episode_sequence([{
            "case_id": i.incident_id, "category_id": i.category_id,
            "submitted_date": i.first_reported_at.date(), "reopened": i.root_ticket_id in reopened_root_ids,
        } for i in inc_list])["independent_incidents"]
        if episodes < 2 and not has_reopen:
            continue
        flag = "CHRONIC" if (episodes >= 3 or has_reopen) else "RECURRING_WATCH"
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
    create_alerts: bool = True,
) -> dict[str, Any]:
    """Scan all open tickets, update risk assessments, trigger pre-breach alerts, and detect chronic hotspots."""
    profiles = get_historical_profiles(db)
    open_tickets = (
        db.query(Ticket)
        .filter(Ticket.status.notin_(tuple(_OPEN_EXCLUDE_STATUSES)))
        .order_by(Ticket.sla_deadline.asc())
        .all()
    )
    dept_open_counts = dict(
        db.query(Ticket.department_id, func.count(Ticket.ticket_id))
        .filter(Ticket.status.notin_(tuple(_OPEN_EXCLUDE_STATUSES)))
        .group_by(Ticket.department_id)
        .all()
    )
    risks: list[dict[str, Any]] = []
    alerts_created = 0
    for ticket in open_tickets:
        res = assess_ticket_risk(
            db,
            ticket,
            profiles=profiles,
            dept_open_counts=dept_open_counts,
            now=now,
            persist=True,
            create_alerts=create_alerts,
            trace_id=trace_id or ticket.trace_id,
            emit_trace=False,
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


def build_predictive_summary(
    db: Session,
    *,
    department_id: str | None = None,
    window_days: int = 30,
    actor_role: str = "officer",
) -> dict[str, Any]:
    """Unified 3-output Predictive Intelligence payload (SLA Breach, Recurrence, Expected Resolution)."""
    profiles = get_historical_profiles(db)
    now = datetime.now(timezone.utc)
    t_q = db.query(Ticket)
    if department_id:
        t_q = t_q.filter(Ticket.department_id == department_id)
    tickets = t_q.order_by(Ticket.sla_deadline.asc()).all()

    state_counts: dict[str, int] = {
        "WITHIN_SLA": 0,
        "PREDICTED_AT_RISK": 0,
        "PREDICTED_HIGH_RISK": 0,
        "ALREADY_BREACHED": 0,
        "RESOLVED_WITHIN_SLA": 0,
        "RESOLVED_AFTER_SLA": 0,
        "INSUFFICIENT_EVIDENCE": 0,
    }
    ticket_forecasts: list[dict[str, Any]] = []
    for t in tickets:
        sla = compute_sla_prediction(ticket=t, profiles=profiles, now=now)
        if t.created_at is not None:
            created_dt = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            age_d = max(0.0, (now - created_dt).total_seconds() / 86400.0)
        else:
            created_dt = now
            age_d = 0.0
        is_res = sla["sla_state"] in {"RESOLVED_WITHIN_SLA", "RESOLVED_AFTER_SLA"}
        res = estimate_resolution_time(
            category_id=t.category_id,
            category=t.category,
            department_id=t.department_id,
            sla_days=max(1, int(t.sla_days or 5)),
            age_days=age_d,
            created_at=created_dt,
            profiles=profiles,
            is_resolved=is_res,
        )
        state_counts[sla["sla_state"]] = state_counts.get(sla["sla_state"], 0) + 1
        hide = bool((t.restricted or t.sensitive or t.identity_hiding) and actor_role not in {"admin", "sensitive_cell", "supervisor"})
        ticket_forecasts.append(
            {
                "ticket_id": t.ticket_id,
                "category_id": t.category_id,
                "category": t.category,
                "subcategory": t.subcategory,
                "department_id": t.department_id,
                "department": t.department,
                "status": t.status,
                "location": "Protected Area" if hide else (t.broad_location_locality or t.location or "Unspecified"),
                "sensitive": bool(t.sensitive or t.identity_hiding or t.restricted),
                "sla": sla,
                "expected_resolution": res,
            }
        )

    # Subcategory SLA & resolution baselines filtered by department when scoped
    masters = profiles["masters"]
    subcat_profiles: list[dict[str, Any]] = []
    for cid, m in sorted(masters.items()):
        if department_id and m.responsible_department_id != department_id:
            continue
        cohort, fb_level = select_compatible_cohort(
            profiles,
            category_id=cid,
            category=m.category,
            department_id=m.responsible_department_id,
            sla_days=m.sla_days,
        )
        raw_sub = profiles["subcategories"].get(cid)
        subcat_profiles.append(
            {
                "category_id": cid,
                "category": m.category,
                "subcategory": m.subcategory,
                "department_id": m.responsible_department_id,
                "sla_days": m.sla_days,
                "raw_total": raw_sub["total"] if raw_sub else 0,
                "raw_resolved": raw_sub["resolved"] if raw_sub else 0,
                "raw_unresolved": raw_sub["unresolved"] if raw_sub else 0,
                "fallback_level": fb_level,
                "effective_resolved": cohort["resolved"] if cohort else 0,
                "breach_rate": cohort["breach_rate"] if cohort else None,
                "p50_days": cohort["p50_days"] if cohort else None,
                "p75_days": cohort["p75_days"] if cohort else None,
                "p90_days": cohort["p90_days"] if cohort else None,
                "evidence_quality": (
                    "INSUFFICIENT"
                    if fb_level == "insufficient_evidence"
                    else ("HIGH" if fb_level == "subcategory" and (cohort or {}).get("resolved", 0) >= 20 else ("MEDIUM" if (cohort or {}).get("resolved", 0) >= 8 else "LOW"))
                ),
            }
        )

    recurrence = predict_recurrence_cohorts(
        db,
        profiles=profiles,
        window_days=window_days,
        department_id=department_id,
    )

    return {
        "department_id": department_id,
        "window_days": recurrence["window_days"],
        "calculated_at": profiles["calculated_at"],
        "observation_cutoff": profiles["observation_cutoff"],
        "data_provenance": profiles["data_provenance"],
        "no_ml_training": True,
        "method": "right_censored_kaplan_meier_beta_binomial_qdrant_rag",
        "sla_state_counts": state_counts,
        "ticket_forecasts": ticket_forecasts,
        "subcategory_profiles": subcat_profiles,
        "recurrence": recurrence,
    }


def run_backtest(db: Session, *, sample_limit: int = 200) -> dict[str, Any]:
    """Delegate to leak-free chronological Kaplan-Meier backtester (no future-data leakage)."""
    _ = sample_limit
    return run_chronological_backtest(db)
