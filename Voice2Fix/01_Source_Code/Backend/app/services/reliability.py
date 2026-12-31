"""Extension 05 Shared Backend Reliability Service.

Handles silent citizens, poor connectivity, offline-safe idempotent submissions,
saved unfinished drafts, citizen follow-up reminders, human escalations,
persistent WhatsApp outbox with honest delivery states, and redacted audit logs.

Safety invariants:
- Citizen silence NEVER automatically resolves, confirms, or closes a grievance.
- Unsubmitted drafts NEVER get falsely marked or escalated as submitted tickets.
- WhatsApp outbox messages accepted by Green API are marked SENT (never falsely
  marked DELIVERED); failures remain FAILED and support manual retry.
- Idempotency keys are enforced via a unique MongoDB index on `submission_records`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.agents.intake.agent import cancel_draft, confirm_draft_and_run_pipeline, serialize_draft
from app.core.config import get_settings
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.core.redact import redact_text
from app.db.models import Draft, Notification, PolicyConfig, Ticket, User
from app.whatsapp.client import GreenApiClient
from app.whatsapp.config import mask_chat_id, to_chat_id

logger = logging.getLogger("voice2fix.reliability")

SUBMISSION_SOURCES = frozenset({"mobile", "whatsapp", "calling"})
SUBMISSION_STATUSES = frozenset({"PENDING", "FAILED", "RETRYING", "SYNCED", "ALREADY_SUBMITTED", "CONFLICT"})
FOLLOWUP_QUESTION_TYPES = frozenset({
    "missing_location",
    "missing_landmark",
    "evidence_requested",
    "draft_confirmation",
    "resolution_feedback",
    "missing_information",
})
FOLLOWUP_STATUSES = frozenset({
    "AWAITING_REPLY",
    "REMINDER_SCHEDULED",
    "REMINDER_SENT",
    "DELIVERY_FAILED",
    "ESCALATED",
    "ANSWERED",
    "CANCELLED",
})
ACTIVE_FOLLOWUP_STATUSES = frozenset({
    "AWAITING_REPLY",
    "REMINDER_SCHEDULED",
    "REMINDER_SENT",
    "DELIVERY_FAILED",
})
ESCALATION_STATUSES = frozenset({"OPEN", "IN_PROGRESS", "RESOLVED"})
OUTBOX_STATUSES = frozenset({"QUEUED", "SENT", "FAILED"})
URGENCY_LEVELS = frozenset({"LOW", "MEDIUM", "HIGH", "CRITICAL"})
URGENT_LEVELS = frozenset({"HIGH", "CRITICAL"})
AUDIT_EVENT_TYPES = frozenset({
    "DRAFT_SAVED",
    "DRAFT_RESUMED",
    "CONNECTION_FAILURE",
    "SUBMISSION_QUEUED",
    "SUBMISSION_RETRIED",
    "DUPLICATE_PREVENTED",
    "GRIEVANCE_CREATED",
    "REMINDER_SCHEDULED",
    "REMINDER_SENT",
    "REMINDER_FAILED",
    "CITIZEN_RESPONSE_RECEIVED",
    "ESCALATION_CREATED",
    "FOLLOWUP_COMPLETED",
})

_index_lock = threading.RLock()
_indexed_keys: set[tuple[int, str]] = set()


class IdempotencyConflictError(Exception):
    """Raised when an idempotency_key is reused with a different payload or owner."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    norm = _as_utc(dt)
    return norm.isoformat() if norm is not None else None


def _redact(value: str | None) -> str:
    scrubbed, _ = redact_text(str(value or ""))
    return scrubbed.strip()


def _get_mongo(mongo_db: Any | None = None) -> Any:
    mdb = mongo_db if mongo_db is not None else get_mongo_database()
    if mdb is None:
        raise RuntimeError("Reliability datastore (MongoDB Atlas) is unavailable.")
    ensure_indexes(mdb)
    return mdb


def ensure_indexes(mongo_db: Any) -> dict[str, list[str]]:
    """Idempotently create DB-level unique and query indexes for Extension 05 collections."""
    is_mock = "mongomock" in type(mongo_db).__module__
    client_obj = getattr(mongo_db, "client", mongo_db)
    cache_key = (id(client_obj), str(getattr(mongo_db, "name", "default")))

    if not is_mock:
        with _index_lock:
            if cache_key in _indexed_keys:
                return {}

    specs: dict[str, list[tuple[list[tuple[str, int]], dict[str, Any]]]] = {
        "submission_records": [
            ([("idempotency_key", ASCENDING)], {"name": "uq_sub_idempotency_key", "unique": True}),
            ([("submission_id", ASCENDING)], {"name": "uq_sub_submission_id", "unique": True}),
            ([("draft_id", ASCENDING)], {"name": "ix_sub_draft_id"}),
            ([("user_id", ASCENDING), ("last_attempt_at", DESCENDING)], {"name": "ix_sub_user_attempt"}),
            ([("status", ASCENDING), ("last_attempt_at", DESCENDING)], {"name": "ix_sub_status_attempt"}),
        ],
        "citizen_followups": [
            ([("followup_id", ASCENDING)], {"name": "uq_followup_id", "unique": True}),
            ([("citizen_id", ASCENDING), ("status", ASCENDING)], {"name": "ix_followup_citizen_status"}),
            ([("draft_id", ASCENDING)], {"name": "ix_followup_draft_id"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_followup_ticket_id"}),
            ([("department_id", ASCENDING), ("status", ASCENDING)], {"name": "ix_followup_dept_status"}),
            ([("status", ASCENDING), ("next_reminder_at", ASCENDING)], {"name": "ix_followup_due_reminder"}),
            ([("status", ASCENDING), ("response_deadline", ASCENDING)], {"name": "ix_followup_deadline"}),
        ],
        "human_escalations": [
            ([("escalation_id", ASCENDING)], {"name": "uq_escalation_id", "unique": True}),
            ([("followup_id", ASCENDING)], {"name": "ix_escalation_followup_id"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_escalation_ticket_id"}),
            ([("draft_id", ASCENDING)], {"name": "ix_escalation_draft_id"}),
            ([("department_id", ASCENDING), ("status", ASCENDING)], {"name": "ix_escalation_dept_status"}),
            ([("status", ASCENDING), ("created_at", DESCENDING)], {"name": "ix_escalation_status_created"}),
        ],
        "connectivity_audit_logs": [
            ([("log_id", ASCENDING)], {"name": "uq_conn_audit_log_id", "unique": True}),
            ([("timestamp", DESCENDING)], {"name": "ix_conn_audit_timestamp"}),
            ([("event_type", ASCENDING), ("timestamp", DESCENDING)], {"name": "ix_conn_audit_event_ts"}),
            ([("source", ASCENDING), ("timestamp", DESCENDING)], {"name": "ix_conn_audit_source_ts"}),
            ([("reference_id", ASCENDING)], {"name": "ix_conn_audit_ref"}),
        ],
        "whatsapp_outbox": [
            ([("outbox_id", ASCENDING)], {"name": "uq_wa_outbox_id", "unique": True}),
            ([("event_id", ASCENDING)], {"name": "uq_wa_outbox_event_id", "unique": True}),
            ([("status", ASCENDING), ("next_retry_at", ASCENDING)], {"name": "ix_wa_outbox_status_next"}),
            ([("recipient_user_id", ASCENDING)], {"name": "ix_wa_outbox_user"}),
            ([("ticket_id", ASCENDING)], {"name": "ix_wa_outbox_ticket"}),
            ([("draft_id", ASCENDING)], {"name": "ix_wa_outbox_draft"}),
        ],
    }

    created: dict[str, list[str]] = {}
    with _index_lock:
        if not is_mock and cache_key in _indexed_keys:
            return {}
        for coll_name, idx_defs in specs.items():
            coll = mongo_db[coll_name]
            names: list[str] = []
            for keys, kwargs in idx_defs:
                try:
                    names.append(str(coll.create_index(keys, **kwargs)))
                except (DuplicateKeyError, OperationFailure) as exc:
                    logger.warning("Skipping reliability index %s.%s (%s)", coll_name, kwargs.get("name"), exc)
            created[coll_name] = names
        if not is_mock:
            _indexed_keys.add(cache_key)
    return created


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(0.1, float(raw))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def get_reminder_policy(db: Session) -> dict[str, Any]:
    """Read configurable reminder intervals from active PolicyConfig, falling back to env defaults."""
    first_h = _env_float("FOLLOWUP_FIRST_REMINDER_HOURS", 24.0)
    second_h = _env_float("FOLLOWUP_SECOND_REMINDER_HOURS", 48.0)
    max_rem = _env_int("FOLLOWUP_MAX_REMINDERS", 2)
    grace_h = _env_float("FOLLOWUP_ESCALATION_GRACE_HOURS", 24.0)
    try:
        cfg = db.query(PolicyConfig).order_by(PolicyConfig.version.desc()).first()
        cfg_json = dict(cfg.config_json or {}) if cfg is not None else {}
        if cfg_json.get("followup_first_reminder_hours") is not None:
            first_h = max(0.1, float(cfg_json["followup_first_reminder_hours"]))
        if cfg_json.get("followup_second_reminder_hours") is not None:
            second_h = max(first_h, float(cfg_json["followup_second_reminder_hours"]))
        if cfg_json.get("followup_max_reminders") is not None:
            max_rem = max(1, int(cfg_json["followup_max_reminders"]))
        if cfg_json.get("followup_escalation_grace_hours") is not None:
            grace_h = max(0.1, float(cfg_json["followup_escalation_grace_hours"]))
    except Exception:
        pass
    return {
        "first_reminder_hours": first_h,
        "second_reminder_hours": max(first_h, second_h),
        "max_reminders": max_rem,
        "escalation_grace_hours": grace_h,
        "auto_close_on_silence": False,
    }


def log_connectivity_event(
    mongo_db: Any,
    *,
    event_type: str,
    source: str,
    actor: str,
    reference_id: str | None,
    outcome: str,
    detail: str,
) -> dict[str, Any]:
    """Append a PII-redacted reliability audit event to `connectivity_audit_logs`."""
    norm_event = str(event_type or "").strip().upper()
    if norm_event not in AUDIT_EVENT_TYPES:
        raise ValueError(f"Unsupported connectivity audit event_type: '{norm_event}'.")
    now = _utc_now()
    doc = {
        "log_id": f"CLOG-{uuid.uuid4().hex[:12].upper()}",
        "timestamp": now,
        "event_type": norm_event,
        "source": str(source or "system").strip().lower(),
        "actor": str(actor or "SYSTEM").strip(),
        "reference_id": str(reference_id or "").strip() or None,
        "outcome": str(outcome or "").strip().upper(),
        "detail": _redact(detail),
    }
    mongo_db["connectivity_audit_logs"].insert_one(dict(doc))
    return _serialize_audit(doc)


def _serialize_submission(doc: dict[str, Any]) -> dict[str, Any]:
    history = [
        {
            "attempt": int(item.get("attempt") or 0),
            "at": _iso(item.get("at")) if isinstance(item.get("at"), datetime) else item.get("at"),
            "status": item.get("status"),
            "detail": _redact(item.get("detail")),
        }
        for item in (doc.get("retry_history") or [])
    ]
    return {
        "submission_id": doc["submission_id"],
        "draft_id": doc.get("draft_id"),
        "user_id": doc.get("user_id"),
        "source": doc.get("source"),
        "idempotency_key": doc.get("idempotency_key"),
        "payload_hash": doc.get("payload_hash"),
        "attempt_count": int(doc.get("attempt_count") or 0),
        "last_attempt_at": _iso(doc.get("last_attempt_at")),
        "status": doc.get("status"),
        "ticket_id": doc.get("ticket_id"),
        "duplicate_prevented": bool(doc.get("duplicate_prevented")),
        "retry_history": history,
        "last_error": _redact(doc.get("last_error")) or None,
        "created_at": _iso(doc.get("created_at")),
        "updated_at": _iso(doc.get("updated_at")),
    }


def _serialize_followup(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "followup_id": doc["followup_id"],
        "citizen_id": doc.get("citizen_id"),
        "draft_id": doc.get("draft_id"),
        "ticket_id": doc.get("ticket_id"),
        "department_id": doc.get("department_id"),
        "department": doc.get("department"),
        "question_id": doc.get("question_id"),
        "question_text": _redact(doc.get("question_text")),
        "question_type": doc.get("question_type"),
        "source": doc.get("source"),
        "created_at": _iso(doc.get("created_at")),
        "response_deadline": _iso(doc.get("response_deadline")),
        "last_citizen_response": _redact(doc.get("last_citizen_response")) or None,
        "answered_at": _iso(doc.get("answered_at")),
        "reminder_count": int(doc.get("reminder_count") or 0),
        "max_reminders": int(doc.get("max_reminders") or 2),
        "next_reminder_at": _iso(doc.get("next_reminder_at")),
        "last_reminder_at": _iso(doc.get("last_reminder_at")),
        "last_delivery_error": _redact(doc.get("last_delivery_error")) or None,
        "status": doc.get("status"),
        "urgency": doc.get("urgency"),
        "cancel_reason": _redact(doc.get("cancel_reason")) or None,
        "escalation_id": doc.get("escalation_id"),
        "updated_at": _iso(doc.get("updated_at")),
    }


def _serialize_escalation(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "escalation_id": doc["escalation_id"],
        "followup_id": doc.get("followup_id"),
        "ticket_id": doc.get("ticket_id"),
        "draft_id": doc.get("draft_id"),
        "submission_status_note": doc.get("submission_status_note"),
        "department_id": doc.get("department_id"),
        "department": doc.get("department"),
        "priority": doc.get("priority"),
        "reason": _redact(doc.get("reason")),
        "citizen_response_status": doc.get("citizen_response_status"),
        "assigned_officer_id": doc.get("assigned_officer_id"),
        "notes": _redact(doc.get("notes")),
        "outcome": _redact(doc.get("outcome")) or None,
        "status": doc.get("status"),
        "resolved_by": doc.get("resolved_by"),
        "resolved_at": _iso(doc.get("resolved_at")),
        "created_at": _iso(doc.get("created_at")),
        "updated_at": _iso(doc.get("updated_at")),
    }


def _serialize_audit(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "log_id": doc["log_id"],
        "timestamp": _iso(doc.get("timestamp")),
        "event_type": doc.get("event_type"),
        "source": doc.get("source"),
        "actor": doc.get("actor"),
        "reference_id": doc.get("reference_id"),
        "outcome": doc.get("outcome"),
        "detail": _redact(doc.get("detail")),
    }


def _serialize_outbox(doc: dict[str, Any]) -> dict[str, Any]:
    status_val = str(doc.get("status") or "QUEUED")
    return {
        "outbox_id": doc["outbox_id"],
        "event_id": doc.get("event_id"),
        "to_chat_id_masked": doc.get("to_chat_id_masked"),
        "recipient_user_id": doc.get("recipient_user_id"),
        "ticket_id": doc.get("ticket_id"),
        "draft_id": doc.get("draft_id"),
        "body": _redact(doc.get("body")),
        "status": status_val,
        "delivery_confirmed": False,
        "delivery_state": (
            "ACCEPTED_BY_PROVIDER" if status_val == "SENT"
            else ("FAILED" if status_val == "FAILED" else "QUEUED")
        ),
        "attempts": int(doc.get("attempts") or 0),
        "provider_message_id": doc.get("provider_message_id"),
        "last_error": _redact(doc.get("last_error")) or None,
        "next_retry_at": _iso(doc.get("next_retry_at")),
        "created_at": _iso(doc.get("created_at")),
        "updated_at": _iso(doc.get("updated_at")),
    }


def compute_submission_payload_hash(
    *,
    draft_id: str,
    user_id: str,
    source: str,
    expected_version: int | None,
    submit_anyway: bool,
    payload_overrides: dict[str, Any] | None = None,
) -> str:
    """Deterministic SHA-256 hash of canonical submission request fields.

    Independent of mutable server-side draft status so legitimate retries of the
    same confirmed request match even after the draft transitions to SUBMITTED.
    """
    norm_overrides: dict[str, Any] = {}
    if isinstance(payload_overrides, dict):
        for key in sorted(payload_overrides.keys()):
            val = payload_overrides[key]
            if val is not None:
                norm_overrides[str(key)] = str(val).strip() if isinstance(val, str) else val
    canonical = {
        "draft_id": str(draft_id).strip(),
        "user_id": str(user_id).strip(),
        "source": str(source).strip().lower(),
        "expected_version": int(expected_version) if expected_version is not None else None,
        "submit_anyway": bool(submit_anyway),
        "payload": norm_overrides,
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _build_existing_ticket_response(
    db: Session,
    *,
    user: User,
    ticket: Ticket,
    rec: dict[str, Any],
    draft: Draft | None = None,
) -> dict[str, Any]:
    from app.api.grievances import _serialize_ticket_for_caller

    serialized_ticket = _serialize_ticket_for_caller(ticket, user.role, user.user_id, db=db)
    serialized_draft = serialize_draft(db, draft) if draft is not None else None
    return {
        "already_submitted": True,
        "duplicate_prevented": True,
        "submission_id": rec["submission_id"],
        "idempotency_key": rec["idempotency_key"],
        "submission_status": rec["status"],
        "attempt_count": int(rec.get("attempt_count") or 1),
        "source": rec.get("source"),
        "draft_id": rec.get("draft_id"),
        "ticket_id": ticket.ticket_id,
        "reference_number": ticket.ticket_id,
        "incident_id": ticket.incident_id,
        "status": ticket.status,
        "department_id": ticket.department_id,
        "department": ticket.department,
        "priority": ticket.priority_band,
        "priority_score": ticket.priority_score,
        "priority_band": ticket.priority_band,
        "trace_id": ticket.trace_id,
        "ticket": serialized_ticket,
        "draft": serialized_draft,
        "submission": _serialize_submission(rec),
    }


def _complete_draft_confirmation_followups(
    mdb: Any,
    *,
    draft_id: str,
    citizen_id: str,
    source: str,
    ticket_id: str,
) -> None:
    now = _utc_now()
    cursor = mdb["citizen_followups"].find({
        "draft_id": draft_id,
        "citizen_id": citizen_id,
        "question_type": "draft_confirmation",
        "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
    })
    for doc in cursor:
        mdb["citizen_followups"].update_one(
            {"followup_id": doc["followup_id"]},
            {
                "$set": {
                    "status": "ANSWERED",
                    "ticket_id": ticket_id,
                    "last_citizen_response": f"Draft confirmed and submitted as {ticket_id}.",
                    "answered_at": now,
                    "next_reminder_at": None,
                    "updated_at": now,
                }
            },
        )
        log_connectivity_event(
            mdb,
            event_type="FOLLOWUP_COMPLETED",
            source=source,
            actor=citizen_id,
            reference_id=doc["followup_id"],
            outcome="ANSWERED",
            detail=f"Draft confirmation completed upon submission of {ticket_id}.",
        )


def _handle_existing_submission_record(
    db: Session,
    mdb: Any,
    *,
    user: User,
    draft: Draft,
    existing: dict[str, Any],
    payload_hash: str,
    source: str,
) -> dict[str, Any] | None:
    """Resolve an existing submission_records row; returns response if short-circuited, else None to retry."""
    now = _utc_now()
    subs = mdb["submission_records"]
    next_attempt = int(existing.get("attempt_count") or 0) + 1

    if existing.get("user_id") != user.user_id or existing.get("payload_hash") != payload_hash:
        entry = {
            "attempt": next_attempt,
            "at": now,
            "status": "CONFLICT",
            "detail": "idempotency_key reused with different payload or owner.",
        }
        subs.update_one(
            {"idempotency_key": existing["idempotency_key"]},
            {
                "$set": {"attempt_count": next_attempt, "last_attempt_at": now, "updated_at": now},
                "$push": {"retry_history": entry},
            },
        )
        log_connectivity_event(
            mdb,
            event_type="DUPLICATE_PREVENTED",
            source=source,
            actor=user.user_id,
            reference_id=existing["submission_id"],
            outcome="CONFLICT",
            detail=f"Conflict rejected for idempotency_key reuse on draft {draft.draft_id}.",
        )
        raise IdempotencyConflictError("idempotency_key reused with different payload.")

    existing_status = str(existing.get("status") or "")
    existing_tid = existing.get("ticket_id")
    if existing_status in {"SYNCED", "ALREADY_SUBMITTED"} and existing_tid:
        ticket = db.get(Ticket, existing_tid)
        if ticket is not None:
            entry = {
                "attempt": next_attempt,
                "at": now,
                "status": "ALREADY_SUBMITTED",
                "detail": f"Duplicate retry prevented; returned existing ticket {ticket.ticket_id}.",
            }
            subs.update_one(
                {"idempotency_key": existing["idempotency_key"]},
                {
                    "$set": {
                        "attempt_count": next_attempt,
                        "duplicate_prevented": True,
                        "last_attempt_at": now,
                        "updated_at": now,
                    },
                    "$push": {"retry_history": entry},
                },
            )
            updated = subs.find_one({"idempotency_key": existing["idempotency_key"]}) or existing
            log_connectivity_event(
                mdb,
                event_type="DUPLICATE_PREVENTED",
                source=source,
                actor=user.user_id,
                reference_id=ticket.ticket_id,
                outcome="ALREADY_SUBMITTED",
                detail=f"Prevented duplicate submission on retry #{next_attempt} for draft {draft.draft_id}.",
            )
            return _build_existing_ticket_response(db, user=user, ticket=ticket, rec=updated, draft=draft)

    # Record exists in PENDING / FAILED / RETRYING — check if ticket was already created before retrying
    linked_ticket = db.query(Ticket).filter(Ticket.draft_id == draft.draft_id).first()
    if linked_ticket is not None:
        entry = {
            "attempt": next_attempt,
            "at": now,
            "status": "ALREADY_SUBMITTED",
            "detail": f"Bound retry to already-created ticket {linked_ticket.ticket_id}.",
        }
        subs.update_one(
            {
                "idempotency_key": existing["idempotency_key"],
                "status": {"$nin": ["SYNCED"]},
            },
            {
                "$set": {
                    "status": "ALREADY_SUBMITTED",
                    "ticket_id": linked_ticket.ticket_id,
                    "duplicate_prevented": True,
                    "attempt_count": next_attempt,
                    "last_error": None,
                    "last_attempt_at": now,
                    "updated_at": now,
                },
                "$push": {"retry_history": entry},
            },
        )
        updated = subs.find_one({"idempotency_key": existing["idempotency_key"]}) or existing
        log_connectivity_event(
            mdb,
            event_type="DUPLICATE_PREVENTED",
            source=source,
            actor=user.user_id,
            reference_id=linked_ticket.ticket_id,
            outcome="ALREADY_SUBMITTED",
            detail=f"Retry linked to existing ticket {linked_ticket.ticket_id} for draft {draft.draft_id}.",
        )
        return _build_existing_ticket_response(db, user=user, ticket=linked_ticket, rec=updated, draft=draft)

    # Transition existing non-terminal record to RETRYING without clobbering a concurrent terminal state.
    entry = {
        "attempt": next_attempt,
        "at": now,
        "status": "RETRYING",
        "detail": f"Retrying draft submission (attempt #{next_attempt}).",
    }
    claimed = subs.update_one(
        {
            "idempotency_key": existing["idempotency_key"],
            "status": {"$nin": ["SYNCED", "ALREADY_SUBMITTED"]},
        },
        {
            "$set": {
                "status": "RETRYING",
                "attempt_count": next_attempt,
                "last_attempt_at": now,
                "updated_at": now,
            },
            "$push": {"retry_history": entry},
        },
    )
    if not claimed.modified_count:
        raced = subs.find_one({"idempotency_key": existing["idempotency_key"]}) or existing
        raced_tid = raced.get("ticket_id")
        if raced_tid:
            raced_ticket = db.get(Ticket, raced_tid)
            if raced_ticket is not None:
                return _build_existing_ticket_response(db, user=user, ticket=raced_ticket, rec=raced, draft=draft)
    log_connectivity_event(
        mdb,
        event_type="SUBMISSION_RETRIED",
        source=source,
        actor=user.user_id,
        reference_id=existing["submission_id"],
        outcome="RETRYING",
        detail=f"Retrying submission for draft {draft.draft_id} (attempt #{next_attempt}).",
    )
    return None


def idempotent_submit_draft(
    db: Session,
    *,
    user: User,
    draft_id: str,
    idempotency_key: str,
    source: str = "mobile",
    expected_version: int | None = None,
    submit_anyway: bool = True,
    payload_overrides: dict[str, Any] | None = None,
    skip_external_email: bool = False,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Atomically reserve an idempotency key and submit a citizen draft at most once."""
    clean_key = str(idempotency_key or "").strip()
    if not clean_key or len(clean_key) > 128:
        raise ValueError("idempotency_key must be between 1 and 128 characters.")
    norm_source = str(source or "mobile").strip().lower()
    if norm_source not in SUBMISSION_SOURCES:
        raise ValueError(f"Unsupported submission source '{norm_source}'.")

    draft = db.get(Draft, draft_id)
    if draft is None:
        raise LookupError(f"Draft '{draft_id}' not found.")
    if draft.user_id != user.user_id and user.role != "admin":
        raise PermissionError("Draft belongs to a different user.")

    mdb = _get_mongo(mongo_db)
    subs = mdb["submission_records"]
    payload_hash = compute_submission_payload_hash(
        draft_id=draft.draft_id,
        user_id=user.user_id,
        source=norm_source,
        expected_version=expected_version,
        submit_anyway=submit_anyway,
        payload_overrides=payload_overrides,
    )

    existing = subs.find_one({"idempotency_key": clean_key})
    if existing is not None:
        short = _handle_existing_submission_record(
            db, mdb, user=user, draft=draft, existing=existing, payload_hash=payload_hash, source=norm_source
        )
        if short is not None:
            return short
        sub_id = existing["submission_id"]
    else:
        now = _utc_now()
        sub_id = f"SUB-{uuid.uuid4().hex[:12].upper()}"
        new_doc = {
            "submission_id": sub_id,
            "draft_id": draft.draft_id,
            "user_id": user.user_id,
            "source": norm_source,
            "idempotency_key": clean_key,
            "payload_hash": payload_hash,
            "attempt_count": 1,
            "last_attempt_at": now,
            "status": "PENDING",
            "ticket_id": None,
            "duplicate_prevented": False,
            "retry_history": [{"attempt": 1, "at": now, "status": "PENDING", "detail": "Submission reserved."}],
            "last_error": None,
            "created_at": now,
            "updated_at": now,
        }
        try:
            subs.insert_one(new_doc)
            log_connectivity_event(
                mdb,
                event_type="SUBMISSION_QUEUED",
                source=norm_source,
                actor=user.user_id,
                reference_id=sub_id,
                outcome="PENDING",
                detail=f"Reserved idempotent submission for draft {draft.draft_id}.",
            )
        except DuplicateKeyError:
            raced = subs.find_one({"idempotency_key": clean_key})
            if raced is None:
                raise
            short = _handle_existing_submission_record(
                db, mdb, user=user, draft=draft, existing=raced, payload_hash=payload_hash, source=norm_source
            )
            if short is not None:
                return short
            sub_id = raced["submission_id"]

    # Repeated confirmation with a *new* idempotency_key on an already-submitted draft
    if draft.status == "SUBMITTED":
        existing_ticket = db.query(Ticket).filter(Ticket.draft_id == draft.draft_id).first()
        if existing_ticket is not None:
            now = _utc_now()
            rec_now = subs.find_one({"idempotency_key": clean_key}) or {"attempt_count": 1}
            attempt_n = int(rec_now.get("attempt_count") or 1)
            subs.update_one(
                {"idempotency_key": clean_key},
                {
                    "$set": {
                        "status": "ALREADY_SUBMITTED",
                        "ticket_id": existing_ticket.ticket_id,
                        "duplicate_prevented": True,
                        "last_error": None,
                        "last_attempt_at": now,
                        "updated_at": now,
                    },
                    "$push": {
                        "retry_history": {
                            "attempt": attempt_n,
                            "at": now,
                            "status": "ALREADY_SUBMITTED",
                            "detail": f"Draft already submitted as {existing_ticket.ticket_id}.",
                        }
                    },
                },
            )
            updated = subs.find_one({"idempotency_key": clean_key})
            log_connectivity_event(
                mdb,
                event_type="DUPLICATE_PREVENTED",
                source=norm_source,
                actor=user.user_id,
                reference_id=existing_ticket.ticket_id,
                outcome="ALREADY_SUBMITTED",
                detail=f"Blocked duplicate confirmation on already-submitted draft {draft.draft_id}.",
            )
            return _build_existing_ticket_response(db, user=user, ticket=existing_ticket, rec=updated, draft=draft)

    try:
        result = confirm_draft_and_run_pipeline(
            db,
            user=user,
            draft=draft,
            submit_anyway=submit_anyway,
            skip_external_email=skip_external_email,
            expected_version=expected_version,
        )
    except Exception as exc:
        now = _utc_now()
        err_text = _redact(str(exc)) or type(exc).__name__
        rec_now = subs.find_one({"idempotency_key": clean_key}) or {"attempt_count": 1}
        attempt_n = int(rec_now.get("attempt_count") or 1)
        # Never clobber an already confirmed SYNCED/ALREADY_SUBMITTED record from a racing retry.
        if str(rec_now.get("status") or "") not in {"SYNCED", "ALREADY_SUBMITTED"}:
            subs.update_one(
                {"idempotency_key": clean_key, "status": {"$nin": ["SYNCED", "ALREADY_SUBMITTED"]}},
                {
                    "$set": {
                        "status": "FAILED",
                        "last_error": err_text,
                        "last_attempt_at": now,
                        "updated_at": now,
                    },
                    "$push": {
                        "retry_history": {
                            "attempt": attempt_n,
                            "at": now,
                            "status": "FAILED",
                            "detail": err_text,
                        }
                    },
                },
            )
        log_connectivity_event(
            mdb,
            event_type="CONNECTION_FAILURE" if not isinstance(exc, (ValueError, PermissionError)) else "SUBMISSION_RETRIED",
            source=norm_source,
            actor=user.user_id,
            reference_id=sub_id,
            outcome="FAILED",
            detail=f"Submission failed for draft {draft.draft_id}: {err_text}",
        )
        raise

    now = _utc_now()
    ticket_id = str(result["ticket_id"])
    already = bool(result.get("already_submitted"))
    final_status = "ALREADY_SUBMITTED" if already else "SYNCED"
    rec_now = subs.find_one({"idempotency_key": clean_key}) or {"attempt_count": 1}
    attempt_n = int(rec_now.get("attempt_count") or 1)
    # Preserve SYNCED when a concurrent duplicate attempt finishes after the creator attempt.
    # Also ensure the creator attempt (already=False) promotes a racing ALREADY_SUBMITTED back to SYNCED.
    if not already:
        persisted_status = "SYNCED"
    elif str(rec_now.get("status") or "") == "SYNCED":
        persisted_status = "SYNCED"
    else:
        persisted_status = final_status
    subs.update_one(
        {"idempotency_key": clean_key},
        {
            "$set": {
                "status": persisted_status,
                "ticket_id": ticket_id,
                "duplicate_prevented": bool(already or rec_now.get("duplicate_prevented")),
                "last_error": None,
                "last_attempt_at": now,
                "updated_at": now,
            },
            "$push": {
                "retry_history": {
                    "attempt": attempt_n,
                    "at": now,
                    "status": final_status,
                    "detail": (
                        f"Draft already submitted as {ticket_id}."
                        if already
                        else f"Created grievance ticket {ticket_id}."
                    ),
                }
            },
        },
    )
    updated = subs.find_one({"idempotency_key": clean_key})
    log_connectivity_event(
        mdb,
        event_type="DUPLICATE_PREVENTED" if already else "GRIEVANCE_CREATED",
        source=norm_source,
        actor=user.user_id,
        reference_id=ticket_id,
        outcome=final_status,
        detail=(
            f"Prevented duplicate ticket creation for draft {draft.draft_id} -> {ticket_id}."
            if already
            else f"Grievance {ticket_id} created from draft {draft.draft_id} via {norm_source}."
        ),
    )
    _complete_draft_confirmation_followups(
        mdb, draft_id=draft.draft_id, citizen_id=user.user_id, source=norm_source, ticket_id=ticket_id
    )

    return {
        **result,
        "already_submitted": already,
        "duplicate_prevented": already,
        "submission_id": sub_id,
        "idempotency_key": clean_key,
        "submission_status": final_status,
        "attempt_count": attempt_n,
        "source": norm_source,
        "draft_id": draft.draft_id,
        "reference_number": ticket_id,
        "submission": _serialize_submission(updated),
    }


def list_saved_drafts(db: Session, *, user: User, mongo_db: Any | None = None) -> dict[str, Any]:
    """List the authenticated citizen's unfinished saved drafts with live sync/follow-up metadata."""
    mdb = _get_mongo(mongo_db)
    drafts = (
        db.query(Draft)
        .filter(Draft.user_id == user.user_id)
        .order_by(Draft.updated_at.desc())
        .all()
    )
    unfinished = [d for d in drafts if (d.status or "").upper() not in {"SUBMITTED", "CANCELLED"}]
    items: list[dict[str, Any]] = []
    for draft in unfinished:
        data = serialize_draft(db, draft)
        latest_sub = mdb["submission_records"].find_one(
            {"draft_id": draft.draft_id}, sort=[("last_attempt_at", DESCENDING)]
        )
        open_fups = mdb["citizen_followups"].count_documents({
            "draft_id": draft.draft_id,
            "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
        })
        items.append({
            **data,
            "is_submitted": False,
            "submission_status": latest_sub.get("status") if latest_sub else None,
            "last_idempotency_key": latest_sub.get("idempotency_key") if latest_sub else None,
            "open_followups_count": int(open_fups),
        })
    return {"drafts": items, "total": len(items)}


def delete_saved_draft(db: Session, *, user: User, draft_id: str, mongo_db: Any | None = None) -> dict[str, Any]:
    """Cancel an unfinished draft owned by the caller (never deletes submitted drafts)."""
    draft = db.get(Draft, draft_id)
    if draft is None:
        raise LookupError(f"Draft '{draft_id}' not found.")
    if draft.user_id != user.user_id:
        raise PermissionError("Draft belongs to a different user.")
    if (draft.status or "").upper() == "SUBMITTED":
        raise ValueError("Cannot delete an already submitted draft.")
    existing_ticket = db.query(Ticket).filter(Ticket.draft_id == draft.draft_id).first()
    if existing_ticket is not None:
        raise ValueError(f"Cannot delete draft '{draft_id}' because ticket '{existing_ticket.ticket_id}' was already submitted.")

    cancelled = cancel_draft(db, user=user, draft=draft)
    mdb = _get_mongo(mongo_db)
    now = _utc_now()
    active_fups = list(mdb["citizen_followups"].find({
        "draft_id": draft.draft_id,
        "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
    }))
    for doc in active_fups:
        mdb["citizen_followups"].update_one(
            {"followup_id": doc["followup_id"]},
            {
                "$set": {
                    "status": "CANCELLED",
                    "cancel_reason": "Draft deleted by citizen.",
                    "next_reminder_at": None,
                    "updated_at": now,
                }
            },
        )
        log_connectivity_event(
            mdb,
            event_type="FOLLOWUP_COMPLETED",
            source=doc.get("source") or "mobile",
            actor=user.user_id,
            reference_id=doc["followup_id"],
            outcome="CANCELLED",
            detail=f"Cancelled pending follow-up because draft {draft_id} was deleted by owner.",
        )
    return {"draft": cancelled, "cancelled_followups": len(active_fups)}


def enqueue_whatsapp_message(
    mongo_db: Any,
    *,
    event_id: str,
    recipient_user_id: str | None,
    to_chat_id_value: str | None,
    body: str,
    ticket_id: str | None = None,
    draft_id: str | None = None,
    client: Any | None = None,
    send_now: bool = True,
) -> dict[str, Any]:
    """Persist an outgoing WhatsApp message with stable event_id dedup and honest send status."""
    clean_event_id = str(event_id or "").strip()
    if not clean_event_id:
        raise ValueError("event_id is required for whatsapp_outbox deduplication.")
    clean_body = _redact(body)
    if not clean_body:
        raise ValueError("WhatsApp message body cannot be empty.")

    mdb = _get_mongo(mongo_db)
    outbox = mdb["whatsapp_outbox"]
    existing = outbox.find_one({"event_id": clean_event_id})
    if existing is not None:
        return _serialize_outbox(existing)

    now = _utc_now()
    outbox_id = f"WAOB-{uuid.uuid4().hex[:12].upper()}"
    doc = {
        "outbox_id": outbox_id,
        "event_id": clean_event_id,
        "to_chat_id_masked": mask_chat_id(to_chat_id_value) if to_chat_id_value else "****",
        "recipient_user_id": recipient_user_id,
        "ticket_id": ticket_id,
        "draft_id": draft_id,
        "body": clean_body,
        "status": "QUEUED",
        "attempts": 0,
        "provider_message_id": None,
        "last_error": None,
        "next_retry_at": now,
        "created_at": now,
        "updated_at": now,
    }
    try:
        outbox.insert_one(doc)
    except DuplicateKeyError:
        existing = outbox.find_one({"event_id": clean_event_id})
        if existing is not None:
            return _serialize_outbox(existing)
        raise

    if send_now:
        return _deliver_outbox_doc(
            mdb,
            outbox_id=outbox_id,
            target_chat_id=to_chat_id_value,
            client=client,
        )
    return _serialize_outbox(doc)


def _deliver_outbox_doc(
    mdb: Any,
    *,
    outbox_id: str,
    target_chat_id: str | None,
    client: Any | None = None,
) -> dict[str, Any]:
    outbox = mdb["whatsapp_outbox"]
    doc = outbox.find_one({"outbox_id": outbox_id})
    if doc is None:
        raise LookupError(f"Outbox message '{outbox_id}' not found.")
    if doc.get("status") == "SENT":
        return _serialize_outbox(doc)

    now = _utc_now()
    attempts = int(doc.get("attempts") or 0) + 1
    normalized_chat = to_chat_id(target_chat_id) if target_chat_id else None
    if not normalized_chat:
        err = "invalid_or_missing_recipient"
        outbox.update_one(
            {"outbox_id": outbox_id},
            {
                "$set": {
                    "status": "FAILED",
                    "attempts": attempts,
                    "last_error": err,
                    "next_retry_at": now + timedelta(minutes=15 * min(attempts, 8)),
                    "updated_at": now,
                }
            },
        )
        return _serialize_outbox(outbox.find_one({"outbox_id": outbox_id}))

    sender = client if client is not None else GreenApiClient()
    try:
        res = sender.send_message(normalized_chat, doc["body"])
    except Exception as exc:
        res = {"ok": False, "error": type(exc).__name__}

    if isinstance(res, dict) and res.get("ok"):
        mid = str(res.get("message_id") or "") or None
        outbox.update_one(
            {"outbox_id": outbox_id},
            {
                "$set": {
                    "status": "SENT",
                    "attempts": attempts,
                    "provider_message_id": mid,
                    "last_error": None,
                    "next_retry_at": None,
                    "updated_at": now,
                }
            },
        )
    else:
        raw_err = res.get("error") if isinstance(res, dict) else "send_failed"
        err = _redact(str(raw_err or "send_failed"))
        outbox.update_one(
            {"outbox_id": outbox_id},
            {
                "$set": {
                    "status": "FAILED",
                    "attempts": attempts,
                    "last_error": err,
                    "next_retry_at": now + timedelta(minutes=15 * min(attempts, 8)),
                    "updated_at": now,
                }
            },
        )
    return _serialize_outbox(outbox.find_one({"outbox_id": outbox_id}))


def retry_outbox_message(
    db: Session,
    *,
    outbox_id: str,
    actor_id: str,
    client: Any | None = None,
    chat_id_override: str | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Manually retry a FAILED or QUEUED WhatsApp outbox message without duplicating SENT messages."""
    mdb = _get_mongo(mongo_db)
    doc = mdb["whatsapp_outbox"].find_one({"outbox_id": outbox_id})
    if doc is None:
        raise LookupError(f"Outbox message '{outbox_id}' not found.")
    if doc.get("status") == "SENT":
        return _serialize_outbox(doc)

    target = chat_id_override
    if not target and doc.get("recipient_user_id"):
        user = db.get(User, doc["recipient_user_id"])
        if user is not None and user.mobile_number:
            target = user.mobile_number

    result = _deliver_outbox_doc(mdb, outbox_id=outbox_id, target_chat_id=target, client=client)
    log_connectivity_event(
        mdb,
        event_type="REMINDER_SENT" if result["status"] == "SENT" else "REMINDER_FAILED",
        source="whatsapp",
        actor=actor_id,
        reference_id=outbox_id,
        outcome=result["status"],
        detail=(
            f"Manual retry accepted by provider (msg_id={result.get('provider_message_id') or 'n/a'})."
            if result["status"] == "SENT"
            else f"Manual retry failed: {result.get('last_error') or 'unknown_error'}."
        ),
    )
    return result


def schedule_followup(
    db: Session,
    *,
    citizen_id: str,
    question_id: str,
    question_text: str,
    question_type: str,
    source: str = "mobile",
    draft_id: str | None = None,
    ticket_id: str | None = None,
    urgency: str | None = None,
    response_deadline: datetime | None = None,
    max_reminders: int | None = None,
    first_reminder_hours: float | None = None,
    second_reminder_hours: float | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Create or return an active citizen follow-up question with scheduled reminder timing."""
    q_type = str(question_type or "").strip().lower()
    if q_type not in FOLLOWUP_QUESTION_TYPES:
        raise ValueError(f"Unsupported question_type '{q_type}'.")
    clean_q_text = _redact(question_text)
    if not clean_q_text:
        raise ValueError("question_text cannot be empty.")
    norm_source = str(source or "mobile").strip().lower()
    if norm_source not in {"mobile", "whatsapp", "system"}:
        norm_source = "mobile"

    mdb = _get_mongo(mongo_db)
    fups = mdb["citizen_followups"]
    existing = fups.find_one({
        "citizen_id": citizen_id,
        "question_id": str(question_id).strip(),
        "draft_id": draft_id,
        "ticket_id": ticket_id,
        "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
    })
    if existing is not None:
        return _serialize_followup(existing)

    dept_id: str | None = None
    dept_name: str | None = None
    resolved_urgency = str(urgency or "").strip().upper()
    if ticket_id:
        ticket = db.get(Ticket, ticket_id)
        if ticket is not None:
            dept_id = ticket.department_id
            dept_name = ticket.department
            if not resolved_urgency:
                resolved_urgency = str(ticket.priority_band or ticket.urgency or "MEDIUM").upper()
    elif draft_id:
        draft = db.get(Draft, draft_id)
        if draft is not None:
            if not resolved_urgency:
                resolved_urgency = str(draft.urgency or "MEDIUM").upper()
            payload = dict(draft.payload_json or {})
            dept_id = payload.get("department_id") or None
            dept_name = payload.get("department") or None
            if not dept_id and draft.category_id:
                from app.db.models import CategoryMaster

                cm = db.get(CategoryMaster, draft.category_id)
                if cm is not None:
                    dept_id = cm.responsible_department_id
                    dept_name = cm.responsible_department
    if resolved_urgency not in URGENCY_LEVELS:
        resolved_urgency = "MEDIUM"

    policy = get_reminder_policy(db)
    first_h = float(first_reminder_hours) if first_reminder_hours is not None else float(policy["first_reminder_hours"])
    second_h = float(second_reminder_hours) if second_reminder_hours is not None else float(policy["second_reminder_hours"])
    second_h = max(first_h, second_h)
    max_rem = int(max_reminders) if max_reminders is not None else int(policy["max_reminders"])
    grace_h = float(policy["escalation_grace_hours"])

    now = _utc_now()
    next_rem = now + timedelta(hours=first_h)
    deadline = _as_utc(response_deadline) if response_deadline is not None else now + timedelta(hours=second_h + grace_h)
    followup_id = f"FUP-{uuid.uuid4().hex[:12].upper()}"
    doc = {
        "followup_id": followup_id,
        "citizen_id": citizen_id,
        "draft_id": draft_id,
        "ticket_id": ticket_id,
        "department_id": dept_id,
        "department": dept_name,
        "question_id": str(question_id).strip(),
        "question_text": clean_q_text,
        "question_type": q_type,
        "source": norm_source,
        "created_at": now,
        "response_deadline": deadline,
        "last_citizen_response": None,
        "answered_at": None,
        "reminder_count": 0,
        "max_reminders": max(1, max_rem),
        "first_reminder_hours": first_h,
        "second_reminder_hours": second_h,
        "next_reminder_at": next_rem,
        "last_reminder_at": None,
        "last_delivery_error": None,
        "status": "REMINDER_SCHEDULED",
        "urgency": resolved_urgency,
        "cancel_reason": None,
        "escalation_id": None,
        "updated_at": now,
    }
    fups.insert_one(doc)
    log_connectivity_event(
        mdb,
        event_type="REMINDER_SCHEDULED",
        source=norm_source,
        actor="SYSTEM",
        reference_id=followup_id,
        outcome="REMINDER_SCHEDULED",
        detail=f"Scheduled {q_type} follow-up ({resolved_urgency}) with first reminder at {_iso(next_rem)}.",
    )
    return _serialize_followup(doc)


def mark_followup_answered(
    db: Session,
    *,
    user: User,
    response_text: str,
    followup_id: str | None = None,
    question_id: str | None = None,
    draft_id: str | None = None,
    ticket_id: str | None = None,
    source: str = "mobile",
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Record a citizen's answer to a pending follow-up question (never closes unrelated tickets)."""
    del db
    clean_resp = _redact(response_text)
    if not clean_resp:
        raise ValueError("response_text cannot be empty.")

    mdb = _get_mongo(mongo_db)
    fups = mdb["citizen_followups"]
    doc: dict[str, Any] | None = None
    if followup_id:
        doc = fups.find_one({"followup_id": followup_id})
    else:
        query: dict[str, Any] = {"citizen_id": user.user_id, "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES | {"ESCALATED"})}}
        if question_id:
            query["question_id"] = question_id
        if draft_id:
            query["draft_id"] = draft_id
        if ticket_id:
            query["ticket_id"] = ticket_id
        doc = fups.find_one(query, sort=[("created_at", DESCENDING)])

    if doc is None:
        raise LookupError("Pending follow-up question not found.")
    if doc.get("citizen_id") != user.user_id and user.role != "admin":
        raise PermissionError("Follow-up belongs to a different citizen.")
    if doc.get("status") == "CANCELLED":
        raise ValueError("Follow-up has been cancelled.")
    if doc.get("status") == "ANSWERED":
        return _serialize_followup(doc)

    now = _utc_now()
    fups.update_one(
        {"followup_id": doc["followup_id"]},
        {
            "$set": {
                "status": "ANSWERED",
                "last_citizen_response": clean_resp,
                "answered_at": now,
                "next_reminder_at": None,
                "updated_at": now,
            }
        },
    )
    updated = fups.find_one({"followup_id": doc["followup_id"]})
    log_connectivity_event(
        mdb,
        event_type="CITIZEN_RESPONSE_RECEIVED",
        source=source or doc.get("source") or "mobile",
        actor=user.user_id,
        reference_id=doc["followup_id"],
        outcome="ANSWERED",
        detail=f"Citizen replied to {doc.get('question_type')} follow-up.",
    )
    log_connectivity_event(
        mdb,
        event_type="FOLLOWUP_COMPLETED",
        source=source or doc.get("source") or "mobile",
        actor=user.user_id,
        reference_id=doc["followup_id"],
        outcome="ANSWERED",
        detail="Follow-up marked ANSWERED after citizen response.",
    )
    return _serialize_followup(updated)


def _compose_reminder_message(doc: dict[str, Any]) -> str:
    if doc.get("ticket_id"):
        ref_line = f"Grievance {doc['ticket_id']}"
    elif doc.get("draft_id"):
        ref_line = f"Unsubmitted Draft {doc['draft_id']} (not yet submitted)"
    else:
        ref_line = "Your pending Voice2Fix request"
    return (
        f"Voice2Fix Reminder — {ref_line}: "
        f"{_redact(doc.get('question_text'))} "
        "Please reply when convenient. Your grievance will NOT be closed without your confirmation."
    )


def send_followup_reminder(
    db: Session,
    *,
    followup_id: str,
    actor_id: str = "SYSTEM",
    client: Any | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Send the next reminder for an active follow-up via in-app notification and WhatsApp outbox."""
    mdb = _get_mongo(mongo_db)
    fups = mdb["citizen_followups"]
    doc = fups.find_one({"followup_id": followup_id})
    if doc is None:
        raise LookupError(f"Follow-up '{followup_id}' not found.")
    if doc.get("status") in {"ANSWERED", "CANCELLED"}:
        return {"followup": _serialize_followup(doc), "outbox": None, "notification_id": None}

    current_count = int(doc.get("reminder_count") or 0)
    max_rem = int(doc.get("max_reminders") or 2)
    if current_count >= max_rem:
        raise ValueError(f"Maximum reminder limit ({max_rem}) already reached for follow-up '{followup_id}'.")

    next_count = current_count + 1
    now = _utc_now()
    message = _compose_reminder_message(doc)
    user = db.get(User, doc["citizen_id"]) if doc.get("citizen_id") else None

    notif_id: str | None = None
    if user is not None:
        notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
        db.add(
            Notification(
                notification_id=notif_id,
                ticket_id=doc.get("ticket_id"),
                user_id=user.user_id,
                channel="IN_APP",
                recipient=user.user_id,
                subject="Voice2Fix Follow-up Reminder",
                body=message,
                language=user.preferred_language or "en",
                status="QUEUED",
            )
        )
        db.commit()

    outbox_res: dict[str, Any] | None = None
    delivery_failed = False
    delivery_err: str | None = None
    should_whatsapp = (doc.get("source") == "whatsapp") or (
        user is not None and bool((user.channels_json or {}).get("whatsapp")) and bool(user.mobile_number)
    )
    if should_whatsapp:
        event_id = f"followup:{followup_id}:rem:{next_count}"
        phone = user.mobile_number if user is not None else None
        outbox_res = enqueue_whatsapp_message(
            mdb,
            event_id=event_id,
            recipient_user_id=doc.get("citizen_id"),
            to_chat_id_value=phone,
            body=message,
            ticket_id=doc.get("ticket_id"),
            draft_id=doc.get("draft_id"),
            client=client,
            send_now=True,
        )
        if outbox_res["status"] != "SENT":
            delivery_failed = True
            delivery_err = outbox_res.get("last_error") or "whatsapp_send_failed"

    created_at = _as_utc(doc.get("created_at")) or now
    second_h = float(doc.get("second_reminder_hours") or 48.0)
    next_rem_at = (created_at + timedelta(hours=second_h)) if next_count < max_rem else None
    if next_rem_at is not None and next_rem_at <= now:
        next_rem_at = now + timedelta(hours=24.0)

    new_status = "DELIVERY_FAILED" if delivery_failed else "REMINDER_SENT"
    fups.update_one(
        {"followup_id": followup_id},
        {
            "$set": {
                "reminder_count": next_count,
                "last_reminder_at": now,
                "next_reminder_at": next_rem_at,
                "last_delivery_error": delivery_err,
                "status": new_status,
                "updated_at": now,
            }
        },
    )
    updated = fups.find_one({"followup_id": followup_id})
    log_connectivity_event(
        mdb,
        event_type="REMINDER_FAILED" if delivery_failed else "REMINDER_SENT",
        source=doc.get("source") or "mobile",
        actor=actor_id,
        reference_id=followup_id,
        outcome=new_status,
        detail=(
            f"Reminder #{next_count} delivery failed: {delivery_err}"
            if delivery_failed
            else (
                f"Reminder #{next_count} accepted by WhatsApp provider."
                if outbox_res is not None
                else f"Reminder #{next_count} queued in-app notification."
            )
        ),
    )
    return {
        "followup": _serialize_followup(updated),
        "outbox": outbox_res,
        "notification_id": notif_id,
    }


def cancel_followup(
    *,
    followup_id: str,
    actor_id: str,
    reason: str,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Cancel an active follow-up with mandatory audited reason."""
    clean_reason = _redact(reason)
    if not clean_reason:
        raise ValueError("A non-empty cancellation reason is required.")
    mdb = _get_mongo(mongo_db)
    fups = mdb["citizen_followups"]
    doc = fups.find_one({"followup_id": followup_id})
    if doc is None:
        raise LookupError(f"Follow-up '{followup_id}' not found.")
    if doc.get("status") == "ANSWERED":
        raise ValueError("Cannot cancel an already answered follow-up.")
    if doc.get("status") == "CANCELLED":
        return _serialize_followup(doc)

    now = _utc_now()
    fups.update_one(
        {"followup_id": followup_id},
        {
            "$set": {
                "status": "CANCELLED",
                "cancel_reason": clean_reason,
                "next_reminder_at": None,
                "updated_at": now,
            }
        },
    )
    updated = fups.find_one({"followup_id": followup_id})
    log_connectivity_event(
        mdb,
        event_type="FOLLOWUP_COMPLETED",
        source=doc.get("source") or "system",
        actor=actor_id,
        reference_id=followup_id,
        outcome="CANCELLED",
        detail=f"Cancelled by {actor_id}: {clean_reason}",
    )
    return _serialize_followup(updated)


def create_escalation_for_followup(
    db: Session,
    *,
    followup_id: str,
    actor_id: str = "SYSTEM",
    reason: str | None = None,
    notes: str | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Create a human escalation task for a follow-up without closing tickets or faking submissions."""
    mdb = _get_mongo(mongo_db)
    fups = mdb["citizen_followups"]
    escs = mdb["human_escalations"]
    doc = fups.find_one({"followup_id": followup_id})
    if doc is None:
        raise LookupError(f"Follow-up '{followup_id}' not found.")

    existing_open = escs.find_one({
        "followup_id": followup_id,
        "status": {"$in": ["OPEN", "IN_PROGRESS"]},
    })
    if existing_open is not None:
        return {"escalation": _serialize_escalation(existing_open), "followup": _serialize_followup(doc)}

    ticket_id = doc.get("ticket_id")
    draft_id = doc.get("draft_id")
    ticket = db.get(Ticket, ticket_id) if ticket_id else None
    draft = db.get(Draft, draft_id) if draft_id else None

    # Critical safety distinction: never imply an unsubmitted draft was submitted!
    if ticket is not None:
        submission_status_note = "SUBMITTED_TICKET"
        default_reason = (
            f"Citizen has not replied for ticket {ticket.ticket_id} (status preserved as {ticket.status}). "
            "Human verification/outreach required; ticket was NOT auto-closed."
        )
        dept_id = doc.get("department_id") or ticket.department_id
        dept_name = doc.get("department") or ticket.department
    elif draft is not None:
        submission_status_note = "UNSUBMITTED_DRAFT_ONLY"
        default_reason = (
            f"Urgent unsubmitted draft {draft.draft_id} awaits citizen reply (draft is NOT submitted as a ticket). "
            "Human review/outreach requested."
        )
        dept_id = doc.get("department_id")
        dept_name = doc.get("department")
    else:
        submission_status_note = "NO_LINKED_RECORD"
        default_reason = "Follow-up requires manual human review due to lack of citizen response."
        dept_id = doc.get("department_id")
        dept_name = doc.get("department")

    if doc.get("status") == "DELIVERY_FAILED":
        citizen_resp_status = "DELIVERY_FAILED"
    elif int(doc.get("reminder_count") or 0) >= int(doc.get("max_reminders") or 2):
        citizen_resp_status = "UNANSWERED_AFTER_REMINDERS"
    else:
        citizen_resp_status = "MANUAL_ESCALATION"

    now = _utc_now()
    esc_id = f"ESC-{uuid.uuid4().hex[:12].upper()}"
    # Atomically claim the active follow-up first so concurrent scans/clicks cannot duplicate OPEN escalations.
    claimed = fups.update_one(
        {
            "followup_id": followup_id,
            "escalation_id": None,
            "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
        },
        {
            "$set": {
                "status": "ESCALATED",
                "escalation_id": esc_id,
                "next_reminder_at": None,
                "updated_at": now,
            }
        },
    )
    if not claimed.modified_count:
        latest_fup = fups.find_one({"followup_id": followup_id}) or doc
        existing_after = escs.find_one({
            "followup_id": followup_id,
            "status": {"$in": ["OPEN", "IN_PROGRESS"]},
        })
        if existing_after is not None:
            return {"escalation": _serialize_escalation(existing_after), "followup": _serialize_followup(latest_fup)}
        esc_ref = latest_fup.get("escalation_id") or doc.get("escalation_id")
        if esc_ref:
            latest_esc = escs.find_one({"escalation_id": esc_ref})
            if latest_esc is not None:
                return {"escalation": _serialize_escalation(latest_esc), "followup": _serialize_followup(latest_fup)}
        raise ValueError(f"Follow-up '{followup_id}' is not eligible for escalation.")

    esc_doc = {
        "escalation_id": esc_id,
        "followup_id": followup_id,
        "ticket_id": ticket.ticket_id if ticket is not None else None,
        "draft_id": draft.draft_id if draft is not None else draft_id,
        "submission_status_note": submission_status_note,
        "department_id": dept_id,
        "department": dept_name,
        "priority": doc.get("urgency") or "MEDIUM",
        "reason": _redact(reason) or default_reason,
        "citizen_response_status": citizen_resp_status,
        "assigned_officer_id": None,
        "notes": _redact(notes),
        "outcome": None,
        "status": "OPEN",
        "resolved_by": None,
        "resolved_at": None,
        "created_at": now,
        "updated_at": now,
    }
    try:
        escs.insert_one(esc_doc)
    except Exception:
        # Roll back claim so a subsequent scan or staff retry can escalate cleanly.
        fups.update_one(
            {"followup_id": followup_id, "escalation_id": esc_id},
            {
                "$set": {
                    "status": doc.get("status") or "AWAITING_REPLY",
                    "escalation_id": None,
                    "next_reminder_at": doc.get("next_reminder_at"),
                    "updated_at": _utc_now(),
                }
            },
        )
        raise
    updated_fup = fups.find_one({"followup_id": followup_id})
    log_connectivity_event(
        mdb,
        event_type="ESCALATION_CREATED",
        source=doc.get("source") or "system",
        actor=actor_id,
        reference_id=esc_id,
        outcome="OPEN",
        detail=f"{submission_status_note}: {esc_doc['reason']}",
    )
    return {
        "escalation": _serialize_escalation(esc_doc),
        "followup": _serialize_followup(updated_fup),
    }


def scan_due_reminders_and_escalations(
    db: Session,
    *,
    now: datetime | None = None,
    client: Any | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Scan open follow-ups to send due reminders and escalate urgent overdue cases.

    STRICT SAFETY: never auto-resolves or auto-closes any grievance on citizen silence.
    """
    mdb = _get_mongo(mongo_db)
    ref_now = _as_utc(now) or _utc_now()
    active_docs = list(mdb["citizen_followups"].find({
        "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
    }))
    reminders_sent = 0
    reminders_failed = 0
    escalations_created = 0

    for doc in active_docs:
        rem_count = int(doc.get("reminder_count") or 0)
        max_rem = int(doc.get("max_reminders") or 2)
        next_rem = _as_utc(doc.get("next_reminder_at"))
        deadline = _as_utc(doc.get("response_deadline"))
        urgency = str(doc.get("urgency") or "MEDIUM").upper()

        if rem_count < max_rem and next_rem is not None and next_rem <= ref_now:
            # Claim this reminder first, so two overlapping scans cannot both send it.
            claimed = mdb["citizen_followups"].update_one(
                {"followup_id": doc["followup_id"], "reminder_count": rem_count,
                 "next_reminder_at": doc.get("next_reminder_at")},
                {"$set": {"next_reminder_at": None}},
            )
            if not claimed.modified_count:
                continue
            try:
                res = send_followup_reminder(db, followup_id=doc["followup_id"], actor_id="SYSTEM", client=client, mongo_db=mdb)
            except Exception:
                mdb["citizen_followups"].update_one({"followup_id": doc["followup_id"]},
                                                    {"$set": {"next_reminder_at": doc.get("next_reminder_at")}})
                raise
            if res["followup"]["status"] == "DELIVERY_FAILED":
                reminders_failed += 1
            else:
                reminders_sent += 1
            continue

        if rem_count >= max_rem and deadline is not None and deadline <= ref_now and urgency in URGENT_LEVELS:
            had_esc = bool(doc.get("escalation_id"))
            esc_res = create_escalation_for_followup(db, followup_id=doc["followup_id"], actor_id="SYSTEM", mongo_db=mdb)
            if not had_esc and esc_res["followup"].get("escalation_id") == esc_res["escalation"]["escalation_id"]:
                escalations_created += 1

    return {
        "scanned": len(active_docs),
        "reminders_sent": reminders_sent,
        "reminders_failed": reminders_failed,
        "escalations_created": escalations_created,
        "auto_closed_tickets": 0,
    }


_PENDING_DRAFTS = ("COLLECTING", "DRAFT_READY")


def _pending_citizen_actions(db: Session, now: datetime) -> dict[str, dict[str, Any]]:
    """What citizens currently owe a reply on, keyed by a stable question id.

    Read from state instead of hooked into each intake path, so app, WhatsApp, web and
    policy changes are all covered and a repeated scan finds the same question.
    """
    settings = get_settings()
    idle_before = now - timedelta(minutes=settings.followup_idle_minutes)
    not_older_than = now - timedelta(days=settings.followup_max_age_days)
    pending: dict[str, dict[str, Any]] = {}

    for draft in db.query(Draft).all():
        updated = _as_utc(draft.updated_at) or now
        if draft.status not in _PENDING_DRAFTS or not (draft.description or "").strip():
            continue
        if updated > idle_before or updated < not_older_than:
            continue
        ready = draft.status == "DRAFT_READY"
        pending[f"draft:{draft.draft_id}:{draft.status}"] = {
            "citizen_id": draft.user_id,
            "draft_id": draft.draft_id,
            "question_type": "draft_confirmation" if ready else "missing_location",
            "question_text": (
                "Your complaint is ready. Please review and confirm it so it can be submitted."
                if ready else "We still need the location to register your complaint."
            ),
            "urgency": draft.urgency,
        }

    for ticket in db.query(Ticket).filter(Ticket.status == "RESOLVED_PENDING_CITIZEN").all():
        resolved = _as_utc(ticket.resolved_at) or _as_utc(ticket.updated_at) or now
        if resolved > idle_before or resolved < not_older_than:
            continue
        pending[f"resolution:{ticket.ticket_id}:{int(ticket.reopen_count or 0)}"] = {
            "citizen_id": ticket.user_id,
            "ticket_id": ticket.ticket_id,
            "question_type": "resolution_feedback",
            "question_text": "Is the problem solved? Please confirm, or tell us what is still wrong.",
        }

    for spec in _missing_policy_fields(db):
        pending[spec.pop("question_id")] = spec
    return pending


def run_followup_cycle(db: Session, *, now: datetime | None = None, client: Any | None = None,
                       mongo_db: Any | None = None) -> dict[str, Any]:
    """One background tick: open follow-ups, close answered ones, remind, and flag silence.

    Silence never changes a grievance's status. It only asks a person to look.
    """
    mdb = _get_mongo(mongo_db)
    ref_now = _as_utc(now) or _utc_now()
    ensure_indexes(mdb)
    fups = mdb["citizen_followups"]
    pending = _pending_citizen_actions(db, ref_now)

    created = 0
    for question_id, spec in pending.items():
        if not spec["citizen_id"] or fups.find_one({"question_id": question_id}) is not None:
            continue  # one follow-up per question, whatever happened to it
        schedule_followup(db, question_id=question_id, source="system", mongo_db=mdb, **spec)
        created += 1

    answered = 0
    for doc in list(fups.find({"status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES | {"ESCALATED"})}})):
        question_id = str(doc.get("question_id") or "")
        if not question_id.startswith(("draft:", "resolution:", "info:")) or question_id in pending:
            continue
        if not question_id.startswith("info:") and _still_waiting(db, doc):
            continue
        fups.update_one({"followup_id": doc["followup_id"]},
                        {"$set": {"status": "ANSWERED", "answered_at": ref_now, "next_reminder_at": None,
                                  "updated_at": ref_now}})
        answered += 1

    result = scan_due_reminders_and_escalations(db, now=ref_now, client=client, mongo_db=mdb)

    # A submitted grievance nobody answered about needs a person even when it is not urgent.
    for doc in list(fups.find({"status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)}, "ticket_id": {"$ne": None}})):
        deadline = _as_utc(doc.get("response_deadline"))
        if int(doc.get("reminder_count") or 0) >= int(doc.get("max_reminders") or 2) and deadline and deadline <= ref_now:
            had_esc = bool(doc.get("escalation_id"))
            esc_res = create_escalation_for_followup(db, followup_id=doc["followup_id"], actor_id="SYSTEM", mongo_db=mdb)
            if not had_esc and esc_res["followup"].get("escalation_id") == esc_res["escalation"]["escalation_id"]:
                result["escalations_created"] += 1
    db.commit()
    return {**result, "followups_created": created, "followups_answered": answered}


def _missing_policy_fields(db: Session) -> list[dict[str, Any]]:
    """One follow-up per grievance and set of still-missing fields."""
    from app.services.missing_information import pending_fields
    from app.services.orchestrator import get_active_orchestration_policy

    policy = get_active_orchestration_policy(db)
    if not policy.get("field_definitions") and not any(r.get("required_fields") for r in policy.get("rules") or []):
        return []
    found = []
    for ticket in db.query(Ticket).all():
        if ticket.status in {"CLOSED", "CLOSED_AUTO"}:
            continue
        names = sorted(f["name"] for f in pending_fields(db, ticket, policy))
        if names:
            found.append({
                "question_id": f"info:{ticket.ticket_id}:{','.join(names)}",
                "citizen_id": ticket.user_id,
                "ticket_id": ticket.ticket_id,
                "question_type": "missing_information",
                "question_text": "We need a little more information about your complaint. Open it in the app to answer.",
                "urgency": ticket.urgency,
            })
    return found


def _still_waiting(db: Session, doc: dict[str, Any]) -> bool:
    """The citizen has not acted yet (they may simply be typing: a fresh edit is not an answer)."""
    if doc.get("ticket_id"):
        ticket = db.get(Ticket, doc["ticket_id"])
        return ticket is not None and ticket.status == "RESOLVED_PENDING_CITIZEN"
    draft = db.get(Draft, doc.get("draft_id") or "")
    return draft is not None and doc.get("question_id") == f"draft:{draft.draft_id}:{draft.status}"


def _paginate(items: list[dict[str, Any]], *, offset: int, limit: int) -> dict[str, Any]:
    total = len(items)
    page = items[offset : offset + limit]
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "next_offset": offset + limit if (offset + limit) < total else None,
        "items": page,
    }


def build_connectivity_overview(db: Session, *, mongo_db: Any | None = None) -> dict[str, Any]:
    """Compute honest live Extension 05 reliability metrics directly from MongoDB."""
    mdb = _get_mongo(mongo_db)
    subs = mdb["submission_records"]
    fups = mdb["citizen_followups"]
    escs = mdb["human_escalations"]
    outbox = mdb["whatsapp_outbox"]
    audit = mdb["connectivity_audit_logs"]

    all_drafts = db.query(Draft).all()
    saved_drafts_count = sum(1 for d in all_drafts if (d.status or "").upper() not in {"SUBMITTED", "CANCELLED"})

    pending_sync = subs.count_documents({"status": {"$in": ["PENDING", "RETRYING"]}})
    failed_sync = subs.count_documents({"status": "FAILED"})
    synced_count = subs.count_documents({"status": "SYNCED"})
    already_submitted_count = subs.count_documents({"status": "ALREADY_SUBMITTED"})
    duplicates_prevented = subs.count_documents({"duplicate_prevented": True})
    duplicate_events = audit.count_documents({"event_type": "DUPLICATE_PREVENTED"})

    awaiting_reply = fups.count_documents({"status": {"$in": ["AWAITING_REPLY", "REMINDER_SCHEDULED", "REMINDER_SENT"]}})
    reminders_scheduled_count = fups.count_documents({"status": "REMINDER_SCHEDULED"})
    feedback_pending_count = fups.count_documents({
        "question_type": "resolution_feedback",
        "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
    })
    delivery_failed = fups.count_documents({"status": "DELIVERY_FAILED"})
    answered_followups = fups.count_documents({"status": "ANSWERED"})
    reminders_sent_events = audit.count_documents({"event_type": "REMINDER_SENT"})
    reminders_failed_events = audit.count_documents({"event_type": "REMINDER_FAILED"})

    open_escalations = escs.count_documents({"status": {"$in": ["OPEN", "IN_PROGRESS"]}})
    resolved_escalations = escs.count_documents({"status": "RESOLVED"})

    outbox_queued = outbox.count_documents({"status": "QUEUED"})
    outbox_sent = outbox.count_documents({"status": "SENT"})
    outbox_failed_docs = list(outbox.find({"status": "FAILED"}, {"event_id": 1}))
    outbox_failed = len(outbox_failed_docs)
    failed_followup_ids_in_outbox = {
        parts[1]
        for d in outbox_failed_docs
        if (parts := str(d.get("event_id") or "").split(":")) and len(parts) >= 3 and parts[0] == "followup"
    }
    unmatched_delivery_failed = sum(
        1
        for d in fups.find({"status": "DELIVERY_FAILED"}, {"followup_id": 1})
        if str(d.get("followup_id") or "") not in failed_followup_ids_in_outbox
    )
    failed_deliveries_unique = outbox_failed + unmatched_delivery_failed

    recent_failed = [_serialize_outbox(d) for d in outbox.find({"status": "FAILED"}).sort("updated_at", DESCENDING).limit(10)]
    recent_audit = [_serialize_audit(d) for d in audit.find({}).sort("timestamp", DESCENDING).limit(10)]

    return {
        "saved_drafts": int(saved_drafts_count),
        "pending_sync": int(pending_sync),
        "pending_submissions": int(pending_sync + failed_sync),
        "failed_sync": int(failed_sync),
        "synced_submissions": int(synced_count),
        "recovered_submissions": int(synced_count + already_submitted_count),
        "already_submitted_count": int(already_submitted_count),
        "duplicates_prevented": int(duplicates_prevented),
        "duplicate_events_count": int(duplicate_events),
        "awaiting_reply": int(awaiting_reply),
        "awaiting_response": int(awaiting_reply),
        "reminders_scheduled": int(reminders_scheduled_count),
        "delivery_failed": int(delivery_failed),
        "failed_deliveries": int(failed_deliveries_unique),
        "answered_followups": int(answered_followups),
        "reminders_sent": int(reminders_sent_events),
        "reminders_failed": int(reminders_failed_events),
        "open_escalations": int(open_escalations),
        "urgent_escalations": int(open_escalations),
        "resolution_feedback_pending": int(feedback_pending_count),
        "resolved_escalations": int(resolved_escalations),
        "outbox_queued": int(outbox_queued),
        "outbox_sent": int(outbox_sent),
        "outbox_failed": int(outbox_failed),
        "total_submissions": int(subs.count_documents({})),
        "total_followups": int(fups.count_documents({})),
        "total_escalations": int(escs.count_documents({})),
        "audit_events_count": int(audit.count_documents({})),
        "auto_close_on_silence": False,
        "policy": get_reminder_policy(db),
        "recent_outbox_failed": recent_failed,
        "recent_audit": recent_audit,
    }


def list_saved_drafts_admin(
    db: Session,
    *,
    q: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """List unfinished saved drafts for staff review without exposing citizen raw contact PII."""
    mdb = _get_mongo(mongo_db)
    drafts = db.query(Draft).order_by(Draft.updated_at.desc()).all()
    term = (q or "").strip().lower()
    rows: list[dict[str, Any]] = []
    user_cache: dict[str, User | None] = {}
    for d in drafts:
        if (d.status or "").upper() in {"SUBMITTED", "CANCELLED"}:
            continue
        if d.user_id not in user_cache:
            user_cache[d.user_id] = db.get(User, d.user_id)
        owner = user_cache[d.user_id]
        pseudonym = owner.pseudonym if owner is not None else "UNKNOWN"
        desc_safe = _redact(d.description)
        if term:
            hay = " ".join([d.draft_id or "", pseudonym, d.category or "", d.location or "", desc_safe]).lower()
            if term not in hay:
                continue
        latest_sub = mdb["submission_records"].find_one(
            {"draft_id": d.draft_id}, sort=[("last_attempt_at", DESCENDING)]
        )
        open_fups = mdb["citizen_followups"].count_documents({
            "draft_id": d.draft_id,
            "status": {"$in": list(ACTIVE_FOLLOWUP_STATUSES)},
        })
        rows.append({
            "draft_id": d.draft_id,
            "citizen_pseudonym": pseudonym,
            "citizen_masked": pseudonym,
            "source": "whatsapp" if str(d.session_id or "").startswith("SES-WA-") else "mobile",
            "status": d.status,
            "is_submitted": False,
            "category": d.category,
            "subcategory": d.subcategory,
            "urgency": d.urgency,
            "location": _redact(d.location),
            "description": desc_safe[:220],
            "description_preview": desc_safe[:220],
            "missing_details": list(d.missing_details_json or []),
            "missing_fields": list(d.missing_details_json or []),
            "language": d.language,
            "latest_submission_status": latest_sub.get("status") if latest_sub else None,
            "open_followups_count": int(open_fups),
            "reminder_status": "ACTIVE" if open_fups else "NONE",
            "last_activity": _iso(d.updated_at),
            "created_at": _iso(d.created_at),
            "updated_at": _iso(d.updated_at),
        })
    page = _paginate(rows, offset=offset, limit=limit)
    return {"drafts": page["items"], "total": page["total"], "offset": offset, "limit": limit, "next_offset": page["next_offset"]}


def list_submission_records(
    *,
    status: str = "",
    source: str = "",
    q: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    mdb = _get_mongo(mongo_db)
    query: dict[str, Any] = {}
    if status.strip():
        query["status"] = status.strip().upper()
    if source.strip():
        query["source"] = source.strip().lower()
    docs = list(mdb["submission_records"].find(query).sort("last_attempt_at", DESCENDING))
    term = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for doc in docs:
        ser = _serialize_submission(doc)
        if term:
            hay = " ".join(str(ser.get(k) or "") for k in ("submission_id", "draft_id", "ticket_id", "idempotency_key", "status", "source")).lower()
            if term not in hay:
                continue
        items.append(ser)
    page = _paginate(items, offset=offset, limit=limit)
    return {"submissions": page["items"], "total": page["total"], "offset": offset, "limit": limit, "next_offset": page["next_offset"]}


def list_followups(
    *,
    status: str = "",
    question_type: str = "",
    source: str = "",
    urgency: str = "",
    q: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    mdb = _get_mongo(mongo_db)
    query: dict[str, Any] = {}
    if status.strip():
        query["status"] = status.strip().upper()
    if question_type.strip():
        query["question_type"] = question_type.strip().lower()
    if source.strip():
        query["source"] = source.strip().lower()
    if urgency.strip():
        query["urgency"] = urgency.strip().upper()
    docs = list(mdb["citizen_followups"].find(query).sort("created_at", DESCENDING))
    term = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    now_dt = datetime.now(timezone.utc)
    for doc in docs:
        ser = _serialize_followup(doc)
        ser["reference_id"] = ser.get("ticket_id") or ser.get("draft_id")
        ser["category"] = ser.get("department")
        created_raw = doc.get("created_at")
        if isinstance(created_raw, datetime) and ser.get("status") in ACTIVE_FOLLOWUP_STATUSES:
            c_dt = created_raw if created_raw.tzinfo is not None else created_raw.replace(tzinfo=timezone.utc)
            mins = max(0, int((now_dt - c_dt).total_seconds() // 60))
            ser["waiting_duration"] = f"{mins // 60}h {mins % 60}m" if mins >= 60 else f"{mins}m"
        else:
            ser["waiting_duration"] = None
        if term:
            hay = " ".join(str(ser.get(k) or "") for k in ("followup_id", "draft_id", "ticket_id", "question_id", "question_text", "department")).lower()
            if term not in hay:
                continue
        items.append(ser)
    page = _paginate(items, offset=offset, limit=limit)
    return {"followups": page["items"], "total": page["total"], "offset": offset, "limit": limit, "next_offset": page["next_offset"]}


def _resolve_scoped_department(user: User, requested_department_id: str | None) -> str | None:
    req = (requested_department_id or "").strip() or None
    if user.role == "department":
        if not user.department_id:
            raise PermissionError("Department account is not linked to a department_id.")
        if req and req != user.department_id:
            raise PermissionError("Cannot access another department's escalations or follow-ups.")
        return user.department_id
    return req


def list_escalations(
    *,
    user: User,
    department_id: str = "",
    status: str = "",
    q: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    scoped_dept = _resolve_scoped_department(user, department_id)
    mdb = _get_mongo(mongo_db)
    query: dict[str, Any] = {}
    if scoped_dept:
        query["department_id"] = scoped_dept
    if status.strip():
        query["status"] = status.strip().upper()
    docs = list(mdb["human_escalations"].find(query).sort("created_at", DESCENDING))
    term = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for doc in docs:
        ser = _serialize_escalation(doc)
        if term:
            hay = " ".join(str(ser.get(k) or "") for k in ("escalation_id", "ticket_id", "draft_id", "reason", "department", "citizen_response_status")).lower()
            if term not in hay:
                continue
        items.append(ser)
    page = _paginate(items, offset=offset, limit=limit)
    return {"escalations": page["items"], "total": page["total"], "offset": offset, "limit": limit, "next_offset": page["next_offset"]}


def resolve_escalation(
    *,
    user: User,
    escalation_id: str,
    status_value: str = "RESOLVED",
    notes: str = "",
    outcome: str = "",
    assigned_officer_id: str | None = None,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Update or resolve a human escalation record without silently closing linked grievances."""
    norm_status = str(status_value or "RESOLVED").strip().upper()
    if norm_status not in {"IN_PROGRESS", "RESOLVED"}:
        raise ValueError("status must be 'IN_PROGRESS' or 'RESOLVED'.")
    clean_outcome = _redact(outcome)
    if norm_status == "RESOLVED" and not clean_outcome:
        raise ValueError("A non-empty outcome is required to resolve an escalation.")

    mdb = _get_mongo(mongo_db)
    escs = mdb["human_escalations"]
    doc = escs.find_one({"escalation_id": escalation_id})
    if doc is None:
        raise LookupError(f"Escalation '{escalation_id}' not found.")
    if user.role == "department":
        if not user.department_id or doc.get("department_id") != user.department_id:
            raise PermissionError("Cannot update an escalation belonging to another department.")

    now = _utc_now()
    updates: dict[str, Any] = {
        "status": norm_status,
        "notes": _redact(notes) if notes else doc.get("notes", ""),
        "assigned_officer_id": assigned_officer_id or doc.get("assigned_officer_id") or user.user_id,
        "updated_at": now,
    }
    if norm_status == "RESOLVED":
        updates["outcome"] = clean_outcome
        updates["resolved_by"] = user.user_id
        updates["resolved_at"] = now
    escs.update_one({"escalation_id": escalation_id}, {"$set": updates})
    updated = escs.find_one({"escalation_id": escalation_id})
    log_connectivity_event(
        mdb,
        event_type="FOLLOWUP_COMPLETED",
        source="system",
        actor=user.user_id,
        reference_id=escalation_id,
        outcome=norm_status,
        detail=f"Escalation {escalation_id} marked {norm_status}: {clean_outcome or updates['notes']}",
    )
    return _serialize_escalation(updated)


def list_connectivity_audit(
    *,
    event_type: str = "",
    source: str = "",
    q: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    mdb = _get_mongo(mongo_db)
    query: dict[str, Any] = {}
    if event_type.strip():
        query["event_type"] = event_type.strip().upper()
    if source.strip():
        query["source"] = source.strip().lower()
    docs = list(mdb["connectivity_audit_logs"].find(query).sort("timestamp", DESCENDING))
    term = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for doc in docs:
        ser = _serialize_audit(doc)
        if term:
            hay = " ".join(str(ser.get(k) or "") for k in ("log_id", "event_type", "source", "actor", "reference_id", "outcome", "detail")).lower()
            if term not in hay:
                continue
        items.append(ser)
    page = _paginate(items, offset=offset, limit=limit)
    return {"logs": page["items"], "total": page["total"], "offset": offset, "limit": limit, "next_offset": page["next_offset"]}


def list_department_followups(
    db: Session,
    *,
    user: User,
    department_id: str | None = None,
    status: str = "",
    offset: int = 0,
    limit: int = 50,
    mongo_db: Any | None = None,
) -> dict[str, Any]:
    """Return follow-ups and escalations strictly scoped to a department."""
    scoped_dept = _resolve_scoped_department(user, department_id)
    if not scoped_dept:
        raise ValueError("department_id query parameter is required for cross-department staff accounts.")
    mdb = _get_mongo(mongo_db)
    fup_query: dict[str, Any] = {"department_id": scoped_dept}
    esc_query: dict[str, Any] = {"department_id": scoped_dept}
    if status.strip():
        fup_query["status"] = status.strip().upper()
        esc_query["status"] = status.strip().upper()

    fup_docs = list(mdb["citizen_followups"].find(fup_query).sort("created_at", DESCENDING))
    esc_docs = list(mdb["human_escalations"].find(esc_query).sort("created_at", DESCENDING))

    user_cache: dict[str, User | None] = {}
    ticket_cache: dict[str, Ticket | None] = {}
    fup_items: list[dict[str, Any]] = []
    for doc in fup_docs:
        cid = doc.get("citizen_id") or ""
        if cid not in user_cache:
            user_cache[cid] = db.get(User, cid) if cid else None
        tid = doc.get("ticket_id") or ""
        if tid and tid not in ticket_cache:
            ticket_cache[tid] = db.get(Ticket, tid)
        ticket = ticket_cache.get(tid) if tid else None
        owner = user_cache[cid]
        ser = _serialize_followup(doc)
        ser.pop("citizen_id", None)
        if ticket is not None and ticket.identity_hiding:
            ser["citizen_pseudonym"] = "ANON-PROTECTED"
        else:
            ser["citizen_pseudonym"] = owner.pseudonym if owner is not None else "UNKNOWN"
        fup_items.append(ser)

    fup_page = _paginate(fup_items, offset=offset, limit=limit)
    esc_items = [_serialize_escalation(d) for d in esc_docs]
    return {
        "department_id": scoped_dept,
        "followups": fup_page["items"],
        "escalations": esc_items,
        "total_followups": fup_page["total"],
        "total_escalations": len(esc_items),
        "open_escalations": sum(1 for e in esc_items if e["status"] in {"OPEN", "IN_PROGRESS"}),
        "offset": offset,
        "limit": limit,
        "next_offset": fup_page["next_offset"],
    }
