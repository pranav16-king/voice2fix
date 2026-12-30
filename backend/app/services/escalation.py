"""Extension 07: reopening and SLA escalation.

Ladder: Duty Officer (1) -> Supervisor (2) -> Senior Officer (3) -> human intervention.

``escalation_events`` is the append-only history. Its ``_id`` is the trigger key, so MongoDB
itself guarantees that one trigger escalates at most once, even across concurrent workers.
``escalation_state`` holds the current position per ticket and the original values.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.emailer import send_email
from app.core.mongo import get_mongo_database_required
from app.core.mongo_orm import Session
from app.db.models import Department, DepartmentHierarchyPolicy, Notification, Ticket, TicketTimeline, User

logger = logging.getLogger(__name__)

LEVEL_NAMES = {1: "Duty Officer", 2: "Supervisor", 3: "Senior Officer"}
TOP_LEVEL = 3
RESOLVED_STATUSES = frozenset({"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED"})
# Tickets in these states are not waiting on an officer, so no deadline can be "missed".
_NOT_ESCALATABLE = RESOLVED_STATUSES | {"REJECTED", "CANCELLED", "PENDING_CITIZEN"}


class EscalationError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    value = _utc(value)
    return value.isoformat() if value else None


def _events() -> Any:
    return get_mongo_database_required()["escalation_events"]


def _states() -> Any:
    return get_mongo_database_required()["escalation_state"]


def _level_window(level: int) -> timedelta:
    settings = get_settings()
    hours = {
        1: settings.escalation_duty_hours,
        2: settings.escalation_supervisor_hours,
        3: settings.escalation_senior_hours,
    }[level]
    return timedelta(hours=hours)


def _department_levels(db: Session, department_id: str) -> list[dict[str, Any]] | None:
    policy = db.query(DepartmentHierarchyPolicy).filter(
        DepartmentHierarchyPolicy.department_id == department_id,
        DepartmentHierarchyPolicy.active == True,  # noqa: E712
    ).order_by(DepartmentHierarchyPolicy.version.desc()).first()
    levels = policy.levels_json if policy is not None else None
    return [row for row in levels if isinstance(row, dict)] if isinstance(levels, list) and levels else None


def level_count(db: Session, department_id: str) -> int:
    """Number of configured escalation steps; legacy departments retain the three-step ladder."""
    return len(_department_levels(db, department_id) or []) or TOP_LEVEL


def level_name(db: Session, department_id: str, level: int) -> str:
    levels = _department_levels(db, department_id)
    if levels and 1 <= level <= len(levels):
        return str(levels[level - 1].get("label") or f"Level {level}")
    return LEVEL_NAMES.get(level, f"Level {level}")


def configured_level_window(db: Session, department_id: str, level: int) -> timedelta:
    levels = _department_levels(db, department_id)
    if levels and 1 <= level <= len(levels):
        try:
            return timedelta(hours=max(1, min(720, int(levels[level - 1].get("response_hours") or 24))))
        except (TypeError, ValueError):
            return timedelta(hours=24)
    return _level_window(min(max(level, 1), TOP_LEVEL))


def get_state(ticket_id: str) -> dict[str, Any] | None:
    return _states().find_one({"_id": ticket_id})


def _ensure_state(ticket: Ticket) -> dict[str, Any]:
    """Create the state on first use, preserving the values as they are right now."""
    _states().update_one(
        {"_id": ticket.ticket_id},
        {
            "$setOnInsert": {
                "level": 1,
                "needs_human": False,
                "owner_user_id": None,
                "owner_label": ticket.assignee_id or f"{ticket.department} - Duty Officer",
                "original": {
                    "ticket_id": ticket.ticket_id,
                    "submitted_at": _iso(ticket.created_at),
                    "department": ticket.department,
                    "assignee": ticket.assignee_id,
                    "sla_deadline": _iso(ticket.sla_deadline),
                },
            }
        },
        upsert=True,
    )
    return _states().find_one({"_id": ticket.ticket_id})


def _find_owner(db: Session, ticket: Ticket, level: int) -> User | None:
    """Pick the user responsible for a level; prefer one from the ticket's department."""
    configured = _department_levels(db, str(ticket.department_id or ""))
    if configured:
        if not 1 <= level <= len(configured):
            return None
        stage = configured[level - 1]
        role = str(stage.get("role") or "department").strip().lower()
        user_ids = [str(value) for value in stage.get("user_ids") or [] if str(value).strip()]
        if role in {"department", "officer"}:
            from app.services.routing import officer_recommendations

            available = officer_recommendations(
                db,
                str(ticket.department_id or ""),
                category_id=getattr(ticket, "category_id", None),
                location_id=getattr(ticket, "location_id", None),
            )
            eligible = {row["user_id"] for row in available["candidates"]}
            if user_ids:
                return next((db.get(User, user_id) for user_id in user_ids if user_id in eligible), None)
            recommended = available.get("recommended_officer_id")
            return db.get(User, recommended) if recommended else None
        if user_ids:
            return next((
                candidate for user_id in user_ids
                if (candidate := db.get(User, user_id)) is not None
                and candidate.is_active and candidate.role == role
            ), None)
        users = [candidate for candidate in db.query(User).filter(User.role == role).all() if candidate.is_active]
        users.sort(key=lambda candidate: (candidate.department_id != ticket.department_id, candidate.user_id))
        return users[0] if users else None
    if level == 2:
        department = db.get(Department, ticket.department_id)
        if department is not None and department.supervisor_id:
            named = db.get(User, department.supervisor_id)
            if named is not None and named.is_active:
                return named
    for role in {1: ("department", "officer"), 2: ("supervisor",), 3: ("admin",)}[level]:
        users = [u for u in db.query(User).filter(User.role == role).all() if u.is_active]
        users.sort(key=lambda u: (u.department_id != ticket.department_id, u.user_id))
        # A department login only ever owns cases of its own department.
        if role == "department":
            users = [u for u in users if u.department_id == ticket.department_id]
        if users:
            return users[0]
    return None


def _notify_owner(
    db: Session, ticket: Ticket, owner: User | None, *, event_key: str, message: str, simulated: bool,
    subject: str | None = None, event_type: str = "ticket.escalated",
) -> dict[str, str]:
    """Notify the new owner. "SENT" is only reported when the provider confirms it."""
    if owner is None:
        return {"in_app": "UNAVAILABLE", "email": "UNAVAILABLE"}
    subject = subject or f"Escalated grievance {ticket.ticket_id}"
    db.add(
        Notification(
            notification_id=f"NTF-{uuid.uuid4().hex[:12].upper()}",
            ticket_id=ticket.ticket_id,
            user_id=owner.user_id,
            channel="IN_APP",
            recipient=owner.user_id,
            subject=subject,
            body=message,
            status="SENT",
            restricted_redacted=bool(ticket.restricted),
        )
    )
    result = {"in_app": "SENT", "email": "UNAVAILABLE"}
    if simulated:
        result["email"] = "SKIPPED_DEMO"
    elif owner.email and get_settings().brevo_api_key:
        try:
            sent = send_email(
                db,
                to_email=owner.email,
                to_name=owner.full_name,
                subject=subject,
                html_body=f"<p>{escape(message)}</p>",
                text_body=message,
                event_type=event_type,
                ticket_id=ticket.ticket_id,
                user_id=owner.user_id,
                restricted_redacted=bool(ticket.restricted),
                idempotency_key=f"escalation-email-{event_key}",
                commit=False,
            )
            result["email"] = "SENT" if sent.get("status") == "SENT" else "FAILED"
        except Exception as exc:
            logger.warning("Escalation email failed (%s).", type(exc).__name__)
            result["email"] = "FAILED"
    return result


def _record(db: Session, ticket: Ticket, event: dict[str, Any], *, actor: str, actor_id: str) -> None:
    """Mirror an escalation event into the ticket timeline and the hash-chained audit log."""
    db.add(
        TicketTimeline(
            event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
            ticket_id=ticket.ticket_id,
            incident_id=ticket.incident_id,
            event_type=event["event_type"],
            status_from=ticket.status,
            status_to=ticket.status,
            actor=actor,
            actor_id=actor_id,
            reasoning=event["reason"],
            details_json={"escalation_event": event["_id"]},
            trace_id=ticket.trace_id,
        )
    )
    log_human_audit(
        db,
        actor=actor,
        actor_id=actor_id,
        action=event["event_type"],
        reasoning=event["reason"],
        ticket_id=ticket.ticket_id,
        trace_id=ticket.trace_id,
    )


def _escalate(
    db: Session,
    ticket: Ticket,
    *,
    key: str,
    trigger: str,
    reason: str,
    now: datetime,
    previous_deadline: datetime | None,
    actor: str,
    actor_id: str,
    simulated: bool = False,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Move one level up (or flag for a human). Returns None if this trigger was already handled."""
    state = _ensure_state(ticket)
    event: dict[str, Any] = {
        "_id": key,
        "ticket_id": ticket.ticket_id,
        "trigger": trigger,
        "reason": reason,
        "created_at": now.isoformat(),
        "recorded_at": _now().isoformat(),
        "simulated": simulated,
        "previous_deadline": _iso(previous_deadline),
        **(extra or {}),
    }
    try:
        _events().insert_one(event)
    except DuplicateKeyError:
        return None

    try:
        while True:
            level = int(state["level"])
            max_level = level_count(db, str(ticket.department_id or ""))
            exhausted = level >= max_level
            new_level = min(level + 1, max_level)
            owner = None if exhausted else _find_owner(db, ticket, new_level)
            owner_label = (
                state["owner_label"]
                if exhausted
                else f"{level_name(db, str(ticket.department_id or ''), new_level)}: {owner.full_name if owner else 'not yet appointed'}"
            )
            deadline = _utc(ticket.sla_deadline) if exhausted else now + configured_level_window(
                db, str(ticket.department_id or ""), new_level
            )
            # Compare-and-set: if another trigger moved the level meanwhile, re-read and retry.
            moved = _states().update_one(
                {"_id": ticket.ticket_id, "level": level, "needs_human": state["needs_human"]},
                {
                    "$set": {
                        "level": new_level,
                        "needs_human": exhausted,
                        "owner_label": owner_label,
                        "owner_user_id": state["owner_user_id"] if exhausted else (owner.user_id if owner else None),
                    }
                },
            )
            if moved.matched_count:
                break
            state = get_state(ticket.ticket_id)

        event.update(
            event_type="HUMAN_INTERVENTION_REQUIRED" if exhausted else "ESCALATED",
            from_level=level,
            to_level=new_level,
            previous_owner=state["owner_label"],
            new_owner=owner_label,
            new_deadline=_iso(deadline),
            needs_human=exhausted,
        )
        ticket.assignee_id = owner_label
        ticket.sla_deadline = deadline
        ticket.updated_at = _now()
        # With nobody appointed at the new level, a senior account is told so the case is not silent.
        notify_to = owner or _find_owner(db, ticket, level_count(db, str(ticket.department_id or "")))
        message = (
            f"Grievance {ticket.ticket_id}: {reason} Previous owner: {state['owner_label']}. "
            + (
                "The configured hierarchy is exhausted. A human decision is required."
                if exhausted
                else f"New deadline: {_iso(deadline)}."
            )
        )
        event["notification"] = _notify_owner(
            db, ticket, notify_to, event_key=key, message=message, simulated=simulated
        )
        _record(db, ticket, event, actor=actor, actor_id=actor_id)
        db.commit()
    except Exception:
        # Release the trigger so it can be processed again.
        db.rollback()
        _events().delete_one({"_id": key})
        _states().replace_one({"_id": ticket.ticket_id}, state)
        raise

    _events().replace_one({"_id": key}, event)
    return event


def process_missed_deadline(
    db: Session, ticket: Ticket, *, now: datetime | None = None, simulated: bool = False
) -> dict[str, Any] | None:
    now = now or _now()
    db.refresh(ticket)  # an officer may have resolved it since the scan loaded it
    deadline = _utc(ticket.sla_deadline)
    if ticket.status in _NOT_ESCALATABLE or ticket.sla_paused_at or deadline is None or deadline > now:
        return None
    state = get_state(ticket.ticket_id)
    if state and state["needs_human"]:
        return None
    level = int(state["level"]) if state else 1
    return _escalate(
        db,
        ticket,
        key=f"{ticket.ticket_id}:SLA:{deadline.isoformat(timespec='seconds')}",
        trigger="MISSED_SLA",
        reason=f"{level_name(db, str(ticket.department_id or ''), level)} missed the deadline of {deadline.isoformat(timespec='minutes')}.",
        now=now,
        previous_deadline=deadline,
        actor="SYSTEM",
        actor_id="escalation-monitor",
        simulated=simulated,
    )


def process_overdue(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    """Escalate every open ticket whose deadline has passed, one level per missed deadline."""
    now = now or _now()
    tickets = db.query(Ticket).filter(Ticket.status.notin_(tuple(_NOT_ESCALATABLE))).all()
    escalated: list[dict[str, Any]] = []
    failed: list[str] = []
    for ticket in tickets:
        try:
            event = process_missed_deadline(db, ticket, now=now)
        except Exception as exc:
            logger.warning("Escalation failed for %s (%s).", ticket.ticket_id, type(exc).__name__)
            failed.append(ticket.ticket_id)
            continue
        if event:
            escalated.append(event)
    return {"scanned": len(tickets), "escalated": len(escalated), "events": escalated, "failed": failed}


def dispute_trigger_key(ticket: Ticket) -> str:
    """One dispute per resolution cycle: reopen_count only grows once a dispute is applied."""
    return f"{ticket.ticket_id}:DISPUTE:{int(ticket.reopen_count or 0)}"


def claim_dispute(ticket: Ticket, *, user_id: str, reason: str) -> str:
    """Reserve the dispute before the ticket is touched, so concurrent requests cannot both reopen."""
    if ticket.status not in RESOLVED_STATUSES:
        raise EscalationError("Only a resolved grievance can be disputed.")
    _ensure_state(ticket)
    key = dispute_trigger_key(ticket)
    try:
        _events().insert_one(
            {
                "_id": f"{key}:CLAIM",
                "ticket_id": ticket.ticket_id,
                "event_type": "CITIZEN_DISPUTED",
                "trigger": "CITIZEN_DISPUTE",
                "reason": reason,
                "disputed_by": user_id,
                "created_at": _now().isoformat(),
                "resolved_at": _iso(ticket.resolved_at),
                "resolution_text": ticket.resolution_text,
                "previous_deadline": _iso(ticket.sla_deadline),
            }
        )
    except DuplicateKeyError as exc:
        raise EscalationError("This dispute has already been recorded.") from exc
    return key


def unfinished_dispute(ticket: Ticket) -> tuple[str, str] | None:
    """A dispute that reopened the ticket but never escalated, as (trigger key, recorded reason)."""
    if ticket.status != "REOPENED" or not ticket.reopen_count:
        return None
    key = f"{ticket.ticket_id}:DISPUTE:{int(ticket.reopen_count) - 1}"
    claim = _events().find_one({"_id": f"{key}:CLAIM"})
    if claim is None or _events().find_one({"_id": key}) is not None:
        return None
    return key, claim["reason"]


def release_dispute(key: str) -> None:
    _events().delete_one({"_id": f"{key}:CLAIM"})


def escalate_dispute(db: Session, ticket: Ticket, *, key: str, user_id: str, reason: str) -> dict[str, Any] | None:
    claim = _events().find_one({"_id": f"{key}:CLAIM"}) or {}
    previous = claim.get("previous_deadline")
    # A new dispute starts a fresh decision, even if the case had needed a human before.
    return _escalate(
        db,
        ticket,
        key=key,
        trigger="CITIZEN_DISPUTE",
        reason=f"Citizen disputed the resolution: {reason}",
        now=_now(),
        previous_deadline=datetime.fromisoformat(previous) if previous else None,
        actor="CITIZEN",
        actor_id=user_id,
    )


def needs_human(ticket_id: str) -> bool:
    state = get_state(ticket_id)
    return bool(state and state["needs_human"])


def record_human_decision(
    db: Session,
    ticket: Ticket,
    *,
    user: User,
    decision: str,
    note: str,
    extend_hours: int,
) -> dict[str, Any]:
    """An authorised human clears the intervention flag (and may set a new deadline)."""
    state = get_state(ticket.ticket_id)
    if not state or not state["needs_human"]:
        raise EscalationError("This grievance is not waiting for a human decision.")
    cleared = _states().update_one({"_id": ticket.ticket_id, "needs_human": True}, {"$set": {"needs_human": False}})
    if not cleared.matched_count:
        raise EscalationError("Another officer has already recorded a decision.")

    previous = _utc(ticket.sla_deadline)
    deadline = _now() + timedelta(hours=extend_hours) if decision == "EXTEND" else previous
    event = {
        "_id": f"{ticket.ticket_id}:HUMAN:{uuid.uuid4().hex[:12]}",
        "ticket_id": ticket.ticket_id,
        "event_type": "HUMAN_DECISION",
        "trigger": "HUMAN_DECISION",
        "decision": decision,
        "reason": note,
        "decided_by": user.full_name,
        "created_at": _now().isoformat(),
        "previous_deadline": _iso(previous),
        "new_deadline": _iso(deadline),
    }
    ticket.sla_deadline = deadline
    ticket.updated_at = _now()
    _record(db, ticket, event, actor="HUMAN", actor_id=user.user_id)
    _events().insert_one(event)
    return event


def status_label(ticket: Ticket, state: dict[str, Any] | None) -> str:
    if ticket.status in RESOLVED_STATUSES:
        return "Resolved"
    if state and state["needs_human"]:
        return "Awaiting Human Intervention"
    if state and int(state["level"]) > 1:
        return "Escalated"
    return "Reopened" if ticket.status == "REOPENED" else "Open"


def summary(ticket: Ticket, db: Session | None = None) -> dict[str, Any]:
    """Current position plus full history, oldest first."""
    state = get_state(ticket.ticket_id)
    level = int(state["level"]) if state else 1
    deadline = _utc(ticket.sla_deadline)
    events = [e for e in _events().find({"ticket_id": ticket.ticket_id}) if "event_type" in e]
    events.sort(key=lambda e: e.get("recorded_at") or e["created_at"])
    return {
        "ticket_id": ticket.ticket_id,
        "status": ticket.status,
        "label": status_label(ticket, state),
        "level": level,
        "level_count": level_count(db, str(ticket.department_id or "")) if db is not None else TOP_LEVEL,
        "level_name": level_name(db, str(ticket.department_id or ""), level) if db is not None else LEVEL_NAMES.get(level, f"Level {level}"),
        "owner": state["owner_label"] if state else (ticket.assignee_id or "Duty Officer"),
        "deadline": _iso(deadline),
        "seconds_remaining": int((deadline - _now()).total_seconds()) if deadline else None,
        "needs_human": bool(state and state["needs_human"]),
        "disputed": bool(ticket.was_disputed),
        "original": state["original"] if state else None,
        "events": [{**{k: v for k, v in e.items() if k != "_id"}, "id": e["_id"]} for e in events],
    }


def tickets_needing_human(db: Session) -> list[Ticket]:
    ids = [s["_id"] for s in _states().find({"needs_human": True})]
    tickets = [db.get(Ticket, ticket_id) for ticket_id in ids]
    return [t for t in tickets if t is not None and t.status not in RESOLVED_STATUSES]
