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
        tools = build_civic_tools("usr-test-1", "SES-TEST-1")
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
