"""Extension 03: work orders and departmental tasks are one piece of work, not two."""

from __future__ import annotations

from app.core.database import session_scope
from app.services import parent_case, tasks as engine
from tests.test_multi_dept_orchestrator import _submit, _wo_by_category, orch_env  # noqa: F401

TEXT = "Burst water pipeline leaking and potholes damaging the road near Vishnupuri."


def _setup(client, h):
    _, body = _submit(client, h["citizen"], TEXT)
    ticket_id = body["ticket_id"]
    return ticket_id, _wo_by_category(body, "WATER_LEAKAGE"), _wo_by_category(body, "ROAD_DAMAGE")


def _tasks(ticket_id):
    return {t["work_order_id"]: t for t in engine.load(ticket_id)["tasks"]}


def _orders(client, h, ticket_id):
    detail = client.get(f"/api/grievances/{ticket_id}/orchestration", headers=h["admin"]).json()
    return {w["work_order_id"]: w for w in detail["work_orders"]}


def _status(client, h, wo, status):
    response = client.patch(f"/api/work-orders/{wo}/status", json={"status": status}, headers=h["admin"])
    assert response.status_code == 200, response.text


def test_one_task_per_work_order_with_the_same_dependency(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id, water, road = _setup(client, h)
    with session_scope() as db:
        parent_case.on_submitted(db, ticket_id)  # the intake path must not split it a second time
    tasks = _tasks(ticket_id)
    assert len(engine.load(ticket_id)["tasks"]) == len(_orders(client, h, ticket_id))
    water_task, road_task = tasks[water["work_order_id"]], tasks[road["work_order_id"]]
    assert water_task["status"] == "READY" and road_task["status"] == "BLOCKED"
    assert road_task["depends_on"] == [water_task["task_id"]]
    assert engine.load(ticket_id)["parent"]["department_id"]


def test_work_order_actions_move_the_task_and_release_dependants(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id, water, road = _setup(client, h)
    wid = water["work_order_id"]
    _status(client, h, wid, "IN_PROGRESS")
    assert _tasks(ticket_id)[wid]["status"] == "IN_PROGRESS"
    evidence = client.post(f"/api/work-orders/{wid}/evidence", headers=h["admin"],
                           json={"evidence_type": "AFTER_PHOTO", "file_url": "https://example.com/a.jpg", "notes": "Fixed"})
    verified = client.post(f"/api/work-orders/{wid}/verify", headers=h["admin"], json={
        "evidence_id": evidence.json()["evidence"]["evidence_id"], "decision": "VERIFIED", "notes": "Pipe repaired"})
    assert verified.status_code == 200, verified.text
    tasks = _tasks(ticket_id)
    assert tasks[wid]["status"] == "COMPLETED"
    assert tasks[road["work_order_id"]]["status"] == "READY"
    assert _orders(client, h, ticket_id)[road["work_order_id"]]["status"] == "READY"


def test_task_actions_move_the_work_order(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id, water, _road = _setup(client, h)
    wid = water["work_order_id"]
    task_id = _tasks(ticket_id)[wid]["task_id"]
    for path, body in ((f"/api/tasks/{task_id}/status", {"status": "IN_PROGRESS"}),):
        response = client.patch(path, json=body, headers=h["admin"])
        if response.status_code == 405:
            response = client.post(path, json=body, headers=h["admin"])
        assert response.status_code == 200, response.text
    assert _orders(client, h, ticket_id)[wid]["status"] == "IN_PROGRESS"


def test_moving_linked_work_needs_a_hand_off(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id, water, _road = _setup(client, h)
    response = client.patch(f"/api/work-orders/{water['work_order_id']}/assign",
                           json={"department_id": "D001"}, headers=h["admin"])
    assert response.status_code == 409
    assert _tasks(ticket_id)[water["work_order_id"]]["department_id"] == water["department_id"]


def test_policy_change_reaches_the_task_deadline(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id, _water, road = _setup(client, h)
    wid = road["work_order_id"]
    before = _tasks(ticket_id)[wid]
    response = client.post("/api/policies/apply", headers=h["admin"], json={"policy": {
        "policy_version": "V3",
        "rules": [{"category_id": "C001", "category": "ROAD_DAMAGE", "department_id": "D005", "sla_hours": 36}],
    }})
    assert response.status_code == 200, response.text
    after = _tasks(ticket_id)[wid]
    assert after["task_id"] == before["task_id"] and after["department_id"] == "D005"
    assert after["deadline"] < before["deadline"]
    assert _orders(client, h, ticket_id)[wid]["due_at"][:16] == after["deadline"][:16]
