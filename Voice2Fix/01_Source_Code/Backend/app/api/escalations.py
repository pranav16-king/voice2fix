"""Extension 07 endpoints: escalation history, processing, human decisions and the demo clock."""

from __future__ import annotations

from datetime import timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, get_current_user, require_admin, require_department_or_staff, require_sensitive_access
from app.db.models import Attachment, Ticket, User
from app.services import escalation
from app.services.tasks import has_incomplete_tasks

router = APIRouter(prefix="/api", tags=["escalations"])


class HumanDecisionRequest(BaseModel):
    decision: Literal["EXTEND", "RESOLVE"]
    note: str = Field(min_length=5, max_length=2000)
    extend_hours: int = Field(default=24, ge=1, le=720)


def _ticket_for(db: Session, ticket_id: str, user: User) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized.")
    if user.role == "department" and (not user.department_id or ticket.department_id != user.department_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This case belongs to another department.")
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role != "citizen" and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Restricted case.")
    return ticket


@router.get("/grievances/{ticket_id}/escalations")
def escalation_history(
    ticket_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    ticket = _ticket_for(db, ticket_id, user)
    data = escalation.summary(ticket, db)
    settings = get_settings()
    data["demo_enabled"] = (
        user.role == "admin" and settings.escalation_demo_enabled and settings.app_env.strip().lower() != "production"
    )
    attachments = db.query(Attachment).filter(Attachment.ticket_id == ticket_id).all()
    data["evidence"] = [
        {"att_id": a.att_id, "url": a.file_uri, "uploaded_at": a.created_at.isoformat() if a.created_at else None}
        for a in attachments
        if a.uploaded_by == ticket.user_id
    ]
    if user.role == "citizen":
        # Citizens see the level that owns their case, not staff names or internal delivery status.
        hidden = {"previous_owner", "new_owner", "notification", "decided_by", "disputed_by"}
        data["owner"] = data["level_name"]
        data["original"] = None
        data["events"] = [
            {k: v for k, v in e.items() if k not in hidden and (k != "reason" or e.get("event_type") == "CITIZEN_DISPUTED")}
            for e in data["events"]
        ]
    return data


@router.get("/escalations/human-intervention")
def human_intervention_queue(
    user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)
) -> dict[str, Any]:
    items = []
    for ticket in escalation.tickets_needing_human(db):
        if user.role == "department" and (not user.department_id or ticket.department_id != user.department_id):
            continue
        if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
            continue
        items.append(
            {
                "ticket_id": ticket.ticket_id,
                "category": ticket.category,
                "department": ticket.department,
                "deadline": (
                    ticket.sla_deadline.replace(tzinfo=ticket.sla_deadline.tzinfo or timezone.utc).isoformat()
                    if ticket.sla_deadline is not None
                    else None
                ),
            }
        )
    return {"items": items, "total": len(items)}


@router.post("/escalations/process")
def process_escalations(
    _user: User = Depends(require_sensitive_access), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Run the same overdue check as the background worker, on the real clock."""
    return escalation.process_overdue(db)


@router.post("/grievances/{ticket_id}/human-decision")
def human_decision(
    ticket_id: str,
    body: HumanDecisionRequest,
    user: User = Depends(require_sensitive_access),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = _ticket_for(db, ticket_id, user)
    if body.decision == "RESOLVE" and has_incomplete_tasks(ticket_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish or remove the open departmental tasks first.")
    try:
        escalation.record_human_decision(
            db, ticket, user=user, decision=body.decision, note=body.note, extend_hours=body.extend_hours
        )
    except escalation.EscalationError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    if body.decision == "RESOLVE":
        from app.agents.action import execute_tool

        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket_id, "status": "RESOLVED_PENDING_CITIZEN", "resolution_text": body.note},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=body.note,
        )
    db.commit()
    return escalation.summary(ticket, db)


@router.post("/escalations/demo/{ticket_id}/miss-deadline")
def demo_miss_deadline(
    ticket_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Simulated clock: act as if this one ticket's deadline has just passed.

    Disabled unless ESCALATION_DEMO_ENABLED=true and never available in production.
    """
    settings = get_settings()
    if not settings.escalation_demo_enabled or settings.app_env.strip().lower() == "production":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The demo clock is not enabled.")
    ticket = _ticket_for(db, ticket_id, user)
    if ticket.sla_deadline is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This case does not have an SLA deadline set yet.",
        )
    deadline = ticket.sla_deadline.replace(tzinfo=ticket.sla_deadline.tzinfo or timezone.utc)
    event = escalation.process_missed_deadline(db, ticket, now=deadline + timedelta(minutes=1), simulated=True)
    if event is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Nothing to escalate: the case is resolved, paused or already waiting for a human.",
        )
    return escalation.summary(ticket, db)
