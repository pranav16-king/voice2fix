"""Tests for k2-fsa/OmniVoice TTS endpoints, caching, and safe path validation."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("GROQ_API_KEY", "")

from app.core import tts as tts_core
from app.core.config import get_settings
from app.main import app


class _DummyPrompt:
    def save(self, path: str) -> None:
        Path(path).write_bytes(b"prompt")


class _DummyOmniVoiceModel:
    sampling_rate = 24000

    def create_voice_clone_prompt(self, ref_audio: str, ref_text: str | None = None):
        return _DummyPrompt()

    def generate(self, text: str, language: str | None = None, **kwargs):
        samples = np.linspace(-0.2, 0.2, num=2400, dtype=np.float32)
        return [samples]


def test_tts_status_and_validation_and_cached_clone(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_TTS_IN_TESTS", "1")
    settings = get_settings()
    ref_wav = tmp_path / "reference_voice.wav"
    sf.write(str(ref_wav), np.zeros(24000, dtype=np.float32), 24000, subtype="PCM_16")
    cache_dir = tmp_path / "tts_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    prompt_pt = tmp_path / "voice_prompt.pt"

    monkeypatch.setattr(settings, "omnivoice_enabled", True)
    monkeypatch.setattr(settings, "omnivoice_ref_audio_path", ref_wav)
    monkeypatch.setattr(settings, "omnivoice_prompt_cache_path", prompt_pt)
    monkeypatch.setattr(settings, "tts_cache_dir", cache_dir)
    monkeypatch.setattr(
        tts_core,
        "_load_omnivoice_and_prompt",
        lambda: (_DummyOmniVoiceModel(), _DummyPrompt()),
    )

    client = TestClient(app)

    status_res = client.get("/api/tts/status")
    assert status_res.status_code == 200
    assert status_res.json()["provider"] == "omnivoice"
    assert status_res.json()["reference_audio_present"] is True

    # First call synthesizes WAV using OmniVoice
    res1 = client.post("/api/tts/speak", json={"text": "Namaskar citizen!", "language": "mr-IN"})
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["provider"] == "omnivoice"
    assert body1["language"] == "mr"
    assert body1["cached"] is False
    assert body1["audio_url"].startswith("/api/tts/audio/")
    assert body1["sample_rate"] == 24000

    # Second identical call serves straight from disk cache
    res2 = client.post("/api/tts/speak", json={"text": "Namaskar citizen!", "language": "mr"})
    assert res2.status_code == 200
    assert res2.json()["cached"] is True
    assert res2.json()["cache_key"] == body1["cache_key"]

    # Direct audio retrieval returns audio/wav bytes
    wav_res = client.get(body1["audio_url"])
    assert wav_res.status_code == 200
    assert wav_res.headers["content-type"].startswith("audio/wav")
    assert wav_res.content[:4] == b"RIFF"

    # Reject path traversal keys safely
    bad_res = client.get("/api/tts/audio/..%2F..%2Fsecret.wav")
    assert bad_res.status_code in {400, 404}

    # Empty text rejected
    empty_res = client.post("/api/tts/speak", json={"text": "   ", "language": "en"})
    assert empty_res.status_code == 422

    # Instant mode returns pending=True without blocking on cache miss, and hits cache when already present
    inst_hit = client.post("/api/tts/speak", json={"text": "Namaskar citizen!", "language": "mr", "mode": "instant"})
    assert inst_hit.status_code == 200
    assert inst_hit.json()["cached"] is True
    assert inst_hit.json()["audio_url"] == body1["audio_url"]

    inst_miss = client.post("/api/tts/speak", json={"text": "Uncached live reply test.", "language": "en", "mode": "instant"})
    assert inst_miss.status_code == 200
    assert inst_miss.json()["cached"] is False
    assert inst_miss.json()["pending"] is True
    assert inst_miss.json()["audio_url"] is None
