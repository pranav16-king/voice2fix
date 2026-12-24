"""Continuous Prediction Feedback & Refresh Pipeline for Agent 05.

Reuses Agent 03's IndexWorker & Qdrant VectorStore (no duplicate workers, no custom ML training).
Whenever new live grievances arrive, change status, reopen, merge, or resolve:
1. Reconciles changed SQL rows into Qdrant grievances_v1 (skipping unchanged revisions).
2. Invalidates & refreshes cached statistical profiles combining SYNTHETIC_ARCHIVE + LIVE_DATABASE
   (strictly separated by data_origin).
3. Re-runs right-censored Kaplan-Meier SLA assessments and Agent 04-aware recurrence detection
   across active live tickets (idempotent, duplicate-alert guarded).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.db.models import GrievanceHistory, RiskAssessment, Ticket
from app.services.vector import get_vector_store
from .stats import get_historical_profiles, invalidate_prediction_cache

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_LAST_RUN: dict[str, Any] | None = None
_QDRANT_STATUS_CACHE: dict[str, Any] = {"ts": 0.0, "val": None}
_QDRANT_STATUS_TTL = 15.0
_RESOLVED_HIST = frozenset({"resolved", "closed"})
_RESOLVED_LIVE = frozenset({"RESOLVED", "CLOSED", "CLOSED_AUTO", "COMPLETED"})


def _record_last_run(info: dict[str, Any]) -> None:
    global _LAST_RUN
    with _LOCK:
        _LAST_RUN = dict(info)


def get_pipeline_status(db: Session) -> dict[str, Any]:
    """Return live counts of historical + new live grievance data feeding Agent 05."""
    arch_total, arch_res = db.query(
        func.count(GrievanceHistory.grievance_id),
        func.sum(
            case(
                (
                    func.lower(func.coalesce(GrievanceHistory.status, "")).in_(tuple(_RESOLVED_HIST))
                    & GrievanceHistory.resolution_date.isnot(None),
                    1,
                ),
                else_=0,
            )
        ),
    ).one()
    archive_total = int(arch_total or 0)
    archive_resolved = int(arch_res or 0)
    archive_unresolved = archive_total - archive_resolved

    lv_total, lv_res = db.query(
        func.count(Ticket.ticket_id),
        func.sum(
            case(
                (
                    func.upper(func.coalesce(Ticket.status, "")).in_(tuple(_RESOLVED_LIVE))
                    | Ticket.resolved_at.isnot(None),
                    1,
                ),
                else_=0,
            )
        ),
    ).one()
    live_total = int(lv_total or 0)
    live_resolved = int(lv_res or 0)
    live_unresolved = live_total - live_resolved
    risk_rows_count = int(db.query(func.count(RiskAssessment.assessment_id)).scalar() or 0)

    now_mono = time.monotonic()
    qdrant_info = _QDRANT_STATUS_CACHE["val"]
    if qdrant_info is None or (now_mono - float(_QDRANT_STATUS_CACHE["ts"])) >= _QDRANT_STATUS_TTL:
        try:
            qdrant_info = get_vector_store().status()
        except Exception as exc:
            qdrant_info = {"error": str(exc), "mode": "unavailable"}
        with _LOCK:
            _QDRANT_STATUS_CACHE["val"] = qdrant_info
            _QDRANT_STATUS_CACHE["ts"] = time.monotonic()

    with _LOCK:
        last_run = dict(_LAST_RUN) if _LAST_RUN else None

    return {
        "no_custom_ml_training": True,
        "pipeline_mode": "event_driven_qdrant_rag_plus_statistical_refresh",
        "historical_archive": {
            "total": archive_total,
            "resolved": archive_resolved,
            "unresolved_right_censored": archive_unresolved,
            "data_origin": "SYNTHETIC_ARCHIVE",
        },
        "live_grievances_included": {
            "total": live_total,
            "resolved": live_resolved,
            "unresolved_right_censored": live_unresolved,
            "data_origin": "LIVE_DATABASE",
        },
        "total_training_free_observations": archive_total + live_total,
        "persisted_risk_assessments": risk_rows_count,
        "qdrant": qdrant_info,
        "last_run": last_run,
    }


def run_full_prediction_pipeline(
    db: Session,
    *,
    trigger: str = "manual",
    refresh_qdrant: bool = True,
    create_alerts: bool = True,
) -> dict[str, Any]:
    """Execute end-to-end live-data ingestion -> Qdrant sync -> profile rebuild -> ticket scan."""
    from .agent import run_predictive_scan

    qdrant_result: dict[str, Any] = {"skipped": True}
    if refresh_qdrant:
        try:
            from app.services.grievance_index import reconcile

            qdrant_result = reconcile(history=True)
        except Exception as exc:
            logger.warning("Qdrant reconcile failed during prediction pipeline (%s); continuing with SQL.", exc)
            qdrant_result = {"degraded": True, "error": str(exc)}

    # Force fresh statistical profile computation including all new live tickets
    invalidate_prediction_cache()
    profiles = get_historical_profiles(db, include_live=True, force_refresh=True)
    scan_res = run_predictive_scan(db, create_alerts=create_alerts) if "create_alerts" in run_predictive_scan.__code__.co_varnames else run_predictive_scan(db)

    status_snapshot = get_pipeline_status(db)
    summary = {
        "trigger": trigger,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "observation_cutoff": profiles["observation_cutoff"],
        "data_provenance": profiles["data_provenance"],
        "qdrant_reconcile": qdrant_result,
        "scanned_open_tickets": scan_res["scanned_count"],
        "alerts_created": scan_res["alerts_created"],
        "chronic_count": scan_res["chronic_count"],
        "total_observations_included": status_snapshot["total_training_free_observations"],
        "live_grievances_included": status_snapshot["live_grievances_included"],
        "historical_archive": status_snapshot["historical_archive"],
        "no_custom_ml_training": True,
    }
    _record_last_run(summary)
    return summary
