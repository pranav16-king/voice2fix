"""Extension 03: departmental task endpoints. Every permission is decided here, on the server."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.audit import log_human_audit
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, get_current_user, require_admin, require_department_or_staff, require_sensitive_access, require_staff
from app.db.models import Department, DepartmentHierarchyPolicy, OfficerRoutingProfile, Ticket, User
from app.services import parent_case
from app.services import tasks as service
from app.services.routing import officer_recommendations, update_officer_profile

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
    evidence_url: str = Field(default="", max_length=500, pattern=r"^($|https?://|/)")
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


class OfficerRoutingUpdate(BaseModel):
    availability: Literal["AVAILABLE", "BUSY", "OFF_DUTY", "LEAVE"] | None = None
    max_active_tasks: int | None = Field(default=None, ge=1, le=100)
    skill_category_ids: list[str] | None = Field(default=None, max_length=100)
    jurisdiction_ids: list[str] | None = Field(default=None, max_length=100)


class HierarchyLevel(BaseModel):
    label: str = Field(min_length=2, max_length=80)
    role: Literal["department", "officer", "supervisor", "sensitive_cell", "admin"]
    user_ids: list[str] = Field(default_factory=list, max_length=20)
    response_hours: int = Field(default=24, ge=1, le=720)


class DepartmentHierarchyUpdate(BaseModel):
    levels: list[HierarchyLevel] = Field(min_length=1, max_length=8)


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
    elif (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise _forbid("Restricted case.")
    return ticket


def _view(db: Session, ticket: Ticket, user: User) -> dict[str, Any]:
    if user.role == "citizen":
        return service.citizen_view(ticket)
    data = service.staff_view(db, ticket)
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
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


@router.get("/grievances/{ticket_id}/replay")
def replay_workflow(ticket_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    _ticket(db, ticket_id, user)
    result = _run(lambda: service.replay(ticket_id))
    if user.role == "department":
        department = db.get(Department, user.department_id) if user.department_id else None
        department_name = department.department_name if department else ""
        source_events = {event.get("event_id"): event for event in result["events"]}
        visible_event_ids: set[str] = set()
        for snapshot in result["snapshots"]:
            state = snapshot.get("state") or {}
            visible_tasks = [task for task in state.get("tasks", []) if task.get("department_id") == user.department_id]
            visible_ids = {task["task_id"] for task in visible_tasks}
            for task in visible_tasks:
                task["depends_on"] = [dependency for dependency in task.get("depends_on", []) if dependency in visible_ids]
            state["tasks"] = visible_tasks
            state["escalations"] = [
                escalation for escalation in state.get("escalations", [])
                if escalation.get("current_department_id") == user.department_id
                or (department_name and escalation.get("current_department") == department_name)
            ]
            snapshot["state"] = state
            visible_for_version = [event_id for event_id in snapshot.get("event_ids", [])
                                   if source_events.get(event_id, {}).get("task_id") in visible_ids]
            snapshot["event_ids"] = visible_for_version
            visible_event_ids.update(visible_for_version)
        result["events"] = [event for event in result["events"] if event.get("event_id") in visible_event_ids]
        result["visibility_scope"] = {"department_id": user.department_id, "filtered": True}
        result["chain_check_scope"] = "original_unfiltered_record"
        result["history_note"] = (result.get("history_note") or "") + " Department view contains only this department's task history."
    else:
        result["visibility_scope"] = {"role": user.role, "filtered": False}
    return result


@router.get("/grievances/{ticket_id}/copilot")
def officer_copilot(ticket_id: str, user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    doc = service.load(ticket_id) or {"tasks": [], "events": []}
    tasks = [task for task in doc.get("tasks", []) if user.role != "department" or task.get("department_id") == user.department_id]
    now = datetime.now(timezone.utc)
    overdue = [task for task in tasks if service.is_overdue(task)]
    blocked = [task for task in tasks if task.get("status") == service.BLOCKED]
    pending_transfer = [task for task in tasks if task.get("pending_transfer")]
    actions: list[dict[str, Any]] = []
    for task in overdue[:3]:
        actions.append({"priority": "HIGH", "task_id": task["task_id"], "action": "Review overdue task and record a status or escalation decision.", "reason": f"Deadline was {task.get('deadline') or 'missed'}."})
    for task in pending_transfer[:3]:
        actions.append({"priority": "HIGH", "task_id": task["task_id"], "action": "Accept or reject the pending department hand-off.", "reason": "Current department remains accountable until the receiving department accepts."})
    for task in blocked[:3]:
        names = [service.find_task(doc, dep)["title"] for dep in task.get("depends_on", []) if any(row.get("task_id") == dep for row in doc.get("tasks", []))]
        actions.append({"priority": "MEDIUM", "task_id": task["task_id"], "action": "Check prerequisite completion or revise the dependency with an authorized decision.", "reason": "Waiting on: " + (", ".join(names) or "a prerequisite task")})
    if not actions:
        open_tasks = [task for task in tasks if task.get("status") not in {service.COMPLETED, service.CANCELLED}]
        if open_tasks:
            actions.append({"priority": "MEDIUM", "task_id": open_tasks[0]["task_id"], "action": "Review the next open task and record progress or evidence.", "reason": f"Current status: {open_tasks[0].get('status', 'unknown')}."})
    restricted = bool(ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES
    summary = "Restricted grievance; review the authorized case record." if restricted else (ticket.summary_en or ticket.category or "Civic grievance")
    return {
        "ticket_id": ticket_id,
        "generated_at": now.isoformat(),
        "mode": "LOCAL_RULE_BASED_READ_ONLY",
        "summary": summary,
        "case_facts": {"status": ticket.status, "category": ticket.category, "priority": ticket.priority_band, "task_count_visible": len(tasks), "overdue_count": len(overdue), "blocked_count": len(blocked), "pending_hand_off_count": len(pending_transfer)},
        "next_actions": actions,
        "explanation": "Suggestions are derived from recorded deadlines, task dependencies, transfer state, and grievance status. The copilot does not change assignments or case state.",
        "human_decision_required": True,
    }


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
    owner_user_id: str | None = Field(default=None, max_length=64)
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
    _run(lambda: parent_case.reassign_parent(
        db, ticket, body.department_id, owner_user_id=body.owner_user_id,
        reason=body.reason, actor=user,
    ))
    return _run(lambda: parent_case.detail(db, ticket, user))


@router.get("/tasks/mine")
def my_tasks(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    """The officer's work list, including incoming hand-offs awaiting their department."""
    items = []
    for doc in service.all_workflows():
        for task in doc["tasks"]:
            pending_transfer = next((transfer for transfer in task.get("transfers", [])
                                     if transfer.get("transfer_id") == task.get("pending_transfer")
                                     and transfer.get("status") == "PENDING"), None)
            incoming_transfer = bool(
                user.role == "department" and pending_transfer
                and pending_transfer.get("to_department_id") == user.department_id
            )
            mine = (
                bool(user.department_id) and (task["department_id"] == user.department_id or incoming_transfer)
                if user.role == "department"
                else task["status"] == service.LOOP
                or (task.get("escalation") or {}).get("owner_user_id") == user.user_id
            )
            if not mine or task["status"] in {service.COMPLETED, service.CANCELLED}:
                continue
            ticket = db.get(Ticket, doc["_id"])
            if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES):
                continue
            pending = service.waiting_on(doc, task)
            items.append({"task_id": task["task_id"], "ticket_id": doc["_id"], "title": task["title"],
                          "department": task["department"], "status": task["status"], "deadline": task["deadline"],
                          "waiting_for": [p["department"] for p in pending],
                          "escalation_level": (task.get("escalation") or {}).get("level", 0),
                          "needs_human": bool((task.get("escalation") or {}).get("needs_human")),
                          "transfer_options": [
                              {"department_id": department.department_id, "department": department.department_name}
                              for department in service.capable_departments(db, task)
                          ] if user.role == "department" and not incoming_transfer else [],
                          "pending_transfer_id": pending_transfer.get("transfer_id") if pending_transfer else None,
                          "incoming_transfer": incoming_transfer,
                          "transfer_from": pending_transfer.get("from_department") if incoming_transfer else None,
                          "transfer_reason": pending_transfer.get("reason") if incoming_transfer else None,
                          "transfer_target": pending_transfer.get("to_department") if incoming_transfer else None})
    return {"tasks": sorted(items, key=lambda i: i["deadline"])}


@router.get("/tasks/loops")
def loop_alerts(user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    items = []
    for doc in service._flows().find({"tasks.status": service.LOOP}):
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES):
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
        if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES):
            continue
        overall = service.overall_status(ticket, doc)
        for task in doc["tasks"]:
            incoming = bool(user.department_id) and any(
                t.get("transfer_id") == task["pending_transfer"] and t["to_department_id"] == user.department_id
                for t in task["transfers"]
            ) if task["pending_transfer"] else False
            if user.role == "department" and (not user.department_id or (task["department_id"] != user.department_id and not incoming)):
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
def officers(
    department_id: str,
    category_id: str | None = None,
    location_id: str | None = None,
    _user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if _user.role == "department" and _user.department_id != department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Department access denied.")
    members = db.query(User).filter(User.role == "department").all()
    recommendation = officer_recommendations(
        db, department_id, category_id=category_id, location_id=location_id
    )
    eligible = {row["user_id"]: row for row in recommendation["candidates"]}
    excluded = {row["user_id"]: row["reason"] for row in recommendation["excluded_candidates"]}
    rows = []
    for member in members:
        if not member.is_active or member.department_id != department_id:
            continue
        profile = db.get(OfficerRoutingProfile, member.user_id)
        details = eligible.get(member.user_id)
        rows.append({
            "user_id": member.user_id,
            "name": member.full_name,
            "availability": str(profile.availability if profile else "AVAILABLE").upper(),
            "active_task_count": recommendation["active_task_counts"].get(member.user_id, 0),
            "max_active_tasks": details.get("max_active_tasks") if details else int(profile.max_active_tasks if profile else 8),
            "skill_category_ids": list(profile.skill_category_ids_json or []) if profile else [],
            "jurisdiction_ids": list(profile.jurisdiction_ids_json or []) if profile else [],
            "eligible": details is not None,
            "reason": details.get("decision_factors") if details else excluded.get(member.user_id, "Not eligible for this assignment."),
        })
    return {"officers": sorted(rows, key=lambda row: str(row["name"]).casefold()), "recommendation": recommendation}


@router.put("/admin/officers/{user_id}/routing-profile")
def update_officer_routing_profile(
    user_id: str,
    body: OfficerRoutingUpdate,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Officer not found.")
    try:
        profile = update_officer_profile(
            db,
            user=target,
            availability=body.availability,
            max_active_tasks=body.max_active_tasks,
            skill_category_ids=body.skill_category_ids,
            jurisdiction_ids=body.jurisdiction_ids,
            updated_by=actor.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    log_human_audit(
        db,
        actor_id=actor.user_id,
        action="OFFICER_ROUTING_PROFILE_UPDATED",
        reasoning=f"Updated availability and assignment eligibility for {target.user_id}.",
        output_ref=target.user_id,
    )
    db.commit()
    return {
        "user_id": profile.user_id,
        "department_id": profile.department_id,
        "availability": profile.availability,
        "max_active_tasks": profile.max_active_tasks,
        "skill_category_ids": list(profile.skill_category_ids_json or []),
        "jurisdiction_ids": list(profile.jurisdiction_ids_json or []),
        "updated_by": profile.updated_by,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


@router.get("/departments/{department_id}/hierarchy")
def get_department_hierarchy(
    department_id: str,
    actor: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if actor.role == "department" and actor.department_id != department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Department access denied.")
    department = db.get(Department, department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=404, detail="Department not found.")
    rows = db.query(DepartmentHierarchyPolicy).filter(
        DepartmentHierarchyPolicy.department_id == department_id,
        DepartmentHierarchyPolicy.active == True,  # noqa: E712
    ).order_by(DepartmentHierarchyPolicy.version.desc()).all()
    current = rows[0] if rows else None
    if current is None:
        return {
            "department_id": department_id,
            "version": 0,
            "levels": [
                {"label": "Duty Officer", "role": "department", "user_ids": [], "response_hours": 24},
                {"label": "Supervisor", "role": "supervisor", "user_ids": [department.supervisor_id] if department.supervisor_id else [], "response_hours": 24},
                {"label": "Senior Officer", "role": "admin", "user_ids": [], "response_hours": 24},
            ],
            "source": "DEFAULT_COMPATIBILITY_POLICY",
        }
    return {"department_id": department_id, "version": current.version, "levels": list(current.levels_json or []),
            "updated_by": current.updated_by, "source": "VERSIONED_DEPARTMENT_POLICY"}


@router.put("/admin/departments/{department_id}/hierarchy")
def update_department_hierarchy(
    department_id: str,
    body: DepartmentHierarchyUpdate,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    department = db.get(Department, department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=404, detail="Department not found.")
    current = db.query(DepartmentHierarchyPolicy).filter(
        DepartmentHierarchyPolicy.department_id == department_id,
        DepartmentHierarchyPolicy.active == True,  # noqa: E712
    ).order_by(DepartmentHierarchyPolicy.version.desc()).first()
    levels = [item.model_dump() for item in body.levels]
    seen: set[str] = set()
    for level in levels:
        label = str(level["label"]).strip().casefold()
        if label in seen:
            raise HTTPException(status_code=422, detail="Hierarchy level labels must be unique.")
        seen.add(label)
        for user_id in level["user_ids"]:
            member = db.get(User, user_id)
            if member is None or not member.is_active:
                raise HTTPException(status_code=422, detail=f"Hierarchy user '{user_id}' is missing or inactive.")
            if level["role"] in {"department", "officer"} and (
                member.role != "department" or member.department_id != department_id
            ):
                raise HTTPException(status_code=422, detail=f"User '{user_id}' is not an active officer in this department.")
            if level["role"] not in {"department", "officer"} and member.role != level["role"]:
                raise HTTPException(status_code=422, detail=f"User '{user_id}' does not match hierarchy role '{level['role']}'.")
    version = (current.version + 1) if current else 1
    if current is not None:
        current.active = False
    saved = DepartmentHierarchyPolicy(
        hierarchy_id=f"{department_id}:v{version}",
        department_id=department_id,
        version=version,
        levels_json=levels,
        active=True,
        updated_by=actor.user_id,
    )
    db.add(saved)
    log_human_audit(
        db,
        actor_id=actor.user_id,
        action="DEPARTMENT_HIERARCHY_VERSION_CREATED",
        reasoning=f"Created hierarchy version {version} for department {department_id}.",
        rule_applied=f"hierarchy:{department_id}:v{version}",
    )
    db.commit()
    return {"department_id": department_id, "version": version, "levels": levels, "updated_by": actor.user_id}


@router.get("/admin/departments/{department_id}/hierarchy/history")
def department_hierarchy_history(
    department_id: str,
    _actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(DepartmentHierarchyPolicy).filter(
        DepartmentHierarchyPolicy.department_id == department_id
    ).order_by(DepartmentHierarchyPolicy.version.desc()).all()
    return {"department_id": department_id, "versions": [
        {"version": row.version, "active": row.active, "levels": list(row.levels_json or []),
         "updated_by": row.updated_by, "created_at": row.created_at.isoformat() if row.created_at else None}
        for row in rows
    ]}


@router.post("/admin/departments/{department_id}/hierarchy/rollback/{version}")
def rollback_department_hierarchy(
    department_id: str,
    version: int,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    previous = db.query(DepartmentHierarchyPolicy).filter(
        DepartmentHierarchyPolicy.department_id == department_id,
        DepartmentHierarchyPolicy.version == version,
    ).first()
    if previous is None:
        raise HTTPException(status_code=404, detail="Hierarchy version not found.")
    return update_department_hierarchy(
        department_id,
        DepartmentHierarchyUpdate(levels=[HierarchyLevel(**level) for level in previous.levels_json or []]),
        actor,
        db,
    )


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
        if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES):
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
