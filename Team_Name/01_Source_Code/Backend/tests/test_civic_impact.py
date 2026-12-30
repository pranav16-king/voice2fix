"""Civic Impact Intelligence: the six scenarios, scoring rules, permissions and audit."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents.predictive import civic_impact as engine
from app.core.config import Settings, get_settings
from app.core.database import session_scope
from app.db.models import AuditLog, Ticket, WorkOrder
from scripts import demo_civic as demo


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2", "GEMINI_API_KEY", "BREVO_API_KEY",
                "QDRANT_URL", "CLOUDINARY_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    get_settings.cache_clear()
    from app.main import create_app

    demo.seed()
    yield demo.Api(TestClient(create_app()))
    get_settings.cache_clear()


def _list(api, who="officer", query=""):
    return api.ok("GET", f"/api/civic/incidents{query}", who)["incidents"]


def _detail(api, incident_id, who="officer"):
    return api.ok("GET", f"/api/civic/incidents/{incident_id}", who)


def test_1_high_public_impact_water_disruption(api):
    item = _detail(api, "INC-DEMO-WATER")
    factors = item["factors"]
    assert item["band"] in {"HIGH", "CRITICAL"} and item["state"] == "COMPLETE"
    assert factors["severity"]["score"] >= 65 and factors["urgency"]["score"] >= 70
    assert factors["population"]["score"] == 95 and "120" in factors["population"]["evidence"][0]
    assert _list(api)[0]["incident_id"] == "INC-DEMO-WATER"
    assert {a["code"] for a in item["alerts"]} >= {"ESSENTIAL_SERVICE", "SLA_APPROACHING", "NO_RECORDED_ACTION"}
    assert all(f["evidence"] and f["sources"] for f in factors.values() if f["status"] == "KNOWN")


def test_2_duplicate_reports_are_one_incident_and_not_double_counted(api):
    item = _detail(api, "INC-DEMO-ROAD")
    assert [c["ticket_id"] for c in item["complaints"]] == [f"GRV-CIV-20{n}" for n in range(1, 6)]
    assert sum(1 for i in _list(api) if i["locality"] == "Vazirabad") == 1
    assert item["factors"]["recurrence"]["score"] == 0  # five copies of one episode are not five episodes
    population = item["factors"]["population"]
    assert population["score"] == 45 and "lower bound" in population["evidence"][0]
    assert population["confidence"] < 0.5


def test_3_missing_population_is_unknown_and_score_is_provisional(api):
    item = _detail(api, "GRV-CIV-301")
    population = item["factors"]["population"]
    assert population["status"] == "UNKNOWN" and population["score"] is None and population["contribution"] is None
    assert population["missing_reason"]
    assert item["state"] == "PROVISIONAL" and item["evidence_completeness"] == 80
    assert item["missing_factors"] == ["Population impact"] and "provisional" in item["calculation"]
    known = [f for f in item["factors"].values() if f["status"] == "KNOWN"]
    assert item["score"] == pytest.approx(sum(f["contribution"] for f in known), abs=0.3)
    with_zero = sum(f["score"] * f["weight"] for f in known)
    assert item["score"] > with_zero  # unknown was not treated as zero


def test_4_repeat_after_resolution(api):
    item = _detail(api, "GRV-CIV-402")
    recurrence = item["factors"]["recurrence"]
    assert recurrence["score"] == 50 and "GRV-CIV-401" in recurrence["evidence"][0]
    assert "REPEAT_AFTER_RESOLUTION" in {a["code"] for a in item["alerts"]}
    assert [c["ticket_id"] for c in item["complaints"]] == ["GRV-CIV-402"]  # episodes stay separate
    previous = next(i for i in _list(api, query="?include_resolved=true") if i["incident_id"] == "GRV-CIV-401")
    assert previous["open"] is False and previous["alerts"] == []


def test_5_sensitive_complaints_stay_restricted(api):
    with session_scope() as db:
        before = db.get(Ticket, "GRV-CIV-501").status
    assert "GRV-CIV-501" not in {i["incident_id"] for i in _list(api)}
    assert api("GET", "/api/civic/incidents/GRV-CIV-501", "officer")[0] == 404
    assert "Kautha" not in str(api.ok("GET", "/api/civic/hotspots", "officer"))
    assert "GRV-CIV-501" not in str(api.ok("GET", "/api/civic/alerts", "officer"))
    assert "GRV-CIV-501" in {i["incident_id"] for i in _list(api, who="cell")}
    with session_scope() as db:
        assert db.get(Ticket, "GRV-CIV-501").status == before


def test_6_same_complaint_count_different_impact(api):
    items = {i["incident_id"]: i for i in _list(api)}
    water, light = items["INC-DEMO-WATER"], items["GRV-CIV-402"]
    assert water["complaint_count"] == light["complaint_count"] == 1
    assert water["score"] > light["score"] + 15
    assert "Population impact 95" in water["calculation"]


def test_aggregates_carry_no_citizen_text_or_identity(api):
    for path in ("overview", "incidents", "hotspots", "alerts"):
        body = str(api.ok("GET", f"/api/civic/{path}", "officer"))
        for private in ("pipeline is still leaking", "U-CITIZEN", "@demo.example.com", "9000000", "latitude"):
            assert private not in body, (path, private)


def test_access_control(api):
    assert api.client.get("/api/civic/overview").status_code == 401
    assert api("GET", "/api/civic/overview", "citizen")[0] == 403
    water = {i["incident_id"] for i in _list(api, who="water")}
    assert water == {"INC-DEMO-WATER"}
    assert api("GET", "/api/civic/incidents/INC-DEMO-ROAD", "water")[0] == 404
    assert api("POST", "/api/civic/incidents/INC-DEMO-ROAD/actions", "water",
               json={"action": "ACKNOWLEDGE", "reason": "not ours"})[0] == 404


def test_filters_and_pagination(api):
    everything = api.ok("GET", "/api/civic/incidents?limit=2&offset=2", "officer")
    assert everything["total"] == 4 and len(everything["incidents"]) == 2
    assert {i["band"] for i in _list(api, query="?band=high")} == {"HIGH"}
    assert [i["incident_id"] for i in _list(api, query="?locality=taroda")] == ["GRV-CIV-301"]
    assert all(i["alerts"] for i in _list(api, query="?attention=true"))
    overview = api.ok("GET", "/api/civic/overview", "officer")
    assert overview["total"] == 5 and overview["open"] == everything["total"] == sum(overview[b] for b in ("critical", "high", "medium", "low"))


def test_officer_actions_are_audited_and_change_nothing_else(api):
    with session_scope() as db:
        ticket = db.get(Ticket, "GRV-CIV-101")
        before = (ticket.status, ticket.priority_band, ticket.sla_deadline, db.query(WorkOrder).count())
    path = "/api/civic/incidents/INC-DEMO-WATER/actions"
    assert api("POST", path, "officer", json={"action": "DECISION", "reason": ""})[0] == 422
    assert api("POST", path, "officer", json={"action": "FORWARD", "reason": "please review"})[0] == 422
    saved = api.ok("POST", path, "officer", 201,
                   json={"action": "RECOMMEND_INSPECTION", "reason": "Inspect the main pipeline"})
    assert saved["by"] == "U-OFFICER" and saved["score_at_action"] > 0
    asked = api.ok("POST", path, "officer", 201,
                   json={"action": "REQUEST_INFORMATION", "reason": "Confirm households affected"})
    assert asked["reply_request_id"]  # tracked in Pending Replies
    detail = _detail(api, "INC-DEMO-WATER")
    assert [a["action"] for a in detail["actions"]] == ["RECOMMEND_INSPECTION", "REQUEST_INFORMATION"]
    assert "NO_RECORDED_ACTION" not in {a["code"] for a in detail["alerts"]}
    with session_scope() as db:
        ticket = db.get(Ticket, "GRV-CIV-101")
        assert (ticket.status, ticket.priority_band, ticket.sla_deadline, db.query(WorkOrder).count()) == before
        actions = {a.action for a in db.query(AuditLog).all()}
        assert {"CIVIC_IMPACT_SCORED", "CIVIC_RECOMMEND_INSPECTION"} <= actions


def test_score_audit_is_written_only_when_evidence_changes(api):
    def scored() -> int:
        with session_scope() as db:
            return db.query(AuditLog).filter(AuditLog.action == "CIVIC_IMPACT_SCORED").count()

    _list(api)
    first = scored()
    _list(api)
    assert scored() == first == 6  # including the resolved and the restricted one


def test_synthetic_history_is_labelled_and_never_used_in_production(api, monkeypatch):
    recurrence = _detail(api, "INC-DEMO-WATER")["factors"]["recurrence"]
    assert any("SYNTHETIC" in e for e in recurrence["evidence"]) and "synthetic archive" in recurrence["sources"]
    monkeypatch.setattr(get_settings(), "app_env", "production")
    with session_scope() as db:
        _, _, history = engine.load_problems(db)
    assert history == {}


def test_weights_and_bands_are_configurable(monkeypatch):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    known = {"status": "KNOWN", "score": 70.0, "confidence": 0.8, "evidence": []}
    unknown = {"status": "UNKNOWN", "score": None, "confidence": 0.0, "evidence": []}
    build = lambda *names: {n: dict(known if n in names else unknown) for n in engine.FACTORS}
    monkeypatch.setenv("CIVIC_BAND_HIGH", "75")
    get_settings.cache_clear()
    assert engine.calculate_score(build(*engine.FACTORS))["band"] == "MEDIUM"
    weak = engine.calculate_score(build("vulnerability", "recurrence"))
    assert weak["state"] == "INSUFFICIENT_EVIDENCE" and weak["evidence_completeness"] == 25
    nothing = engine.calculate_score(build())
    assert nothing["score"] is None and nothing["band"] == "UNSCORED"
    get_settings.cache_clear()
