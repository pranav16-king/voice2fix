"""Offline contract tests for Pipecat + Gemini Live/STT/TTS voice layer. No paid provider calls."""
import asyncio
import io
import json
import unittest
import wave
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.voice import config as voice_cfg, provider, router
from app.voice.config import (
    CONFIG,
    FALLBACK_VOICE,
    MAX_KEYTERM_LEN,
    MAX_KEYTERMS,
    PRIMARY_VOICE,
    VOICES,
    locale,
    normalize_keyterms,
    parse_ice_servers,
    recognition_locale,
)
from app.voice.provider import VoiceError, classify, speakable
from app.voice.session import Session
from app.voice.usage import Usage, claim


class Contract(unittest.TestCase):
    def test_error_mapping(self):
        for detail, expected in [
            (401, "unauthorized"),
            (403, "forbidden"),
            (402, "quota"),
            (429, "rate_limit"),
            ("invalid_model", "model"),
            ("voice not found", "speaker"),
            ("timeout", "timeout"),
        ]:
            self.assertEqual(classify(detail), expected)

    def test_language_and_voice_routing(self):
        self.assertEqual(CONFIG.framework, "pipecat")
        self.assertEqual(CONFIG.provider, "gemini")
        self.assertEqual({v[0] for v in VOICES.values()}, {PRIMARY_VOICE})
        self.assertEqual(PRIMARY_VOICE, "Aoede")
        self.assertEqual(FALLBACK_VOICE, "Kore")
        for tag in VOICES:
            self.assertEqual(locale(tag[:2], "en"), tag)
            self.assertEqual(locale("auto", tag), tag)
        self.assertEqual(CONFIG.silence_ms, 1000)
        self.assertEqual(recognition_locale("auto"), "auto")
        self.assertEqual(recognition_locale("hi"), "hi-IN")
        self.assertEqual(voice_cfg.clamp_silence_ms(100), 500)
        self.assertEqual(voice_cfg.clamp_silence_ms(9000), 3000)
        self.assertIn("stun:stun.l.google.com:19302", parse_ice_servers(""))
        noisy_terms = ["Nanded", "nanded"] + [f"term_{i}_" + ("x" * 80) for i in range(70)]
        cleaned_terms = normalize_keyterms(noisy_terms)
        self.assertLessEqual(len(cleaned_terms), MAX_KEYTERMS)
        self.assertTrue(all(len(t) <= MAX_KEYTERM_LEN for t in cleaned_terms))
        self.assertEqual(sum(1 for t in cleaned_terms if t.casefold() == "nanded"), 1)
        self.assertEqual(locale("auto", "unknown", "mr"), "mr-IN")

    def test_voice_only_reads_public_text(self):
        self.assertEqual(
            speakable("<think>private</think> **Hello**. [पाणी](https://x) आहे."),
            ["Hello.", "पाणी आहे."],
        )
        self.assertFalse(speakable('{"tool":"dispatch"}'))
        self.assertFalse(speakable("<analysis>test"))
        self.assertLessEqual(len("".join(speakable("hello " * 1000))), CONFIG.max_chars)

    def test_window(self):
        with patch("app.voice.usage._accounts", {}):
            meter = claim("user")
            with self.assertRaises(VoiceError):
                claim("user")
            meter.reserve(32000 * 600, 4000)
            with self.assertRaises(VoiceError):
                meter.reserve(chars=1)
            with self.assertRaises(VoiceError):
                meter.reserve(pcm=1280)

    def test_authorization(self):
        with self.assertRaisesRegex(VoiceError, "unauthorized"):
            router.authorize("", "chat")
        with patch.object(router, "get_session_factory") as factory, patch.object(router, "get_current_user") as auth:
            factory.return_value.return_value.__enter__.return_value.get.return_value.user_id = "another"
            auth.return_value.user_id = "mine"
            with self.assertRaisesRegex(VoiceError, "forbidden"):
                router.authorize("Bearer token", "chat")

    def test_ws_rejects_unauthenticated(self):
        app = FastAPI()
        app.include_router(router.router)
        with patch.object(router, "CONFIG", replace(CONFIG, enabled=True)), \
                patch.object(router, "gemini_voice_configured", return_value=True), \
                patch.object(router, "_sarvam_key", return_value=""), patch.object(router, "_gemini_api_key", return_value="test"):
            with TestClient(app).websocket_connect(
                "wss://testserver/api/voice/live",
                headers={"x-chat-session": "test"},
            ) as ws:
                self.assertEqual(ws.receive_json()["code"], "unauthorized")


class Stream(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncMock()
        self.session = Session(self.client, "fake", Usage())

    async def test_quota_never_retries(self):
        async def no_credit(*args, **kwargs):
            raise VoiceError("quota")
            yield

        with patch("app.voice.session.synthesis", no_credit):
            await self.session.speak(["hello"], "hi-IN", 1)
        self.assertEqual(self.session.chars, 5)
        self.assertEqual(self.client.send_json.await_args.args[0]["code"], "quota")

    async def test_interims_and_final_replay(self):
        events = [
            {"event": "vad.speech_start"},
            {"event": "transcript.partial", "utterance_idx": 0, "text": "Nanded"},
            {"event": "transcript.final", "utterance_idx": 0, "text": "Nanded 12", "language": "hi-IN"},
            {"event": "transcript.final", "utterance_idx": 0, "text": "Nanded 12"},
            {"event": "transcript.partial", "utterance_idx": 0, "text": "old"},
            {"event": "transcript.final", "utterance_idx": 1, "text": "Nanded 12"},
            {"event": "session.end"},
        ]
        with patch("app.voice.session.receive", side_effect=events):
            with self.assertRaises(VoiceError):
                await self.session.transcripts(None)
        sent = [c.args[0] for c in self.client.send_json.await_args_list]
        self.assertEqual(
            [s["type"] for s in sent],
            ["state.changed", "transcript.partial", "transcript.final", "transcript.final"],
        )
        self.assertEqual([s["turn"] for s in sent], [0, 0, 1, 2])
        self.assertEqual(sent[-1]["language"], "hi-IN")

    async def test_invalid_frame(self):
        self.client.receive.return_value = {"type": "websocket.receive", "bytes": bytes(3000)}
        with self.assertRaisesRegex(VoiceError, "invalid_frame"):
            await self.session.read_client()

    async def test_stream_and_cleanup(self):
        stt = AsyncMock()
        incoming = asyncio.Queue()
        outgoing = asyncio.Queue()
        self.client.receive.side_effect = incoming.get
        stt.recv.side_effect = outgoing.get

        @asynccontextmanager
        async def open_stream(key):
            yield stt

        with patch("app.voice.session.recognition", open_stream):
            task = asyncio.create_task(self.session.run())
            for i in range(1, 9):
                await incoming.put({"type": "websocket.receive", "bytes": i.to_bytes(4, "big") + bytes(1280)})
            async with asyncio.timeout(2):
                while stt.send.await_count < 8:
                    await asyncio.sleep(0.001)
                await incoming.put({"type": "websocket.disconnect"})
                await task
        self.assertEqual(self.session.usage.pcm, 10240)
        self.assertEqual(self.client.send_json.await_args.args[0]["accepted"], 8)

    async def test_stale_generation_and_cancellation(self):
        started, cancelled = asyncio.Event(), asyncio.Event()

        async def stream(*args, **kwargs):
            started.set()
            try:
                await asyncio.sleep(50)
                yield bytes(320)
            finally:
                cancelled.set()

        self.session.turn = 1
        request = dict(session=self.session.id, type="assistant.final", text="Hello", turn=1)
        with patch("app.voice.session.synthesis", stream):
            async with asyncio.TaskGroup() as self.session.tasks:
                await self.session.control(dict(request, seq=1))
                await asyncio.wait_for(started.wait(), 1)
                await self.session.control(dict(request, seq=2))
                self.session.interrupt()
                await asyncio.wait_for(cancelled.wait(), 1)
        self.assertEqual(self.session.chars, 5)
        self.client.send_json.assert_not_called()
        with self.assertRaisesRegex(VoiceError, "sequence"):
            await self.session.control(dict(request, seq=2))

    async def test_voice_fallback_only_before_audio(self):
        calls = []

        async def stream(key, language, voice, clauses):
            calls.append(voice)
            if len(calls) == 1:
                raise VoiceError("speaker")
            yield bytes(320)

        with patch("app.voice.session.synthesis", stream):
            await self.session.speak(["hello"], "mr-IN", 1)
        self.assertEqual(calls, list(VOICES["mr-IN"][:2]))
        self.assertEqual(self.client.send_json.await_args.args[0]["type"], "audio.end")

    async def test_allow_interruptions_setting_and_live_update(self):
        self.session.allow_interruptions = False
        self.session.speaking = asyncio.create_task(asyncio.sleep(5))
        events = [{"event": "vad.speech_start"}, {"event": "session.end"}]
        with patch("app.voice.session.receive", side_effect=events):
            with self.assertRaises(VoiceError):
                await self.session.transcripts(None)
        self.assertFalse(self.session.interrupted)
        self.assertFalse(self.session.speaking.done())

        stt_mock = AsyncMock()
        self.session._stt = stt_mock
        ok = await self.session.control({
            "session": self.session.id,
            "seq": 1,
            "type": "settings.update",
            "allow_interruptions": True,
            "pause_ms": 2600,
        })
        self.assertTrue(ok)
        self.assertTrue(self.session.allow_interruptions)
        self.assertEqual(self.session.silence_ms, 2600)
        stt_mock.send.assert_awaited_once()
        payload = json.loads(stt_mock.send.await_args.args[0])
        self.assertEqual(payload, {"event": "config.update", "silence_duration_ms": 2600})
        self.session.speaking.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await self.session.speaking

    async def test_rest_transcribe_and_speak_endpoints(self):
        from app.core.rbac import get_current_user
        from app.main import app

        wav_bytes = provider.pcm16_to_wav(b"\x00\x01" * 1600, 16000)
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 16000))

        fake_user = SimpleNamespace(user_id="usr-voice-rest", email="voice@example.com", role="CITIZEN")
        app.dependency_overrides[get_current_user] = lambda: fake_user
        captured = {}

        async def fake_transcribe(key, audio, **kwargs):
            captured["kwargs"] = kwargs
            captured["len"] = len(audio)
            return "सिडको भागात चार दिवसांपासून पाणी नाही.", "mr-IN", "gemini"

        async def fake_synth(key, lang, voice, clauses, **kwargs):
            captured["tts"] = (lang, voice, clauses)
            return wav_bytes

        try:
            with patch("app.voice.router.voice_configured", return_value=True), \
                 patch("app.voice.router.gemini_voice_configured", return_value=True), \
                 patch("app.voice.router._sarvam_key", return_value=""), \
                 patch("app.voice.router._gemini_api_key", return_value="fake-key"), \
                 patch("app.voice.router.transcribe_audio_bytes", side_effect=fake_transcribe), \
                 patch("app.voice.router.synthesize_wav", side_effect=fake_synth):
                client = TestClient(app)
                r1 = client.post(
                    "/api/voice/transcribe",
                    files={"file": ("utterance.wav", wav_bytes, "audio/wav")},
                    data={"language_code": "mr", "mode": "transcribe"},
                )
                self.assertEqual(r1.status_code, 200)
                body = r1.json()
                self.assertEqual(body["language"], "mr")
                self.assertEqual(body["provider"], "gemini")
                self.assertEqual(captured["kwargs"]["language_code"], "mr")
                self.assertEqual(captured["len"], len(wav_bytes))

                r2 = client.post(
                    "/api/voice/speak",
                    json={"text": "तुमचा मसुदा तयार आहे.", "language_code": "mr-IN"},
                )
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.headers["content-type"], "audio/wav")
                self.assertEqual(r2.headers["x-voice-provider"], "gemini")
                self.assertEqual(r2.headers["x-voice-framework"], "pipecat")
                self.assertEqual(r2.headers["x-voice-voice"], PRIMARY_VOICE)
                self.assertEqual(r2.content[:4], b"RIFF")
                self.assertEqual(captured["tts"][0], "mr-IN")
                self.assertEqual(captured["tts"][1], PRIMARY_VOICE)
        finally:
            app.dependency_overrides.pop(get_current_user, None)
