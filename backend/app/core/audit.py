"""Mandatory append-only audit logger enforcing HackFusion AI_SYSTEM / HUMAN / CITIZEN contract."""

from __future__ import annotations

import hashlib
import json
import random
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import desc, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.database import is_sqlite_lock_error, mirror_to_mongo_async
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

    started_fresh = commit and not db.in_transaction()
    max_attempts = 8 if started_fresh else 1
    row: AuditLog | None = None
    for attempt in range(max_attempts):
        if started_fresh:
            try:
                db.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                pass
        latest = db.query(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).first()
        prev_hash = latest.entry_hash if latest and latest.entry_hash else "GENESIS"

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
        )
        db.add(row)
        try:
            if commit:
                db.commit()
                db.refresh(row)
            else:
                db.flush()
            break
        except OperationalError as exc:
            if not started_fresh or not is_sqlite_lock_error(exc) or attempt >= max_attempts - 1:
                raise
            db.rollback()
            time.sleep(0.05 * (attempt + 1) + random.uniform(0.0, 0.05))

    assert row is not None
    mirror_to_mongo_async(
        "audit_log",
        row.audit_id,
        {
            "audit_id": row.audit_id,
            "actor": row.actor,
            "actor_id": row.actor_id,
            "agent": row.agent,
            "model": row.model,
            "confidence": row.confidence,
            "timestamp": row.timestamp.isoformat(),
            "reasoning": row.reasoning,
            "action": row.action,
            "ticket_id": row.ticket_id,
            "incident_id": row.incident_id,
            "rule_applied": row.rule_applied,
            "tool": row.tool,
            "input_hash": row.input_hash,
            "output_ref": row.output_ref,
            "trace_id": row.trace_id,
            "prev_hash": row.prev_hash,
            "entry_hash": row.entry_hash,
        },
    )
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
