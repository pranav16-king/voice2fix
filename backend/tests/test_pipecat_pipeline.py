"""Offline tests for Pipecat 1.19.0 pipeline, Silero VAD, safe tools, and SmallWebRTC signaling."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from app.main import app
from app.voice.config import CONFIG
from app.voice.pipecat_pipeline import (
    build_civic_tools,
    build_system_instruction,
    build_webrtc_pipeline,
    create_gemini_live_service,
    create_silero_vad,
)
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection


class PipecatPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_silero_vad_runs_16khz_inference(self):
        vad = create_silero_vad(silence_ms=1500)
        self.assertEqual(vad.sample_rate, 16000)
        self.assertEqual(vad.num_frames_required(), 512)
        state = await vad.analyze_audio(bytes(1024))
        self.assertIsNotNone(state)

    async def test_civic_tools_never_expose_ticket_submission_or_assignment(self):
        tools_schema, handlers = build_civic_tools("usr-test-1", "SES-TEST-1")
        names = {tool.name for tool in tools_schema.standard_tools}
        expected = {"lookup_my_tickets", "get_civic_categories", "prepare_grievance_draft"}
        self.assertEqual(names, expected)
        self.assertEqual(set(handlers.keys()), expected)
        for forbidden in ("submit_ticket", "confirm_draft", "assign_ticket", "close_ticket"):
            self.assertNotIn(forbidden, names)

    async def test_gemini_live_and_webrtc_pipeline_wire_cleanly(self):
        instruction = build_system_instruction("mr-IN", ("Nanded", "पाणीपुरवठा"), "Pranav")
        self.assertIn("Nanded", instruction)
        self.assertIn("confirm", instruction.lower())
        tools, _handlers = build_civic_tools("usr-test-1", "SES-TEST-1")
        svc = create_gemini_live_service(
            "fake-key",
            language_mode="mr-IN",
            voice_id="Aoede",
            silence_ms=1200,
            tools=tools,
            system_instruction=instruction,
        )
        self.assertIsNotNone(svc)
        conn = SmallWebRTCConnection(ice_servers=["stun:stun.l.google.com:19302"])
        task, runner = build_webrtc_pipeline(
            conn,
            api_key="fake-key",
            user_id="usr-test-1",
            session_id="SES-TEST-1",
            speech_lang="mr-IN",
            silence_ms=1200,
            allow_interruptions=True,
            keyterms=("Nanded",),
        )
        self.assertIsNotNone(task)
        self.assertIsNotNone(runner)

    def test_voice_status_and_unauthenticated_webrtc_rejected(self):
        client = TestClient(app)
        from unittest.mock import patch
        with patch("app.voice.router._sarvam_key", return_value=""):
            status_resp = client.get("/api/voice/status")
        self.assertEqual(status_resp.status_code, 200)
        body = status_resp.json()
        self.assertEqual(body["framework"], "pipecat")
        self.assertEqual(body["provider"], "gemini")
        self.assertEqual(body["vad"], "silero")
        self.assertTrue(body["webrtc"])
        self.assertEqual(body["sample_rate"], CONFIG.rate)
        self.assertNotIn("api_key", str(body).lower())

        r_post = client.post(
            "/api/voice/webrtc/offer",
            json={"sdp": "v=0", "type": "offer", "session_id": "SES-1"},
        )
        self.assertIn(r_post.status_code, (401, 403))
        r_patch = client.patch(
            "/api/voice/webrtc/offer",
            json={"pc_id": "pc-1", "candidates": []},
        )
        self.assertIn(r_patch.status_code, (401, 403))
        r_del = client.delete("/api/voice/webrtc/offer/pc-1")
        self.assertIn(r_del.status_code, (401, 403))

    def test_civic_keyterms_loads_real_department_names(self):
        from app.core.database import get_session_factory, init_db
        from app.db.models import Department
        from app.voice.vocabulary import build_keyterms_from_db

        init_db()
        with get_session_factory()() as db:
            dept_names = [r[0] for r in db.query(Department.department_name).limit(5).all() if r[0]]
            terms = build_keyterms_from_db(db)
        self.assertTrue(terms)
        if dept_names:
            self.assertTrue(
                any(name in terms for name in dept_names),
                f"Expected department_name values in keyterms; got {terms[:10]}",
            )

    async def test_stream_tts_pcm_prefetches_clauses_in_order(self):
        import asyncio
        from unittest.mock import patch
        from app.voice import provider

        started: list[str] = []
        second_started = asyncio.Event()

        async def fake_synth(_key, _lang, _voice, clauses, **_kw):
            text = clauses[0]
            started.append(text)
            if text == "second":
                second_started.set()
            else:
                # Proves deterministically that clause 2 starts before clause 1 completes.
                await asyncio.wait_for(second_started.wait(), timeout=2.0)
            payload = (b"\x01\x00" if text == "first" else b"\x02\x00") * 2
            return provider.pcm16_to_wav(payload, 16000)

        with patch.object(provider, "synthesize_wav", side_effect=fake_synth):
            chunks = [
                c
                async for c in provider.stream_tts_pcm(
                    "fake-key", "en-IN", "Aoede", ["first", "second"]
                )
            ]
        self.assertEqual(started, ["first", "second"])
        self.assertEqual(chunks, [b"\x01\x00\x01\x00", b"\x02\x00\x02\x00"])

    async def test_groq_client_cache_reuses_instance_per_loop(self):
        from app.voice.provider import _get_groq_client, _groq_clients

        _groq_clients.clear()
        c1 = _get_groq_client("gsk_test_key_reuse_a")
        c2 = _get_groq_client("gsk_test_key_reuse_a")
        c3 = _get_groq_client("gsk_test_key_reuse_b")
        self.assertIs(c1, c2)
        self.assertIsNot(c1, c3)
        _groq_clients.clear()

    async def test_silence_gate_and_language_scoped_whisper_prompt(self):
        import numpy as np
        from app.voice import provider

        silence_wav = provider.pcm16_to_wav(bytes(16000 * 2), 16000)
        self.assertTrue(provider.is_silent_audio_bytes(silence_wav, "audio/wav"))

        # Low-frequency 100 Hz fan hum should also be gated as non-speech.
        t = np.arange(16000, dtype=np.float32) / 16000.0
        hum = (np.sin(2.0 * np.pi * 100.0 * t) * 400.0).astype("<i2").tobytes()
        hum_wav = provider.pcm16_to_wav(hum, 16000)
        self.assertTrue(provider.is_silent_audio_bytes(hum_wav, "audio/wav"))

        # Speech-band harmonic signal passes gate.
        speech_like = (
            (np.sin(2.0 * np.pi * 550.0 * t) + 0.5 * np.sin(2.0 * np.pi * 1200.0 * t)) * 3200.0
        ).astype("<i2").tobytes()
        speech_wav = provider.pcm16_to_wav(speech_like, 16000)
        self.assertFalse(provider.is_silent_audio_bytes(speech_wav, "audio/wav"))

        # English prompt must stay ASCII-only so Devanagari tokens never leak into silence.
        en_prompt = provider._build_whisper_prompt("en-IN", ("Nanded", "पाणीपुरवठा", "Drainage"))
        self.assertTrue(en_prompt.isascii())
        self.assertIn("Nanded", en_prompt)
        mr_prompt = provider._build_whisper_prompt("mr-IN", ("पाणीपुरवठा", "Water"))
        self.assertIn("पाणीपुरवठा", mr_prompt)

    async def test_whisper_v3_primary_with_turbo_fallback_and_metrics(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from app.voice import provider

        calls: list[str] = []

        async def fake_create(**kwargs):
            calls.append(kwargs["model"])
            if kwargs["model"] == "whisper-large-v3":
                raise RuntimeError("404 model_not_found")
            return SimpleNamespace(
                text="There is a pothole near Vazirabad.",
                language="english",
                segments=[{"avg_logprob": -0.15, "no_speech_prob": 0.02}],
            )

        fake_client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=AsyncMock(side_effect=fake_create))))
        with patch.object(provider, "_get_groq_client", return_value=fake_client):
            text, lang, model_used, conf, nsp = await provider._transcribe_with_groq_whisper_meta(
                ("gsk_fake",),
                provider.pcm16_to_wav(b"\x00\x05" * 4000, 16000),
                filename="test.wav",
                mime_type="audio/wav",
                language_code="en-IN",
                keyterms=("Vazirabad",),
            )
        self.assertEqual(calls, ["whisper-large-v3", "whisper-large-v3-turbo"])
        self.assertEqual(model_used, "whisper-large-v3-turbo")
        self.assertEqual(lang, "en-IN")
        self.assertIn("Vazirabad", text)
        self.assertIsNotNone(conf)
        self.assertGreater(conf, 0.8)
        self.assertEqual(nsp, 0.02)

    async def test_expanded_hallucination_and_civic_corrections(self):
        from app.voice.correction import assess_transcript_quality, correct_transcript_guarded

        for artifact in ("...", ".", "।", "You", "MBC 뉴스", "www.example.com", "Thank you for watching!"):
            self.assertTrue(
                assess_transcript_quality(artifact)["hallucination_filtered"],
                f"Expected artifact filtered: {artifact!r}",
            )
        self.assertTrue(
            assess_transcript_quality("Normal words", no_speech_prob=0.85)["hallucination_filtered"]
        )
        self.assertEqual(
            correct_transcript_guarded("वजीरा बाद मध्ये विज पुरवठा व पाइप लाईन बंद")["corrected"],
            "वजिराबाद मध्ये वीजपुरवठा व पाइपलाइन बंद",
        )
        self.assertEqual(
            correct_transcript_guarded("No water in sivaji nagar and tarada naka near cidko")["corrected"],
            "No water in Shivaji Nagar and Taroda Naka near CIDCO",
        )

    async def test_whisper_silero_fallback_and_gemini_vad_guard(self):
        from unittest.mock import AsyncMock
        from app.voice.session import Session, _GeminiLiveSttBridge, _WhisperSileroSttBridge
        from app.voice.usage import Usage

        # Early config.update before VAD init must not raise AttributeError.
        gem = _GeminiLiveSttBridge("fake-key", language_code="mr-IN")
        gem._live_session = AsyncMock()
        await gem.send('{"event":"config.update","silence_duration_ms":1400}')
        self.assertEqual(gem._silence_ms, 1400)

        # Whisper Silero bridge accepts empty Gemini key and runs without crashing.
        wb = _WhisperSileroSttBridge(("gsk_fake",), language_code="mr-IN", silence_ms=1000)
        await wb.start()
        await wb.send('{"event":"config.update","silence_duration_ms":1200}')
        self.assertEqual(wb._silence_ms, 1200)
        await wb.send(bytes(1024))
        await wb.close()

        # Session with empty Gemini key emits audio.error=disabled cleanly instead of crashing.
        ws_mock = AsyncMock()
        sess = Session(ws_mock, "", Usage(), groq_keys=("gsk_fake",))
        await sess.speak(["Hello citizen."], "en-IN", 1)
        self.assertEqual(ws_mock.send_json.await_args.args[0]["type"], "audio.error")
        self.assertEqual(ws_mock.send_json.await_args.args[0]["code"], "disabled")

    async def test_webrtc_ice_candidate_dedup_and_status_fields(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from app.core.rbac import get_current_user
        from app.main import app
        from app.voice import webrtc_router

        client = TestClient(app)
        status = client.get("/api/voice/status").json()
        self.assertIn("webrtc_ready", status)
        self.assertIn("stt_active_provider", status)
        self.assertIn("stt_active_model", status)

        fake_conn = SimpleNamespace(add_ice_candidate=AsyncMock())
        entry = webrtc_router._PeerEntry(
            connection=fake_conn,
            task=SimpleNamespace(),
            user_id="usr-ice-1",
            usage=SimpleNamespace(),
        )
        fake_user = SimpleNamespace(user_id="usr-ice-1", email="ice@example.com", role="CITIZEN")
        app.dependency_overrides[get_current_user] = lambda: fake_user
        webrtc_router._active_peers["pc-dedup"] = entry
        try:
            cand = {
                "candidate": "1 1 udp 2122260223 192.168.1.10 54321 typ host",
                "sdp_mid": "0",
                "sdp_mline_index": 0,
            }
            r = client.patch("/api/voice/webrtc/offer", json={"pc_id": "pc-dedup", "candidates": [cand, cand]})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["accepted"], 1)
            fake_conn.add_ice_candidate.assert_awaited_once()
        finally:
            webrtc_router._active_peers.pop("pc-dedup", None)
            app.dependency_overrides.pop(get_current_user, None)

    def test_offline_intent_fallback_keeps_status_question_as_query(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.agents.intake.agent import classify_intent_via_ai

        fake_user = SimpleNamespace(user_id="usr-q-1", preferred_language="en")
        fake_cat = SimpleNamespace(category_id="C004", category="Water Supply", subcategory="No Water")
        fake_db = SimpleNamespace(
            get=lambda *a, **kw: None,
            query=lambda *a, **kw: SimpleNamespace(
                filter=lambda *fa, **fkw: SimpleNamespace(
                    order_by=lambda *oa, **okw: SimpleNamespace(
                        first=lambda: None,
                        limit=lambda *la, **lkw: SimpleNamespace(all=lambda: []),
                    )
                ),
                order_by=lambda *oa, **okw: SimpleNamespace(all=lambda: [fake_cat]),
            ),
        )
        # Simulate LLM failure invoking fallback_fn directly.
        llm_off = SimpleNamespace(generate_json=lambda *a, **kw: (kw["fallback_fn"](), "offline"))
        with patch("app.agents.intake.agent.get_llm_client", return_value=llm_off), \
                patch("app.agents.intake.agent.match_category_master", return_value=(fake_cat, 0.75, "db")), \
                patch("app.agents.intake.agent.extract_location", return_value=("", "", None, None)):
            res = classify_intent_via_ai(fake_db, user=fake_user, text="How do I track my submitted civic complaint status?")
        self.assertEqual(res["intent"], "query")
        self.assertFalse(res["is_grievance"])
