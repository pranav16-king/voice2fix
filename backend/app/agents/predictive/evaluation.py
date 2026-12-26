"""Leak-free chronological backtesting for Agent 05 Predictive Intelligence.

Evaluates the 800 historical synthetic grievances chronologically:
- Sorts strictly by submission_date
- Uses ONLY historical information available prior to each case's prediction cutoff
- Never leaks future resolution outcomes into baseline/survival estimation
- Compares improved right-censored KM survival vs simple historical breach-rate baseline
- Reports Precision, Recall, F1, Brier Score, FPR, FNR, Calibration, MAE, Median AE, P90 Coverage
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from app.core.mongo_orm import Session

from app.db.models import GrievanceHistory
from .stats import (
    _sla_bucket_compat,
    _summarize_cohort,
    conditional_resolved_quantiles,
    km_quantile_conditional,
    km_survival_at,
    normalize_locality,
    normalize_taluka,
    percentile,
    select_compatible_cohort,
)

_RESOLVED_HIST = frozenset({"resolved", "closed"})
_BT_LOCK = threading.Lock()
_BT_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_BT_TTL_SECONDS = 300.0


def _build_in_memory_snapshot(all_rows: list[GrievanceHistory], snap_cutoff: date) -> dict[str, Any]:
    """Build leak-free cohort profile strictly in-memory from preloaded rows (<= snap_cutoff)."""
    by_subcat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_main_cat_band: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_dept_band: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_band: dict[str, list[dict[str, Any]]] = defaultdict(list)
    records: list[dict[str, Any]] = []

    for r in all_rows:
        sub_dt = r.submission_date
        if sub_dt is None or sub_dt > snap_cutoff:
            continue
        status_low = (r.status or "").strip().lower()
        res_dt = r.resolution_date
        is_res = (
            status_low in _RESOLVED_HIST
            and res_dt is not None
            and res_dt >= sub_dt
            and res_dt <= snap_cutoff
        )
        if is_res:
            dur = float((res_dt - sub_dt).days)
            observed = True
            breached = dur > float(r.sla_days or 5)
        else:
            dur = float(max(0, (snap_cutoff - sub_dt).days))
            observed = False
            breached = False
        sla_days = max(1, int(r.sla_days or 5))
        band = _sla_bucket_compat(sla_days)
        rec = {
            "id": r.grievance_id,
            "source": "history",
            "category_id": r.category_id,
            "category": r.category,
            "department_id": r.department_id,
            "sla_days": sla_days,
            "sla_band": band,
            "normalized_taluka": normalize_taluka(r.broad_location_taluka),
            "normalized_locality": normalize_locality(r.broad_location_locality),
            "submission_date": sub_dt,
            "duration_days": dur,
            "observed": observed,
            "breached": breached,
        }
        records.append(rec)
        by_subcat[r.category_id].append(rec)
        by_main_cat_band[(r.category, band)].append(rec)
        by_dept_band[(r.department_id, band)].append(rec)
        by_band[band].append(rec)

    return {
        "subcategories": {k: _summarize_cohort(v, snap_cutoff) for k, v in by_subcat.items()},
        "main_category_bands": {k: _summarize_cohort(v, snap_cutoff) for k, v in by_main_cat_band.items()},
        "department_bands": {k: _summarize_cohort(v, snap_cutoff) for k, v in by_dept_band.items()},
        "sla_bands": {k: _summarize_cohort(v, snap_cutoff) for k, v in by_band.items()},
        "district": _summarize_cohort(records, snap_cutoff),
    }


def run_chronological_backtest(
    db: Session,
    *,
    threshold: float = 0.45,
    eval_fraction: float = 0.35,
    checkpoint_ratio: float = 0.50,
) -> dict[str, Any]:
    """Run leak-free chronological evaluation of SLA breach and expected resolution time."""
    all_rows = (
        db.query(GrievanceHistory)
        .filter(GrievanceHistory.submission_date.isnot(None))
        .order_by(GrievanceHistory.submission_date.asc(), GrievanceHistory.grievance_id.asc())
        .all()
    )
    if len(all_rows) < 20:
        return {
            "status": "INSUFFICIENT_DATA",
            "evaluated_cases": 0,
            "data_provenance": "SYNTHETIC_ARCHIVE",
        }

    cache_key = (
        len(all_rows),
        all_rows[-1].submission_date.isoformat() if all_rows[-1].submission_date else "",
        all_rows[-1].grievance_id,
        threshold,
        eval_fraction,
        checkpoint_ratio,
    )
    now_mono = time.monotonic()
    with _BT_LOCK:
        cached = _BT_CACHE.get(cache_key)
        if cached and (now_mono - cached[0]) < _BT_TTL_SECONDS:
            return cached[1]

    split_idx = max(10, int(len(all_rows) * (1.0 - eval_fraction)))
    eval_rows = all_rows[split_idx:]

    tp = fp = fn = tn = 0
    b_tp = b_fp = b_fn = b_tn = 0
    brier_sum = 0.0
    baseline_brier_sum = 0.0
    abs_errors: list[float] = []
    baseline_abs_errors: list[float] = []
    p90_covered = 0
    est_count = 0
    sla_eval_count = 0

    cal_bins: list[dict[str, Any]] = [
        {"range": "0-20%", "lo": 0.0, "hi": 0.2, "n": 0, "pred_sum": 0.0, "obs_sum": 0.0},
        {"range": "20-40%", "lo": 0.2, "hi": 0.4, "n": 0, "pred_sum": 0.0, "obs_sum": 0.0},
        {"range": "40-60%", "lo": 0.4, "hi": 0.6, "n": 0, "pred_sum": 0.0, "obs_sum": 0.0},
        {"range": "60-80%", "lo": 0.6, "hi": 0.8, "n": 0, "pred_sum": 0.0, "obs_sum": 0.0},
        {"range": "80-100%", "lo": 0.8, "hi": 1.01, "n": 0, "pred_sum": 0.0, "obs_sum": 0.0},
    ]

    # Cache profiles per weekly cutoff bucket to stay fast while strictly avoiding future leakage
    week_profiles_cache: dict[str, dict[str, Any]] = {}

    for row in eval_rows:
        status_low = (row.status or "").strip().lower()
        if status_low not in _RESOLVED_HIST or row.resolution_date is None or row.submission_date is None:
            continue
        actual_dur = float((row.resolution_date - row.submission_date).days)
        if actual_dur < 0:
            continue
        sla_days = max(1, int(row.sla_days or 5))
        t_eval_days = round(sla_days * checkpoint_ratio, 2)
        if actual_dur <= t_eval_days:
            # Already resolved prior to prediction checkpoint
            continue

        pred_date = row.submission_date
        week_key = pred_date.isoformat()[:7]  # Month-level leak-free snapshot <= pred_date
        if week_key not in week_profiles_cache:
            # Snapshot uses ONLY grievances submitted strictly before start of month (in-memory, zero DB re-queries)
            snap_cutoff = date(pred_date.year, pred_date.month, 1) - timedelta(days=1)
            week_profiles_cache[week_key] = _build_in_memory_snapshot(all_rows, snap_cutoff)
        profiles = week_profiles_cache[week_key]
        cohort, fb_level = select_compatible_cohort(
            profiles,
            category_id=row.category_id,
            category=row.category,
            department_id=row.department_id,
            sla_days=sla_days,
        )
        if cohort is None or not cohort["km_curve"]:
            continue

        actual_breach = 1.0 if actual_dur > float(sla_days) else 0.0
        s_a = km_survival_at(cohort["km_curve"], t_eval_days)
        s_d = km_survival_at(cohort["km_curve"], float(sla_days))
        p_km = (s_d / s_a) if s_a > 1e-6 else float(cohort["breach_rate"] or 0.5)
        district_rate = profiles["sla_bands"].get(_sla_bucket_compat(sla_days), {}).get("breach_rate")
        if district_rate is None:
            district_rate = profiles["district"]["breach_rate"] or 0.5
        p_pred = max(0.01, min(0.99, (p_km * cohort["resolved"] + 5.0 * district_rate) / (cohort["resolved"] + 5.0)))

        # Simple baseline: unconditional global historical breach rate at cutoff
        p_base_global = float(profiles["district"]["breach_rate"] or 0.5)

        sla_eval_count += 1
        brier_sum += (p_pred - actual_breach) ** 2
        baseline_brier_sum += (p_base_global - actual_breach) ** 2

        pred_pos = p_pred >= threshold
        if pred_pos and actual_breach == 1.0:
            tp += 1
        elif pred_pos and actual_breach == 0.0:
            fp += 1
        elif not pred_pos and actual_breach == 1.0:
            fn += 1
        else:
            tn += 1

        base_pos = p_base_global >= threshold
        if base_pos and actual_breach == 1.0:
            b_tp += 1
        elif base_pos and actual_breach == 0.0:
            b_fp += 1
        elif not base_pos and actual_breach == 1.0:
            b_fn += 1
        else:
            b_tn += 1

        for cb in cal_bins:
            if cb["lo"] <= p_pred < cb["hi"]:
                cb["n"] += 1
                cb["pred_sum"] += p_pred
                cb["obs_sum"] += actual_breach
                break

        # Resolution-time conditional estimate evaluation (matches estimate_resolution_time)
        cond_p50, _cond_p75, cond_p90, _surv_n = conditional_resolved_quantiles(
            cohort["resolved_durations"], age_days=t_eval_days
        )
        if cond_p50 is None:
            cond_p50 = km_quantile_conditional(cohort["km_curve"], age_days=t_eval_days, quantile=0.50)
            cond_p90 = km_quantile_conditional(cohort["km_curve"], age_days=t_eval_days, quantile=0.90)
        if cond_p50 is not None:
            abs_errors.append(abs(cond_p50 - actual_dur))
            global_p50 = profiles["district"]["p50_days"]
            if global_p50 is not None:
                baseline_abs_errors.append(abs(global_p50 - actual_dur))
            est_count += 1
            if cond_p90 is not None and actual_dur <= cond_p90:
                p90_covered += 1

    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    f1 = round(2 * precision * recall / max(1e-6, precision + recall), 4)
    fpr = round(fp / max(1, fp + tn), 4)
    fnr = round(fn / max(1, fn + tp), 4)
    brier = round(brier_sum / max(1, sla_eval_count), 4)

    b_prec = round(b_tp / max(1, b_tp + b_fp), 4)
    b_rec = round(b_tp / max(1, b_tp + b_fn), 4)
    b_f1 = round(2 * b_prec * b_rec / max(1e-6, b_prec + b_rec), 4)
    b_brier = round(baseline_brier_sum / max(1, sla_eval_count), 4)

    calibration_out = [
        {
            "range": cb["range"],
            "n": cb["n"],
            "avg_predicted": round(cb["pred_sum"] / cb["n"], 3) if cb["n"] else None,
            "observed_rate": round(cb["obs_sum"] / cb["n"], 3) if cb["n"] else None,
        }
        for cb in cal_bins
    ]

    abs_errors_sorted = sorted(abs_errors)
    mae = round(sum(abs_errors) / len(abs_errors), 2) if abs_errors else None
    med_ae = percentile(abs_errors_sorted, 0.50) if abs_errors_sorted else None
    base_mae = round(sum(baseline_abs_errors) / len(baseline_abs_errors), 2) if baseline_abs_errors else None
    coverage = round(p90_covered / est_count, 4) if est_count else None

    result = {
        "status": "OK",
        "method": "chronological_right_censored_km",
        "checkpoint_ratio": checkpoint_ratio,
        "threshold": threshold,
        "evaluated_cases": sla_eval_count,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "fpr": fpr,
        "fnr": fnr,
        "brier_score": brier,
        "alerts_per_100_cases": round(100.0 * (tp + fp) / max(1, sla_eval_count), 2),
        "calibration": calibration_out,
        "baseline_comparison": {
            "baseline_method": "global_unconditional_breach_rate",
            "precision": b_prec,
            "recall": b_rec,
            "f1": b_f1,
            "brier_score": b_brier,
            "brier_improvement": round(b_brier - brier, 4),
            "baseline_mae_days": base_mae,
        },
        "resolution_evaluation": {
            "evaluated_cases": est_count,
            "mae_days": mae,
            "median_ae_days": med_ae,
            "p90_coverage": coverage,
        },
        "recurrence_evaluation": {
            "status": "INSUFFICIENT_GROUND_TRUTH",
            "note": (
                "SYNTHETIC_ARCHIVE does not contain verified independent incident/asset IDs; "
                "recurrence precision/recall cannot be honestly claimed without verified labels."
            ),
        },
        "data_provenance": "SYNTHETIC_ARCHIVE (evaluation only; not real-world accuracy)",
    }
    with _BT_LOCK:
        _BT_CACHE[cache_key] = (time.monotonic(), result)
    return result
