"""Extension 03: linked departmental tasks, dependencies and hand-off loops."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import init_db, session_scope
from app.core.security import create_access_token
from app.db.models import Alert, AuditLog, CategoryMaster, Department, Notification, Ticket, TicketTimeline, User
from app.main import create_app
from app.services import escalation

T = "GRV-EXT03-1"
TEXT = ("There is a burst water pipe near CIDCO. Water is flowing onto the road, damaging the road surface, "
        "and a nearby streetlight is also affected.")
WATER, POWER, ROAD = "D022", "D005", "D021"
CATEGORIES = [
    ("C003", "Water Supply", "Pipeline leakage", WATER, "Water Operations Cell", 2),
    ("C009", "Street Lighting and Electricity", "Streetlight not working", POWER, "Electricity Distribution Department", 5),
    ("C001", "Roads and Infrastructure", "Potholes / damaged roads", ROAD, "Road Inspection Cell", 4),
    ("C002", "Roads and Infrastructure", "Footpath / sidewalk damage", "D001", "Public Works Department", 6),
]
PEOPLE = {
    "citizen": ("U-CIT", "citizen", None), "other": ("U-OTH", "citizen", None),
    "water": ("U-WAT", "department", WATER), "power": ("U-PWR", "department", POWER),
    "road": ("U-ROD", "department", ROAD), "officer": ("U-OFF", "officer", None),
    "supervisor": ("U-SUP", "supervisor", None),
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "BREVO_API_KEY", "QDRANT_URL"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    get_settings.cache_clear()
    init_db()
    client = TestClient(create_app())
    with session_scope() as db:
        for cid, category, sub, dept, name, days in CATEGORIES:
            if db.get(Department, dept) is None:
                db.add(Department(department_id=dept, department_name=name))
            if db.get(CategoryMaster, cid) is None:
                db.add(CategoryMaster(category_id=cid, category=category, subcategory=sub, responsible_department_id=dept,
                                      responsible_department=name, sla_days=days))
        for i, (name, (uid, role, dept)) in enumerate(PEOPLE.items()):
            db.add(User(user_id=uid, full_name=name.title(), email=f"{name}@example.test",
                        normalized_email=f"{name}@example.test", mobile_number=f"900000000{i}",
                        normalized_mobile=f"900000000{i}", pseudonym=f"P-{uid}", role=role, department_id=dept))
        db.add(Ticket(ticket_id=T, draft_id="DRF-3", user_id="U-CIT", department_id=WATER, department="Water Operations Cell",
                      category_id="C003", status="ASSIGNED", description=TEXT, description_scrubbed=TEXT, summary_en=TEXT))
    headers = {n: {"Authorization": "Bearer " + create_access_token(user_id=u, role=r, email=f"{n}@example.test")}
               for n, (u, r, _d) in PEOPLE.items()}
    yield client, headers
    get_settings.cache_clear()


def _create(client, h) -> dict:
    specs = client.get(f"/api/grievances/{T}/tasks/suggestions", headers=h["officer"]).json()["suggestions"]
    res = client.post(f"/api/grievances/{T}/tasks", headers=h["officer"], json={"tasks": specs})
    assert res.status_code == 201, res.text
    return res.json()


def _view(client, h, who="officer") -> dict:
    return client.get(f"/api/grievances/{T}/tasks", headers=h[who]).json()


def _task(view: dict, dept: str) -> dict:
    return next(t for t in view["tasks"] if t["department_id"] == dept)


def _set(client, h, who, task_id, status, **extra):
    return client.post(f"/api/tasks/{task_id}/status", headers=h[who], json={"status": status, **extra})


def _move(client, h, task_id, to, who="officer", **extra):
    return client.post(f"/api/tasks/{task_id}/transfer", headers=h[who],
                       json={"department_id": to, "reason": "Excavation is needed first", **extra})


def _status() -> str:
    with session_scope() as db:
        return db.get(Ticket, T).status


def test_the_full_demo_workflow(env):
    client, h = env
    view = _create(client, h)
    with session_scope() as db:
        assert db.query(Ticket).count() == 1
    assert [t["ticket_id"] for t in view["tasks"]] == [T] * 3
    water, road, power = _task(view, WATER), _task(view, ROAD), _task(view, POWER)
    assert (water["status"], power["status"], road["status"]) == ("READY", "READY", "BLOCKED")
    assert road["depends_on"] == [water["task_id"]] and "Water Operations" in road["blocked_reason"]
    assert water["deadline"] < road["deadline"] < power["deadline"]  # 2, 4 and 5 day SLAs
    assert view["overall_status"] == "AWAITING_DEPARTMENT"

    assert _set(client, h, "road", road["task_id"], "IN_PROGRESS").status_code == 409
    assert _set(client, h, "officer", road["task_id"], "READY").status_code == 409

    assert _set(client, h, "water", water["task_id"], "COMPLETED").status_code == 200
    view = _view(client, h)
    assert _task(view, ROAD)["status"] == "READY"
    assert view["overall_status"] == "PARTIALLY_COMPLETED" and _status() == "ASSIGNED"

    assert _set(client, h, "power", power["task_id"], "COMPLETED").status_code == 200
    assert _status() == "ASSIGNED"
    # the road department is not the grievance's own department, yet finishing last resolves it
    assert _set(client, h, "road", road["task_id"], "IN_PROGRESS").status_code == 200
    assert _set(client, h, "road", road["task_id"], "COMPLETED").status_code == 200
    assert _status() == "RESOLVED_PENDING_CITIZEN"
    assert _view(client, h)["overall_status"] == "RESOLVED"
    with session_scope() as db:
        kinds = {r.event_type for r in db.query(TicketTimeline).all()}
        assert {"TASK_CREATED", "DEPENDENCY_ADDED", "TASK_ASSIGNED", "TASK_STATUS_CHANGED", "TASK_COMPLETED"} <= kinds
        assert db.query(AuditLog).filter(AuditLog.action == "TASK_COMPLETED").count() == 3


def test_creating_the_same_tasks_again_adds_nothing(env):
    client, h = env
    first, again = _create(client, h), _create(client, h)
    assert len(again["tasks"]) == 3 and again["version"] == first["version"]


def test_the_grievance_cannot_be_resolved_by_any_other_route(env):
    client, h = env
    _create(client, h)
    for who in ("officer", "supervisor", "water"):
        res = client.post(f"/api/grievances/{T}/status", headers=h[who], json={"status": "RESOLVED"})
        assert res.status_code == 403, (who, res.text)
    assert client.post(f"/api/review/{T}/resolve", headers=h["officer"], json={"resolution_text": "done"}).status_code == 403
    res = client.post(f"/api/workorders/{T}/status", headers=h["water"], json={"status": "resolved"})
    assert res.status_code == 409, res.text
    assert _status() == "ASSIGNED"


def test_two_way_loop_is_detected_once_and_frozen_until_a_senior_decides(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    assert _move(client, h, water, ROAD).status_code == 200  # first hand-off is not a loop
    assert _view(client, h)["tasks"][0]["status"] == "READY"
    res = _move(client, h, water, WATER, who="road", request_id="back-1")
    assert res.status_code == 200, res.text
    view = _view(client, h)
    task = view["tasks"][0]
    assert task["status"] == "HANDOFF_LOOP_DETECTED" and view["overall_status"] == "AWAITING_SENIOR_REVIEW"
    assert task["loop"]["sequence"] == ["Water Operations Cell", "Road Inspection Cell", "Water Operations Cell"]
    assert len(task["transfers"]) == 2 and task["transfers"][0]["from_department_id"] == WATER
    assert task["completed_at"] is None and _status() == "ASSIGNED"

    assert _move(client, h, water, WATER, who="road", request_id="back-1").status_code == 200  # replay
    assert _move(client, h, water, ROAD).status_code == 423
    assert _set(client, h, "water", water, "COMPLETED").status_code == 409
    with session_scope() as db:
        assert db.query(Alert).filter(Alert.alert_type == "HANDOFF_LOOP").count() == 1
        [note] = [n for n in db.query(Notification).all() if n.user_id == "U-SUP"]
        assert "Senior officer decision" in note.body
    assert [i["task_id"] for i in client.get("/api/tasks/loops", headers=h["supervisor"]).json()["loops"]] == [water]

    url, body = f"/api/tasks/{water}/intervention", {"department_id": WATER, "note": "Water owns the pipe"}
    assert client.post(url, headers=h["officer"], json=body).status_code == 403
    assert client.post(url, headers=h["water"], json=body).status_code == 403
    assert client.post(url, headers=h["supervisor"], json=body).status_code == 200
    task = _view(client, h)["tasks"][0]
    assert task["status"] == "READY" and task["loop"] is None and len(task["transfers"]) == 2
    with session_scope() as db:
        assert db.query(Alert).first().state == "RESOLVED"
    assert client.post(url, headers=h["supervisor"], json=body).status_code == 409


def test_longer_loop_is_detected(env):
    client, h = env
    road = _task(_create(client, h), ROAD)["task_id"]
    for to in ("D001", WATER):
        assert _move(client, h, road, to).status_code == 200
    assert _move(client, h, road, ROAD).status_code == 200
    loop = next(t for t in _view(client, h)["tasks"] if t["task_id"] == road)["loop"]
    assert len(loop["sequence"]) == 4 and len(loop["departments"]) == 3


def test_transfer_and_modify_permissions(env):
    client, h = env
    view = _create(client, h)
    water = _task(view, WATER)["task_id"]
    assert _move(client, h, water, ROAD, who="power").status_code == 403  # department has a task, not this one
    assert _move(client, h, water, ROAD, who="citizen").status_code == 403
    assert _move(client, h, water, POWER).status_code == 422  # electricity does not handle water work
    assert _move(client, h, water, "D999").status_code == 422
    assert _set(client, h, "citizen", water, "COMPLETED").status_code == 403
    assert _set(client, h, "power", water, "COMPLETED").status_code == 403
    assert client.post(f"/api/grievances/{T}/tasks", headers=h["citizen"], json={"tasks": [{"department_id": WATER}]}).status_code == 403
    assert _set(client, h, "officer", water, "CANCELLED", note="not needed").status_code == 403


def test_self_and_circular_dependencies_are_rejected(env):
    client, h = env
    view = _create(client, h)
    water, road = _task(view, WATER)["task_id"], _task(view, ROAD)["task_id"]

    def put(task_id, deps):
        return client.put(f"/api/tasks/{task_id}/dependencies", headers=h["supervisor"],
                          json={"depends_on": deps, "reason": "Re-planned on site"})

    assert put(water, [water]).status_code == 422
    assert "circle" in put(water, [road]).json()["detail"]
    assert put(water, ["GRV-NOPE-T1"]).status_code == 422
    assert put(road, []).status_code == 200 and _task(_view(client, h), ROAD)["status"] == "READY"


def test_scope_change_is_explicit_and_recorded(env):
    client, h = env
    view = _create(client, h)
    water, road, power = (_task(view, d)["task_id"] for d in (WATER, ROAD, POWER))
    _set(client, h, "water", water, "COMPLETED")
    _set(client, h, "road", road, "COMPLETED")
    assert _status() == "ASSIGNED"
    assert _set(client, h, "supervisor", power, "CANCELLED").status_code == 422
    assert _set(client, h, "supervisor", power, "CANCELLED", note="Light was found working").status_code == 200
    assert _status() == "RESOLVED_PENDING_CITIZEN"
    change = next(e for e in _view(client, h)["events"] if e["type"] == "TASK_SCOPE_CHANGED")
    assert change["actor_id"] == "U-SUP" and "found working" in change["message"]


def test_concurrent_updates_are_applied_once(env):
    client, h = env
    view = _create(client, h)
    water = _task(view, WATER)["task_id"]
    stale = view["version"]
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(lambda _: _set(client, h, "water", water, "COMPLETED").status_code, range(6)))
    assert codes == [200] * 6
    events = _view(client, h)["events"]
    assert sum(e["type"] == "TASK_COMPLETED" for e in events) == 1
    power = _task(view, POWER)["task_id"]
    assert _set(client, h, "power", power, "IN_PROGRESS", expected_version=stale).status_code == 409


def test_citizen_sees_progress_without_internal_details(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    _move(client, h, water, ROAD)
    data = _view(client, h, "citizen")
    assert data["ticket_id"] == T and data["total"] == 3 and data["completed"] == 0
    assert {t["status"] for t in data["tasks"]} == {"PENDING", "WAITING"}
    text = str(data)
    for secret in ("Excavation", "Officer", "owner", "transfers", "U-", "deadline"):
        assert secret not in text, secret
    assert client.get(f"/api/grievances/{T}/tasks", headers=h["other"]).status_code == 403
    assert client.get(f"/api/tasks/{water}", headers=h["citizen"]).status_code == 403


def test_notification_status_is_reported_truthfully(env, monkeypatch):
    client, h = env
    monkeypatch.setattr(get_settings(), "brevo_api_key", "fake")
    monkeypatch.setattr(escalation, "send_email", lambda *a, **k: {"status": "FAILED"})
    notes = _create(client, h)["notifications"]
    assert notes and all(n["in_app"] == "SENT" and n["email"] == "FAILED" for n in notes)
    monkeypatch.setattr(escalation, "send_email", lambda *a, **k: {"status": "SENT"})
    water = _task(_view(client, h), WATER)["task_id"]
    _set(client, h, "water", water, "COMPLETED")
    ready = _view(client, h)["notifications"][-1]
    assert ready["user_id"] == "U-ROD" and ready["email"] == "SENT"


def test_officer_work_list(env):
    client, h = env
    _create(client, h)
    [mine] = client.get("/api/tasks/mine", headers=h["road"]).json()["tasks"]
    assert mine["status"] == "BLOCKED" and mine["waiting_for"] == ["Water Operations Cell"]
