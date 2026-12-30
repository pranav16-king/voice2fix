"""Traceable Civic Impact Engine (zero fabricated values, exact Decimal & INR paise math).

Calculates category-specific disruption metrics, preserves population/source
provenance, strictly separates verified facts from estimates and unknowns,
suppresses duplicate-incident double counting, and never assigns monetary
values to human life, health, or safety.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from app.core.mongo_orm import Session, coerce_utc_datetime, utc_now
from app.db.models import (
    DelayAttribution,
    GrievanceImpactAssessment,
    ImpactDataSource,
    ImpactSnapshot,
    Incident,
    ScoringPolicy,
    Ticket,
)

CALCULATION_VERSION = "impact_v1"

ALLOWED_SOURCE_TYPES: frozenset[str] = frozenset({
    "CENSUS",
    "MUNICIPAL_WARD",
    "HOUSEHOLD_RECORD",
    "INFRA_DATASET",
    "SERVICE_ZONE",
    "GIS",
    "INSPECTION_REPORT",
    "CITIZEN_REPORT",
})

ALLOWED_VERIFICATION_STATUSES: frozenset[str] = frozenset({
    "VERIFIED",
    "UNVERIFIED",
    "ESTIMATED",
})

ALLOWED_IMPACT_UNITS: frozenset[str] = frozenset({
    "PER_HOUSEHOLD_HOUR",
    "PER_HOUSEHOLD_DAY",
    "PER_PERSON_HOUR",
    "PER_PERSON_DAY",
    "PER_HOUR",
    "PER_DAY",
    "PER_INCIDENT",
})

_NON_MONETARY_MODELS: frozenset[str] = frozenset({"HEALTHCARE"})
_NON_MONETARY_TOKENS: tuple[str, ...] = (
    "health",
    "medical",
    "hospital",
    "clinic",
    "ambulance",
    "safety",
    "threat",
    "women",
    "child",
    "assault",
    "harassment",
    "injury",
    "fatality",
    "confidential",
)

_CATEGORY_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "WATER_SUPPLY": {
        "tokens": ("water", "pipeline", "tanker", "potable", "borewell", "hydrant"),
        "disruption_type": "Water supply / pipeline disruption",
        "essential_services": ["Drinking water access", "Domestic sanitation water"],
    },
    "ROAD_INFRASTRUCTURE": {
        "tokens": ("road", "pothole", "bridge", "footpath", "highway", "pavement", "culvert"),
        "disruption_type": "Roadway / pedestrian infrastructure disruption",
        "essential_services": ["Surface mobility", "Emergency vehicle access", "Local commerce access"],
    },
    "ELECTRICITY": {
        "tokens": ("electric", "power", "streetlight", "street light", "transformer", "outage", "wire", "shock"),
        "disruption_type": "Electrical / street lighting service disruption",
        "essential_services": ["Household/civic power", "Public night lighting"],
    },
    "SANITATION": {
        "tokens": ("sanitation", "waste", "garbage", "dumping", "trash", "cleanliness", "toilet", "solid waste"),
        "disruption_type": "Sanitation / solid waste clearance disruption",
        "essential_services": ["Public hygiene", "Waste collection"],
    },
    "DRAINAGE": {
        "tokens": ("drain", "sewer", "stormwater", "waterlog", "flood", "manhole", "culvert block"),
        "disruption_type": "Drainage / sewerage overflow disruption",
        "essential_services": ["Stormwater runoff", "Wastewater conveyance"],
    },
    "PUBLIC_TRANSPORTATION": {
        "tokens": ("transport", "bus", "transit", "signal", "traffic", "station", "route", "commute"),
        "disruption_type": "Public transport / traffic mobility disruption",
        "essential_services": ["Public transit", "Traffic signal coordination"],
    },
    "HEALTHCARE": {
        "tokens": ("health", "medical", "hospital", "clinic", "phc", "ambulance", "medicine", "vaccine"),
        "disruption_type": "Healthcare / public health service disruption",
        "essential_services": ["Primary healthcare access", "Emergency medical response"],
    },
}


# ---------------------------------------------------------------------------
# Exact Formatting & Conversion Helpers (zero float math)
# ---------------------------------------------------------------------------


def _format_indian_int(n: int) -> str:
    s = str(abs(int(n)))
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"{','.join(groups)},{last3}"


def format_inr(paise: int | None) -> str | None:
    """Format exact integer paise using Indian digit grouping (returns None when unavailable)."""
    if paise is None:
        return None
    val = int(paise)
    sign = "-" if val < 0 else ""
    rupees, rem = divmod(abs(val), 100)
    return f"{sign}₹{_format_indian_int(rupees)}.{rem:02d}"


def _parse_decimal(raw: Any) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw if raw.is_finite() else None
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, str):
        txt = raw.strip()
        if not txt:
            return None
        try:
            d = Decimal(txt)
            return d if d.is_finite() else None
        except InvalidOperation:
            return None
    return None


def _parse_non_negative_int(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    if isinstance(raw, str):
        txt = raw.strip()
        if txt.isdigit():
            return int(txt)
    return None


def _iso(val: Any) -> str | None:
    dt = coerce_utc_datetime(val)
    return dt.isoformat() if dt is not None else None


def _resolve_category_model(ticket: Ticket) -> tuple[str, dict[str, Any], bool]:
    cat_blob = " ".join([
        str(ticket.category_id or ""),
        str(ticket.category or ""),
        str(ticket.subcategory or ""),
    ]).lower()
    is_sensitive_non_monetary = bool(ticket.sensitive) or any(tok in cat_blob for tok in _NON_MONETARY_TOKENS)

    # Check drainage before water/sanitation to classify "drainage/sewer overflow" accurately.
    ordered_keys = (
        "HEALTHCARE",
        "DRAINAGE",
        "WATER_SUPPLY",
        "ELECTRICITY",
        "PUBLIC_TRANSPORTATION",
        "SANITATION",
        "ROAD_INFRASTRUCTURE",
    )
    for model_key in ordered_keys:
        spec = _CATEGORY_MODEL_SPECS[model_key]
        if any(tok in cat_blob for tok in spec["tokens"]):
            non_monetary = model_key in _NON_MONETARY_MODELS or is_sensitive_non_monetary
            return model_key, spec, non_monetary

    return (
        "GENERAL_CIVIC",
        {
            "disruption_type": f"Civic service disruption ({ticket.category or 'unspecified'})",
            "essential_services": [],
        },
        is_sensitive_non_monetary,
    )


def _get_active_approved_policy(db: Session) -> ScoringPolicy | None:
    rows = (
        db.query(ScoringPolicy)
        .filter(ScoringPolicy.status == "APPROVED", ScoringPolicy.is_active == True)  # noqa: E712
        .order_by(ScoringPolicy.version.desc())
        .all()
    )
    return rows[0] if rows else None


def _lookup_impact_rule(policy: ScoringPolicy | None, category_model: str, ticket: Ticket) -> dict[str, Any] | None:
    if policy is None or not isinstance(policy.impact_rules_json, dict):
        return None
    rules = policy.impact_rules_json
    for key in (
        str(ticket.category_id or "").strip(),
        str(ticket.category or "").strip(),
        category_model,
        category_model.lower(),
    ):
        if key and isinstance(rules.get(key), dict):
            return dict(rules[key])
    return None


def _check_double_count_root(db: Session, ticket: Ticket) -> tuple[bool, str | None]:
    """Return (is_suppressed_duplicate, root_ticket_id) for tickets sharing an incident_id."""
    incident_id = str(ticket.incident_id or "").strip()
    if not incident_id:
        return False, None

    incident = db.get(Incident, incident_id)
    if incident is not None and incident.root_ticket_id:
        root_tid = str(incident.root_ticket_id).strip()
        if root_tid and root_tid != str(ticket.ticket_id):
            return True, root_tid
        return False, root_tid

    # Fallback: if an earlier assessment already exists for the same incident_id, suppress secondary tickets.
    sibling_rows = (
        db.query(GrievanceImpactAssessment)
        .filter(GrievanceImpactAssessment.incident_id == incident_id)
        .all()
    )
    for row in sibling_rows:
        if row.ticket_id != ticket.ticket_id and not row.double_count_suppressed:
            return True, row.ticket_id
    return False, str(ticket.ticket_id)


def _compute_duration_bounds(
    ticket: Ticket,
    verified_inputs: dict[str, Any],
    now_dt: datetime,
) -> tuple[datetime | None, datetime, int | None, int, int, str | None]:
    start_override = coerce_utc_datetime(verified_inputs.get("disruption_start_at"))
    start_dt = start_override or coerce_utc_datetime(ticket.created_at)
    restored_dt = coerce_utc_datetime(ticket.resolved_at) or coerce_utc_datetime(
        verified_inputs.get("service_restoration_at")
    )
    end_dt = restored_dt or now_dt
    deadline_dt = coerce_utc_datetime(ticket.sla_deadline)

    if start_dt is None:
        return None, end_dt, None, 0, 0, None

    total_seconds = max(0, int((end_dt - start_dt).total_seconds()))
    if deadline_dt is not None:
        effective_post_start = start_dt if start_dt > deadline_dt else deadline_dt
        post_sla_seconds = max(0, int((end_dt - effective_post_start).total_seconds()))
        post_sla_seconds = min(post_sla_seconds, total_seconds)
    else:
        post_sla_seconds = 0
    pre_sla_seconds = max(0, total_seconds - post_sla_seconds)

    hours_str = str(
        (Decimal(total_seconds) / Decimal(3600)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    )
    return start_dt, end_dt, total_seconds, pre_sla_seconds, post_sla_seconds, hours_str


def _compute_rule_estimate_paise(
    rule: dict[str, Any],
    *,
    total_seconds: int | None,
    population_value: int | None,
    households_affected: int | None,
) -> tuple[int | None, str, dict[str, Any], list[str]]:
    """Compute estimated impact in integer paise strictly from a documented policy rule."""
    missing: list[str] = []
    currency = str(rule.get("currency") or "").strip().upper()
    source_ref = str(rule.get("source_ref") or "").strip()
    unit = str(rule.get("unit") or "").strip().upper()

    if currency != "INR":
        missing.append("impact_rule_currency_INR")
    if not source_ref:
        missing.append("impact_rule_source_ref")
    if unit not in ALLOWED_IMPACT_UNITS:
        missing.append("impact_rule_valid_unit")

    rate_paise: Decimal | None = None
    if rule.get("rate_paise_per_unit") is not None:
        rate_paise = _parse_decimal(rule.get("rate_paise_per_unit"))
    elif rule.get("rate_inr_per_unit") is not None:
        rate_inr = _parse_decimal(rule.get("rate_inr_per_unit"))
        if rate_inr is not None:
            rate_paise = rate_inr * Decimal(100)

    if rate_paise is None or rate_paise < 0:
        missing.append("impact_rule_rate")

    if missing:
        return None, "", {}, missing

    assert rate_paise is not None
    duration_hours = (Decimal(total_seconds) / Decimal(3600)) if total_seconds is not None else None
    duration_days = (Decimal(total_seconds) / Decimal(86400)) if total_seconds is not None else None

    qty: Decimal | None = None
    formula = ""
    inputs: dict[str, Any] = {
        "unit": unit,
        "rate_paise_per_unit_str": str(rate_paise),
        "currency": "INR",
        "source_ref": source_ref,
    }

    if unit == "PER_HOUSEHOLD_HOUR":
        if households_affected is None:
            missing.append("households_affected")
        if duration_hours is None:
            missing.append("disruption_duration_hours")
        if not missing:
            assert duration_hours is not None and households_affected is not None
            qty = Decimal(households_affected) * duration_hours
            formula = "households_affected * duration_hours * rate_paise_per_unit"
            inputs["households_affected"] = households_affected
            inputs["duration_hours_str"] = str(duration_hours.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_HOUSEHOLD_DAY":
        if households_affected is None:
            missing.append("households_affected")
        if duration_days is None:
            missing.append("disruption_duration_days")
        if not missing:
            assert duration_days is not None and households_affected is not None
            qty = Decimal(households_affected) * duration_days
            formula = "households_affected * duration_days * rate_paise_per_unit"
            inputs["households_affected"] = households_affected
            inputs["duration_days_str"] = str(duration_days.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_PERSON_HOUR":
        if population_value is None:
            missing.append("population_count")
        if duration_hours is None:
            missing.append("disruption_duration_hours")
        if not missing:
            assert duration_hours is not None and population_value is not None
            qty = Decimal(population_value) * duration_hours
            formula = "population_count * duration_hours * rate_paise_per_unit"
            inputs["population_count"] = population_value
            inputs["duration_hours_str"] = str(duration_hours.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_PERSON_DAY":
        if population_value is None:
            missing.append("population_count")
        if duration_days is None:
            missing.append("disruption_duration_days")
        if not missing:
            assert duration_days is not None and population_value is not None
            qty = Decimal(population_value) * duration_days
            formula = "population_count * duration_days * rate_paise_per_unit"
            inputs["population_count"] = population_value
            inputs["duration_days_str"] = str(duration_days.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_HOUR":
        if duration_hours is None:
            missing.append("disruption_duration_hours")
        else:
            qty = duration_hours
            formula = "duration_hours * rate_paise_per_unit"
            inputs["duration_hours_str"] = str(duration_hours.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_DAY":
        if duration_days is None:
            missing.append("disruption_duration_days")
        else:
            qty = duration_days
            formula = "duration_days * rate_paise_per_unit"
            inputs["duration_days_str"] = str(duration_days.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    elif unit == "PER_INCIDENT":
        qty = Decimal(1)
        formula = "1 * rate_paise_per_unit"

    if missing or qty is None:
        return None, "", inputs, missing

    paise_val = int((qty * rate_paise).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return paise_val, formula, inputs, []


def _compute_attributable_paise(
    db: Session,
    ticket_id: str,
    post_sla_impact_paise: int | None,
) -> tuple[int | None, int]:
    """Compute share of post-SLA impact attributable to department-caused delays."""
    attrs = db.query(DelayAttribution).filter(DelayAttribution.ticket_id == ticket_id).all()
    if not attrs:
        return None, 0

    total_overdue = 0
    weighted_attr_num = Decimal(0)
    has_attributed = False
    for a in attrs:
        ov = max(0, int(a.overdue_seconds or 0))
        ad = max(0, int(a.attributable_delay_seconds or 0))
        total_overdue += ov
        if str(a.attribution_status or "").upper() == "ATTRIBUTED" and ad > 0:
            rf = _parse_decimal(a.responsibility_factor_str)
            if rf is None:
                rf = Decimal(1)
            rf = max(Decimal(0), min(Decimal(1), rf))
            weighted_attr_num += Decimal(ad) * rf
            has_attributed = True

    attributable_int = int(weighted_attr_num.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if post_sla_impact_paise is None or not has_attributed or total_overdue <= 0:
        return None, attributable_int

    share = min(Decimal(1), weighted_attr_num / Decimal(total_overdue))
    paise = int((Decimal(post_sla_impact_paise) * share).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return paise, attributable_int


def serialize_impact_assessment(row: GrievanceImpactAssessment) -> dict[str, Any]:
    return {
        "assessment_id": row.assessment_id,
        "ticket_id": row.ticket_id,
        "incident_id": row.incident_id,
        "category": row.category,
        "category_model": row.category_model,
        "calculation_version": row.calculation_version,
        "affected_infrastructure": row.affected_infrastructure,
        "jurisdiction": row.jurisdiction,
        "disruption_type": row.disruption_type,
        "essential_services": list(row.essential_services_json or []),
        "reported_duration_hours_str": row.reported_duration_hours_str,
        "service_restoration_at": _iso(row.service_restoration_at),
        "population_confirmed": row.population_confirmed,
        "population_estimated": row.population_estimated,
        "population_range_min": row.population_range_min,
        "population_range_max": row.population_range_max,
        "households_affected": row.households_affected,
        "population_source_id": row.population_source_id,
        "population_source_ref": row.population_source_ref,
        "population_coverage": row.population_coverage,
        "population_method": row.population_method,
        "population_assumptions": row.population_assumptions,
        "population_verification_status": row.population_verification_status,
        "population_status": row.population_status,
        "currency": row.currency or "INR",
        "confirmed_loss_paise": row.confirmed_loss_paise,
        "confirmed_loss_inr": format_inr(row.confirmed_loss_paise),
        "estimated_impact_paise": row.estimated_impact_paise,
        "estimated_impact_inr": format_inr(row.estimated_impact_paise),
        "total_impact_paise": row.total_impact_paise,
        "total_impact_inr": format_inr(row.total_impact_paise),
        "pre_sla_impact_paise": row.pre_sla_impact_paise,
        "pre_sla_impact_inr": format_inr(row.pre_sla_impact_paise),
        "post_sla_impact_paise": row.post_sla_impact_paise,
        "post_sla_impact_inr": format_inr(row.post_sla_impact_paise),
        "attributable_impact_paise": row.attributable_impact_paise,
        "attributable_impact_inr": format_inr(row.attributable_impact_paise),
        "non_financial_disruption": row.non_financial_disruption,
        "formula": row.formula,
        "inputs": dict(row.inputs_json or {}),
        "units": dict(row.units_json or {}),
        "missing_inputs": list(row.missing_inputs_json or []),
        "facts_vs_estimates": dict(row.facts_vs_estimates_json or {}),
        "verification_status": row.verification_status,
        "double_count_suppressed": bool(row.double_count_suppressed),
        "last_calculated_at": _iso(row.last_calculated_at),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def assess_grievance_impact(
    db: Session,
    ticket: Ticket,
    *,
    verified_inputs: dict[str, Any] | None = None,
    source_id: str | None = None,
    persist: bool = True,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Assess civic impact for a ticket using only real verified inputs and approved policy rules.

    Never fabricates missing population or monetary figures; returns None for unavailable metrics
    and lists exact missing inputs. Stops accumulation at ticket.resolved_at when restored.
    """
    now_dt = coerce_utc_datetime(now) or utc_now()
    existing = (
        db.query(GrievanceImpactAssessment)
        .filter(GrievanceImpactAssessment.ticket_id == ticket.ticket_id)
        .first()
    )

    # Preserve previously recorded verified inputs during automated monitor sweeps.
    effective_inputs: dict[str, Any] = {}
    if existing is not None:
        if existing.population_confirmed is not None:
            effective_inputs["population_confirmed"] = existing.population_confirmed
        if existing.population_estimated is not None:
            effective_inputs["population_estimated"] = existing.population_estimated
        if existing.population_range_min is not None:
            effective_inputs["population_range_min"] = existing.population_range_min
        if existing.population_range_max is not None:
            effective_inputs["population_range_max"] = existing.population_range_max
        if existing.households_affected is not None:
            effective_inputs["households_affected"] = existing.households_affected
        if existing.population_source_id:
            effective_inputs["source_id"] = existing.population_source_id
        if existing.population_source_ref:
            effective_inputs["source_ref"] = existing.population_source_ref
        if existing.population_coverage:
            effective_inputs["coverage"] = existing.population_coverage
        if existing.population_method:
            effective_inputs["population_method"] = existing.population_method
        if existing.population_assumptions:
            effective_inputs["population_assumptions"] = existing.population_assumptions
        if existing.affected_infrastructure:
            effective_inputs["affected_infrastructure"] = existing.affected_infrastructure
        if existing.confirmed_loss_paise is not None:
            effective_inputs["confirmed_loss_paise"] = existing.confirmed_loss_paise
        if existing.inputs_json and isinstance(existing.inputs_json, dict):
            for k in ("confirmed_loss_evidence_ref", "citizen_claims", "disruption_start_at"):
                if k in existing.inputs_json and existing.inputs_json[k] is not None:
                    effective_inputs[k] = existing.inputs_json[k]

    if verified_inputs:
        for k, v in verified_inputs.items():
            if v is not None:
                effective_inputs[k] = v

    eff_source_id = source_id or (str(effective_inputs.get("source_id")).strip() if effective_inputs.get("source_id") else None)
    data_source = db.get(ImpactDataSource, eff_source_id) if eff_source_id else None

    category_model, spec, is_non_monetary = _resolve_category_model(ticket)
    jurisdiction = ", ".join(
        p for p in [ticket.broad_location_locality, ticket.broad_location_taluka, ticket.location] if str(p or "").strip()
    ).strip()[:300]

    start_dt, end_dt, total_seconds, pre_sla_seconds, post_sla_seconds, hours_str = _compute_duration_bounds(
        ticket, effective_inputs, now_dt
    )
    restoration_dt = coerce_utc_datetime(ticket.resolved_at) or coerce_utc_datetime(
        effective_inputs.get("service_restoration_at")
    )

    suppressed, root_ticket_id = _check_double_count_root(db, ticket)
    missing_inputs: list[str] = []
    if start_dt is None:
        missing_inputs.append("disruption_start_at")

    facts_bucket: list[dict[str, Any]] = [
        {"field": "category_model", "value": category_model},
        {"field": "jurisdiction", "value": jurisdiction or None},
        {"field": "sla_deadline", "value": _iso(ticket.sla_deadline)},
        {"field": "service_restoration_at", "value": _iso(restoration_dt)},
        {"field": "duration_hours_str", "value": hours_str},
    ]
    if data_source is not None:
        facts_bucket.append({
            "field": "impact_data_source",
            "source_id": data_source.source_id,
            "name": data_source.name,
            "source_type": data_source.source_type,
            "reference": data_source.reference,
            "verification_status": data_source.verification_status,
        })

    citizen_unverified: list[dict[str, Any]] = []
    if effective_inputs.get("citizen_claims"):
        citizen_unverified.append({"field": "citizen_claims", "value": effective_inputs["citizen_claims"]})

    inferred_bucket: list[dict[str, Any]] = [
        {"field": "disruption_type", "value": spec["disruption_type"]},
        {"field": "essential_services", "value": list(spec["essential_services"])},
    ]
    if ticket.incident_id:
        inferred_bucket.append({
            "field": "incident_root_ticket_id",
            "value": root_ticket_id,
            "double_count_suppressed": suppressed,
        })

    estimated_bucket: list[dict[str, Any]] = []

    if suppressed:
        population_confirmed = None
        population_estimated = None
        population_range_min = None
        population_range_max = None
        households_affected = None
        pop_status = "UNAVAILABLE"
        pop_ver_status = data_source.verification_status if data_source else "UNVERIFIED"
        confirmed_loss_paise = None
        estimated_impact_paise = None
        total_impact_paise = None
        pre_sla_impact_paise = None
        post_sla_impact_paise = None
        attributable_impact_paise = None
        attributable_delay_seconds = 0
        non_financial_disruption = (
            "Non-monetary health/safety service disruption; human life, injury, and health are never assigned monetary values."
            if is_non_monetary
            else None
        )
        formula = f"DUPLICATE_SUPPRESSED (counted under root ticket {root_ticket_id})"
        verification_status = "ESTIMATED"
        calc_inputs: dict[str, Any] = {"root_ticket_id": root_ticket_id, "double_count_suppressed": True}
    else:
        population_confirmed = _parse_non_negative_int(effective_inputs.get("population_confirmed"))
        population_estimated = _parse_non_negative_int(effective_inputs.get("population_estimated"))
        population_range_min = _parse_non_negative_int(effective_inputs.get("population_range_min"))
        population_range_max = _parse_non_negative_int(effective_inputs.get("population_range_max"))
        households_affected = _parse_non_negative_int(effective_inputs.get("households_affected"))

        src_ver = (
            str(data_source.verification_status).upper()
            if data_source is not None
            else str(effective_inputs.get("verification_status") or "UNVERIFIED").upper()
        )
        if src_ver not in ALLOWED_VERIFICATION_STATUSES:
            src_ver = "UNVERIFIED"
        pop_ver_status = src_ver

        # Only treat population as CONFIRMED when explicitly backed by a VERIFIED source.
        if population_confirmed is not None and data_source is not None and data_source.verification_status == "VERIFIED":
            pop_status = "CONFIRMED"
            facts_bucket.append({
                "field": "population_confirmed",
                "value": population_confirmed,
                "source_id": data_source.source_id,
            })
        elif population_confirmed is not None and effective_inputs.get("source_ref"):
            if pop_ver_status == "VERIFIED":
                pop_status = "CONFIRMED"
                facts_bucket.append({
                    "field": "population_confirmed",
                    "value": population_confirmed,
                    "source_ref": str(effective_inputs.get("source_ref")),
                })
            else:
                population_estimated = population_estimated if population_estimated is not None else population_confirmed
                population_confirmed = None
                pop_status = "ESTIMATED"
                estimated_bucket.append({
                    "field": "population_estimated",
                    "value": population_estimated,
                    "note": "Source not yet verified; held as estimate.",
                })
        elif population_estimated is not None or (population_range_min is not None and population_range_max is not None):
            pop_status = "ESTIMATED"
            estimated_bucket.append({
                "field": "population_estimated",
                "value": population_estimated,
                "range_min": population_range_min,
                "range_max": population_range_max,
                "assumptions": effective_inputs.get("population_assumptions"),
            })
        else:
            population_confirmed = None
            population_estimated = None
            pop_status = "UNAVAILABLE"
            missing_inputs.append("population_count")
            if not (data_source or effective_inputs.get("source_ref")):
                missing_inputs.append("population_source_ref")

        # Documented direct expenses / confirmed losses (never invented).
        raw_direct_loss = effective_inputs.get("confirmed_loss_paise")
        if raw_direct_loss is None:
            raw_direct_loss = effective_inputs.get("direct_expense_paise")
        confirmed_loss_paise = _parse_non_negative_int(raw_direct_loss)
        if confirmed_loss_paise is not None:
            facts_bucket.append({
                "field": "confirmed_loss_paise",
                "value": confirmed_loss_paise,
                "formatted_inr": format_inr(confirmed_loss_paise),
                "evidence_ref": effective_inputs.get("confirmed_loss_evidence_ref")
                or (data_source.reference if data_source else effective_inputs.get("source_ref")),
            })

        non_financial_disruption: str | None = None
        estimated_impact_paise: int | None = None
        pre_sla_impact_paise: int | None = None
        post_sla_impact_paise: int | None = None
        formula = ""
        calc_inputs = {
            "total_seconds": total_seconds,
            "pre_sla_seconds": pre_sla_seconds,
            "post_sla_seconds": post_sla_seconds,
            "duration_hours_str": hours_str,
        }
        if effective_inputs.get("confirmed_loss_evidence_ref"):
            calc_inputs["confirmed_loss_evidence_ref"] = effective_inputs["confirmed_loss_evidence_ref"]
        if effective_inputs.get("citizen_claims"):
            calc_inputs["citizen_claims"] = effective_inputs["citizen_claims"]
        if start_dt is not None:
            calc_inputs["disruption_start_at"] = _iso(start_dt)

        if is_non_monetary:
            # Explicit ethical safeguard: NEVER price human life, health, or safety!
            non_financial_disruption = (
                "Non-monetary health/safety service disruption; human life, injury, and health are never assigned monetary values."
            )
            formula = "NON_MONETARY (documented direct expenses only, if verified)"
            if confirmed_loss_paise is None:
                missing_inputs.append("documented_direct_expense_paise (optional)")
        else:
            policy = _get_active_approved_policy(db)
            rule = _lookup_impact_rule(policy, category_model, ticket)
            if rule is None:
                missing_inputs.append(f"impact_rule:{category_model}")
            else:
                pop_for_rule = population_confirmed if population_confirmed is not None else population_estimated
                est_val, rule_formula, rule_inputs, rule_missing = _compute_rule_estimate_paise(
                    rule,
                    total_seconds=total_seconds,
                    population_value=pop_for_rule,
                    households_affected=households_affected,
                )
                calc_inputs.update(rule_inputs)
                missing_inputs.extend(rule_missing)
                if est_val is not None:
                    estimated_impact_paise = est_val
                    formula = rule_formula
                    if total_seconds and total_seconds > 0:
                        post_sla_impact_paise = int(
                            (
                                Decimal(estimated_impact_paise)
                                * Decimal(post_sla_seconds)
                                / Decimal(total_seconds)
                            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                        )
                        pre_sla_impact_paise = estimated_impact_paise - post_sla_impact_paise
                    else:
                        pre_sla_impact_paise = 0
                        post_sla_impact_paise = 0
                    estimated_bucket.append({
                        "field": "estimated_impact_paise",
                        "value": estimated_impact_paise,
                        "formatted_inr": format_inr(estimated_impact_paise),
                        "pre_sla_impact_paise": pre_sla_impact_paise,
                        "post_sla_impact_paise": post_sla_impact_paise,
                        "rule_source_ref": rule.get("source_ref"),
                    })

        if confirmed_loss_paise is None and estimated_impact_paise is None:
            total_impact_paise = None
        else:
            total_impact_paise = (confirmed_loss_paise or 0) + (estimated_impact_paise or 0)

        attributable_impact_paise, attributable_delay_seconds = _compute_attributable_paise(
            db, ticket.ticket_id, post_sla_impact_paise
        )

        # Deduplicate missing_inputs while preserving order.
        missing_inputs = list(dict.fromkeys(missing_inputs))
        if (
            pop_status == "CONFIRMED"
            and (confirmed_loss_paise is not None or is_non_monetary)
            and not [m for m in missing_inputs if not m.endswith("(optional)")]
        ):
            verification_status = "VERIFIED"
        elif any(
            v is not None
            for v in (population_confirmed, population_estimated, confirmed_loss_paise, estimated_impact_paise)
        ):
            verification_status = "ESTIMATED"
        elif missing_inputs:
            verification_status = "INSUFFICIENT_DATA"
        else:
            verification_status = "PENDING_ASSESSMENT"

    units_json = {
        "currency": "INR",
        "monetary_storage": "integer_paise",
        "duration": "hours_decimal_string_and_seconds",
        "population": "persons_and_households",
    }
    facts_vs_estimates = {
        "facts": facts_bucket,
        "citizen_unverified": citizen_unverified,
        "inferred": inferred_bucket,
        "estimated": estimated_bucket,
        "unknown": list(missing_inputs),
    }

    pop_source_ref = (
        data_source.reference
        if data_source is not None
        else (str(effective_inputs.get("source_ref")).strip() if effective_inputs.get("source_ref") else None)
    )
    pop_coverage = (
        data_source.geographic_coverage
        if data_source is not None
        else (str(effective_inputs.get("coverage")).strip() if effective_inputs.get("coverage") else None)
    )

    if persist:
        if existing is None:
            row = GrievanceImpactAssessment(
                assessment_id=f"GIA-{uuid.uuid4().hex[:12].upper()}",
                ticket_id=ticket.ticket_id,
                created_at=now_dt,
            )
            db.add(row)
        else:
            row = existing

        row.incident_id = ticket.incident_id
        row.category = str(ticket.category or "")
        row.category_model = category_model
        row.calculation_version = CALCULATION_VERSION
        row.affected_infrastructure = (
            str(effective_inputs["affected_infrastructure"]).strip()[:240]
            if effective_inputs.get("affected_infrastructure")
            else None
        )
        row.jurisdiction = jurisdiction
        row.disruption_type = str(spec["disruption_type"])
        row.essential_services_json = list(spec["essential_services"])
        row.reported_duration_hours_str = hours_str
        row.service_restoration_at = restoration_dt
        row.population_confirmed = population_confirmed
        row.population_estimated = population_estimated
        row.population_range_min = population_range_min
        row.population_range_max = population_range_max
        row.households_affected = households_affected
        row.population_source_id = data_source.source_id if data_source else eff_source_id
        row.population_source_ref = pop_source_ref
        row.population_coverage = pop_coverage
        row.population_method = (
            str(effective_inputs["population_method"]).strip()[:300]
            if effective_inputs.get("population_method")
            else None
        )
        row.population_assumptions = (
            str(effective_inputs["population_assumptions"]).strip()[:500]
            if effective_inputs.get("population_assumptions")
            else None
        )
        row.population_verification_status = pop_ver_status
        row.population_status = pop_status
        row.currency = "INR"
        row.confirmed_loss_paise = confirmed_loss_paise
        row.estimated_impact_paise = estimated_impact_paise
        row.total_impact_paise = total_impact_paise
        row.pre_sla_impact_paise = pre_sla_impact_paise
        row.post_sla_impact_paise = post_sla_impact_paise
        row.attributable_impact_paise = attributable_impact_paise
        row.non_financial_disruption = non_financial_disruption
        row.formula = formula
        row.inputs_json = calc_inputs
        row.units_json = units_json
        row.missing_inputs_json = missing_inputs
        row.facts_vs_estimates_json = facts_vs_estimates
        row.verification_status = verification_status
        row.double_count_suppressed = suppressed
        row.last_calculated_at = now_dt
        row.updated_at = now_dt

        snapshot = ImpactSnapshot(
            snapshot_id=f"ISN-{uuid.uuid4().hex[:12].upper()}",
            ticket_id=ticket.ticket_id,
            incident_id=ticket.incident_id,
            department_id=str(ticket.department_id or ""),
            disruption_seconds=int(total_seconds or 0),
            overdue_seconds=int(post_sla_seconds or 0),
            attributable_delay_seconds=int(attributable_delay_seconds or 0),
            estimated_impact_paise=estimated_impact_paise,
            confirmed_loss_paise=confirmed_loss_paise,
            population_confirmed=population_confirmed,
            population_estimated=population_estimated,
            captured_at=now_dt,
        )
        db.add(snapshot)
        db.flush()
        return serialize_impact_assessment(row)

    transient = GrievanceImpactAssessment(
        assessment_id="TRANSIENT",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        category=str(ticket.category or ""),
        category_model=category_model,
        calculation_version=CALCULATION_VERSION,
        affected_infrastructure=(
            str(effective_inputs["affected_infrastructure"]).strip()[:240]
            if effective_inputs.get("affected_infrastructure")
            else None
        ),
        jurisdiction=jurisdiction,
        disruption_type=str(spec["disruption_type"]),
        essential_services_json=list(spec["essential_services"]),
        reported_duration_hours_str=hours_str,
        service_restoration_at=restoration_dt,
        population_confirmed=population_confirmed,
        population_estimated=population_estimated,
        population_range_min=population_range_min,
        population_range_max=population_range_max,
        households_affected=households_affected,
        population_source_id=data_source.source_id if data_source else eff_source_id,
        population_source_ref=pop_source_ref,
        population_coverage=pop_coverage,
        population_method=(
            str(effective_inputs["population_method"]).strip()[:300]
            if effective_inputs.get("population_method")
            else None
        ),
        population_assumptions=(
            str(effective_inputs["population_assumptions"]).strip()[:500]
            if effective_inputs.get("population_assumptions")
            else None
        ),
        population_verification_status=pop_ver_status,
        population_status=pop_status,
        currency="INR",
        confirmed_loss_paise=confirmed_loss_paise,
        estimated_impact_paise=estimated_impact_paise,
        total_impact_paise=total_impact_paise,
        pre_sla_impact_paise=pre_sla_impact_paise,
        post_sla_impact_paise=post_sla_impact_paise,
        attributable_impact_paise=attributable_impact_paise,
        non_financial_disruption=non_financial_disruption,
        formula=formula,
        inputs_json=calc_inputs,
        units_json=units_json,
        missing_inputs_json=missing_inputs,
        facts_vs_estimates_json=facts_vs_estimates,
        verification_status=verification_status,
        double_count_suppressed=suppressed,
        last_calculated_at=now_dt,
        created_at=now_dt,
        updated_at=now_dt,
    )
    return serialize_impact_assessment(transient)


def summarize_civic_impact(db: Session, *, department_id: str | None = None) -> dict[str, Any]:
    """Return honest non-double-counted civic impact aggregates (None when no records support a metric)."""
    rows = db.query(GrievanceImpactAssessment).all()
    if department_id:
        dept_tickets = {
            t.ticket_id
            for t in db.query(Ticket).filter(Ticket.department_id == department_id).all()
        }
        rows = [r for r in rows if r.ticket_id in dept_tickets]

    suppressed_count = sum(1 for r in rows if r.double_count_suppressed)
    active_rows = [r for r in rows if not r.double_count_suppressed]

    def _sum_optional(field_name: str) -> int | None:
        vals = [getattr(r, field_name) for r in active_rows if getattr(r, field_name) is not None]
        return sum(int(v) for v in vals) if vals else None

    confirmed_loss_paise = _sum_optional("confirmed_loss_paise")
    estimated_impact_paise = _sum_optional("estimated_impact_paise")
    total_impact_paise = _sum_optional("total_impact_paise")
    pre_sla_impact_paise = _sum_optional("pre_sla_impact_paise")
    post_sla_impact_paise = _sum_optional("post_sla_impact_paise")
    attributable_impact_paise = _sum_optional("attributable_impact_paise")
    population_confirmed = _sum_optional("population_confirmed")
    population_estimated = _sum_optional("population_estimated")
    households_affected = _sum_optional("households_affected")

    status_counts: dict[str, int] = {}
    missing_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    for r in active_rows:
        st = str(r.verification_status or "INSUFFICIENT_DATA")
        status_counts[st] = status_counts.get(st, 0) + 1
        cm = str(r.category_model or "GENERAL_CIVIC")
        category_counts[cm] = category_counts.get(cm, 0) + 1
        for m in r.missing_inputs_json or []:
            key = str(m)
            missing_counts[key] = missing_counts.get(key, 0) + 1

    return {
        "department_id": department_id,
        "currency": "INR",
        "assessments_count": len(active_rows),
        "double_count_suppressed_count": suppressed_count,
        "population_confirmed": population_confirmed,
        "population_estimated": population_estimated,
        "households_affected": households_affected,
        "confirmed_loss_paise": confirmed_loss_paise,
        "confirmed_loss_inr": format_inr(confirmed_loss_paise),
        "estimated_impact_paise": estimated_impact_paise,
        "estimated_impact_inr": format_inr(estimated_impact_paise),
        "total_impact_paise": total_impact_paise,
        "total_impact_inr": format_inr(total_impact_paise),
        "pre_sla_impact_paise": pre_sla_impact_paise,
        "pre_sla_impact_inr": format_inr(pre_sla_impact_paise),
        "post_sla_impact_paise": post_sla_impact_paise,
        "post_sla_impact_inr": format_inr(post_sla_impact_paise),
        "attributable_impact_paise": attributable_impact_paise,
        "attributable_impact_inr": format_inr(attributable_impact_paise),
        "status_counts": status_counts,
        "category_counts": category_counts,
        "data_gaps": missing_counts,
        "has_verified_monetary_data": confirmed_loss_paise is not None,
        "has_verified_population_data": population_confirmed is not None,
    }
