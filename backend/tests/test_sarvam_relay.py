"""Offline provider contract tests. Never use the machine's subscription."""
import base64
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from app.voice import router, sarvam
from app.voice.provider import VoiceError
from app.voice.session import Session
from app.voice.usage import Usage
from app.voice.vocabulary import rank_places


class Socket:
    def __init__(self, *events):
        self.sent = []
        self.events = iter(events)

    async def send(self, payload):
        self.sent.append(payload)

    async def recv(self):
        return json.dumps(next(self.events))


def fake_connection(ws):
    @asynccontextmanager
    async def connection(url, key):
        assert key == "offline"
        assert "offline" not in url
        yield ws
    return patch.object(sarvam, "connection", connection)


class RelayTests(IsolatedAsyncioTestCase):
    def test_romanized_short_turn_without_language_confidence(self):
        for text, tag in (("Nanded madhe paani nahi", "mr-IN"),
                          ("Sadak par gaddha hai", "hi-IN"),
                          ("No water in ward twelve", "en-IN")):
            event = {"language": "en-IN", "text": text}
            self.assertEqual(sarvam.final_language(event, "auto"), tag)
            self.assertEqual(sarvam.final_language(event, "mr-IN"), "mr-IN")
            event["language_confidence"] = .95
            self.assertEqual(sarvam.final_language(event, "auto"), "en-IN")

    async def test_web_audio_is_validated_and_only_final_text_is_joined(self):
        wav = sarvam.pcm16_to_wav(bytes(9600), 16000)
        ws = Socket({"event": "session.begin"}, {"event": "transcript.partial", "text": "pa"},
                    {"event": "transcript.final", "text": "पाणी नाही", "language": "mr-IN"},
                    {"event": "session.end"})
        with fake_connection(ws):
            text, tag = await sarvam.transcribe_wav("offline", wav, "auto", ())
        self.assertEqual((text, tag), ("पाणी नाही", "mr-IN"))
        with self.assertRaises(VoiceError):
            await sarvam.transcribe_wav("offline", b"invalid", "auto", ())

    def test_automatic_language_hints(self):
        terms = rank_places({"location_source": "gps", "latitude": 19.81,
                             "longitude": 77.98, "address": "private"}, ["water"] * 80)
        self.assertEqual(terms[0], "Mahur")
        self.assertNotIn("private", terms)
        for pause in (700, 1000, 1500):
            query = parse_qs(urlparse(sarvam.stt_url("auto", terms, pause)).query)
            self.assertEqual(query["language_code"], ["auto"])
            self.assertEqual(query["silence_duration_ms"], [str(pause)])
            self.assertEqual(query["encoding"], ["linear16"])
            self.assertIn("सिडको", json.loads(query["keyterms"][0]))
            self.assertLessEqual(len(json.loads(query["keyterms"][0])), 50)

    async def test_relay_preserves_silence_and_flushes_short_tail(self):
        ws = Socket({"event": "session.begin"}, {"event": "session.end"})
        frames = [bytes(640), b"\1\0" * 320] * 6
        with fake_connection(ws):
            async with sarvam.recognition("offline", "mr", (), 700) as stt:
                for frame in frames:
                    await stt.send(frame)
        self.assertEqual([len(frame) for frame in ws.sent[:-1]], [3200, 3200, 1280])
        self.assertEqual(b"".join(ws.sent[:-1]), b"".join(frames))
        self.assertEqual(json.loads(ws.sent[-1]), {"event": "end"})

    async def test_playback_24k_and_speaker(self):
        pcm = bytes(480)
        ws = Socket({"type": "audio", "data": {"audio": base64.b64encode(pcm).decode()}},
                    {"type": "event", "data": {"event_type": "final"}})
        with fake_connection(ws):
            wav = await sarvam.wav("offline", "mr-IN", sarvam.SPEAKERS["mr-IN"][0], ["पाणी"])
        self.assertEqual(wav[:4], b"RIFF")
        self.assertEqual(int.from_bytes(wav[24:28], "little"), 24000)
        self.assertEqual(wav[44:], pcm)
        self.assertTrue(json.loads(ws.sent[0])["data"]["speaker"].startswith("ishita"))
        for voices in sarvam.SPEAKERS.values():
            self.assertEqual({v.split("_")[0] for v in voices}, {"simran", "ishita"})

    async def test_error_does_not_leak_content(self):
        for code, expected in [("insufficient_balance", "quota"), ("rate_limit", "rate_limit"),
                               ("invalid_subscription_key", "unauthorized")]:
            ws = Socket({"event": "error", "code": code, "message": "private transcript"})
            with self.assertLogs("voice2fix.voice.sarvam", level="WARNING") as logs:
                with self.assertRaises(VoiceError) as caught:
                    await sarvam.read_event(ws)
            self.assertEqual(caught.exception.code, expected)
            self.assertNotIn("private", str(logs.output))

    async def test_language_and_pause_updates(self):
        client = SimpleNamespace(send_json=AsyncMock())
        session = Session(client, "", Usage(), sarvam_key="offline", playback_rate=24000)
        self.assertEqual(session.playback_rate, 24000)
        self.assertEqual(Session(client, "", Usage(), sarvam_key="offline").playback_rate, 16000)
        ws = Socket()
        session._stt = sarvam.Realtime(ws)
        await session.control({"session": session.id, "seq": 1, "type": "language.set", "language": "hi"})
        await session.control({"session": session.id, "seq": 2, "type": "settings.update", "pause_ms": 700})
        self.assertEqual(json.loads(ws.sent[0])["language_code"], "hi-IN")
        self.assertEqual(json.loads(ws.sent[1])["silence_duration_ms"], 700)

    async def test_status_does_not_probe_or_expose_key(self):
        with patch.object(router, "_sarvam_key", return_value="offline"):
            status = await router.voice_status()
        self.assertEqual(status["stt_active_provider"], "sarvam")
        self.assertFalse(status["credentials_verified"])
        self.assertNotIn("offline", json.dumps(status))
