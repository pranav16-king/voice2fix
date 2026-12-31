"""REST API routes for Civic Impact & Department Accountability.

All endpoints return exact database-backed records and fixed-precision `bp`
(hundredths of a point: 10000 = 100.00, 1 = 0.01) / integer paise (`INR`).
Missing values stay `None` — zero fabricated stats or fake scores.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session, coerce_utc_datetime, desc
from app.core.rbac import (
    Role,
    SENSITIVE_ROLES,
    get_current_user,
    require_department_or_staff,
    require_roles,
    require_staff,
)
from app.db.models import (
    DelayAttribution,
    Department,
    DepartmentScoreSnapshot,
    GrievanceImpactAssessment,
    ImpactDataSource,
    ScoreReviewRequest,
    ScoreTransaction,
    ScoringPolicy,
    Ticket,
    User,
    WorkOrder,
)
from app.services import accountability as svc
from app.services.civic_impact import assess_grievance_impact, summarize_civic_impact

router = APIRouter(prefix="/api/accountability", tags=["accountability"])


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------


class ImpactUpdateRequest(BaseModel):
    affected_population_confirmed: int | None = Field(default=None, ge=0)
    affected_population_estimated: int | None = Field(default=None, ge=0)
    population_method: str | None = Field(default=None, max_length=240)
    population_source_ref: str | None = Field(default=None, max_length=240)
    population_coverage: str | None = Field(default=None, max_length=240)
    population_verification_status: str | None = Field(default=None, max_length=40)
    financial_confirmed_paise: int | None = Field(default=None, ge=0)
    financial_estimated_paise: int | None = Field(default=None, ge=0)
    financial_pre_sla_paise: int | None = Field(default=None, ge=0)
    financial_post_sla_paise: int | None = Field(default=None, ge=0)
    financial_attributable_paise: int | None = Field(default=None, ge=0)
    financial_methodology: str | None = Field(default=None, max_length=400)
    financial_source_ref: str | None = Field(default=None, max_length=240)
    source_id: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)


class ScoringPolicyCreateRequest(BaseModel):
    version: int | str | None = None
    label: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    base_score_bp: int | None = Field(default=None, ge=0, le=100000)
    starting_score_bp: int | None = Field(default=None, ge=0, le=100000)
    floor_score_bp: int | None = Field(default=None, ge=0, le=100000)
    ceiling_score_bp: int | None = Field(default=None, ge=0, le=100000)
    rounding_mode: str | None = Field(default=None, max_length=32)
    rounding_method: str | None = Field(default=None, max_length=32)
    delay_unit: str | None = Field(default="HOUR", max_length=16)
    deduction_rate_bp_per_hour: int | None = Field(default=None, ge=0)
    rates: dict[str, Any] = Field(default_factory=dict)
    severity_multipliers: dict[str, Any] = Field(default_factory=dict)
    workload_config: dict[str, Any] = Field(default_factory=dict)
    positive_rules: dict[str, Any] = Field(default_factory=dict)
    ranking_config: dict[str, Any] = Field(default_factory=dict)
    impact_rules: dict[str, Any] = Field(default_factory=dict)
    notification_thresholds: dict[str, Any] = Field(default_factory=dict)
    rules: dict[str, Any] | None = None


class ManualTransactionRequest(BaseModel):
    department_id: str = Field(min_length=2, max_length=64)
    period_id: str | None = Field(default=None, max_length=64)
    event_type: str = Field(min_length=2, max_length=32)
    delta_bp: int
    ticket_id: str | None = Field(default=None, max_length=64)
    work_order_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(min_length=5, max_length=600)
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)
    approval_note: str | None = Field(default=None, max_length=400)


class ReverseTransactionRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=600)
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)


class CreateReviewRequest(BaseModel):
    tx_id: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=5, max_length=600)
    requested_adjustment_bp: int | None = None
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)


class DecideReviewRequest(BaseModel):
    decision: str = Field(min_length=2, max_length=32)
    approved_adjustment_bp: int | None = None
    decision_note: str = Field(default="", max_length=600)


class DataSourceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    source_type: str = Field(default="OFFICIAL_DATASET", min_length=2, max_length=40)
    reference: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=300)
    geographic_coverage: str | None = Field(default=None, max_length=200)
    coverage: str | None = Field(default=None, max_length=200)
    collection_date: str | None = Field(default=None, max_length=40)
    verification_status: str = Field(default="VERIFIED", max_length=32)
    notes: str = Field(default="", max_length=600)


# ---------------------------------------------------------------------------
# Helpers & Frontend Contract Adapters
# ---------------------------------------------------------------------------


def _run(fn):
    try:
        return fn()
    except svc.AccountabilityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def _check_dept_access(user: User, department_id: str) -> None:
    if user.role == "department" and (not user.department_id or user.department_id != department_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized to access another department's score records.")


def _adapt_period(period: Any) -> dict[str, Any] | None:
    if period is None:
        return None
    if isinstance(period, dict):
        return period
    return {
        "period_id": period.period_id,
        "label": period.label,
        "start_at": period.starts_at.isoformat() if period.starts_at else None,
        "end_at": period.ends_at.isoformat() if period.ends_at else None,
        "status": period.status,
        "is_active": period.status == "OPEN",
    }


def _adapt_tx(tx: dict[str, Any], *, dept_names: dict[str, str] | None = None, reversed_ids: set[str] | None = None) -> dict[str, Any]:
    dept_id = str(tx.get("department_id") or "")
    eff_bp = int(tx.get("effective_delta_bp") or 0)
    tx_id = str(tx.get("tx_id") or "")
    return {
        **tx,
        "department_name": (dept_names or {}).get(dept_id, dept_id),
        "reason": tx.get("explanation") or tx.get("category") or tx.get("event_type"),
        "summary": tx.get("explanation") or tx.get("category"),
        "ticket_id": tx.get("grievance_id"),
        "previous_score_bp": tx.get("score_before_bp"),
        "delta_bp": eff_bp,
        "updated_score_bp": tx.get("score_after_bp"),
        "policy_version": f"V{tx['scoring_policy_version']}" if tx.get("scoring_policy_version") is not None else None,
        "is_reversal": tx.get("event_type") == "REVERSAL",
        "reversed_by_tx_id": "REVERSED" if (reversed_ids and tx_id in reversed_ids) else None,
        "created_by": tx.get("actor_id"),
    }


def _adapt_policy(pol: ScoringPolicy) -> dict[str, Any]:
    raw = svc.serialize_policy(pol)
    rates = raw.get("rates") or {}
    delay_rate_str = rates.get("SLA_DELAY") or rates.get("sla_delay")
    delay_rate_bp = None
    if delay_rate_str is not None:
        try:
            delay_rate_bp = svc.decimal_to_bp(str(delay_rate_str), raw.get("rounding_mode") or "ROUND_HALF_UP")
        except Exception:
            delay_rate_bp = None
    return {
        **raw,
        "version": str(raw["version"]),
        "version_num": int(raw["version"]),
        "name": raw.get("label") or f"Scoring Policy V{raw['version']}",
        "starting_score_bp": raw.get("base_score_bp"),
        "floor_score_bp": raw.get("min_score_bp"),
        "ceiling_score_bp": raw.get("max_score_bp"),
        "deduction_rate_bp_per_hour": delay_rate_bp,
        "rounding_method": raw.get("rounding_mode"),
        "rules": {
            "rates": raw.get("rates") or {},
            "severity_multipliers": raw.get("severity_multipliers") or {},
            "workload_config": raw.get("workload_config") or {},
            "positive_rules": raw.get("positive_rules") or {},
            "ranking_config": raw.get("ranking_config") or {},
            "impact_rules": raw.get("impact_rules") or {},
            "notification_thresholds": raw.get("notification_thresholds") or {},
            "delay_unit": raw.get("delay_unit"),
        },
        "activated_by": raw.get("approved_by"),
        "activated_at": raw.get("approved_at"),
    }


def _adapt_review(row: ScoreReviewRequest, dept_names: dict[str, str]) -> dict[str, Any]:
    raw = svc.serialize_review(row)
    return {
        **raw,
        "department_name": dept_names.get(row.department_id, row.department_id),
        "ticket_id": raw.get("grievance_id"),
        "requested_at": raw.get("created_at"),
        "decision": raw.get("status") if raw.get("status") in {"APPROVED", "REJECTED"} else None,
    }


def _reversed_tx_ids(db: Session) -> set[str]:
    return {
        str(r.reverses_tx_id)
        for r in db.query(ScoreTransaction).filter(ScoreTransaction.reverses_tx_id.isnot(None)).all()
        if r.reverses_tx_id
    }


def _dept_name_map(db: Session) -> dict[str, str]:
    return {d.department_id: d.department_name for d in db.query(Department).all()}


def _normalize_rounding_mode(raw: str | None) -> str:
    mode = str(raw or "ROUND_HALF_UP").strip().upper()
    aliases = {
        "HALF_UP": "ROUND_HALF_UP",
        "HALF_EVEN": "ROUND_HALF_EVEN",
        "DOWN": "ROUND_DOWN",
    }
    return aliases.get(mode, mode)


def _compute_ticket_metrics_by_dept(db: Session) -> dict[str, dict[str, int]]:
    """Compute exact real operational metrics directly from Ticket records (never fake)."""
    now_dt = datetime.now(timezone.utc)
    buckets: dict[str, dict[str, int]] = {}
    for t in db.query(Ticket).all():
        did = str(t.department_id or "").strip()
        if not did:
            continue
        b = buckets.setdefault(
            did,
            {
                "tickets_total": 0,
                "open_grievances": 0,
                "overdue_grievances": 0,
                "reopened_grievances": 0,
                "resolved_within_sla": 0,
                "sla_breaches": 0,
            },
        )
        b["tickets_total"] += 1
        st = str(t.status or "").strip().upper()
        is_closed = st in {"CLOSED", "CLOSED_AUTO", "RESOLVED", "COMPLETED", "AUTO_RESOLVED"}
        is_pending_citizen = st == "RESOLVED_PENDING_CITIZEN"
        if not is_closed:
            b["open_grievances"] += 1
        if int(t.reopen_count or 0) > 0 or bool(t.was_disputed):
            b["reopened_grievances"] += 1
        deadline = coerce_utc_datetime(t.sla_deadline)
        resolved_at = coerce_utc_datetime(t.resolved_at) or coerce_utc_datetime(t.closed_at)
        if deadline is not None:
            if is_closed or is_pending_citizen:
                ref_dt = resolved_at or now_dt
                if ref_dt <= deadline:
                    b["resolved_within_sla"] += 1
                else:
                    b["sla_breaches"] += 1
                    if is_pending_citizen:
                        b["overdue_grievances"] += 1
            elif now_dt > deadline:
                b["overdue_grievances"] += 1
                b["sla_breaches"] += 1
    return buckets


def _sum_ticket_metrics(by_dept: dict[str, dict[str, int]], dept_scope: str | None = None) -> dict[str, int]:
    keys = (
        "tickets_total",
        "open_grievances",
        "overdue_grievances",
        "reopened_grievances",
        "resolved_within_sla",
        "sla_breaches",
    )
    out = {k: 0 for k in keys}
    for did, vals in by_dept.items():
        if dept_scope and did != dept_scope:
            continue
        for k in keys:
            out[k] += int(vals.get(k, 0))
    return out


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/summary")
def get_summary(
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Overall Civic Impact & Accountability summary derived strictly from real DB records."""
    dept_scope = user.department_id if user.role == "department" else None
    period = svc.ensure_default_period(db)
    policy = svc.get_active_scoring_policy(db)
    impact = summarize_civic_impact(db, department_id=dept_scope)
    dept_names = _dept_name_map(db)
    ticket_metrics_by_dept = _compute_ticket_metrics_by_dept(db)
    ticket_totals = _sum_ticket_metrics(ticket_metrics_by_dept, dept_scope=dept_scope)

    snap_q = db.query(DepartmentScoreSnapshot).filter(DepartmentScoreSnapshot.period_id == period.period_id)
    if dept_scope:
        snap_q = snap_q.filter(DepartmentScoreSnapshot.department_id == dept_scope)
    snaps = snap_q.all()

    tx_q = db.query(ScoreTransaction).filter(ScoreTransaction.period_id == period.period_id)
    if dept_scope:
        tx_q = tx_q.filter(ScoreTransaction.department_id == dept_scope)
    period_txs = tx_q.all()
    total_tx = len(period_txs)
    tx_depts = {t.department_id for t in period_txs}

    evaluated_snaps = [
        s for s in snaps if (policy is not None and s.is_evaluated) or s.department_id in tx_depts
    ]

    rev_q = db.query(ScoreReviewRequest).filter(ScoreReviewRequest.status == "OPEN")
    if dept_scope:
        rev_q = rev_q.filter(ScoreReviewRequest.department_id == dept_scope)
    pending_reviews = rev_q.count()

    avg_score_bp = (
        int(sum(s.current_score_bp for s in evaluated_snaps) // len(evaluated_snaps))
        if evaluated_snaps
        else None
    )
    sorted_eval = sorted(evaluated_snaps, key=lambda s: (-s.current_score_bp, s.department_id))
    top_dept = (
        {
            "department_id": sorted_eval[0].department_id,
            "department_name": dept_names.get(sorted_eval[0].department_id, sorted_eval[0].department_id),
            "current_score_bp": int(sorted_eval[0].current_score_bp),
        }
        if sorted_eval
        else None
    )
    low_dept = (
        {
            "department_id": sorted_eval[-1].department_id,
            "department_name": dept_names.get(sorted_eval[-1].department_id, sorted_eval[-1].department_id),
            "current_score_bp": int(sorted_eval[-1].current_score_bp),
        }
        if sorted_eval
        else None
    )

    total_ded = sum(int(s.total_deducted_bp or 0) for s in evaluated_snaps) if evaluated_snaps else None
    total_restored = sum(int(s.total_restored_bp or 0) for s in evaluated_snaps) if evaluated_snaps else None
    total_rewards = sum(int(s.total_rewards_bp or 0) for s in evaluated_snaps) if evaluated_snaps else None
    total_rec = (
        (total_restored or 0) + (total_rewards or 0)
        if evaluated_snaps
        else None
    )
    net_bp = sum(int(s.net_change_bp or 0) for s in evaluated_snaps) if evaluated_snaps else None
    total_depts = 1 if dept_scope else len([d for d in db.query(Department).all() if d.is_active])
    data_sources_count = db.query(ImpactDataSource).count()
    missing_sources: list[str] = []
    if policy is None:
        missing_sources.append("Approved scoring policy")
    if data_sources_count == 0:
        missing_sources.append("Authorized population/economic data sources")

    scoped_tickets = [
        t for t in db.query(Ticket).all()
        if not dept_scope or str(t.department_id or "").strip() == dept_scope
    ]
    non_suppressed_assessments = {
        r.ticket_id: r
        for r in db.query(GrievanceImpactAssessment).all()
        if not r.double_count_suppressed
    }
    pending_impact_count = sum(
        1
        for t in scoped_tickets
        if (
            t.ticket_id not in non_suppressed_assessments
            or str(non_suppressed_assessments[t.ticket_id].verification_status or "").upper()
            in {"INSUFFICIENT_DATA", "PENDING"}
        )
    )

    scoped_attributions = [
        a for a in db.query(DelayAttribution).all()
        if not dept_scope or str(a.primary_department_id or "").strip() == dept_scope
    ]
    verified_delay_seconds = (
        sum(int(a.attributable_delay_seconds or 0) for a in scoped_attributions)
        if scoped_attributions
        else None
    )

    reconciled_ts = [
        coerce_utc_datetime(s.reconciled_at)
        for s in snaps
        if coerce_utc_datetime(s.reconciled_at) is not None
    ]
    last_reconciled_dt = max(reconciled_ts) if reconciled_ts else None
    monitor_ts = [
        dt
        for dt in (
            *[coerce_utc_datetime(s.updated_at) for s in snaps],
            *[coerce_utc_datetime(getattr(a, "updated_at", None) or getattr(a, "created_at", None)) for a in scoped_attributions],
            *[coerce_utc_datetime(getattr(r, "updated_at", None) or getattr(r, "created_at", None)) for r in non_suppressed_assessments.values() if not dept_scope or r.ticket_id in {t.ticket_id for t in scoped_tickets}],
        )
        if dt is not None
    ]
    last_monitor_dt = max(monitor_ts) if monitor_ts else last_reconciled_dt

    recon = svc.reconcile_department_ledger(db, period_id=period.period_id)
    if dept_scope:
        recon_mismatches = [m for m in recon.get("mismatches", []) if m.get("department_id") == dept_scope]
        reconciliation_ok: bool | None = len(recon_mismatches) == 0
    else:
        reconciliation_ok = bool(recon.get("ok"))

    return {
        "period": _adapt_period(period),
        "configuration_required": policy is None,
        "scoring_policy_version": f"V{policy.version}" if policy else None,
        "departments_evaluated": len(evaluated_snaps),
        "departments_total": total_depts,
        "average_score_bp": avg_score_bp,
        "top_department": top_dept,
        "lowest_department": low_dept,
        "total_deduction_bp": (-abs(total_ded) if total_ded is not None else None),
        "total_restored_bp": total_restored,
        "total_rewards_bp": total_rewards,
        "total_recovery_bp": total_rec,
        "net_change_bp": net_bp,
        "total_transactions": total_tx,
        "pending_reviews": pending_reviews,
        "tickets_total": ticket_totals["tickets_total"],
        "open_grievances": ticket_totals["open_grievances"],
        "overdue_grievances": ticket_totals["overdue_grievances"],
        "reopened_grievances": ticket_totals["reopened_grievances"],
        "resolved_within_sla": ticket_totals["resolved_within_sla"],
        "sla_breaches": ticket_totals["sla_breaches"],
        "affected_population_confirmed": impact.get("population_confirmed"),
        "affected_population_estimated": impact.get("population_estimated"),
        "households_affected": impact.get("households_affected"),
        "financial_impact_confirmed_paise": impact.get("confirmed_loss_paise"),
        "financial_impact_estimated_paise": impact.get("estimated_impact_paise"),
        "overdue_impact_paise": impact.get("post_sla_impact_paise"),
        "pending_impact_assessments": pending_impact_count,
        "verified_attributable_delay_seconds": verified_delay_seconds,
        "missing_data_sources": missing_sources,
        "last_monitor_run_at": last_monitor_dt.isoformat() if last_monitor_dt else None,
        "last_reconciled_at": last_reconciled_dt.isoformat() if last_reconciled_dt else None,
        "reconciliation_ok": reconciliation_ok,
    }


@router.get("/rankings")
def get_rankings(
    period_id: str | None = Query(default=None),
    _user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Workload-adjusted department rankings; fast bulk read from persisted snapshots."""
    period = svc.ensure_default_period(db) if not period_id else None
    eff_period_id = period_id or period.period_id  # type: ignore[union-attr]
    policy = svc.get_active_scoring_policy(db)
    depts = [d for d in db.query(Department).all() if d.is_active]
    depts.sort(key=lambda d: str(d.department_id))
    dept_names = {d.department_id: d.department_name for d in depts}
    ticket_metrics_by_dept = _compute_ticket_metrics_by_dept(db)
    snaps_by_dept = {
        s.department_id: s
        for s in db.query(DepartmentScoreSnapshot).filter(DepartmentScoreSnapshot.period_id == eff_period_id).all()
    }
    tx_depts = {
        t.department_id
        for t in db.query(ScoreTransaction).filter(ScoreTransaction.period_id == eff_period_id).all()
    }

    adapted = []
    for dept in depts:
        did = dept.department_id
        snap = snaps_by_dept.get(did)
        t_met = ticket_metrics_by_dept.get(did, {})
        is_eval = bool(snap.is_evaluated) if snap else False
        has_score = bool((policy is not None and is_eval) or did in tx_depts)
        tot_ded = int(snap.total_deducted_bp or 0) if (snap and has_score) else None
        tot_rest = int(snap.total_restored_bp or 0) if (snap and has_score) else None
        tot_rew = int(snap.total_rewards_bp or 0) if (snap and has_score) else None
        tot_rec = ((tot_rest or 0) + (tot_rew or 0)) if (snap and has_score) else None
        net_bp = int(snap.net_change_bp or 0) if (snap and has_score) else None
        raw_elig = str(snap.ranking_eligibility or "NOT_YET_EVALUATED") if snap else "NOT_YET_EVALUATED"
        score_status = (
            raw_elig if (has_score and raw_elig != "NOT_YET_EVALUATED")
            else ("PROVISIONAL" if has_score else ("CONFIGURATION_REQUIRED" if policy is None else "NOT_YET_EVALUATED"))
        )
        adapted.append({
            "rank": None,
            "department_id": did,
            "department_name": dept_names.get(did, did),
            "department_code": did,
            "starting_score_bp": (int(snap.opening_score_bp) if snap else 10000) if has_score else None,
            "current_score_bp": (int(snap.current_score_bp) if snap else 10000) if has_score else None,
            "net_change_bp": net_bp,
            "total_deduction_bp": (-abs(tot_ded) if tot_ded is not None else None),
            "total_restored_bp": tot_rest,
            "total_rewards_bp": tot_rew,
            "total_recovery_bp": tot_rec,
            "score_status": score_status,
            "ranking_eligibility": score_status,
            "evaluated": has_score,
            "evaluated_wo_count": int(snap.evaluated_wo_count or 0) if snap else 0,
            "on_time_wo_count": int(snap.on_time_wo_count or 0) if snap else 0,
            "sla_compliance_pct_str": snap.sla_compliance_pct_str if snap else None,
            "attributable_overdue_seconds": int(snap.attributable_overdue_seconds or 0) if snap else 0,
            "incorrect_closure_count": int(snap.incorrect_closure_count or 0) if snap else 0,
            "tickets_total": t_met.get("tickets_total", 0),
            "open_grievances": t_met.get("open_grievances", 0),
            "overdue_grievances": t_met.get("overdue_grievances", 0),
            "reopened_grievances": t_met.get("reopened_grievances", 0),
            "resolved_within_sla": t_met.get("resolved_within_sla", 0),
            "sla_breaches": t_met.get("sla_breaches", 0),
            "affected_population_confirmed": snap.verified_population if snap else None,
            "affected_population_estimated": snap.estimated_population if snap else None,
            "financial_impact_estimated_paise": snap.attributable_impact_paise if snap else None,
            "last_transaction_at": (snap.updated_at.isoformat() if (snap and snap.updated_at and did in tx_depts) else None),
        })

    # Rank eligible evaluated departments first, then provisional, then unevaluated
    def _eligible_tie_key(r: dict[str, Any]) -> tuple[Any, ...]:
        pct = svc._parse_policy_decimal(r.get("sla_compliance_pct_str"))  # noqa: SLF001
        return (
            -(int(r["current_score_bp"] or 0)),
            -(pct if pct is not None else Decimal("-1")),
            int(r.get("attributable_overdue_seconds") or 0),
            -(int(r["evaluated_wo_count"] or 0)),
            str(r["department_id"]),
        )

    eligible = [r for r in adapted if r["evaluated"] and r["score_status"] == "ELIGIBLE"]
    provisional = [r for r in adapted if r["evaluated"] and r["score_status"] != "ELIGIBLE"]
    not_eval = [r for r in adapted if not r["evaluated"]]
    eligible.sort(key=_eligible_tie_key)
    for idx, r in enumerate(eligible, start=1):
        r["rank"] = idx
    provisional.sort(key=_eligible_tie_key)
    not_eval.sort(key=lambda r: (-(r["tickets_total"] or 0), r["department_id"]))
    return {
        "period": _adapt_period(period),
        "configuration_required": policy is None,
        "scoring_policy_version": f"V{policy.version}" if policy else None,
        "rankings": eligible + provisional + not_eval,
    }


@router.get("/departments/{department_id}")
def get_department_accountability(
    department_id: str,
    period_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Department accountability profile (department officers restricted to own dept)."""
    _check_dept_access(user, department_id)
    raw = _run(lambda: svc.get_department_profile(db, department_id, period_id=period_id))
    dept = db.get(Department, department_id)
    dept_names = _dept_name_map(db)
    rev_ids = _reversed_tx_ids(db)
    snap = raw.get("snapshot") or {}
    txs = [_adapt_tx(t, dept_names=dept_names, reversed_ids=rev_ids) for t in (raw.get("transactions") or [])]
    policy = svc.get_active_scoring_policy(db)
    has_score = bool((policy is not None and snap.get("is_evaluated")) or len(txs) > 0)
    t_met = _compute_ticket_metrics_by_dept(db).get(
        department_id,
        {
            "tickets_total": 0,
            "open_grievances": 0,
            "overdue_grievances": 0,
            "reopened_grievances": 0,
            "resolved_within_sla": 0,
            "sla_breaches": 0,
        },
    )

    trend = []
    for t in reversed(txs):
        trend.append({
            "date": t.get("created_at"),
            "label": t.get("tx_id"),
            "score_bp": t.get("updated_score_bp"),
            "delta_bp": t.get("delta_bp"),
            "transactions_count": 1,
        })

    by_evt: dict[str, dict[str, Any]] = {}
    for t in txs:
        et = str(t.get("event_type") or "OTHER")
        bucket = by_evt.setdefault(et, {"event_type": et, "count": 0, "net_change_bp": 0})
        bucket["count"] += 1
        bucket["net_change_bp"] += int(t.get("delta_bp") or 0)

    rank_val = None
    if has_score:
        period_id_eff = raw.get("period_id")
        all_snaps = (
            db.query(DepartmentScoreSnapshot)
            .filter(DepartmentScoreSnapshot.period_id == period_id_eff)
            .all()
        )
        eligible_snaps = [s for s in all_snaps if s.is_evaluated and s.ranking_eligibility == "ELIGIBLE"]
        eligible_snaps.sort(
            key=lambda s: (
                -int(s.current_score_bp or 0),
                -(svc._parse_policy_decimal(s.sla_compliance_pct_str) if svc._parse_policy_decimal(s.sla_compliance_pct_str) is not None else Decimal("-1")),  # noqa: SLF001
                int(s.attributable_overdue_seconds or 0),
                -int(s.evaluated_wo_count or 0),
                str(s.department_id),
            )
        )
        for idx, s in enumerate(eligible_snaps, start=1):
            if s.department_id == department_id:
                rank_val = idx
                break

    tot_ded = int(snap.get("total_deducted_bp") or 0) if has_score else None
    tot_rest = int(snap.get("total_restored_bp") or 0) if has_score else None
    tot_rew = int(snap.get("total_rewards_bp") or 0) if has_score else None
    tot_rec = ((tot_rest or 0) + (tot_rew or 0)) if has_score else None
    return {
        "department_id": department_id,
        "department_name": dept.department_name if dept else department_id,
        "department_code": department_id,
        "period": _adapt_period(raw.get("period")),
        "scoring_policy_version": f"V{policy.version}" if policy else None,
        "configuration_required": policy is None,
        "rank": rank_val,
        "starting_score_bp": snap.get("opening_score_bp") if has_score else None,
        "current_score_bp": snap.get("current_score_bp") if has_score else None,
        "net_change_bp": snap.get("net_change_bp") if has_score else None,
        "total_deduction_bp": (-abs(tot_ded) if tot_ded is not None else None),
        "total_restored_bp": tot_rest,
        "total_rewards_bp": tot_rew,
        "total_recovery_bp": tot_rec,
        "tickets_total": t_met["tickets_total"],
        "open_grievances": t_met["open_grievances"],
        "overdue_grievances": t_met["overdue_grievances"],
        "reopened_grievances": t_met["reopened_grievances"],
        "resolved_within_sla": t_met["resolved_within_sla"],
        "sla_breaches": t_met["sla_breaches"],
        "affected_population_confirmed": snap.get("verified_population"),
        "affected_population_estimated": snap.get("estimated_population"),
        "financial_impact_estimated_paise": snap.get("attributable_impact_paise"),
        "pending_reviews": raw.get("open_reviews_count", 0),
        "recent_transactions": txs[:50],
        "score_trend": trend,
        "breakdown_by_event_type": list(by_evt.values()),
        "ranking_eligibility": (
            snap.get("ranking_eligibility") or "PROVISIONAL"
            if has_score
            else ("CONFIGURATION_REQUIRED" if policy is None else "NOT_YET_EVALUATED")
        ),
        "snapshot": snap,
        "missing_inputs": ["Approved scoring policy"] if policy is None else [],
    }


@router.get("/departments/{department_id}/transactions")
def list_department_transactions(
    department_id: str,
    period_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _check_dept_access(user, department_id)
    q = db.query(ScoreTransaction).filter(ScoreTransaction.department_id == department_id)
    if period_id:
        q = q.filter(ScoreTransaction.period_id == period_id)
    if event_type:
        q = q.filter(ScoreTransaction.event_type == event_type.strip().upper())
    rows = q.order_by(desc(ScoreTransaction.created_at)).all()
    total = len(rows)
    dept_names = _dept_name_map(db)
    rev_ids = _reversed_tx_ids(db)
    items = [
        _adapt_tx(svc.serialize_transaction(r), dept_names=dept_names, reversed_ids=rev_ids)
        for r in rows[offset : offset + limit]
    ]
    return {"transactions": items, "total": total}


@router.get("/transactions/{tx_id}")
def get_transaction_explanation(
    tx_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = _run(lambda: svc.get_transaction_detail(db, tx_id))
    tx_raw = raw.get("transaction") or raw
    dept_id = str(tx_raw.get("department_id") or "")
    _check_dept_access(user, dept_id)
    dept_names = _dept_name_map(db)
    rev_ids = _reversed_tx_ids(db)
    adapted = _adapt_tx(tx_raw, dept_names=dept_names, reversed_ids=rev_ids)
    delay_s = int(tx_raw.get("attributable_delay_seconds") or 0)
    delay_h = round(delay_s / 3600.0, 2) if delay_s > 0 else None
    rate_str = tx_raw.get("rate_str")
    req_bp = tx_raw.get("requested_delta_bp")
    eff_bp = tx_raw.get("effective_delta_bp")
    capped = req_bp is not None and eff_bp is not None and req_bp != eff_bp

    ticket = db.get(Ticket, tx_raw.get("grievance_id")) if tx_raw.get("grievance_id") else None
    wo = db.get(WorkOrder, tx_raw.get("work_order_id")) if tx_raw.get("work_order_id") else None
    restricted = bool(ticket and (ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES)

    impact_row = (
        db.query(GrievanceImpactAssessment)
        .filter(GrievanceImpactAssessment.ticket_id == tx_raw.get("grievance_id"))
        .first()
        if tx_raw.get("grievance_id")
        else None
    )
    impact = raw.get("impact") or (
        {
            "population_confirmed": impact_row.population_confirmed,
            "population_estimated": impact_row.population_estimated,
            "population_method": impact_row.population_method,
            "population_source_ref": impact_row.population_source_ref,
            "confirmed_loss_paise": impact_row.confirmed_loss_paise,
            "estimated_impact_paise": impact_row.estimated_impact_paise,
            "attributable_impact_paise": impact_row.attributable_impact_paise,
            "missing_inputs": list(impact_row.missing_inputs_json or []),
        }
        if impact_row
        else {}
    )
    return {
        **adapted,
        "grievance_title": "[Restricted]" if restricted else (ticket.summary_en or ticket.category if ticket else None),
        "grievance_category": ticket.category if ticket else None,
        "work_order_status": wo.status if wo else None,
        "work_order_task_type": getattr(wo, "task_type", None) if wo else None,
        "calculation": {
            "attributable_delay_hours": delay_h,
            "attributable_delay_label": f"{delay_h} h ({delay_s} s)" if delay_s > 0 else None,
            "deduction_rate_label": rate_str,
            "severity_label": tx_raw.get("severity_multiplier_str"),
            "responsibility_label": tx_raw.get("responsibility_factor_str"),
            "workload_label": tx_raw.get("workload_factor_str"),
            "formula": tx_raw.get("formula") or None,
            "unrounded_result_label": tx_raw.get("unrounded_result_str"),
            "rounding_method": tx_raw.get("rounding_method"),
            "requested_delta_bp": req_bp,
            "effective_delta_bp": eff_bp,
            "cap_applied": capped,
            "floor_applied": capped and int(tx_raw.get("score_after_bp") or 0) == 0,
            "final_delta_bp": eff_bp,
        },
        "community_impact": {
            "population_confirmed": impact.get("population_confirmed"),
            "population_estimated": impact.get("population_estimated"),
            "population_method": impact.get("population_method"),
            "population_source_ref": impact.get("population_source_ref"),
            "financial_confirmed_paise": impact.get("confirmed_loss_paise"),
            "financial_estimated_paise": impact.get("estimated_impact_paise"),
            "financial_attributable_paise": impact.get("attributable_impact_paise"),
            "missing_inputs": list(impact.get("missing_inputs") or []),
        },
        "policy_ref": {
            "version": adapted.get("policy_version"),
            "rule_id": tx_raw.get("category"),
            "rule_name": tx_raw.get("category"),
        },
        "evidence": [
            {"label": ref, "url": ref if str(ref).startswith(("http://", "https://")) else None, "source_ref": ref}
            for ref in (tx_raw.get("evidence_refs") or [])
        ],
        "audit_history": [
            {
                "audit_id": tx_raw.get("trigger_event_id") or tx_raw.get("tx_id"),
                "action": tx_raw.get("event_type"),
                "actor": tx_raw.get("actor_id"),
                "actor_role": tx_raw.get("actor_type"),
                "status": tx_raw.get("verification_status"),
                "note": tx_raw.get("explanation"),
                "at": tx_raw.get("created_at"),
            }
        ],
        "restricted": restricted,
    }


@router.get("/grievances/{ticket_id}")
def get_grievance_accountability_route(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized.")
    if user.role == "department":
        _check_dept_access(user, ticket.department_id)
    restricted = bool((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES and ticket.user_id != user.user_id)
    raw = svc.get_grievance_accountability(db, ticket)
    impact = raw.get("impact_assessment") or raw.get("assessment") or {}
    txs = [_adapt_tx(t, dept_names=_dept_name_map(db)) for t in (raw.get("score_transactions") or raw.get("transactions") or [])]
    attrs = raw.get("delay_attributions") or raw.get("attributions") or []
    primary_attr = attrs[0] if attrs else {}
    policy = svc.get_active_scoring_policy(db)
    ded_bp = sum(int(t.get("delta_bp") or 0) for t in txs if int(t.get("delta_bp") or 0) < 0) if txs else None
    rec_bp = sum(int(t.get("delta_bp") or 0) for t in txs if int(t.get("delta_bp") or 0) > 0) if txs else None
    return {
        "ticket_id": ticket.ticket_id,
        "restricted": restricted,
        "privacy_notice": "Protected case details are hidden for your role." if restricted else None,
        "original_complaint": None if restricted else (ticket.description_scrubbed or ticket.description),
        "ai_understood_issue": None if restricted else (ticket.summary_en or ticket.category),
        "supporting_source_text": None if restricted else impact.get("affected_infrastructure"),
        "population": {
            "affected_population_confirmed": impact.get("population_confirmed"),
            "affected_population_estimated": impact.get("population_estimated"),
            "method": impact.get("population_method"),
            "status": impact.get("population_status") or "UNAVAILABLE",
            "source_ref": impact.get("population_source_ref"),
            "coverage": impact.get("population_coverage"),
            "verification_status": impact.get("population_verification_status"),
            "updated_at": impact.get("last_calculated_at"),
        },
        "financial_impact": {
            "status": impact.get("verification_status") or "PENDING_ASSESSMENT",
            "confirmed_paise": impact.get("confirmed_loss_paise"),
            "estimated_paise": impact.get("estimated_impact_paise"),
            "pre_sla_paise": impact.get("pre_sla_impact_paise"),
            "post_sla_paise": impact.get("post_sla_impact_paise"),
            "attributable_paise": impact.get("attributable_impact_paise"),
            "currency": impact.get("currency") or "INR",
            "methodology": impact.get("formula"),
            "missing_inputs": list(impact.get("missing_inputs") or []),
            "updated_at": impact.get("last_calculated_at"),
        },
        "sla": {
            "original_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
            "current_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
            "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            "is_overdue": bool(primary_attr.get("overdue_seconds", 0) > 0) if primary_attr else None,
            "overdue_hours": round(int(primary_attr.get("overdue_seconds") or 0) / 3600.0, 2) if primary_attr else None,
            "attributable_delay_hours": round(int(primary_attr.get("attributable_delay_seconds") or 0) / 3600.0, 2) if primary_attr else None,
            "responsible_department_id": ticket.department_id,
            "responsible_department": ticket.department,
            "blocking_departments": (
                [{"department_id": primary_attr.get("blocking_department_id"), "department_name": str(primary_attr.get("blocking_department_id"))}]
                if primary_attr.get("blocking_department_id")
                else []
            ),
        },
        "total_deduction_bp": ded_bp,
        "total_recovery_bp": rec_bp,
        "net_change_bp": (ded_bp or 0) + (rec_bp or 0) if txs else None,
        "current_deductions": [t for t in txs if int(t.get("delta_bp") or 0) < 0],
        "transactions": txs,
        "configuration_required": policy is None,
        "scoring_policy_version": f"V{policy.version}" if policy else None,
    }


@router.post("/grievances/{ticket_id}/impact")
def update_grievance_impact(
    ticket_id: str,
    body: ImpactUpdateRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    verified_inputs = {k: v for k, v in body.model_dump(exclude={"source_id"}).items() if v is not None}
    assess_grievance_impact(db, ticket, verified_inputs=verified_inputs or None, source_id=body.source_id, persist=True)
    return get_grievance_accountability_route(ticket_id, user=user, db=db)


@router.get("/policies")
def list_scoring_policies(
    _user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(ScoringPolicy).order_by(desc(ScoringPolicy.version)).all()
    active = next((r for r in rows if r.is_active and r.status == "APPROVED"), None)
    return {
        "configuration_required": active is None,
        "active_policy": _adapt_policy(active) if active else None,
        "policies": [_adapt_policy(r) for r in rows],
    }


@router.post("/policies", status_code=status.HTTP_201_CREATED)
def create_scoring_policy(
    body: ScoringPolicyCreateRequest,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rules = body.rules or {}
    rates = dict(body.rates or rules.get("rates") or {})
    if body.deduction_rate_bp_per_hour is not None and "SLA_DELAY" not in rates:
        rates["SLA_DELAY"] = str(Decimal(body.deduction_rate_bp_per_hour) / Decimal("100"))
    payload = {
        "label": body.label or body.name or "Scoring Policy",
        "base_score_bp": body.base_score_bp if body.base_score_bp is not None else (body.starting_score_bp if body.starting_score_bp is not None else 10000),
        "min_score_bp": body.floor_score_bp if body.floor_score_bp is not None else 0,
        "max_score_bp": body.ceiling_score_bp if body.ceiling_score_bp is not None else 10000,
        "rounding_mode": _normalize_rounding_mode(body.rounding_mode or body.rounding_method),
        "delay_unit": body.delay_unit or rules.get("delay_unit") or "HOUR",
        "rates": rates,
        "severity_multipliers": body.severity_multipliers or rules.get("severity_multipliers") or {},
        "workload_config": body.workload_config or rules.get("workload_config") or {},
        "positive_rules": body.positive_rules or rules.get("positive_rules") or {},
        "ranking_config": body.ranking_config or rules.get("ranking_config") or {},
        "impact_rules": body.impact_rules or rules.get("impact_rules") or {},
        "notification_thresholds": body.notification_thresholds or rules.get("notification_thresholds") or {},
    }
    row = _run(lambda: svc.create_scoring_policy_draft(db, payload, actor=admin.user_id))
    return {"policy": _adapt_policy(row)}


@router.post("/policies/{version}/activate")
def activate_scoring_policy_route(
    version: str,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clean = version.strip().lstrip("vV")
    if not clean.isdigit():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Policy version must be an integer (e.g. 1 or V1).")
    row = _run(lambda: svc.activate_scoring_policy(db, int(clean), actor=admin.user_id))
    return {"policy": _adapt_policy(row)}


@router.post("/transactions/manual", status_code=status.HTTP_201_CREATED)
def create_manual_transaction(
    body: ManualTransactionRequest,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    period = svc.ensure_default_period(db)
    policy = svc.get_active_scoring_policy(db)
    idem = f"manual:{body.department_id}:{uuid.uuid4().hex[:12]}"
    tx = _run(lambda: svc.record_score_transaction(
        db,
        department_id=body.department_id,
        period_id=body.period_id or period.period_id,
        event_type=body.event_type.strip().upper(),
        category="MANUAL_ADMIN_ADJUSTMENT",
        requested_delta_bp=body.delta_bp,
        grievance_id=body.ticket_id,
        work_order_id=body.work_order_id,
        formula="manual_authorized_adjustment",
        inputs_json={"approval_note": body.approval_note or ""},
        evidence_refs_json=body.evidence_refs,
        scoring_policy_version=policy.version if policy else None,
        actor_type="ADMIN",
        actor_id=admin.user_id,
        verification_status="VERIFIED",
        approval_status="APPROVED",
        idempotency_key=idem,
        explanation=body.reason,
    ))
    return {"transaction": _adapt_tx(svc.serialize_transaction(tx), dept_names=_dept_name_map(db))}


@router.post("/transactions/{tx_id}/reverse", status_code=status.HTTP_201_CREATED)
def reverse_transaction_route(
    tx_id: str,
    body: ReverseTransactionRequest,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tx = _run(lambda: svc.reverse_score_transaction(
        db, tx_id, actor=admin.user_id, reason=body.reason, evidence_refs=body.evidence_refs,
    ))
    return {"transaction": _adapt_tx(svc.serialize_transaction(tx), dept_names=_dept_name_map(db))}


@router.get("/reviews")
def list_score_reviews(
    status_filter: str | None = Query(default=None, alias="status"),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(ScoreReviewRequest)
    if user.role == "department":
        q = q.filter(ScoreReviewRequest.department_id == (user.department_id or "__NONE__"))
    if status_filter:
        q = q.filter(ScoreReviewRequest.status == status_filter.strip().upper())
    rows = q.order_by(desc(ScoreReviewRequest.created_at)).all()
    dept_names = _dept_name_map(db)
    return {"reviews": [_adapt_review(r, dept_names) for r in rows]}


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
def create_score_review(
    body: CreateReviewRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tx = db.get(ScoreTransaction, body.tx_id)
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found.")
    _check_dept_access(user, tx.department_id)
    row = _run(lambda: svc.submit_score_review(
        db,
        tx_id=body.tx_id,
        requested_by=user.user_id,
        requested_role=user.role,
        reason=body.reason,
        evidence_refs=body.evidence_refs,
    ))
    return {"review": _adapt_review(row, _dept_name_map(db))}


@router.post("/reviews/{review_id}/decide")
def decide_score_review_route(
    review_id: str,
    body: DecideReviewRequest,
    staff: User = Depends(require_roles(Role.ADMIN, Role.SUPERVISOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = _run(lambda: svc.decide_score_review(
        db,
        review_id,
        decision=body.decision,
        decided_by=staff.user_id,
        decision_note=body.decision_note,
    ))
    return {"review": _adapt_review(row, _dept_name_map(db))}


@router.post("/monitor/run")
def run_monitor_route(
    _staff: User = Depends(require_roles(Role.ADMIN, Role.SUPERVISOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = _run(lambda: svc.run_accountability_monitor(db))
    rs = raw.get("rankings_summary") or {}
    depts_updated = int(rs.get("eligible_count", 0)) + int(rs.get("provisional_count", 0))
    return {
        **raw,
        "evaluated_grievances": raw.get("tickets_scanned", 0),
        "transactions_created": len(raw.get("tx_ids") or []),
        "departments_updated": depts_updated,
        "skipped_reason": raw.get("message") if raw.get("configuration_required") else None,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/reconcile")
def reconcile_route(
    period_id: str | None = Query(default=None),
    _staff: User = Depends(require_roles(Role.ADMIN, Role.SUPERVISOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = _run(lambda: svc.reconcile_department_ledger(db, period_id=period_id))
    discrepancies = list(raw.get("discrepancies") or [])
    dept_names = _dept_name_map(db)
    return {
        "ok": len(discrepancies) == 0,
        "checked_at": raw.get("checked_at") or datetime.now(timezone.utc).isoformat(),
        "departments_checked": raw.get("checked_count", 0),
        "transactions_checked": sum(int(d.get("tx_count") or 0) for d in (raw.get("departments") or [])),
        "mismatches": [
            {
                "department_id": d.get("department_id"),
                "department_name": dept_names.get(str(d.get("department_id") or ""), d.get("department_id")),
                "period_id": d.get("period_id"),
                "stored_score_bp": d.get("snapshot_score_bp"),
                "ledger_score_bp": d.get("ledger_score_bp"),
                "difference_bp": d.get("diff_bp"),
            }
            for d in discrepancies
        ],
    }


@router.get("/departments/{department_id}/ai-insight")
def get_ai_insight(
    department_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _check_dept_access(user, department_id)
    raw = _run(lambda: svc.generate_ai_accountability_insight(db, department_id))
    return {
        **raw,
        "summary": raw.get("insight"),
        "key_drivers": list(raw.get("highlights") or []),
        "recommendations": [],
        "data_gaps": list(raw.get("caveats") or []),
        "unverified": bool(raw.get("ai_generated")),
    }


@router.get("/data-sources")
def list_data_sources(
    _user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(ImpactDataSource).order_by(desc(ImpactDataSource.created_at)).all()
    items = [
        {
            "source_id": r.source_id,
            "name": r.name,
            "source_type": r.source_type,
            "reference": r.reference,
            "url": r.reference if str(r.reference or "").startswith(("http://", "https://")) else None,
            "geographic_coverage": r.geographic_coverage,
            "coverage": r.geographic_coverage,
            "collection_date": r.collection_date,
            "retrieval_date": r.retrieval_date,
            "status": r.verification_status,
            "verification_status": r.verification_status,
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return {"data_sources": items, "sources": items}


@router.post("/data-sources", status_code=status.HTTP_201_CREATED)
def create_data_source(
    body: DataSourceCreateRequest,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ref = (body.reference or body.url or body.name).strip()
    cov = (body.geographic_coverage or body.coverage or "").strip()
    row = ImpactDataSource(
        source_id=f"IDS-{uuid.uuid4().hex[:10].upper()}",
        name=body.name.strip(),
        source_type=body.source_type.strip().upper(),
        reference=ref,
        geographic_coverage=cov,
        collection_date=body.collection_date,
        retrieval_date=datetime.now(timezone.utc).date().isoformat(),
        verification_status=body.verification_status.strip().upper(),
        notes=body.notes.strip(),
        registered_by=admin.user_id,
    )
    db.add(row)
    db.commit()
    return {
        "source_id": row.source_id,
        "name": row.name,
        "status": row.verification_status,
        "verification_status": row.verification_status,
        "coverage": row.geographic_coverage,
        "url": row.reference if str(row.reference or "").startswith(("http://", "https://")) else None,
    }
