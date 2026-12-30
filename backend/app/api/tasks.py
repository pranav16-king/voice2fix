"""Extension 03: departmental task endpoints. Every permission is decided here, on the server."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, get_current_user, require_department_or_staff, require_sensitive_access, require_staff
from app.db.models import Ticket, User
from app.services import parent_case
from app.services import tasks as service

router = APIRouter(prefix="/api", tags=["departmental-tasks"])


class TaskSpec(BaseModel):
    key: str | None = Field(default=None, max_length=64)
    category_id: str | None = Field(default=None, max_length=16)
    title: str | None = Field(default=None, max_length=160)
    description: str = Field(default="", max_length=1000)
    department_id: str = Field(min_length=2, max_length=32)
    owner_user_id: str | None = Field(default=None, max_length=64)
    sla_days: int | None = Field(default=None, ge=1, le=365)
    priority: str | None = Field(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    requires_evidence: bool = False
    depends_on: list[str] = Field(default_factory=list, max_length=20)


class CreateTasks(BaseModel):
    tasks: list[TaskSpec] = Field(min_length=1, max_length=20)
    draft: bool = False


class StatusChange(BaseModel):
    status: str = Field(min_length=2, max_length=32)
    note: str = Field(default="", max_length=500)
    evidence_url: str = Field(default="", max_length=500)
    expected_version: int | None = None


class Completion(BaseModel):
    note: str = Field(min_length=5, max_length=500)
    evidence_url: str = Field(default="", max_length=500, pattern=r"^($|https?://|/)")


class Verification(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=500)


class Progress(BaseModel):
    note: str = Field(min_length=10, max_length=500)
    evidence_url: str = Field(default="", max_length=500, pattern=r"^($|https?://|/)")


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    priority: str | None = Field(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    deadline: datetime | None = None
    owner_user_id: str | None = Field(default=None, max_length=64)
    requires_evidence: bool | None = None


class Cancellation(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class Answer(BaseModel):
    note: str = Field(default="", max_length=500)


class Decision(BaseModel):
    remarks: str = Field(default="", max_length=500)
    department_id: str | None = Field(default=None, max_length=32)
    owner_user_id: str | None = Field(default=None, max_length=64)


class Dependencies(BaseModel):
    depends_on: list[str] = Field(max_length=20)
    reason: str = Field(default="", max_length=500)


class Transfer(BaseModel):
    department_id: str = Field(min_length=2, max_length=32)
    reason: str = Field(min_length=5, max_length=500)
    owner_user_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=64)
    description: str = Field(default="", max_length=1000)


class Intervention(BaseModel):
    department_id: str = Field(min_length=2, max_length=32)
    note: str = Field(min_length=5, max_length=500)
    owner_user_id: str | None = Field(default=None, max_length=64)


def _forbid(message: str = "Not authorized for this grievance.") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def _ticket(db: Session, ticket_id: str, user: User) -> Ticket:
    """Visibility of a grievance's workflow."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    if user.role == "citizen":
        if ticket.user_id != user.user_id:
            raise _forbid()
    elif user.role == "department":
        if not user.department_id or (
            ticket.department_id != user.department_id and not service.has_department(ticket_id, user.department_id)
        ):
            raise _forbid()
    elif (ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES:
        raise _forbid("Restricted case.")
    return ticket


def _view(db: Session, ticket: Ticket, user: User) -> dict[str, Any]:
    if user.role == "citizen":
        return service.citizen_view(ticket)
    data = service.staff_view(db, ticket)
    if (ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES:
        data["summary"] = "[Restricted case]"
    return data


def _task_context(db: Session, task_id: str, user: User) -> tuple[Ticket, dict[str, Any]]:
    ticket_id = service.ticket_id_for_task(task_id)
    ticket = _ticket(db, ticket_id, user)
    return ticket, service.find_task(service.load(ticket_id), task_id)


def _own_task(user: User, task: dict[str, Any]) -> None:
    """A department officer acts only on tasks their department currently holds."""
    if user.role == "department" and task["department_id"] != user.department_id:
        raise _forbid("This task belongs to another department.")


def _run(action):
    try:
        return action()
    except service.TaskError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


@router.get("/grievances/{ticket_id}/tasks")
def list_tasks(ticket_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return _view(db, _ticket(db, ticket_id, user), user)


@router.get("/grievances/{ticket_id}/tasks/suggestions")
def suggestions(ticket_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"suggestions": service.suggest(db, _ticket(db, ticket_id, user))}


@router.post("/grievances/{ticket_id}/tasks", status_code=status.HTTP_201_CREATED)
def create(ticket_id: str, body: CreateTasks, user: User = Depends(require_department_or_staff),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    if user.role == "department" and (not user.department_id or user.department_id not in {
            ticket.department_id, parent_case.parent_department_id(ticket, service.load(ticket_id))}):
        raise _forbid("Only the department that owns the grievance, or staff, can create tasks.")
    _run(lambda: service.create_tasks(db, ticket, [s.model_dump() for s in body.tasks], actor=user, draft=body.draft))
    return _view(db, ticket, user)


class ParentChange(BaseModel):
    department_id: str = Field(min_length=2, max_length=32)
    reason: str = Field(min_length=5, max_length=500)


@router.get("/parent-cases")
def parent_cases(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"cases": parent_case.cases(db, user, sensitive_allowed=user.role in SENSITIVE_ROLES)}


@router.get("/parent-cases/{ticket_id}")
def parent_detail(ticket_id: str, user: User = Depends(require_department_or_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    return _run(lambda: parent_case.detail(db, ticket, user))


@router.post("/parent-cases/{ticket_id}/{action}")
def parent_action(ticket_id: str, action: Literal["approve-closure", "request-update", "escalate-task", "reopen-task"],
                  body: dict[str, str], user: User = Depends(require_department_or_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    note, task_id = str(body.get("note", ""))[:500], str(body.get("task_id", ""))[:80]
    if action == "approve-closure":
        _run(lambda: parent_case.approve_closure(db, ticket, note=note, actor=user))
    elif action == "reopen-task":
        _run(lambda: service.reopen(db, ticket, task_id, reason=note, actor=user))
    else:
        _run(lambda: parent_case.request_update(db, ticket, task_id, note=note, actor=user,
                                                escalate=action == "escalate-task"))
    return _run(lambda: parent_case.detail(db, ticket, user))


@router.put("/parent-cases/{ticket_id}/department")
def change_parent(ticket_id: str, body: ParentChange, user: User = Depends(require_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    _run(lambda: parent_case.reassign_parent(db, ticket, body.department_id, reason=body.reason, actor=user))
    return _run(lambda: parent_case.detail(db, ticket, user))


@router.get("/tasks/mine")
def my_tasks(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    """The officer's work list: open tasks for their department (staff: loops needing attention)."""
    items = []
    for doc in service.all_workflows():
        for task in doc["tasks"]:
            mine = (
                bool(user.department_id) and task["department_id"] == user.department_id
                if user.role == "department"
                else task["status"] == service.LOOP
                or (task.get("escalation") or {}).get("owner_user_id") == user.user_id
            )
            if not mine or task["status"] in {service.COMPLETED, service.CANCELLED}:
                continue
            ticket = db.get(Ticket, doc["_id"])
            if ticket is None or ((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES):
                continue
            pending = service.waiting_on(doc, task)
            items.append({"task_id": task["task_id"], "ticket_id": doc["_id"], "title": task["title"],
                          "department": task["department"], "status": task["status"], "deadline": task["deadline"],
                          "waiting_for": [p["department"] for p in pending],
                          "escalation_level": (task.get("escalation") or {}).get("level", 0),
                          "needs_human": bool((task.get("escalation") or {}).get("needs_human"))})
    return {"tasks": sorted(items, key=lambda i: i["deadline"])}


@router.get("/tasks/loops")
def loop_alerts(user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    items = []
    for doc in service._flows().find({"tasks.status": service.LOOP}):
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES):
            continue
        items += [{"ticket_id": doc["_id"], "task_id": t["task_id"], "title": t["title"], **t["loop"]}
                  for t in doc["tasks"] if t["status"] == service.LOOP]
    return {"loops": items}


_FILTERS = {
    "ready": lambda t: t["status"] in {service.READY, service.ASSIGNED},
    "blocked": lambda t: t["status"] == service.BLOCKED,
    "in_progress": lambda t: t["status"] in {service.IN_PROGRESS, service.UNDER_REVIEW},
    "completed": lambda t: t["status"] == service.COMPLETED,
    "overdue": lambda t: t["overdue"],
}


@router.get("/tasks/board")
def board(filter: str = "all", q: str = "", department_id: str = "", user: User = Depends(require_department_or_staff),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    """Department Coordination: every linked task the caller may see, with counts, filters and search."""
    rows = []
    for doc in service.all_workflows():
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES):
            continue
        overall = service.overall_status(ticket, doc)
        for task in doc["tasks"]:
            incoming = any(t.get("transfer_id") == task["pending_transfer"] and t["to_department_id"] == user.department_id
                           for t in task["transfers"]) if task["pending_transfer"] else False
            if user.role == "department" and task["department_id"] != user.department_id and not incoming:
                continue
            if department_id and task["department_id"] != department_id:
                continue
            pending = service.waiting_on(doc, task)
            rows.append({
                **{k: task[k] for k in ("task_id", "ticket_id", "title", "description", "department", "department_id",
                                        "owner_label", "priority", "status", "deadline", "depends_on")},
                "grievance_title": (ticket.summary_en or ticket.category or "")[:120],
                "grievance_status": overall,
                "blocked_reason": service.blocked_reason(pending),
                "overdue": service.is_overdue(task),
                "transfer_pending": bool(task["pending_transfer"]),
            })
    counts = {"total": len(rows), **{name: sum(map(test, rows)) for name, test in _FILTERS.items()}}
    if filter in _FILTERS:
        rows = [r for r in rows if _FILTERS[filter](r)]
    needle = q.strip().casefold()
    if needle:
        rows = [r for r in rows if any(needle in str(r[k]).casefold() for k in ("task_id", "ticket_id", "department", "owner_label"))]
    return {"counts": counts, "tasks": sorted(rows, key=lambda r: (not r["overdue"], r["deadline"]))}


@router.get("/tasks/officers")
def officers(department_id: str, _user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    members = db.query(User).filter(User.role == "department").all()
    return {"officers": sorted(({"user_id": u.user_id, "name": u.full_name} for u in members
                                if u.is_active and u.department_id == department_id), key=lambda o: o["name"])}


@router.post("/tasks/process-overdue")
def process_overdue_tasks(_user: User = Depends(require_sensitive_access), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"flagged": service.process_overdue(db)}


@router.get("/grievances/{ticket_id}/tasks/graph")
def graph(ticket_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    _ticket(db, ticket_id, user)
    return service.dependency_graph(service.load(ticket_id))


@router.post("/grievances/{ticket_id}/tasks/recalculate")
def recalculate(ticket_id: str, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    if service.load(ticket_id):
        _run(lambda: service._mutate(db, ticket, lambda _doc, _events: None, actor=user))
        service.resolve_if_complete(db, ticket, actor=user)
    return _view(db, ticket, user)


@router.get("/task-escalations")
def escalations(open_only: bool = False, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    items = []
    for doc in service.all_workflows():
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES):
            continue
        items += [e for e in doc["escalations"] if not open_only or e["status"] in service.OPEN_ESCALATIONS]
    return {"escalations": sorted(items, key=lambda e: e["created_at"], reverse=True)}


@router.post("/task-escalations/{escalation_id}/{action}")
def decide(escalation_id: str, action: Literal["review", "approve", "reject", "resolve"], body: Decision,
           user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, _run(lambda: service.ticket_id_for_escalation(escalation_id)), user)
    _run(lambda: service.decide_escalation(db, ticket, escalation_id, action, remarks=body.remarks, actor=user,
                                           department_id=body.department_id, owner_user_id=body.owner_user_id))
    return _view(db, ticket, user)


@router.post("/transfers/{transfer_id}/{action}")
def answer(transfer_id: str, action: Literal["accept", "reject"], body: Answer,
           user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    task_id = _run(lambda: service.task_id_for_transfer(transfer_id))
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    _run(lambda: service.answer_transfer(db, ticket, task_id, transfer_id, accept=action == "accept", note=body.note, actor=user))
    return _view(db, ticket, user)


@router.get("/tasks/{task_id}")
def task_detail(task_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    doc = service.load(ticket.ticket_id)
    return {
        "task": task,
        "depends_on": [service.find_task(doc, d) for d in task["depends_on"]],
        "required_by": [t["task_id"] for t in doc["tasks"] if task_id in t["depends_on"]],
        "transfers": task["transfers"],
        "history": [e for e in doc["events"] if e["task_id"] == task_id],
    }


@router.post("/tasks/{task_id}/status")
def change_status(task_id: str, body: StatusChange, user: User = Depends(require_department_or_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    _own_task(user, task)
    note = body.note
    if body.status.strip().upper() == service.COMPLETED and not note.strip():
        note = "Marked complete by the department."  # older callers send only the status
    _run(lambda: service.set_status(db, ticket, task_id, body.status, actor=user, note=note,
                                    evidence_url=body.evidence_url, expected_version=body.expected_version))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/complete")
def complete(task_id: str, body: Completion, user: User = Depends(require_department_or_staff),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    _own_task(user, task)
    _run(lambda: service.set_status(db, ticket, task_id, service.COMPLETED, actor=user, note=body.note,
                                    evidence_url=body.evidence_url))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/verify")
def verify(task_id: str, body: Verification, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    _run(lambda: service.verify(db, ticket, task_id, approve=body.approve, note=body.note, actor=user))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/cancel")
def cancel(task_id: str, body: Cancellation, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    _run(lambda: service.set_status(db, ticket, task_id, service.CANCELLED, actor=user, note=body.reason))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/progress")
def progress(task_id: str, body: Progress, user: User = Depends(require_department_or_staff),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    _own_task(user, task)
    _run(lambda: service.add_progress(db, ticket, task_id, note=body.note, evidence_url=body.evidence_url, actor=user))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/activate")
def activate(task_id: str, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    _run(lambda: service.activate(db, ticket, task_id, actor=user))
    return _view(db, ticket, user)


@router.patch("/tasks/{task_id}")
def update(task_id: str, body: TaskUpdate, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    changes = body.model_dump()
    if body.deadline:
        changes["deadline"] = (body.deadline if body.deadline.tzinfo else body.deadline.replace(tzinfo=timezone.utc)).isoformat()
    _run(lambda: service.update_details(db, ticket, task_id, changes, actor=user))
    return _view(db, ticket, user)


@router.get("/tasks/{task_id}/eligibility")
def eligibility(task_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    pending = service.waiting_on(service.load(ticket.ticket_id), task)
    return {"task_id": task_id, "can_start": not pending and task["status"] in {service.READY, service.ASSIGNED},
            "message": service.blocked_reason(pending) or "All dependencies completed."}


@router.put("/tasks/{task_id}/dependencies")
def change_dependencies(task_id: str, body: Dependencies, user: User = Depends(require_staff),
                        db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    removing = set(task["depends_on"]) - set(body.depends_on)
    if removing and (user.role not in {"supervisor", "admin"} or len(body.reason.strip()) < 5):
        raise _forbid("Removing a dependency needs a supervisor or administrator and a reason.")
    _run(lambda: service.set_dependencies(db, ticket, task_id, body.depends_on, actor=user, reason=body.reason))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/transfer")
def transfer_task(task_id: str, body: Transfer, user: User = Depends(require_department_or_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, task = _run(lambda: _task_context(db, task_id, user))
    replay = body.request_id and any(t.get("request_id") == body.request_id for t in task["transfers"])
    if not replay:
        _own_task(user, task)
    _run(lambda: service.transfer(db, ticket, task_id, to_department_id=body.department_id, reason=body.reason,
                                  actor=user, owner_user_id=body.owner_user_id, request_id=body.request_id))
    return _view(db, ticket, user)


@router.post("/tasks/{task_id}/intervention")
def intervene(task_id: str, body: Intervention, user: User = Depends(require_staff),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket, _task = _run(lambda: _task_context(db, task_id, user))
    _run(lambda: service.resolve_loop(db, ticket, task_id, department_id=body.department_id, note=body.note,
                                      actor=user, owner_user_id=body.owner_user_id))
    return _view(db, ticket, user)
