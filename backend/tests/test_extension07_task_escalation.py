"""Extension 07 across departments: a late task climbs the ladder under the same grievance."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.database import session_scope
from app.db.models import Ticket
from app.services import parent_case, tasks as engine
from tests.test_multi_dept_orchestrator import _submit, _wo_by_category, orch_env  # noqa: F401


def _late(ticket_id, hours, **kwargs):
    with session_scope() as db:
        engine.process_overdue(db, now=datetime.now(timezone.utc) + timedelta(hours=hours), **kwargs)
    return {t["work_order_id"]: t for t in engine.load(ticket_id)["tasks"]}


def test_missed_task_deadlines_escalate_once_each_then_need_a_person(orch_env):  # noqa: F811
    client, h = orch_env
    _, body = _submit(client, h["citizen"], "Burst water pipeline leaking and potholes damaging the road near Vishnupuri.")
    ticket_id = body["ticket_id"]
    water = _wo_by_category(body, "WATER_LEAKAGE")["work_order_id"]
    road = _wo_by_category(body, "ROAD_DAMAGE")["work_order_id"]

    first = _late(ticket_id, 2000)[water]
    assert first["escalation"]["level"] == 2 and first["escalation"]["owner_label"].startswith("Supervisor")
    assert _late(ticket_id, 2000)[water]["escalation"]["level"] == 2  # the same missed deadline
    assert _late(ticket_id, 4000)[water]["escalation"]["level"] == 3
    final = _late(ticket_id, 6000)
    assert final[water]["escalation"]["needs_human"]
    assert len(_late(ticket_id, 9000)[water]["escalation"]["history"]) == 3  # no endless escalation
    assert not final[road].get("escalation")  # still waiting on the pipe: not late
    assert final[water]["owner_user_id"] == first["owner_user_id"]

    events = [e["type"] for e in engine.load(ticket_id)["events"]]
    assert events.count("TASK_ESCALATED") == 2 and events.count("TASK_NEEDS_HUMAN") == 1
    with session_scope() as db:
        summary = parent_case.summary(db.get(Ticket, ticket_id), engine.load(ticket_id))
    assert summary["needs_human_tasks"] == 1 and summary["coordination_status"] == "ATTENTION"


def test_automation_switch_flags_without_escalating(orch_env):  # noqa: F811
    client, h = orch_env
    _, body = _submit(client, h["citizen"], "Burst water pipeline leaking and potholes damaging the road near Vishnupuri.")
    water = _wo_by_category(body, "WATER_LEAKAGE")["work_order_id"]
    task = _late(body["ticket_id"], 2000, escalate=False)[water]
    assert task["overdue_flagged"] and not task.get("escalation")
