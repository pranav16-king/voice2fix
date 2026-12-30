"""Extension 03: linked departmental tasks under one grievance.

One document per grievance (`grievance_workflows`) holds its tasks and append-only history.
Every change is a compare-and-set on `version`, so readiness recalculation, loop detection
and concurrent edits are each a single atomic write. Side effects (timeline, audit,
notifications) are published only after that write succeeds.
"""

from __future__ import annotations

import copy
import re
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.audit import log_human_audit
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.db.models import Alert, CategoryMaster, Department, Ticket, TicketTimeline, User

BLOCKED, READY, IN_PROGRESS = "BLOCKED", "READY", "IN_PROGRESS"
COMPLETED, ON_HOLD, CANCELLED = "COMPLETED", "ON_HOLD", "CANCELLED"
LOOP = "HANDOFF_LOOP_DETECTED"
STATUSES = (BLOCKED, READY, IN_PROGRESS, COMPLETED, ON_HOLD, CANCELLED, LOOP)
_DONE = {COMPLETED, CANCELLED}
# What an officer may request. BLOCKED <-> READY is only ever decided by the dependencies.
_TRANSITIONS = {
    BLOCKED: set(),
    READY: {IN_PROGRESS, COMPLETED, ON_HOLD},
    IN_PROGRESS: {COMPLETED, ON_HOLD},
    ON_HOLD: {READY, IN_PROGRESS},
    COMPLETED: set(),
    CANCELLED: set(),
    LOOP: set(),
}
RESOLVED_STATUSES = {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED"}

# --- Domain rules -------------------------------------------------------------------------
# Cue words name a Category Master row, never a department: the department comes from that row.
_CUES: dict[str, re.Pattern[str]] = {
    "C003": re.compile(r"\b(?:burst|leak\w*|broken)\b.{0,30}\b(?:pipe\w*|water ?main)\b|\b(?:pipe\w*|water ?main)\b.{0,30}\b(?:burst|leak\w*|broken)\b|water leak", re.I),
    "C009": re.compile(r"\bstreet ?light\w*\b|\blamp ?post\b", re.I),
    "C001": re.compile(r"\bpot ?holes?\b|\b(?:damag\w*|crack\w*|broken)\b.{0,20}\broad\b|\broad\b(?:\s+\w+){0,3}?\s+(?:damag\w*|crack\w*|broken|caved)\b|damaging the road", re.I),
    "C008": re.compile(r"\b(?:drain\w*|sewer\w*|gutter)\b.{0,30}\b(?:block\w*|clog\w*|overflow\w*)\b|\b(?:blocked|clogged)\s+(?:drain\w*|sewer\w*)", re.I),
    "C010": re.compile(r"\b(?:exposed|live|fallen|hanging)\s+(?:wire|cable)\w*|\bsparking\b|\belectric shock\b", re.I),
}
# Surface restoration has to wait for the utility repair underneath it.
_WAITS_FOR: dict[str, set[str]] = {"C001": {"C003", "C008"}, "C002": {"C003", "C008"}}
# Category groups that may legitimately hand work to each other.
_RELATED = {frozenset({"Water Supply", "Roads and Infrastructure"}), frozenset({"Water Supply", "Road Inspection"}),
            frozenset({"Street Lighting and Electricity", "Roads and Infrastructure"})}


class TaskError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _flows():
    return get_mongo_database()["grievance_workflows"]


def load(ticket_id: str) -> dict[str, Any] | None:
    return _flows().find_one({"_id": ticket_id})


def ticket_id_for_task(task_id: str) -> str:
    doc = _flows().find_one({"tasks.task_id": task_id}, {"_id": 1})
    if doc is None:
        raise TaskError("Task not found.", 404)
    return doc["_id"]


def find_task(doc: dict[str, Any], task_id: str) -> dict[str, Any]:
    for task in doc.get("tasks", []):
        if task["task_id"] == task_id:
            return task
    raise TaskError("Task not found.", 404)


def _event(events: list[dict], kind: str, actor: User | None, message: str, task: dict | None = None, **extra: Any) -> None:
    events.append({
        "event_id": f"TKE-{uuid.uuid4().hex[:12].upper()}",
        "type": kind,
        "task_id": task["task_id"] if task else None,
        "message": message,
        "actor_id": actor.user_id if actor else "system",
        "actor_role": actor.role if actor else "system",
        "at": _now().isoformat(),
        **extra,
    })


# --- Dependencies -------------------------------------------------------------------------
def _dependency_satisfied(dependency: dict[str, Any]) -> bool:
    """A cancelled prerequisite does NOT release its dependants; a senior must remove the link."""
    return dependency["status"] == COMPLETED


def waiting_on(doc: dict[str, Any], task: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {t["task_id"]: t for t in doc["tasks"]}
    return [by_id[d] for d in task["depends_on"] if d in by_id and not _dependency_satisfied(by_id[d])]


def _recalculate(doc: dict[str, Any], events: list[dict], actor: User | None) -> None:
    for task in doc["tasks"]:
        if task["status"] not in {BLOCKED, READY}:
            continue
        pending = waiting_on(doc, task)
        wanted = BLOCKED if pending else READY
        if wanted == task["status"]:
            continue
        previous, task["status"], task["updated_at"] = task["status"], wanted, _now().isoformat()
        names = ", ".join(p["title"] for p in pending)
        _event(events, "TASK_STATUS_CHANGED", actor,
               f"{task['title']}: {previous} -> {wanted}" + (f" (waiting for {names})" if pending else " (dependencies completed)"),
               task, status_from=previous, status_to=wanted, became_ready=wanted == READY)


def _check_dependencies(doc: dict[str, Any], task_id: str, depends_on: list[str]) -> None:
    by_id = {t["task_id"]: t for t in doc["tasks"]}
    if task_id in depends_on:
        raise TaskError("A task cannot depend on itself.", 422)
    unknown = [d for d in depends_on if d not in by_id]
    if unknown:
        raise TaskError(f"Unknown dependency: {', '.join(unknown)}.", 422)
    stack, seen = list(depends_on), set()
    while stack:
        current = stack.pop()
        if current == task_id:
            raise TaskError("These dependencies would form a circle.", 422)
        if current not in seen:
            seen.add(current)
            stack.extend(by_id.get(current, {}).get("depends_on", []))


# --- Atomic update ------------------------------------------------------------------------
_write_lock = threading.Lock()  # MongoDB's filter is atomic; this also covers the in-memory test double


def _mutate(
    db: Session,
    ticket: Ticket,
    change: Callable[[dict[str, Any], list[dict]], None],
    *,
    actor: User | None,
    expected_version: int | None = None,
) -> dict[str, Any]:
    for _attempt in range(6):
        stored = load(ticket.ticket_id)
        doc = copy.deepcopy(stored) if stored else {"_id": ticket.ticket_id, "version": 0, "tasks": [], "events": []}
        if expected_version is not None and doc["version"] != expected_version:
            raise TaskError("Someone else updated these tasks. Reload and try again.")
        events: list[dict] = []
        change(doc, events)
        _recalculate(doc, events, actor)
        if not events:
            return doc  # replayed request: nothing to record
        doc["version"] += 1
        doc["events"] = doc["events"] + events
        with _write_lock:
            if stored is None:
                try:
                    _flows().insert_one(doc)
                except DuplicateKeyError:
                    continue
            elif not _flows().replace_one({"_id": ticket.ticket_id, "version": stored["version"]}, doc).matched_count:
                continue
        _publish(db, ticket, doc, events, actor)
        return doc
    raise TaskError("The tasks are being updated by someone else. Try again.")


# --- Side effects -------------------------------------------------------------------------
def _owner_for(db: Session, department_id: str, owner_user_id: str | None = None) -> User | None:
    users = db.query(User).filter(User.role == "department").all()
    members = sorted((u for u in users if u.is_active and u.department_id == department_id), key=lambda u: u.user_id)
    if owner_user_id:
        chosen = next((u for u in members if u.user_id == owner_user_id), None)
        if chosen is None:
            raise TaskError("That officer does not belong to the department.", 422)
        return chosen
    return members[0] if members else None


def _senior(db: Session, department_id: str) -> User | None:
    department = db.get(Department, department_id)
    named = db.get(User, department.supervisor_id) if department and department.supervisor_id else None
    if named is not None and named.is_active:
        return named
    for role in ("supervisor", "admin"):
        users = sorted((u for u in db.query(User).filter(User.role == role).all() if u.is_active), key=lambda u: u.user_id)
        if users:
            return users[0]
    return None


def _publish(db: Session, ticket: Ticket, doc: dict[str, Any], events: list[dict], actor: User | None) -> None:
    from app.services.escalation import _notify_owner

    by_id = {t["task_id"]: t for t in doc["tasks"]}
    notices: list[dict[str, Any]] = []

    def notify(user: User | None, event: dict, message: str) -> None:
        status = _notify_owner(db, ticket, user, event_key=event["event_id"], message=message, simulated=False,
                               subject=f"Grievance {ticket.ticket_id}: departmental task", event_type="ticket.task")
        notices.append({"event_id": event["event_id"], "task_id": event["task_id"], "user_id": user.user_id if user else None, **status})

    for event in events:
        db.add(TicketTimeline(
            event_id=event["event_id"], ticket_id=ticket.ticket_id, incident_id=ticket.incident_id,
            event_type=event["type"], status_from=event.get("status_from"), status_to=event.get("status_to"),
            actor="HUMAN" if actor else "SYSTEM", actor_id=event["actor_id"], actor_role=event["actor_role"],
            reasoning=event["message"], details_json={"task_id": event["task_id"]}, trace_id=ticket.trace_id,
        ))
        log_human_audit(db, actor="HUMAN" if actor else "SYSTEM", actor_id=event["actor_id"], action=event["type"],
                        reasoning=event["message"], ticket_id=ticket.ticket_id, trace_id=ticket.trace_id)
        task = by_id.get(event["task_id"])
        if task is None:
            continue
        owner = db.get(User, task["owner_user_id"]) if task["owner_user_id"] else None
        if event["type"] in {"TASK_ASSIGNED", "TASK_TRANSFERRED"} or event.get("became_ready"):
            notify(owner, event, event["message"])
        elif event["type"] == "HANDOFF_LOOP_DETECTED":
            db.add(Alert(alert_id=event["alert_id"], ticket_id=ticket.ticket_id, incident_id=ticket.incident_id,
                         alert_type="HANDOFF_LOOP", level="L2", state="OPEN",
                         title=f"Hand-off loop on {task['title']}", message=event["message"]))
            notify(_senior(db, task["department_id"]), event, f"Senior officer decision needed. {event['message']}")
        elif event["type"] == "SENIOR_INTERVENTION":
            alert = db.get(Alert, event.get("alert_id") or "")
            if alert is not None:
                alert.state = "RESOLVED"
            notify(owner, event, event["message"])
    db.commit()
    if notices:
        _flows().update_one({"_id": ticket.ticket_id}, {"$push": {"notifications": {"$each": notices}}})


# --- Creating tasks -----------------------------------------------------------------------
def suggest(db: Session, ticket: Ticket) -> list[dict[str, Any]]:
    """Deterministic proposal from the complaint text. An officer decides whether to create it."""
    text = " ".join(filter(None, [ticket.description_scrubbed or ticket.description, ticket.summary_en]))
    matched = [cid for cid, cue in _CUES.items() if cue.search(text)]
    if ticket.category_id and ticket.category_id not in matched and db.get(CategoryMaster, ticket.category_id):
        matched.insert(0, ticket.category_id)
    proposals = []
    for cid in matched:
        row = db.get(CategoryMaster, cid)
        if row is None:
            continue
        proposals.append({
            "key": cid,
            "category_id": cid,
            "title": row.subcategory or row.category,
            "description": f"Handle '{row.subcategory or row.category}' reported in {ticket.ticket_id}.",
            "department_id": row.responsible_department_id,
            "department": row.responsible_department,
            "sla_days": row.sla_days,
            "depends_on": sorted(_WAITS_FOR.get(cid, set()) & set(matched)),
        })
    return proposals


def create_tasks(db: Session, ticket: Ticket, specs: list[dict[str, Any]], *, actor: User) -> dict[str, Any]:
    """Add tasks. `depends_on` may name existing task ids or another spec's `key`."""
    if ticket.status in RESOLVED_STATUSES:
        raise TaskError("Reopen the grievance before adding tasks.")
    if not specs:
        raise TaskError("No tasks to create.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        keys: dict[str, str] = {}
        created: list[tuple[dict, list[str]]] = []
        for spec in specs:
            department = db.get(Department, spec.get("department_id") or "")
            if department is None or not department.is_active:
                raise TaskError(f"Department '{spec.get('department_id')}' is not available.", 422)
            row = db.get(CategoryMaster, spec.get("category_id") or "")
            title = (spec.get("title") or (row.subcategory if row else "") or "").strip()
            if not title:
                raise TaskError("Every task needs a title.", 422)
            same = next((t for t in doc["tasks"] if t["status"] != CANCELLED and t["department_id"] == department.department_id
                         and t["title"].casefold() == title.casefold()), None)
            if same is not None:  # idempotent: the same work is never created twice
                keys[spec.get("key") or title] = same["task_id"]
                continue
            owner = _owner_for(db, department.department_id, spec.get("owner_user_id"))
            days = int(spec.get("sla_days") or (row.sla_days if row else ticket.sla_days) or 3)
            now = _now()
            task = {
                "task_id": f"{ticket.ticket_id}-T{len(doc['tasks']) + 1}",
                "ticket_id": ticket.ticket_id,
                "title": title,
                "description": (spec.get("description") or "").strip(),
                "category_id": row.category_id if row else None,
                "department_id": department.department_id,
                "department": department.department_name,
                "owner_user_id": owner.user_id if owner else None,
                "owner_label": owner.full_name if owner else f"{department.department_name} - Duty Officer",
                "deadline": (now + timedelta(days=days)).isoformat(),
                "priority": spec.get("priority") or ticket.priority_band or "MEDIUM",
                "status": READY,
                "depends_on": [],
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "started_at": None,
                "completed_at": None,
                "transfers": [],
                "trail": [department.department_id],
                "loop": None,
            }
            doc["tasks"].append(task)
            keys[spec.get("key") or title] = task["task_id"]
            created.append((task, list(spec.get("depends_on") or [])))
        for task, wanted in created:
            depends_on = [keys.get(d, d) for d in wanted]
            _check_dependencies(doc, task["task_id"], depends_on)
            task["depends_on"] = depends_on
        for task, _wanted in created:
            task["status"] = BLOCKED if waiting_on(doc, task) else READY
            _event(events, "TASK_CREATED", actor, f"Task created: {task['title']} for {task['department']} ({task['status']}).", task)
            for dependency in task["depends_on"]:
                _event(events, "DEPENDENCY_ADDED", actor, f"{task['title']} waits for {find_task(doc, dependency)['title']}.", task, depends_on=dependency)
            _event(events, "TASK_ASSIGNED", actor,
                   f"{task['title']} assigned to {task['owner_label']}. Deadline {task['deadline'][:10]}.", task)

    return _mutate(db, ticket, change, actor=actor)


def set_dependencies(db: Session, ticket: Ticket, task_id: str, depends_on: list[str], *, actor: User, reason: str) -> dict[str, Any]:
    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] not in {BLOCKED, READY}:
            raise TaskError("Dependencies can only change before work starts.")
        _check_dependencies(doc, task_id, depends_on)
        if depends_on == task["depends_on"]:
            return
        previous, task["depends_on"] = task["depends_on"], list(depends_on)
        _event(events, "DEPENDENCIES_CHANGED", actor, f"{task['title']}: dependencies changed. {reason}".strip(), task,
               previous=previous, new=list(depends_on))

    return _mutate(db, ticket, change, actor=actor)


# --- Status -------------------------------------------------------------------------------
def set_status(db: Session, ticket: Ticket, task_id: str, status: str, *, actor: User, note: str = "",
               expected_version: int | None = None) -> dict[str, Any]:
    status = status.strip().upper()

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        current = task["status"]
        if status == current:
            return
        if status == CANCELLED:
            if actor.role not in {"supervisor", "admin"}:
                raise TaskError("Only a supervisor or administrator can remove a task from the required scope.", 403)
            if current in _DONE:
                raise TaskError(f"A {current} task cannot be cancelled.")
            if len(note.strip()) < 5:
                raise TaskError("Give the reason for changing the required scope.", 422)
        elif status not in _TRANSITIONS.get(current, set()):
            pending = waiting_on(doc, task)
            if pending:
                raise TaskError(f"Blocked: waiting for {', '.join(p['title'] for p in pending)}.")
            raise TaskError(f"A task cannot move from {current} to {status}.")
        if status in {IN_PROGRESS, COMPLETED, READY} and waiting_on(doc, task):
            raise TaskError("Blocked: its dependencies are not completed.")
        now = _now().isoformat()
        task["status"], task["updated_at"] = status, now
        if status == IN_PROGRESS:
            task["started_at"] = task["started_at"] or now
        if status == COMPLETED:
            task["completed_at"] = now
        kind = {COMPLETED: "TASK_COMPLETED", CANCELLED: "TASK_SCOPE_CHANGED"}.get(status, "TASK_STATUS_CHANGED")
        _event(events, kind, actor, f"{task['title']}: {current} -> {status}. {note}".strip(), task,
               status_from=current, status_to=status)

    doc = _mutate(db, ticket, change, actor=actor, expected_version=expected_version)
    if status in {COMPLETED, CANCELLED}:
        resolve_if_complete(db, ticket, actor=actor)
    return doc


# --- Hand-offs ----------------------------------------------------------------------------
def capable_departments(db: Session, task: dict[str, Any]) -> list[Department]:
    """Active departments that handle the task's category group or a related one."""
    rows = db.query(CategoryMaster).all()
    own = next((r.category for r in rows if r.category_id == task.get("category_id")), None)
    allowed = {r.responsible_department_id for r in rows if own is None or r.category == own or frozenset({r.category, own}) in _RELATED}
    found = [d for d in db.query(Department).all() if d.is_active and d.department_id in allowed and d.department_id != task["department_id"]]
    return sorted(found, key=lambda d: d.department_name)


def transfer(db: Session, ticket: Ticket, task_id: str, *, to_department_id: str, reason: str, actor: User,
             owner_user_id: str | None = None, request_id: str | None = None) -> dict[str, Any]:
    reason = reason.strip()
    if len(reason) < 5:
        raise TaskError("Give the reason for the transfer.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if request_id and any(t.get("request_id") == request_id for t in task["transfers"]):
            return  # the same request processed again
        if task["status"] == LOOP:
            raise TaskError("Hand-off loop detected: a senior officer must decide before any further transfer.", 423)
        if task["status"] in _DONE:
            raise TaskError(f"A {task['status']} task cannot be transferred.")
        if to_department_id == task["department_id"]:
            raise TaskError("The task already belongs to that department.")
        target = next((d for d in capable_departments(db, task) if d.department_id == to_department_id), None)
        if target is None:
            raise TaskError("That department does not exist, is inactive, or does not handle this kind of work.", 422)
        owner = _owner_for(db, target.department_id, owner_user_id)
        record = {
            "request_id": request_id,
            "from_department_id": task["department_id"], "from_department": task["department"], "from_owner": task["owner_label"],
            "to_department_id": target.department_id, "to_department": target.department_name,
            "to_owner": owner.full_name if owner else f"{target.department_name} - Duty Officer",
            "reason": reason, "initiated_by": actor.full_name, "initiated_by_id": actor.user_id, "at": _now().isoformat(),
        }
        returning = target.department_id in task["trail"]
        task["transfers"].append(record)
        task["trail"].append(target.department_id)
        task.update(department_id=target.department_id, department=target.department_name,
                    owner_user_id=owner.user_id if owner else None, owner_label=record["to_owner"], updated_at=record["at"])
        _event(events, "TASK_TRANSFERRED", actor,
               f"{task['title']} transferred {record['from_department']} -> {record['to_department']}. Reason: {reason}", task)
        if not returning:
            return
        names = {t["from_department_id"]: t["from_department"] for t in task["transfers"]}
        names.update({t["to_department_id"]: t["to_department"] for t in task["transfers"]})
        sequence = [names.get(d, d) for d in task["trail"]]
        why = (f"{target.department_name} had already held this task and transferred it away. "
               f"Sequence: {' -> '.join(sequence)}.")
        alert_id = f"LOOP-{task_id}-{len(task['transfers'])}"
        task["loop"] = {"detected_at": record["at"], "why": why, "sequence": sequence, "alert_id": alert_id,
                        "departments": sorted(set(sequence)), "status_before": task["status"]}
        task["status"] = LOOP
        _event(events, "HANDOFF_LOOP_DETECTED", actor, f"Hand-off loop on {task['title']}. {why}", task, alert_id=alert_id)

    return _mutate(db, ticket, change, actor=actor)


def resolve_loop(db: Session, ticket: Ticket, task_id: str, *, department_id: str, note: str, actor: User,
                 owner_user_id: str | None = None) -> dict[str, Any]:
    if actor.role not in {"supervisor", "admin"}:
        raise TaskError("Only a senior officer can resolve a hand-off loop.", 403)
    if len(note.strip()) < 5:
        raise TaskError("Record why this department must take the task.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] != LOOP:
            raise TaskError("This task is not waiting for a loop decision.")
        department = db.get(Department, department_id)
        allowed = {d.department_id for d in capable_departments(db, task)} | {task["department_id"]}
        if department is None or not department.is_active or department_id not in allowed:
            raise TaskError("That department cannot take this task.", 422)
        owner = _owner_for(db, department_id, owner_user_id)
        loop = task["loop"]
        task.update(department_id=department_id, department=department.department_name,
                    owner_user_id=owner.user_id if owner else None,
                    owner_label=owner.full_name if owner else f"{department.department_name} - Duty Officer",
                    status=loop["status_before"], loop=None, trail=[department_id], updated_at=_now().isoformat())
        _event(events, "SENIOR_INTERVENTION", actor, f"{task['title']} assigned to {department.department_name}. {note}",
               task, alert_id=loop["alert_id"], resolved_loop=loop)

    return _mutate(db, ticket, change, actor=actor)


# --- Parent grievance ---------------------------------------------------------------------
def required_tasks(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [t for t in (doc or {}).get("tasks", []) if t["status"] != CANCELLED]


def has_incomplete_tasks(ticket_id: str) -> bool:
    return any(t["status"] != COMPLETED for t in required_tasks(load(ticket_id)))


def has_department(ticket_id: str, department_id: str | None) -> bool:
    return any(t["department_id"] == department_id for t in (load(ticket_id) or {}).get("tasks", []))


def overall_status(ticket: Ticket, doc: dict[str, Any] | None) -> str:
    tasks = required_tasks(doc)
    if ticket.status in RESOLVED_STATUSES:
        return "RESOLVED"
    if any(t["status"] == LOOP for t in tasks):
        return "AWAITING_SENIOR_REVIEW"
    if any(t["status"] == IN_PROGRESS for t in tasks):
        return "IN_PROGRESS"
    if any(t["status"] == COMPLETED for t in tasks):
        return "PARTIALLY_COMPLETED"
    return "AWAITING_DEPARTMENT" if tasks else "OPEN"


def resolve_if_complete(db: Session, ticket: Ticket, *, actor: User) -> bool:
    """When the last required task completes, propose resolution to the citizen through the gateway."""
    tasks = required_tasks(load(ticket.ticket_id))
    if not tasks or has_incomplete_tasks(ticket.ticket_id) or ticket.status in RESOLVED_STATUSES:
        return False
    from app.agents.action.agent import ToolGatewayError, execute_tool

    try:
        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket.ticket_id, "status": "RESOLVED_PENDING_CITIZEN",
                    "resolution_text": "All departmental tasks completed: " + "; ".join(f"{t['title']} ({t['department']})" for t in tasks)},
            actor_type="DEPARTMENT" if actor.role == "department" else "HUMAN",
            actor_id=actor.user_id,
            actor_role=actor.role,
            ticket_id=ticket.ticket_id,
            reasoning="All required departmental tasks are completed.",
        )
    except ToolGatewayError:
        return False  # e.g. awaiting a human decision (Extension 07); the grievance stays open
    db.commit()
    return True


# --- Views --------------------------------------------------------------------------------
def staff_view(db: Session, ticket: Ticket) -> dict[str, Any]:
    doc = load(ticket.ticket_id) or {"version": 0, "tasks": [], "events": []}
    tasks = []
    for task in doc["tasks"]:
        pending = waiting_on(doc, task)
        tasks.append({
            **task,
            "blocked_reason": "Waiting for " + ", ".join(f"{p['title']} ({p['department']})" for p in pending) if pending else None,
            "transfer_options": [{"department_id": d.department_id, "department": d.department_name} for d in capable_departments(db, task)],
        })
    return {
        "ticket_id": ticket.ticket_id,
        "summary": ticket.summary_en,
        "overall_status": overall_status(ticket, doc),
        "version": doc["version"],
        "tasks": tasks,
        "events": doc["events"],
        "notifications": doc.get("notifications", []),
    }


def citizen_view(ticket: Ticket) -> dict[str, Any]:
    """Departments and progress only: no officers, notes, reasons or transfer history."""
    doc = load(ticket.ticket_id)
    tasks = required_tasks(doc)
    return {
        "ticket_id": ticket.ticket_id,
        "overall_status": overall_status(ticket, doc),
        "completed": sum(t["status"] == COMPLETED for t in tasks),
        "total": len(tasks),
        "tasks": [
            {
                "title": t["title"],
                "department": t["department"],
                "status": {COMPLETED: "COMPLETED", IN_PROGRESS: "IN_PROGRESS", BLOCKED: "WAITING"}.get(t["status"], "PENDING"),
                "waiting_for": [p["department"] for p in waiting_on(doc, t)],
            }
            for t in tasks
        ],
    }
