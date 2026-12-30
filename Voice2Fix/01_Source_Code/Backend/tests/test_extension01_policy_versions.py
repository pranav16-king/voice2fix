"""Extension 01: ordered, validated, reversible runtime policy updates."""

from __future__ import annotations

from tests.test_multi_dept_orchestrator import _submit, orch_env  # noqa: F401  (fixture)


def _rule(sla: int, **extra):
    return {"category_id": "C001", "category": "ROAD_DAMAGE", "department_id": "D001", "sla_hours": sla, **extra}


def _apply(client, h, version, **policy):
    return client.post("/api/policies/apply", json={"policy": {"policy_version": version, **policy}}, headers=h["admin"])


def _active(client, h):
    return client.get("/api/policies/orchestration", headers=h["admin"]).json()["policy_version"]


def test_versions_must_advance_one_at_a_time(orch_env):  # noqa: F811
    client, h = orch_env  # starts on V2
    assert _apply(client, h, "V4", rules=[_rule(48)]).status_code == 409
    assert _apply(client, h, "V1", rules=[_rule(48)]).status_code == 409
    assert _active(client, h) == "V2"
    assert _apply(client, h, "V3", rules=[_rule(96)]).status_code == 200
    assert _apply(client, h, "V4", rules=[_rule(48)]).status_code == 200
    stale = _apply(client, h, "V3", rules=[_rule(96)])
    assert stale.status_code == 409 and "older" in stale.text
    assert _apply(client, h, "V4", rules=[_rule(24)]).status_code == 409
    assert _active(client, h) == "V4"


def test_repeat_apply_stores_no_new_version(orch_env):  # noqa: F811
    client, h = orch_env
    assert _apply(client, h, "V3", rules=[_rule(96)]).status_code == 200
    assert _apply(client, h, "V3", rules=[_rule(96)]).status_code == 200
    history = client.get("/api/policies/history", headers=h["admin"]).json()
    assert [v["policy_version"] for v in history["applied"]] == ["V3", "V2"]


def test_unknown_keys_and_undefined_fields_are_rejected_and_recorded(orch_env):  # noqa: F811
    client, h = orch_env
    for bad in (
        {"banana": True},
        {"rules": [_rule(48, colour="red")]},
        {"rules": [_rule(48, required_fields=["meter_serial"])]},
        {"field_definitions": [{"name": "x1", "type": "script", "label": "X"}]},
    ):
        response = _apply(client, h, "V3", **bad)
        assert response.status_code == 422, (bad, response.text[:300])
    assert _active(client, h) == "V2"
    history = client.get("/api/policies/history", headers=h["admin"]).json()
    assert len(history["rejected"]) == 4


def test_a_defined_field_may_be_required(orch_env):  # noqa: F811
    client, h = orch_env
    response = _apply(
        client, h, "V3",
        rules=[_rule(48, required_fields=["meter_serial"])],
        field_definitions=[{"name": "meter_serial", "type": "text", "label": "Meter serial"}],
    )
    assert response.status_code == 200, response.text


def test_rollback_restores_previous_rules_as_a_new_version(orch_env):  # noqa: F811
    client, h = orch_env
    _, body = _submit(client, h["citizen"], "Potholes have damaged the road near Vishnupuri.")
    ticket_id = body["ticket_id"]

    def road_sla():
        detail = client.get(f"/api/grievances/{ticket_id}/orchestration", headers=h["admin"]).json()
        return detail["work_orders"][0]["sla_hours"]

    before = road_sla()
    assert _apply(client, h, "V3", rules=[_rule(24)]).status_code == 200
    assert road_sla() == 24
    response = client.post("/api/policies/rollback", json={}, headers=h["admin"])
    assert response.status_code == 200, response.text
    assert _active(client, h) == "V4" and road_sla() == before
    assert client.post("/api/policies/rollback", json={}, headers=h["citizen"]).status_code == 403
