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
    extra.setdefault("note", "Work carried out on site")
    return client.post(f"/api/tasks/{task_id}/status", headers=h[who], json={"status": status, **extra})


def _finish(client, h, who, task_id):
    """The department submits the work; an officer verifies it."""
    res = _set(client, h, who, task_id, "COMPLETED")
    assert res.status_code == 200, res.text
    res = client.post(f"/api/tasks/{task_id}/verify", headers=h["officer"], json={"approve": True})
    assert res.status_code == 200, res.text
    return res


def _request(client, h, task_id, to, who="officer", **extra):
    return client.post(f"/api/tasks/{task_id}/transfer", headers=h[who],
                       json={"department_id": to, "reason": "Excavation is needed first", **extra})


def _move(client, h, task_id, to, who="officer", **extra):
    """Request a hand-off and have it accepted."""
    res = _request(client, h, task_id, to, who, **extra)
    if res.status_code != 200:
        return res
    record = next(x for x in res.json()["tasks"] if x["task_id"] == task_id)["transfers"][-1]
    return client.post(f"/api/transfers/{record['transfer_id']}/accept", headers=h["supervisor"], json={})


def _approve(client, h) -> None:
    res = client.post(f"/api/parent-cases/{T}/approve-closure", headers=h["supervisor"],
                      json={"note": "All departmental work confirmed"})
    assert res.status_code == 200, res.text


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

    _finish(client, h, "water", water["task_id"])
    view = _view(client, h)
    assert _task(view, ROAD)["status"] == "READY"
    assert view["overall_status"] == "PARTIALLY_COMPLETED" and _status() == "ASSIGNED"

    _finish(client, h, "power", power["task_id"])
    assert _status() == "ASSIGNED"
    # three departments worked on it, so the Parent Department confirms the consolidated result
    assert _set(client, h, "road", road["task_id"], "IN_PROGRESS").status_code == 200
    _finish(client, h, "road", road["task_id"])
    assert _status() == "ASSIGNED" and _view(client, h)["overall_status"] == "AWAITING_PARENT_APPROVAL"
    _approve(client, h)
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
    _finish(client, h, "water", water)
    _finish(client, h, "road", road)
    assert _status() == "ASSIGNED"
    assert _set(client, h, "supervisor", power, "CANCELLED", note="").status_code == 422
    assert _set(client, h, "supervisor", power, "CANCELLED", note="Light was found working").status_code == 200
    _approve(client, h)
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
    assert sum(e["type"] == "TASK_SUBMITTED" for e in events) == 1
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
    _finish(client, h, "water", water)
    ready = _view(client, h)["notifications"][-1]
    assert ready["user_id"] == "U-ROD" and ready["email"] == "SENT"


def test_officer_work_list(env):
    client, h = env
    _create(client, h)
    [mine] = client.get("/api/tasks/mine", headers=h["road"]).json()["tasks"]
    assert mine["status"] == "BLOCKED" and mine["waiting_for"] == ["Water Operations Cell"]


# --- Verification, drafts, dependencies ----------------------------------------------------
def test_only_verified_work_releases_dependants(env):
    client, h = env
    view = _create(client, h)
    water = _task(view, WATER)["task_id"]
    verify = f"/api/tasks/{water}/verify"
    assert client.post(f"/api/tasks/{water}/complete", headers=h["water"], json={"note": "x"}).status_code == 422
    assert _set(client, h, "water", water, "COMPLETED").status_code == 200
    view = _view(client, h)
    assert (_task(view, WATER)["status"], _task(view, ROAD)["status"]) == ("UNDER_REVIEW", "BLOCKED")
    assert client.post(verify, headers=h["water"], json={"approve": True}).status_code == 403
    assert client.post(verify, headers=h["officer"], json={"approve": False}).status_code == 422
    assert client.post(verify, headers=h["officer"], json={"approve": False, "note": "Still leaking"}).status_code == 200
    assert _task(_view(client, h), WATER)["status"] == "REJECTED"
    _finish(client, h, "water", water)
    assert _task(_view(client, h), ROAD)["status"] == "READY"


def test_the_submitter_cannot_verify_their_own_work(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    _set(client, h, "officer", water, "COMPLETED")
    assert client.post(f"/api/tasks/{water}/verify", headers=h["officer"], json={"approve": True}).status_code == 403


def test_required_evidence_and_task_editing(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    body = {"requires_evidence": True, "priority": "CRITICAL", "owner_user_id": "U-WAT"}
    assert client.patch(f"/api/tasks/{water}", headers=h["water"], json=body).status_code == 403
    assert client.patch(f"/api/tasks/{water}", headers=h["officer"], json=body).status_code == 200
    url = f"/api/tasks/{water}/complete"
    assert client.post(url, headers=h["water"], json={"note": "Pipe replaced"}).status_code == 422
    assert client.post(url, headers=h["water"], json={"note": "Pipe replaced", "evidence_url": "javascript:alert(1)"}).status_code == 422
    assert client.post(url, headers=h["water"], json={"note": "Pipe replaced", "evidence_url": "/media/pipe.jpg"}).status_code == 200


def test_draft_tasks_wait_for_publication(env):
    client, h = env
    res = client.post(f"/api/grievances/{T}/tasks", headers=h["officer"],
                      json={"draft": True, "tasks": [{"category_id": "C003", "department_id": WATER}]})
    [task] = res.json()["tasks"]
    assert task["status"] == "DRAFT" and _view(client, h, "citizen")["total"] == 0
    assert _set(client, h, "water", task["task_id"], "IN_PROGRESS").status_code == 409
    assert client.post(f"/api/tasks/{task['task_id']}/activate", headers=h["officer"]).status_code == 200
    assert _view(client, h)["tasks"][0]["status"] == "READY"


def test_multiple_dependencies_graph_and_eligibility(env):
    client, h = env
    view = _create(client, h)
    water, road, power = (_task(view, d)["task_id"] for d in (WATER, ROAD, POWER))
    assert client.put(f"/api/tasks/{road}/dependencies", headers=h["officer"], json={"depends_on": [water, power]}).status_code == 200
    graph = client.get(f"/api/grievances/{T}/tasks/graph", headers=h["officer"]).json()
    assert {(e["from"], e["to"]) for e in graph["edges"]} == {(water, road), (power, road)}
    _finish(client, h, "water", water)
    check = client.get(f"/api/tasks/{road}/eligibility", headers=h["road"]).json()
    assert not check["can_start"] and power in check["message"]
    _finish(client, h, "power", power)
    assert client.get(f"/api/tasks/{road}/eligibility", headers=h["road"]).json()["can_start"]
    assert client.post(f"/api/grievances/{T}/tasks/recalculate", headers=h["officer"]).status_code == 200


# --- Transfers, loops, escalations ---------------------------------------------------------
def test_a_transfer_changes_nothing_until_accepted(env):
    client, h = env
    view = _create(client, h)
    before = _task(view, WATER)
    res = _request(client, h, before["task_id"], ROAD, who="water", description="Road cut needed")
    pending = _task(res.json(), WATER)
    record = pending["transfers"][0]
    assert record["status"] == "PENDING" and pending["owner_label"] == before["owner_label"]
    assert _request(client, h, before["task_id"], ROAD).status_code == 409
    url = f"/api/transfers/{record['transfer_id']}"
    assert client.post(f"{url}/accept", headers=h["power"], json={}).status_code == 403
    assert client.post(f"{url}/accept", headers=h["water"], json={}).status_code == 403
    assert client.post(f"{url}/reject", headers=h["road"], json={}).status_code == 422
    assert client.post(f"{url}/reject", headers=h["road"], json={"note": "Not a road fault"}).status_code == 200
    after = _task(_view(client, h), WATER)
    assert after["transfers"][0]["status"] == "REJECTED" and after["pending_transfer"] is None
    assert (after["deadline"], after["depends_on"], after["status"]) == (before["deadline"], before["depends_on"], before["status"])


def test_documented_progress_is_not_a_loop(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    assert _move(client, h, water, ROAD).status_code == 200
    res = client.post(f"/api/tasks/{water}/progress", headers=h["road"], json={"note": "Trench excavated to the main"})
    assert res.status_code == 200, res.text
    assert _move(client, h, water, WATER).status_code == 200
    task = _view(client, h)["tasks"][0]
    assert task["status"] == "READY" and task["loop"] is None and _view(client, h)["escalations"] == []


def test_too_many_transfers_in_the_window_is_a_loop(env, monkeypatch):
    client, h = env
    monkeypatch.setattr(get_settings(), "task_loop_max_transfers", 2)
    road = _task(_create(client, h), ROAD)["task_id"]
    for to in ("D001", WATER):
        assert _move(client, h, road, to).status_code == 200
    res = _request(client, h, road, "D001")
    assert res.status_code == 423 and "LOOP" in res.json()["detail"]
    view = _view(client, h)
    assert next(x for x in view["tasks"] if x["task_id"] == road)["status"] == "HANDOFF_LOOP_DETECTED"
    assert view["escalations"][0]["transfer_count"] == 2


def test_escalation_keeps_the_grievance_open_until_decided(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    _move(client, h, water, ROAD)
    _move(client, h, water, WATER)
    [item] = client.get("/api/task-escalations?open_only=true", headers=h["supervisor"]).json()["escalations"]
    assert item["status"] == "PENDING_REVIEW" and item["accountable_officer"]
    base = f"/api/task-escalations/{item['escalation_id']}"
    assert client.post(f"{base}/review", headers=h["officer"], json={}).status_code == 403
    assert client.post(f"{base}/review", headers=h["water"], json={}).status_code == 403
    assert client.post(f"{base}/resolve", headers=h["supervisor"], json={"remarks": "too early"}).status_code == 409
    assert client.post(f"{base}/reject", headers=h["supervisor"], json={}).status_code == 422
    assert client.post(f"{base}/reject", headers=h["supervisor"], json={"remarks": "Stays with water"}).status_code == 200
    view = _view(client, h)
    assert view["tasks"][0]["department_id"] == WATER and view["tasks"][0]["status"] == "READY"
    assert client.post(f"{base}/resolve", headers=h["supervisor"], json={"remarks": "Closed out"}).status_code == 200
    [done] = _view(client, h)["escalations"]
    assert done["status"] == "RESOLVED" and [i["action"] for i in done["interventions"]] == ["reject", "resolve"]


# --- Dashboard, overdue, demo --------------------------------------------------------------
def test_board_counts_filters_search_and_scope(env):
    client, h = env
    _create(client, h)
    data = client.get("/api/tasks/board", headers=h["officer"]).json()
    assert data["counts"] == {"total": 3, "ready": 2, "blocked": 1, "in_progress": 0, "completed": 0, "overdue": 0}
    [blocked] = client.get("/api/tasks/board?filter=blocked", headers=h["officer"]).json()["tasks"]
    assert "Water Operations Cell to complete" in blocked["blocked_reason"]
    assert len(client.get("/api/tasks/board?q=electricity", headers=h["officer"]).json()["tasks"]) == 1
    assert client.get("/api/tasks/board", headers=h["road"]).json()["counts"]["total"] == 1
    assert client.get("/api/tasks/board", headers=h["citizen"]).status_code == 403
    assert client.get(f"/api/tasks/officers?department_id={WATER}", headers=h["officer"]).json()["officers"][0]["user_id"] == "U-WAT"


def test_overdue_tasks_are_flagged_once(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    client.patch(f"/api/tasks/{water}", headers=h["officer"], json={"deadline": "2020-01-01T00:00:00Z"})
    url = "/api/tasks/process-overdue"
    assert client.post(url, headers=h["water"]).status_code == 403
    assert client.post(url, headers=h["supervisor"]).json() == {"flagged": 1}
    assert client.post(url, headers=h["supervisor"]).json() == {"flagged": 0}
    assert client.get("/api/tasks/board", headers=h["officer"]).json()["counts"]["overdue"] == 1


def test_both_demo_scenarios_end_to_end(env):
    from scripts import demo_ext03

    client, _h = env
    demo_ext03.seed()
    tokens = {}

    def call(method, path, who, body=None):
        if who not in tokens:
            login = client.post("/api/auth/login", json={"email": f"{who}@demo.example.com", "password": demo_ext03.PASSWORD})
            tokens[who] = {"Authorization": "Bearer " + login.json()["access_token"]}
        res = client.request(method, path, headers=tokens[who], json=body)
        return res.status_code, res.json()

    lines = []
    demo_ext03.walk(call, lines.append)
    assert any("HAND-OFF LOOP DETECTED" in line for line in lines)
    with session_scope() as db:
        assert db.get(Ticket, demo_ext03.PIPE).status == "RESOLVED_PENDING_CITIZEN"
        assert db.get(Ticket, demo_ext03.LOOPED).status == "ASSIGNED"


def test_no_completion_while_a_transfer_is_waiting(env):
    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    _request(client, h, water, ROAD)
    assert _set(client, h, "water", water, "COMPLETED").status_code == 409


def test_a_loop_locked_by_the_first_version_can_still_be_decided(env):
    from app.services import tasks

    client, h = env
    water = _task(_create(client, h), WATER)["task_id"]
    doc = tasks._flows().find_one({"_id": T})
    doc.pop("escalations")
    doc["tasks"][0].update(status="HANDOFF_LOOP_DETECTED", loop={
        "detected_at": "2026-01-01T00:00:00+00:00", "why": "Returned.", "sequence": ["A", "B", "A"],
        "departments": ["A", "B"], "status_before": "READY", "alert_id": "LOOP-old"})
    tasks._flows().replace_one({"_id": T}, doc)
    res = client.post(f"/api/tasks/{water}/intervention", headers=h["supervisor"], json={"department_id": WATER, "note": "Water owns it"})
    assert res.status_code == 200, res.text
    assert res.json()["tasks"][0]["status"] == "READY"
