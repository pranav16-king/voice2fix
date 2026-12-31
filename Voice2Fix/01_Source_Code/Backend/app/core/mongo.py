"""Process-wide TLS MongoDB Atlas client pool, readiness ping, sequences, and index bootstrap."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import certifi
from pymongo import ASCENDING, DESCENDING, GEOSPHERE, ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client_lock = threading.RLock()
_mongo_client: Any = None
_test_database: Any = None
_mongo_ready: bool = False
_mongo_retry_after: float = 0.0
_mongo_last_error: str | None = None
_indexes_bootstrapped_for: str | None = None


def set_mongo_database_for_tests(db: Any | None) -> None:
    """Install an isolated test database (e.g. mongomock) so tests never touch Atlas."""
    global _test_database, _indexes_bootstrapped_for
    with _client_lock:
        _test_database = db
        _indexes_bootstrapped_for = None


def reset_mongo_for_tests() -> None:
    """Close and reset cached MongoDB client state (used by tests overriding settings)."""
    global _mongo_client, _test_database, _mongo_ready, _mongo_retry_after, _mongo_last_error, _indexes_bootstrapped_for
    with _client_lock:
        if _mongo_client is not None:
            try:
                _mongo_client.close()
            except Exception:
                pass
        _mongo_client = None
        _test_database = None
        _mongo_ready = False
        _mongo_retry_after = 0.0
        _mongo_last_error = None
        _indexes_bootstrapped_for = None


def get_mongo_client(*, force_retry: bool = False) -> Any | None:
    """Return a cached TLS-enabled MongoClient pool if configured and reachable."""
    global _mongo_client, _mongo_ready, _mongo_retry_after, _mongo_last_error
    settings = get_settings()
    if not settings.mongodb_uri:
        _mongo_last_error = "MONGODB_URI is not configured."
        return None
    if _mongo_ready and _mongo_client is not None:
        return _mongo_client
    if not force_retry and time.monotonic() < _mongo_retry_after:
        return None

    with _client_lock:
        if _mongo_ready and _mongo_client is not None:
            return _mongo_client
        if not force_retry and time.monotonic() < _mongo_retry_after:
            return None
        try:
            from pymongo import MongoClient

            client = MongoClient(
                settings.mongodb_uri,
                tls=True,
                tlsCAFile=certifi.where(),
                appName="Voice2Fix",
                serverSelectionTimeoutMS=8000,
                connectTimeoutMS=8000,
                socketTimeoutMS=15000,
                maxIdleTimeMS=45000,
                retryReads=True,
                retryWrites=True,
                maxPoolSize=50,
                minPoolSize=1,
            )
            client.admin.command("ping")
            _mongo_client = client
            _mongo_ready = True
            _mongo_last_error = None
            return _mongo_client
        except Exception as exc:
            _mongo_last_error = type(exc).__name__
            _mongo_retry_after = time.monotonic() + 15.0
            _mongo_ready = False
            _mongo_client = None
            logger.warning("MongoDB Atlas connection failed (%s).", _mongo_last_error)
            return None


def ping_mongo() -> tuple[bool, str | None]:
    """Perform an active readiness ping against MongoDB Atlas (or installed test DB)."""
    if _test_database is not None:
        return True, None
    settings = get_settings()
    if not settings.mongodb_uri:
        return False, "MONGODB_URI is not configured."
    client = get_mongo_client(force_retry=True)
    if client is None:
        return False, _mongo_last_error or "MongoDB Atlas unreachable."
    try:
        client.admin.command("ping")
        return True, None
    except Exception as exc:
        err = type(exc).__name__
        logger.warning("MongoDB readiness ping failed (%s).", err)
        return False, err


def get_mongo_database() -> Any | None:
    """Return the active pymongo database handle (test DB override when installed, else Atlas)."""
    if _test_database is not None:
        return _test_database
    settings = get_settings()
    client = get_mongo_client()
    if client is None:
        return None
    return client[settings.mongodb_db_name]


def get_mongo_database_required() -> Any:
    """Return the active MongoDB database or raise RuntimeError (never falls back to SQLite)."""
    db = get_mongo_database()
    if db is None:
        reason = _mongo_last_error or "MONGODB_URI is not configured or Atlas is unreachable."
        raise RuntimeError(f"MongoDB Atlas is required but unavailable: {reason}")
    return db


def next_sequence(db: Any, name: str) -> int:
    """Atomically increment and return a named monotonic sequence counter in MongoDB."""
    doc = db["counters"].find_one_and_update(
        {"_id": name},
        {"$inc": {"seq": 1}, "$setOnInsert": {"name": name}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int((doc or {}).get("seq", 1))


def next_prefixed_sequence_id(
    db: Any,
    collection_name: str,
    field_name: str,
    prefix: str,
    *,
    width: int = 4,
    sync_from_db: bool = False,
) -> str:
    """Allocate a unique monotonic prefixed ID (e.g. WO-20261231-0010), self-healing stale counters."""
    import re

    counter_id = f"id:{prefix}"
    if sync_from_db or db["counters"].find_one({"_id": counter_id}, {"_id": 1}) is None:
        max_seq = 0
        regex = f"^{re.escape(prefix)}"
        for doc in db[collection_name].find({field_name: {"$regex": regex}}, {field_name: 1}):
            raw_val = str(doc.get(field_name) or "")
            tail = raw_val.rsplit("-", 1)[-1]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
        if max_seq > 0:
            db["counters"].update_one(
                {"_id": counter_id},
                {"$max": {"seq": max_seq}, "$setOnInsert": {"name": counter_id}},
                upsert=True,
            )
    seq = next_sequence(db, counter_id)
    return f"{prefix}{seq:0{width}d}"


def ensure_mongo_indexes(db: Any, *, force: bool = False) -> dict[str, list[str]]:
    """Create all Voice2Fix MongoDB indexes idempotently without failing on pre-existing duplicate legacy data."""
    global _indexes_bootstrapped_for
    client_obj = getattr(db, "client", db)
    db_key = f"{id(client_obj)}:{getattr(db, 'name', 'default')}"
    if not force and _indexes_bootstrapped_for == db_key:
        return {}
    with _client_lock:
        if not force and _indexes_bootstrapped_for == db_key:
            return {}
        return _ensure_mongo_indexes_locked(db, db_key)


def _ensure_mongo_indexes_locked(db: Any, db_key: str) -> dict[str, list[str]]:
    global _indexes_bootstrapped_for

    is_mock = "mongomock" in type(db).__module__

    specs: dict[str, list[tuple[Any, dict[str, Any]]]] = {
        "users": [
            ([("user_id", ASCENDING)], {"name": "uq_users_user_id", "unique": True}),
            (
                [("normalized_email", ASCENDING)],
                {
                    "name": "uq_users_normalized_email",
                    "unique": True,
                    "partialFilterExpression": {"normalized_email": {"$type": "string"}},
                },
            ),
            (
                [("normalized_mobile", ASCENDING)],
                {
                    "name": "uq_users_normalized_mobile",
                    "unique": True,
                    "partialFilterExpression": {"normalized_mobile": {"$type": "string"}},
                },
            ),
            ([("email", ASCENDING)], {"name": "ix_users_email"}),
            ([("role", ASCENDING)], {"name": "ix_users_role"}),
            ([("department_id", ASCENDING)], {"name": "ix_users_department_id"}),
        ],
        "password_reset_tokens": [
            ([("token_id", ASCENDING)], {"name": "uq_prt_token_id", "unique": True}),
            (
                [("token_hash", ASCENDING)],
                {
                    "name": "uq_prt_token_hash",
                    "unique": True,
                    "partialFilterExpression": {"token_hash": {"$type": "string"}},
                },
            ),
            ([("user_id", ASCENDING)], {"name": "ix_prt_user_id"}),
            ([("normalized_email", ASCENDING)], {"name": "ix_prt_normalized_email"}),
            ([("expires_at", ASCENDING)], {"name": "ttl_prt_expires_at", "expireAfterSeconds": 0}),
        ],
        "departments": [
            ([("department_id", ASCENDING)], {"name": "department_id_1", "unique": True}),
            ([("department_name", ASCENDING)], {"name": "ix_departments_name"}),
        ],
        "category_master": [
            ([("category_id", ASCENDING)], {"name": "category_id_1", "unique": True}),
            ([("category", ASCENDING), ("subcategory", ASCENDING)], {"name": "ix_cat_pair"}),
            ([("responsible_department_id", ASCENDING)], {"name": "responsible_department_id_1"}),
        ],
        "grievance_history": [
            ([("grievance_id", ASCENDING)], {"name": "uq_hist_grievance_id", "unique": True}),
            ([("category_id", ASCENDING), ("broad_location_taluka", ASCENDING)], {"name": "ix_hist_cat_taluka"}),
            ([("department_id", ASCENDING)], {"name": "ix_hist_department_id"}),
            ([("status", ASCENDING)], {"name": "ix_hist_status"}),
        ],
        "data_assets": [
            ([("asset_name", ASCENDING)], {"name": "uq_data_assets_name", "unique": True}),
        ],
        "drafts": [
            ([("draft_id", ASCENDING)], {"name": "uq_drafts_draft_id", "unique": True}),
            ([("user_id", ASCENDING), ("updated_at", DESCENDING)], {"name": "ix_drafts_user_updated"}),
            ([("user_id", ASCENDING), ("status", ASCENDING), ("updated_at", DESCENDING)], {"name": "ix_drafts_user_status_updated"}),
            ([("session_id", ASCENDING)], {"name": "ix_drafts_session_id"}),
            ([("status", ASCENDING)], {"name": "ix_drafts_status"}),
        ],
        "draft_versions": [
            ([("draft_id", ASCENDING), ("version", ASCENDING)], {"name": "uq_draft_version", "unique": True}),
        ],
        "chat_sessions": [
            ([("session_id", ASCENDING)], {"name": "uq_chat_sessions_id", "unique": True}),
            ([("user_id", ASCENDING), ("updated_at", DESCENDING)], {"name": "ix_chat_sessions_user_updated"}),
        ],
        "chat_session_messages": [
            ([("message_id", ASCENDING)], {"name": "uq_chat_msg_id", "unique": True}),
            ([("session_id", ASCENDING), ("created_at", ASCENDING)], {"name": "ix_chat_msg_session_created"}),
        ],
        "incidents": [
            ([("incident_id", ASCENDING)], {"name": "uq_incidents_incident_id", "unique": True}),
            ([("status", ASCENDING), ("priority_score", DESCENDING)], {"name": "ix_incidents_status_priority"}),
            ([("department_id", ASCENDING)], {"name": "ix_incidents_department_id"}),
            ([("department_id", ASCENDING), ("member_count", DESCENDING), ("last_reported_at", DESCENDING)], {"name": "ix_incidents_dept_members"}),
            ([("category_id", ASCENDING)], {"name": "ix_incidents_category_id"}),
            ([("location_id", ASCENDING)], {"name": "ix_incidents_location_id"}),
            ([("location_geo", GEOSPHERE)], {"name": "ix_incidents_location_geo"}),
        ],
        "incident_members": [
            ([("ticket_id", ASCENDING), ("is_active", ASCENDING)], {"name": "ix_inc_member_active"}),
            ([("incident_id", ASCENDING)], {"name": "ix_inc_member_incident"}),
        ],
        "tickets": [
            ([("ticket_id", ASCENDING)], {"name": "uq_tickets_ticket_id", "unique": True}),
            (
                [("draft_id", ASCENDING)],
                {
                    "name": "uq_tickets_draft_id",
                    "unique": True,
                    "partialFilterExpression": {"draft_id": {"$type": "string"}},
                },
            ),
            ([("user_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_tickets_user_created"}),
            ([("status", ASCENDING), ("priority_score", DESCENDING)], {"name": "ix_tickets_status_priority"}),
            ([("department_id", ASCENDING)], {"name": "ix_tickets_department_id"}),
            ([("department_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_tickets_dept_created"}),
            ([("incident_id", ASCENDING)], {"name": "ix_tickets_incident_id"}),
            ([("restricted", ASCENDING)], {"name": "ix_tickets_restricted"}),
            ([("location_geo", GEOSPHERE)], {"name": "ix_tickets_location_geo"}),
        ],
        "ticket_timeline": [
            ([("event_id", ASCENDING)], {"name": "uq_ticket_timeline_event", "unique": True}),
            ([("ticket_id", ASCENDING), ("created_at", ASCENDING)], {"name": "ix_ticket_timeline_ticket"}),
            ([("ticket_id", ASCENDING), ("event_type", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_ticket_timeline_ticket_event"}),
        ],
        "policy_decisions": [
            ([("decision_id", ASCENDING)], {"name": "uq_policy_dec_id", "unique": True}),
            ([("ticket_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_policy_dec_ticket"}),
            ([("ticket_id", ASCENDING), ("created_at", DESCENDING), ("decision_id", DESCENDING)], {"name": "ix_policy_dec_ticket_latest"}),
        ],
        "risk_assessments": [
            ([("assessment_id", ASCENDING)], {"name": "uq_risk_assess_id", "unique": True}),
            ([("ticket_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_risk_assess_ticket"}),
            ([("ticket_id", ASCENDING), ("created_at", DESCENDING), ("assessment_id", DESCENDING)], {"name": "ix_risk_assess_ticket_latest"}),
        ],
        "work_orders": [
            ([("work_order_id", ASCENDING)], {"name": "uq_wo_id", "unique": True}),
            (
                [("idempotency_key", ASCENDING)],
                {
                    "name": "uq_wo_idempotency_key",
                    "unique": True,
                    "partialFilterExpression": {"idempotency_key": {"$type": "string"}},
                },
            ),
            ([("issue_id", ASCENDING)], {"name": "ix_wo_issue_id"}),
            ([("incident_id", ASCENDING)], {"name": "ix_wo_incident"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_wo_ticket"}),
            ([("department_id", ASCENDING)], {"name": "ix_wo_dept"}),
            ([("department_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_wo_dept_created"}),
        ],
        "work_order_dependencies": [
            ([("dependency_id", ASCENDING)], {"name": "uq_wo_dep_id", "unique": True}),
            ([("predecessor_id", ASCENDING), ("successor_id", ASCENDING)], {"name": "uq_wo_dep_pred_succ", "unique": True}),
            ([("grievance_id", ASCENDING)], {"name": "ix_wo_dep_grievance_id"}),
            ([("successor_id", ASCENDING)], {"name": "ix_wo_dep_successor_id"}),
        ],
        "work_order_evidence": [
            ([("evidence_id", ASCENDING)], {"name": "uq_wo_ev_id", "unique": True}),
            ([("work_order_id", ASCENDING)], {"name": "ix_wo_ev_work_order_id"}),
            ([("grievance_id", ASCENDING)], {"name": "ix_wo_ev_grievance_id"}),
        ],
        "alerts": [
            ([("alert_id", ASCENDING)], {"name": "uq_alert_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_alert_ticket"}),
            ([("state", ASCENDING)], {"name": "ix_alert_state"}),
            ([("ticket_id", ASCENDING), ("state", ASCENDING), ("created_at", DESCENDING), ("alert_id", DESCENDING)], {"name": "ix_alert_ticket_state_latest"}),
        ],
        "attachments": [
            ([("att_id", ASCENDING)], {"name": "uq_att_id", "unique": True}),
            ([("draft_id", ASCENDING)], {"name": "ix_att_draft"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_att_ticket"}),
            ([("ticket_id", ASCENDING), ("created_at", ASCENDING)], {"name": "ix_att_ticket_created"}),
            ([("sha256", ASCENDING)], {"name": "ix_att_sha256"}),
        ],
        "notifications": [
            ([("notification_id", ASCENDING)], {"name": "uq_notif_id", "unique": True}),
            ([("user_id", ASCENDING)], {"name": "ix_notif_user"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_notif_ticket"}),
        ],
        "notification_ledger": [
            ([("ledger_id", ASCENDING)], {"name": "uq_notif_ledger_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_notif_ledger_ticket"}),
        ],
        "webhook_targets": [
            ([("target_id", ASCENDING)], {"name": "uq_wh_target_id", "unique": True}),
            ([("department_id", ASCENDING)], {"name": "ix_wh_dept"}),
        ],
        "outbox": [
            ([("event_id", ASCENDING)], {"name": "uq_outbox_event_id", "unique": True}),
            (
                [("idempotency_key", ASCENDING)],
                {
                    "name": "uq_outbox_idempotency_key",
                    "unique": True,
                    "partialFilterExpression": {"idempotency_key": {"$type": "string"}},
                },
            ),
            ([("status", ASCENDING), ("next_attempt_at", ASCENDING)], {"name": "ix_outbox_status_next"}),
        ],
        "tool_calls": [
            ([("call_id", ASCENDING)], {"name": "uq_tool_call_id", "unique": True}),
            ([("idempotency_key", ASCENDING)], {"name": "uq_tool_call_idem", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_tool_call_ticket"}),
        ],
        "approval_requests": [
            ([("approval_id", ASCENDING)], {"name": "uq_approval_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_approval_ticket"}),
            ([("status", ASCENDING)], {"name": "ix_approval_status"}),
        ],
        "audit_log": [
            ([("audit_id", ASCENDING)], {"name": "uq_audit_id", "unique": True}),
            ([("created_at", DESCENDING), ("audit_id", DESCENDING)], {"name": "ix_audit_created_id"}),
            ([("prev_hash", ASCENDING)], {"name": "ix_audit_prev_hash"}),
            ([("actor", ASCENDING), ("ticket_id", ASCENDING)], {"name": "ix_audit_actor_ticket"}),
            ([("trace_id", ASCENDING)], {"name": "ix_audit_trace"}),
        ],
        "policy_configs": [
            ([("version", ASCENDING)], {"name": "uq_policy_config_ver", "unique": True}),
        ],
        "translation_cache": [
            ([("cache_key", ASCENDING)], {"name": "uq_trans_cache_key", "unique": True}),
        ],
        "dedup_suggestions": [
            ([("suggestion_id", ASCENDING)], {"name": "uq_dedup_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_dedup_ticket"}),
        ],
        "reveal_log": [
            ([("reveal_id", ASCENDING)], {"name": "uq_reveal_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "ix_reveal_ticket"}),
        ],
        "mock_dept_inbox": [
            ([("inbox_id", ASCENDING)], {"name": "uq_mock_inbox_id", "unique": True}),
            ([("slug", ASCENDING)], {"name": "ix_mock_inbox_slug"}),
        ],
        "trace_spans": [
            ([("span_id", ASCENDING)], {"name": "uq_span_id", "unique": True}),
            ([("trace_id", ASCENDING)], {"name": "ix_span_trace"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_span_ticket"}),
        ],
        "bottleneck_reports": [
            ([("report_id", ASCENDING)], {"name": "uq_bottleneck_id", "unique": True}),
        ],
        "security_events": [
            ([("event_id", ASCENDING)], {"name": "uq_security_event_id", "unique": True}),
            ([("is_sandbox", ASCENDING), ("created_at", DESCENDING), ("event_id", DESCENDING)], {"name": "ix_sec_sandbox_created"}),
            ([("input_source", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_sec_source_created"}),
            ([("grievance_id", ASCENDING)], {"name": "ix_sec_grievance"}),
            ([("severity", ASCENDING)], {"name": "ix_sec_severity"}),
        ],
        "preventive_inspections": [
            ([("inspection_id", ASCENDING)], {"name": "uq_preventive_inspection_id", "unique": True}),
            ([("hotspot_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_prev_insp_hotspot_created"}),
            ([("status", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_prev_insp_status_created"}),
        ],
        "intake_publications": [
            ([("version", ASCENDING)], {"name": "ix_intake_pub_version"}),
        ],
        "intake_messages": [
            ([("owner", ASCENDING), ("request_key", ASCENDING)], {"name": "uq_intake_msg_owner_key", "unique": True}),
            ([("conversation", ASCENDING), ("created", ASCENDING)], {"name": "ix_intake_msg_thread"}),
        ],
        "grievance_issues": [
            ([("message_id", ASCENDING)], {"name": "ix_grievance_issues_msg"}),
            ([("status", ASCENDING)], {"name": "ix_grievance_issues_status"}),
            (
                [("issue_id", ASCENDING)],
                {
                    "name": "uq_grievance_issues_issue_id",
                    "unique": True,
                    "partialFilterExpression": {"issue_id": {"$type": "string"}},
                },
            ),
            (
                [("grievance_id", ASCENDING), ("issue_key", ASCENDING)],
                {
                    "name": "uq_grievance_issues_grv_key",
                    "unique": True,
                    "partialFilterExpression": {
                        "grievance_id": {"$type": "string"},
                        "issue_key": {"$type": "string"},
                    },
                },
            ),
            ([("grievance_id", ASCENDING)], {"name": "ix_grievance_issues_grievance_id"}),
        ],
        "classification_attempts": [
            ([("message_id", ASCENDING)], {"name": "ix_cls_attempt_msg"}),
            ([("issue_id", ASCENDING)], {"name": "ix_cls_attempt_issue"}),
        ],
        "intake_routing_outbox": [
            ([("department", ASCENDING)], {"name": "ix_intake_route_dept"}),
            ([("state", ASCENDING)], {"name": "ix_intake_route_state"}),
        ],
        "gazetteer": [
            (
                [("location_id", ASCENDING)],
                {
                    "name": "uq_gazetteer_location_id",
                    "unique": True,
                    "partialFilterExpression": {"location_id": {"$type": "string"}},
                },
            ),
            ([("location_geo", GEOSPHERE)], {"name": "ix_gazetteer_location_geo"}),
        ],
        "pipeline_jobs": [
            (
                [("job_id", ASCENDING)],
                {
                    "name": "uq_pipeline_jobs_job_id",
                    "unique": True,
                    "partialFilterExpression": {"job_id": {"$type": "string"}},
                },
            ),
            ([("status", ASCENDING), ("lease_expires_at", ASCENDING)], {"name": "ix_pipeline_jobs_lease"}),
        ],
        "index_jobs": [
            (
                [("job_id", ASCENDING)],
                {
                    "name": "uq_index_jobs_job_id",
                    "unique": True,
                    "partialFilterExpression": {"job_id": {"$type": "string"}},
                },
            ),
            ([("status", ASCENDING), ("updated_at", DESCENDING)], {"name": "ix_index_jobs_status_updated"}),
        ],
        "counters": [
            (
                [("name", ASCENDING)],
                {
                    "name": "uq_counters_name",
                    "unique": True,
                    "partialFilterExpression": {"name": {"$type": "string"}},
                },
            ),
        ],
        "impact_data_sources": [
            ([("source_id", ASCENDING)], {"name": "uq_impact_src_id", "unique": True}),
            ([("source_type", ASCENDING), ("verification_status", ASCENDING)], {"name": "ix_impact_src_type_ver"}),
        ],
        "grievance_impact_assessments": [
            ([("assessment_id", ASCENDING)], {"name": "uq_gia_id", "unique": True}),
            ([("ticket_id", ASCENDING)], {"name": "uq_gia_ticket_id", "unique": True}),
            ([("incident_id", ASCENDING)], {"name": "ix_gia_incident_id"}),
            ([("verification_status", ASCENDING), ("updated_at", DESCENDING)], {"name": "ix_gia_ver_updated"}),
        ],
        "impact_snapshots": [
            ([("snapshot_id", ASCENDING)], {"name": "uq_impact_snap_id", "unique": True}),
            ([("ticket_id", ASCENDING), ("captured_at", DESCENDING)], {"name": "ix_impact_snap_ticket_cap"}),
            ([("department_id", ASCENDING), ("captured_at", DESCENDING)], {"name": "ix_impact_snap_dept_cap"}),
        ],
        "delay_attributions": [
            ([("attribution_id", ASCENDING)], {"name": "uq_delay_attr_id", "unique": True}),
            ([("idempotency_key", ASCENDING)], {"name": "uq_delay_attr_idem", "unique": True}),
            ([("ticket_id", ASCENDING), ("work_order_id", ASCENDING)], {"name": "ix_delay_attr_ticket_wo"}),
            ([("primary_department_id", ASCENDING), ("attribution_status", ASCENDING)], {"name": "ix_delay_attr_dept_status"}),
        ],
        "scoring_policies": [
            ([("policy_id", ASCENDING)], {"name": "uq_scoring_pol_id", "unique": True}),
            ([("version", ASCENDING)], {"name": "uq_scoring_pol_version", "unique": True}),
            ([("is_active", ASCENDING), ("status", ASCENDING)], {"name": "ix_scoring_pol_active_status"}),
        ],
        "evaluation_periods": [
            ([("period_id", ASCENDING)], {"name": "uq_eval_period_id", "unique": True}),
            ([("status", ASCENDING), ("starts_at", DESCENDING)], {"name": "ix_eval_period_status_start"}),
        ],
        "score_transactions": [
            ([("tx_id", ASCENDING)], {"name": "uq_score_tx_id", "unique": True}),
            ([("idempotency_key", ASCENDING)], {"name": "uq_score_tx_idem", "unique": True}),
            ([("department_id", ASCENDING), ("period_id", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_score_tx_dept_period"}),
            ([("grievance_id", ASCENDING), ("work_order_id", ASCENDING)], {"name": "ix_score_tx_grv_wo"}),
            ([("reverses_tx_id", ASCENDING)], {"name": "ix_score_tx_reverses"}),
            ([("trigger_event_id", ASCENDING)], {"name": "ix_score_tx_trigger"}),
        ],
        "department_score_snapshots": [
            ([("snapshot_id", ASCENDING)], {"name": "uq_dept_snap_id", "unique": True}),
            ([("department_id", ASCENDING), ("period_id", ASCENDING)], {"name": "uq_dept_snap_dept_period", "unique": True}),
            ([("period_id", ASCENDING), ("current_score_bp", DESCENDING)], {"name": "ix_dept_snap_period_score"}),
        ],
        "score_review_requests": [
            ([("review_id", ASCENDING)], {"name": "uq_score_rev_id", "unique": True}),
            ([("status", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_score_rev_status_created"}),
            ([("department_id", ASCENDING), ("status", ASCENDING)], {"name": "ix_score_rev_dept_status"}),
            ([("tx_id", ASCENDING)], {"name": "ix_score_rev_tx_id"}),
        ],
        "department_ranking_snapshots": [
            ([("rank_snapshot_id", ASCENDING)], {"name": "uq_dept_rank_snap_id", "unique": True}),
            ([("period_id", ASCENDING), ("captured_at", DESCENDING)], {"name": "ix_dept_rank_period_cap"}),
            ([("department_id", ASCENDING), ("captured_at", DESCENDING)], {"name": "ix_dept_rank_dept_cap"}),
        ],
    }

    created: dict[str, list[str]] = {}

    def _create_for_collection(coll_name: str, index_defs: list[tuple[Any, dict[str, Any]]]) -> tuple[str, list[str]]:
        coll = db[coll_name]
        names: list[str] = []
        for keys, kwargs in index_defs:
            # mongomock lacks partialFilterExpression on some combinations / 2dsphere index checks
            if is_mock and (kwargs.get("partialFilterExpression") or any(t == GEOSPHERE for _, t in keys)):
                continue
            try:
                names.append(str(coll.create_index(keys, **kwargs)))
            except (DuplicateKeyError, OperationFailure) as exc:
                # Skip only conflicts caused by pre-existing Atlas indexes/duplicates (never crash startup).
                logger.warning("Skipping MongoDB index %s.%s (%s)", coll_name, kwargs.get("name"), exc)
        return coll_name, names

    if is_mock:
        for coll_name, index_defs in specs.items():
            cname, names = _create_for_collection(coll_name, index_defs)
            created[cname] = names
    else:
        with ThreadPoolExecutor(max_workers=8) as ex:
            for cname, names in ex.map(lambda item: _create_for_collection(item[0], item[1]), specs.items()):
                created[cname] = names

    _indexes_bootstrapped_for = db_key
    return created


def mongo_health_summary() -> dict[str, Any]:
    """Return non-secret MongoDB Atlas pool status."""
    if _test_database is not None:
        return {
            "configured": True,
            "reachable": True,
            "database": str(getattr(_test_database, "name", "test")),
            "backend": "mongomock",
        }
    settings = get_settings()
    if not settings.mongodb_uri:
        return {"configured": False, "reachable": False, "database": settings.mongodb_db_name}
    db = get_mongo_database()
    out: dict[str, Any] = {
        "configured": True,
        "reachable": db is not None,
        "database": settings.mongodb_db_name,
    }
    if db is None and _mongo_last_error:
        out["error"] = _mongo_last_error
    return out
