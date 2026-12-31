"""Deterministic audio fixtures for the live Exotel call path."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.calling.audio import CallAudioProcessor, FRAME_SAMPLES, PlaybackReference
from app.calling.stream import _pcm16_to_wav
from app.voice.stt import groq
from app.voice.stt.preprocess import SAMPLE_RATE, SileroVADSession, resample_to_16k


def _pcm(x):
    return np.rint(x * 32767).astype("<i2").tobytes()


def _run(processor, x, playing=False):
    frames = x.astype(np.float32).reshape(-1, FRAME_SAMPLES)
    out, scores = zip(*(processor.process(frame, i * .032, playback_active=playing)
                        for i, frame in enumerate(frames)))
    result = np.frombuffer(b"".join(out), dtype="<i2").astype(np.float32) / 32768
    assert result.size == x.size
    return result, np.asarray(scores)


def _rms(x):
    return np.sqrt(np.mean(x**2))


def test_delayed_echo_subtraction_keeps_simultaneous_caller_and_expires():
    rng = np.random.default_rng(3)
    reference = rng.normal(0, .08, 8000).astype(np.float32)
    caller = rng.normal(0, .012, FRAME_SAMPLES).astype(np.float32)
    echo = reference[2137:2137 + FRAME_SAMPLES] * .6
    playback = PlaybackReference()
    playback.remember(_pcm(reference), SAMPLE_RATE, 1.0)
    assert _rms(playback.remove(echo, 1.4)) < .001
    assert _rms(playback.remove(echo + caller, 1.4) - caller) < .002
    np.testing.assert_array_equal(playback.remove(caller, 1.4), caller)
    np.testing.assert_array_equal(playback.remove(echo, 2.2), echo)
    np.testing.assert_array_equal(PlaybackReference().remove(echo, 1.4), echo)


def test_phone_rate_echo_across_mismatched_packet_boundaries():
    # The agent sends 100 ms chunks. The inbound leg can return 20 ms packets.
    reference = np.random.default_rng(30).normal(0, .08, 8000).astype(np.float32)
    playback = PlaybackReference()
    for i in range(0, reference.size, 800):
        playback.remember(_pcm(reference[i:i + 800]), 8000, i / 8000)
    echo = np.concatenate([
        resample_to_16k(.55 * reference[i:i + 160], 8000)[0]
        for i in range(0, reference.size, 160)
    ])
    frames = echo[:30 * FRAME_SAMPLES].reshape(-1, FRAME_SAMPLES)
    residual = np.concatenate([playback.remove(frame, 1.05) for frame in frames])
    assert _rms(residual) < .15 * _rms(echo)


@pytest.mark.parametrize("fallback", [True, False])
def test_fan_hum_and_hiss_are_attenuated_and_do_not_start_turn(fallback):
    vad = SileroVADSession()
    if fallback:
        vad._session = None
    processor = CallAudioProcessor(vad)
    t = np.arange(100 * FRAME_SAMPLES) / SAMPLE_RATE
    noise = (.035 * np.sin(2 * np.pi * 50 * t) + .025 * np.sin(2 * np.pi * 100 * t)
             + .028 * np.sin(2 * np.pi * 290 * t) + np.random.default_rng(14).normal(0, .018, t.size))
    out, prob = _run(processor, noise)
    assert _rms(out[-16000:]) < .35 * _rms(noise[-16000:])
    assert not np.any(np.convolve((prob >= .45).astype(int), np.ones(8), mode="valid") == 8)
    assert not np.any(prob[20:] >= .45)


def test_noise_profile_preserves_speech_and_is_per_call():
    vad = SimpleNamespace(is_onnx=True, score_frame=lambda _: 0.0)
    pipe = CallAudioProcessor(vad)
    rng = np.random.default_rng(9)
    noise = rng.normal(0, .015, 64 * FRAME_SAMPLES)
    filtered, _ = _run(pipe, noise)
    assert _rms(filtered[-16000:]) < .65 * _rms(noise[-16000:])
    vad.score_frame = lambda _: .97
    t = np.arange(25 * FRAME_SAMPLES) / SAMPLE_RATE
    voice = .06 * np.sin(2 * np.pi * 350 * t) + .025 * np.sin(2 * np.pi * 1400 * t)
    out, scores = _run(pipe, voice + noise[:voice.size])
    assert np.mean(scores > .85) > .9
    assert .8 < _rms(out[1024:]) / _rms(voice[1024:]) < 1.2
    fresh, _ = _run(CallAudioProcessor(vad), np.zeros(2 * FRAME_SAMPLES))
    assert not fresh.any()


def test_recording_without_speech_never_calls_provider(monkeypatch):
    fake = SimpleNamespace(groq_key_chain=lambda *args: [("slot", "test")])
    monkeypatch.setattr(groq, "get_llm_client", lambda *_: fake)
    sdk = Mock(side_effect=AssertionError("non-speech must stay local"))
    monkeypatch.setattr(groq, "_get_groq_sdk", sdk)
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    hum = .03 * np.sin(2 * np.pi * 50 * t)
    wav = _pcm16_to_wav(_pcm(hum))
    result = asyncio.run(groq.GroqWhisperSTT().transcribe_utterance(wav, filename="call.wav", require_speech=True))
    assert result.vad_has_speech is False and not result.text
    sdk.assert_not_called()
