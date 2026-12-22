"""Offline tests for real-time conversational streaming, chunked TTS, and scalability fixes."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.rbac import get_current_user
from app.core.security import hash_password
from app.db.models import CategoryMaster, ChatSessionMessage, Department, Draft, Ticket, User
from app.voice import session as voice_session, usage as voice_usage
from app.voice.streaming import SentenceChunker


class StreamingChunkerTests(unittest.TestCase):
    def test_splits_sentences_and_danda_without_duplicates_or_decimal_breaks(self):
        chunker = SentenceChunker()
        deltas = [
            "<think>internal ",
            "reasoning</think>",
            "Your water SLA is 2.5 ",
            "days in CIDCO. ",
            "Please check ticket GRV-1! ",
            "तुमची तक्रार सुरू आहे। ",
            "Need anything else?",
        ]
        segs: list[str] = []
        for d in deltas:
            segs.extend(chunker.push(d))
        segs.extend(chunker.flush())
        self.assertEqual(
            segs,
            [
                "Your water SLA is 2.5 days in CIDCO.",
                "Please check ticket GRV-1!",
                "तुमची तक्रार सुरू आहे।",
                "Need anything else?",
            ],
        )
        self.assertNotIn("internal", " ".join(segs))
        self.assertNotIn("reasoning", " ".join(segs))

    def test_soft_clause_split_after_min_chars(self):
        chunker = SentenceChunker(min_soft_chars=40)
        text = "Your complaint regarding water supply interruption in CIDCO Nanded, is currently under review by the department."
        segs = chunker.push(text) + chunker.flush()
        self.assertGreaterEqual(len(segs), 2)
        self.assertTrue(segs[0].endswith(","))
        self.assertEqual(" ".join(segs), text)


class StreamingAndScaleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="v2f_stream_"))
        self._prev_env = {
            k: os.environ.get(k)
            for k in ("APP_ENV", "SQLITE_PATH", "DATABASE_URL", "MONGODB_URI", "QDRANT_URL", "QDRANT_LOCAL_PATH", "GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY")
        }
        os.environ.update(
            APP_ENV="test",
            SQLITE_PATH=str(self._tmp / "s.db"),
            DATABASE_URL="",
            MONGODB_URI="",
            QDRANT_URL="",
            QDRANT_LOCAL_PATH=str(self._tmp / "q"),
            GROQ_API_KEY="",
            OPENROUTER_API_KEY="",
            GEMINI_API_KEY="",
        )
        get_settings.cache_clear()
        reset_engine_for_tests()
        init_db(force=True)
        with get_session_factory()() as db:
            db.add(Department(
                department_id="D002",
                department_name="Water Supply Department",
                contact_email="water@t.test",
                jurisdictions_json=["Nanded"],
                is_active=True,
            ))
            db.flush()
            db.add(CategoryMaster(
                category_id="C004",
                category="Water Supply",
                subcategory="Irregular water supply",
                responsible_department_id="D002",
                responsible_department="Water Supply Department",
                default_assignee="Water Officer",
                sla_days=5,
                default_priority="MEDIUM",
            ))
            u = User(
                user_id="USR-STR-1",
                email="stream@t.test",
                full_name="Stream Tester",
                password_hash=hash_password("Pass1234!"),
                role="citizen",
                pseudonym="CIT-STR-1",
            )
            db.add(u)
            db.commit()
            self.user_id = u.user_id

    def tearDown(self):
        reset_engine_for_tests()
        for k, v in self._prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_chat_stream_query_streams_ndjson_and_persists_once(self):
        from app.main import app

        class _FakeLLM:
            def stream_text(self, *_a, **_kw):
                yield "Namaskar. ", "fake-stream"
                yield "Your water complaint is active! ", "fake-stream"
                yield "Anything else?", "fake-stream"

        fake_user = SimpleNamespace(
            user_id=self.user_id, email="stream@t.test", full_name="Stream Tester",
            role="citizen", pseudonym="CIT-STR-1", preferred_language="en",
        )
        app.dependency_overrides[get_current_user] = lambda: fake_user
        try:
            with patch("app.api.chat.get_llm_client", return_value=_FakeLLM()):
                client = TestClient(app)
                resp = client.post(
                    "/api/chat/stream",
                    json={"text": "hello", "intent": "query", "source_mode": "VOICE", "session_id": "SES-STR-1"},
                )
            self.assertEqual(resp.status_code, 200)
            self.assertIn("application/x-ndjson", resp.headers["content-type"])
            events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
            types = [e["type"] for e in events]
            self.assertEqual(types[0], "start")
            self.assertIn("delta", types)
            self.assertIn("sentence", types)
            self.assertEqual(types[-1], "done")
            sentences = [e["text"] for e in events if e["type"] == "sentence"]
            self.assertEqual(sentences, ["Namaskar.", "Your water complaint is active!", "Anything else?"])
            # Verify single persisted assistant message (zero duplicate DB rows).
            with get_session_factory()() as db:
                msgs = db.query(ChatSessionMessage).filter(ChatSessionMessage.session_id == "SES-STR-1").all()
                self.assertEqual(sum(1 for m in msgs if m.sender == "assistant"), 1)
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    def test_chat_stream_grievance_returns_single_final_frame(self):
        from app.main import app

        fake_user = SimpleNamespace(
            user_id=self.user_id, email="stream@t.test", full_name="Stream Tester",
            role="citizen", pseudonym="CIT-STR-1", preferred_language="en",
        )
        app.dependency_overrides[get_current_user] = lambda: fake_user
        fake_res = {"intent": "grievance", "reply": "Draft ready.", "draft": {"draft_id": "DRF-X"}}
        try:
            with patch("app.api.chat.process_intake_message", return_value=fake_res) as mock_intake:
                client = TestClient(app)
                resp = client.post(
                    "/api/chat/stream",
                    json={"text": "No water in CIDCO", "intent": "grievance", "session_id": "SES-GRV-1"},
                )
            self.assertEqual(resp.status_code, 200)
            events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
            self.assertEqual([e["type"] for e in events], ["final"])
            self.assertEqual(events[0]["data"]["draft"]["draft_id"], "DRF-X")
            mock_intake.assert_called_once()
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    async def test_session_assistant_chunk_dedup_and_single_final_end(self):
        emitted: list[dict] = []

        class _WS:
            async def send_json(self, data):
                emitted.append(data)

        u = voice_usage.Usage()
        sess = voice_session.Session(_WS(), "fake", u)
        sess.turn = 1
        seen: list[tuple[list[str], bool]] = []

        async def _fake_speak(clauses, tag, gen, *, emit_end=True):
            seen.append((clauses, emit_end))
            if emit_end:
                await sess.emit("audio.end", generation=gen)

        sess.speak = _fake_speak  # type: ignore[method-assign]
        async with asyncio.TaskGroup() as tg:
            sess.tasks = tg
            await sess.control({"session": sess.id, "seq": 1, "turn": 1, "type": "assistant.chunk", "chunk_idx": 0, "text": "First phrase.", "language": "en-IN", "final": False})
            # Duplicate chunk_idx=0 must be ignored.
            await sess.control({"session": sess.id, "seq": 2, "turn": 1, "type": "assistant.chunk", "chunk_idx": 0, "text": "Duplicate.", "language": "en-IN", "final": False})
            await sess.control({"session": sess.id, "seq": 3, "turn": 1, "type": "assistant.chunk", "chunk_idx": 1, "text": "Second phrase.", "language": "en-IN", "final": True})
            await asyncio.sleep(0.05)
            sess.interrupt()
        self.assertEqual(seen, [(["First phrase."], False), (["Second phrase."], True)])
        self.assertEqual(sum(1 for e in emitted if e["type"] == "audio.end"), 1)

    def test_concurrent_id_gen_and_confirm_race_and_usage_window(self):
        from app.agents.intake.agent import _next_draft_id, _next_ticket_id, confirm_draft_and_run_pipeline

        # 1. ID generator: 24 threads -> 24 unique drafts & 24 unique tickets
        barrier = threading.Barrier(24)
        dids: list[str] = []
        tids: list[str] = []
        lock = threading.Lock()

        def _gen(_: int) -> None:
            with get_session_factory()() as db:
                barrier.wait(timeout=5)
                d, t = _next_draft_id(db), _next_ticket_id(db)
                with lock:
                    dids.append(d)
                    tids.append(t)

        with ThreadPoolExecutor(max_workers=24) as ex:
            list(ex.map(_gen, range(24)))
        self.assertEqual(len(set(dids)), 24)
        self.assertEqual(len(set(tids)), 24)

        # 2. Double-submit confirm race: 12 threads -> exactly 1 ticket, 0 errors
        with get_session_factory()() as db:
            db.add(Draft(
                draft_id="DRF-CONC-1",
                session_id="SES-CONC-1",
                user_id=self.user_id,
                status="DRAFT",
                language="en",
                category_id="C004",
                category="Water Supply",
                subcategory="Irregular water supply",
                description="No water near CIDCO Nanded.",
                description_en="No water near CIDCO Nanded.",
                location="CIDCO, Nanded",
                broad_location_taluka="Nanded",
                broad_location_locality="CIDCO",
                urgency="MEDIUM",
                version=1,
                payload_json={},
                missing_details_json=[],
                sentiment_json={"label": "NEUTRAL", "score": 0.5, "verified": False},
            ))
            db.commit()

        c_barrier = threading.Barrier(12)
        returned: list[str] = []
        errs: list[str] = []

        def _confirm(_: int) -> None:
            try:
                with get_session_factory()() as db:
                    u = db.query(User).filter(User.user_id == self.user_id).first()
                    d = db.get(Draft, "DRF-CONC-1")
                    c_barrier.wait(timeout=5)
                    r = confirm_draft_and_run_pipeline(db, user=u, draft=d, submit_anyway=True, skip_external_email=True)
                    with lock:
                        returned.append(str(r["ticket_id"]))
            except Exception as exc:
                with lock:
                    errs.append(f"{type(exc).__name__}: {exc}")

        with ThreadPoolExecutor(max_workers=12) as ex:
            list(ex.map(_confirm, range(12)))
        self.assertEqual(errs, [])
        self.assertEqual(len(set(returned)), 1)
        with get_session_factory()() as db:
            self.assertEqual(db.query(Ticket).filter(Ticket.draft_id == "DRF-CONC-1").count(), 1)

        # 3. Usage limiter resets cleanly after 1 hour even when active
        u = voice_usage.get_budget("usr-win-test")
        u.starts = 60
        u.chars = 4000
        u.since -= 3601.0
        u.reserve(chars=10)
        self.assertEqual(u.chars, 10)
        self.assertEqual(u.starts, 0)
