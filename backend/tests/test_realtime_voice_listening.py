"""Offline tests for 20 ms frames, guarded correction, hallucination filtering,
low-confidence clarification, and cancellable speculative read-only prep.
"""
import asyncio
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.voice.correction import (
    assess_transcript_quality,
    correct_transcript_guarded,
    speculative_warm_context,
)
from app.voice.provider import VoiceError
from app.voice.session import Session
from app.voice.usage import Usage


class CorrectionAndQualityTests(unittest.TestCase):
    def test_guarded_correction_keeps_verbatim_and_digits(self):
        verbatim = "सिड़को भागात 4 दिवसांपासून पाणी पुरवठा बंद आहे, वॉर्ड 12."
        res = correct_transcript_guarded(verbatim, language="mr")
        self.assertEqual(res["verbatim"], verbatim)
        self.assertTrue(res["changed"])
        self.assertIn("सिडको", res["corrected"])
        self.assertIn("पाणीपुरवठा", res["corrected"])
        self.assertIn("4", res["corrected"])
        self.assertIn("12", res["corrected"])

        en_res = correct_transcript_guarded("Water leak near wazirabad and shivajinagar, 3 days", language="en")
        self.assertEqual(en_res["corrected"], "Water leak near Vazirabad and Shivaji Nagar, 3 days")

    def test_guarded_correction_handles_devanagari_digits_untouched(self):
        verbatim = "महानगर पालिका कडे ३ तक्रारी दिल्या."
        res = correct_transcript_guarded(verbatim, language="mr")
        self.assertIn("महानगरपालिका", res["corrected"])
        self.assertIn("३", res["corrected"])

    def test_silence_hallucination_and_low_confidence(self):
        for fake in (
            "Thank you for watching. Please subscribe to my channel.",
            "Please subscribe",
            "देखने के लिए धन्यवाद।",
            "बघितल्याबद्दल धन्यवाद.",
        ):
            q = assess_transcript_quality(fake)
            self.assertTrue(q["hallucination_filtered"], f"missed {fake!r}")
            self.assertFalse(q["needs_clarification"])

        real = assess_transcript_quality("पाणी पाइपलाइन फुटली आहे")
        self.assertFalse(real["hallucination_filtered"])
        self.assertFalse(real["needs_clarification"])

        unk = assess_transcript_quality("Near [inaudible] chowk")
        self.assertTrue(unk["needs_clarification"])
        self.assertEqual(unk["reason"], "inaudible_segment")

        low_conf = assess_transcript_quality("Ward twelve water", confidence=0.32)
        self.assertTrue(low_conf["needs_clarification"])
        self.assertEqual(low_conf["reason"], "low_confidence")

    def test_speculative_warm_context_is_read_only(self):
        with patch("app.voice.correction.load_civic_keyterms", return_value=("Nanded", "पाणीपुरवठा", "Drainage")):
            out = speculative_warm_context("There is drainage water near Wazirabad")
        self.assertEqual(out["locality_hint"], "Vazirabad")
        self.assertIn("Drainage", out["matched_keyterms"])


class RealtimeSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncMock()
        self.session = Session(self.client, "fake", Usage())

    async def test_accepts_20ms_and_40ms_frames_and_acks_at_320ms(self):
        stt = AsyncMock()
        incoming: asyncio.Queue = asyncio.Queue()
        outgoing: asyncio.Queue = asyncio.Queue()
        self.client.receive.side_effect = incoming.get
        stt.recv.side_effect = outgoing.get

        @asynccontextmanager
        async def open_stream(key):
            yield stt

        with patch("app.voice.session.recognition", open_stream):
            task = asyncio.create_task(self.session.run())
            # 16 x 20 ms (640 B payload + 4 B seq = 644 B) = 10240 B -> 1 audio.ack
            for i in range(1, 17):
                await incoming.put({"type": "websocket.receive", "bytes": i.to_bytes(4, "big") + bytes(640)})
            async with asyncio.timeout(2):
                while stt.send.await_count < 16:
                    await asyncio.sleep(0.001)
            # Legacy 40 ms frame (1280 B payload + 4 B seq = 1284 B) also accepted.
            await incoming.put({"type": "websocket.receive", "bytes": (17).to_bytes(4, "big") + bytes(1280)})
            async with asyncio.timeout(2):
                while stt.send.await_count < 17:
                    await asyncio.sleep(0.001)
                await incoming.put({"type": "websocket.disconnect"})
                await task

        self.assertEqual(self.session.usage.pcm, 16 * 640 + 1280)
        acks = [c.args[0] for c in self.client.send_json.await_args_list if c.args[0].get("type") == "audio.ack"]
        self.assertEqual(len(acks), 1)
        self.assertEqual(acks[0]["accepted"], 16)

    async def test_rejects_bad_frame_size(self):
        self.client.receive.return_value = {"type": "websocket.receive", "bytes": bytes(1000)}
        with self.assertRaisesRegex(VoiceError, "invalid_frame"):
            await self.session.read_client()

    async def test_transcripts_filter_hallucination_and_attach_verbatim_and_quality(self):
        events = [
            {"event": "transcript.final", "utterance_idx": 0, "text": "Thank you for watching. Please subscribe to my channel.", "language": "en-IN"},
            {"event": "transcript.partial", "utterance_idx": 1, "text": "आमच्या सिड़को भागात पाणी पुरवठा नाही"},
            {"event": "transcript.final", "utterance_idx": 1, "text": "आमच्या सिड़को भागात पाणी पुरवठा नाही", "language": "mr-IN", "confidence": 0.91},
            {"event": "transcript.final", "utterance_idx": 2, "text": "Near [inaudible] road", "language": "en-IN"},
            {"event": "session.end"},
        ]
        with patch("app.voice.session.receive", side_effect=events), \
                patch("app.voice.correction.load_civic_keyterms", return_value=("पाणीपुरवठा",)):
            async with asyncio.TaskGroup() as self.session.tasks:
                with self.assertRaises(VoiceError):
                    await self.session.transcripts(None)

        sent = [c.args[0] for c in self.client.send_json.await_args_list]
        self.assertEqual(sent[0]["type"], "state.changed")
        self.assertEqual(sent[0]["state"], "listening")  # hallucination dropped
        finals = [s for s in sent if s["type"] == "transcript.final"]
        self.assertEqual(len(finals), 2)
        self.assertEqual(finals[0]["verbatim_transcript"], "आमच्या सिड़को भागात पाणी पुरवठा नाही")
        self.assertIn("सिडको", finals[0]["corrected_transcript"])
        self.assertIn("पाणीपुरवठा", finals[0]["corrected_transcript"])
        self.assertTrue(finals[0]["correction_applied"])
        self.assertFalse(finals[0]["needs_clarification"])
        self.assertTrue(finals[1]["needs_clarification"])

    async def test_transcribe_rest_returns_additive_correction_fields(self):
        import io
        import wave
        from app.core.rbac import get_current_user
        from app.main import app
        from app.voice import provider

        wav_bytes = provider.pcm16_to_wav(b"\x00\x01" * 1600, 16000)
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            self.assertEqual(wf.getframerate(), 16000)

        fake_user = SimpleNamespace(user_id="usr-rt-corr", email="rt@example.com", role="CITIZEN")
        app.dependency_overrides[get_current_user] = lambda: fake_user
        try:
            with patch("app.voice.router.voice_configured", return_value=True), \
                 patch("app.voice.router._gemini_api_key", return_value="fake-key"), \
                 patch("app.voice.router.transcribe_audio_bytes", new=AsyncMock(return_value=("सिड़को पाणी पुरवठा बंद", "mr-IN", "gemini"))):
                client = TestClient(app)
                r = client.post(
                    "/api/voice/transcribe",
                    files={"file": ("u.wav", wav_bytes, "audio/wav")},
                    data={"language_code": "mr"},
                )
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertEqual(body["verbatim_transcript"], "सिड़को पाणी पुरवठा बंद")
            self.assertEqual(body["corrected_transcript"], "सिडको पाणीपुरवठा बंद")
            self.assertEqual(body["transcript"], "सिडको पाणीपुरवठा बंद")
            self.assertTrue(body["correction_applied"])
            self.assertFalse(body["hallucination_filtered"])
            self.assertFalse(body["needs_clarification"])
            self.assertEqual(body["provider"], "gemini")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    async def test_transcribe_audio_bytes_falls_back_to_groq_whisper(self):
        from app.voice import provider

        wav_bytes = provider.pcm16_to_wav(b"\x00\x01" * 1600, 16000)
        with patch("app.voice.provider.is_silent_audio_bytes", return_value=False), \
                patch("app.voice.provider._transcribe_with_gemini", new=AsyncMock(side_effect=provider.VoiceError("unavailable"))), \
                patch("app.voice.provider._transcribe_with_groq_whisper_meta", new=AsyncMock(return_value=("पाणी नाही", "mr-IN", "whisper-large-v3", 0.9, 0.01))) as groq_mock:
            text, lang, used = await provider.transcribe_audio_bytes(
                "fake-gem",
                wav_bytes,
                language_code="mr",
                groq_keys=("fake-groq",),
            )
        self.assertEqual((text, lang, used), ("पाणी नाही", "mr-IN", "groq_whisper"))
        groq_mock.assert_awaited_once()

    async def test_resample_pcm16_and_synthesize_wav_format(self):
        import io
        import wave
        from app.voice import provider

        pcm24 = b"\x00\x10" * 2400  # 100 ms @ 24 kHz
        pcm16 = provider.resample_pcm16(pcm24, 24000, 16000)
        self.assertEqual(len(pcm16) % 2, 0)
        self.assertAlmostEqual(len(pcm16) // 2, 1600, delta=2)

        wav_out = provider.audio_part_to_wav_16k(pcm24, "audio/l16; rate=24000; channels=1")
        with wave.open(io.BytesIO(wav_out), "rb") as wf:
            self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 16000))


class IntentRoutingRegressionTests(unittest.TestCase):
    def test_intent_classifier_normalizes_synonyms_and_rescues_low_conf_grievance(self):
        from app.agents.intake.agent import classify_intent_via_ai

        fake_user = SimpleNamespace(user_id="usr-intent-1", preferred_language="mr")
        fake_cat = SimpleNamespace(category_id="C001", category="Water Supply", subcategory="No Water")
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

        # Synonym "civic_issue" normalizes to "grievance"
        llm_syn = SimpleNamespace(
            generate_json=lambda *a, **kw: ({"intent": "civic_issue", "confidence": 0.88, "reason": "reported leak"}, "mock")
        )
        with patch("app.agents.intake.agent.get_llm_client", return_value=llm_syn):
            res = classify_intent_via_ai(fake_db, user=fake_user, text="पाणी गळती होत आहे")
        self.assertEqual(res["intent"], "grievance")
        self.assertTrue(res["is_grievance"])

        # Low-confidence "query" on non-question matching DB CategoryMaster rescues to "grievance"
        llm_low = SimpleNamespace(
            generate_json=lambda *a, **kw: ({"intent": "query", "confidence": 0.42, "reason": "unsure"}, "mock")
        )
        with patch("app.agents.intake.agent.get_llm_client", return_value=llm_low), \
                patch("app.agents.intake.agent.match_category_master", return_value=(fake_cat, 0.78, "db_match")), \
                patch("app.agents.intake.agent.extract_location", return_value=("", "", None, None)):
            res2 = classify_intent_via_ai(fake_db, user=fake_user, text="आमच्या भागात पाणी येत नाही")
        self.assertEqual(res2["intent"], "grievance")

        # Real question ending in '?' stays "query" even with low confidence
        with patch("app.agents.intake.agent.get_llm_client", return_value=llm_low), \
                patch("app.agents.intake.agent.match_category_master", return_value=(fake_cat, 0.78, "db_match")), \
                patch("app.agents.intake.agent.extract_location", return_value=("", "", None, None)):
            res3 = classify_intent_via_ai(fake_db, user=fake_user, text="What is my water ticket status?")
        self.assertEqual(res3["intent"], "query")
        self.assertFalse(res3["is_grievance"])

    def test_chat_stream_routes_session_open_draft_without_draft_id_to_pipeline(self):
        import json
        from app.api import chat as chat_api
        from app.core.database import get_db
        from app.core.rbac import get_current_user
        from app.main import app

        fake_user = SimpleNamespace(user_id="usr-draft-sess", email="d@example.com", role="CITIZEN")
        fake_session = SimpleNamespace(session_id="SES-OPEN-1", user_id="usr-draft-sess", title="", updated_at=None)
        fake_draft = SimpleNamespace(draft_id="DRF-1", user_id="usr-draft-sess", session_id="SES-OPEN-1", status="DRAFT")
        fake_db = SimpleNamespace(
            get=lambda *a, **kw: None,
            query=lambda *a, **kw: SimpleNamespace(
                filter=lambda *fa, **fkw: SimpleNamespace(
                    order_by=lambda *oa, **okw: SimpleNamespace(first=lambda: fake_draft)
                )
            ),
            commit=lambda: None,
        )

        app.dependency_overrides[get_current_user] = lambda: fake_user
        app.dependency_overrides[get_db] = lambda: fake_db
        try:
            with patch.object(chat_api, "_ensure_chat_session", return_value=fake_session), \
                 patch.object(chat_api, "_draft_action", return_value=None), \
                 patch.object(chat_api, "_persist_chat_turn"), \
                 patch.object(chat_api, "process_intake_message", return_value={"intent": "grievance", "draft": {"draft_id": "DRF-1"}}) as proc_mock, \
                 patch.object(chat_api, "classify_intent_via_ai") as cls_mock:
                client = TestClient(app)
                resp = client.post("/api/chat/stream", json={"text": "Shivaji Nagar Nanded", "session_id": "SES-OPEN-1", "source_mode": "VOICE"})
            self.assertEqual(resp.status_code, 200)
            cls_mock.assert_not_called()
            proc_mock.assert_called_once()
            frame = json.loads(resp.text.strip().splitlines()[0])
            self.assertEqual(frame["type"], "final")
            self.assertEqual(frame["data"]["intent"], "grievance")
        finally:
            app.dependency_overrides.pop(get_current_user, None)
            app.dependency_overrides.pop(get_db, None)


