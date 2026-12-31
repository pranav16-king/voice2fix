"""Precision Decimal Department Accountability Engine & Immutable Score Ledger.

All authoritative scores and point transactions use exact integer hundredths
(`bp`, where 10000 == 100.00 and 1 == 0.01) and `decimal.Decimal` arithmetic.
Zero binary float math is used in any score calculation.
Zero fake rates, zero fake rankings, zero fabricated zeros when data is missing.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import Any

from app.core.llm import get_llm_client
from app.core.mongo import next_sequence
from app.core.mongo_orm import DuplicateRecordError, Session, coerce_utc_datetime, utc_now
from app.db.models import (
    DelayAttribution,
    Department,
    DepartmentRankingSnapshot,
    DepartmentScoreSnapshot,
    EvaluationPeriod,
    GrievanceImpactAssessment,
    ScoreReviewRequest,
    ScoreTransaction,
    ScoringPolicy,
    Ticket,
    WorkOrder,
    WorkOrderDependency,
)
from app.services.civic_impact import (
    ALLOWED_IMPACT_UNITS,
    assess_grievance_impact,
    format_inr,
    serialize_impact_assessment,
)

BP_SCALE = Decimal("100")

ROUNDING_MAP: dict[str, str] = {
    "ROUND_HALF_UP": ROUND_HALF_UP,
    "ROUND_DOWN": ROUND_DOWN,
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
}

DELAY_UNIT_SECONDS: dict[str, Decimal] = {
    "MINUTE": Decimal("60"),
    "HOUR": Decimal("3600"),
    "DAY": Decimal("86400"),
}

_VERIFIED_WO_STATUSES: frozenset[str] = frozenset({"VERIFIED", "RESOLVED", "COMPLETED"})
_CLOSED_OR_CANCELLED_WO_STATUSES: frozenset[str] = frozenset({"CANCELLED", "WAIVED"})
_ALLOWED_EVENT_TYPES: frozenset[str] = frozenset({
    "PERIOD_INIT",
    "DEDUCTION",
    "REWARD",
    "RESTORATION",
    "REVERSAL",
    "CORRECTION",
})
_ALLOWED_REVIEW_DECISIONS: frozenset[str] = frozenset({"APPROVED", "REJECTED"})

_LEDGER_LOCK = threading.RLock()


class AccountabilityError(Exception):
    """Domain error carrying an HTTP-ready status code and optional structured details."""

    def __init__(self, message: str, status_code: int = 400, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = str(message)
        self.status_code = int(status_code)
        self.details = dict(details or {})


# ---------------------------------------------------------------------------
# Exact Precision Helpers (zero binary float math)
# ---------------------------------------------------------------------------


def bp_to_str(bp: int) -> str:
    """Format integer basis points (10000 -> '100.00', -1 -> '-0.01') using integer math."""
    val = int(bp)
    sign = "-" if val < 0 else ""
    whole, frac = divmod(abs(val), 100)
    return f"{sign}{whole}.{frac:02d}"


def _parse_exact_decimal(value: Decimal | int | str, field_name: str = "value") -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise AccountabilityError(
            f"'{field_name}' must be a Decimal, integer, or decimal string (binary float disallowed).",
            422,
        )
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise AccountabilityError(f"'{field_name}' must be a non-empty decimal string.", 422)
        try:
            dec = Decimal(raw)
        except InvalidOperation as exc:
            raise AccountabilityError(f"'{field_name}' is not a valid decimal: {value!r}.", 422) from exc
    else:
        raise AccountabilityError(f"Unsupported type for '{field_name}': {type(value).__name__}.", 422)
    if not dec.is_finite():
        raise AccountabilityError(f"'{field_name}' must be finite.", 422)
    return dec


def _parse_policy_decimal(value: Any) -> Decimal | None:
    """Strict decimal parser for policy validation (accepts Decimal/int/str only, rejects bool/float)."""
    if isinstance(value, bool) or isinstance(value, float) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        try:
            d = Decimal(raw)
            return d if d.is_finite() else None
        except InvalidOperation:
            return None
    return None


def decimal_to_bp(value: Decimal | int | str, rounding_mode: str = "ROUND_HALF_UP") -> int:
    """Convert an exact Decimal/int/str point quantity into integer hundredths (`bp`)."""
    mode = str(rounding_mode or "ROUND_HALF_UP").strip().upper()
    if mode not in ROUNDING_MAP:
        raise AccountabilityError(f"Invalid rounding_mode '{rounding_mode}'.", 422)
    dec = _parse_exact_decimal(value, "value")
    scaled = (dec * BP_SCALE).quantize(Decimal("1"), rounding=ROUNDING_MAP[mode])
    return int(scaled)


def _iso(val: Any) -> str | None:
    dt = coerce_utc_datetime(val)
    return dt.isoformat() if dt is not None else None


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


def serialize_policy(row: ScoringPolicy) -> dict[str, Any]:
    return {
        "policy_id": row.policy_id,
        "version": int(row.version),
        "label": row.label,
        "status": row.status,
        "is_active": bool(row.is_active),
        "base_score_bp": int(row.base_score_bp),
        "base_score_str": bp_to_str(row.base_score_bp),
        "max_score_bp": int(row.max_score_bp),
        "max_score_str": bp_to_str(row.max_score_bp),
        "min_score_bp": int(row.min_score_bp),
        "min_score_str": bp_to_str(row.min_score_bp),
        "precision_bp": int(row.precision_bp),
        "rounding_mode": row.rounding_mode,
        "delay_unit": row.delay_unit,
        "rates": dict(row.rates_json or {}),
        "severity_multipliers": dict(row.severity_multipliers_json or {}),
        "workload_config": dict(row.workload_config_json or {}),
        "positive_rules": dict(row.positive_rules_json or {}),
        "ranking_config": dict(row.ranking_config_json or {}),
        "impact_rules": dict(row.impact_rules_json or {}),
        "notification_thresholds": dict(row.notification_thresholds_json or {}),
        "approved_by": row.approved_by,
        "approved_at": _iso(row.approved_at),
        "created_by": row.created_by,
        "created_at": _iso(row.created_at),
    }


def serialize_attribution(row: DelayAttribution) -> dict[str, Any]:
    return {
        "attribution_id": row.attribution_id,
        "ticket_id": row.ticket_id,
        "work_order_id": row.work_order_id,
        "primary_department_id": row.primary_department_id,
        "supporting_department_ids": list(row.supporting_department_ids_json or []),
        "blocking_department_id": row.blocking_department_id,
        "blocking_work_order_id": row.blocking_work_order_id,
        "ready_at": _iso(row.ready_at),
        "sla_deadline": _iso(row.sla_deadline),
        "overdue_seconds": int(row.overdue_seconds or 0),
        "blocked_seconds": int(row.blocked_seconds or 0),
        "attributable_delay_seconds": int(row.attributable_delay_seconds or 0),
        "responsibility_factor_str": row.responsibility_factor_str,
        "attribution_status": row.attribution_status,
        "evidence_refs": list(row.evidence_refs_json or []),
        "reason": row.reason,
        "decided_by": row.decided_by,
        "idempotency_key": row.idempotency_key,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def serialize_transaction(row: ScoreTransaction) -> dict[str, Any]:
    return {
        "tx_id": row.tx_id,
        "department_id": row.department_id,
        "period_id": row.period_id,
        "grievance_id": row.grievance_id,
        "work_order_id": row.work_order_id,
        "event_type": row.event_type,
        "category": row.category,
        "requested_delta_bp": int(row.requested_delta_bp),
        "requested_delta_str": bp_to_str(row.requested_delta_bp),
        "effective_delta_bp": int(row.effective_delta_bp),
        "effective_delta_str": bp_to_str(row.effective_delta_bp),
        "score_before_bp": int(row.score_before_bp),
        "score_before_str": bp_to_str(row.score_before_bp),
        "score_after_bp": int(row.score_after_bp),
        "score_after_str": bp_to_str(row.score_after_bp),
        "formula": row.formula,
        "inputs": dict(row.inputs_json or {}),
        "rate_str": row.rate_str,
        "attributable_delay_seconds": int(row.attributable_delay_seconds or 0),
        "severity_multiplier_str": row.severity_multiplier_str,
        "workload_factor_str": row.workload_factor_str,
        "responsibility_factor_str": row.responsibility_factor_str,
        "unrounded_result_str": row.unrounded_result_str,
        "rounding_method": row.rounding_method,
        "evidence_refs": list(row.evidence_refs_json or []),
        "scoring_policy_version": row.scoring_policy_version,
        "sla_policy_version": row.sla_policy_version,
        "trigger_event_id": row.trigger_event_id,
        "effective_at": _iso(row.effective_at),
        "actor_type": row.actor_type,
        "actor_id": row.actor_id,
        "verification_status": row.verification_status,
        "approval_status": row.approval_status,
        "idempotency_key": row.idempotency_key,
        "reverses_tx_id": row.reverses_tx_id,
        "explanation": row.explanation,
        "breakdown": dict(row.breakdown_json or {}),
        "created_at": _iso(row.created_at),
    }


def serialize_snapshot(row: DepartmentScoreSnapshot) -> dict[str, Any]:
    return {
        "snapshot_id": row.snapshot_id,
        "department_id": row.department_id,
        "period_id": row.period_id,
        "opening_score_bp": int(row.opening_score_bp),
        "opening_score_str": bp_to_str(row.opening_score_bp),
        "current_score_bp": int(row.current_score_bp),
        "current_score_str": bp_to_str(row.current_score_bp),
        "total_deducted_bp": int(row.total_deducted_bp),
        "total_deducted_str": bp_to_str(row.total_deducted_bp),
        "total_restored_bp": int(row.total_restored_bp),
        "total_restored_str": bp_to_str(row.total_restored_bp),
        "total_rewards_bp": int(row.total_rewards_bp),
        "total_rewards_str": bp_to_str(row.total_rewards_bp),
        "total_adjustments_bp": int(row.total_adjustments_bp),
        "total_adjustments_str": bp_to_str(row.total_adjustments_bp),
        "net_change_bp": int(row.net_change_bp),
        "net_change_str": bp_to_str(row.net_change_bp),
        "evaluated_wo_count": int(row.evaluated_wo_count or 0),
        "on_time_wo_count": int(row.on_time_wo_count or 0),
        "sla_compliance_pct_str": row.sla_compliance_pct_str,
        "attributable_overdue_seconds": int(row.attributable_overdue_seconds or 0),
        "incorrect_closure_count": int(row.incorrect_closure_count or 0),
        "pending_attribution_count": int(row.pending_attribution_count or 0),
        "verified_population": row.verified_population,
        "estimated_population": row.estimated_population,
        "attributable_impact_paise": row.attributable_impact_paise,
        "attributable_impact_inr": format_inr(row.attributable_impact_paise),
        "is_evaluated": bool(row.is_evaluated),
        "ranking_eligibility": row.ranking_eligibility,
        "last_tx_id": row.last_tx_id,
        "reconciled_at": _iso(row.reconciled_at),
        "updated_at": _iso(row.updated_at),
    }


def serialize_review(row: ScoreReviewRequest) -> dict[str, Any]:
    return {
        "review_id": row.review_id,
        "tx_id": row.tx_id,
        "department_id": row.department_id,
        "grievance_id": row.grievance_id,
        "work_order_id": row.work_order_id,
        "requested_by": row.requested_by,
        "requested_role": row.requested_role,
        "reason": row.reason,
        "evidence_refs": list(row.evidence_refs_json or []),
        "status": row.status,
        "decided_by": row.decided_by,
        "decision_note": row.decision_note,
        "compensating_tx_id": row.compensating_tx_id,
        "decided_at": _iso(row.decided_at),
        "created_at": _iso(row.created_at),
    }


# ---------------------------------------------------------------------------
# Scoring Policy Management
# ---------------------------------------------------------------------------


def validate_scoring_policy(policy_dict: dict[str, Any]) -> list[str]:
    """Validate scoring policy fields strictly; returns a list of errors (empty == valid)."""
    errors: list[str] = []
    if not isinstance(policy_dict, dict):
        return ["Policy payload must be a JSON object."]

    min_bp = policy_dict.get("min_score_bp", 0)
    max_bp = policy_dict.get("max_score_bp", 10000)
    base_bp = policy_dict.get("base_score_bp", 10000)
    precision_bp = policy_dict.get("precision_bp", 1)

    if isinstance(min_bp, bool) or not isinstance(min_bp, int) or min_bp < 0:
        errors.append("min_score_bp must be a non-negative integer.")
    if isinstance(max_bp, bool) or not isinstance(max_bp, int) or max_bp <= 0:
        errors.append("max_score_bp must be a positive integer.")
    if isinstance(base_bp, bool) or not isinstance(base_bp, int):
        errors.append("base_score_bp must be an integer.")
    if (
        isinstance(min_bp, int)
        and isinstance(max_bp, int)
        and isinstance(base_bp, int)
        and not isinstance(min_bp, bool)
        and not isinstance(max_bp, bool)
        and not isinstance(base_bp, bool)
    ):
        if min_bp >= max_bp:
            errors.append("min_score_bp must be strictly less than max_score_bp.")
        if not (min_bp <= base_bp <= max_bp):
            errors.append("base_score_bp must lie within [min_score_bp, max_score_bp].")

    if isinstance(precision_bp, bool) or not isinstance(precision_bp, int) or precision_bp < 1 or 100 % precision_bp != 0:
        errors.append("precision_bp must be a positive divisor of 100 (default 1 == 0.01 points).")

    rounding_mode = str(policy_dict.get("rounding_mode", "ROUND_HALF_UP")).strip().upper()
    if rounding_mode not in ROUNDING_MAP:
        errors.append(f"rounding_mode must be one of {sorted(ROUNDING_MAP)}.")

    delay_unit = str(policy_dict.get("delay_unit", "HOUR")).strip().upper()
    if delay_unit not in DELAY_UNIT_SECONDS:
        errors.append(f"delay_unit must be one of {sorted(DELAY_UNIT_SECONDS)}.")

    rates = policy_dict.get("rates_json", policy_dict.get("rates", {}))
    if not isinstance(rates, dict):
        errors.append("rates_json must be a dictionary of rule_key -> decimal string.")
    else:
        for key, raw in rates.items():
            dec = _parse_policy_decimal(raw)
            if dec is None:
                errors.append(f"rates_json['{key}'] must be a valid finite decimal string (not float/bool).")
            elif dec < 0:
                errors.append(f"rates_json['{key}'] cannot be negative ({raw!r}).")

    multipliers = policy_dict.get("severity_multipliers_json", policy_dict.get("severity_multipliers", {}))
    if not isinstance(multipliers, dict):
        errors.append("severity_multipliers_json must be a dictionary of severity -> decimal string.")
    else:
        for key, raw in multipliers.items():
            dec = _parse_policy_decimal(raw)
            if dec is None:
                errors.append(f"severity_multipliers_json['{key}'] must be a valid finite decimal string.")
            elif dec <= 0 or dec > Decimal("10"):
                errors.append(f"severity_multipliers_json['{key}'] must be > 0 and <= 10 (got {raw!r}).")

    workload_cfg = policy_dict.get("workload_config_json", policy_dict.get("workload_config", {}))
    if workload_cfg:
        if not isinstance(workload_cfg, dict):
            errors.append("workload_config_json must be a dictionary.")
        else:
            if "enabled" in workload_cfg and not isinstance(workload_cfg["enabled"], bool):
                errors.append("workload_config_json.enabled must be a boolean.")
            if "baseline_count" in workload_cfg:
                bc = workload_cfg["baseline_count"]
                if isinstance(bc, bool) or not isinstance(bc, int) or bc < 1:
                    errors.append("workload_config_json.baseline_count must be an integer >= 1.")
            min_f = _parse_policy_decimal(workload_cfg.get("min_factor", "1"))
            max_f = _parse_policy_decimal(workload_cfg.get("max_factor", "1"))
            if "min_factor" in workload_cfg and (min_f is None or min_f <= 0 or min_f > Decimal("10")):
                errors.append("workload_config_json.min_factor must be > 0 and <= 10.")
            if "max_factor" in workload_cfg and (max_f is None or max_f <= 0 or max_f > Decimal("10")):
                errors.append("workload_config_json.max_factor must be > 0 and <= 10.")
            if min_f is not None and max_f is not None and min_f > max_f:
                errors.append("workload_config_json.min_factor cannot exceed max_factor.")

    positive_rules = policy_dict.get("positive_rules_json", policy_dict.get("positive_rules", {}))
    if positive_rules:
        if not isinstance(positive_rules, dict):
            errors.append("positive_rules_json must be a dictionary.")
        else:
            for key, val in positive_rules.items():
                if isinstance(val, dict):
                    for sub_k in ("points_str", "rate_str", "max_bp"):
                        if sub_k in val and val[sub_k] is not None:
                            d = _parse_policy_decimal(val[sub_k])
                            if d is None or d < 0:
                                errors.append(f"positive_rules_json['{key}']['{sub_k}'] must be a non-negative decimal string/int.")
                else:
                    d = _parse_policy_decimal(val)
                    if d is None or d < 0:
                        errors.append(f"positive_rules_json['{key}'] must be a non-negative decimal string or object.")

    ranking_cfg = policy_dict.get("ranking_config_json", policy_dict.get("ranking_config", {}))
    if ranking_cfg:
        if not isinstance(ranking_cfg, dict):
            errors.append("ranking_config_json must be a dictionary.")
        elif "min_evaluated_work_orders" in ranking_cfg:
            mew = ranking_cfg["min_evaluated_work_orders"]
            if isinstance(mew, bool) or not isinstance(mew, int) or mew < 1:
                errors.append("ranking_config_json.min_evaluated_work_orders must be an integer >= 1.")

    impact_rules = policy_dict.get("impact_rules_json", policy_dict.get("impact_rules", {}))
    if impact_rules:
        if not isinstance(impact_rules, dict):
            errors.append("impact_rules_json must be a dictionary.")
        else:
            for key, rule in impact_rules.items():
                if not isinstance(rule, dict):
                    errors.append(f"impact_rules_json['{key}'] must be an object.")
                    continue
                if str(rule.get("currency") or "").strip().upper() != "INR":
                    errors.append(f"impact_rules_json['{key}'].currency must be 'INR'.")
                if not str(rule.get("source_ref") or "").strip():
                    errors.append(f"impact_rules_json['{key}'].source_ref is required.")
                if str(rule.get("unit") or "").strip().upper() not in ALLOWED_IMPACT_UNITS:
                    errors.append(f"impact_rules_json['{key}'].unit must be one of {sorted(ALLOWED_IMPACT_UNITS)}.")
                rp = rule.get("rate_paise_per_unit")
                ri = rule.get("rate_inr_per_unit")
                if rp is None and ri is None:
                    errors.append(f"impact_rules_json['{key}'] requires rate_paise_per_unit or rate_inr_per_unit.")
                else:
                    dec = _parse_policy_decimal(rp if rp is not None else ri)
                    if dec is None or dec < 0:
                        errors.append(f"impact_rules_json['{key}'] rate must be a non-negative decimal string/int.")

    thresholds = policy_dict.get("notification_thresholds_json", policy_dict.get("notification_thresholds", {}))
    if thresholds and not isinstance(thresholds, dict):
        errors.append("notification_thresholds_json must be a dictionary.")

    return errors


def get_active_scoring_policy(db: Session) -> ScoringPolicy | None:
    """Return the active APPROVED ScoringPolicy, or None honestly if unconfigured."""
    rows = (
        db.query(ScoringPolicy)
        .filter(ScoringPolicy.status == "APPROVED", ScoringPolicy.is_active == True)  # noqa: E712
        .order_by(ScoringPolicy.version.desc())
        .all()
    )
    return rows[0] if rows else None


def ensure_default_period(db: Session, *, now: datetime | None = None) -> EvaluationPeriod:
    """Return the open UTC EvaluationPeriod containing `now`, creating the current month if needed."""
    now_dt = coerce_utc_datetime(now) or utc_now()
    open_periods = (
        db.query(EvaluationPeriod)
        .filter(EvaluationPeriod.status == "OPEN")
        .order_by(EvaluationPeriod.starts_at.desc())
        .all()
    )
    for p in open_periods:
        ps = coerce_utc_datetime(p.starts_at)
        pe = coerce_utc_datetime(p.ends_at)
        if ps is not None and pe is not None and ps <= now_dt < pe:
            return p

    month_start = datetime(now_dt.year, now_dt.month, 1, 0, 0, 0, tzinfo=timezone.utc)
    if now_dt.month == 12:
        month_end = datetime(now_dt.year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    else:
        month_end = datetime(now_dt.year, now_dt.month + 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    period_id = f"PERIOD-{now_dt.year:04d}-{now_dt.month:02d}"
    existing = db.get(EvaluationPeriod, period_id)
    if existing is not None:
        return existing

    period = EvaluationPeriod(
        period_id=period_id,
        label=f"{now_dt.year:04d}-{now_dt.month:02d} Evaluation Period",
        starts_at=month_start,
        ends_at=month_end,
        status="OPEN",
        created_at=now_dt,
    )
    try:
        db.add(period)
        db.flush()
    except DuplicateRecordError:
        db.rollback()
        existing = db.get(EvaluationPeriod, period_id)
        if existing is not None:
            return existing
        raise
    return period


def create_scoring_policy_draft(db: Session, payload: dict[str, Any], actor: str) -> ScoringPolicy:
    """Validate and store a new DRAFT ScoringPolicy without activating it."""
    errors = validate_scoring_policy(payload)
    if errors:
        raise AccountabilityError(
            "Invalid scoring policy configuration.",
            422,
            details={"errors": errors},
        )

    existing_all = db.query(ScoringPolicy).order_by(ScoringPolicy.version.desc()).all()
    next_version = (int(existing_all[0].version) + 1) if existing_all else 1

    policy = ScoringPolicy(
        policy_id=f"SPOL-V{next_version}-{uuid.uuid4().hex[:6].upper()}",
        version=next_version,
        label=str(payload.get("label") or f"Policy v{next_version}").strip()[:160],
        status="DRAFT",
        is_active=False,
        base_score_bp=int(payload.get("base_score_bp", 10000)),
        max_score_bp=int(payload.get("max_score_bp", 10000)),
        min_score_bp=int(payload.get("min_score_bp", 0)),
        precision_bp=int(payload.get("precision_bp", 1)),
        rounding_mode=str(payload.get("rounding_mode", "ROUND_HALF_UP")).strip().upper(),
        delay_unit=str(payload.get("delay_unit", "HOUR")).strip().upper(),
        rates_json={str(k): str(v) for k, v in dict(payload.get("rates_json", payload.get("rates", {}))).items()},
        severity_multipliers_json={
            str(k).upper(): str(v)
            for k, v in dict(payload.get("severity_multipliers_json", payload.get("severity_multipliers", {}))).items()
        },
        workload_config_json=dict(payload.get("workload_config_json", payload.get("workload_config", {}))),
        positive_rules_json=dict(payload.get("positive_rules_json", payload.get("positive_rules", {}))),
        ranking_config_json=dict(payload.get("ranking_config_json", payload.get("ranking_config", {}))),
        impact_rules_json=dict(payload.get("impact_rules_json", payload.get("impact_rules", {}))),
        notification_thresholds_json=dict(
            payload.get("notification_thresholds_json", payload.get("notification_thresholds", {}))
        ),
        created_by=str(actor or "SYSTEM"),
        created_at=utc_now(),
    )
    db.add(policy)
    db.flush()
    return policy


def activate_scoring_policy(db: Session, version: int, actor: str) -> ScoringPolicy:
    """Approve and activate a scoring policy version, retiring any previously active version."""
    target = db.query(ScoringPolicy).filter(ScoringPolicy.version == int(version)).first()
    if target is None:
        raise AccountabilityError(f"Scoring policy version {version} not found.", 404)

    if target.status == "APPROVED" and target.is_active:
        return target

    errors = validate_scoring_policy(
        {
            "base_score_bp": target.base_score_bp,
            "max_score_bp": target.max_score_bp,
            "min_score_bp": target.min_score_bp,
            "precision_bp": target.precision_bp,
            "rounding_mode": target.rounding_mode,
            "delay_unit": target.delay_unit,
            "rates_json": target.rates_json,
            "severity_multipliers_json": target.severity_multipliers_json,
            "workload_config_json": target.workload_config_json,
            "positive_rules_json": target.positive_rules_json,
            "ranking_config_json": target.ranking_config_json,
            "impact_rules_json": target.impact_rules_json,
            "notification_thresholds_json": target.notification_thresholds_json,
        }
    )
    if errors:
        raise AccountabilityError("Cannot activate invalid scoring policy.", 422, details={"errors": errors})

    now_dt = utc_now()
    active_others = (
        db.query(ScoringPolicy)
        .filter(ScoringPolicy.is_active == True)  # noqa: E712
        .all()
    )
    for other in active_others:
        if other.policy_id != target.policy_id:
            other.is_active = False
            if other.status == "APPROVED":
                other.status = "RETIRED"

    target.status = "APPROVED"
    target.is_active = True
    target.approved_by = str(actor or "SYSTEM")
    target.approved_at = now_dt
    db.flush()
    return target


# ---------------------------------------------------------------------------
# Snapshot & Atomic Immutable Ledger Engine
# ---------------------------------------------------------------------------


def _ensure_department_snapshot(
    db: Session,
    department_id: str,
    period_id: str,
    *,
    opening_score_bp: int = 10000,
) -> DepartmentScoreSnapshot:
    snap = (
        db.query(DepartmentScoreSnapshot)
        .filter(
            DepartmentScoreSnapshot.department_id == department_id,
            DepartmentScoreSnapshot.period_id == period_id,
        )
        .first()
    )
    if snap is not None:
        return snap
    now_dt = utc_now()
    snap = DepartmentScoreSnapshot(
        snapshot_id=f"DSN-{uuid.uuid4().hex[:12].upper()}",
        department_id=department_id,
        period_id=period_id,
        opening_score_bp=int(opening_score_bp),
        current_score_bp=int(opening_score_bp),
        total_deducted_bp=0,
        total_restored_bp=0,
        total_rewards_bp=0,
        total_adjustments_bp=0,
        net_change_bp=0,
        evaluated_wo_count=0,
        on_time_wo_count=0,
        sla_compliance_pct_str=None,
        attributable_overdue_seconds=0,
        incorrect_closure_count=0,
        pending_attribution_count=0,
        verified_population=None,
        estimated_population=None,
        attributable_impact_paise=None,
        is_evaluated=False,
        ranking_eligibility="NOT_YET_EVALUATED",
        last_tx_id=None,
        reconciled_at=now_dt,
        updated_at=now_dt,
    )
    db.add(snap)
    db.flush()
    return snap


def record_score_transaction(
    db: Session,
    *,
    department_id: str,
    period_id: str,
    event_type: str,
    requested_delta_bp: int,
    idempotency_key: str,
    category: str = "",
    grievance_id: str | None = None,
    work_order_id: str | None = None,
    formula: str = "",
    inputs_json: dict[str, Any] | None = None,
    rate_str: str | None = None,
    attributable_delay_seconds: int = 0,
    severity_multiplier_str: str | None = None,
    workload_factor_str: str | None = None,
    responsibility_factor_str: str | None = None,
    unrounded_result_str: str | None = None,
    rounding_method: str | None = None,
    evidence_refs_json: list[str] | None = None,
    scoring_policy_version: int | None = None,
    sla_policy_version: str | None = None,
    trigger_event_id: str | None = None,
    effective_at: datetime | None = None,
    actor_type: str = "SYSTEM",
    actor_id: str | None = None,
    verification_status: str = "VERIFIED",
    approval_status: str = "AUTO_POLICY",
    reverses_tx_id: str | None = None,
    explanation: str = "",
    breakdown_json: dict[str, Any] | None = None,
    min_score_bp: int = 0,
    max_score_bp: int = 10000,
    opening_score_bp: int = 10000,
) -> ScoreTransaction:
    """Atomically append an immutable ScoreTransaction and update DepartmentScoreSnapshot.

    Enforces idempotency_key uniqueness and [min_score_bp, max_score_bp] clamping,
    preserving both requested_delta_bp and effective_delta_bp verbatim.
    """
    etype = str(event_type or "").strip().upper()
    if etype not in _ALLOWED_EVENT_TYPES:
        raise AccountabilityError(f"Unsupported event_type '{event_type}'.", 422)
    idem = str(idempotency_key or "").strip()
    if not idem:
        raise AccountabilityError("idempotency_key is required for every ScoreTransaction.", 422)
    if not str(department_id or "").strip():
        raise AccountabilityError("department_id is required.", 422)
    if not str(period_id or "").strip():
        raise AccountabilityError("period_id is required.", 422)

    req_bp = int(requested_delta_bp)
    min_bp = int(min_score_bp)
    max_bp = int(max_score_bp)

    with _LEDGER_LOCK:
        existing = (
            db.query(ScoreTransaction)
            .filter(ScoreTransaction.idempotency_key == idem)
            .first()
        )
        if existing is not None:
            return existing

        snap = _ensure_department_snapshot(
            db, department_id, period_id, opening_score_bp=opening_score_bp
        )
        score_before_bp = int(snap.current_score_bp)
        raw_after_bp = score_before_bp + req_bp
        score_after_bp = max(min_bp, min(max_bp, raw_after_bp))
        effective_delta_bp = score_after_bp - score_before_bp

        now_dt = utc_now()
        eff_dt = coerce_utc_datetime(effective_at) or now_dt
        seq = next_sequence(db.mongo_db, "score_tx")
        tx_id = f"STX-{seq:010d}"

        breakdown = dict(breakdown_json or {})
        breakdown.setdefault("clamped", raw_after_bp != score_after_bp)
        breakdown.setdefault("requested_delta_str", bp_to_str(req_bp))
        breakdown.setdefault("effective_delta_str", bp_to_str(effective_delta_bp))
        breakdown.setdefault("score_before_str", bp_to_str(score_before_bp))
        breakdown.setdefault("score_after_str", bp_to_str(score_after_bp))

        tx = ScoreTransaction(
            tx_id=tx_id,
            department_id=department_id,
            period_id=period_id,
            grievance_id=grievance_id,
            work_order_id=work_order_id,
            event_type=etype,
            category=str(category or ""),
            requested_delta_bp=req_bp,
            effective_delta_bp=effective_delta_bp,
            score_before_bp=score_before_bp,
            score_after_bp=score_after_bp,
            formula=str(formula or ""),
            inputs_json=dict(inputs_json or {}),
            rate_str=rate_str,
            attributable_delay_seconds=int(attributable_delay_seconds or 0),
            severity_multiplier_str=severity_multiplier_str,
            workload_factor_str=workload_factor_str,
            responsibility_factor_str=responsibility_factor_str,
            unrounded_result_str=unrounded_result_str,
            rounding_method=rounding_method,
            evidence_refs_json=list(evidence_refs_json or []),
            scoring_policy_version=scoring_policy_version,
            sla_policy_version=sla_policy_version,
            trigger_event_id=trigger_event_id,
            effective_at=eff_dt,
            actor_type=str(actor_type or "SYSTEM"),
            actor_id=actor_id,
            verification_status=str(verification_status or "VERIFIED"),
            approval_status=str(approval_status or "AUTO_POLICY"),
            idempotency_key=idem,
            reverses_tx_id=reverses_tx_id,
            explanation=str(explanation or ""),
            breakdown_json=breakdown,
            created_at=now_dt,
        )
        try:
            db.add(tx)
            db.flush()
        except DuplicateRecordError:
            db.rollback()
            existing = (
                db.query(ScoreTransaction)
                .filter(ScoreTransaction.idempotency_key == idem)
                .first()
            )
            if existing is not None:
                return existing
            raise

        snap.current_score_bp = score_after_bp
        if etype == "DEDUCTION" and effective_delta_bp < 0:
            snap.total_deducted_bp = int(snap.total_deducted_bp) + abs(effective_delta_bp)
        elif etype == "RESTORATION" and effective_delta_bp > 0:
            snap.total_restored_bp = int(snap.total_restored_bp) + effective_delta_bp
        elif etype == "REWARD" and effective_delta_bp > 0:
            snap.total_rewards_bp = int(snap.total_rewards_bp) + effective_delta_bp
        elif etype in {"REVERSAL", "CORRECTION"}:
            snap.total_adjustments_bp = int(snap.total_adjustments_bp) + effective_delta_bp
        snap.net_change_bp = score_after_bp - int(snap.opening_score_bp)
        snap.last_tx_id = tx.tx_id
        snap.reconciled_at = now_dt
        snap.updated_at = now_dt
        db.flush()
        return tx


# ---------------------------------------------------------------------------
# Workload Fairness & Delay Attribution Engine
# ---------------------------------------------------------------------------


def compute_workload_factor(
    db: Session,
    department_id: str,
    period: EvaluationPeriod,
    policy: ScoringPolicy,
) -> Decimal:
    """Compute bounded workload fairness multiplier W from real DB load counts."""
    cfg = policy.workload_config_json if isinstance(policy.workload_config_json, dict) else {}
    if not cfg.get("enabled"):
        return Decimal("1")

    baseline = int(cfg.get("baseline_count") or 1)
    min_f = _parse_policy_decimal(cfg.get("min_factor")) or Decimal("0.5")
    max_f = _parse_policy_decimal(cfg.get("max_factor")) or Decimal("1.5")

    wos = db.query(WorkOrder).filter(WorkOrder.department_id == department_id).all()
    p_start = coerce_utc_datetime(period.starts_at)
    p_end = coerce_utc_datetime(period.ends_at)
    if wos:
        load_count = sum(
            1
            for w in wos
            if str(w.status or "").upper() not in _CLOSED_OR_CANCELLED_WO_STATUSES
            and (
                p_start is None
                or p_end is None
                or (coerce_utc_datetime(w.created_at) is not None and coerce_utc_datetime(w.created_at) < p_end)  # type: ignore[operator]
            )
        )
    else:
        tks = db.query(Ticket).filter(Ticket.department_id == department_id).all()
        load_count = sum(
            1
            for t in tks
            if str(t.status or "").upper() != "CLOSED"
            and (
                p_end is None
                or (coerce_utc_datetime(t.created_at) is not None and coerce_utc_datetime(t.created_at) < p_end)  # type: ignore[operator]
            )
        )

    if load_count <= 0:
        return Decimal("1")
    raw = Decimal(baseline) / Decimal(load_count)
    clamped = max(min_f, min(max_f, raw))
    return clamped.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def evaluate_delay_attribution(
    db: Session,
    ticket: Ticket,
    *,
    work_order: WorkOrder | None = None,
    now: datetime | None = None,
) -> DelayAttribution:
    """Compute causal delay attribution excluding upstream blocked intervals."""
    now_dt = coerce_utc_datetime(now) or utc_now()
    wo_id = str(work_order.work_order_id) if work_order is not None else None
    idem_key = f"ATTR:{ticket.ticket_id}:{wo_id or 'TICKET'}"

    existing = (
        db.query(DelayAttribution)
        .filter(DelayAttribution.idempotency_key == idem_key)
        .first()
    )
    # Preserve explicit human review decisions (WAIVED / DISPUTED / manually DECIDED).
    if existing is not None and existing.decided_by:
        return existing

    dept_id = str(
        (work_order.department_id if work_order is not None else ticket.department_id) or ""
    ).strip()
    deadline = coerce_utc_datetime(
        work_order.due_at if work_order is not None and work_order.due_at else ticket.sla_deadline
    )

    if work_order is not None:
        wo_status = str(work_order.status or "").strip().upper()
        if wo_status in _VERIFIED_WO_STATUSES:
            end_dt = (
                coerce_utc_datetime(work_order.verified_at)
                or coerce_utc_datetime(work_order.completed_at)
                or coerce_utc_datetime(ticket.resolved_at)
                or now_dt
            )
        else:
            end_dt = coerce_utc_datetime(ticket.resolved_at) or now_dt
        created_dt = coerce_utc_datetime(work_order.created_at) or coerce_utc_datetime(ticket.created_at) or end_dt
    else:
        wo_status = ""
        end_dt = coerce_utc_datetime(ticket.resolved_at) or coerce_utc_datetime(ticket.closed_at) or now_dt
        created_dt = coerce_utc_datetime(ticket.created_at) or end_dt

    blocking_dept_id: str | None = None
    blocking_wo_id: str | None = None
    supporting_depts: list[str] = []
    ready_at: datetime | None = created_dt
    overdue_seconds = 0
    blocked_seconds = 0
    attributable_seconds = 0
    resp_factor = Decimal("1")
    status = "ATTRIBUTED"
    reason = ""
    evidence_refs: list[str] = [f"ticket:{ticket.ticket_id}"]
    if wo_id:
        evidence_refs.append(f"work_order:{wo_id}")

    if not dept_id:
        status = "PENDING_ATTRIBUTION_REVIEW"
        reason = "No responsible department assigned."
        resp_factor = Decimal("0")
    elif wo_id and wo_status in _CLOSED_OR_CANCELLED_WO_STATUSES:
        status = "WAIVED"
        reason = f"Work order status is {wo_status}."
        resp_factor = Decimal("0")
    elif ticket.sla_paused_at is not None and ticket.resolved_at is None:
        paused_at = coerce_utc_datetime(ticket.sla_paused_at)
        if deadline is not None:
            ref_end = paused_at if (paused_at is not None and paused_at < end_dt) else end_dt
            overdue_seconds = max(0, int((end_dt - deadline).total_seconds()))
            blocked_seconds = max(0, int((end_dt - max(deadline, ref_end)).total_seconds()))
            attributable_seconds = max(0, overdue_seconds - blocked_seconds)
        status = "BLOCKED_EXTERNAL"
        reason = "SLA is currently paused awaiting external input."
        resp_factor = Decimal("0")
    elif deadline is None:
        status = "PENDING_ATTRIBUTION_REVIEW"
        reason = "SLA deadline missing; cannot compute overdue duration."
        resp_factor = Decimal("0")
    elif work_order is not None:
        overdue_seconds = max(0, int((end_dt - deadline).total_seconds()))
        incoming_deps = (
            db.query(WorkOrderDependency)
            .filter(
                WorkOrderDependency.successor_id == work_order.work_order_id,
                WorkOrderDependency.is_mandatory == True,  # noqa: E712
            )
            .all()
        )
        if incoming_deps:
            unmet_pred: WorkOrder | None = None
            pred_release_times: list[datetime] = []
            missing_pred_ts = False
            for dep in incoming_deps:
                pred = db.get(WorkOrder, dep.predecessor_id)
                if pred is None:
                    missing_pred_ts = True
                    continue
                if pred.department_id and pred.department_id != dept_id:
                    supporting_depts.append(str(pred.department_id))
                evidence_refs.append(f"dependency:{dep.dependency_id}")
                pstat = str(pred.status or "").strip().upper()
                if pstat in _CLOSED_OR_CANCELLED_WO_STATUSES:
                    continue
                if pstat not in _VERIFIED_WO_STATUSES:
                    if unmet_pred is None:
                        unmet_pred = pred
                else:
                    rt = coerce_utc_datetime(pred.verified_at) or coerce_utc_datetime(pred.completed_at)
                    if rt is None:
                        missing_pred_ts = True
                    else:
                        pred_release_times.append(rt)

            if unmet_pred is not None or wo_status == "BLOCKED":
                blocker = unmet_pred
                blocking_wo_id = blocker.work_order_id if blocker else None
                blocking_dept_id = blocker.department_id if blocker else None
                blocked_seconds = overdue_seconds
                attributable_seconds = 0
                ready_at = None
                resp_factor = Decimal("0")
                status = "BLOCKED_EXTERNAL"
                reason = (
                    f"Blocked by unmet predecessor work order {blocking_wo_id} ({blocking_dept_id})."
                    if blocking_wo_id
                    else "Work order is currently BLOCKED awaiting upstream dependency."
                )
            elif missing_pred_ts:
                blocked_seconds = 0
                attributable_seconds = 0
                resp_factor = Decimal("0")
                status = "PENDING_ATTRIBUTION_REVIEW"
                reason = "Predecessor work order completion timestamp missing; supervisor review required."
            else:
                if pred_release_times:
                    latest_release = max(pred_release_times)
                    ready_at = max(created_dt, latest_release)
                if ready_at is not None and ready_at > deadline:
                    blocked_seconds = min(
                        overdue_seconds,
                        max(0, int((min(end_dt, ready_at) - deadline).total_seconds())),
                    )
                attributable_seconds = max(0, overdue_seconds - blocked_seconds)
                status = "ATTRIBUTED"
                reason = (
                    f"Excluded {blocked_seconds}s upstream blocked interval before ready_at={_iso(ready_at)}."
                    if blocked_seconds > 0
                    else "No upstream overdue blocking interval; full overdue delay attributed."
                )
        else:
            # Multi-dept grievance with multiple active WOs and zero dependency edges requires review if shared.
            sibling_wos = (
                db.query(WorkOrder)
                .filter(WorkOrder.ticket_id == ticket.ticket_id)
                .all()
            )
            other_depts = sorted({
                str(w.department_id)
                for w in sibling_wos
                if w.work_order_id != work_order.work_order_id
                and str(w.status or "").upper() not in _CLOSED_OR_CANCELLED_WO_STATUSES
                and w.department_id
                and w.department_id != dept_id
            })
            if str(ticket.grievance_type or "").upper() in {"MULTI", "MULTI_DEPARTMENT"} and other_depts and work_order.issue_id is None:
                supporting_depts.extend(other_depts)
                status = "PENDING_ATTRIBUTION_REVIEW"
                attributable_seconds = 0
                resp_factor = Decimal("0")
                reason = "Multi-department shared work order without explicit dependency or issue split; requires human attribution review."
            else:
                attributable_seconds = overdue_seconds
                status = "ATTRIBUTED"
                reason = (
                    "Within SLA deadline; zero overdue delay."
                    if overdue_seconds == 0
                    else f"Direct attributable delay of {overdue_seconds}s past SLA deadline."
                )
    else:
        overdue_seconds = max(0, int((end_dt - deadline).total_seconds()))
        if str(ticket.grievance_type or "").upper() in {"MULTI", "MULTI_DEPARTMENT"}:
            status = "PENDING_ATTRIBUTION_REVIEW"
            attributable_seconds = 0
            resp_factor = Decimal("0")
            reason = "Multi-department ticket evaluated without a specific work order; requires human attribution review."
        else:
            attributable_seconds = overdue_seconds
            status = "ATTRIBUTED"
            reason = (
                "Within SLA deadline; zero overdue delay."
                if overdue_seconds == 0
                else f"Direct attributable delay of {overdue_seconds}s past SLA deadline."
            )

    if existing is None:
        row = DelayAttribution(
            attribution_id=f"DAT-{uuid.uuid4().hex[:12].upper()}",
            idempotency_key=idem_key,
            created_at=now_dt,
        )
        db.add(row)
    else:
        row = existing

    row.ticket_id = ticket.ticket_id
    row.work_order_id = wo_id
    row.primary_department_id = dept_id
    row.supporting_department_ids_json = list(dict.fromkeys(supporting_depts))
    row.blocking_department_id = blocking_dept_id
    row.blocking_work_order_id = blocking_wo_id
    row.ready_at = ready_at
    row.sla_deadline = deadline
    row.overdue_seconds = int(overdue_seconds)
    row.blocked_seconds = int(blocked_seconds)
    row.attributable_delay_seconds = int(attributable_seconds)
    row.responsibility_factor_str = str(resp_factor)
    row.attribution_status = status
    row.evidence_refs_json = list(dict.fromkeys(evidence_refs))
    row.reason = reason
    row.updated_at = now_dt
    db.flush()
    return row


# ---------------------------------------------------------------------------
# Incremental Delay Deduction & Reversals
# ---------------------------------------------------------------------------


def _resolve_delay_rate(policy: ScoringPolicy, ticket: Ticket) -> tuple[Decimal | None, str | None]:
    rates = policy.rates_json if isinstance(policy.rates_json, dict) else {}
    for key in (
        f"SLA_DELAY:{ticket.category_id}",
        f"SLA_DELAY:{ticket.category}",
        "SLA_DELAY",
        "default",
    ):
        if key in rates and rates[key] is not None:
            dec = _parse_policy_decimal(rates[key])
            if dec is not None and dec >= 0:
                return dec, key
    return None, None


def apply_incremental_delay_deduction(
    db: Session,
    *,
    ticket: Ticket,
    work_order: WorkOrder | None = None,
    attribution: DelayAttribution,
    policy: ScoringPolicy,
    period: EvaluationPeriod | None = None,
    now: datetime | None = None,
) -> ScoreTransaction | None:
    """Apply P_deduction = D * R * S * A * W strictly as the incremental delta >= 1 bp (0.01 pt)."""
    if policy.status != "APPROVED" or not policy.is_active:
        raise AccountabilityError("An APPROVED active scoring policy is required for deductions.", 409)

    if str(attribution.attribution_status or "").upper() != "ATTRIBUTED":
        return None
    attr_secs = int(attribution.attributable_delay_seconds or 0)
    if attr_secs <= 0:
        return None

    dept_id = str(attribution.primary_department_id or "").strip()
    if not dept_id:
        return None

    now_dt = coerce_utc_datetime(now) or utc_now()
    eff_period = period or ensure_default_period(db, now=now_dt)

    rate_dec, rate_key = _resolve_delay_rate(policy, ticket)
    if rate_dec is None or rate_dec == 0:
        return None

    unit_seconds = DELAY_UNIT_SECONDS.get(str(policy.delay_unit or "HOUR").upper(), Decimal("3600"))
    D = Decimal(attr_secs) / unit_seconds

    sev_key = str(ticket.priority_band or ticket.urgency or "MEDIUM").strip().upper()
    sev_map = policy.severity_multipliers_json if isinstance(policy.severity_multipliers_json, dict) else {}
    S = _parse_policy_decimal(sev_map.get(sev_key)) or Decimal("1")

    A = _parse_exact_decimal(attribution.responsibility_factor_str or "1", "responsibility_factor_str")
    A = max(Decimal("0"), min(Decimal("1"), A))
    if A == 0:
        return None

    W = compute_workload_factor(db, dept_id, eff_period, policy)

    unrounded_pts = D * rate_dec * S * A * W
    target_total_bp = decimal_to_bp(unrounded_pts, policy.rounding_mode)
    if target_total_bp < 1:
        return None

    wo_id = str(work_order.work_order_id) if work_order is not None else attribution.work_order_id
    all_dept_txs = (
        db.query(ScoreTransaction)
        .filter(
            ScoreTransaction.department_id == dept_id,
            ScoreTransaction.grievance_id == ticket.ticket_id,
        )
        .all()
    )
    matching_deductions = [
        tx
        for tx in all_dept_txs
        if tx.work_order_id == wo_id
        and tx.category == "SLA_DELAY"
        and tx.event_type == "DEDUCTION"
    ]

    # Count previously applied effective deductions without subtracting reversals so an
    # approved reversal is not silently re-billed on subsequent incremental monitor sweeps.
    already_deducted_bp = -sum(int(tx.effective_delta_bp) for tx in matching_deductions)
    incremental_bp = target_total_bp - already_deducted_bp
    if incremental_bp < 1:
        return None

    # Do not spam 0-bp transactions when department is already clamped at min_score_bp.
    snap = _ensure_department_snapshot(db, dept_id, eff_period.period_id, opening_score_bp=int(policy.base_score_bp))
    if int(snap.current_score_bp) <= int(policy.min_score_bp):
        return None

    idem_key = (
        f"DEDUCT:SLA_DELAY:{dept_id}:{eff_period.period_id}:"
        f"{ticket.ticket_id}:{wo_id or 'TICKET'}:T{target_total_bp}:V{policy.version}"
    )

    unrounded_str = format(unrounded_pts.normalize(), "f")
    delay_units_str = str(D.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
    formula = "P_deduction = D * R * S * A * W (incremental delta)"
    explanation = (
        f"Incremental SLA delay deduction of -{bp_to_str(incremental_bp)} pts "
        f"(total cumulative target -{bp_to_str(target_total_bp)} pts, "
        f"previously deducted -{bp_to_str(already_deducted_bp)} pts) "
        f"for {attr_secs}s attributable delay ({delay_units_str} {policy.delay_unit.lower()}(s))."
    )

    return record_score_transaction(
        db,
        department_id=dept_id,
        period_id=eff_period.period_id,
        event_type="DEDUCTION",
        category="SLA_DELAY",
        requested_delta_bp=-incremental_bp,
        idempotency_key=idem_key,
        grievance_id=ticket.ticket_id,
        work_order_id=wo_id,
        formula=formula,
        inputs_json={
            "delay_unit": policy.delay_unit,
            "delay_units_str": delay_units_str,
            "rate_key": rate_key,
            "severity_key": sev_key,
            "overdue_seconds": int(attribution.overdue_seconds or 0),
            "blocked_seconds": int(attribution.blocked_seconds or 0),
            "attributable_delay_seconds": attr_secs,
        },
        rate_str=str(rate_dec),
        attributable_delay_seconds=attr_secs,
        severity_multiplier_str=str(S),
        workload_factor_str=str(W),
        responsibility_factor_str=str(A),
        unrounded_result_str=unrounded_str,
        rounding_method=policy.rounding_mode,
        evidence_refs_json=list(attribution.evidence_refs_json or []),
        scoring_policy_version=int(policy.version),
        sla_policy_version=str(ticket.policy_version or ""),
        trigger_event_id=attribution.attribution_id,
        effective_at=now_dt,
        actor_type="SYSTEM",
        actor_id="accountability_monitor",
        verification_status="VERIFIED",
        approval_status="AUTO_POLICY",
        explanation=explanation,
        breakdown_json={
            "target_total_bp": target_total_bp,
            "target_total_str": bp_to_str(target_total_bp),
            "already_deducted_bp": already_deducted_bp,
            "already_deducted_str": bp_to_str(already_deducted_bp),
            "incremental_delta_bp": incremental_bp,
            "incremental_delta_str": bp_to_str(incremental_bp),
            "D": str(D),
            "R": str(rate_dec),
            "S": str(S),
            "A": str(A),
            "W": str(W),
        },
        min_score_bp=int(policy.min_score_bp),
        max_score_bp=int(policy.max_score_bp),
        opening_score_bp=int(policy.base_score_bp),
    )


def apply_reopen_penalty(
    db: Session,
    *,
    ticket: Ticket,
    work_order: WorkOrder | None = None,
    reopen_number: int | None = None,
    actor_id: str = "SYSTEM",
    reason: str = "Citizen reopened/disputed grievance after reported completion.",
    policy: ScoringPolicy | None = None,
    period: EvaluationPeriod | None = None,
    now: datetime | None = None,
) -> ScoreTransaction | None:
    """Deduct escalating extra points when a completed/resolved grievance is reopened or disputed.

    Formula: P_reopen = reopen_number * R_reopen * S (exact Decimal -> integer bp).
    Idempotent per (ticket, work_order, reopen_number). No-op if no APPROVED policy defines a rate.
    """
    pol = policy or get_active_scoring_policy(db)
    if pol is None:
        return None
    rates = dict(pol.rates_json or {})
    raw_rate = rates.get("REOPEN_PENALTY")
    if raw_rate is None:
        raw_rate = rates.get("INCOMPLETE_RESOLUTION")
    rate_dec = _parse_policy_decimal(raw_rate)
    if rate_dec is None or rate_dec <= Decimal("0"):
        return None

    sev_key = str(getattr(ticket, "priority_band", None) or getattr(ticket, "urgency", None) or "MEDIUM").strip().upper()
    sev_mult = _parse_policy_decimal((pol.severity_multipliers_json or {}).get(sev_key)) or Decimal("1")
    eff_reopen_num = max(1, int(reopen_number if reopen_number is not None else (ticket.reopen_count or 1)))
    unrounded = Decimal(eff_reopen_num) * rate_dec * sev_mult
    ded_bp = decimal_to_bp(unrounded, pol.rounding_mode)
    if ded_bp < 1:
        return None

    dept_id = (work_order.department_id if work_order else ticket.department_id) or ""
    if not dept_id:
        return None
    per = period or ensure_default_period(db, now=now)
    scope = work_order.work_order_id if work_order else "TICKET"
    idem_key = f"reopen:{ticket.ticket_id}:{scope}:{eff_reopen_num}"
    existing = db.query(ScoreTransaction).filter(ScoreTransaction.idempotency_key == idem_key).first()
    if existing is not None:
        return None
    prior_same_reopen = (
        db.query(ScoreTransaction)
        .filter(
            ScoreTransaction.grievance_id == ticket.ticket_id,
            ScoreTransaction.department_id == dept_id,
            ScoreTransaction.category == "REOPEN_PENALTY",
        )
        .all()
    )
    if any(int((tx.inputs_json or {}).get("reopen_number") or 0) == eff_reopen_num for tx in prior_same_reopen):
        return None

    tx = record_score_transaction(
        db,
        department_id=dept_id,
        period_id=per.period_id,
        event_type="DEDUCTION",
        category="REOPEN_PENALTY",
        requested_delta_bp=-ded_bp,
        grievance_id=ticket.ticket_id,
        work_order_id=work_order.work_order_id if work_order else None,
        formula="reopen_number * R_reopen * S",
        inputs_json={
            "reopen_number": eff_reopen_num,
            "rate": str(rate_dec),
            "severity": sev_key,
            "severity_multiplier": str(sev_mult),
            "reason": str(reason or "")[:240],
        },
        rate_str=str(rate_dec),
        severity_multiplier_str=str(sev_mult),
        workload_factor_str="1",
        responsibility_factor_str="1",
        unrounded_result_str=str(unrounded),
        rounding_method=pol.rounding_mode,
        evidence_refs_json=[f"grievance:{ticket.ticket_id}", f"reopen_count:{eff_reopen_num}"],
        scoring_policy_version=pol.version,
        sla_policy_version=getattr(ticket, "policy_version", None),
        trigger_event_id=idem_key,
        effective_at=coerce_utc_datetime(now) or utc_now(),
        actor_type="SYSTEM" if actor_id == "SYSTEM_MONITOR" else "POLICY_ENGINE",
        actor_id=actor_id,
        verification_status="VERIFIED",
        approval_status="AUTO_POLICY",
        idempotency_key=idem_key,
        explanation=(
            f"Reopened/disputed grievance {ticket.ticket_id} (reopen #{eff_reopen_num}): "
            f"-{bp_to_str(ded_bp)} pts ({eff_reopen_num} × {rate_dec} × {sev_mult}). {str(reason or '').strip()}"
        )[:500],
        min_score_bp=int(pol.min_score_bp),
        max_score_bp=int(pol.max_score_bp),
        opening_score_bp=int(pol.base_score_bp),
    )
    snap = _ensure_department_snapshot(db, dept_id, per.period_id, opening_score_bp=int(pol.base_score_bp))
    snap.incorrect_closure_count = int(snap.incorrect_closure_count or 0) + 1
    db.commit()
    return tx


def apply_positive_reward_if_eligible(
    db: Session,
    *,
    ticket: Ticket,
    work_order: WorkOrder | None = None,
    actor_id: str = "SYSTEM",
    policy: ScoringPolicy | None = None,
    period: EvaluationPeriod | None = None,
    now: datetime | None = None,
) -> ScoreTransaction | None:
    """Award configured positive points when a grievance is confirmed resolved on time with zero reopens."""
    pol = policy or get_active_scoring_policy(db)
    if pol is None:
        return None
    if int(ticket.reopen_count or 0) > 0 or bool(ticket.was_disputed):
        return None
    resolved_at = coerce_utc_datetime(ticket.resolved_at) or coerce_utc_datetime(now)
    deadline = coerce_utc_datetime(ticket.sla_deadline)
    if resolved_at is None or deadline is None or resolved_at > deadline:
        return None
    pos_rules = dict(pol.positive_rules_json or {})
    raw_reward = pos_rules.get("ON_TIME_CITIZEN_CONFIRMED")
    if raw_reward is None:
        return None
    if isinstance(raw_reward, dict):
        raw_reward = raw_reward.get("points_str") if raw_reward.get("points_str") is not None else raw_reward.get("points")
    reward_dec = _parse_policy_decimal(raw_reward)
    if reward_dec is None or reward_dec <= Decimal("0"):
        return None
    reward_bp = decimal_to_bp(reward_dec, pol.rounding_mode)
    if reward_bp < 1:
        return None

    dept_id = (work_order.department_id if work_order else ticket.department_id) or ""
    if not dept_id:
        return None
    per = period or ensure_default_period(db, now=now)
    idem_key = f"reward:ontime:{ticket.ticket_id}"
    if db.query(ScoreTransaction).filter(ScoreTransaction.idempotency_key == idem_key).first() is not None:
        return None

    return record_score_transaction(
        db,
        department_id=dept_id,
        period_id=per.period_id,
        event_type="REWARD",
        category="ON_TIME_CITIZEN_CONFIRMED",
        requested_delta_bp=reward_bp,
        grievance_id=ticket.ticket_id,
        work_order_id=work_order.work_order_id if work_order else None,
        formula="policy.positive_rules.ON_TIME_CITIZEN_CONFIRMED",
        inputs_json={"resolved_at": _iso(resolved_at), "sla_deadline": _iso(deadline), "points": str(reward_dec)},
        rate_str=str(reward_dec),
        unrounded_result_str=str(reward_dec),
        rounding_method=pol.rounding_mode,
        evidence_refs_json=[f"grievance:{ticket.ticket_id}", "citizen_confirmed_on_time"],
        scoring_policy_version=pol.version,
        sla_policy_version=getattr(ticket, "policy_version", None),
        trigger_event_id=idem_key,
        effective_at=resolved_at,
        actor_type="POLICY_ENGINE",
        actor_id=actor_id,
        verification_status="VERIFIED",
        approval_status="AUTO_POLICY",
        idempotency_key=idem_key,
        explanation=f"On-time citizen-confirmed resolution reward for {ticket.ticket_id}: +{bp_to_str(reward_bp)} pts.",
        min_score_bp=int(pol.min_score_bp),
        max_score_bp=int(pol.max_score_bp),
        opening_score_bp=int(pol.base_score_bp),
    )


def reverse_score_transaction(
    db: Session,
    tx_id: str,
    *,
    actor: str,
    reason: str,
    evidence_refs: list[str] | None = None,
) -> ScoreTransaction:
    """Create an immutable compensating REVERSAL transaction referencing `reverses_tx_id`."""
    orig = db.get(ScoreTransaction, tx_id)
    if orig is None:
        raise AccountabilityError(f"ScoreTransaction '{tx_id}' not found.", 404)
    if orig.event_type in {"REVERSAL", "PERIOD_INIT"}:
        raise AccountabilityError(f"Cannot reverse a {orig.event_type} transaction.", 400)
    if not str(reason or "").strip():
        raise AccountabilityError("A reversal reason is required.", 422)

    prior_reversals = (
        db.query(ScoreTransaction)
        .filter(ScoreTransaction.reverses_tx_id == orig.tx_id)
        .all()
    )
    remaining_bp = int(orig.effective_delta_bp) + sum(int(r.effective_delta_bp) for r in prior_reversals)
    if remaining_bp == 0:
        raise AccountabilityError(f"ScoreTransaction '{tx_id}' has already been fully reversed.", 409)

    policy = get_active_scoring_policy(db)
    min_bp = int(policy.min_score_bp) if policy else 0
    max_bp = int(policy.max_score_bp) if policy else 10000
    base_bp = int(policy.base_score_bp) if policy else 10000

    requested_bp = -remaining_bp
    idem_key = f"REV:{orig.tx_id}"

    return record_score_transaction(
        db,
        department_id=orig.department_id,
        period_id=orig.period_id,
        event_type="REVERSAL",
        category=orig.category,
        requested_delta_bp=requested_bp,
        idempotency_key=idem_key,
        grievance_id=orig.grievance_id,
        work_order_id=orig.work_order_id,
        formula=f"REVERSAL(-effective_delta_bp of {orig.tx_id})",
        inputs_json={"reverses_tx_id": orig.tx_id, "original_effective_delta_bp": int(orig.effective_delta_bp)},
        evidence_refs_json=list(evidence_refs or []),
        scoring_policy_version=orig.scoring_policy_version,
        sla_policy_version=orig.sla_policy_version,
        trigger_event_id=orig.tx_id,
        actor_type="HUMAN",
        actor_id=str(actor or "SYSTEM"),
        verification_status="VERIFIED",
        approval_status="APPROVED",
        reverses_tx_id=orig.tx_id,
        explanation=f"Compensating reversal of {orig.tx_id}: {str(reason).strip()}",
        breakdown_json={"reason": str(reason).strip(), "remaining_bp_before_reversal": remaining_bp},
        min_score_bp=min_bp,
        max_score_bp=max_bp,
        opening_score_bp=base_bp,
    )


# ---------------------------------------------------------------------------
# Rankings & Reconciliation
# ---------------------------------------------------------------------------


def _eval_department_operational_metrics(
    db: Session,
    department_id: str,
    period: EvaluationPeriod,
    now_dt: datetime,
    *,
    preloaded_wos: list[WorkOrder] | None = None,
    preloaded_attrs: list[DelayAttribution] | None = None,
    preloaded_tickets: list[Ticket] | None = None,
    preloaded_assessments: list[GrievanceImpactAssessment] | None = None,
) -> dict[str, Any]:
    wos = preloaded_wos if preloaded_wos is not None else db.query(WorkOrder).filter(WorkOrder.department_id == department_id).all()
    attrs = preloaded_attrs if preloaded_attrs is not None else db.query(DelayAttribution).filter(DelayAttribution.primary_department_id == department_id).all()
    attr_by_wo = {a.work_order_id: a for a in attrs if a.work_order_id}

    p_start = coerce_utc_datetime(period.starts_at)
    p_end = coerce_utc_datetime(period.ends_at)

    evaluated_wo_count = 0
    on_time_wo_count = 0
    attributable_overdue_seconds = 0
    pending_attribution_count = sum(
        1 for a in attrs if str(a.attribution_status or "").upper() == "PENDING_ATTRIBUTION_REVIEW"
    )

    dept_tickets = preloaded_tickets if preloaded_tickets is not None else db.query(Ticket).filter(Ticket.department_id == department_id).all()
    incorrect_closure_count = sum(
        1 for t in dept_tickets if bool(t.was_disputed) or int(t.reopen_count or 0) > 0
    )

    for w in wos:
        wstat = str(w.status or "").strip().upper()
        if wstat in _CLOSED_OR_CANCELLED_WO_STATUSES:
            continue
        w_created = coerce_utc_datetime(w.created_at)
        if p_end is not None and w_created is not None and w_created >= p_end:
            continue
        attr = attr_by_wo.get(w.work_order_id)
        if attr is not None and str(attr.attribution_status or "").upper() in {
            "BLOCKED_EXTERNAL",
            "WAIVED",
            "PENDING_ATTRIBUTION_REVIEW",
        }:
            continue

        is_completed = wstat in _VERIFIED_WO_STATUSES
        deadline = coerce_utc_datetime(w.due_at)
        if is_completed:
            evaluated_wo_count += 1
            ad = int(attr.attributable_delay_seconds) if attr else 0
            if attr is None and deadline is not None:
                fin = coerce_utc_datetime(w.verified_at) or coerce_utc_datetime(w.completed_at) or now_dt
                ad = max(0, int((fin - deadline).total_seconds()))
            if ad <= 0:
                on_time_wo_count += 1
            else:
                attributable_overdue_seconds += ad
        elif attr is not None and int(attr.attributable_delay_seconds or 0) > 0:
            evaluated_wo_count += 1
            attributable_overdue_seconds += int(attr.attributable_delay_seconds)
        elif deadline is not None and now_dt > deadline and wstat != "BLOCKED":
            evaluated_wo_count += 1
            attributable_overdue_seconds += max(0, int((now_dt - deadline).total_seconds()))

    # Fallback when department operates solely on tickets without WorkOrder rows.
    if not wos:
        for t in dept_tickets:
            t_created = coerce_utc_datetime(t.created_at)
            if p_end is not None and t_created is not None and t_created >= p_end:
                continue
            if p_start is not None and t_created is not None and t_created < p_start and t.resolved_at is None:
                pass  # Carried-over open tickets remain accountable.
            t_attr = next(
                (a for a in attrs if a.ticket_id == t.ticket_id and a.work_order_id is None),
                None,
            )
            if t_attr is not None and str(t_attr.attribution_status or "").upper() in {
                "BLOCKED_EXTERNAL",
                "WAIVED",
                "PENDING_ATTRIBUTION_REVIEW",
            }:
                continue
            deadline = coerce_utc_datetime(t.sla_deadline)
            is_done = str(t.status or "").upper() in {"RESOLVED", "CLOSED"}
            if is_done:
                evaluated_wo_count += 1
                ad = int(t_attr.attributable_delay_seconds) if t_attr else 0
                if t_attr is None and deadline is not None:
                    fin = coerce_utc_datetime(t.resolved_at) or coerce_utc_datetime(t.closed_at) or now_dt
                    ad = max(0, int((fin - deadline).total_seconds()))
                if ad <= 0:
                    on_time_wo_count += 1
                else:
                    attributable_overdue_seconds += ad
            elif t_attr is not None and int(t_attr.attributable_delay_seconds or 0) > 0:
                evaluated_wo_count += 1
                attributable_overdue_seconds += int(t_attr.attributable_delay_seconds)

    if evaluated_wo_count > 0:
        pct = (Decimal(on_time_wo_count) * Decimal(100) / Decimal(evaluated_wo_count)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        sla_compliance_pct_str: str | None = str(pct)
    else:
        sla_compliance_pct_str = None

    # Impact aggregates across non-double-counted assessments for this department's tickets.
    ticket_ids = {t.ticket_id for t in dept_tickets}
    source_assessments = (
        preloaded_assessments
        if preloaded_assessments is not None
        else db.query(GrievanceImpactAssessment).all()
    )
    assessments = [
        a
        for a in source_assessments
        if a.ticket_id in ticket_ids and not a.double_count_suppressed
    ]
    v_pops = [int(a.population_confirmed) for a in assessments if a.population_confirmed is not None]
    e_pops = [int(a.population_estimated) for a in assessments if a.population_estimated is not None]
    attr_imp = [int(a.attributable_impact_paise) for a in assessments if a.attributable_impact_paise is not None]

    return {
        "evaluated_wo_count": evaluated_wo_count,
        "on_time_wo_count": on_time_wo_count,
        "sla_compliance_pct_str": sla_compliance_pct_str,
        "attributable_overdue_seconds": attributable_overdue_seconds,
        "incorrect_closure_count": incorrect_closure_count,
        "pending_attribution_count": pending_attribution_count,
        "verified_population": sum(v_pops) if v_pops else None,
        "estimated_population": sum(e_pops) if e_pops else None,
        "attributable_impact_paise": sum(attr_imp) if attr_imp else None,
    }


def compute_department_rankings(
    db: Session,
    *,
    period_id: str | None = None,
    persist_snapshots: bool = True,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute fair, transparent department rankings with zero fabricated scores or ranks."""
    now_dt = coerce_utc_datetime(now) or utc_now()
    if period_id:
        period = db.get(EvaluationPeriod, period_id)
        if period is None:
            raise AccountabilityError(f"EvaluationPeriod '{period_id}' not found.", 404)
    else:
        period = ensure_default_period(db, now=now_dt)

    policy = get_active_scoring_policy(db)
    ranking_cfg = (
        policy.ranking_config_json if policy is not None and isinstance(policy.ranking_config_json, dict) else {}
    )
    min_evaluated = max(1, int(ranking_cfg.get("min_evaluated_work_orders") or 3))
    base_bp = int(policy.base_score_bp) if policy else 10000

    departments = (
        db.query(Department)
        .filter(Department.is_active == True)  # noqa: E712
        .order_by(Department.department_id.asc())
        .all()
    )

    wos_by_dept: dict[str, list[WorkOrder]] = {}
    for w in db.query(WorkOrder).all():
        if w.department_id:
            wos_by_dept.setdefault(w.department_id, []).append(w)
    attrs_by_dept: dict[str, list[DelayAttribution]] = {}
    for a in db.query(DelayAttribution).all():
        if a.primary_department_id:
            attrs_by_dept.setdefault(a.primary_department_id, []).append(a)
    tickets_by_dept: dict[str, list[Ticket]] = {}
    for t in db.query(Ticket).all():
        if t.department_id:
            tickets_by_dept.setdefault(t.department_id, []).append(t)
    all_assessments = db.query(GrievanceImpactAssessment).all()

    entries: list[dict[str, Any]] = []
    for dept in departments:
        snap = _ensure_department_snapshot(db, dept.department_id, period.period_id, opening_score_bp=base_bp)
        metrics = _eval_department_operational_metrics(
            db,
            dept.department_id,
            period,
            now_dt,
            preloaded_wos=wos_by_dept.get(dept.department_id, []),
            preloaded_attrs=attrs_by_dept.get(dept.department_id, []),
            preloaded_tickets=tickets_by_dept.get(dept.department_id, []),
            preloaded_assessments=all_assessments,
        )
        eval_cnt = int(metrics["evaluated_wo_count"])
        if eval_cnt == 0:
            eligibility = "NOT_YET_EVALUATED"
        elif eval_cnt < min_evaluated:
            eligibility = "PROVISIONAL"
        else:
            eligibility = "ELIGIBLE"

        snap.evaluated_wo_count = eval_cnt
        snap.on_time_wo_count = int(metrics["on_time_wo_count"])
        snap.sla_compliance_pct_str = metrics["sla_compliance_pct_str"]
        snap.attributable_overdue_seconds = int(metrics["attributable_overdue_seconds"])
        snap.incorrect_closure_count = int(metrics["incorrect_closure_count"])
        snap.pending_attribution_count = int(metrics["pending_attribution_count"])
        snap.verified_population = metrics["verified_population"]
        snap.estimated_population = metrics["estimated_population"]
        snap.attributable_impact_paise = metrics["attributable_impact_paise"]
        snap.is_evaluated = eval_cnt > 0
        snap.ranking_eligibility = eligibility
        snap.updated_at = now_dt

        entries.append({
            "department_id": dept.department_id,
            "department_name": dept.department_name,
            "period_id": period.period_id,
            "score_bp": int(snap.current_score_bp),
            "score_str": bp_to_str(snap.current_score_bp),
            "ranking_eligibility": eligibility,
            "is_evaluated": eval_cnt > 0,
            "evaluated_wo_count": eval_cnt,
            "on_time_wo_count": int(metrics["on_time_wo_count"]),
            "sla_compliance_pct_str": metrics["sla_compliance_pct_str"],
            "attributable_overdue_seconds": int(metrics["attributable_overdue_seconds"]),
            "incorrect_closure_count": int(metrics["incorrect_closure_count"]),
            "pending_attribution_count": int(metrics["pending_attribution_count"]),
            "verified_population": metrics["verified_population"],
            "estimated_population": metrics["estimated_population"],
            "attributable_impact_paise": metrics["attributable_impact_paise"],
            "attributable_impact_inr": format_inr(metrics["attributable_impact_paise"]),
            "rank": None,
        })

    def _tie_key(item: dict[str, Any]) -> tuple[Any, ...]:
        pct = _parse_policy_decimal(item["sla_compliance_pct_str"])
        return (
            -int(item["score_bp"]),
            -(pct if pct is not None else Decimal("-1")),
            int(item["attributable_overdue_seconds"]),
            -int(item["evaluated_wo_count"]),
            str(item["department_id"]),
        )

    eligible = sorted([e for e in entries if e["ranking_eligibility"] == "ELIGIBLE"], key=_tie_key)
    provisional = sorted([e for e in entries if e["ranking_eligibility"] == "PROVISIONAL"], key=_tie_key)
    not_eval = sorted([e for e in entries if e["ranking_eligibility"] == "NOT_YET_EVALUATED"], key=lambda x: x["department_id"])

    for idx, item in enumerate(eligible, start=1):
        item["rank"] = idx

    ordered = eligible + provisional + not_eval

    if persist_snapshots:
        for item in ordered:
            db.add(
                DepartmentRankingSnapshot(
                    rank_snapshot_id=f"DRK-{uuid.uuid4().hex[:12].upper()}",
                    period_id=period.period_id,
                    department_id=item["department_id"],
                    rank=item["rank"],
                    score_bp=item["score_bp"],
                    ranking_eligibility=item["ranking_eligibility"],
                    scoring_policy_version=int(policy.version) if policy else None,
                    captured_at=now_dt,
                )
            )
    db.flush()

    return {
        "period_id": period.period_id,
        "period_label": period.label,
        "scoring_policy_version": int(policy.version) if policy else None,
        "configuration_required": policy is None,
        "min_evaluated_work_orders": min_evaluated,
        "tie_breakers": [
            "score_bp_desc",
            "sla_compliance_pct_desc",
            "attributable_overdue_seconds_asc",
            "evaluated_wo_count_desc",
            "department_id_asc",
        ],
        "captured_at": _iso(now_dt),
        "rankings": ordered,
        "eligible_count": len(eligible),
        "provisional_count": len(provisional),
        "not_yet_evaluated_count": len(not_eval),
    }


def reconcile_department_ledger(
    db: Session,
    *,
    period_id: str | None = None,
) -> dict[str, Any]:
    """Recompute every department score strictly from immutable ScoreTransaction records.

    Reports exact discrepancies WITHOUT mutating historical transactions or snapshots.
    """
    if period_id:
        period = db.get(EvaluationPeriod, period_id)
        if period is None:
            raise AccountabilityError(f"EvaluationPeriod '{period_id}' not found.", 404)
        target_period_id = period.period_id
    else:
        period = ensure_default_period(db)
        target_period_id = period.period_id

    policy = get_active_scoring_policy(db)
    default_opening_bp = int(policy.base_score_bp) if policy else 10000

    snaps = (
        db.query(DepartmentScoreSnapshot)
        .filter(DepartmentScoreSnapshot.period_id == target_period_id)
        .all()
    )
    snap_by_dept = {s.department_id: s for s in snaps}

    txs = (
        db.query(ScoreTransaction)
        .filter(ScoreTransaction.period_id == target_period_id)
        .all()
    )
    txs_by_dept: dict[str, list[ScoreTransaction]] = {}
    for tx in txs:
        txs_by_dept.setdefault(tx.department_id, []).append(tx)

    dept_ids = sorted(set(snap_by_dept.keys()) | set(txs_by_dept.keys()))
    discrepancies: list[dict[str, Any]] = []
    departments_checked: list[dict[str, Any]] = []

    for dept_id in dept_ids:
        snap = snap_by_dept.get(dept_id)
        opening_bp = int(snap.opening_score_bp) if snap is not None else default_opening_bp
        dept_txs = sorted(
            txs_by_dept.get(dept_id, []),
            key=lambda x: (
                coerce_utc_datetime(x.created_at) or datetime.min.replace(tzinfo=timezone.utc),
                str(x.tx_id),
            ),
        )

        running_bp = opening_bp
        chain_breaks: list[dict[str, Any]] = []
        for tx in dept_txs:
            before_bp = int(tx.score_before_bp)
            eff_bp = int(tx.effective_delta_bp)
            after_bp = int(tx.score_after_bp)
            if before_bp != running_bp or after_bp != before_bp + eff_bp:
                chain_breaks.append({
                    "tx_id": tx.tx_id,
                    "expected_before_bp": running_bp,
                    "recorded_before_bp": before_bp,
                    "effective_delta_bp": eff_bp,
                    "recorded_after_bp": after_bp,
                })
            running_bp += eff_bp

        ledger_score_bp = opening_bp + sum(int(t.effective_delta_bp) for t in dept_txs)
        snapshot_score_bp = int(snap.current_score_bp) if snap is not None else None
        diff_bp = (snapshot_score_bp - ledger_score_bp) if snapshot_score_bp is not None else None
        is_match = (diff_bp == 0) and not chain_breaks

        summary = {
            "department_id": dept_id,
            "period_id": target_period_id,
            "tx_count": len(dept_txs),
            "opening_score_bp": opening_bp,
            "ledger_score_bp": ledger_score_bp,
            "ledger_score_str": bp_to_str(ledger_score_bp),
            "snapshot_score_bp": snapshot_score_bp,
            "snapshot_score_str": bp_to_str(snapshot_score_bp) if snapshot_score_bp is not None else None,
            "diff_bp": diff_bp,
            "diff_str": bp_to_str(diff_bp) if diff_bp is not None else None,
            "chain_breaks": chain_breaks,
            "reconciled": is_match,
        }
        departments_checked.append(summary)
        if not is_match:
            discrepancies.append(summary)

    return {
        "period_id": target_period_id,
        "checked_count": len(departments_checked),
        "discrepancy_count": len(discrepancies),
        "ok": len(discrepancies) == 0,
        "discrepancies": discrepancies,
        "departments": departments_checked,
        "checked_at": _iso(utc_now()),
    }


# ---------------------------------------------------------------------------
# Accountability Monitor Sweep
# ---------------------------------------------------------------------------


def run_accountability_monitor(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    """Sweep active/overdue tickets, refresh impact assessments & attributions, apply policy deductions."""
    now_dt = coerce_utc_datetime(now) or utc_now()
    period = ensure_default_period(db, now=now_dt)
    policy = get_active_scoring_policy(db)

    tickets = db.query(Ticket).all()
    assessments_by_tid: dict[str, GrievanceImpactAssessment] = {}
    for a in db.query(GrievanceImpactAssessment).all():
        if a.ticket_id and a.ticket_id not in assessments_by_tid:
            assessments_by_tid[a.ticket_id] = a
    wos_by_tid: dict[str, list[WorkOrder]] = {}
    for w in db.query(WorkOrder).all():
        if w.ticket_id:
            wos_by_tid.setdefault(w.ticket_id, []).append(w)
    reopen_txs_by_tid: dict[str, list[ScoreTransaction]] = {}
    if policy is not None:
        for tx in db.query(ScoreTransaction).filter(ScoreTransaction.category == "REOPEN_PENALTY").all():
            if tx.grievance_id:
                reopen_txs_by_tid.setdefault(tx.grievance_id, []).append(tx)

    assessments_updated = 0
    attributions_evaluated = 0
    deductions_created = 0
    created_tx_ids: list[str] = []

    for ticket in tickets:
        t_status = str(ticket.status or "").strip().upper()
        # Skip closed tickets that already have a post-restoration assessment unless no attribution exists yet.
        existing_assessment = assessments_by_tid.get(ticket.ticket_id)
        wos = wos_by_tid.get(ticket.ticket_id, [])

        if wos:
            for wo in wos:
                attr = evaluate_delay_attribution(db, ticket, work_order=wo, now=now_dt)
                attributions_evaluated += 1
                if policy is not None:
                    tx = apply_incremental_delay_deduction(
                        db,
                        ticket=ticket,
                        work_order=wo,
                        attribution=attr,
                        policy=policy,
                        period=period,
                        now=now_dt,
                    )
                    if tx is not None:
                        deductions_created += 1
                        created_tx_ids.append(tx.tx_id)
        else:
            attr = evaluate_delay_attribution(db, ticket, work_order=None, now=now_dt)
            attributions_evaluated += 1
            if policy is not None:
                tx = apply_incremental_delay_deduction(
                    db,
                    ticket=ticket,
                    work_order=None,
                    attribution=attr,
                    policy=policy,
                    period=period,
                    now=now_dt,
                )
                if tx is not None:
                    deductions_created += 1
                    created_tx_ids.append(tx.tx_id)

        # Assess/refresh impact after attribution so attributable_impact_paise reflects latest attribution.
        if (
            t_status != "CLOSED"
            or existing_assessment is None
            or (ticket.resolved_at is not None and existing_assessment.service_restoration_at is None)
        ):
            assess_grievance_impact(db, ticket, persist=True, now=now_dt)
            assessments_updated += 1

        if policy is not None:
            reopen_cnt = int(ticket.reopen_count or 0)
            if reopen_cnt > 0 or bool(ticket.was_disputed):
                eff_count = max(1, reopen_cnt)
                existing_reopen_txs = reopen_txs_by_tid.get(ticket.ticket_id, [])
                wo_scoped_reopen_nums = {
                    int((tx.inputs_json or {}).get("reopen_number") or 0)
                    for tx in existing_reopen_txs
                    if tx.work_order_id
                }
                for n in range(1, eff_count + 1):
                    if n in wo_scoped_reopen_nums:
                        continue
                    r_tx = apply_reopen_penalty(
                        db,
                        ticket=ticket,
                        reopen_number=n,
                        actor_id="SYSTEM_MONITOR",
                        reason=f"Reopened/disputed grievance (#{n}) detected during accountability sweep.",
                        policy=policy,
                        period=period,
                        now=now_dt,
                    )
                    if r_tx is not None and r_tx.tx_id not in created_tx_ids:
                        deductions_created += 1
                        created_tx_ids.append(r_tx.tx_id)
            elif t_status == "CLOSED" and str(ticket.last_actor or "").strip().upper() == "CITIZEN":
                pos_tx = apply_positive_reward_if_eligible(
                    db,
                    ticket=ticket,
                    actor_id="SYSTEM_MONITOR",
                    policy=policy,
                    period=period,
                    now=now_dt,
                )
                if pos_tx is not None and pos_tx.tx_id not in created_tx_ids:
                    created_tx_ids.append(pos_tx.tx_id)

    ranking_summary = compute_department_rankings(
        db, period_id=period.period_id, persist_snapshots=True, now=now_dt
    )

    if policy is None:
        return {
            "period_id": period.period_id,
            "configuration_required": True,
            "scoring_policy_version": None,
            "message": (
                "No approved active scoring policy configured; impact assessments and delay "
                "attributions were updated, and score deductions were skipped."
            ),
            "tickets_scanned": len(tickets),
            "assessments_updated": assessments_updated,
            "attributions_evaluated": attributions_evaluated,
            "deductions_created": 0,
            "tx_ids": [],
            "rankings_summary": {
                "eligible_count": ranking_summary["eligible_count"],
                "provisional_count": ranking_summary["provisional_count"],
                "not_yet_evaluated_count": ranking_summary["not_yet_evaluated_count"],
            },
            "ran_at": _iso(now_dt),
        }

    return {
        "period_id": period.period_id,
        "configuration_required": False,
        "scoring_policy_version": int(policy.version),
        "message": "Accountability monitor sweep completed.",
        "tickets_scanned": len(tickets),
        "assessments_updated": assessments_updated,
        "attributions_evaluated": attributions_evaluated,
        "deductions_created": deductions_created,
        "tx_ids": created_tx_ids,
        "rankings_summary": {
            "eligible_count": ranking_summary["eligible_count"],
            "provisional_count": ranking_summary["provisional_count"],
            "not_yet_evaluated_count": ranking_summary["not_yet_evaluated_count"],
        },
        "ran_at": _iso(now_dt),
    }


# ---------------------------------------------------------------------------
# Appeal / Score Review Workflow
# ---------------------------------------------------------------------------


def submit_score_review(
    db: Session,
    *,
    tx_id: str,
    requested_by: str,
    requested_role: str,
    reason: str,
    evidence_refs: list[str] | None = None,
) -> ScoreReviewRequest:
    tx = db.get(ScoreTransaction, tx_id)
    if tx is None:
        raise AccountabilityError(f"ScoreTransaction '{tx_id}' not found.", 404)
    if tx.event_type in {"REVERSAL", "PERIOD_INIT"}:
        raise AccountabilityError(f"Cannot appeal a {tx.event_type} transaction.", 400)
    if not str(reason or "").strip():
        raise AccountabilityError("Review reason is required.", 422)

    review = ScoreReviewRequest(
        review_id=f"SRV-{uuid.uuid4().hex[:12].upper()}",
        tx_id=tx.tx_id,
        department_id=tx.department_id,
        grievance_id=tx.grievance_id,
        work_order_id=tx.work_order_id,
        requested_by=str(requested_by or ""),
        requested_role=str(requested_role or ""),
        reason=str(reason).strip()[:1000],
        evidence_refs_json=list(evidence_refs or []),
        status="OPEN",
        created_at=utc_now(),
    )
    db.add(review)
    db.flush()
    return review


def decide_score_review(
    db: Session,
    review_id: str,
    *,
    decision: str,
    decided_by: str,
    decision_note: str = "",
) -> ScoreReviewRequest:
    review = db.get(ScoreReviewRequest, review_id)
    if review is None:
        raise AccountabilityError(f"ScoreReviewRequest '{review_id}' not found.", 404)
    if review.status != "OPEN":
        raise AccountabilityError(f"ScoreReviewRequest '{review_id}' is already {review.status}.", 409)

    dec = str(decision or "").strip().upper()
    if dec not in _ALLOWED_REVIEW_DECISIONS:
        raise AccountabilityError(f"decision must be one of {sorted(_ALLOWED_REVIEW_DECISIONS)}.", 422)

    now_dt = utc_now()
    if dec == "APPROVED":
        comp_tx = reverse_score_transaction(
            db,
            review.tx_id,
            actor=decided_by,
            reason=f"Review {review.review_id} approved: {decision_note or review.reason}",
            evidence_refs=list(review.evidence_refs_json or []),
        )
        review.compensating_tx_id = comp_tx.tx_id

    review.status = dec
    review.decided_by = str(decided_by or "SYSTEM")
    review.decision_note = str(decision_note or "").strip()[:1000] or None
    review.decided_at = now_dt
    db.flush()
    return review


# ---------------------------------------------------------------------------
# Read Profiles & Grounded AI Insight
# ---------------------------------------------------------------------------


def get_department_profile(
    db: Session,
    department_id: str,
    *,
    period_id: str | None = None,
) -> dict[str, Any]:
    dept = db.get(Department, department_id)
    if dept is None:
        raise AccountabilityError(f"Department '{department_id}' not found.", 404)
    period = db.get(EvaluationPeriod, period_id) if period_id else ensure_default_period(db)
    if period is None:
        raise AccountabilityError(f"EvaluationPeriod '{period_id}' not found.", 404)

    policy = get_active_scoring_policy(db)
    base_bp = int(policy.base_score_bp) if policy else 10000
    snap = _ensure_department_snapshot(db, department_id, period.period_id, opening_score_bp=base_bp)

    txs = (
        db.query(ScoreTransaction)
        .filter(
            ScoreTransaction.department_id == department_id,
            ScoreTransaction.period_id == period.period_id,
        )
        .all()
    )
    txs_sorted = sorted(
        txs,
        key=lambda x: (
            coerce_utc_datetime(x.created_at) or datetime.min.replace(tzinfo=timezone.utc),
            str(x.tx_id),
        ),
        reverse=True,
    )
    reviews = (
        db.query(ScoreReviewRequest)
        .filter(ScoreReviewRequest.department_id == department_id)
        .all()
    )
    attributions = (
        db.query(DelayAttribution)
        .filter(DelayAttribution.primary_department_id == department_id)
        .all()
    )

    return {
        "department": {
            "department_id": dept.department_id,
            "department_name": dept.department_name,
            "service_scope": dept.service_scope,
            "is_active": bool(dept.is_active),
        },
        "period_id": period.period_id,
        "period_label": period.label,
        "period": {
            "period_id": period.period_id,
            "label": period.label,
            "start_at": _iso(period.starts_at),
            "end_at": _iso(period.ends_at),
            "status": period.status,
            "is_active": period.status == "OPEN",
        },
        "configuration_required": policy is None,
        "scoring_policy_version": int(policy.version) if policy else None,
        "snapshot": serialize_snapshot(snap),
        "transaction_count": len(txs_sorted),
        "transactions": [serialize_transaction(t) for t in txs_sorted[:100]],
        "open_reviews_count": sum(1 for r in reviews if r.status == "OPEN"),
        "pending_attributions": [
            serialize_attribution(a)
            for a in attributions
            if str(a.attribution_status or "").upper() == "PENDING_ATTRIBUTION_REVIEW"
        ],
    }


def get_transaction_detail(db: Session, tx_id: str) -> dict[str, Any]:
    tx = db.get(ScoreTransaction, tx_id)
    if tx is None:
        raise AccountabilityError(f"ScoreTransaction '{tx_id}' not found.", 404)
    reversals = (
        db.query(ScoreTransaction)
        .filter(ScoreTransaction.reverses_tx_id == tx.tx_id)
        .all()
    )
    reviews = (
        db.query(ScoreReviewRequest)
        .filter(ScoreReviewRequest.tx_id == tx.tx_id)
        .all()
    )
    return {
        "transaction": serialize_transaction(tx),
        "reversals": [serialize_transaction(r) for r in reversals],
        "reviews": [serialize_review(rv) for rv in reviews],
    }


def get_grievance_accountability(db: Session, ticket: Ticket) -> dict[str, Any]:
    assessment = (
        db.query(GrievanceImpactAssessment)
        .filter(GrievanceImpactAssessment.ticket_id == ticket.ticket_id)
        .first()
    )
    attributions = (
        db.query(DelayAttribution)
        .filter(DelayAttribution.ticket_id == ticket.ticket_id)
        .all()
    )
    txs = (
        db.query(ScoreTransaction)
        .filter(ScoreTransaction.grievance_id == ticket.ticket_id)
        .all()
    )
    return {
        "ticket_id": ticket.ticket_id,
        "incident_id": ticket.incident_id,
        "department_id": ticket.department_id,
        "impact_assessment": serialize_impact_assessment(assessment) if assessment else None,
        "delay_attributions": [serialize_attribution(a) for a in attributions],
        "score_transactions": [serialize_transaction(t) for t in txs],
    }


def generate_ai_accountability_insight(
    db: Session,
    department_id: str,
    *,
    period_id: str | None = None,
) -> dict[str, Any]:
    """Generate an advisory summary strictly grounded in real ledger records (never computes points)."""
    profile = get_department_profile(db, department_id, period_id=period_id)
    tx_count = int(profile["transaction_count"])
    if tx_count == 0:
        return {
            "department_id": department_id,
            "period_id": profile["period_id"],
            "insight": "Insufficient verified performance records to draw a reliable conclusion.",
            "model": "deterministic_guard",
            "grounded_in_records": 0,
            "ai_generated": False,
        }

    snap = profile["snapshot"]
    grounded_facts = {
        "department_name": profile["department"]["department_name"],
        "period_id": profile["period_id"],
        "current_score": snap["current_score_str"],
        "opening_score": snap["opening_score_str"],
        "total_deducted": snap["total_deducted_str"],
        "total_restored": snap["total_restored_str"],
        "total_rewards": snap["total_rewards_str"],
        "net_change": snap["net_change_str"],
        "transaction_count": tx_count,
        "evaluated_wo_count": snap["evaluated_wo_count"],
        "sla_compliance_pct": snap["sla_compliance_pct_str"],
        "pending_attribution_count": snap["pending_attribution_count"],
        "recent_events": [
            {
                "tx_id": t["tx_id"],
                "event_type": t["event_type"],
                "category": t["category"],
                "effective_delta": t["effective_delta_str"],
                "score_after": t["score_after_str"],
            }
            for t in profile["transactions"][:10]
        ],
    }

    system_prompt = (
        "You summarize municipal department accountability metrics strictly from the provided JSON ledger facts. "
        "NEVER invent numbers, losses, penalties, or causes not present in the JSON. "
        "You are advisory only and cannot modify scores or approve penalties. "
        'Return JSON: {"summary": "...", "highlights": ["..."], "caveats": ["..."]}.'
    )
    try:
        parsed, model_name = get_llm_client("policy").generate_json(
            system_prompt,
            str(grounded_facts),
            max_tokens=300,
            temperature=0.1,
        )
        summary = str(parsed.get("summary") or "").strip() if isinstance(parsed, dict) else ""
        if summary:
            return {
                "department_id": department_id,
                "period_id": profile["period_id"],
                "insight": summary,
                "highlights": [str(h) for h in (parsed.get("highlights") or [])[:5]],
                "caveats": [str(c) for c in (parsed.get("caveats") or [])[:5]],
                "model": model_name,
                "grounded_in_records": tx_count,
                "ai_generated": True,
            }
    except Exception:
        pass

    return {
        "department_id": department_id,
        "period_id": profile["period_id"],
        "insight": (
            f"{profile['department']['department_name']} holds {snap['current_score_str']} pts "
            f"(net change {snap['net_change_str']} pts across {tx_count} recorded ledger transaction(s) "
            f"in {profile['period_id']})."
        ),
        "highlights": [],
        "caveats": (
            [f"{snap['pending_attribution_count']} delay attribution(s) pending review."]
            if snap["pending_attribution_count"] > 0
            else []
        ),
        "model": "deterministic_summary_fallback",
        "grounded_in_records": tx_count,
        "ai_generated": False,
    }
