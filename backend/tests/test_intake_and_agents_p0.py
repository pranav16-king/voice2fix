"""Workstream 3 P0 tests: structured location gazetteer, classification confirm,
shared EmbeddingProvider, sensitivity-first pipeline order, trace privacy, and RAG provenance gate.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.agents import action, duplicate, policy, predictive, rag
from app.agents.duplicate import agent as duplicate_agent
from app.agents.intake import agent as intake_agent
from app.agents.intake import classifier as ai
from app.agents.intake import knowledge
from app.core import nlp
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.intake import Issue, Message, Publication
from app.db.models import (
    Department,
    Draft,
    GrievanceHistory,
    Incident,
    IncidentMember,
    Notification,
    Ticket,
    User,
)
from app.main import create_app
from app.services import vector
from app.services.events import clear_events_for_tests
from seed.run import run_seed
from tests.test_agents_pipeline import _auth_headers


@pytest.fixture()
def ws3_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "ws3.db"
    qdrant_dir = tmp_path / "qdrant"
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
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    monkeypatch.setenv("EMBEDDING_API_URL", "")
    monkeypatch.setenv("DEMO_SYNTHETIC_EVIDENCE", "false")
    monkeypatch.delenv("PUBLISH_DEMO_TRACES", raising=False)
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-ws3-intake-agents-32bytes")

    _MEM_CACHE.clear()
    nlp.invalidate_gazetteer_cache()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_intake_and_agents_p0"])
    vector.reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    nlp.invalidate_gazetteer_cache()
    clear_events_for_tests()
    vector.reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def test_resolve_structured_location_aliases_inference_conflicts_and_no_fake_gps(
    ws3_client: TestClient,
) -> None:
    with get_session_factory()() as db:
        cidco_nanded = nlp.resolve_structured_location(db, "Pipeline leak in CIDCO, Nanded")
        assert cidco_nanded["taluka"] == "Nanded"
        assert cidco_nanded["locality"] == "CIDCO"
        assert cidco_nanded["location_id"] == "LOC-NANDED-CIDCO"
        assert cidco_nanded["taluka_id"] == "JURISDICTION-NANDED"
        assert cidco_nanded["locality_id"] == "LOCALITY-CIDCO"
        assert cidco_nanded["parent_conflict"] is False
        assert cidco_nanded["needs_clarification"] is False
        assert cidco_nanded["coordinates"] is not None
        assert cidco_nanded["coordinates"]["precision"] == "taluka"
        assert cidco_nanded["coordinates"]["is_exact_gps"] is False

        # Backward-compatible tuple helper NEVER leaks taluka centroid as exact GPS
        compat = nlp.extract_taluka_and_locality(db, "Pipeline leak in CIDCO, Nanded")
        assert compat[1] == "Nanded"
        assert compat[2] == "CIDCO"
        assert compat[3] == "LOC-NANDED-CIDCO"
        assert compat[4] is None and compat[5] is None

        # Locality-only submission infers parent taluka Nanded unambiguously
        cidco_only = nlp.resolve_structured_location(db, "No water in CIDCO since morning")
        assert cidco_only["taluka"] == "Nanded"
        assert cidco_only["locality"] == "CIDCO"
        assert cidco_only["location_id"] == "LOC-NANDED-CIDCO"
        assert cidco_only["location_source"] == "gazetteer_locality_inferred_taluka"
        assert cidco_only["parent_conflict"] is False

        # Conflicting locality vs stated taluka -> conflict, clarification, coordinates=None
        conflict = nlp.resolve_structured_location(db, "CIDCO, Bhokar water issue")
        assert conflict["parent_conflict"] is True
        assert conflict["needs_clarification"] is True
        assert conflict["coordinates"] is None
        assert conflict["location_id"] == "UNKNOWN"
        assert conflict["location_precision"] == "conflict"
        assert len(conflict["candidates"]) >= 2

        # Devanagari phrase matching ("शिवाजी नगर रोड" -> Shivaji Nagar, plus non-alias suffix phrases)
        dev_known = nlp.resolve_structured_location(db, "शिवाजी नगर रोड येथे कचरा आहे")
        assert dev_known["locality"] == "Shivaji Nagar"
        assert dev_known["taluka"] == "Nanded"
        assert dev_known["location_id"] == "LOC-NANDED-SHIVAJI_NAGAR"

        dev_phrase = nlp.resolve_structured_location(db, "लक्ष्मी नगर मध्ये पाणी नाही")
        assert dev_phrase["locality"] == "लक्ष्मी नगर"
        assert dev_phrase["location_id"].startswith("LOC-UNKNOWN-")
        assert "AREA-" not in dev_phrase["location_id"]

        # Missing taluka aliases (EN + Devanagari variants)
        for text, expected in (
            ("Pothole in Deglur town", "Degloor"),
            ("Road issue in Naigaon Khairgaon", "Naigaon"),
            ("मुखेड़ गावात पाणी बंद", "Mukhed"),
            ("देगलुर येथे दिवा बंद", "Degloor"),
        ):
            res = nlp.resolve_structured_location(db, text)
            assert res["taluka"] == expected, (text, res)
            assert res["coordinates"]["precision"] == "taluka"
            assert res["coordinates"]["is_exact_gps"] is False

        # Never emits legacy AREA-* IDs even when parent taluka is unknown
        unknown_parent = nlp.resolve_structured_location(db, "Pothole on Station Road")
        assert unknown_parent["location_id"] == "LOC-UNKNOWN-STATION_ROAD"
        assert not unknown_parent["location_id"].startswith("AREA-")


def test_gazetteer_ttl_cache_avoids_repeated_history_distinct(
    ws3_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nlp.invalidate_gazetteer_cache()
    with get_session_factory()() as db:
        first = nlp.resolve_structured_location(db, "CIDCO")
        assert first["taluka"] == "Nanded"

        orig_query = db.query

        def _fail_on_history(*args: Any, **kwargs: Any) -> Any:
            if args and getattr(args[0], "class_", None) is GrievanceHistory:
                raise AssertionError("Expected TTL-cached gazetteer, not uncached GrievanceHistory query")
            return orig_query(*args, **kwargs)

        monkeypatch.setattr(db, "query", _fail_on_history)
        second = nlp.resolve_structured_location(db, "CIDCO, Nanded")
        assert second["location_id"] == "LOC-NANDED-CIDCO"


def test_classification_confirm_preserves_locality_and_blocks_parent_conflict(
    ws3_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "intake_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(cfg, "intake_embedding_model", None)

    citizen = _auth_headers(ws3_client, "priya@example.com", "Citizen@1234")
    admin = _auth_headers(ws3_client, "admin@voice2fix.gov", "Admin@1234")

    proposal = ws3_client.get("/api/v1/admin/taxonomy/proposal", headers=admin).json()
    pub_res = ws3_client.post(
        "/api/v1/admin/taxonomy/publish",
        headers=admin,
        json={"approved": True, "rules": proposal["rules"], "reviewed_version": proposal["version"]},
    )
    assert pub_res.status_code == 200

    # Mark D001 and D021 (C001 Potholes owner) operational so routing_enabled confirm creates a Draft + Ticket
    with get_session_factory()() as db:
        for did, email in (("D001", "pwd-live@nanded.gov.in"), ("D021", "roadinsp-live@nanded.gov.in")):
            d_row = db.get(Department, did)
            assert d_row is not None
            d_row.is_real_contact = True
            d_row.contact_email = email
            d_row.mock_webhook_id = ""
            d_row.contact_channel = "Email"
        db.commit()

    def _ask(self: Any, stage: str, schema: Any, instruction: str, data: dict[str, Any]) -> Any:
        if stage == "rewrite":
            return ai.Rewrite(
                language="en",
                secondary=[],
                cleaned_query=data["original"],
                edits=[],
                uncertain_spans=[],
                needs_clarification=False,
            )
        if stage == "intent":
            return ai.Split(intent="NEW_GRIEVANCE", spans=[data["original"]], danger=False)
        return ai.Choice(
            selected="M001" if stage == "CLASSIFYING_MAIN" else "C001",
            alternatives=[],
            danger=False,
            evidence=data["original"],
            ambiguous=False,
            question="",
        )

    monkeypatch.setattr(ai.Session, "ask", _ask)

    # 1. Shadow mode preserves SHADOW_CONFIRMED when routing disabled and no conflict
    monkeypatch.setattr(cfg, "intake_routing_enabled", False)
    sh = ws3_client.post(
        "/api/v1/grievance-intake/classify",
        headers=citizen,
        json={"query": "pothole in CIDCO", "conversation_id": "s1", "idempotency_key": str(uuid4())},
    ).json()["issues"][0]
    sh_conf = ws3_client.post(
        f"/api/v1/grievance-intake/{sh['issue_id']}/confirm",
        headers=citizen,
        json={"revision": sh["revision"]},
    )
    assert sh_conf.status_code == 200
    assert sh_conf.json()["status"] == "SHADOW_CONFIRMED"
    assert sh_conf.json()["broad_location_locality"] == "CIDCO"
    assert sh_conf.json()["broad_location_taluka"] == "Nanded"
    assert sh_conf.json()["location_id"] == "LOC-NANDED-CIDCO"

    # 2. Routing enabled with locality-only "CIDCO" infers Nanded and preserves locality + LOC-* on Draft
    monkeypatch.setattr(cfg, "intake_routing_enabled", True)
    ok = ws3_client.post(
        "/api/v1/grievance-intake/classify",
        headers=citizen,
        json={"query": "deep pothole in CIDCO", "conversation_id": "s2", "idempotency_key": str(uuid4())},
    ).json()["issues"][0]
    ok_conf = ws3_client.post(
        f"/api/v1/grievance-intake/{ok['issue_id']}/confirm",
        headers=citizen,
        json={"revision": ok["revision"]},
    )
    assert ok_conf.status_code == 200, ok_conf.text
    assert ok_conf.json()["status"] == "TICKET_CREATED"
    with get_session_factory()() as db:
        draft = db.get(Draft, f"DRF-{ok['issue_id']}")
        assert draft is not None
        assert draft.broad_location_taluka == "Nanded"
        assert draft.broad_location_locality == "CIDCO"
        assert draft.location == "CIDCO, Nanded"
        assert draft.location_id == "LOC-NANDED-CIDCO"
        assert draft.payload_json["location_source"] == "gazetteer_locality_inferred_taluka"
        assert draft.payload_json["location_precision"] == "locality"
        ticket = db.get(Ticket, ok_conf.json()["ticket_id"])
        assert ticket is not None
        assert ticket.broad_location_locality == "CIDCO"
        assert ticket.location_id == "LOC-NANDED-CIDCO"
        assert ticket.latitude is None and ticket.longitude is None

    # 3. Parent conflict ("CIDCO, Bhokar") stays eligible=False -> HUMAN_REVIEW (location_parent_conflict)
    bad = ws3_client.post(
        "/api/v1/grievance-intake/classify",
        headers=citizen,
        json={"query": "pothole in CIDCO, Bhokar", "conversation_id": "s3", "idempotency_key": str(uuid4())},
    ).json()["issues"][0]
    bad_conf = ws3_client.post(
        f"/api/v1/grievance-intake/{bad['issue_id']}/confirm",
        headers=citizen,
        json={"revision": bad["revision"]},
    )
    assert bad_conf.status_code == 200, bad_conf.text
    assert bad_conf.json()["status"] == "HUMAN_REVIEW"
    assert bad_conf.json()["review_reason"] == "location_parent_conflict"
    assert bad_conf.json()["location_parent_conflict"] is True
    with get_session_factory()() as db:
        assert db.get(Draft, f"DRF-{bad['issue_id']}") is None


def test_confirm_pipeline_order_sensitivity_isolation_and_trace_private_by_default(
    ws3_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_order: list[str] = []
    trace_calls: list[dict[str, Any]] = []

    retrieved: list[Any] = []
    orig_policy = policy.evaluate_policy
    orig_rag = rag.retrieve_evidence
    orig_dup = duplicate.evaluate_duplicates
    orig_action = action.execute_policy_plan
    orig_risk = predictive.assess_ticket_risk
    orig_trace_span = intake_agent.trace_span

    def _spy_trace(name: str, **kwargs: Any) -> Any:
        if name == "grievance_pipeline":
            trace_calls.append(kwargs)
        return orig_trace_span(name, **kwargs)

    def _spy_policy(*args: Any, **kwargs: Any) -> Any:
        call_order.append("policy")
        assert args[2] is retrieved[-1], "Policy must receive this ticket’s RAG evidence"
        return orig_policy(*args, **kwargs)

    def _spy_rag(*args: Any, **kwargs: Any) -> Any:
        call_order.append("rag")
        evidence = orig_rag(*args, **kwargs)
        retrieved.append(evidence)
        return evidence

    def _spy_dup(*args: Any, **kwargs: Any) -> Any:
        call_order.append("duplicate")
        return orig_dup(*args, **kwargs)

    def _spy_action(*args: Any, **kwargs: Any) -> Any:
        call_order.append("action")
        return orig_action(*args, **kwargs)

    def _spy_risk(*args: Any, **kwargs: Any) -> Any:
        call_order.append("predictive")
        return orig_risk(*args, **kwargs)

    monkeypatch.setattr(intake_agent, "trace_span", _spy_trace)
    monkeypatch.setattr(policy, "evaluate_policy", _spy_policy)
    monkeypatch.setattr(rag, "retrieve_evidence", _spy_rag)
    monkeypatch.setattr(duplicate, "evaluate_duplicates", _spy_dup)
    monkeypatch.setattr(action, "execute_policy_plan", _spy_action)
    monkeypatch.setattr(predictive, "assess_ticket_risk", _spy_risk)

    with get_session_factory()() as db:
        priya = db.query(User).filter(User.email == "priya@example.com").first()
        assert priya is not None

        # Create routine C001 draft first
        routine_draft = Draft(
            draft_id="DRF-WS3-ROUTINE",
            user_id=priya.user_id,
            session_id="SES-WS3-R",
            status="DRAFT_READY",
            language="en",
            category_id="C001",
            category="Roads and Infrastructure",
            subcategory="Potholes / damaged roads",
            description="Deep pothole near Shivaji Nagar main road",
            description_en="Deep pothole near Shivaji Nagar main road",
            location="Shivaji Nagar, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="Shivaji Nagar",
            location_id="LOC-NANDED-SHIVAJI_NAGAR",
            urgency="MEDIUM",
            is_possibly_sensitive=False,
            confidence=0.92,
            payload_json={},
        )
        db.add(routine_draft)
        db.commit()

        r1 = intake_agent.confirm_draft_and_run_pipeline(
            db, user=priya, draft=routine_draft, skip_external_email=True
        )
        assert call_order == ["rag", "policy", "duplicate", "action", "predictive"]
        assert trace_calls[-1]["make_public"] is False

        routine_notifs_before = (
            db.query(Notification).filter(Notification.ticket_id == r1["ticket_id"]).count()
        )

        # Routine-category C001 draft with is_possibly_sensitive=True MUST NOT join routine incident
        call_order.clear()
        sens_draft = Draft(
            draft_id="DRF-WS3-SENS",
            user_id=priya.user_id,
            session_id="SES-WS3-S",
            status="DRAFT_READY",
            language="en",
            category_id="C001",
            category="Roads and Infrastructure",
            subcategory="Potholes / damaged roads",
            description="Deep pothole near Shivaji Nagar main road",
            description_en="Deep pothole near Shivaji Nagar main road",
            location="Shivaji Nagar, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="Shivaji Nagar",
            location_id="LOC-NANDED-SHIVAJI_NAGAR",
            urgency="MEDIUM",
            is_possibly_sensitive=True,
            confidence=0.92,
            payload_json={},
        )
        db.add(sens_draft)
        db.commit()

        r2 = intake_agent.confirm_draft_and_run_pipeline(
            db, user=priya, draft=sens_draft, skip_external_email=True
        )
        assert call_order == ["rag", "policy", "duplicate", "action", "predictive"]
        assert trace_calls[-1]["make_public"] is False
        assert r2["restricted"] is True
        assert r2["policy"]["decision"] == "HUMAN_REVIEW"
        assert r2["policy"]["rule_applied"] == "R-06"
        assert r2["duplicate"]["action"] == "ISOLATED"
        assert r2["incident_id"] != r1["incident_id"]
        assert (
            db.query(Notification).filter(Notification.ticket_id == r1["ticket_id"]).count()
            == routine_notifs_before
        )
        inc_r1 = db.get(Incident, r1["incident_id"])
        assert inc_r1 is not None and inc_r1.member_count == 1
        assert (
            db.query(IncidentMember)
            .filter(IncidentMember.incident_id == r1["incident_id"], IncidentMember.is_active.is_(True))
            .count()
            == 1
        )


def test_embedding_provider_status_dimension_guard_and_duplicate_delegation(
    ws3_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = vector.get_vector_store()
    status = store.status()
    assert status["embedding_model"] == "hashed_384_lexical_fallback"
    assert status["embedding_version"] == "hashed_384_lexical_fallback_v1"
    assert status["fallback_active"] is True

    # Upsert one hashed-384 record into a test collection
    col = "ws3_compat_check"
    store.upsert_grievance(
        {
            "case_id": "CASE-HASH-1",
            "source_type": "LIVE",
            "data_origin": "LIVE_DATABASE",
            "category_id": "C001",
            "category": "Roads and Infrastructure",
            "subcategory": "Potholes / damaged roads",
            "status": "Resolved",
            "text_scrubbed": "road pothole test",
        },
        collection_name=col,
    )

    # Close current local Qdrant handle before opening alternate provider instances on the same path
    store.close()

    # Switching to dense 384-dim OpenAI-compatible provider must refuse mixing spaces in the same collection
    monkeypatch.setenv("EMBEDDING_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setenv("EMBEDDING_DIM", "384")
    dense_store = vector.VectorStore()
    try:
        with pytest.raises(ValueError, match="mismatch"):
            dense_store.ensure_collection(col)
    finally:
        dense_store.close()

    # Switching to dense 1536-dim must refuse dimension mismatch before query/upsert
    monkeypatch.setenv("EMBEDDING_DIM", "1536")
    dense_1536 = vector.VectorStore()
    try:
        with pytest.raises(ValueError, match="dimension mismatch"):
            dense_1536.ensure_collection(col)
    finally:
        dense_1536.close()

    # duplicate._semantic_score MUST delegate to get_vector_store().embed_text()
    embed_calls: list[str] = []
    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    monkeypatch.setenv("EMBEDDING_DIM", "")
    vector.reset_vector_store_for_tests()
    store = vector.get_vector_store()
    orig_embed = store.embed_text

    def _spy_embed(text: str) -> list[float]:
        embed_calls.append(text)
        return orig_embed(text)

    monkeypatch.setattr(store, "embed_text", _spy_embed)
    now = datetime.now(timezone.utc)
    t_a = Ticket(
        ticket_id="GRV-A",
        user_id="U1",
        citizen_pseudonym="P1",
        category_id="C001",
        category="Roads",
        subcategory="Potholes",
        department_id="D001",
        department="PWD",
        description="pothole",
        description_scrubbed="pothole",
        summary_en="pothole on main road",
        location="CIDCO, Nanded",
        sla_deadline=now,
        created_at=now,
    )
    t_b = Ticket(
        ticket_id="GRV-B",
        user_id="U2",
        citizen_pseudonym="P2",
        category_id="C001",
        category="Roads",
        subcategory="Potholes",
        department_id="D001",
        department="PWD",
        description="pothole",
        description_scrubbed="pothole",
        summary_en="pothole on main road",
        location="CIDCO, Nanded",
        sla_deadline=now,
        created_at=now,
    )
    score = duplicate_agent._semantic_score(t_a, t_b)
    assert score > 0.99
    assert len(embed_calls) == 2

    # Historical/mock records must never pass _is_live_payload
    assert duplicate_agent._is_live_payload({"source_type": "history", "data_origin": "SYNTHETIC_ARCHIVE"}) is False
    assert duplicate_agent._is_live_payload({"source_type": "LIVE", "data_origin": "SYNTHETIC_ARCHIVE"}) is False
    assert duplicate_agent._is_live_payload({"source_type": "LIVE", "data_origin": "LIVE_DATABASE", "restricted": False}) is True


def test_rag_synthetic_demo_gate_and_vector_store_delegation(
    ws3_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = vector.get_vector_store()
    batch_calls: list[list[str]] = []
    orig_batch = store.embed_batch

    def _spy_batch(texts: list[str]) -> list[list[float]]:
        batch_calls.append(list(texts))
        return orig_batch(texts)

    monkeypatch.setattr(store, "embed_batch", _spy_batch)

    with get_session_factory()() as db:
        # Ensure at least one resolved SYNTHETIC_ARCHIVE row exists for C001
        if (
            db.query(GrievanceHistory)
            .filter(GrievanceHistory.category_id == "C001", GrievanceHistory.data_origin == "SYNTHETIC_ARCHIVE")
            .count()
            == 0
        ):
            db.add(
                GrievanceHistory(
                    grievance_id="HIST-WS3-SYNTH",
                    complaint_text="Synthetic pothole record",
                    text_scrubbed="Synthetic pothole repair in Nanded",
                    description_en="Synthetic pothole repair in Nanded",
                    language="en",
                    category_id="C001",
                    category="Roads and Infrastructure",
                    subcategory="Potholes / damaged roads",
                    department_id="D001",
                    broad_location_taluka="Nanded",
                    broad_location_locality="CIDCO",
                    location_id="LOC-NANDED-CIDCO",
                    status="Resolved",
                    resolution_text="Filled synthetic pothole",
                    resolution_days=3,
                    sla_days=7,
                    data_origin="SYNTHETIC_ARCHIVE",
                )
            )
            db.commit()

        # 1. Default (demo_synthetic_evidence=False): synthetic archive excluded
        ev_off = rag.retrieve_evidence(
            db,
            query_text="pothole repair in Nanded",
            category_id="C001",
            category="Roads and Infrastructure",
            location="CIDCO, Nanded",
            log_audit=False,
            synthesize=False,
        )
        assert ev_off["precedents"] == []

        # 2. Explicit demo mode in test/dev: SYNTHETIC_ARCHIVE allowed and clearly tagged SYNTHETIC_DEMO
        monkeypatch.setenv("DEMO_SYNTHETIC_EVIDENCE", "true")
        ev_demo = rag.retrieve_evidence(
            db,
            query_text="pothole repair in Nanded",
            category_id="C001",
            category="Roads and Infrastructure",
            location="CIDCO, Nanded",
            log_audit=False,
            synthesize=False,
        )
        assert len(ev_demo["precedents"]) >= 1
        assert all(p["is_synthetic_demo"] is True for p in ev_demo["precedents"])
        assert all(p["provenance_label"] == "SYNTHETIC_DEMO" for p in ev_demo["precedents"])
        assert len(batch_calls) >= 2  # q_vec via embed_text->embed_batch + docs via embed_batch

        # 3. Production blocks SYNTHETIC_ARCHIVE even if DEMO_SYNTHETIC_EVIDENCE=true
        cfg = get_settings()
        monkeypatch.setattr(cfg, "app_env", "production")
        ev_prod = rag.retrieve_evidence(
            db,
            query_text="pothole repair in Nanded",
            category_id="C001",
            category="Roads and Infrastructure",
            location="CIDCO, Nanded",
            log_audit=False,
            synthesize=False,
        )
        assert ev_prod["precedents"] == []
