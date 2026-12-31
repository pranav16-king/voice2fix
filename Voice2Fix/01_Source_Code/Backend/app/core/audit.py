"""Mandatory append-only audit logger enforcing HackFusion AI_SYSTEM / HUMAN / CITIZEN contract."""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.mongo_orm import Session, desc
from app.core.redact import redact_text
from app.db.models import AuditLog

ActorType = Literal["AI_SYSTEM", "HUMAN", "CITIZEN", "DEPARTMENT", "SYSTEM"]


class AuditEntrySchema(BaseModel):
    """Strict schema matching HackFusion B03 audit log specification."""

    actor: ActorType
    actor_id: str | None = None
    agent: str | None = None
    model: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    reasoning: str = Field(min_length=1)
    action: str = Field(min_length=1)
    ticket_id: str | None = None
    incident_id: str | None = None
    rule_applied: str | None = None
    tool: str | None = None
    input_hash: str | None = None
    output_ref: str | None = None
    trace_id: str | None = None

    @model_validator(mode="after")
    def validate_ai_system_fields(self) -> "AuditEntrySchema":
        if self.actor == "AI_SYSTEM":
            if not self.model or not self.model.strip():
                raise ValueError("AI_SYSTEM audit entries must include a non-empty 'model'.")
            if self.confidence is None or not (0.0 <= float(self.confidence) <= 1.0):
                raise ValueError("AI_SYSTEM audit entries must include numeric 'confidence' in [0, 1].")
            if self.timestamp is None:
                raise ValueError("AI_SYSTEM audit entries must include 'timestamp'.")
            if not self.reasoning or not self.reasoning.strip():
                raise ValueError("AI_SYSTEM audit entries must include non-empty 'reasoning'.")
        return self


def compute_input_hash(payload: Any) -> str:
    """Return sha256:<hex> digest for arbitrary payload."""
    if isinstance(payload, bytes):
        raw = payload
    elif isinstance(payload, str):
        raw = payload.encode("utf-8")
    else:
        raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _generate_audit_id() -> str:
    return f"AUD-{uuid.uuid4().hex[:12].upper()}"


_audit_chain_lock = threading.RLock()


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Verify stored entry hashes and links; reports internal chain breaks without mutating records."""
    rows = db.query(AuditLog).all()
    if not rows:
        return {"status": "EMPTY", "valid": True, "checked_count": 0, "first_invalid_audit_id": None}

    by_hash: dict[str, AuditLog] = {}
    by_prev_hash: dict[str, list[AuditLog]] = {}
    genesis: list[AuditLog] = []
    for row in rows:
        if not row.entry_hash or not row.prev_hash:
            return {
                "status": "INVALID", "valid": False, "checked_count": 0,
                "first_invalid_audit_id": row.audit_id, "reason": "missing_hash_fields",
            }
        if row.entry_hash in by_hash:
            return {
                "status": "INVALID", "valid": False, "checked_count": 0,
                "first_invalid_audit_id": row.audit_id, "reason": "duplicate_entry_hash",
            }
        by_hash[row.entry_hash] = row
        by_prev_hash.setdefault(row.prev_hash, []).append(row)
        if row.prev_hash == "GENESIS":
            genesis.append(row)
    if len(genesis) != 1:
        return {
            "status": "INVALID", "valid": False, "checked_count": 0,
            "first_invalid_audit_id": genesis[1].audit_id if len(genesis) > 1 else rows[0].audit_id,
            "reason": "expected_one_genesis_entry",
        }

    current = genesis[0]
    seen: set[str] = set()
    checked = 0
    while current is not None:
        if current.audit_id in seen:
            return {
                "status": "INVALID", "valid": False, "checked_count": checked,
                "first_invalid_audit_id": current.audit_id, "reason": "cycle_detected",
            }
        seen.add(current.audit_id)
        timestamp = current.timestamp
        if timestamp is None:
            return {
                "status": "INVALID", "valid": False, "checked_count": checked,
                "first_invalid_audit_id": current.audit_id, "reason": "missing_timestamp",
            }
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        else:
            timestamp = timestamp.astimezone(timezone.utc)
        canonical = json.dumps(
            {
                "audit_id": current.audit_id,
                "actor": current.actor,
                "actor_id": current.actor_id,
                "agent": current.agent,
                "model": current.model,
                "confidence": current.confidence,
                "timestamp": timestamp.isoformat(),
                "reasoning": current.reasoning,
                "action": current.action,
                "ticket_id": current.ticket_id,
                "incident_id": current.incident_id,
                "rule_applied": current.rule_applied,
                "tool": current.tool,
                "input_hash": current.input_hash,
                "output_ref": current.output_ref,
                "trace_id": current.trace_id,
                "prev_hash": current.prev_hash,
            },
            sort_keys=True,
        )
        actual_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if actual_hash != current.entry_hash:
            return {
                "status": "INVALID", "valid": False, "checked_count": checked,
                "first_invalid_audit_id": current.audit_id, "reason": "entry_hash_mismatch",
            }
        checked += 1
        children = by_prev_hash.get(current.entry_hash, [])
        if len(children) > 1:
            return {
                "status": "INVALID", "valid": False, "checked_count": checked,
                "first_invalid_audit_id": children[1].audit_id, "reason": "chain_branch_detected",
            }
        current = children[0] if children else None

    if checked != len(rows):
        disconnected = next(row for row in rows if row.audit_id not in seen)
        return {
            "status": "INVALID", "valid": False, "checked_count": checked,
            "first_invalid_audit_id": disconnected.audit_id, "reason": "disconnected_chain_entry",
        }
    return {"status": "VALID", "valid": True, "checked_count": checked, "first_invalid_audit_id": None}


def record_audit(
    db: Session,
    entry: AuditEntrySchema | dict[str, Any],
    *,
    commit: bool = False,
) -> AuditLog:
    """Validate and append an immutable audit log entry with serialized hash chaining."""
    validated = entry if isinstance(entry, AuditEntrySchema) else AuditEntrySchema(**entry)

    scrubbed_reasoning, _ = redact_text(validated.reasoning)
    audit_id = _generate_audit_id()
    ts = validated.timestamp
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    # BSON stores millisecond precision; normalize before hashing so Atlas/mongomock round-trips match.
    ts = ts.replace(microsecond=(ts.microsecond // 1000) * 1000)

    with _audit_chain_lock:
        latest = db.query(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).first()
        prev_hash = latest.entry_hash if latest and latest.entry_hash else "GENESIS"
        created_ts = datetime.now(timezone.utc)
        created_ts = created_ts.replace(microsecond=(created_ts.microsecond // 1000) * 1000)
        if latest is not None and latest.created_at is not None:
            latest_created = latest.created_at
            if latest_created.tzinfo is None:
                latest_created = latest_created.replace(tzinfo=timezone.utc)
            else:
                latest_created = latest_created.astimezone(timezone.utc)
            latest_created = latest_created.replace(microsecond=(latest_created.microsecond // 1000) * 1000)
            # Prevent same-millisecond random audit_id ties from forking the hash chain.
            if created_ts <= latest_created:
                created_ts = latest_created + timedelta(milliseconds=1)

        canonical = json.dumps(
            {
                "audit_id": audit_id,
                "actor": validated.actor,
                "actor_id": validated.actor_id,
                "agent": validated.agent,
                "model": validated.model,
                "confidence": validated.confidence,
                "timestamp": ts.isoformat(),
                "reasoning": scrubbed_reasoning,
                "action": validated.action,
                "ticket_id": validated.ticket_id,
                "incident_id": validated.incident_id,
                "rule_applied": validated.rule_applied,
                "tool": validated.tool,
                "input_hash": validated.input_hash,
                "output_ref": validated.output_ref,
                "trace_id": validated.trace_id,
                "prev_hash": prev_hash,
            },
            sort_keys=True,
        )
        entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

        row = AuditLog(
            audit_id=audit_id,
            actor=validated.actor,
            actor_id=validated.actor_id,
            agent=validated.agent,
            model=validated.model,
            confidence=validated.confidence,
            timestamp=ts,
            reasoning=scrubbed_reasoning,
            action=validated.action,
            ticket_id=validated.ticket_id,
            incident_id=validated.incident_id,
            rule_applied=validated.rule_applied,
            tool=validated.tool,
            input_hash=validated.input_hash,
            output_ref=validated.output_ref,
            trace_id=validated.trace_id,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=created_ts,
        )
        db.add(row)
        if commit:
            db.commit()
            db.refresh(row)
        else:
            db.flush()
    return row


def log_ai_audit(
    db: Session,
    *,
    agent: str,
    model: str,
    confidence: float,
    reasoning: str,
    action: str,
    actor_id: str | None = None,
    ticket_id: str | None = None,
    incident_id: str | None = None,
    rule_applied: str | None = None,
    tool: str | None = None,
    input_hash: str | None = None,
    output_ref: str | None = None,
    trace_id: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Convenience helper guaranteeing valid AI_SYSTEM audit entries."""
    return record_audit(
        db,
        AuditEntrySchema(
            actor="AI_SYSTEM",
            actor_id=actor_id or f"agent:{agent}",
            agent=agent,
            model=model,
            confidence=confidence,
            reasoning=reasoning,
            action=action,
            ticket_id=ticket_id,
            incident_id=incident_id,
            rule_applied=rule_applied,
            tool=tool,
            input_hash=input_hash,
            output_ref=output_ref,
            trace_id=trace_id,
        ),
        commit=commit,
    )


def log_human_audit(
    db: Session,
    *,
    actor_id: str,
    action: str,
    reasoning: str,
    actor: Literal["HUMAN", "CITIZEN", "DEPARTMENT", "SYSTEM"] = "HUMAN",
    ticket_id: str | None = None,
    incident_id: str | None = None,
    rule_applied: str | None = None,
    tool: str | None = None,
    input_hash: str | None = None,
    output_ref: str | None = None,
    trace_id: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Convenience helper for HUMAN, CITIZEN, DEPARTMENT, and SYSTEM audit events."""
    return record_audit(
        db,
        AuditEntrySchema(
            actor=actor,
            actor_id=actor_id,
            reasoning=reasoning,
            action=action,
            ticket_id=ticket_id,
            incident_id=incident_id,
            rule_applied=rule_applied,
            tool=tool,
            input_hash=input_hash,
            output_ref=output_ref,
            trace_id=trace_id,
        ),
        commit=commit,
    )
