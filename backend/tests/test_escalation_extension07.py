"""Extension 07: reopening and escalation, on the isolated mongomock database."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.agents.action import execute_tool
from app.agents.action.agent import PolicyGuardrailError
from app.core.config import get_settings
from app.core.database import init_db, session_scope
from app.core.security import create_access_token
from app.db.models import Department, DepartmentHierarchyPolicy, Ticket, User
from app.main import create_app
from app.services import escalation

PEOPLE = {
    "citizen": ("U-CIT", "citizen", None),
    "other": ("U-OTH", "citizen", None),
    "duty": ("U-DUTY", "department", "D001"),
    "supervisor": ("U-SUP", "supervisor", None),
    "senior": ("U-ADM", "admin", None),
}
TICKET = "GRV-EXT07-1"


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ESCALATION_DEMO_ENABLED", "true")
    monkeypatch.setenv("BREVO_API_KEY", "")
    get_settings.cache_clear()
    init_db()
    with session_scope() as db:
        db.add(Department(department_id="D001", department_name="Roads"))
        for name, (uid, role, dept) in PEOPLE.items():
            db.add(
                User(
                    user_id=uid,
                    full_name=name.title(),
                    email=f"{name}@example.test",
                    normalized_email=f"{name}@example.test",
                    mobile_number=f"900000{len(uid)}{name[:3]}",
                    normalized_mobile=f"900000{len(uid)}{name[:3]}",
                    pseudonym=f"P-{uid}",
                    role=role,
                    department_id=dept,
                )
            )
        db.add(
            Ticket(
                ticket_id=TICKET,
                draft_id="DRF-1",
                user_id="U-CIT",
                department_id="D001",
                department="Roads",
                assignee_id="Roads - Duty Officer",
                status="ASSIGNED",
                sla_deadline=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )
    client = TestClient(create_app())
    headers = {
        name: {"Authorization": "Bearer " + create_access_token(user_id=uid, role=role, email=f"{name}@example.test")}
        for name, (uid, role, _dept) in PEOPLE.items()
    }
    yield client, headers
    get_settings.cache_clear()


def _ticket() -> Ticket:
    with session_scope() as db:
        return db.get(Ticket, TICKET)


def _scan(after_hours: float = 0) -> dict:
    with session_scope() as db:
        return escalation.process_overdue(db, now=datetime.now(timezone.utc) + timedelta(hours=after_hours))


def _resolve() -> None:
    with session_scope() as db:
        ticket = db.get(Ticket, TICKET)
        ticket.status = "RESOLVED_PENDING_CITIZEN"
        ticket.resolved_at = datetime.now(timezone.utc)


def _dispute(client, headers, who: str = "citizen"):
    return client.post(f"/api/grievances/{TICKET}/dispute", headers=headers[who], json={"reason": "Still broken"})


def _summary(client, headers, who: str = "senior") -> dict:
    res = client.get(f"/api/grievances/{TICKET}/escalations", headers=headers[who])
    assert res.status_code == 200, res.text
    return res.json()


def test_dispute_reopens_same_grievance_and_escalates_one_level(env):
    client, headers = env
    _resolve()
    res = _dispute(client, headers)
    assert res.status_code == 200, res.text
    assert res.json()["ticket"]["ticket_id"] == TICKET
    assert res.json()["ticket"]["status"] == "REOPENED"
    with session_scope() as db:
        assert db.query(Ticket).count() == 1
    data = _summary(client, headers)
    assert (data["level"], data["label"]) == (2, "Escalated")
    assert data["owner"] == "Supervisor: Supervisor"
    types = [e["event_type"] for e in data["events"]]
    assert types == ["CITIZEN_DISPUTED", "ESCALATED"]
    assert data["events"][0]["disputed_by"] == "U-CIT"
    assert data["original"]["assignee"] == "Roads - Duty Officer"


def test_missed_deadlines_climb_the_ladder_then_need_a_human(env):
    client, headers = env
    first = _scan()
    assert first["escalated"] == 1
    assert _summary(client, headers)["level_name"] == "Supervisor"
    assert _scan()["escalated"] == 0  # new deadline is in the future

    assert _scan(after_hours=49)["escalated"] == 1
    assert _summary(client, headers)["level_name"] == "Senior Officer"

    assert _scan(after_hours=200)["escalated"] == 1
    data = _summary(client, headers)
    assert data["needs_human"] and data["label"] == "Awaiting Human Intervention"
    assert _ticket().status == "ASSIGNED"  # still open
    assert _scan(after_hours=999)["escalated"] == 0

    assert [e["to_level"] for e in data["events"]] == [2, 3, 3]
    assert data["events"][1]["previous_owner"] == "Supervisor: Supervisor"
    assert all(e["previous_deadline"] for e in data["events"])
    assert data["events"][0]["notification"] == {"in_app": "SENT", "email": "UNAVAILABLE"}
    queue = client.get("/api/escalations/human-intervention", headers=headers["supervisor"]).json()
    assert [i["ticket_id"] for i in queue["items"]] == [TICKET]


def test_same_trigger_escalates_only_once_even_concurrently(env):
    client, headers = env
    moment = datetime.now(timezone.utc)

    def run(_):
        with session_scope() as db:
            return escalation.process_missed_deadline(db, db.get(Ticket, TICKET), now=moment)

    stale = _ticket()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, range(4)))
    assert sum(1 for r in results if r) == 1
    with session_scope() as db:  # replaying the old, already-handled deadline changes nothing
        assert escalation.process_missed_deadline(db, stale, now=moment) is None
    assert len(_summary(client, headers)["events"]) == 1


def test_repeated_dispute_is_rejected(env):
    client, headers = env
    _resolve()
    assert _dispute(client, headers).status_code == 200
    assert _dispute(client, headers).status_code == 409
    assert len(_summary(client, headers)["events"]) == 2


def test_only_the_owner_can_dispute_and_only_after_resolution(env):
    client, headers = env
    assert _dispute(client, headers).status_code == 409
    _resolve()
    assert _dispute(client, headers, "other").status_code == 403
    assert client.get(f"/api/grievances/{TICKET}/escalations", headers=headers["other"]).status_code == 403
    assert client.post("/api/escalations/process", headers=headers["citizen"]).status_code == 403
    assert client.post(f"/api/escalations/demo/{TICKET}/miss-deadline", headers=headers["citizen"]).status_code == 403


def test_citizen_view_hides_staff_details(env):
    client, headers = env
    _scan()
    data = _summary(client, headers, "citizen")
    assert data["owner"] == "Supervisor" and data["original"] is None
    assert not {"previous_owner", "new_owner", "notification"} & set(data["events"][0])


def test_human_decision_is_required_to_close(env):
    client, headers = env
    for hours in (0, 49, 200):
        _scan(after_hours=hours)
    with pytest.raises(PolicyGuardrailError), session_scope() as db:
        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": TICKET, "status": "RESOLVED"},
            actor_type="DEPARTMENT",
            actor_id="U-DUTY",
            actor_role="department",
            ticket_id=TICKET,
        )
    body = {"decision": "EXTEND", "note": "Contractor booked for Friday", "extend_hours": 48}
    url = f"/api/grievances/{TICKET}/human-decision"
    assert client.post(url, headers=headers["duty"], json=body).status_code == 403
    res = client.post(url, headers=headers["supervisor"], json=body)
    assert res.status_code == 200, res.text
    assert res.json()["needs_human"] is False
    assert res.json()["events"][-1]["event_type"] == "HUMAN_DECISION"
    assert client.post(url, headers=headers["supervisor"], json=body).status_code == 409


def test_demo_clock_walks_the_ladder_and_is_off_in_production(env, monkeypatch):
    client, headers = env
    url = f"/api/escalations/demo/{TICKET}/miss-deadline"
    levels = [client.post(url, headers=headers["senior"]).json() for _ in range(3)]
    assert [d["level"] for d in levels] == [2, 3, 3] and levels[-1]["needs_human"]
    assert all(e["simulated"] for e in levels[-1]["events"])
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert client.post(url, headers=headers["senior"]).status_code == 404


def test_escalation_with_no_supervisor_still_tells_a_senior(env):
    with session_scope() as db:
        db.get(User, "U-SUP").is_active = False
    [event] = _scan()["events"]
    assert event["new_owner"] == "Supervisor: not yet appointed"
    assert event["notification"]["in_app"] == "SENT"


def test_an_interrupted_dispute_can_be_retried(env, monkeypatch):
    client, headers = env
    _resolve()
    real = escalation.escalate_dispute

    def fail(*args, **kwargs):
        raise escalation.EscalationError("database unavailable", 503)

    monkeypatch.setattr(escalation, "escalate_dispute", fail)
    assert _dispute(client, headers).status_code == 503
    monkeypatch.setattr(escalation, "escalate_dispute", real)
    assert _dispute(client, headers).status_code == 200
    assert _summary(client, headers)["level"] == 2
    assert _ticket().reopen_count == 1
    assert _dispute(client, headers).status_code == 409


def test_a_ticket_resolved_during_a_scan_is_not_escalated(env):
    with session_scope() as db:
        stale = db.get(Ticket, TICKET)
        _resolve()  # another officer, another session
        assert escalation.process_missed_deadline(db, stale) is None
    assert escalation.get_state(TICKET) is None


def test_configured_hierarchy_can_have_more_than_three_levels(env):
    with session_scope() as db:
        db.add(User(
            user_id="U-COMM", full_name="Commissioner", email="commissioner@example.test",
            normalized_email="commissioner@example.test", mobile_number="9000000000",
            normalized_mobile="9000000000", pseudonym="P-U-COMM", role="admin",
        ))
        db.add(DepartmentHierarchyPolicy(
            hierarchy_id="D001:v1", department_id="D001", version=1, active=True, updated_by="U-ADM",
            levels_json=[
                {"label": "Duty Officer", "role": "department", "user_ids": ["U-DUTY"], "response_hours": 12},
                {"label": "Supervisor", "role": "supervisor", "user_ids": ["U-SUP"], "response_hours": 24},
                {"label": "Senior Officer", "role": "admin", "user_ids": ["U-ADM"], "response_hours": 36},
                {"label": "Commissioner", "role": "admin", "user_ids": ["U-COMM"], "response_hours": 48},
            ],
        ))

    events = []
    for expected_level in (2, 3, 4, 4):
        with session_scope() as db:
            ticket = db.get(Ticket, TICKET)
            moment = ticket.sla_deadline + timedelta(minutes=1)
            event = escalation.process_missed_deadline(db, ticket, now=moment)
            events.append(event)
            assert event["to_level"] == expected_level

    assert [event["event_type"] for event in events] == ["ESCALATED", "ESCALATED", "ESCALATED", "HUMAN_INTERVENTION_REQUIRED"]
    with session_scope() as db:
        data = escalation.summary(db.get(Ticket, TICKET), db)
    assert data["level"] == 4
    assert data["level_name"] == "Commissioner"
    assert data["needs_human"] is True
