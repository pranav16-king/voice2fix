"""Comprehensive tests for Voice2Fix Persistent Conversational Memory, Qdrant Isolation,
Multi-Turn Draft Merging, Grounded Description, Polish Draft, Mandatory Location Validation,
Review & Explicit Confirmation Gate, and Sensitive Policy Preservation.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.intake.agent import (
    confirm_draft_and_run_pipeline,
    patch_draft_by_instruction,
    polish_text_for_draft,
    process_intake_message,
)
from app.agents.intake.draft_commands import draft_command
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.nlp import invalidate_gazetteer_cache
from app.core.security import create_access_token, hash_password
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import CategoryMaster, Draft, Ticket, User
from app.main import create_app
from app.services import grievance_index, memory as mem_svc, vector
from app.services.events import clear_events_for_tests


@pytest.fixture()
def officer_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "officer.db"
    qdrant_dir = tmp_path / "qdrant_officer"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-officer-memory-32bytes")

    _MEM_CACHE.clear()
    invalidate_gazetteer_cache()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_conversational_memory_officer"])
    vector.reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    grievance_index.reconcile(history=True, seed_missing_sql=True)

    app = create_app()
    with TestClient(app) as client:
        with get_session_factory()() as db:
            u1 = User(
                user_id="USR-MEM-1",
                full_name="Citizen One",
                email="cit1@example.com",
                password_hash=hash_password("Pass@1234"),
                role="citizen",
                pseudonym="ANON-MEM1",
                preferred_language="en",
                is_active=True,
                email_verified=True,
            )
            u2 = User(
                user_id="USR-MEM-2",
                full_name="Citizen Two",
                email="cit2@example.com",
                password_hash=hash_password("Pass@1234"),
                role="citizen",
                pseudonym="ANON-MEM2",
                preferred_language="en",
                is_active=True,
                email_verified=True,
            )
            db.add_all([u1, u2])
            db.commit()
        yield client

    invalidate_gazetteer_cache()
    clear_events_for_tests()
    vector.reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()


def _hdrs(uid: str, email: str) -> dict[str, str]:
    tok = create_access_token(user_id=uid, role="citizen", email=email, token_version=0)
    return {"Authorization": f"Bearer {tok}"}


def test_multiturn_water_pipeline_memory_and_mandatory_location_gate(officer_env: TestClient) -> None:
    hdrs = _hdrs("USR-MEM-1", "cit1@example.com")
    sess = "SES-MEM-WATER-1"

    # Turn 1: initial complaint WITHOUT location -> cannot submit yet!
    r1 = officer_env.post(
        "/api/chat/message",
        headers=hdrs,
        json={"session_id": sess, "text": "There is a water pipeline leaking near my area.", "source_mode": "VOICE", "intent": "grievance"},
    )
    assert r1.status_code == 200
    d1 = r1.json()["draft"]
    assert d1["category_id"] == "C003"
    assert d1["can_submit"] is False
    assert d1["conversation_state"] == "AWAITING_CLARIFICATION"
    assert d1["last_asked_field"] == "location"
    draft_id = d1["draft_id"]

    # Mandatory location MUST block submission even with submit_anyway=True!
    blocked = officer_env.post(
        f"/api/drafts/{draft_id}/confirm",
        headers=hdrs,
        json={"submit_anyway": True},
    )
    assert blocked.status_code == 422
    assert "location" in blocked.json()["detail"].lower()

    # Turn 2: short answer "CIDCO, Nanded." updates SAME draft, preserves C003!
    r2 = officer_env.post(
        "/api/chat/message",
        headers=hdrs,
        json={"session_id": sess, "draft_id": draft_id, "text": "CIDCO, Nanded.", "source_mode": "TEXT", "intent": "grievance"},
    )
    assert r2.status_code == 200
    d2 = r2.json()["draft"]
    assert d2["draft_id"] == draft_id
    assert d2["version"] == 2
    assert d2["category_id"] == "C003"
    assert d2["broad_location_locality"] == "CIDCO"
    assert d2["district"] == "Nanded"
    assert d2["can_submit"] is True
    assert d2["last_asked_field"] == "landmark"

    # Turn 3: landmark reply combined with CIDCO & Nanded (does NOT overwrite!)
    r3 = officer_env.post(
        "/api/chat/message",
        headers=hdrs,
        json={"session_id": sess, "draft_id": draft_id, "text": "Near the government school.", "source_mode": "VOICE", "intent": "grievance"},
    )
    d3 = r3.json()["draft"]
    assert d3["draft_id"] == draft_id
    assert d3["category_id"] == "C003"
    assert d3["broad_location_locality"] == "CIDCO"
    assert "government school" in d3["landmark"].lower()
    assert "CIDCO" in d3["location"]
    assert "government school" in d3["location"].lower()
    assert d3["last_asked_field"] == "duration_text"

    # Turn 4: duration + impact -> reaches AWAITING_CITIZEN_CONFIRMATION!
    r4 = officer_env.post(
        "/api/chat/message",
        headers=hdrs,
        json={"session_id": sess, "draft_id": draft_id, "text": "Three days. A lot of water is being wasted. 18 people are affected.", "source_mode": "TEXT", "intent": "grievance"},
    )
    d4 = r4.json()["draft"]
    assert d4["draft_id"] == draft_id
    assert d4["category_id"] == "C003"
    assert d4["duration_text"] == "3 days"
    assert d4["affected_people"]["count"] == 18
    assert d4["ready_for_review"] is True
    assert d4["conversation_state"] == "AWAITING_CITIZEN_CONFIRMATION"
    assert d4["presented_for_review_version"] == d4["version"]

    # Explicit confirmation with stale version MUST be rejected!
    stale_ver = officer_env.post(
        f"/api/drafts/{draft_id}/confirm",
        headers=hdrs,
        json={"submit_anyway": False, "expected_version": 1},
    )
    assert stale_ver.status_code == 422

    # Turn 5: explicit correction updates duration and invalidates prior review version
    r5 = officer_env.post(
        f"/api/drafts/{draft_id}/patch",
        headers=hdrs,
        json={"instruction": "Make it 5 days, not 3 days."},
    )
    assert r5.status_code == 200
    d5 = r5.json()["draft"]
    assert d5["version"] == 5
    assert d5["duration_text"] == "5 days"
    assert "5 days" in d5["description"]
    assert d5["category_id"] == "C003"

    # Turn 6: Polish Draft with apply=true keeps category/location/urgency intact and increments version
    p = officer_env.post(
        f"/api/drafts/{draft_id}/polish",
        headers=hdrs,
        json={"apply": True, "language": "en"},
    )
    assert p.status_code == 200
    d6 = p.json()["draft"]
    assert d6["version"] == 6
    assert d6["category_id"] == "C003"
    assert "CIDCO" in d6["location"]
    assert "CIDCO" in d6["description"]

    # Confirm latest version -> creates real ticket GRV-... once, idempotent on retry!
    c1 = officer_env.post(
        f"/api/drafts/{draft_id}/confirm",
        headers=hdrs,
        json={"submit_anyway": False, "expected_version": d6["version"]},
    )
    assert c1.status_code == 200
    tid = c1.json()["ticket_id"]
    assert tid.startswith("GRV-")
    assert c1.json()["department_id"] == "D022"

    c2 = officer_env.post(
        f"/api/drafts/{draft_id}/confirm",
        headers=hdrs,
        json={"submit_anyway": False, "expected_version": d6["version"]},
    )
    assert c2.status_code == 200
    assert c2.json()["ticket_id"] == tid
    assert c2.json().get("already_submitted") is True


def test_qdrant_conversation_memory_strict_isolation_between_users_and_drafts(officer_env: TestClient) -> None:
    hdr1 = _hdrs("USR-MEM-1", "cit1@example.com")
    hdr2 = _hdrs("USR-MEM-2", "cit2@example.com")

    r1 = officer_env.post(
        "/api/chat/message",
        headers=hdr1,
        json={"session_id": "SES-ISO-1", "text": "Streetlight broken near secret school in Shivaji Nagar.", "intent": "grievance"},
    )
    d1_id = r1.json()["draft"]["draft_id"]

    r2 = officer_env.post(
        "/api/chat/message",
        headers=hdr2,
        json={"session_id": "SES-ISO-2", "text": "Blocked drainage overflowing in Itwara.", "intent": "grievance"},
    )
    d2_id = r2.json()["draft"]["draft_id"]

    hits_u1 = mem_svc.retrieve_relevant_memory(
        user_id="USR-MEM-1", session_id="SES-ISO-1", draft_id=d1_id, query="drainage Itwara", limit=5
    )
    hits_u2 = mem_svc.retrieve_relevant_memory(
        user_id="USR-MEM-2", session_id="SES-ISO-2", draft_id=d2_id, query="streetlight secret school", limit=5
    )
    assert all("Itwara" not in (h.get("text") or "") for h in hits_u1)
    assert all("secret school" not in (h.get("text") or "") for h in hits_u2)

    # Cross-user lookup must return 0 hits!
    cross = mem_svc.retrieve_relevant_memory(
        user_id="USR-MEM-2", session_id="SES-ISO-1", draft_id=d1_id, query="streetlight", limit=5
    )
    assert cross == []


def test_multiple_open_drafts_ask_clarification_instead_of_mixing(officer_env: TestClient) -> None:
    db = get_session_factory()()
    try:
        u1 = db.query(User).filter(User.user_id == "USR-MEM-1").first()
        assert u1 is not None
        db.add_all([
            Draft(draft_id="DRF-M-1", user_id="USR-MEM-1", session_id="SES-MULTI", status="COLLECTING", category_id="C001", category="Roads", subcategory="Potholes", description="Pothole", description_en="Pothole"),
            Draft(draft_id="DRF-M-2", user_id="USR-MEM-1", session_id="SES-MULTI", status="COLLECTING", category_id="C003", category="Water", subcategory="Leak", description="Leak", description_en="Leak"),
        ])
        db.commit()
        res = process_intake_message(db, user=u1, session_id="SES-MULTI", text="Shivaji Nagar", intent_hint="grievance")
        assert res["needs_draft_selection"] is True
        assert set(res["open_draft_ids"]) == {"DRF-M-1", "DRF-M-2"}
    finally:
        db.close()


def test_ten_plus_updates_preserve_earlier_facts_and_sensitive_policy(officer_env: TestClient) -> None:
    hdrs = _hdrs("USR-MEM-1", "cit1@example.com")
    r = officer_env.post(
        "/api/chat/message",
        headers=hdrs,
        json={"session_id": "SES-10T", "text": "Exposed live electric wire sparking on the road.", "intent": "grievance"},
    )
    draft = r.json()["draft"]
    did = draft["draft_id"]
    assert draft["category_id"] == "C010"
    assert draft["is_possibly_sensitive"] is True

    # Sensitive case text must NOT be stored verbatim in Qdrant memory!
    qhits = mem_svc.retrieve_relevant_memory(
        user_id="USR-MEM-1", session_id="SES-10T", draft_id=did, query="electric wire", limit=5
    )
    assert all((h.get("text") or "") == "" for h in qhits)

    updates = [
        "CIDCO",
        "Nanded",
        "Near central bus stand",
        "Since yesterday morning",
        "Around 15 households are scared",
        "Actually near the primary school",
        "Make it 3 days, not yesterday",
        "Children walk past this pole every morning",
        "Already complained last week with no action",
        "Please send a lineman urgently for repair",
    ]
    latest = draft
    for txt in updates:
        resp = officer_env.post(
            "/api/chat/message",
            headers=hdrs,
            json={"session_id": "SES-10T", "draft_id": did, "text": txt, "intent": "grievance"},
        )
        assert resp.status_code == 200
        latest = resp.json()["draft"]

    assert latest["draft_id"] == did
    assert latest["version"] >= 11
    assert latest["category_id"] == "C010"
    assert latest["is_possibly_sensitive"] is True
    assert latest["broad_location_locality"] == "CIDCO"
    assert "primary school" in latest["landmark"].lower()
    assert latest["duration_text"] == "3 days"
    assert latest["instruction_count"] == 11


def test_draft_commands_reject_negations_and_questions_and_accept_multilingual_confirm() -> None:
    assert draft_command("Submit grievance.") == "submit"
    assert draft_command("Yes, submit this grievance.") == "submit"
    assert draft_command("ही तक्रार सबमिट करा.") == "submit"
    assert draft_command("इस शिकायत को जमा करें") == "submit"
    assert draft_command("Polish draft") == "polish"
    assert draft_command("Review draft") == "review"
    assert draft_command("Start a new grievance") == "new_grievance"
    # Negations & questions MUST NEVER submit!
    assert draft_command("Don't submit this grievance") is None
    assert draft_command("Wait, submit later") is None
    assert draft_command("How do I submit this grievance?") is None
    assert draft_command("तक्रार सबमिट करू नका") is None
