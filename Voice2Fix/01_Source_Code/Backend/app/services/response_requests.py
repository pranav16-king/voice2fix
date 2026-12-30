"""Extension 04: who owes an answer, by when, and what happens when none arrives.

Delivery of a notification, an acknowledgement and an actual response are recorded as three
different things. Nothing here ever changes a grievance's status.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.db.models import Ticket, TicketTimeline, User

AWAITING, ACKNOWLEDGED, SUBMITTED, OVERDUE, ESCALATED, CLOSED = (
    "AWAITING_RESPONSE", "ACKNOWLEDGED", "RESPONSE_SUBMITTED", "OVERDUE", "ESCALATED", "CLOSED")
OPEN = {AWAITING, ACKNOWLEDGED, OVERDUE, ESCALATED}
ASSIGNMENT, FIELD_VERIFICATION, MORE_EVIDENCE, REINSPECTION, SENIOR_QUERY, ESCALATION = (
    "ASSIGNMENT", "FIELD_VERIFICATION", "MORE_EVIDENCE", "REINSPECTION", "SENIOR_QUERY", "ESCALATION")
EVIDENCE_KINDS = {FIELD_VERIFICATION, MORE_EVIDENCE, REINSPECTION}
_UNTOUCHED = {"RECEIVED", "ASSIGNED", "IN_REVIEW", "HUMAN_REVIEW", "REOPENED", "PENDING"}


class RequestError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _requests():
    return get_mongo_database()["response_requests"]


def record(db: Session, ticket: Ticket, kind: str, actor: User | None, message: str, **details: Any) -> str:
    """One entry in the grievance timeline and the audit log."""
    event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
    db.add(TicketTimeline(
        event_id=event_id, ticket_id=ticket.ticket_id, incident_id=ticket.incident_id, event_type=kind,
        actor="HUMAN" if actor else "SYSTEM", actor_id=actor.user_id if actor else "system",
        actor_role=actor.role if actor else "system", reasoning=message, details_json=details, trace_id=ticket.trace_id))
    log_human_audit(db, actor="HUMAN" if actor else "SYSTEM", actor_id=actor.user_id if actor else "system",
                    action=kind, reasoning=message, ticket_id=ticket.ticket_id, trace_id=ticket.trace_id)
    return event_id


def notify(db: Session, ticket: Ticket, user: User | None, *, key: str, message: str) -> str:
    """Returns the real delivery status from the existing notification service."""
    from app.services.escalation import _notify_owner

    result = _notify_owner(db, ticket, user, event_key=key, message=message, simulated=False,
                           subject=f"Grievance {ticket.ticket_id}: field verification", event_type="ticket.verification")
    return f"in-app {result['in_app']}, email {result['email']}"


def senior_for(db: Session, department_id: str) -> User | None:
    from app.services.tasks import _senior

    return _senior(db, department_id)


def create(db: Session, ticket: Ticket, *, kind: str, assignee: User | None, actor: User | None, note: str,
           evidence_id: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or now_utc()
    existing = _requests().find_one({"ticket_id": ticket.ticket_id, "kind": kind, "status": {"$in": list(OPEN)},
                                     "assignee_id": assignee.user_id if assignee else None, "evidence_id": evidence_id})
    if existing:
        return existing
    hours = get_settings().evidence_response_hours
    request_id = f"REQ-{uuid.uuid4().hex[:10].upper()}"
    message = f"{kind.replace('_', ' ').title()} for {ticket.ticket_id}: {note}"
    delivery = notify(db, ticket, assignee, key=request_id, message=message)
    doc = {
        "_id": request_id, "request_id": request_id, "ticket_id": ticket.ticket_id, "evidence_id": evidence_id,
        "kind": kind, "note": note, "department_id": ticket.department_id,
        "assignee_id": assignee.user_id if assignee else None,
        "assignee_name": assignee.full_name if assignee else "No officer named",
        "created_by": actor.user_id if actor else "system", "created_at": now.isoformat(),
        "deadline": (now + timedelta(hours=hours)).isoformat(), "status": AWAITING, "reminder_count": 0,
        "next_reminder_at": None, "escalated": False, "escalated_to": None, "notification_status": delivery,
        "history": [{"at": now.isoformat(), "event": "CREATED", "by": actor.user_id if actor else "system",
                     "detail": f"Notification: {delivery}"}],
    }
    _requests().insert_one(doc)
    record(db, ticket, "RESPONSE_REQUESTED", actor, message, request_id=request_id)
    return doc


def get(request_id: str) -> dict[str, Any]:
    doc = _requests().find_one({"_id": request_id})
    if not doc:
        raise RequestError("Request not found.", 404)
    return doc


def listing(**query: Any) -> list[dict[str, Any]]:
    return sorted(_requests().find(query), key=lambda d: d["created_at"], reverse=True)


def _move(doc: dict[str, Any], status: str, event: str, by: str, detail: str, now: datetime, **changes: Any) -> None:
    doc.update(status=status, **changes)
    doc["history"].append({"at": now.isoformat(), "event": event, "by": by, "detail": detail})
    _requests().replace_one({"_id": doc["_id"]}, doc)


def acknowledge(db: Session, ticket: Ticket, doc: dict[str, Any], user: User) -> dict[str, Any]:
    if doc["status"] not in OPEN:
        raise RequestError("This request is already answered or closed.")
    keep = doc["status"] if doc["status"] in {OVERDUE, ESCALATED} else ACKNOWLEDGED
    _move(doc, keep, "ACKNOWLEDGED", user.user_id, "Officer acknowledged the request.", now_utc())
    record(db, ticket, "REQUEST_ACKNOWLEDGED", user, f"{doc['request_id']} acknowledged.")
    return doc


def respond(db: Session, ticket: Ticket, doc: dict[str, Any], user: User, note: str,
            now: datetime | None = None) -> dict[str, Any]:
    if doc["status"] not in OPEN:
        raise RequestError("This request is already answered or closed.")
    now = now or now_utc()
    late = doc["status"] in {OVERDUE, ESCALATED} or now.isoformat() > doc["deadline"]
    _move(doc, SUBMITTED, "RESPONSE_SUBMITTED", user.user_id, note + (" (late)" if late else ""), now,
          responded_at=now.isoformat(), late=late)
    record(db, ticket, "REQUEST_ANSWERED", user, f"{doc['request_id']} answered{' late' if late else ''}: {note}")
    return doc


def answer_evidence_requests(db: Session, ticket: Ticket, user: User, evidence_id: str) -> None:
    for doc in listing(ticket_id=ticket.ticket_id):
        if doc["kind"] in EVIDENCE_KINDS and doc["status"] in OPEN and doc["assignee_id"] in {None, user.user_id}:
            respond(db, ticket, doc, user, f"Evidence {evidence_id} submitted.")


def has_open_evidence_request(ticket_id: str) -> bool:
    return _requests().find_one(
        {"ticket_id": ticket_id, "kind": {"$in": list(EVIDENCE_KINDS)}, "status": {"$in": list(OPEN)}}) is not None


def process_due(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Mark overdue, remind at the configured interval, then escalate. Safe to repeat."""
    settings = get_settings()
    now = now or now_utc()
    counts = {"overdue": 0, "reminded": 0, "escalated": 0, "closed": 0}
    for doc in listing(status={"$in": [AWAITING, ACKNOWLEDGED, OVERDUE, ESCALATED]}):
        ticket = db.get(Ticket, doc["ticket_id"])
        if ticket is None:
            continue
        if doc["kind"] == ASSIGNMENT and ticket.status not in _UNTOUCHED:
            _move(doc, CLOSED, "CLOSED", "system", f"Officer acted; grievance is now {ticket.status}.", now)
            counts["closed"] += 1
            continue
        if now.isoformat() <= doc["deadline"] or doc["status"] == ESCALATED:
            continue
        assignee = db.get(User, doc["assignee_id"]) if doc["assignee_id"] else None
        rid = doc["request_id"]
        if doc["status"] != OVERDUE:
            _move(doc, OVERDUE, "OVERDUE", "system", "Response deadline passed.", now, next_reminder_at=now.isoformat())
            record(db, ticket, "RESPONSE_OVERDUE", None, f"{rid} is overdue.", request_id=rid)
            counts["overdue"] += 1
        if now.isoformat() < (doc["next_reminder_at"] or ""):
            continue
        if doc["reminder_count"] < settings.evidence_max_reminders:
            count = doc["reminder_count"] + 1
            delivery = notify(db, ticket, assignee, key=f"{rid}-R{count}",
                              message=f"Reminder {count}: response overdue for {ticket.ticket_id}. {doc['note']}")
            _move(doc, OVERDUE, "REMINDER", "system", f"Reminder {count}. Notification: {delivery}", now,
                  reminder_count=count,
                  next_reminder_at=(now + timedelta(hours=settings.evidence_reminder_hours)).isoformat())
            counts["reminded"] += 1
        else:
            senior = senior_for(db, ticket.department_id)
            delivery = notify(db, ticket, senior, key=f"{rid}-ESC",
                              message=f"No response to {rid} on {ticket.ticket_id} from {doc['assignee_name']}.")
            name = senior.full_name if senior else "No senior officer account"
            _move(doc, ESCALATED, "ESCALATED", "system", f"Escalated to {name}. Notification: {delivery}", now,
                  escalated=True, escalated_to=senior.user_id if senior else None)
            record(db, ticket, "RESPONSE_ESCALATED", None, f"{rid} escalated to {name}.", request_id=rid)
            counts["escalated"] += 1
    db.commit()
    return counts
