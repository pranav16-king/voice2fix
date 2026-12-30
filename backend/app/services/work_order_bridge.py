"""One state for orchestrated work.

The departmental task engine (services.tasks) owns status, ownership and
dependencies. A work order belonging to an orchestrated grievance is the same
piece of work seen through the older API, so it is kept identical to its task:

* task changes are projected onto the work order (called from ``tasks._publish``);
* work-order writes, from whichever service, are folded back into the task by the
  ORM commit hook below, so no writer has to remember to do it.
"""

from __future__ import annotations

import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from app.core.mongo_orm import register_commit_hook, register_flush_hook
from app.db.models import GrievanceIssue, Ticket, User, WorkOrder, WorkOrderDependency

logger = logging.getLogger(__name__)
_busy: ContextVar[bool] = ContextVar("work_order_bridge_busy", default=False)
_TOUCHED = "_bridge_tickets"


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _task_status(wo: WorkOrder) -> str:
    from app.services import orchestrator, tasks as engine

    return {
        "DRAFT": engine.DRAFT, "PENDING_APPROVAL": engine.DRAFT, "AWAITING_INFORMATION": engine.DRAFT,
        "BLOCKED": engine.BLOCKED, "READY": engine.READY, "ASSIGNED": engine.ASSIGNED,
        "IN_PROGRESS": engine.IN_PROGRESS, "PENDING_VERIFICATION": engine.UNDER_REVIEW,
        "VERIFIED": engine.COMPLETED, "REOPENED": engine.READY, "CANCELLED": engine.CANCELLED,
    }.get(orchestrator._norm_status(wo), engine.READY)


def _order_status(task_status: str) -> str:
    return {
        "DRAFT": "AWAITING_INFORMATION", "BLOCKED": "BLOCKED", "READY": "READY", "ASSIGNED": "ASSIGNED",
        "IN_PROGRESS": "IN_PROGRESS", "UNDER_REVIEW": "PENDING_VERIFICATION", "COMPLETED": "VERIFIED",
        "REJECTED": "REOPENED", "ON_HOLD": "BLOCKED", "CANCELLED": "CANCELLED", "HANDOFF_LOOP_DETECTED": "BLOCKED",
    }[task_status]


def _in_step(wo: WorkOrder, task: dict[str, Any]) -> bool:
    """A work order has finer 'not started' states than a task; do not overwrite them."""
    return wo.status == _order_status(task["status"]) or _task_status(wo) == task["status"]


def is_linked(ticket_id: str, work_order_id: str) -> bool:
    from app.services import tasks as engine

    doc = engine.load(ticket_id) or {}
    return any(t.get("work_order_id") == work_order_id for t in doc.get("tasks", []))


def project(db: Any, ticket: Ticket, doc: dict[str, Any]) -> None:
    """Task -> work order."""
    from app.services import orchestrator

    linked = [t for t in doc["tasks"] if t.get("work_order_id")]
    if not linked:
        return
    token = _busy.set(True)
    try:
        changed = False
        for task in linked:
            wo = db.get(WorkOrder, task["work_order_id"])
            if wo is None:
                continue
            wanted: dict[str, Any] = {"department_id": task["department_id"], "department": task["department"]}
            if not _in_step(wo, task):
                wanted["status"] = _order_status(task["status"])
                wanted["completed_at"] = _parse(task.get("completed_at"))
                wanted["verified_at"] = _parse(task.get("completed_at"))
            if task["owner_user_id"] != wo.assignee_id and (wo.assignee_id or wo.department_id != task["department_id"]
                                                           or task["status"] in {"ASSIGNED", "IN_PROGRESS", "UNDER_REVIEW"}):
                wanted["assignee_id"] = task["owner_user_id"]
            for key, value in wanted.items():
                if getattr(wo, key) != value:
                    setattr(wo, key, value)
                    changed = True
        if changed:
            db.flush()
            orders = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
            orchestrator._sync_parent_status(ticket, orders)
            db.commit()
    finally:
        _busy.reset(token)


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def sync(db: Any, ticket_id: str) -> None:
    """Work order -> task. Creates the tasks for a multi-department grievance on first sight."""
    from app.services import orchestrator, parent_case, tasks as engine

    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        return
    orders = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).all()
    # Unapproved (sensitive) routing gives no department access, so it gets no task yet.
    orders = sorted((w for w in orders if w.issue_id and orchestrator._is_routing_approved(w)), key=lambda w: w.work_order_id)
    doc = engine.load(ticket_id)
    linked = {t["work_order_id"]: t["task_id"] for t in (doc or {}).get("tasks", []) if t.get("work_order_id")}
    if not linked and len([w for w in orders if _task_status(w) != engine.CANCELLED]) < 2:
        return

    token = _busy.set(True)
    try:
        issues = {i.issue_id: i for i in db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket_id).all()}
        missing = [w for w in orders if w.work_order_id not in linked and _task_status(w) != engine.CANCELLED]
        if missing and ticket.status not in engine.RESOLVED_STATUSES:
            engine.create_tasks(db, ticket, [{
                "work_order_id": w.work_order_id,
                "category_id": issues[w.issue_id].category_id if w.issue_id in issues else None,
                "title": str(w.task_type or "Departmental work").replace("_", " ").title(),
                "description": f"Handle '{str(w.task_type or '').replace('_', ' ').lower()}' reported in {ticket_id}.",
                "department_id": w.department_id,
                "owner_user_id": None,
            } for w in missing], actor=None)

        deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket_id).all()

        def change(current: dict[str, Any], events: list[dict]) -> None:
            by_order = {t["work_order_id"]: t for t in current["tasks"] if t.get("work_order_id")}
            for wo in orders:
                task = by_order.get(wo.work_order_id)
                if task is None:
                    continue
                before: dict[str, Any] = {}
                incoming = [d for d in deps if d.successor_id == wo.work_order_id and d.is_mandatory and d.predecessor_id in by_order]
                others = [d for d in task["depends_on"]
                          if d not in {t["task_id"] for t in by_order.values()}]
                depends_on = others + [by_order[d.predecessor_id]["task_id"] for d in incoming]
                early = [by_order[d.predecessor_id]["task_id"] for d in incoming if d.release_condition == "COMPLETED"]
                wanted: dict[str, Any] = {"depends_on": depends_on, "released_on_submit": early, "sla_days": None}
                if wo.department_id and wo.department_id != task["department_id"]:
                    wanted.update(department_id=wo.department_id, department=wo.department,
                                  trail=[*task["trail"], wo.department_id])
                if wo.assignee_id and wo.assignee_id != task["owner_user_id"]:
                    wanted["owner_user_id"] = wo.assignee_id
                elif "department_id" in wanted:
                    officer = engine._owner_for(db, wo.department_id)
                    wanted["owner_user_id"] = officer.user_id if officer else None
                if "owner_user_id" in wanted:
                    user = db.get(User, wanted["owner_user_id"] or "")
                    wanted["owner_label"] = user.full_name if user else f"{wo.department} - Duty Officer"
                if wo.due_at and abs((_aware(wo.due_at) - datetime.fromisoformat(task["deadline"])).total_seconds()) >= 1:
                    wanted["deadline"] = _aware(wo.due_at).isoformat()
                if not _in_step(wo, task):
                    status = _task_status(wo)
                    wanted["status"] = status
                    if status == engine.COMPLETED:
                        wanted.update(completed_at=engine._now().isoformat(), verified_by="Work order verification")
                    elif task["status"] == engine.COMPLETED:
                        wanted.update(completed_at=None, verified_by=None)
                    if status == engine.IN_PROGRESS:
                        wanted["started_at"] = task["started_at"] or engine._now().isoformat()
                    if status in {engine.READY, engine.ASSIGNED, engine.IN_PROGRESS}:
                        wanted["ready_at"] = task["ready_at"] or engine._now().isoformat()
                for key, value in wanted.items():
                    if task.get(key) != value:
                        before[key] = task.get(key)
                        task[key] = value
                if not before.keys() - {"sla_days", "released_on_submit"}:
                    continue
                task["updated_at"] = engine._now().isoformat()
                kind = ("TASK_COMPLETED" if before.get("status") and task["status"] == engine.COMPLETED
                        else "TASK_STATUS_CHANGED" if "status" in before else "TASK_UPDATED")
                engine._event(events, kind, None,
                              f"{task['title']}: updated from work order {wo.work_order_id} ({', '.join(before)}).",
                              task, previous=before, status_from=before.get("status"),
                              status_to=task["status"] if "status" in before else None)

        doc = engine._mutate(db, ticket, change, actor=None)
        parent_case.sync_ticket(db, ticket, doc)
    finally:
        _busy.reset(token)


def approve_on_close(db: Any, ticket: Ticket, *, actor: User, note: str) -> None:
    """A senior officer closing the orchestrated grievance is the consolidated approval."""
    from app.services import parent_case, tasks as engine

    doc = engine.load(ticket.ticket_id)
    if not parent_case.needs_approval(doc) or parent_case.is_approved(ticket, doc):
        return

    def change(current: dict[str, Any], events: list[dict]) -> None:
        current["parent"]["closure"] = {"by_id": actor.user_id, "by": actor.full_name, "note": note,
                                        "at": engine._now().isoformat(), "reopen_count": int(ticket.reopen_count or 0)}
        engine._event(events, "PARENT_CLOSURE_APPROVED", actor, f"Consolidated resolution approved at closure. {note}")

    engine._mutate(db, ticket, change, actor=actor)


def _flushed(session: Any) -> None:
    if _busy.get():
        return
    pending = list(session._new) + [o for o, snap in session._loaded.values() if session._is_obj_dirty(o, snap)]
    for obj in pending:
        ticket_id = getattr(obj, "ticket_id", None) if isinstance(obj, WorkOrder) else (
            obj.grievance_id if isinstance(obj, WorkOrderDependency) else None)
        if ticket_id:
            session.__dict__.setdefault(_TOUCHED, set()).add(ticket_id)


def _committed(session: Any) -> None:
    if _busy.get():
        return
    for ticket_id in sorted(session.__dict__.pop(_TOUCHED, set())):
        try:
            sync(session, ticket_id)
        except Exception:  # noqa: BLE001 - the work-order write is already committed
            logger.exception("Departmental tasks for %s are out of step with its work orders.", ticket_id)


register_flush_hook(_flushed)
register_commit_hook(_committed)
