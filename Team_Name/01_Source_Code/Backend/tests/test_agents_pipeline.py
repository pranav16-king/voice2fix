"""End-to-End 6-Agent Cooperative Pipeline, WorkOrder Lifecycle, Dispute Loop, and Live Seed Tests."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import AuditLog, NotificationLedger, Ticket, WorkOrder
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.live_seed import seed_live_grievances
from seed.run import run_seed


@pytest.fixture()
def env_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "pipeline.db"
    qdrant_dir = tmp_path / "qdrant"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("CLOUDINARY_URL", "")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("brevo_sende_email", "")
    monkeypatch.setenv("brevo_api_key", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-pipeline-tests-32bytes")

    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_agents_pipeline"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    clear_events_for_tests()
    reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def _jpeg_bytes() -> bytes:
    img = Image.new("RGB", (320, 240), color=(90, 140, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _auth_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_full_draft_modify_confirm_workorder_dispute_loop(env_client: TestClient) -> None:
    cit_hdrs = _auth_headers(env_client, "priya@example.com", "Citizen@1234")
    admin_hdrs = _auth_headers(env_client, "admin@voice2fix.gov", "Admin@1234")
    pwd_hdrs = _auth_headers(env_client, "D021@example.invalid", "Dept@1234")
    from app.db.models import WebhookTarget

    with get_session_factory()() as db:
        if db.get(WebhookTarget, "WT-021") is None:
            db.add(
                WebhookTarget(
                    target_id="WT-021",
                    name="Road Inspection Cell Mock Hub",
                    department_id="D021",
                    url="http://localhost:8000/api/mock/dept/road-inspection-cell",
                    secret="test-secret-d021",
                    events_json=["ticket.routed", "ticket.assigned", "workorder.created", "workorder.status_changed", "ticket.disputed"],
                    mode="MOCK",
                    active=True,
                )
            )
            db.commit()

    # 1. Chat message in Marathi creates Draft (DRF-...) — ZERO tickets created before Confirm!
    chat_res = env_client.post(
        "/api/chat/message",
        headers=cit_hdrs,
        json={"text": "विष्णुपुरी गेट २ जवळच्या मुख्य रस्त्यावर खूप खोल खड्डे आहेत, रात्री दुचाकी घसरत आहेत."},
    )
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    draft = chat_data["draft"]
    draft_id = draft["draft_id"]
    assert draft_id.startswith("DRF-")
    assert draft["version"] == 1
    assert draft["language"] == "mr"
    assert draft["category_id"] == "C001"
    assert draft["category"] == "Roads and Infrastructure"
    assert draft["subcategory"] == "Potholes / damaged roads"
    assert draft["department_id"] == "D021"
    assert draft["department"] == "Road Inspection Cell"
    assert env_client.get("/api/grievances", headers=cit_hdrs).json()["total"] == 0

    # 2. Live voice-to-text submission persists as clean 'text' message and drafts cleanly
    voice_res = env_client.post(
        "/api/chat/message",
        headers=cit_hdrs,
        json={
            "text": "Shivaji Nagar Ward 5 pipeline leakage near market",
            "language": "en",
            "source_mode": "VOICE",
        },
    )
    assert voice_res.status_code == 200
    assert voice_res.json()["draft"]["category_id"] == "C003"
    voice_session = env_client.get(
        f"/api/chat/sessions/{voice_res.json()['session_id']}",
        headers=cit_hdrs,
    ).json()
    assert any(
        m["sender"] == "user" and m["kind"] == "text" and m["metadata"].get("source_mode") == "VOICE"
        for m in voice_session["messages"]
    )

    # Cancel voice draft so it never becomes a ticket
    cancel_res = env_client.post(f"/api/drafts/{voice_res.json()['draft']['draft_id']}/cancel", headers=cit_hdrs)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["draft"]["status"] == "CANCELLED"
    assert env_client.post(f"/api/drafts/{voice_res.json()['draft']['draft_id']}/confirm", headers=cit_hdrs).status_code == 422

    # 3. Chat patch modifies ONLY location on draft 1 -> v2
    patch_res = env_client.post(
        f"/api/drafts/{draft_id}/patch",
        headers=cit_hdrs,
        json={"instruction": "location बदल, Gate 2 नाही, Gate 4 आहे"},
    )
    assert patch_res.status_code == 200
    assert "location" in patch_res.json()["changed_fields"]
    assert "Gate 4" in patch_res.json()["draft"]["location"]
    assert patch_res.json()["draft"]["version"] == 2

    # 4. Manual edit + Polish suggestion preserves Marathi language
    manual_res = env_client.put(
        f"/api/drafts/{draft_id}",
        headers=cit_hdrs,
        json={"urgency": "HIGH", "location": "Vishnupuri, Gate 4"},
    )
    assert manual_res.status_code == 200
    assert manual_res.json()["draft"]["version"] == 3
    assert manual_res.json()["polish_suggestion"]["verified"] is False

    # 5. Photo upload with EXIF strip + unverified AI note
    att_res = env_client.post(
        f"/api/drafts/{draft_id}/attachments?analyse=true",
        headers=cit_hdrs,
        files={"file": ("pothole.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert att_res.status_code == 201
    assert att_res.json()["attachment"]["ai_note"]["verified"] is False

    # 6. Confirm Gate creates GRV-... ticket and runs all 6 agents on same trace_id
    conf_res = env_client.post(f"/api/drafts/{draft_id}/confirm", headers=cit_hdrs, json={"submit_anyway": True})
    assert conf_res.status_code == 200
    pipe = conf_res.json()
    ticket_id = pipe["ticket_id"]
    assert ticket_id.startswith("GRV-")
    assert pipe["department_id"] == "D021"
    # Non-sensitive mapped categories always AUTO_ROUTE (never stalled in HUMAN_REVIEW);
    # low/empty RAG evidence keeps confidence honest and blocks AUTO_RESOLVE only.
    if pipe["policy"]["confidence"].get("missing_evidence"):
        assert pipe["policy"]["decision"] == "AUTO_ROUTE"
        assert pipe["policy"]["rule_applied"] == "P-ROUTE"
    else:
        assert pipe["policy"]["decision"] in {"AUTO_ROUTE", "AUTO_RESOLVE"}
    assert pipe["rag_evidence"]["verified"] is False
    assert pipe["trace_id"]

    # Mock dept inbox received signed webhook!
    inbox = env_client.get("/api/mock/dept/road-inspection-cell", headers=admin_hdrs)
    assert inbox.status_code == 200
    assert any(item["ticket_id"] == ticket_id and item["signature_valid"] for item in inbox.json()["items"])

    # 7. Department WorkOrder lifecycle: list -> ACCEPT -> IN_PROGRESS -> RESOLVE with after-photo
    wo_list = env_client.get("/api/workorders", headers=pwd_hdrs).json()["workorders"]
    wo = next(w for w in wo_list if w["ticket_id"] == ticket_id)
    wo_id = wo["workorder_id"]

    acc = env_client.patch(f"/api/workorders/{wo_id}/status", headers=pwd_hdrs, json={"status": "ACCEPTED"})
    assert acc.status_code == 200
    assert acc.json()["status"] == "ACCEPTED"

    prog = env_client.patch(f"/api/workorders/{wo_id}/status", headers=pwd_hdrs, json={"status": "IN_PROGRESS"})
    assert prog.status_code == 200
    assert prog.json()["status"] == "IN_PROGRESS"

    res_wo = env_client.post(
        f"/api/workorders/{wo_id}/resolve",
        headers=pwd_hdrs,
        files={"after_photo": ("fixed.jpg", _jpeg_bytes(), "image/jpeg")},
        data={"resolution_note": "Pothole filled and compacted with cold mix"},
    )
    assert res_wo.status_code == 200
    assert res_wo.json()["status"] == "RESOLVED"
    assert res_wo.json()["after_photo_url"].startswith(("/api/media/file/", "https://res.cloudinary.com/"))
    assert res_wo.json()["ai_photo_check"]["verified"] is False

    # Citizen detail endpoint returns before/after photos + attachments + work_order summary
    det_res = env_client.get(f"/api/grievances/{ticket_id}", headers=cit_hdrs)
    assert det_res.status_code == 200
    det_t = det_res.json()["ticket"]
    assert det_t["after_photo_url"] == res_wo.json()["after_photo_url"]
    assert det_t["before_photo_url"] is not None
    assert det_t["work_order"]["work_order_id"] == wo_id
    assert len(det_t["attachments"]) >= 1

    # 8. Citizen Dispute Loop -> auto-reopens ticket & workorder -> Human review (R-09) -> Confirm closes
    disp = env_client.post(
        f"/api/grievances/{ticket_id}/dispute",
        headers=cit_hdrs,
        json={"reason": "Patch washed away after rain; crater still present"},
    )
    assert disp.status_code == 200
    assert disp.json()["ticket"]["status"] == "REOPENED"
    assert disp.json()["ticket"]["was_disputed"] is True
    assert disp.json()["ticket"]["reopen_count"] == 1

    # Re-evaluating policy after dispute must enforce R-09 -> HUMAN_REVIEW (never AUTO_RESOLVE!)
    re_pol = env_client.post(f"/api/policy/evaluate/{ticket_id}", headers=admin_hdrs, json={})
    assert re_pol.status_code == 200
    assert re_pol.json()["decision"] == "HUMAN_REVIEW"
    assert re_pol.json()["rule_applied"] == "R-09"

    # Human resolves again & citizen confirms resolution
    env_client.post(
        f"/api/review/{ticket_id}/resolve",
        headers=admin_hdrs,
        json={"resolution_note": "Re-laid full asphalt layer and inspected"},
    )
    conf_final = env_client.post(
        f"/api/grievances/{ticket_id}/confirm-resolution",
        headers=cit_hdrs,
        json={"note": "Road is smooth now, confirmed"},
    )
    assert conf_final.status_code == 200
    assert conf_final.json()["ticket"]["status"] == "CLOSED"

    # 9. Trace directory & RAG verification & translation frontend contract
    trace_res = env_client.get(f"/api/traces/{ticket_id}", headers=admin_hdrs)
    assert trace_res.status_code == 200
    assert len(trace_res.json()["spans"]) >= 4

    ver_res = env_client.post("/api/rag/verify", headers=admin_hdrs)
    assert ver_res.status_code == 200
    assert "V1" in ver_res.json()["checks"]
    assert ver_res.json()["checks"]["V11"] == "PASS"


def test_translation_frontend_target_lang_and_live_seed_cluster_predictive(
    env_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _mock_google_chunked(_self: Any, text: str) -> str:
        mapping = {
            "Submit Grievance": "तक्रार नोंदवा",
            "Water Supply": "पाणीपुरवठा",
            "Pipeline leakage": "पाइपलाइन गळती",
        }
        lines = []
        for line in text.splitlines():
            for idx in range(10):
                marker = f"__TXT{idx}__"
                if line.startswith(marker):
                    orig = line[len(marker):]
                    lines.append(f"{marker}{mapping.get(orig, orig)}")
                    break
        return "\n".join(lines) if lines else mapping.get(text, text)

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _mock_google_chunked)

    # Test frontend TranslatorProvider payload shape (`target_lang`, `source_lang`) via chunked translator
    tr = env_client.post(
        "/api/translate",
        json={"texts": ["Submit Grievance", "Water Supply", "Pipeline leakage"], "target_lang": "mr", "source_lang": "auto"},
    )
    assert tr.status_code == 200
    assert tr.json()["target"] == "mr"
    assert tr.json()["translations"] == ["तक्रार नोंदवा", "पाणीपुरवठा", "पाइपलाइन गळती"]
    assert tr.json()["translated"] == ["तक्रार नोंदवा", "पाणीपुरवठा", "पाइपलाइन गळती"]

    # Run startup live_seed directly on seeded DB
    db = get_session_factory()()
    try:
        summary = seed_live_grievances(db)
        assert summary["skipped"] is False
        assert len(summary["tickets_created"]) == 4
    finally:
        db.close()

    admin_hdrs = _auth_headers(env_client, "admin@voice2fix.gov", "Admin@1234")
    d001_hdrs = _auth_headers(env_client, "pwd@example.invalid", "Dept@1234")
    d002_hdrs = _auth_headers(env_client, "water@example.invalid", "Dept@1234")
    d018_hdrs = _auth_headers(env_client, "childprotection@example.invalid", "Dept@1234")

    # Verify WorkOrders populated for D001/D021, D002/D022, D018
    assert len(env_client.get("/api/workorders", headers=admin_hdrs).json()["workorders"]) >= 3
    assert len(env_client.get("/api/workorders", headers=d018_hdrs).json()["workorders"]) >= 1

    # Verify Shivaji Nagar water leak cluster has member_count == 2 and Z1-Z9 PASS
    incidents = env_client.get("/api/incidents", headers=admin_hdrs).json()["incidents"]
    clusters = [i for i in incidents if i["member_count"] >= 2]
    assert len(clusters) >= 1
    cluster = clusters[0]
    assert cluster["category_id"] == "C003"
    assert cluster["unique_reporters"] == 2
    assert len(cluster["members"]) == 2
    assert cluster["members"][0]["ticket_id"] != cluster["members"][1]["ticket_id"]

    # Split test & notify-all fan-out ledger check
    notify_res = env_client.post(
        f"/api/incidents/{cluster['incident_id']}/notify-all",
        headers=admin_hdrs,
        json={"message": "Water tanker deployed while repair crew fixes valve."},
    )
    assert notify_res.status_code == 200
    assert notify_res.json()["notified_count"] == 2

    dedup_ver = env_client.get("/api/dedup/verify", headers=admin_hdrs).json()
    assert dedup_ver["status"] == "HEALTHY"

    # Predictive SLA Risk, Baselines, Alerts, Backtest, Bottleneck Insights
    risk_res = env_client.get("/api/predict/risk", headers=admin_hdrs).json()
    assert len(risk_res["risks"]) >= 4
    assert len(risk_res["baselines"]) == 40

    alerts_res = env_client.get("/api/alerts", headers=admin_hdrs).json()
    assert len(alerts_res["alerts"]) >= 1
    first_alert_id = alerts_res["alerts"][0]["alert_id"]
    ack = env_client.post(f"/api/alerts/{first_alert_id}/ack", headers=admin_hdrs, json={"reason": "Assigned backup crew"})
    assert ack.status_code == 200
    assert ack.json()["state"] == "ACKNOWLEDGED"

    backtest = env_client.get("/api/predict/backtest", headers=admin_hdrs).json()
    assert backtest["evaluated_cases"] > 0

    insights = env_client.get("/api/insights/bottlenecks", headers=admin_hdrs).json()
    assert len(insights["insights"]) >= 1
    assert insights["insights"][0]["verified"] is False

    # Smart Intent Routing (Query vs Grievance), Manual Draft Creation, and 3D Robot Viewer Assets
    cit_hdrs = _auth_headers(env_client, "priya@example.com", "Citizen@1234")
    before_drafts = len(env_client.get("/api/drafts", headers=cit_hdrs).json()["drafts"])

    q_res = env_client.post(
        "/api/chat/message",
        headers=cit_hdrs,
        json={"text": "What is the status of my complaints?", "language": "en", "intent": "query"},
    )
    assert q_res.status_code == 200
    q_data = q_res.json()
    assert q_data["intent"] == "query"
    assert q_data["draft"] is None
    assert q_data["agent_steps"] == []
    assert q_data["bot_message"]
    assert len(env_client.get("/api/drafts", headers=cit_hdrs).json()["drafts"]) == before_drafts

    m_res = env_client.post(
        "/api/drafts/manual",
        headers=cit_hdrs,
        json={
            "category": "Roads and Footpaths",
            "location": "Station Road Near Clock Tower",
            "ward": "Ward 2",
            "urgency": "HIGH",
            "description": "Deep crater on station road causing traffic jams.",
            "language": "en",
        },
    )
    assert m_res.status_code == 201
    m_data = m_res.json()
    assert m_data["intent"] == "grievance"
    assert m_data["draft"]["status"] == "DRAFT_READY"
    assert m_data["draft"]["location"] == "Station Road Near Clock Tower"
    assert len(m_data["agent_steps"]) >= 3

    viewer_res = env_client.get("/api/assets/3d/robot-viewer?theme=dark&state=listening")
    assert viewer_res.status_code == 200
    assert "GLTFLoader" in viewer_res.text
    glb_res = env_client.get("/api/assets/3d/robot.glb")
    assert glb_res.status_code == 200
    assert len(glb_res.content) > 1_000_000
