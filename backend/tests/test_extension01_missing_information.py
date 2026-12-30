"""Extension 01: new rules reach open grievances; citizens are asked only for what is missing."""

from __future__ import annotations

from app.core.database import get_session_factory, session_scope
from app.core.mongo import get_mongo_database
from app.db.models import Ticket, TicketTimeline
from app.services.multi_issue_extractor import combine_required_fields
from app.services import reliability
from tests.test_multi_dept_orchestrator import _submit, orch_env  # noqa: F401

FIELDS = [
    {"name": "meter_serial", "type": "text", "label": "Meter serial", "required": True, "categories": ["C001"]},
    {"name": "road_type", "type": "choice", "label": "Road type", "required": True, "categories": ["C001"],
     "allowed_values": ["Main road", "Lane"]},
]


def test_policy_defined_fields_are_extracted_validated_and_asked_independently():
    issues = [{"category": "ROAD_DAMAGE", "category_id": "C001"}]
    definitions = [
        {"name": "meter_serial", "type": "text", "label": "Meter serial", "required": True,
         "question": "What is the meter serial?", "categories": ["C001"]},
        {"name": "road_type", "type": "choice", "label": "Road type", "required": True,
         "allowed_values": ["Main road", "Lane"], "categories": ["C001"]},
    ]
    result = combine_required_fields(
        issues, [], text="Meter serial: MS-7. Road type: lane.", field_definitions=definitions,
    )
    assert result["missing_fields"] == []
    assert result["provided_fields"] == {"meter_serial": "MS-7", "road_type": "Lane"}

    invalid = combine_required_fields(
        issues, [], text="Meter serial: MS-7. Road type: highway.", field_definitions=definitions,
    )
    assert invalid["missing_fields"] == ["road_type"]
    assert invalid["questions"] == ["Please provide road type."]


def _apply(client, h, **extra):
    policy = {"policy_version": "V3", "field_definitions": FIELDS, **extra}
    response = client.post("/api/policies/apply", json={"policy": policy}, headers=h["admin"])
    assert response.status_code == 200, response.text


def _ticket(client, h):
    _, body = _submit(client, h["citizen"], "Potholes have damaged the road near Vishnupuri.")
    return body["ticket_id"]


def _missing(client, h, ticket_id):
    response = client.get(f"/api/grievances/{ticket_id}/missing-information", headers=h["citizen"])
    assert response.status_code == 200, response.text
    return [f["name"] for f in response.json()["fields"]]


def _answer(client, headers, ticket_id, **answers):
    return client.post(f"/api/grievances/{ticket_id}/missing-information", json={"answers": answers}, headers=headers)


def test_only_missing_fields_are_asked_and_the_grievance_is_kept(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id = _ticket(client, h)
    assert _missing(client, h, ticket_id) == []
    _apply(client, h)
    assert _missing(client, h, ticket_id) == ["meter_serial", "road_type"]

    assert _answer(client, h["citizen"], ticket_id, road_type="highway").status_code == 422
    assert _answer(client, h["admin"], ticket_id, meter_serial="MS-7").status_code == 403
    assert _answer(client, h["citizen"], ticket_id, meter_serial="MS-7").status_code == 200
    assert _missing(client, h, ticket_id) == ["road_type"]
    assert _answer(client, h["citizen"], ticket_id, meter_serial="other").status_code == 409
    assert _answer(client, h["citizen"], ticket_id, road_type="lane").status_code == 200
    with session_scope() as db:
        assert db.query(Ticket).count() == 1
        collected = db.get(Ticket, ticket_id).analysis_snapshot_json["collected_fields"]
        assert collected["meter_serial"] == "MS-7" and collected["road_type"] == "Lane"


def test_a_missing_field_is_followed_up_once_and_closed_when_answered(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id = _ticket(client, h)
    _apply(client, h)

    def tick():
        with get_session_factory()() as db:
            reliability.run_followup_cycle(db)
        return [d["status"] for d in get_mongo_database()["citizen_followups"].find({"question_type": "missing_information"})]

    assert len(tick()) == 1 and len(tick()) == 1
    assert _answer(client, h["citizen"], ticket_id, meter_serial="MS-7", road_type="Lane").status_code == 200
    assert tick() == ["ANSWERED"]


def test_a_grievance_without_work_orders_is_migrated_once(orch_env):  # noqa: F811
    client, h = orch_env
    ticket_id = _ticket(client, h)
    with session_scope() as db:
        ticket = db.get(Ticket, ticket_id)
        from app.db.models import WorkOrder

        db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).delete()
        created = ticket.created_at
    rules = [{"category_id": "C001", "category": "ROAD_DAMAGE", "department_id": "D005", "sla_hours": 36}]
    for _ in range(2):
        _apply(client, h, rules=rules)
    with session_scope() as db:
        ticket = db.get(Ticket, ticket_id)
        assert ticket.department_id == "D005"
        assert abs((ticket.sla_deadline - created).total_seconds() - 36 * 3600) < 2
        events = db.query(TicketTimeline).filter(TicketTimeline.ticket_id == ticket_id,
                                                 TicketTimeline.event_type == "POLICY_MIGRATED").all()
        assert len(events) == 1
