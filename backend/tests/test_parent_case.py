"""Single Parent Department ownership over multi-department grievances."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.agents.intake import knowledge
from app.core.config import Settings, get_settings
from app.core.database import init_db, session_scope
from app.core.security import create_access_token
from app.db.intake import Issue, Message, Publication
from app.db.models import CategoryMaster, Department, Draft, Notification, Ticket, User
from app.main import create_app
from app.services import parent_case
from app.services import tasks as engine

WATER, ROAD, DRAIN, NODAL, POWER = "D022", "D021", "D023", "D020", "D005"
TEXT = ("The drainage is blocked in front of the government hospital, a water pipe is leaking "
        "and the road is damaged with potholes.")
CATEGORIES = [  # id, category, subcategory, department, name, sla days
    ("C001", "Roads and Infrastructure", "Potholes / damaged roads", ROAD, "Road Inspection Cell", 4),
    ("C003", "Water Supply", "Pipeline leakage", WATER, "Water Operations Cell", 2),
    ("C008", "Sanitation and Waste", "Blocked drainage", DRAIN, "Sewer Maintenance Cell", 3),
    ("C009", "Street Lighting and Electricity", "Streetlight not working", POWER, "Electricity Department", 5),
]
PEOPLE = {
    "citizen": ("citizen", None), "other": ("citizen", None), "water": ("department", WATER),
    "road": ("department", ROAD), "drain": ("department", DRAIN), "nodal": ("department", NODAL),
    "officer": ("officer", None), "senior": ("supervisor", None),
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "BREVO_API_KEY", "QDRANT_URL",
                "CLOUDINARY_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    get_settings.cache_clear()
    init_db()
    client = TestClient(create_app())
    with session_scope() as db:
        for cid, category, sub, dept, name, days in CATEGORIES:
            db.add(Department(department_id=dept, department_name=name))
            db.add(CategoryMaster(category_id=cid, category=category, subcategory=sub, responsible_department_id=dept,
                                  responsible_department=name, sla_days=days))
        db.add(Department(department_id=NODAL, department_name="District Grievance Coordination Cell"))
        for i, (name, (role, dept)) in enumerate(PEOPLE.items()):
            db.add(User(user_id=f"U-{name}", full_name=name.title(), email=f"{name}@example.test",
                        normalized_email=f"{name}@example.test", mobile_number=f"900000001{i}",
                        normalized_mobile=f"900000001{i}", pseudonym=f"P-{name}", role=role, department_id=dept))

    def call(method: str, path: str, who: str, **kwargs):
        role = PEOPLE[who][0]
        token = create_access_token(user_id=f"U-{who}", role=role, email=f"{who}@example.test")
        return client.request(method, path, headers={"Authorization": f"Bearer {token}"}, **kwargs)

    yield call
    get_settings.cache_clear()


def _submit(ticket_id: str = "GRV-P-1", text: str = TEXT, category: str = "C008", **extra) -> None:
    """A confirmed grievance followed by the same hook the confirm gate calls."""
    with session_scope() as db:
        master = db.get(CategoryMaster, category)
        db.add(Ticket(
            ticket_id=ticket_id, draft_id=f"DRF-{ticket_id}", user_id="U-citizen", category_id=category,
            category=master.category, subcategory=master.subcategory, department_id=master.responsible_department_id,
            department=master.responsible_department, status="ASSIGNED", description=text, description_scrubbed=text,
            summary_en=text, sla_deadline=datetime.now(timezone.utc) + timedelta(days=3), **extra))
    with session_scope() as db:
        parent_case.on_submitted(db, ticket_id)


def _case(api, who="senior", ticket="GRV-P-1") -> dict:
    res = api("GET", f"/api/parent-cases/{ticket}", who)
    assert res.status_code == 200, res.text
    return res.json()


def _task(case: dict, department: str) -> dict:
    return next(t for t in case["tasks"] if t["department"] == department)


def _finish(api, who: str, task_id: str) -> None:
    res = api("POST", f"/api/tasks/{task_id}/complete", who, json={"note": "Work carried out on site"})
    assert res.status_code == 200, res.text
    res = api("POST", f"/api/tasks/{task_id}/verify", "officer", json={"approve": True, "note": "Checked"})
    assert res.status_code == 200, res.text


def _finish_all(api) -> None:
    case = _case(api)
    _finish(api, "water", _task(case, "Water Operations Cell")["task_id"])
    _finish(api, "drain", _task(case, "Sewer Maintenance Cell")["task_id"])
    _finish(api, "road", _task(case, "Road Inspection Cell")["task_id"])


def _status(ticket_id: str = "GRV-P-1") -> str:
    with session_scope() as db:
        return db.get(Ticket, ticket_id).status


def test_single_category_keeps_its_own_department_and_creates_no_tasks(env):
    _submit(text="A water pipe is leaking near the temple.", category="C003")
    with session_scope() as db:
        assert db.get(Ticket, "GRV-P-1").parent_department_id == WATER
    assert engine.load("GRV-P-1") is None
    assert env("GET", "/api/parent-cases", "senior").json()["cases"] == []


def test_one_submission_gets_one_parent_and_three_execution_tasks(env):
    _submit()
    case = _case(env)
    with session_scope() as db:
        assert db.query(Ticket).count() == 1
        assert db.get(Ticket, "GRV-P-1").parent_department_id == DRAIN
    assert case["total_tasks"] == 3 and len(case["assigned_execution_departments"]) == 3
    assert case["parent_department_name"] == "Sewer Maintenance Cell" and case["selection_basis"] == "ROOT_CAUSE"
    assert case["parent_officer_id"] == "U-drain" and case["overall_sla_deadline"]
    road = _task(case, "Road Inspection Cell")
    assert road["status"] == "BLOCKED" and len(road["depends_on"]) == 2
    assert _task(case, "Water Operations Cell")["status"] == "READY"
    assert _task(case, "Sewer Maintenance Cell")["status"] == "READY"
    assert case["blocked_tasks"] == 1 and case["coordination_status"] == "WAITING_ON_DEPENDENCY"


def test_parent_is_not_simply_the_first_or_classified_category(env):
    # classified as road: two independent root causes tie, so the nodal authority coordinates
    _submit(category="C001")
    case = _case(env)
    assert case["parent_department_id"] == NODAL and case["selection_basis"] == "NODAL_AUTHORITY"
    assert case["total_tasks"] == 3


def test_no_clear_primary_department_goes_to_the_nodal_authority(env):
    _submit(text="A water pipe is leaking and the streetlight is not working.", category="C009")
    case = _case(env, "nodal")
    assert case["parent_department_id"] == NODAL and case["total_tasks"] == 2


def test_independent_work_runs_in_parallel_and_dependent_work_unlocks(env):
    _submit()
    case = _case(env)
    water, drain, road = (_task(case, n)["task_id"] for n in
                          ("Water Operations Cell", "Sewer Maintenance Cell", "Road Inspection Cell"))
    for who, task in (("water", water), ("drain", drain)):
        assert env("POST", f"/api/tasks/{task}/status", who, json={"status": "IN_PROGRESS"}).status_code == 200
    assert env("POST", f"/api/tasks/{road}/status", "road", json={"status": "IN_PROGRESS"}).status_code == 409
    _finish(env, "water", water)
    assert _task(_case(env), "Road Inspection Cell")["status"] == "BLOCKED"  # drainage still open
    _finish(env, "drain", drain)
    case = _case(env)
    assert _task(case, "Road Inspection Cell")["status"] == "READY" and case["completion_percent"] == 67
    res = env("PUT", f"/api/tasks/{water}/dependencies", "senior", json={"depends_on": [road], "reason": "test cycle"})
    assert res.status_code in {409, 422}


def test_duplicate_tasks_are_not_created(env):
    _submit()
    with session_scope() as db:
        parent_case.on_submitted(db, "GRV-P-1")
        parent_case.add_issue(db, db.get(Ticket, "GRV-P-1"), "C003")
    assert _case(env)["total_tasks"] == 3


def test_only_the_parent_or_a_senior_sees_and_coordinates_the_case(env):
    _submit()
    assert [c["ticket_id"] for c in env("GET", "/api/parent-cases", "drain").json()["cases"]] == ["GRV-P-1"]
    assert env("GET", "/api/parent-cases", "water").json()["cases"] == []
    assert env("GET", "/api/parent-cases/GRV-P-1", "water").status_code == 403
    assert env("GET", "/api/parent-cases", "citizen").status_code == 403
    case = _case(env, "drain")
    road = _task(case, "Road Inspection Cell")["task_id"]
    # the parent coordinates but cannot complete or verify another department's work
    assert env("POST", f"/api/tasks/{road}/complete", "drain", json={"note": "We did it"}).status_code == 403
    water = _task(case, "Water Operations Cell")["task_id"]
    assert env("POST", f"/api/tasks/{water}/verify", "drain", json={"approve": True}).status_code == 403
    assert env("POST", "/api/parent-cases/GRV-P-1/request-update", "water",
               json={"task_id": road, "note": "Update please"}).status_code == 403
    assert env("POST", "/api/parent-cases/GRV-P-1/request-update", "drain",
               json={"task_id": road, "note": "Update please"}).status_code == 200


def test_closure_needs_the_parents_consolidated_approval(env):
    _submit()
    approve = lambda who: env("POST", "/api/parent-cases/GRV-P-1/approve-closure", who,
                              json={"note": "Drain, pipe and road restored"})
    assert approve("drain").status_code == 409  # unfinished work
    _finish_all(env)
    case = _case(env, "drain")
    assert _status() == "ASSIGNED" and case["parent_case_status"] == "AWAITING_PARENT_APPROVAL" and case["can_approve"]
    direct = env("POST", "/api/grievances/GRV-P-1/status", "officer", json={"status": "RESOLVED"})
    assert direct.status_code == 403 and "approval" in direct.text
    assert approve("water").status_code == 403 and approve("officer").status_code == 403
    assert approve("drain").status_code == 200
    assert _status() == "RESOLVED_PENDING_CITIZEN"


def test_reopening_a_task_voids_the_approval_and_reblocks_dependants(env):
    _submit()
    case = _case(env)
    water = _task(case, "Water Operations Cell")["task_id"]
    _finish(env, "water", water)
    res = env("POST", "/api/parent-cases/GRV-P-1/reopen-task", "drain",
              json={"task_id": water, "note": "The pipe is leaking again"})
    assert res.status_code == 200, res.text
    assert _task(res.json(), "Water Operations Cell")["status"] == "READY"
    assert env("POST", "/api/parent-cases/GRV-P-1/reopen-task", "water",
               json={"task_id": water, "note": "Not allowed here"}).status_code == 403


def test_rejected_work_returns_to_the_department(env):
    _submit()
    water = _task(_case(env), "Water Operations Cell")["task_id"]
    env("POST", f"/api/tasks/{water}/complete", "water", json={"note": "Work carried out on site"})
    env("POST", f"/api/tasks/{water}/verify", "officer", json={"approve": False, "note": "Still leaking"})
    assert _task(_case(env), "Water Operations Cell")["status"] == "REJECTED"
    with session_scope() as db:
        assert db.query(Notification).filter(Notification.user_id == "U-drain").count() >= 2


def test_overdue_child_task_and_parent_breach_are_seen_and_escalated(env):
    _submit()
    case = _case(env)
    deadline = case["overall_sla_deadline"]
    water = _task(case, "Water Operations Cell")["task_id"]
    early = env("POST", "/api/parent-cases/GRV-P-1/escalate-task", "drain", json={"task_id": water, "note": "Too early"})
    assert early.status_code == 409
    with session_scope() as db:
        engine.process_overdue(db, now=datetime.now(timezone.utc) + timedelta(days=30))
        engine.process_overdue(db, now=datetime.now(timezone.utc) + timedelta(days=31))
    events = [e["type"] for e in engine.load("GRV-P-1")["events"]]
    assert events.count("PARENT_SLA_BREACHED") == 1 and "TASK_OVERDUE" in events
    env("PATCH", f"/api/tasks/{water}", "senior", json={"deadline": "2020-01-01T00:00:00Z"})
    case = _case(env, "drain")
    assert case["overdue_tasks"] == 1 and case["coordination_status"] == "ATTENTION"
    assert case["overall_sla_deadline"] == deadline
    assert env("POST", "/api/parent-cases/GRV-P-1/escalate-task", "drain",
               json={"task_id": water, "note": "Two days overdue"}).status_code == 200


def test_reassigning_a_task_or_the_parent_never_resets_the_grievance_sla(env):
    _submit()
    case = _case(env)
    deadline = case["overall_sla_deadline"]
    water = _task(case, "Water Operations Cell")["task_id"]
    res = env("POST", f"/api/tasks/{water}/transfer", "senior",
              json={"department_id": ROAD, "reason": "Excavation is needed first"})
    assert res.status_code == 200, res.text
    record = next(t for t in res.json()["tasks"] if t["task_id"] == water)["transfers"][-1]
    assert env("POST", f"/api/transfers/{record['transfer_id']}/accept", "senior", json={}).status_code == 200
    assert _case(env)["parent_department_id"] == DRAIN
    change = lambda who: env("PUT", "/api/parent-cases/GRV-P-1/department", who,
                             json={"department_id": NODAL, "reason": "Needs district coordination"})
    assert change("officer").status_code == 403
    case = change("senior").json()
    assert case["parent_department_id"] == NODAL and case["overall_sla_deadline"] == deadline
    assert case["parent_history"][0]["department_id"] == DRAIN


def test_citizen_sees_one_grievance_with_simple_progress(env):
    _submit()
    _finish(env, "water", _task(_case(env), "Water Operations Cell")["task_id"])
    view = env("GET", "/api/grievances/GRV-P-1/tasks", "citizen").json()
    assert view["coordinating_department"] == "Sewer Maintenance Cell" and view["ticket_id"] == "GRV-P-1"
    assert view["progress_percent"] == 33 and view["expected_by"]
    assert [e["text"] for e in view["timeline"]] == ["Complaint registered", "Pipeline leakage completed"]
    assert "officer" not in str(view).lower() and "@example" not in str(view)
    assert env("GET", "/api/grievances/GRV-P-1/tasks", "other").status_code == 403
    with session_scope() as db:
        assert any("1 of 3" in n.body for n in db.query(Notification).filter(Notification.user_id == "U-citizen").all())


def test_sensitive_grievances_are_not_split_automatically(env):
    _submit(sensitive=True, restricted=True)
    assert engine.load("GRV-P-1") is None


def test_existing_grievances_are_backfilled_safely(env):
    with session_scope() as db:
        db.add(Ticket(ticket_id="GRV-OLD", draft_id="D-OLD", user_id="U-citizen", department_id=WATER,
                      status="CLOSED", category_id="C003"))
    with session_scope() as db:
        assert parent_case.backfill(db)["to_set"] == 1
        assert not db.get(Ticket, "GRV-OLD").parent_department_id
        parent_case.backfill(db, apply=True)
    with session_scope() as db:
        ticket = db.get(Ticket, "GRV-OLD")
        assert ticket.parent_department_id == WATER and ticket.status == "CLOSED"
        assert parent_case.backfill(db, apply=True)["already_set"] == 1


def test_chat_confirm_gate_creates_one_grievance_with_its_tasks(env):
    with session_scope() as db:
        db.add(Draft(draft_id="DRF-GATE", user_id="U-citizen", session_id="S-1", category_id="C008",
                     category="Sanitation and Waste", subcategory="Blocked drainage", description=TEXT,
                     language="en", location="Ardhapur", broad_location_taluka="Ardhapur", urgency="HIGH"))
    res = env("POST", "/api/drafts/DRF-GATE/confirm", "citizen", json={})
    assert res.status_code == 200, res.text
    ticket_id = res.json()["ticket_id"]
    case = _case(env, ticket=ticket_id)
    assert case["total_tasks"] == 3 and case["parent_department_id"] == DRAIN
    with session_scope() as db:
        assert db.query(Ticket).count() == 1


def test_split_issues_of_one_message_join_one_grievance(env, monkeypatch):
    monkeypatch.setenv("INTAKE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("INTAKE_ROUTING_ENABLED", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(knowledge, "operational", lambda dept: True)
    monkeypatch.setattr(knowledge, "policy", lambda row, dept: {
        "category_id": row.category_id, "department_id": row.responsible_department_id})
    from app.api.classification import seal

    with session_scope() as db:
        for dept in (DRAIN, WATER):
            db.get(Department, dept).jurisdictions_json = ["Ardhapur"]
        db.add(Publication(version="v1", snapshot={}, actor="test"))
        db.add(Message(id="M-1", owner="U-citizen", original=seal("two problems"), request_key="k-000001"))
        for key, cid, dept in (("I-1", "C008", DRAIN), ("I-2", "C003", WATER)):
            db.add(Issue(id=key, message_id="M-1", status="AWAITING_CONFIRMATION", details=seal({
                "taxonomy_version": "v1", "category_id": cid, "department_id": dept, "language": "en",
                "source": "drainage blocked in Ardhapur", "cleaned_query": "The drainage is blocked in Ardhapur"})))
    tickets = []
    for key in ("I-1", "I-2"):
        res = env("POST", f"/api/v1/grievance-intake/{key}/confirm", "citizen", json={"revision": 1})
        assert res.status_code == 200, res.text
        tickets.append(res.json()["ticket_id"])
    assert tickets[0] == tickets[1]
    with session_scope() as db:
        assert db.query(Ticket).count() == 1
    case = _case(env, ticket=tickets[0])
    assert sorted(case["assigned_execution_departments"]) == ["Sewer Maintenance Cell", "Water Operations Cell"]
