"""One accountable Parent Department per grievance; execution departments keep their own tasks.

The grievance stays one ticket. Departmental tasks live in its workflow document (services.tasks),
and the parent record sits beside them. Counts and progress are computed on read, never stored.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.core.mongo_orm import Session
from app.db.models import CategoryMaster, Department, Ticket, User
from app.services import tasks as engine

logger = logging.getLogger(__name__)

SINGLE, ROOT_CAUSE, NODAL, FALLBACK, MANUAL = (
    "SINGLE_DEPARTMENT", "ROOT_CAUSE", "NODAL_AUTHORITY", "ROUTED_DEPARTMENT", "SENIOR_DECISION")


def parent_department_id(ticket: Ticket, doc: dict[str, Any] | None = None) -> str:
    """Every grievance has exactly one: the recorded parent, else the department it was routed to."""
    record = (doc or {}).get("parent")
    return (record or {}).get("department_id") or ticket.parent_department_id or ticket.department_id or ""


def _covers(department: Department, taluka: str) -> bool:
    areas = [str(a).casefold() for a in (department.jurisdictions_json or [])]
    return not areas or not taluka or taluka.casefold() in areas


def select_parent(db: Session, ticket: Ticket, work: list[dict[str, Any]]) -> tuple[Department | None, str, str]:
    """Choose the coordinating department from the root cause, never from list order or confidence.

    `work` holds {category_id, department_id} for each piece of work.
    """
    departments = list(dict.fromkeys(w["department_id"] for w in work)) or [ticket.department_id]
    if len(departments) == 1:
        return db.get(Department, departments[0]), SINGLE, "Only one department is involved."

    categories = {w["category_id"] for w in work if w.get("category_id")}
    scores: dict[str, int] = {}
    for item in work:
        cid = item.get("category_id")
        # a root cause is work that other detected work has to wait for
        holds_up = [other for other in categories if cid and cid in engine._WAITS_FOR.get(other, set())]
        if not holds_up:
            continue
        department = db.get(Department, item["department_id"])
        if department is None or not department.is_active or not _covers(department, ticket.broad_location_taluka):
            continue
        score = 3 + (2 if cid == ticket.category_id else 0)
        scores[item["department_id"]] = max(score, scores.get(item["department_id"], 0))
    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]):
        winner = db.get(Department, ranked[0][0])
        main = " and is the main reported problem" if ranked[0][1] > 3 else ""
        return winner, ROOT_CAUSE, f"{winner.department_name} owns the underlying cause that other work waits for{main}."

    nodal = db.get(Department, get_settings().parent_nodal_department_id)
    if nodal is not None and nodal.is_active and _covers(nodal, ticket.broad_location_taluka):
        return nodal, NODAL, "No single department clearly owns the cause, so the nodal authority coordinates."
    routed = db.get(Department, ticket.department_id)
    return routed, FALLBACK, "No nodal authority is configured, so the routed department coordinates."


def assign(db: Session, ticket: Ticket, doc: dict[str, Any], events: list[dict], actor: User | None) -> None:
    """Called inside a task update. Chooses once; only a single-department choice is ever revisited."""
    current = doc.get("parent")
    work = [t for t in engine.required_tasks(doc)]
    spread = len({t["department_id"] for t in work})
    if not work or (current and not (current["basis"] == SINGLE and spread > 1)):
        return
    department, basis, reason = select_parent(db, ticket, work)
    if department is None:
        return
    if current and current["department_id"] == department.department_id and current["basis"] == basis:
        return
    officer = engine._owner_for(db, department.department_id)
    deadline = ticket.sla_deadline
    doc["parent"] = {
        "department_id": department.department_id, "department": department.department_name,
        "officer_id": officer.user_id if officer else None,
        "officer": officer.full_name if officer else f"{department.department_name} - Duty Officer",
        "basis": basis, "reason": reason, "assigned_at": engine._now().isoformat(),
        # kept from the first assignment: moving a task or changing owner never resets the grievance SLA
        "sla_deadline": (current or {}).get("sla_deadline")
        or (engine_utc(deadline).isoformat() if deadline else None),
        "closure": (current or {}).get("closure"), "breach_flagged": (current or {}).get("breach_flagged"),
        "history": [*(current or {}).get("history", []),
                    *([{k: current[k] for k in ("department_id", "department", "basis", "assigned_at")}] if current else [])],
    }
    engine._event(events, "PARENT_ASSIGNED", actor,
                  f"Parent department: {department.department_name}. {reason}", None,
                  department_id=department.department_id)


def engine_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def sync_ticket(db: Session, ticket: Ticket, doc: dict[str, Any] | None) -> None:
    """Mirror the parent onto the ticket so it can be queried and backfilled."""
    wanted = parent_department_id(ticket, doc)
    if wanted and ticket.parent_department_id != wanted:
        ticket.parent_department_id = wanted
        db.add(ticket)
        db.commit()


# --- Submission ---------------------------------------------------------------------------
def on_submitted(db: Session, ticket_id: str) -> None:
    """Give a new grievance its parent, and split it when it spans several departments.

    Never fails the citizen's submission: an officer can still create the tasks by hand.
    """
    try:
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            return
        specs = engine.suggest(db, ticket)
        # an orchestrated grievance already has a task for each of its work orders
        mirrored = any(t.get("work_order_id") for t in (engine.load(ticket_id) or {}).get("tasks", []))
        automatic = (not mirrored and get_settings().parent_auto_orchestrate
                     and not (ticket.sensitive or ticket.restricted or ticket.identity_hiding))
        if automatic and len({s["department_id"] for s in specs}) > 1:
            engine.create_tasks(db, ticket, specs, actor=None)
        sync_ticket(db, ticket, engine.load(ticket_id))
    except Exception as exc:  # noqa: BLE001 - orchestration must not undo a confirmed submission
        logger.warning("Orchestration deferred for %s (%s).", ticket_id, type(exc).__name__)


def add_issue(db: Session, ticket: Ticket, category_id: str) -> None:
    """A second problem from the same submission becomes a task on the same grievance."""
    specs = engine.suggest(db, ticket)
    if category_id not in {s["category_id"] for s in specs}:
        row = db.get(CategoryMaster, category_id)
        specs.append({"key": category_id, "category_id": category_id, "title": row.subcategory or row.category,
                      "department_id": row.responsible_department_id, "sla_days": row.sla_days,
                      "description": f"Handle '{row.subcategory or row.category}' reported in {ticket.ticket_id}."})
    for spec in specs:
        spec["depends_on"] = sorted(engine._WAITS_FOR.get(spec["category_id"], set()) & {s["category_id"] for s in specs})
    existing = {t["category_id"]: t["task_id"] for t in engine.required_tasks(engine.load(ticket.ticket_id))}
    for spec in specs:
        spec["depends_on"] = [existing.get(d, d) for d in spec["depends_on"]]
    engine.create_tasks(db, ticket, [s for s in specs if s["category_id"] not in existing], actor=None) \
        if any(s["category_id"] not in existing for s in specs) else None
    sync_ticket(db, ticket, engine.load(ticket.ticket_id))


# --- Closure ------------------------------------------------------------------------------
def needs_approval(doc: dict[str, Any] | None) -> bool:
    """Several departments worked on it, so the parent confirms the consolidated result."""
    return bool(get_settings().parent_closure_approval_required and (doc or {}).get("parent")
                and len({t["department_id"] for t in engine.required_tasks(doc)}) > 1)


def is_approved(ticket: Ticket, doc: dict[str, Any] | None) -> bool:
    closure = ((doc or {}).get("parent") or {}).get("closure")
    # a citizen dispute reopens the grievance, which voids the earlier approval
    return bool(closure) and closure["reopen_count"] == int(ticket.reopen_count or 0)


def blocks_closure(ticket: Ticket) -> str | None:
    doc = engine.load(ticket.ticket_id)
    if needs_approval(doc) and not is_approved(ticket, doc):
        return f"'{ticket.ticket_id}' needs consolidated closure approval from {doc['parent']['department']}."
    return None


def _authorise(ticket: Ticket, doc: dict[str, Any] | None, actor: User) -> None:
    if actor.role == "department" and actor.department_id != parent_department_id(ticket, doc):
        raise engine.TaskError("Only the Parent Department or a senior officer can do this.", 403)
    if actor.role not in {"department", "officer", "supervisor", "admin", "sensitive_cell"}:
        raise engine.TaskError("Not permitted.", 403)


def approve_closure(db: Session, ticket: Ticket, *, note: str, actor: User) -> None:
    doc = engine.load(ticket.ticket_id)
    _authorise(ticket, doc, actor)
    if actor.role not in {"department", "supervisor", "admin"}:
        raise engine.TaskError("Closure is approved by the Parent Department or a senior officer.", 403)
    if not (doc or {}).get("parent") or not engine.required_tasks(doc):
        raise engine.TaskError("This grievance has no coordinated tasks to approve.")
    if engine.has_incomplete_tasks(ticket.ticket_id):
        raise engine.TaskError("Every required task must be completed and verified first.")
    if ticket.status in engine.RESOLVED_STATUSES:
        raise engine.TaskError("This grievance is already resolved.")
    if len(note.strip()) < 5:
        raise engine.TaskError("Summarise the final resolution.", 422)

    def change(current: dict[str, Any], events: list[dict]) -> None:
        current["parent"]["closure"] = {"by_id": actor.user_id, "by": actor.full_name, "note": note.strip(),
                                        "at": engine._now().isoformat(), "reopen_count": int(ticket.reopen_count or 0)}
        engine._event(events, "PARENT_CLOSURE_APPROVED", actor, f"Consolidated resolution approved: {note.strip()}")

    engine._mutate(db, ticket, change, actor=actor)
    if not engine.resolve_if_complete(db, ticket, actor=actor):
        raise engine.TaskError("Approval recorded, but another check still holds the grievance open "
                               "(field evidence or a pending senior decision).")


# --- Coordination -------------------------------------------------------------------------
def request_update(db: Session, ticket: Ticket, task_id: str, *, note: str, actor: User,
                   escalate: bool = False) -> None:
    """Ask a department for an update, or escalate an overdue task to its senior officer."""
    from app.services import response_requests

    doc = engine.load(ticket.ticket_id)
    _authorise(ticket, doc, actor)
    task = engine.find_task(doc, task_id)
    if task["status"] in {engine.COMPLETED, engine.CANCELLED}:
        raise engine.TaskError("This task is already finished.")
    if len(note.strip()) < 5:
        raise engine.TaskError("Say what you need.", 422)
    if escalate and not engine.is_overdue(task):
        raise engine.TaskError("Only an overdue task can be escalated.")
    senior = engine._senior(db, task["department_id"])
    owner = db.get(User, task["owner_user_id"]) if task["owner_user_id"] else None
    assignee = senior if escalate or owner is None else owner
    if assignee is not None:
        response_requests.create(db, ticket, kind=response_requests.SENIOR_QUERY, assignee=assignee, actor=actor,
                                 note=f"{'Escalation' if escalate else 'Update requested'} on {task_id}: {note.strip()}")

    def change(current: dict[str, Any], events: list[dict]) -> None:
        engine._event(events, "TASK_ESCALATED" if escalate else "UPDATE_REQUESTED", actor,
                      f"{engine.find_task(current, task_id)['title']}: {note.strip()}", engine.find_task(current, task_id))

    engine._mutate(db, ticket, change, actor=actor)


def reassign_parent(
    db: Session,
    ticket: Ticket,
    department_id: str,
    *,
    owner_user_id: str | None = None,
    reason: str,
    actor: User,
) -> None:
    if actor.role not in {"supervisor", "admin"}:
        raise engine.TaskError("Only a senior officer can change the Parent Department.", 403)
    department = db.get(Department, department_id)
    if department is None or not department.is_active:
        raise engine.TaskError("That department is not available.", 422)
    if len(reason.strip()) < 5:
        raise engine.TaskError("Give the reason.", 422)
    officer = engine._owner_for(
        db, department_id, owner_user_id,
        category_id=ticket.category_id,
        location_id=ticket.broad_location_taluka or ticket.location_id,
    )

    def change(doc: dict[str, Any], events: list[dict]) -> None:
        current = doc.get("parent")
        if current and current["department_id"] == department_id and current.get("officer_id") == (officer.user_id if officer else None):
            return
        doc["parent"] = {
            **(current or {"sla_deadline": engine_utc(ticket.sla_deadline).isoformat() if ticket.sla_deadline else None,
                           "closure": None, "breach_flagged": None, "history": []}),
            "department_id": department_id, "department": department.department_name,
            "officer_id": officer.user_id if officer else None,
            "officer": officer.full_name if officer else f"{department.department_name} - Duty Officer",
            "basis": MANUAL, "reason": reason.strip(), "assigned_at": engine._now().isoformat(),
        }
        if current:
            doc["parent"]["history"] = [*current.get("history", []), {
                k: current[k] for k in ("department_id", "department", "officer_id", "officer", "basis", "assigned_at") if k in current}]
        engine._event(events, "PARENT_ASSIGNED", actor,
                      f"Parent responsibility assigned to {department.department_name} / "
                      f"{officer.full_name if officer else 'department duty officer'}. {reason.strip()}", None,
                      department_id=department_id, officer_id=officer.user_id if officer else None)

    engine._mutate(db, ticket, change, actor=actor)
    sync_ticket(db, ticket, engine.load(ticket.ticket_id))


# --- Views --------------------------------------------------------------------------------
def summary(ticket: Ticket, doc: dict[str, Any]) -> dict[str, Any]:
    record = doc.get("parent") or {}
    tasks = engine.required_tasks(doc)
    done = sum(t["status"] == engine.COMPLETED for t in tasks)
    blocked = sum(t["status"] == engine.BLOCKED for t in tasks)
    overdue = [t for t in tasks if engine.is_overdue(t)]
    priority = max([ticket.priority_band or "MEDIUM", *[t["priority"] for t in tasks]],
                   key=lambda p: ["LOW", "MEDIUM", "HIGH", "CRITICAL"].index(p) if p in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} else 1)
    deadline = record.get("sla_deadline")
    open_case = ticket.status not in engine.RESOLVED_STATUSES
    status = engine.overall_status(ticket, doc)
    return {
        "ticket_id": ticket.ticket_id,
        "complaint": ticket.description_scrubbed or ticket.summary_en or "",
        "parent_department_id": parent_department_id(ticket, doc),
        "parent_department_name": record.get("department") or ticket.department,
        "parent_officer_id": record.get("officer_id"), "parent_officer_name": record.get("officer"),
        "selection_basis": record.get("basis") or SINGLE, "selection_reason": record.get("reason", ""),
        "parent_case_status": status,
        "coordination_status": ("CLOSED" if not open_case else "ATTENTION" if overdue or status == "AWAITING_SENIOR_REVIEW"
                                or any((t.get("escalation") or {}).get("needs_human") for t in tasks)
                                else "READY_FOR_APPROVAL" if status == "AWAITING_PARENT_APPROVAL"
                                else "WAITING_ON_DEPENDENCY" if blocked else "ON_TRACK"),
        "overall_priority": priority,
        "overall_sla_deadline": deadline,
        "parent_sla_breached": bool(open_case and deadline and datetime.fromisoformat(deadline) < engine._now()),
        "critical_task_overdue": any(t["priority"] in {"HIGH", "CRITICAL"} for t in overdue),
        "assigned_execution_departments": sorted({t["department"] for t in tasks}),
        "total_tasks": len(tasks), "completed_tasks": done, "blocked_tasks": blocked,
        "pending_tasks": len(tasks) - done - blocked, "overdue_tasks": len(overdue),
        "escalated_tasks": sum((t.get("escalation") or {}).get("level", 1) > 1 for t in tasks),
        "needs_human_tasks": sum(bool((t.get("escalation") or {}).get("needs_human")) for t in tasks),
        "completion_percent": round(100 * done / len(tasks)) if tasks else 0,
    }


def detail(db: Session, ticket: Ticket, user: User) -> dict[str, Any]:
    doc = engine.load(ticket.ticket_id) or {"tasks": [], "events": []}
    _authorise(ticket, doc, user)
    view = engine.staff_view(db, ticket)
    is_parent = user.role == "department" and user.department_id == parent_department_id(ticket, doc)
    return {
        **summary(ticket, doc),
        "tasks": [{k: t.get(k) for k in ("task_id", "title", "department", "owner_label", "status", "priority",
                                        "deadline", "depends_on", "blocked_reason", "overdue", "completion",
                                        "verified_by")} for t in view["tasks"]],
        "closure": (doc.get("parent") or {}).get("closure"),
        "parent_history": (doc.get("parent") or {}).get("history", []),
        "events": view["events"][-30:],
        "can_approve": (is_parent or user.role in {"supervisor", "admin"}) and bool(view["tasks"])
        and needs_approval(doc) and not engine.has_incomplete_tasks(ticket.ticket_id)
        and ticket.status not in engine.RESOLVED_STATUSES,
    }


def cases(db: Session, user: User, *, sensitive_allowed: bool) -> list[dict[str, Any]]:
    """Coordinated grievances. A department sees only the ones it is the parent of."""
    rows = []
    for doc in engine.all_workflows():
        if not doc.get("parent"):
            continue
        ticket = db.get(Ticket, doc["_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and not sensitive_allowed):
            continue
        if user.role == "department" and parent_department_id(ticket, doc) != user.department_id:
            continue
        rows.append(summary(ticket, doc))
    order = {"ATTENTION": 0, "READY_FOR_APPROVAL": 1, "WAITING_ON_DEPENDENCY": 2, "ON_TRACK": 3, "CLOSED": 4}
    return sorted(rows, key=lambda r: (order[r["coordination_status"]], r["overall_sla_deadline"] or "9"))


def backfill(db: Session, *, apply: bool = False) -> dict[str, int]:
    """Give existing grievances a parent. Dry run unless `apply`; never touches status, SLA or tasks."""
    counts = {"tickets": 0, "already_set": 0, "to_set": 0, "coordinated": 0}
    for ticket in db.query(Ticket).all():
        counts["tickets"] += 1
        if ticket.parent_department_id:
            counts["already_set"] += 1
            continue
        doc = engine.load(ticket.ticket_id)
        if doc and engine.required_tasks(doc):
            counts["coordinated"] += 1
            if apply:
                engine._mutate(db, ticket, lambda d, events: assign(db, ticket, d, events, None), actor=None)
                doc = engine.load(ticket.ticket_id)
        if parent_department_id(ticket, doc):
            counts["to_set"] += 1
            if apply:
                sync_ticket(db, ticket, doc)
    return counts
