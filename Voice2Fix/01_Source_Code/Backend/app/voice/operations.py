"""MongoDB-backed durable idempotency ledger for voice mutations/operations.

Enforces unique (user_id, operation_id) constraints atomically, rejects conflicting
payloads or draft versions for an existing key, and never stores raw speech/transcripts
in logs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import weakref
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.core.mongo import get_mongo_database

logger = logging.getLogger("voice2fix.voice.operations")

COLLECTION_NAME = "voice_operations"
_index_lock = threading.Lock()
_indexed_db_refs: dict[int, Any] = {}


class OperationConflictError(Exception):
    """Raised when an existing operation_id is reused with conflicting payload or version."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _evict_db_marker(marker: int, dead_ref: Any) -> None:
    with _index_lock:
        if _indexed_db_refs.get(marker) is dead_ref:
            _indexed_db_refs.pop(marker, None)


def _resolve_db(db: Any | None) -> Any:
    target = db if db is not None else get_mongo_database()
    if target is None:
        raise RuntimeError("MongoDB is unavailable for durable voice operations.")
    db_marker = id(target)
    with _index_lock:
        existing_ref = _indexed_db_refs.get(db_marker)
        if existing_ref is not None and existing_ref() is target:
            return target
        try:
            target[COLLECTION_NAME].create_index(
                [("user_id", ASCENDING), ("operation_id", ASCENDING)],
                name="uq_voice_ops_user_operation",
                unique=True,
            )
            target[COLLECTION_NAME].create_index(
                [("user_id", ASCENDING), ("voice_session_id", ASCENDING)],
                name="ix_voice_ops_user_session",
            )
        except (DuplicateKeyError, OperationFailure) as exc:
            raise RuntimeError("Cannot guarantee unique voice operations.") from exc
        try:
            _indexed_db_refs[db_marker] = weakref.ref(
                target, lambda dead, m=db_marker: _evict_db_marker(m, dead)
            )
        except TypeError:
            # Non-weak-referenceable mock object; re-check idempotently on next call.
            pass
    return target


def _payload_fingerprint(payload: dict[str, Any] | None) -> str:
    canonical = json.dumps(
        payload or {},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _sanitize_doc(doc: dict[str, Any]) -> dict[str, Any]:
    created_at = doc.get("created_at")
    updated_at = doc.get("updated_at")
    return {
        "user_id": doc.get("user_id"),
        "operation_id": doc.get("operation_id"),
        "voice_session_id": doc.get("voice_session_id"),
        "operation_type": doc.get("operation_type"),
        "status": doc.get("status"),
        "payload_hash": doc.get("payload_hash"),
        "draft_version": doc.get("draft_version"),
        "result": doc.get("result"),
        "error_code": doc.get("error_code"),
        "error_detail": doc.get("error_detail"),
        "created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
        "updated_at": updated_at.isoformat() if isinstance(updated_at, datetime) else updated_at,
    }


def _validate_keys(user_id: str, operation_id: str) -> tuple[str, str]:
    uid = (user_id or "").strip()
    oid = (operation_id or "").strip()
    if not uid:
        raise ValueError("user_id is required.")
    if not oid or len(oid) > 128:
        raise ValueError("operation_id must be between 1 and 128 characters.")
    return uid, oid


def reserve_operation(
    user_id: str,
    operation_id: str,
    *,
    voice_session_id: str | None = None,
    operation_type: str = "generic",
    payload: dict[str, Any] | None = None,
    draft_version: int | None = None,
    db: Any | None = None,
) -> dict[str, Any]:
    """Atomically reserve (user_id, operation_id) or return existing matching record.

    Raises OperationConflictError if payload fingerprint, draft_version, or session differs.
    """
    uid, oid = _validate_keys(user_id, operation_id)
    vsid = (voice_session_id or "").strip() or None
    op_type = (operation_type or "generic").strip()[:64]
    payload_hash = _payload_fingerprint(payload)
    now = _utc_now()
    coll = _resolve_db(db)[COLLECTION_NAME]

    doc = {
        "user_id": uid,
        "operation_id": oid,
        "voice_session_id": vsid,
        "operation_type": op_type,
        "status": "PENDING",
        "payload_hash": payload_hash,
        "draft_version": draft_version,
        "result": None,
        "error_code": None,
        "error_detail": None,
        "created_at": now,
        "updated_at": now,
    }

    try:
        coll.insert_one(doc)
        return {
            "state": "PENDING",
            "is_duplicate": False,
            "already_committed": False,
            "result": None,
            "operation": _sanitize_doc(doc),
        }
    except DuplicateKeyError:
        existing = coll.find_one({"user_id": uid, "operation_id": oid})
        if existing is None:
            raise
        if existing.get("payload_hash") != payload_hash:
            raise OperationConflictError("operation_id already exists with a different payload.")
        if existing.get("draft_version") != draft_version:
            raise OperationConflictError("operation_id already exists with a different draft_version.")
        if op_type != "generic" and existing.get("operation_type") != op_type:
            raise OperationConflictError("operation_id belongs to a different action.")
        if existing.get("voice_session_id") != vsid:
            raise OperationConflictError("operation_id belongs to a different voice session.")
        status_val = str(existing.get("status") or "PENDING")
        return {
            "state": status_val,
            "is_duplicate": True,
            "already_committed": status_val == "COMMITTED",
            "result": existing.get("result"),
            "operation": _sanitize_doc(existing),
        }


def mark_committed(
    user_id: str,
    operation_id: str,
    *,
    result: dict[str, Any] | None = None,
    db: Any | None = None,
) -> dict[str, Any]:
    """Mark a reserved operation as COMMITTED idempotently with its durable result."""
    uid, oid = _validate_keys(user_id, operation_id)
    coll = _resolve_db(db)[COLLECTION_NAME]
    existing = coll.find_one({"user_id": uid, "operation_id": oid})
    if existing is None:
        raise LookupError(f"Operation '{oid}' not found for user.")
    if existing.get("status") == "COMMITTED":
        return _sanitize_doc(existing)

    now = _utc_now()
    coll.update_one(
        {"user_id": uid, "operation_id": oid, "status": {"$ne": "COMMITTED"}},
        {
            "$set": {
                "status": "COMMITTED",
                "result": result,
                "error_code": None,
                "error_detail": None,
                "updated_at": now,
            }
        },
    )
    updated = coll.find_one({"user_id": uid, "operation_id": oid})
    assert updated is not None
    return _sanitize_doc(updated)


def mark_failed(
    user_id: str,
    operation_id: str,
    *,
    error_code: str,
    error_detail: str | None = None,
    db: Any | None = None,
) -> dict[str, Any]:
    """Mark a non-committed operation as FAILED without overwriting COMMITTED results."""
    uid, oid = _validate_keys(user_id, operation_id)
    coll = _resolve_db(db)[COLLECTION_NAME]
    existing = coll.find_one({"user_id": uid, "operation_id": oid})
    if existing is None:
        raise LookupError(f"Operation '{oid}' not found for user.")
    if existing.get("status") == "COMMITTED":
        return _sanitize_doc(existing)

    now = _utc_now()
    safe_code = (error_code or "operation_failed").strip()[:64]
    safe_detail = (error_detail or "").strip()[:240] or None
    coll.update_one(
        {"user_id": uid, "operation_id": oid, "status": {"$ne": "COMMITTED"}},
        {
            "$set": {
                "status": "FAILED",
                "error_code": safe_code,
                "error_detail": safe_detail,
                "updated_at": now,
            }
        },
    )
    updated = coll.find_one({"user_id": uid, "operation_id": oid})
    assert updated is not None
    return _sanitize_doc(updated)


def get_operation_status(
    user_id: str,
    operation_id: str,
    *,
    voice_session_id: str | None = None,
    db: Any | None = None,
) -> dict[str, Any] | None:
    """Return operation status strictly scoped to user_id (and optional voice_session_id)."""
    uid, oid = _validate_keys(user_id, operation_id)
    coll = _resolve_db(db)[COLLECTION_NAME]
    query: dict[str, Any] = {"user_id": uid, "operation_id": oid}
    doc = coll.find_one(query)
    if doc is None:
        return None
    if voice_session_id is not None and doc.get("voice_session_id") != voice_session_id.strip():
        return None
    return _sanitize_doc(doc)


def reset_operations_index_cache_for_tests() -> None:
    """Clear cached DB index markers between isolated test runs."""
    with _index_lock:
        _indexed_db_refs.clear()
