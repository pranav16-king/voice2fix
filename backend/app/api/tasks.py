"""Extension 03: departmental task endpoints. Every permission is decided here, on the server."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, get_current_user, require_department_or_staff, require_staff
from app.db.models import Ticket, User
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
    depends_on: list[str] = Field(default_factory=list, max_length=20)


class CreateTasks(BaseModel):
    tasks: list[TaskSpec] = Field(min_length=1, max_length=20)


class StatusChange(BaseModel):
    status: str = Field(min_length=2, max_length=32)
    note: str = Field(default="", max_length=500)
    expected_version: int | None = None


class Dependencies(BaseModel):
    depends_on: list[str] = Field(max_length=20)
    reason: str = Field(default="", max_length=500)


class Transfer(BaseModel):
    department_id: str = Field(min_length=2, max_length=32)
    reason: str = Field(min_length=5, max_length=500)
    owner_user_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=64)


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
    if user.role == "department" and (not user.department_id or ticket.department_id != user.department_id):
        raise _forbid("Only the department that owns the grievance, or staff, can create tasks.")
    _run(lambda: service.create_tasks(db, ticket, [s.model_dump() for s in body.tasks], actor=user))
    return _view(db, ticket, user)


@router.get("/tasks/mine")
def my_tasks(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    """The officer's work list: open tasks for their department (staff: loops needing attention)."""
    items = []
    for doc in service._flows().find({}):
        for task in doc["tasks"]:
            mine = (
                bool(user.department_id) and task["department_id"] == user.department_id
                if user.role == "department"
                else task["status"] == service.LOOP
            )
            if not mine or task["status"] in {service.COMPLETED, service.CANCELLED}:
                continue
            ticket = db.get(Ticket, doc["_id"])
            if ticket is None or ((ticket.sensitive or ticket.restricted) and user.role not in SENSITIVE_ROLES):
                continue
            pending = service.waiting_on(doc, task)
            items.append({"task_id": task["task_id"], "ticket_id": doc["_id"], "title": task["title"],
                          "department": task["department"], "status": task["status"], "deadline": task["deadline"],
                          "waiting_for": [p["department"] for p in pending]})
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
    _run(lambda: service.set_status(db, ticket, task_id, body.status, actor=user, note=body.note,
                                    expected_version=body.expected_version))
    return _view(db, ticket, user)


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
