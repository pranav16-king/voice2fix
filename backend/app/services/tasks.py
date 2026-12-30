"""Extension 03: linked departmental tasks under one grievance.

Lifecycle: DRAFT -> BLOCKED/READY -> ASSIGNED -> IN_PROGRESS -> UNDER_REVIEW -> COMPLETED
(or REJECTED and reworked). Only a verified (COMPLETED) task releases its dependants.
A transfer is a request: the current department stays accountable until it is accepted.

One document per grievance (`grievance_workflows`) holds its tasks and append-only history.
Every change is a compare-and-set on `version`, so readiness recalculation, loop detection
and concurrent edits are each a single atomic write. Side effects (timeline, audit,
notifications) are published only after that write succeeds.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.db.models import Alert, CategoryMaster, Department, Ticket, TicketTimeline, User
from app.services.routing import officer_recommendations

BLOCKED, READY, IN_PROGRESS = "BLOCKED", "READY", "IN_PROGRESS"
COMPLETED, ON_HOLD, CANCELLED = "COMPLETED", "ON_HOLD", "CANCELLED"
DRAFT, ASSIGNED, UNDER_REVIEW, REJECTED = "DRAFT", "ASSIGNED", "UNDER_REVIEW", "REJECTED"
LOOP = "HANDOFF_LOOP_DETECTED"  # escalated: transfers are locked until a senior officer decides
STATUSES = (DRAFT, BLOCKED, READY, ASSIGNED, IN_PROGRESS, UNDER_REVIEW, COMPLETED, REJECTED, ON_HOLD, CANCELLED, LOOP)
_DONE = {COMPLETED, CANCELLED}
_SENIOR = {"supervisor", "admin"}
# What an officer may request. BLOCKED <-> READY is only ever decided by the dependencies,
# and COMPLETED is only ever reached through verification.
_TRANSITIONS = {
    READY: {ASSIGNED, IN_PROGRESS, UNDER_REVIEW, ON_HOLD},
    ASSIGNED: {IN_PROGRESS, UNDER_REVIEW, ON_HOLD},
    IN_PROGRESS: {UNDER_REVIEW, ON_HOLD},
    REJECTED: {IN_PROGRESS, UNDER_REVIEW, ON_HOLD},
    ON_HOLD: {READY, IN_PROGRESS},
}
OPEN_ESCALATIONS = {"PENDING_REVIEW", "UNDER_INVESTIGATION"}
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


_indexed: set[int] = set()


def _flows():
    database = get_mongo_database()
    collection = database["grievance_workflows"]
    if id(database) not in _indexed:
        _indexed.add(id(database))
        for keys in ("tasks.task_id", "tasks.department_id", "tasks.owner_user_id", "tasks.status", "tasks.transfers.transfer_id"):
            collection.create_index(keys)
    return collection


def _normalize(doc: dict[str, Any]) -> dict[str, Any]:
    """Fill fields that workflows written by the first version do not have."""
    doc.setdefault("escalations", [])
    doc.setdefault("state_snapshots", [])
    for task in doc.get("tasks", []):
        for key, value in (("progress", []), ("completion", None), ("pending_transfer", None), ("requires_evidence", False),
                           ("ready_at", None), ("verified_by", None), ("loop_reset_at", None), ("overdue_flagged", None),
                           ("sla_days", None)):
            task.setdefault(key, value)
        loop = task.get("loop")
        if loop and "escalation_id" not in loop:  # locked by the first version: give seniors a record to decide
            loop["escalation_id"] = f"ESC-{task['task_id']}"
            doc["escalations"].append({
                "escalation_id": loop["escalation_id"], "task_id": task["task_id"], "ticket_id": task["ticket_id"],
                "title": task["title"], "departments": loop["departments"], "transfer_count": len(task["transfers"]),
                "pattern": " -> ".join(loop["sequence"]), "why": loop["why"],
                "last_transfer_reason": task["transfers"][-1]["reason"] if task["transfers"] else "",
                "current_department": task["department"], "accountable_officer": task["owner_label"],
                "accountable_officer_id": task["owner_user_id"], "created_at": loop["detected_at"],
                "status": "PENDING_REVIEW", "interventions": [],
            })
    return doc


def load(ticket_id: str) -> dict[str, Any] | None:
    doc = _flows().find_one({"_id": ticket_id})
    return _normalize(doc) if doc else None


def _append_state_snapshot(doc: dict[str, Any], events: list[dict[str, Any]], actor: User | None) -> None:
    """Keep a versioned workflow state and hash chain alongside the append-only event log."""
    snapshots = doc.setdefault("state_snapshots", [])
    state = {"tasks": copy.deepcopy(doc.get("tasks", [])), "escalations": copy.deepcopy(doc.get("escalations", []))}
    snapshot = {
        "version": int(doc["version"]),
        "at": _now().isoformat(),
        "actor_id": actor.user_id if actor else "system",
        "event_ids": [event["event_id"] for event in events],
        "state": state,
        "previous_hash": snapshots[-1].get("snapshot_hash") if snapshots else None,
    }
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    snapshot["snapshot_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    snapshots.append(snapshot)


def replay(ticket_id: str) -> dict[str, Any]:
    """Return recorded states and events, validating the stored snapshot chain."""
    doc = load(ticket_id)
    if doc is None:
        raise TaskError("No departmental workflow exists for this grievance.", 404)
    snapshots = list(doc.get("state_snapshots") or [])
    previous_hash: str | None = None
    chain_valid = True
    for snapshot in snapshots:
        payload = {key: value for key, value in snapshot.items() if key != "snapshot_hash"}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
        expected_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if snapshot.get("previous_hash") != previous_hash or snapshot.get("snapshot_hash") != expected_hash:
            chain_valid = False
            break
        previous_hash = snapshot.get("snapshot_hash")
    complete = bool(snapshots) and int(snapshots[0].get("version", 0)) == 1 and len(snapshots) == int(doc.get("version", 0))
    return {
        "ticket_id": ticket_id,
        "current_version": int(doc.get("version", 0)),
        "replay_complete": complete,
        "snapshot_chain_valid": chain_valid,
        "history_note": None if complete else "Full state replay starts with the first recorded snapshot; older versions may predate snapshot capture.",
        "events": copy.deepcopy(doc.get("events", [])),
        "snapshots": snapshots,
    }


def all_workflows() -> list[dict[str, Any]]:
    return [_normalize(d) for d in _flows().find({})]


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
    early = set(task.get("released_on_submit") or [])  # work-order links released on submission
    return [by_id[d] for d in task["depends_on"] if d in by_id and not _dependency_satisfied(by_id[d])
            and not (d in early and by_id[d]["status"] == UNDER_REVIEW)]


def _recalculate(doc: dict[str, Any], events: list[dict], actor: User | None) -> None:
    for task in doc["tasks"]:
        if task["status"] not in {BLOCKED, READY, ASSIGNED}:
            continue
        pending = waiting_on(doc, task)
        if pending:
            wanted = BLOCKED
        else:
            wanted = READY if task["status"] == BLOCKED else task["status"]
        if wanted == task["status"]:
            continue
        previous, task["status"], task["updated_at"] = task["status"], wanted, _now().isoformat()
        released = wanted == READY
        if released and task["ready_at"] is None:
            task["ready_at"] = _now().isoformat()  # the clock of a waiting task starts when it can start
            if task["sla_days"]:
                task["deadline"] = (_now() + timedelta(days=task["sla_days"])).isoformat()
        names = ", ".join(p["title"] for p in pending)
        _event(events, "TASK_STATUS_CHANGED", actor,
               f"{task['title']}: {previous} -> {wanted}" + (f" (waiting for {names})" if pending else " (dependencies completed)"),
               task, status_from=previous, status_to=wanted, became_ready=released)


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
        doc = _normalize(copy.deepcopy(stored) if stored else {"_id": ticket.ticket_id, "version": 0, "tasks": [], "events": []})
        if expected_version is not None and doc["version"] != expected_version:
            raise TaskError("Someone else updated these tasks. Reload and try again.")
        events: list[dict] = []
        change(doc, events)
        _recalculate(doc, events, actor)
        if not events:
            return doc  # replayed request: nothing to record
        doc["version"] += 1
        doc["events"] = doc["events"] + events
        _append_state_snapshot(doc, events, actor)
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
def _owner_for(
    db: Session,
    department_id: str,
    owner_user_id: str | None = None,
    *,
    category_id: str | None = None,
    location_id: str | None = None,
    reserved_load: dict[str, int] | None = None,
) -> User | None:
    users = db.query(User).filter(User.role == "department").all()
    members = sorted((u for u in users if u.is_active and u.department_id == department_id), key=lambda u: u.user_id)
    result = officer_recommendations(
        db, department_id, category_id=category_id, location_id=location_id, reserved_load=reserved_load
    )
    eligible = {row["user_id"] for row in result["candidates"]}
    if owner_user_id:
        chosen = next((u for u in members if u.user_id == owner_user_id), None)
        if chosen is None:
            raise TaskError("That officer does not belong to the department.", 422)
        if chosen.user_id not in eligible:
            reason = next(
                (row["reason"] for row in result["excluded_candidates"] if row["user_id"] == chosen.user_id),
                "The officer is not currently eligible for assignment.",
            )
            raise TaskError(reason, 409)
        return chosen
    recommended = result.get("recommended_officer_id")
    return next((u for u in members if u.user_id == recommended), None)


def _senior(db: Session, department_id: str) -> User | None:
    from app.services import escalation as ladder

    if ladder._department_levels(db, department_id):
        return ladder._find_owner(
            db,
            SimpleNamespace(department_id=department_id, category_id="", location_id=""),
            ladder.level_count(db, department_id),
        )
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
        parent = doc.get("parent") or {}
        lead = db.get(User, parent["officer_id"]) if parent.get("officer_id") else None
        if task is None:
            if event["type"] in {"PARENT_ASSIGNED", "PARENT_SLA_BREACHED"}:
                notify(lead, event, event["message"])
                if event["type"] == "PARENT_SLA_BREACHED":
                    notify(_senior(db, parent["department_id"]), event, event["message"])
            continue
        kind, text = event["type"], event["message"]
        if kind in {"TASK_COMPLETED", "TASK_REJECTED", "TASK_TRANSFERRED", "TASK_OVERDUE", "HANDOFF_LOOP_DETECTED",
                    "TASK_REOPENED", "TASK_ESCALATED", "TASK_NEEDS_HUMAN"} and lead and lead.user_id != task["owner_user_id"]:
            notify(lead, {**event, "event_id": f"{event['event_id']}-P"}, f"Parent case update. {text}")
        if kind == "TASK_COMPLETED" and parent:
            tasks = required_tasks(doc)
            done = sum(t["status"] == COMPLETED for t in tasks)
            notify(db.get(User, ticket.user_id), {**event, "event_id": f"{event['event_id']}-C"},
                   f"Grievance {ticket.ticket_id}: '{task['title']}' is complete. {done} of {len(tasks)} parts are done.")
        owner = db.get(User, task["owner_user_id"]) if task["owner_user_id"] else None
        if kind in {"TASK_ASSIGNED", "TASK_TRANSFERRED", "TASK_COMPLETED", "TASK_REJECTED"} or event.get("became_ready"):
            notify(owner, event, text)
        elif kind == "TRANSFER_REQUESTED":
            to = db.get(User, event["to_owner_user_id"]) if event.get("to_owner_user_id") else None
            notify(to, event, text)
        elif kind == "TRANSFER_REJECTED":
            notify(db.get(User, event["requested_by"]), event, text)
        elif kind == "TASK_SUBMITTED":
            notify(_senior(db, task["department_id"]), event, f"Verification needed. {text}")
        elif kind == "TASK_OVERDUE":
            notify(owner, event, text)
            notify(_senior(db, task["department_id"]), event, text)
        elif kind in {"TASK_ESCALATED", "TASK_NEEDS_HUMAN"}:
            notify(db.get(User, event.get("new_owner_id") or ""), event, text)
        elif kind == "HANDOFF_LOOP_DETECTED":
            db.add(Alert(alert_id=event["alert_id"], ticket_id=ticket.ticket_id, incident_id=ticket.incident_id,
                         alert_type="HANDOFF_LOOP", level="L2", state="OPEN",
                         title=f"Hand-off loop on {task['title']}", message=text))
            notify(_senior(db, task["department_id"]), event, f"Senior officer decision needed. {text}")
        elif kind == "SENIOR_INTERVENTION":
            alert = db.get(Alert, event.get("alert_id") or "")
            if alert is not None:
                alert.state = "RESOLVED"
            notify(owner, event, text)
    db.commit()
    if notices:
        _flows().update_one({"_id": ticket.ticket_id}, {"$push": {"notifications": {"$each": notices}}})
    work_order_bridge.project(db, ticket, doc)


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


def create_tasks(db: Session, ticket: Ticket, specs: list[dict[str, Any]], *, actor: User | None, draft: bool = False) -> dict[str, Any]:
    """Add tasks. `depends_on` may name existing task ids or another spec's `key`."""
    if ticket.status in RESOLVED_STATUSES:
        raise TaskError("Reopen the grievance before adding tasks.")
    if not specs:
        raise TaskError("No tasks to create.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        keys: dict[str, str] = {}
        created: list[tuple[dict, list[str]]] = []
        reserved_load: dict[str, int] = {}
        for spec in specs:
            department = db.get(Department, spec.get("department_id") or "")
            if department is None or not department.is_active:
                raise TaskError(f"Department '{spec.get('department_id')}' is not available.", 422)
            row = db.get(CategoryMaster, spec.get("category_id") or "")
            title = (spec.get("title") or (row.subcategory if row else "") or "").strip()
            if not title:
                raise TaskError("Every task needs a title.", 422)
            linked = spec.get("work_order_id")
            same = next((t for t in doc["tasks"] if linked and t.get("work_order_id") == linked), None) or next(
                (t for t in doc["tasks"] if t["status"] != CANCELLED and t["department_id"] == department.department_id
                 and not (linked and t.get("work_order_id"))
                 and (t["title"].casefold() == title.casefold()
                      or (linked and row is not None and t.get("category_id") == row.category_id))), None)
            if same is not None:  # idempotent: the same work is never created twice
                if linked and not same.get("work_order_id"):
                    same["work_order_id"] = linked
                    _event(events, "TASK_LINKED", actor, f"{same['title']} linked to work order {linked}.", same)
                keys[spec.get("key") or title] = same["task_id"]
                continue
            owner = _owner_for(
                db,
                department.department_id,
                spec.get("owner_user_id"),
                category_id=(row.category_id if row else spec.get("category_id")),
                location_id=ticket.location_id,
                reserved_load=reserved_load,
            )
            if owner is not None:
                reserved_load[owner.user_id] = reserved_load.get(owner.user_id, 0) + 1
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
                "sla_days": days,
                "requires_evidence": bool(spec.get("requires_evidence")),
                "progress": [],
                "completion": None,
                "pending_transfer": None,
                "ready_at": None,
                "verified_by": None,
                "loop_reset_at": None,
                "overdue_flagged": None,
                "work_order_id": linked,
            }
            doc["tasks"].append(task)
            keys[spec.get("key") or title] = task["task_id"]
            created.append((task, list(spec.get("depends_on") or [])))
        for task, wanted in created:
            depends_on = [keys.get(d, d) for d in wanted]
            _check_dependencies(doc, task["task_id"], depends_on)
            task["depends_on"] = depends_on
        for task, _wanted in created:
            task["status"] = DRAFT if draft else BLOCKED if waiting_on(doc, task) else READY
            task["ready_at"] = task["created_at"] if task["status"] == READY else None
            _event(events, "TASK_CREATED", actor, f"Task created: {task['title']} for {task['department']} ({task['status']}).", task)
            for dependency in task["depends_on"]:
                _event(events, "DEPENDENCY_ADDED", actor, f"{task['title']} waits for {find_task(doc, dependency)['title']}.", task, depends_on=dependency)
            _event(events, "TASK_ASSIGNED", actor,
                   f"{task['title']} assigned to {task['owner_label']}. Deadline {task['deadline'][:10]}.", task)
        parent_case.assign(db, ticket, doc, events, actor)

    doc = _mutate(db, ticket, change, actor=actor)
    parent_case.sync_ticket(db, ticket, doc)
    return doc


def set_dependencies(db: Session, ticket: Ticket, task_id: str, depends_on: list[str], *, actor: User, reason: str) -> dict[str, Any]:
    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] not in {DRAFT, BLOCKED, READY, ASSIGNED}:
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
               evidence_url: str = "", expected_version: int | None = None) -> dict[str, Any]:
    """Officer actions. Asking for COMPLETED submits the work for verification."""
    status = status.strip().upper()
    if status == COMPLETED:
        status = UNDER_REVIEW

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        current = task["status"]
        if status == current:
            return
        if status == CANCELLED:
            if actor.role not in _SENIOR:
                raise TaskError("Only a supervisor or administrator can remove a task from the required scope.", 403)
            if current in _DONE:
                raise TaskError(f"A {current} task cannot be cancelled.")
            if len(note.strip()) < 5:
                raise TaskError("Give the reason for changing the required scope.", 422)
        elif status not in _TRANSITIONS.get(current, set()):
            pending = waiting_on(doc, task)
            if pending:
                raise TaskError("Task cannot start. Waiting for " + ", ".join(
                    f"{p['department']} to complete {p['task_id']}" for p in pending) + ".")
            raise TaskError(f"A task cannot move from {current} to {status}.")
        if status in {READY, ASSIGNED, IN_PROGRESS, UNDER_REVIEW} and waiting_on(doc, task):
            raise TaskError("Blocked: its dependencies are not completed.")
        now = _now().isoformat()
        if status == UNDER_REVIEW and task["pending_transfer"]:
            raise TaskError("Answer the pending transfer before submitting completion.")
        if status == CANCELLED:
            for record in task["transfers"]:
                if record.get("status") == "PENDING":
                    record["status"] = "REJECTED"
            task["pending_transfer"] = None
        if status == UNDER_REVIEW:
            if len(note.strip()) < 5:
                raise TaskError("Describe the work that was done.", 422)
            if task["requires_evidence"] and not evidence_url.strip():
                raise TaskError("This task needs completion evidence.", 422)
            task["completion"] = {"note": note.strip(), "evidence_url": evidence_url.strip() or None,
                                  "submitted_by": actor.user_id, "submitted_by_name": actor.full_name, "at": now}
            task["progress"].append({"at": now, "by": actor.user_id, "note": note.strip(), "evidence_url": evidence_url or None})
        task["status"], task["updated_at"] = status, now
        if status == IN_PROGRESS:
            task["started_at"] = task["started_at"] or now
        kind = {UNDER_REVIEW: "TASK_SUBMITTED", CANCELLED: "TASK_SCOPE_CHANGED"}.get(status, "TASK_STATUS_CHANGED")
        _event(events, kind, actor, f"{task['title']}: {current} -> {status}. {note}".strip(), task,
               status_from=current, status_to=status)

    doc = _mutate(db, ticket, change, actor=actor, expected_version=expected_version)
    if status == CANCELLED:
        resolve_if_complete(db, ticket, actor=actor)
    return doc


def verify(db: Session, ticket: Ticket, task_id: str, *, approve: bool, note: str, actor: User) -> dict[str, Any]:
    if actor.role == "department":
        raise TaskError("Completion is verified by an officer outside the department.", 403)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] != UNDER_REVIEW:
            raise TaskError("This task is not waiting for verification.")
        if task["completion"]["submitted_by"] == actor.user_id:
            raise TaskError("Someone other than the submitter must verify the work.", 403)
        if not approve and len(note.strip()) < 5:
            raise TaskError("Say what still needs to be done.", 422)
        if approve:
            from app.services.field_verification import blocks_task

            blocked = blocks_task(ticket, task_id)
            if blocked:
                raise TaskError(blocked)
        now = _now().isoformat()
        task["updated_at"] = now
        if approve:
            task.update(status=COMPLETED, completed_at=now, verified_by=actor.full_name)
            for item in doc["escalations"]:
                if item["task_id"] == task_id and item["status"] not in OPEN_ESCALATIONS:
                    item["status"] = "RESOLVED"
        else:
            task["status"] = REJECTED
        _event(events, "TASK_COMPLETED" if approve else "TASK_REJECTED", actor,
               f"{task['title']}: {'verified as completed' if approve else 'sent back'}. {note}".strip(), task,
               status_from=UNDER_REVIEW, status_to=task["status"])

    doc = _mutate(db, ticket, change, actor=actor)
    if approve:
        resolve_if_complete(db, ticket, actor=actor)
    return doc


def add_progress(db: Session, ticket: Ticket, task_id: str, *, note: str, evidence_url: str = "", actor: User) -> dict[str, Any]:
    if len(note.strip()) < 10:
        raise TaskError("Describe the progress in at least 10 characters.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] in _DONE | {DRAFT, BLOCKED, LOOP}:
            raise TaskError(f"Progress cannot be recorded on a {task['status']} task.")
        task["progress"].append({"at": _now().isoformat(), "by": actor.user_id, "note": note.strip(),
                                 "evidence_url": evidence_url.strip() or None})
        _event(events, "TASK_PROGRESS", actor, f"{task['title']}: {note.strip()}", task)

    return _mutate(db, ticket, change, actor=actor)


def activate(db: Session, ticket: Ticket, task_id: str, *, actor: User) -> dict[str, Any]:
    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] != DRAFT:
            return
        task["status"] = BLOCKED if waiting_on(doc, task) else READY
        task["ready_at"] = _now().isoformat() if task["status"] == READY else None
        _event(events, "TASK_ACTIVATED", actor, f"{task['title']} published as {task['status']}.", task,
               became_ready=task["status"] == READY)

    return _mutate(db, ticket, change, actor=actor)


def update_details(db: Session, ticket: Ticket, task_id: str, changes: dict[str, Any], *, actor: User) -> dict[str, Any]:
    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] in _DONE:
            raise TaskError(f"A {task['status']} task cannot be edited.")
        wanted = {k: v for k, v in changes.items() if v is not None}
        if "owner_user_id" in wanted:
            owner = _owner_for(
                db,
                task["department_id"],
                wanted["owner_user_id"],
                category_id=task.get("category_id"),
                location_id=ticket.location_id,
            )
            wanted["owner_label"] = owner.full_name if owner else f"{task['department']} - Duty Officer"
        if "deadline" in wanted:
            wanted["sla_days"] = None  # an explicit date is not recalculated later
        previous = {k: task.get(k) for k, v in wanted.items() if task.get(k) != v}
        if not previous:
            return
        task.update(wanted)
        task["updated_at"] = _now().isoformat()
        _event(events, "TASK_ASSIGNED" if "owner_user_id" in previous else "TASK_UPDATED", actor,
               f"{task['title']} updated: {', '.join(previous)}.", task, previous=previous)

    return _mutate(db, ticket, change, actor=actor)


# --- Hand-offs ----------------------------------------------------------------------------
def capable_departments(db: Session, task: dict[str, Any]) -> list[Department]:
    """Active departments that handle the task's category group or a related one."""
    rows = db.query(CategoryMaster).all()
    own = next((r.category for r in rows if r.category_id == task.get("category_id")), None)
    allowed = {r.responsible_department_id for r in rows if own is None or r.category == own or frozenset({r.category, own}) in _RELATED}
    found = [d for d in db.query(Department).all() if d.is_active and d.department_id in allowed and d.department_id != task["department_id"]]
    return sorted(found, key=lambda d: d.department_name)


def _has_progress_since(task: dict[str, Any], since: str) -> bool:
    """Documented work after `since`. Such hand-offs are legitimate and do not count as a loop."""
    return any(entry["at"] > since for entry in task["progress"])


def _lock_for_loop(doc: dict[str, Any], events: list[dict], task: dict[str, Any], actor: User, why: str) -> None:
    moves = [t for t in task["transfers"] if t.get("status", "ACCEPTED") == "ACCEPTED"]
    names = {t["from_department_id"]: t["from_department"] for t in moves}
    names.update({t["to_department_id"]: t["to_department"] for t in moves})
    sequence = [names.get(d, d) for d in task["trail"]] or [task["department"]]
    now = _now().isoformat()
    why = f"{why} Sequence: {' -> '.join(sequence)}."
    escalation_id = f"ESC-{uuid.uuid4().hex[:8].upper()}"
    task["loop"] = {"detected_at": now, "why": why, "sequence": sequence, "alert_id": f"LOOP-{escalation_id}",
                    "departments": sorted(set(sequence)), "status_before": task["status"], "escalation_id": escalation_id}
    task["status"], task["updated_at"] = LOOP, now
    doc["escalations"].append({
        "escalation_id": escalation_id, "task_id": task["task_id"], "ticket_id": task["ticket_id"], "title": task["title"],
        "departments": sorted(set(sequence)), "transfer_count": len(moves), "pattern": " -> ".join(sequence),
        "why": why, "last_transfer_reason": task["transfers"][-1]["reason"] if task["transfers"] else "",
        "current_department": task["department"], "accountable_officer": task["owner_label"],
        "accountable_officer_id": task["owner_user_id"], "created_at": now, "status": "PENDING_REVIEW", "interventions": [],
    })
    _event(events, "HANDOFF_LOOP_DETECTED", actor, f"Hand-off loop on {task['title']}. {why}", task,
           alert_id=f"LOOP-{escalation_id}", escalation_id=escalation_id)


LOCKED_MESSAGE = "HAND-OFF LOOP DETECTED: a senior officer must decide before any further transfer."


def transfer(db: Session, ticket: Ticket, task_id: str, *, to_department_id: str, reason: str, actor: User,
             owner_user_id: str | None = None, request_id: str | None = None, description: str = "") -> dict[str, Any]:
    """Ask another department to take the task. Nothing moves until it accepts."""
    reason = reason.strip()
    if len(reason) < 5:
        raise TaskError("Give the reason for the transfer.", 422)
    locked_now = False

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        nonlocal locked_now
        locked_now = False
        task = find_task(doc, task_id)
        if request_id and any(t.get("request_id") == request_id for t in task["transfers"]):
            return  # the same request processed again
        if task["status"] == LOOP:
            raise TaskError(LOCKED_MESSAGE, 423)
        if task["status"] in _DONE | {UNDER_REVIEW}:
            raise TaskError(f"A {task['status']} task cannot be transferred.")
        if task["pending_transfer"]:
            raise TaskError("A transfer of this task is already waiting for an answer.")
        if to_department_id == task["department_id"]:
            raise TaskError("The task already belongs to that department.")
        target = next((d for d in capable_departments(db, task) if d.department_id == to_department_id), None)
        if target is None:
            raise TaskError("That department does not exist, is inactive, or does not handle this kind of work.", 422)
        settings = get_settings()
        window = (_now() - timedelta(days=settings.task_loop_window_days)).isoformat()
        since = max(window, task["loop_reset_at"] or "")
        recent = [t for t in task["transfers"] if t["at"] > since]
        if len(recent) >= settings.task_loop_max_transfers and not _has_progress_since(task, recent[0]["at"]):
            locked_now = True
            _lock_for_loop(doc, events, task, actor, f"More than {settings.task_loop_max_transfers} transfers were requested "
                           f"within {settings.task_loop_window_days} days with no recorded progress.")
            return
        owner = _owner_for(
            db,
            target.department_id,
            owner_user_id,
            category_id=task.get("category_id"),
            location_id=ticket.location_id,
        )
        record = {
            "transfer_id": f"TRF-{uuid.uuid4().hex[:10].upper()}", "task_id": task_id, "ticket_id": ticket.ticket_id,
            "status": "PENDING", "request_id": request_id, "description": description.strip(),
            "from_department_id": task["department_id"], "from_department": task["department"],
            "from_owner": task["owner_label"], "from_owner_id": task["owner_user_id"],
            "to_department_id": target.department_id, "to_department": target.department_name,
            "to_owner": owner.full_name if owner else f"{target.department_name} - Duty Officer",
            "to_owner_id": owner.user_id if owner else None,
            "reason": reason, "initiated_by": actor.full_name, "initiated_by_id": actor.user_id, "at": _now().isoformat(),
        }
        task["transfers"].append(record)
        task["pending_transfer"] = record["transfer_id"]
        _event(events, "TRANSFER_REQUESTED", actor,
               f"{task['title']}: transfer {record['from_department']} -> {record['to_department']} requested. Reason: {reason}",
               task, transfer_id=record["transfer_id"], to_owner_user_id=record["to_owner_id"])

    doc = _mutate(db, ticket, change, actor=actor)
    if locked_now:
        raise TaskError(LOCKED_MESSAGE, 423)
    return doc


def task_id_for_transfer(transfer_id: str) -> str:
    for doc in _flows().find({"tasks.transfers.transfer_id": transfer_id}):
        for task in doc["tasks"]:
            if any(t.get("transfer_id") == transfer_id for t in task["transfers"]):
                return task["task_id"]
    raise TaskError("Transfer not found.", 404)


def answer_transfer(db: Session, ticket: Ticket, task_id: str, transfer_id: str, *, accept: bool, note: str,
                    actor: User) -> dict[str, Any]:
    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        record = next(t for t in task["transfers"] if t.get("transfer_id") == transfer_id)
        if actor.role == "department" and actor.department_id != record["to_department_id"]:
            raise TaskError("Only the receiving department can answer this transfer.", 403)
        if actor.role != "department" and actor.role not in _SENIOR:
            raise TaskError("Only the receiving department or a senior officer can answer this transfer.", 403)
        wanted = "ACCEPTED" if accept else "REJECTED"
        if record["status"] == wanted:
            return
        if record["status"] != "PENDING" or task["pending_transfer"] != transfer_id:
            raise TaskError("This transfer is no longer waiting for an answer.")
        if not accept and len(note.strip()) < 5:
            raise TaskError("Give the reason for rejecting the transfer.", 422)
        record.update(status=wanted, answered_by=actor.full_name, answered_at=_now().isoformat(), answer_note=note.strip())
        task["pending_transfer"] = None
        task["updated_at"] = record["answered_at"]
        if not accept:
            _event(events, "TRANSFER_REJECTED", actor, f"{task['title']}: {record['to_department']} rejected the transfer. {note}",
                   task, transfer_id=transfer_id, requested_by=record["initiated_by_id"])
            return
        target = record["to_department_id"]
        returning = target in task["trail"]
        # when did this department last hand the task away?
        left = max((t["at"] for t in task["transfers"][:-1]
                    if t.get("status", "ACCEPTED") == "ACCEPTED" and t["from_department_id"] == target), default="")
        task["trail"].append(target)
        task.update(department_id=target, department=record["to_department"], owner_user_id=record["to_owner_id"],
                    owner_label=record["to_owner"])
        _event(events, "TASK_TRANSFERRED", actor,
               f"{task['title']} transferred {record['from_department']} -> {record['to_department']}.", task,
               transfer_id=transfer_id)
        if returning and not _has_progress_since(task, left):
            _lock_for_loop(doc, events, task, actor,
                           f"{record['to_department']} had already held this task and no progress was recorded since.")

    return _mutate(db, ticket, change, actor=actor)


# --- Escalations --------------------------------------------------------------------------
def ticket_id_for_escalation(escalation_id: str) -> str:
    for doc in all_workflows():
        if any(e["escalation_id"] == escalation_id for e in doc["escalations"]):
            return doc["_id"]
    raise TaskError("Escalation not found.", 404)


def decide_escalation(db: Session, ticket: Ticket, escalation_id: str, action: str, *, remarks: str, actor: User,
                      department_id: str | None = None, owner_user_id: str | None = None) -> dict[str, Any]:
    """review | approve (reassign) | reject (stay) | resolve. Senior officers only."""
    if actor.role not in _SENIOR:
        raise TaskError("Only a senior officer can decide an escalation.", 403)
    if action != "review" and len(remarks.strip()) < 5:
        raise TaskError("Record your intervention remarks.", 422)

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        item = next((e for e in doc["escalations"] if e["escalation_id"] == escalation_id), None)
        if item is None:
            raise TaskError("Escalation not found.", 404)
        task = find_task(doc, item["task_id"])
        entry = {"action": action, "by": actor.full_name, "by_id": actor.user_id, "remarks": remarks.strip(), "at": _now().isoformat()}
        if action == "review":
            if item["status"] != "PENDING_REVIEW":
                return
            item["status"] = "UNDER_INVESTIGATION"
        elif action == "resolve":
            if item["status"] in OPEN_ESCALATIONS:
                raise TaskError("Approve or reject the reassignment first.")
            if item["status"] == "RESOLVED":
                return
            item["status"] = "RESOLVED"
        else:
            if item["status"] not in OPEN_ESCALATIONS or task["status"] != LOOP:
                raise TaskError("This escalation has already been decided.")
            loop = task["loop"]
            if action == "approve":
                department = db.get(Department, department_id or "")
                allowed = {d.department_id for d in capable_departments(db, task)} | {task["department_id"]}
                if department is None or not department.is_active or department.department_id not in allowed:
                    raise TaskError("That department cannot take this task.", 422)
                owner = _owner_for(
                    db,
                    department.department_id,
                    owner_user_id,
                    category_id=task.get("category_id"),
                    location_id=db.get(Ticket, task["ticket_id"]).location_id
                    if db.get(Ticket, task["ticket_id"]) else None,
                )
                task.update(department_id=department.department_id, department=department.department_name,
                            owner_user_id=owner.user_id if owner else None,
                            owner_label=owner.full_name if owner else f"{department.department_name} - Duty Officer")
                item["status"] = "REASSIGNMENT_APPROVED"
                entry["assigned_to"] = department.department_name
            else:
                item["status"] = "TRANSFER_REJECTED"
            task.update(status=loop["status_before"], loop=None, trail=[task["department_id"]],
                        loop_reset_at=_now().isoformat(), updated_at=_now().isoformat())
        item["interventions"].append(entry)
        kind = "SENIOR_INTERVENTION" if action in {"approve", "reject"} else "ESCALATION_UPDATED"
        _event(events, kind, actor, f"{task['title']}: escalation {item['status']} ({task['department']}). {remarks}".strip(),
               task, alert_id=f"LOOP-{escalation_id}", escalation_id=escalation_id)

    return _mutate(db, ticket, change, actor=actor)


def resolve_loop(db: Session, ticket: Ticket, task_id: str, *, department_id: str, note: str, actor: User,
                 owner_user_id: str | None = None) -> dict[str, Any]:
    """Shortcut: approve the open escalation of a locked task."""
    task = find_task(load(ticket.ticket_id), task_id)
    if task["status"] != LOOP:
        raise TaskError("This task is not waiting for a loop decision.")
    return decide_escalation(db, ticket, task["loop"]["escalation_id"], "approve", remarks=note, actor=actor,
                             department_id=department_id, owner_user_id=owner_user_id)


# --- Overdue ------------------------------------------------------------------------------
def is_overdue(task: dict[str, Any], now: datetime | None = None) -> bool:
    if task["status"] in _DONE | {DRAFT, BLOCKED}:
        return False
    return datetime.fromisoformat(task["deadline"]) < (now or _now())


def reopen(db: Session, ticket: Ticket, task_id: str, *, reason: str, actor: User) -> dict[str, Any]:
    """Send a completed task back. The Parent Department or a senior officer may do this."""
    if actor.role == "department" and actor.department_id != parent_case.parent_department_id(ticket, load(ticket.ticket_id)):
        raise TaskError("Only the Parent Department or a senior officer can reopen a task.", 403)
    if len(reason.strip()) < 5:
        raise TaskError("Give the reason for reopening.", 422)
    if ticket.status in RESOLVED_STATUSES:
        raise TaskError("Reopen the grievance first.")

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        task = find_task(doc, task_id)
        if task["status"] != COMPLETED:
            raise TaskError("Only a completed task can be reopened.")
        task.update(status=READY, completed_at=None, verified_by=None, updated_at=_now().isoformat())
        if doc.get("parent"):
            doc["parent"]["closure"] = None
        _event(events, "TASK_REOPENED", actor, f"{task['title']} reopened. {reason.strip()}", task,
               status_from=COMPLETED, status_to=READY, became_ready=True)

    return _mutate(db, ticket, change, actor=actor)


def _escalation_due(task: dict[str, Any], now: datetime) -> str | None:
    """The deadline that has just been missed at the task's current level, if any."""
    record = task.get("escalation") or {}
    if record.get("needs_human") or not is_overdue(task, now):
        return None
    due = record.get("due_at") or task["deadline"]
    return due if datetime.fromisoformat(due) < now else None


def _escalate_task(db: Session, events: list[dict], task: dict[str, Any], due: str, now: datetime) -> None:
    """Duty Officer -> Supervisor -> Senior Officer -> a person. One step per missed deadline."""
    from app.services import escalation as ladder

    record = task.get("escalation") or {"level": 1, "history": [], "needs_human": False,
                                        "owner_user_id": task["owner_user_id"], "owner_label": task["owner_label"]}
    level = record["level"]
    previous = {"level": level, "owner_label": record["owner_label"], "deadline": due}
    top_level = ladder.level_count(db, task["department_id"])
    if level >= top_level:
        record.update(needs_human=True, history=[*record["history"], {**previous, "at": now.isoformat(), "outcome": "HUMAN"}])
        task["escalation"] = record
        _event(events, "TASK_NEEDS_HUMAN", None,
               f"{task['title']}: the {ladder.level_name(db, task['department_id'], level)} deadline was missed. A person must decide what happens next.",
               task, previous=previous, new_owner_id=record["owner_user_id"])
        return
    owner = ladder._find_owner(db, SimpleNamespace(department_id=task["department_id"]), level + 1)
    label = f"{ladder.level_name(db, task['department_id'], level + 1)}: {owner.full_name if owner else 'not yet appointed'}"
    deadline = (now + ladder.configured_level_window(db, task["department_id"], level + 1)).isoformat()
    record.update(level=level + 1, owner_user_id=owner.user_id if owner else None, owner_label=label, due_at=deadline,
                  history=[*record["history"], {**previous, "at": now.isoformat(), "outcome": label}])
    task["escalation"] = record
    _event(events, "TASK_ESCALATED", None,
           f"{task['title']} escalated to {label}. Previous owner: {previous['owner_label']}. New deadline {deadline[:16]}.",
           task, previous=previous, new_owner_id=record["owner_user_id"], new_deadline=deadline)


def process_overdue(db: Session, *, now: datetime | None = None, escalate: bool = True) -> int:
    """Flag each missed deadline once, escalate it one level, and tell the people concerned."""
    now = now or _now()
    flagged = 0
    for doc in all_workflows():
        due = [t["task_id"] for t in doc["tasks"]
               if (is_overdue(t, now) and t["overdue_flagged"] != t["deadline"]) or (escalate and _escalation_due(t, now))]
        ticket = db.get(Ticket, doc["_id"]) if due else None
        if ticket is None:
            continue

        def change(current: dict[str, Any], events: list[dict], due: list[str] = due) -> None:
            for task in current["tasks"]:
                if task["task_id"] not in due:
                    continue
                if is_overdue(task, now) and task["overdue_flagged"] != task["deadline"]:
                    task["overdue_flagged"] = task["deadline"]
                    _event(events, "TASK_OVERDUE", None, f"{task['title']} ({task['department']}) missed its deadline.", task)
                missed = _escalation_due(task, now) if escalate else None
                if missed:
                    _escalate_task(db, events, task, missed, now)

        _mutate(db, ticket, change, actor=None)
        flagged += len(due)
    _flag_parent_breaches(db, now)
    return flagged


def _flag_parent_breaches(db: Session, now: datetime) -> None:
    """The grievance's own deadline, separate from the task deadlines. Flagged once."""
    for doc in all_workflows():
        record = doc.get("parent") or {}
        deadline = record.get("sla_deadline")
        if not deadline or record.get("breach_flagged") or datetime.fromisoformat(deadline) >= now:
            continue
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ticket.status in RESOLVED_STATUSES:
            continue

        def change(current: dict[str, Any], events: list[dict]) -> None:
            if not current["parent"].get("breach_flagged"):
                current["parent"]["breach_flagged"] = now.isoformat()
                _event(events, "PARENT_SLA_BREACHED", None,
                       f"Grievance {current['_id']} has passed its overall resolution deadline.")

        _mutate(db, ticket, change, actor=None)


# --- Parent grievance ---------------------------------------------------------------------
def required_tasks(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [t for t in (doc or {}).get("tasks", []) if t["status"] != CANCELLED]


def has_incomplete_tasks(ticket_id: str) -> bool:
    doc = load(ticket_id)
    open_escalation = any(e["status"] in OPEN_ESCALATIONS for e in (doc or {}).get("escalations", []))
    return open_escalation or any(t["status"] != COMPLETED for t in required_tasks(doc))


def has_department(ticket_id: str, department_id: str | None) -> bool:
    """Coordinates the grievance, holds a task, or has been asked to take one."""
    doc = load(ticket_id) or {}
    if department_id and (doc.get("parent") or {}).get("department_id") == department_id:
        return True
    for task in doc.get("tasks", []):
        if task["department_id"] == department_id:
            return True
        if any(t.get("transfer_id") == task["pending_transfer"] and t["to_department_id"] == department_id
               for t in task["transfers"] if task["pending_transfer"]):
            return True
    return False


def overall_status(ticket: Ticket, doc: dict[str, Any] | None) -> str:
    tasks = required_tasks(doc)
    if ticket.status in RESOLVED_STATUSES:
        return "RESOLVED"
    if any(t["status"] == LOOP for t in tasks):
        return "AWAITING_SENIOR_REVIEW"
    if (tasks and all(t["status"] == COMPLETED for t in tasks) and parent_case.needs_approval(doc)
            and not parent_case.is_approved(ticket, doc)):
        return "AWAITING_PARENT_APPROVAL"
    if any(t["status"] in {IN_PROGRESS, UNDER_REVIEW} for t in tasks):
        return "IN_PROGRESS"
    if any(t["status"] == COMPLETED for t in tasks):
        return "PARTIALLY_COMPLETED"
    return "AWAITING_DEPARTMENT" if tasks else "OPEN"


def resolve_if_complete(db: Session, ticket: Ticket, *, actor: User) -> bool:
    """When the last required task completes, propose resolution to the citizen through the gateway."""
    doc = load(ticket.ticket_id)
    tasks = required_tasks(doc)
    if not tasks or has_incomplete_tasks(ticket.ticket_id) or ticket.status in RESOLVED_STATUSES:
        return False
    if parent_case.needs_approval(doc) and not parent_case.is_approved(ticket, doc):
        return False  # the Parent Department approves the consolidated result
    from app.agents.action.agent import ToolGatewayError, execute_tool

    try:
        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket.ticket_id, "status": "RESOLVED_PENDING_CITIZEN",
                    "resolution_text": ((doc.get("parent") or {}).get("closure") or {}).get("note")
                    or "All departmental tasks completed: " + "; ".join(f"{t['title']} ({t['department']})" for t in tasks)},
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
def blocked_reason(pending: list[dict[str, Any]]) -> str | None:
    if not pending:
        return None
    return "Waiting for " + ", ".join(f"{p['department']} to complete {p['task_id']}" for p in pending) + "."


def dependency_graph(doc: dict[str, Any] | None) -> dict[str, Any]:
    tasks = (doc or {}).get("tasks", [])
    return {"nodes": [{k: t[k] for k in ("task_id", "title", "department", "status")} for t in tasks],
            "edges": [{"from": d, "to": t["task_id"]} for t in tasks for d in t["depends_on"]]}


def staff_view(db: Session, ticket: Ticket) -> dict[str, Any]:
    doc = load(ticket.ticket_id) or {"version": 0, "tasks": [], "events": []}
    tasks = []
    for task in doc["tasks"]:
        pending = waiting_on(doc, task)
        tasks.append({
            **task,
            "blocked_reason": blocked_reason(pending),
            "overdue": is_overdue(task),
            "transfer_options": [{"department_id": d.department_id, "department": d.department_name} for d in capable_departments(db, task)],
        })
    return {
        "ticket_id": ticket.ticket_id,
        "summary": ticket.summary_en,
        "overall_status": overall_status(ticket, doc),
        "version": doc["version"],
        "tasks": tasks,
        "events": doc["events"],
        "escalations": doc.get("escalations", []),
        "notifications": doc.get("notifications", []),
    }


def citizen_view(ticket: Ticket) -> dict[str, Any]:
    """Departments and progress only: no officers, notes, reasons or transfer history."""
    doc = load(ticket.ticket_id)
    tasks = [t for t in required_tasks(doc) if t["status"] != DRAFT]
    record = (doc or {}).get("parent") or {}
    finished = sum(t["status"] == COMPLETED for t in tasks)
    lead = record.get("department") or ticket.department
    timeline = [{"at": ticket.created_at.isoformat() if ticket.created_at else None, "text": "Complaint registered"}]
    timeline += [{"at": t["completed_at"], "text": f"{t['title']} completed"} for t in tasks if t["completed_at"]]
    resolved = ticket.status in RESOLVED_STATUSES
    if resolved and ticket.resolved_at:
        timeline.append({"at": ticket.resolved_at.isoformat(), "text": "Resolution reported"})
    closure = record.get("closure") or {}
    deadline = record.get("sla_deadline") or (ticket.sla_deadline.isoformat() if ticket.sla_deadline else None)
    return {
        "coordinating_department": lead,
        "expected_by": deadline,
        "progress_percent": 100 if resolved else round(100 * finished / len(tasks)) if tasks else 0,
        "timeline": sorted(timeline, key=lambda e: e["at"] or ""),
        "final_resolution": closure.get("note") if resolved else None,
        "ticket_id": ticket.ticket_id,
        "overall_status": overall_status(ticket, doc),
        "completed": finished,
        "total": len(tasks),
        "tasks": [
            {
                "title": t["title"],
                "department": t["department"],
                "status": {COMPLETED: "COMPLETED", IN_PROGRESS: "IN_PROGRESS", UNDER_REVIEW: "IN_PROGRESS", BLOCKED: "WAITING"}.get(t["status"], "PENDING"),
                "deadline": t.get("deadline"),
                "waiting_for": [p["department"] for p in waiting_on(doc, t)],
            }
            for t in tasks
        ],
    }


from app.services import parent_case, work_order_bridge  # noqa: E402 - these modules use each other
