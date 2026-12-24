"""Deterministic statistical engine for Agent 05 Predictive Intelligence.

Zero custom machine learning models, zero training, zero arbitrary probability inflation.
Implements:
- Locality spelling normalization (preserving original values)
- Right-censored Kaplan-Meier survival estimation S(t)
- Conditional SLA breach probability P(T > D | T > a) = S(D) / S(a)
- Conditional remaining duration quantiles (P50, P75, P90)
- 5-level compatible cohort fallback (handles C014=4, C027=7, D009=0)
- Reusable cached historical statistical profiles
- Beta-Binomial recurrence estimation (7/30/90d) separating duplicates vs independent incidents
- Explicit 7-state SLA status classification
"""

from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import CategoryMaster, Department, GrievanceHistory, Incident, Ticket

_RESOLVED_HIST = frozenset({"resolved", "closed"})
_RESOLVED_LIVE = frozenset({"resolved", "closed", "closed_auto", "completed"})
_NON_ALPHA_NUM_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")

MIN_RESOLVED_SAMPLES = 8
RECURRENCE_ALPHA = 1.0
RECURRENCE_BETA = 4.0
MIN_RECURRENCE_COHORT = 3

# Canonical locality spelling variants observed in HackFusion Nanded dataset
_LOCALITY_ALIASES: dict[str, str] = {
    "wazirabad": "vazirabad",
    "vazirabad": "vazirabad",
    "deglur": "degloor",
    "degloor": "degloor",
    "naigaon khairgaon": "naigaon",
    "naigaon": "naigaon",
    "himayat nagar": "himayatnagar",
    "himayatnagar": "himayatnagar",
    "shiwaji nagar": "shivaji nagar",
    "shivajinagar": "shivaji nagar",
}

_TALUKA_ALIASES: dict[str, str] = {
    "deglur": "degloor",
    "degloor": "degloor",
    "naigaon khairgaon": "naigaon",
    "naigaon": "naigaon",
    "himayat nagar": "himayatnagar",
    "himayatnagar": "himayatnagar",
}

# Thread-safe TTL cache for historical statistical profiles
_CACHE_LOCK = threading.Lock()
_PROFILE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 300.0


def invalidate_prediction_cache() -> None:
    """Clear cached historical statistical profiles when grievance data changes."""
    with _CACHE_LOCK:
        _PROFILE_CACHE.clear()


def normalize_locality(raw: str | None) -> str:
    """Normalize locality spelling variants while keeping lookup deterministic."""
    if not raw:
        return ""
    cleaned = _NON_ALPHA_NUM_RE.sub(" ", raw.strip().lower())
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return ""
    return _LOCALITY_ALIASES.get(cleaned, cleaned)


def normalize_taluka(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = _NON_ALPHA_NUM_RE.sub(" ", raw.strip().lower())
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return ""
    return _TALUKA_ALIASES.get(cleaned, cleaned)


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def percentile(sorted_vals: list[float], pct: float) -> float:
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
    return round(float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac), 2)


def _sla_bucket_compat(sla_days: int) -> str:
    """Group SLA targets into compatible bands so unrelated SLAs aren't blindly mixed."""
    if sla_days <= 2:
        return "short_1_2d"
    if sla_days <= 5:
        return "standard_3_5d"
    if sla_days <= 10:
        return "medium_6_10d"
    return "long_11d_plus"


def fit_kaplan_meier(observations: list[tuple[float, bool]]) -> list[tuple[float, float]]:
    """Compute step-function Kaplan-Meier survival curve [(time, S(t)), ...].

    Each observation is (duration_days, event_observed):
    - event_observed=True  -> resolved/closed case (exact duration known)
    - event_observed=False -> unresolved right-censored case (still open at observation cutoff)
    """
    if not observations:
        return []
    events_at: dict[float, int] = defaultdict(int)
    censored_at: dict[float, int] = defaultdict(int)
    for raw_t, observed in observations:
        t = max(0.0, float(raw_t))
        if observed:
            events_at[t] += 1
        else:
            censored_at[t] += 1

    times = sorted(set(events_at.keys()) | set(censored_at.keys()))
    n_at_risk = len(observations)
    survival = 1.0
    curve: list[tuple[float, float]] = [(0.0, 1.0)]
    for t in times:
        d = events_at.get(t, 0)
        c = censored_at.get(t, 0)
        if d > 0 and n_at_risk > 0:
            survival *= max(0.0, 1.0 - (d / float(n_at_risk)))
            curve.append((round(t, 4), round(survival, 6)))
        n_at_risk -= d + c
    return curve


def km_survival_at(curve: list[tuple[float, float]], t: float) -> float:
    """Evaluate step-function S(t) = P(T > t)."""
    if not curve:
        return 1.0
    if t <= 0.0:
        return curve[0][1]
    val = curve[0][1]
    for ct, cs in curve:
        if ct <= t:
            val = cs
        else:
            break
    return val


def km_quantile_conditional(
    curve: list[tuple[float, float]],
    *,
    age_days: float,
    quantile: float,
) -> float | None:
    """Compute conditional total duration t >= age_days such that P(T <= t | T > age_days) >= quantile.

    Returns None when the curve never drops far enough to observe that quantile.
    """
    if not curve:
        return None
    s_a = km_survival_at(curve, age_days)
    if s_a <= 1e-6:
        return None
    target_s = s_a * (1.0 - quantile)
    for ct, cs in curve:
        if ct < age_days:
            continue
        if cs <= target_s:
            return round(ct, 2)
    return None


def _evidence_quality(n_resolved: int, fallback_level: str) -> str:
    if fallback_level == "insufficient_evidence" or n_resolved < 3:
        return "INSUFFICIENT"
    if fallback_level == "subcategory" and n_resolved >= 20:
        return "HIGH"
    if fallback_level == "subcategory" and n_resolved >= 8:
        return "MEDIUM"
    if n_resolved >= 12:
        return "MEDIUM"
    return "LOW"


def load_historical_observations(
    db: Session,
    *,
    as_of: date | None = None,
    include_live: bool = True,
) -> tuple[list[dict[str, Any]], date]:
    """Load structured historical observations respecting right-censoring and optional cutoff date.

    Never substitutes 0 for missing resolution dates and never treats unresolved records as completed.
    """
    rows = db.query(GrievanceHistory).all()
    all_dates: list[date] = []
    for r in rows:
        if r.submission_date:
            all_dates.append(r.submission_date)
        if r.resolution_date:
            all_dates.append(r.resolution_date)
    obs_cutoff = as_of or (max(all_dates) if all_dates else datetime.now(timezone.utc).date())

    records: list[dict[str, Any]] = []
    for r in rows:
        sub_dt = r.submission_date
        if sub_dt is None:
            continue
        if as_of is not None and sub_dt > as_of:
            # Strict future-data leakage prevention
            continue

        status_low = (r.status or "").strip().lower()
        res_dt = r.resolution_date
        # Outcome is only observable if resolved on or before obs_cutoff
        is_resolved_by_cutoff = (
            status_low in _RESOLVED_HIST
            and res_dt is not None
            and res_dt >= sub_dt
            and res_dt <= obs_cutoff
        )
        if is_resolved_by_cutoff:
            dur = float((res_dt - sub_dt).days)
            observed = True
            breached = dur > float(r.sla_days or 5)
        else:
            dur = float(max(0, (obs_cutoff - sub_dt).days))
            observed = False
            breached = False

        sla_days = max(1, int(r.sla_days or 5))
        records.append(
            {
                "id": r.grievance_id,
                "source": "history",
                "data_origin": r.data_origin or "SYNTHETIC_ARCHIVE",
                "category_id": r.category_id,
                "category": r.category,
                "subcategory": r.subcategory,
                "department_id": r.department_id,
                "priority": (r.priority or "MEDIUM").upper(),
                "sla_days": sla_days,
                "sla_band": _sla_bucket_compat(sla_days),
                "taluka": (r.broad_location_taluka or "").strip(),
                "normalized_taluka": normalize_taluka(r.broad_location_taluka),
                "locality": (r.broad_location_locality or "").strip(),
                "normalized_locality": normalize_locality(r.broad_location_locality),
                "submission_date": sub_dt,
                "resolution_date": res_dt if is_resolved_by_cutoff else None,
                "duration_days": dur,
                "observed": observed,
                "breached": breached,
                "sensitive": bool(r.sensitive or r.identity_hiding),
            }
        )

    if include_live and as_of is None:
        live_rows = db.query(Ticket).all()
        today_utc = datetime.now(timezone.utc).date()
        for t in live_rows:
            c_dt = as_utc(t.created_at)
            if c_dt is None:
                continue
            sub_d = c_dt.date()
            r_dt = as_utc(t.resolved_at or t.closed_at)
            is_res = (t.status or "").strip().lower() in _RESOLVED_LIVE and r_dt is not None
            sla_days = max(1, int(t.sla_days or 5))
            if is_res and r_dt is not None:
                dur = max(0.0, (r_dt - c_dt).total_seconds() / 86400.0)
                observed = True
                breached = dur > float(sla_days)
                res_date = r_dt.date()
            else:
                dur = max(0.0, (datetime.now(timezone.utc) - c_dt).total_seconds() / 86400.0)
                observed = False
                breached = False
                res_date = None
            records.append(
                {
                    "id": t.ticket_id,
                    "source": "live",
                    "data_origin": "LIVE_DATABASE",
                    "category_id": t.category_id,
                    "category": t.category,
                    "subcategory": t.subcategory,
                    "department_id": t.department_id,
                    "priority": (t.priority_band or t.urgency or "MEDIUM").upper(),
                    "sla_days": sla_days,
                    "sla_band": _sla_bucket_compat(sla_days),
                    "taluka": (t.broad_location_taluka or "").strip(),
                    "normalized_taluka": normalize_taluka(t.broad_location_taluka),
                    "locality": (t.broad_location_locality or "").strip(),
                    "normalized_locality": normalize_locality(t.broad_location_locality),
                    "submission_date": sub_d,
                    "resolution_date": res_date,
                    "duration_days": dur,
                    "observed": observed,
                    "breached": breached,
                    "sensitive": bool(t.sensitive or t.identity_hiding or t.restricted),
                    "incident_id": t.incident_id,
                    "cutoff_ref": today_utc,
                }
            )

    return records, obs_cutoff


def _summarize_cohort(rows: list[dict[str, Any]], obs_cutoff: date) -> dict[str, Any]:
    total = len(rows)
    resolved_rows = [r for r in rows if r["observed"]]
    unresolved_count = total - len(resolved_rows)
    breach_count = sum(1 for r in resolved_rows if r["breached"])
    resolved_durs = sorted(float(r["duration_days"]) for r in resolved_rows)
    obs_pairs = [(float(r["duration_days"]), bool(r["observed"])) for r in rows]
    km_curve = fit_kaplan_meier(obs_pairs)
    sub_dates = [r["submission_date"] for r in rows if r.get("submission_date")]
    breach_rate = round(breach_count / len(resolved_rows), 4) if resolved_rows else None
    return {
        "total": total,
        "resolved": len(resolved_rows),
        "unresolved": unresolved_count,
        "sla_breach_count": breach_count,
        "breach_rate": breach_rate,
        "p50_days": percentile(resolved_durs, 0.50) if resolved_durs else None,
        "p75_days": percentile(resolved_durs, 0.75) if resolved_durs else None,
        "p90_days": percentile(resolved_durs, 0.90) if resolved_durs else None,
        "km_curve": km_curve,
        "resolved_durations": resolved_durs,
        "observation_start": min(sub_dates).isoformat() if sub_dates else None,
        "observation_end": obs_cutoff.isoformat(),
    }


def get_historical_profiles(
    db: Session,
    *,
    as_of: date | None = None,
    include_live: bool = True,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Build or return cached statistical profiles across all cohorts."""
    bind = db.get_bind()
    engine = getattr(bind, "engine", bind)
    db_key = f"{id(engine)}|{getattr(engine, 'url', '')}"
    cache_key = f"{db_key}|{as_of.isoformat() if as_of else 'LIVE'}|{int(include_live)}"
    now_mono = time.monotonic()
    if not force_refresh and as_of is None:
        with _CACHE_LOCK:
            cached = _PROFILE_CACHE.get(cache_key)
            if cached and (now_mono - cached[0]) < _CACHE_TTL_SECONDS:
                return cached[1]

    records, obs_cutoff = load_historical_observations(db, as_of=as_of, include_live=include_live)
    masters = {m.category_id: m for m in db.query(CategoryMaster).all()}
    departments = {d.department_id: d.department_name for d in db.query(Department).all()}

    by_subcat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_main_cat_band: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_main_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_dept_band: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_dept: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_band: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_priority: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_taluka: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_locality: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_cat_loc: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for r in records:
        by_subcat[r["category_id"]].append(r)
        by_main_cat_band[(r["category"], r["sla_band"])].append(r)
        by_main_cat[r["category"]].append(r)
        by_dept_band[(r["department_id"], r["sla_band"])].append(r)
        by_dept[r["department_id"]].append(r)
        by_band[r["sla_band"]].append(r)
        by_priority[r["priority"]].append(r)
        if r["normalized_taluka"]:
            by_taluka[r["normalized_taluka"]].append(r)
        if r["normalized_locality"]:
            by_locality[r["normalized_locality"]].append(r)
            by_cat_loc[(r["category_id"], r["normalized_locality"])].append(r)

    profile_bundle = {
        "calculated_at": datetime.now(timezone.utc).isoformat(),
        "observation_cutoff": obs_cutoff.isoformat(),
        "data_provenance": "SYNTHETIC_ARCHIVE + LIVE_DATABASE" if include_live else "SYNTHETIC_ARCHIVE",
        "records": records,
        "masters": masters,
        "departments": departments,
        "subcategories": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_subcat.items()},
        "main_category_bands": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_main_cat_band.items()},
        "main_categories": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_main_cat.items()},
        "department_bands": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_dept_band.items()},
        "departments_stats": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_dept.items()},
        "sla_bands": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_band.items()},
        "priorities": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_priority.items()},
        "talukas": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_taluka.items()},
        "localities": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_locality.items()},
        "category_localities": {k: _summarize_cohort(v, obs_cutoff) for k, v in by_cat_loc.items()},
        "district": _summarize_cohort(records, obs_cutoff),
    }

    if as_of is None:
        with _CACHE_LOCK:
            if len(_PROFILE_CACHE) >= 8 and cache_key not in _PROFILE_CACHE:
                oldest_key = min(_PROFILE_CACHE, key=lambda k: _PROFILE_CACHE[k][0])
                _PROFILE_CACHE.pop(oldest_key, None)
            _PROFILE_CACHE[cache_key] = (now_mono, profile_bundle)
    return profile_bundle


def select_compatible_cohort(
    profiles: dict[str, Any],
    *,
    category_id: str,
    category: str,
    department_id: str,
    sla_days: int,
) -> tuple[dict[str, Any] | None, str]:
    """Select historical cohort using strict 5-level compatible fallback order.

    1. subcategory (>= 8 resolved)
    2. main_category_compatible (same main category + SLA band, >= 8 resolved)
    3. department_compatible (same dept + SLA band, >= 8 resolved)
    4. district_compatible (same SLA band district-wide, >= 8 resolved)
    5. insufficient_evidence (never blindly mixes unrelated SLA targets)
    """
    band = _sla_bucket_compat(sla_days)

    sub = profiles["subcategories"].get(category_id)
    if sub and sub["resolved"] >= MIN_RESOLVED_SAMPLES:
        return sub, "subcategory"

    mc_band = profiles["main_category_bands"].get((category, band))
    if mc_band and mc_band["resolved"] >= MIN_RESOLVED_SAMPLES:
        return mc_band, "main_category_compatible"

    dept_band = profiles["department_bands"].get((department_id, band))
    if dept_band and dept_band["resolved"] >= MIN_RESOLVED_SAMPLES:
        return dept_band, "department_compatible"

    dist_band = profiles["sla_bands"].get(band)
    if dist_band and dist_band["resolved"] >= MIN_RESOLVED_SAMPLES:
        return dist_band, "district_compatible"

    # Surface the richest non-empty cohort for transparency while explicitly labeling INSUFFICIENT
    fallback = sub or mc_band or dept_band or dist_band
    return fallback, "insufficient_evidence"


def compute_sla_prediction(
    *,
    ticket: Ticket,
    profiles: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute exact 7-state SLA breach prediction via right-censored Kaplan-Meier survival."""
    cur_now = as_utc(now) or datetime.now(timezone.utc)
    created = as_utc(ticket.created_at) or cur_now
    deadline = as_utc(ticket.sla_deadline) or (created + timedelta(days=max(1, int(ticket.sla_days or 5))))
    sla_days = max(1, int(ticket.sla_days or 5))
    age_days = max(0.0, (cur_now - created).total_seconds() / 86400.0)
    remaining_hours = round((deadline - cur_now).total_seconds() / 3600.0, 2)
    status_low = (ticket.status or "").strip().lower()
    resolved_dt = as_utc(ticket.resolved_at or ticket.closed_at)

    cohort, fallback_level = select_compatible_cohort(
        profiles,
        category_id=ticket.category_id,
        category=ticket.category,
        department_id=ticket.department_id,
        sla_days=sla_days,
    )
    sub_cohort = profiles["subcategories"].get(ticket.category_id)
    raw_sub_resolved = sub_cohort["resolved"] if sub_cohort else 0
    eff_resolved = cohort["resolved"] if cohort else 0
    eff_total = cohort["total"] if cohort else 0
    hist_breach_rate = cohort["breach_rate"] if cohort else None
    evidence_quality = _evidence_quality(eff_resolved, fallback_level)

    # Exact resolved/breached state separation
    if status_low in _RESOLVED_LIVE or resolved_dt is not None:
        done_dt = resolved_dt or cur_now
        actual_days = round(max(0.0, (done_dt - created).total_seconds() / 86400.0), 2)
        sla_state = "RESOLVED_AFTER_SLA" if actual_days > float(sla_days) else "RESOLVED_WITHIN_SLA"
        return {
            "sla_state": sla_state,
            "predicted_breach_risk": None,
            "p_survival_km": None,
            "p_smooth": None,
            "sla_days": sla_days,
            "sla_deadline": deadline.isoformat(),
            "age_days": round(age_days, 2),
            "remaining_hours": remaining_hours,
            "actual_resolution_days": actual_days,
            "historical_sample_size": raw_sub_resolved,
            "effective_sample_size": eff_resolved,
            "effective_total_with_censored": eff_total,
            "historical_breach_rate": hist_breach_rate,
            "fallback_level": fallback_level,
            "evidence_quality": evidence_quality,
            "prediction_timestamp": cur_now.isoformat(),
            "data_provenance": profiles["data_provenance"],
        }

    if cur_now >= deadline or age_days >= float(sla_days):
        return {
            "sla_state": "ALREADY_BREACHED",
            "predicted_breach_risk": None,
            "p_survival_km": 1.0,
            "p_smooth": None,
            "sla_days": sla_days,
            "sla_deadline": deadline.isoformat(),
            "age_days": round(age_days, 2),
            "remaining_hours": remaining_hours,
            "historical_sample_size": raw_sub_resolved,
            "effective_sample_size": eff_resolved,
            "effective_total_with_censored": eff_total,
            "historical_breach_rate": hist_breach_rate,
            "fallback_level": fallback_level,
            "evidence_quality": evidence_quality,
            "prediction_timestamp": cur_now.isoformat(),
            "data_provenance": profiles["data_provenance"],
        }

    if cohort is None or fallback_level == "insufficient_evidence" or not cohort["km_curve"]:
        return {
            "sla_state": "INSUFFICIENT_EVIDENCE",
            "predicted_breach_risk": None,
            "p_survival_km": None,
            "p_smooth": None,
            "sla_days": sla_days,
            "sla_deadline": deadline.isoformat(),
            "age_days": round(age_days, 2),
            "remaining_hours": remaining_hours,
            "historical_sample_size": raw_sub_resolved,
            "effective_sample_size": eff_resolved,
            "effective_total_with_censored": eff_total,
            "historical_breach_rate": hist_breach_rate,
            "fallback_level": "insufficient_evidence",
            "evidence_quality": "INSUFFICIENT",
            "prediction_timestamp": cur_now.isoformat(),
            "data_provenance": profiles["data_provenance"],
        }

    # Right-censored conditional Kaplan-Meier survival: P(T > D | T > a) = S(D) / S(a)
    curve = cohort["km_curve"]
    s_a = km_survival_at(curve, age_days)
    s_d = km_survival_at(curve, float(sla_days))
    if s_a > 1e-6:
        p_km = max(0.0, min(1.0, s_d / s_a))
    else:
        p_km = float(hist_breach_rate or 0.0)

    # Empirical Bayes smoothing against district compatible breach rate (m = 5 pseudo-cases)
    district_rate = profiles["sla_bands"].get(_sla_bucket_compat(sla_days), {}).get("breach_rate")
    if district_rate is None:
        district_rate = profiles["district"]["breach_rate"] or 0.5
    m_prior = 5.0
    p_smooth = round(max(0.01, min(0.99, (p_km * eff_resolved + m_prior * district_rate) / (eff_resolved + m_prior))), 4)
    p_km = round(p_km, 4)

    if p_smooth >= 0.65:
        sla_state = "PREDICTED_HIGH_RISK"
    elif p_smooth >= 0.40:
        sla_state = "PREDICTED_AT_RISK"
    else:
        sla_state = "WITHIN_SLA"

    return {
        "sla_state": sla_state,
        "predicted_breach_risk": p_smooth,
        "p_survival_km": p_km,
        "p_smooth": p_smooth,
        "s_at_age": round(s_a, 4),
        "s_at_deadline": round(s_d, 4),
        "sla_days": sla_days,
        "sla_deadline": deadline.isoformat(),
        "age_days": round(age_days, 2),
        "remaining_hours": remaining_hours,
        "historical_sample_size": raw_sub_resolved,
        "effective_sample_size": eff_resolved,
        "effective_total_with_censored": eff_total,
        "historical_breach_rate": hist_breach_rate,
        "fallback_level": fallback_level,
        "evidence_quality": evidence_quality,
        "prediction_timestamp": cur_now.isoformat(),
        "data_provenance": profiles["data_provenance"],
    }


def conditional_resolved_quantiles(
    resolved_durations: list[float],
    *,
    age_days: float,
) -> tuple[float | None, float | None, float | None, int]:
    """Compute conditional P50/P75/P90 total duration over resolved cases surviving past age_days.

    Avoids right-censoring tail flatline (e.g. 38% permanently open archive cases keeping S(t) > 0.10)
    while strictly conditioning on T >= age_days.
    """
    surviving = sorted(float(d) for d in resolved_durations if float(d) >= age_days)
    if len(surviving) < 3:
        return None, None, None, len(surviving)
    return (
        percentile(surviving, 0.50),
        percentile(surviving, 0.75),
        percentile(surviving, 0.90),
        len(surviving),
    )


def estimate_resolution_time(
    *,
    category_id: str,
    category: str,
    department_id: str,
    sla_days: int,
    age_days: float,
    created_at: datetime | None,
    profiles: dict[str, Any],
    is_resolved: bool = False,
) -> dict[str, Any]:
    """Estimate P50/P75/P90 total duration and conditional remaining duration given elapsed age."""
    cohort, fallback_level = select_compatible_cohort(
        profiles,
        category_id=category_id,
        category=category,
        department_id=department_id,
        sla_days=sla_days,
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    if cohort is None or fallback_level == "insufficient_evidence" or not cohort["resolved_durations"]:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "expected_total_days_range": None,
            "expected_remaining_days_range": None,
            "estimated_resolution_date_range": None,
            "historical_p50_days": None,
            "historical_p75_days": None,
            "historical_p90_days": None,
            "sample_size_n": cohort["resolved"] if cohort else 0,
            "fallback_level": "insufficient_evidence",
            "evidence_quality": "INSUFFICIENT",
            "guaranteed_deadline": False,
            "prediction_timestamp": now_iso,
            "data_provenance": profiles["data_provenance"],
        }

    p50_hist = cohort["p50_days"]
    p75_hist = cohort["p75_days"]
    p90_hist = cohort["p90_days"]
    curve = cohort["km_curve"]

    # Conditional duration distribution T | T >= age_days
    if is_resolved or age_days <= 0.0:
        cond_p50 = p50_hist
        cond_p75 = p75_hist
        cond_p90 = p90_hist
        surviving_n = len(cohort["resolved_durations"])
    else:
        cond_p50, cond_p75, cond_p90, surviving_n = conditional_resolved_quantiles(
            cohort["resolved_durations"], age_days=age_days
        )
        if cond_p50 is None:
            # Fallback to KM conditional quantile when surviving resolved tail is sparse
            cond_p50 = km_quantile_conditional(curve, age_days=age_days, quantile=0.50)
            cond_p75 = km_quantile_conditional(curve, age_days=age_days, quantile=0.75)
            cond_p90 = km_quantile_conditional(curve, age_days=age_days, quantile=0.90)
        if cond_p50 is None and cond_p90 is None:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "expected_total_days_range": None,
                "expected_remaining_days_range": None,
                "estimated_resolution_date_range": None,
                "historical_p50_days": p50_hist,
                "historical_p75_days": p75_hist,
                "historical_p90_days": p90_hist,
                "sample_size_n": surviving_n,
                "fallback_level": fallback_level,
                "evidence_quality": "LOW",
                "guaranteed_deadline": False,
                "note": f"Grievance age ({age_days:.1f}d) exceeds observed conditional surviving duration history.",
                "prediction_timestamp": now_iso,
                "data_provenance": profiles["data_provenance"],
            }
        max_obs = max(cohort["resolved_durations"])
        if cond_p50 is None:
            cond_p50 = round(max(age_days, max_obs), 2)
        if cond_p75 is None:
            cond_p75 = round(max(cond_p50, max_obs), 2)
        if cond_p90 is None:
            cond_p90 = round(max(cond_p75, max_obs), 2)

    rem_lo = round(max(0.0, (cond_p50 or 0.0) - age_days), 1)
    rem_hi = round(max(rem_lo, (cond_p90 or 0.0) - age_days), 1)
    tot_lo = round(max(age_days, cond_p50 or 0.0), 1)
    tot_hi = round(max(tot_lo, cond_p90 or 0.0), 1)

    base_dt = as_utc(created_at) or datetime.now(timezone.utc)
    est_start = (base_dt + timedelta(days=tot_lo)).date().isoformat()
    est_end = (base_dt + timedelta(days=tot_hi)).date().isoformat()

    return {
        "status": "ESTIMATED",
        "expected_total_days_range": [tot_lo, tot_hi],
        "expected_remaining_days_range": [rem_lo, rem_hi],
        "estimated_resolution_date_range": [est_start, est_end],
        "historical_p50_days": p50_hist,
        "historical_p75_days": p75_hist,
        "historical_p90_days": p90_hist,
        "sample_size_n": cohort["resolved"],
        "fallback_level": fallback_level,
        "evidence_quality": _evidence_quality(cohort["resolved"], fallback_level),
        "guaranteed_deadline": False,
        "prediction_timestamp": now_iso,
        "data_provenance": profiles["data_provenance"],
    }


def predict_recurrence_cohorts(
    db: Session,
    *,
    profiles: dict[str, Any],
    window_days: int = 30,
    department_id: str | None = None,
    alpha: float = RECURRENCE_ALPHA,
    beta: float = RECURRENCE_BETA,
) -> dict[str, Any]:
    """Compute Beta-Binomial recurrence prediction per (category, normalized_locality) & subcategory.

    Uses Agent 04 live Incident records so duplicate reports never inflate recurrence counts.
    Clearly flags insufficient follow-up or synthetic-archive ground truth limits.
    """
    eff_window = window_days if window_days in (7, 30, 90) else 30
    obs_cutoff = date.fromisoformat(profiles["observation_cutoff"])
    now_iso = datetime.now(timezone.utc).isoformat()
    hist_records = [r for r in profiles["records"] if r["source"] == "history"]
    if department_id:
        hist_records = [r for r in hist_records if r["department_id"] == department_id]

    # Group historical records by (category_id, normalized_locality)
    cohort_map: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in hist_records:
        if r["normalized_locality"]:
            cohort_map[(r["category_id"], r["normalized_locality"])].append(r)

    locality_cohorts: list[dict[str, Any]] = []
    subcat_agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"eligible": 0, "recurred": 0, "incidents": 0, "intervals": [], "localities": set(), "category": "", "subcategory": "", "department_id": ""}
    )

    for (cat_id, norm_loc), rows in cohort_map.items():
        rows_sorted = sorted(rows, key=lambda x: x["submission_date"])
        # Treat reports separated by >= 1 day after a prior resolution (or > 7d gap) as distinct events
        eligible_n = 0
        recurred_r = 0
        intervals: list[int] = []
        last_rec_date: date | None = None

        for i, cur in enumerate(rows_sorted):
            sub_d = cur["submission_date"]
            # Must have full follow-up window available prior to observation cutoff
            if sub_d + timedelta(days=eff_window) > obs_cutoff:
                continue
            eligible_n += 1
            for nxt in rows_sorted[i + 1 :]:
                gap = (nxt["submission_date"] - sub_d).days
                if gap <= 0:
                    continue
                if gap > eff_window:
                    break
                # Distinguish post-resolution recurrence vs ongoing issue
                if cur["resolution_date"] and nxt["submission_date"] > cur["resolution_date"]:
                    recurred_r += 1
                    intervals.append(gap)
                    last_rec_date = nxt["submission_date"]
                    break
                if gap >= 7:
                    recurred_r += 1
                    intervals.append(gap)
                    last_rec_date = nxt["submission_date"]
                    break

        sample_meta = rows_sorted[0]
        sa = subcat_agg[cat_id]
        sa["eligible"] += eligible_n
        sa["recurred"] += recurred_r
        sa["incidents"] += len(rows_sorted)
        sa["intervals"].extend(intervals)
        sa["localities"].add(norm_loc)
        sa["category"] = sample_meta["category"]
        sa["subcategory"] = sample_meta["subcategory"]
        sa["department_id"] = sample_meta["department_id"]

        if eligible_n >= MIN_RECURRENCE_COHORT:
            prob = round((recurred_r + alpha) / (eligible_n + alpha + beta), 4)
            quality = "MEDIUM" if eligible_n >= 10 else "LOW"
            risk_label = "HIGH" if prob >= 0.45 else ("MODERATE" if prob >= 0.25 else "LOW")
        else:
            prob = None
            quality = "INSUFFICIENT"
            risk_label = "INSUFFICIENT_EVIDENCE"

        locality_cohorts.append(
            {
                "category_id": cat_id,
                "category": sample_meta["category"],
                "subcategory": sample_meta["subcategory"],
                "department_id": sample_meta["department_id"],
                "normalized_locality": norm_loc,
                "display_locality": sample_meta["locality"],
                "taluka": sample_meta["taluka"],
                "window_days": eff_window,
                "historical_incidents": len(rows_sorted),
                "eligible_with_followup": eligible_n,
                "confirmed_recurrences": recurred_r,
                "probability": prob,
                "risk_level": risk_label,
                "avg_interval_days": round(sum(intervals) / len(intervals), 1) if intervals else None,
                "last_recurrence_date": last_rec_date.isoformat() if last_rec_date else None,
                "evidence_quality": quality,
                "supporting_refs": [r["id"] for r in rows_sorted[-3:] if not r["sensitive"]],
            }
        )

    locality_cohorts.sort(
        key=lambda x: (x["probability"] if x["probability"] is not None else -1.0, x["historical_incidents"]),
        reverse=True,
    )

    subcategory_cohorts: list[dict[str, Any]] = []
    for cat_id, sa in subcat_agg.items():
        if sa["eligible"] >= MIN_RECURRENCE_COHORT:
            prob = round((sa["recurred"] + alpha) / (sa["eligible"] + alpha + beta), 4)
            quality = "MEDIUM" if sa["eligible"] >= 15 else "LOW"
            risk_label = "HIGH" if prob >= 0.45 else ("MODERATE" if prob >= 0.25 else "LOW")
        else:
            prob = None
            quality = "INSUFFICIENT"
            risk_label = "INSUFFICIENT_EVIDENCE"
        subcategory_cohorts.append(
            {
                "category_id": cat_id,
                "category": sa["category"],
                "subcategory": sa["subcategory"],
                "department_id": sa["department_id"],
                "window_days": eff_window,
                "historical_incidents": sa["incidents"],
                "eligible_with_followup": sa["eligible"],
                "confirmed_recurrences": sa["recurred"],
                "locality_count": len(sa["localities"]),
                "probability": prob,
                "risk_level": risk_label,
                "avg_interval_days": round(sum(sa["intervals"]) / len(sa["intervals"]), 1) if sa["intervals"] else None,
                "evidence_quality": quality,
            }
        )
    subcategory_cohorts.sort(
        key=lambda x: (x["probability"] if x["probability"] is not None else -1.0, x["historical_incidents"]),
        reverse=True,
    )

    # Distinguish live duplicate reports vs independent incidents via Agent 04
    inc_q = db.query(Incident).filter(Incident.status != "MERGED_ALIAS")
    if department_id:
        inc_q = inc_q.filter(Incident.department_id == department_id)
    live_incidents = inc_q.all()
    duplicate_ongoing = sum(1 for i in live_incidents if (i.member_count or 1) > 1 and (i.status or "").upper() not in _RESOLVED_LIVE)
    reopened_live = db.query(Ticket).filter(Ticket.reopen_count > 0)
    if department_id:
        reopened_live = reopened_live.filter(Ticket.department_id == department_id)
    reopened_count = reopened_live.count()

    return {
        "window_days": eff_window,
        "smoothing": {"alpha": alpha, "beta": beta},
        "ground_truth_limitation": (
            "SYNTHETIC_ARCHIVE lacks verified physical asset/incident IDs; recurrence cohorts "
            "use normalized locality + post-resolution/7d-gap separation and should be treated as "
            "indicators, not verified real-world recurrence labels."
        ),
        "live_distinction": {
            "independent_incidents": len(live_incidents),
            "duplicate_ongoing_clusters": duplicate_ongoing,
            "reopened_tickets": reopened_count,
        },
        "by_subcategory": subcategory_cohorts[:20],
        "by_locality": locality_cohorts[:25],
        "prediction_timestamp": now_iso,
        "data_provenance": profiles["data_provenance"],
    }
