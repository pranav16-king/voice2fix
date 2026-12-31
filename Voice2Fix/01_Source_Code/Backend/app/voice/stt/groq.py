"""Groq Whisper STT adapter with bounded concurrency, audio validation, and honest metadata.

Zero Sarvam AI. Never logs secrets, tokens, prompts, or raw citizen speech/transcripts.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import math
import struct
import threading
import time
import wave
import weakref
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.llm import (
    _disabled_keys, _get_groq_sdk, _get_latency_ms, _pool_lock, _record_latency, get_llm_client,
)
from app.core.mongo_orm import Session
from app.core.redis_cache import is_key_in_cooldown, mark_key_cooldown
from app.voice.stt.base import Hypothesis
from app.voice.stt.lexicon import (
    assess_transcript_quality,
    build_language_prompt,
    clear_lexicon_cache_for_tests,
    normalize_civic_entities,
)
from app.voice.stt.preprocess import (
    SAMPLE_RATE,
    SpeechMetrics,
    enhance_audio_for_stt,
    resample_to_16k,
)

logger = logging.getLogger("voice2fix.voice.stt.groq")

MAX_AUDIO_BYTES = 15 * 1024 * 1024
ALLOWED_EXTS = frozenset({".webm", ".ogg", ".wav", ".m4a", ".mp3", ".mp4", ".flac", ".mpeg", ".mpga"})
EXT_MIME_MAP: dict[str, str] = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".m4a": "audio/m4a",
    ".mp3": "audio/mpeg",
    ".mp4": "audio/mp4",
    ".flac": "audio/flac",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
}
# Accuracy-first order: full whisper-large-v3 gives stronger Marathi/Hindi/code-mix decoding
# than distilled turbo; falls back to turbo under rate limits or fast-mode partials.
GROQ_MODELS: tuple[str, ...] = ("whisper-large-v3", "whisper-large-v3-turbo")
GROQ_FAST_MODELS: tuple[str, ...] = ("whisper-large-v3-turbo", "whisper-large-v3")
MAX_BASE_PROMPT_CHARS = 220
MAX_FULL_PROMPT_CHARS = 260
_MAX_WORKERS = 4

_STT_EXECUTOR = ThreadPoolExecutor(max_workers=_MAX_WORKERS, thread_name_prefix="groq-stt")
_loop_sems: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()
_sem_lock = threading.Lock()

_LANG_NAME_MAP: dict[str, str] = {
    "mr": "mr",
    "marathi": "mr",
    "hi": "hi",
    "hindi": "hi",
    "en": "en",
    "english": "en",
}


class AudioValidationError(ValueError):
    """Raised when uploaded or streamed audio fails magic-byte, alignment, or duration checks."""


class STTUnavailableError(RuntimeError):
    """Raised when no Groq STT provider key is configured or all providers fail."""


def _get_loop_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    with _sem_lock:
        sem = _loop_sems.get(loop)
        if sem is None:
            sem = asyncio.Semaphore(_MAX_WORKERS)
            _loop_sems[loop] = sem
        return sem


def validate_audio_header(audio_bytes: bytes) -> str:
    """Inspect magic bytes and return detected container name, or raise AudioValidationError."""
    if not audio_bytes:
        raise AudioValidationError("Audio payload is empty.")
    head = audio_bytes[:16]
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if len(head) >= 4 and head[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if len(head) >= 4 and head[:4] == b"OggS":
        return "ogg"
    if len(head) >= 4 and head[:4] == b"fLaC":
        return "flac"
    if len(head) >= 3 and head[:3] == b"ID3":
        return "mp3"
    if (
        len(head) >= 2
        and head[0] == 0xFF
        and (head[1] & 0xE0) == 0xE0
        and (head[1] & 0x18) != 0x08
        and (head[1] & 0x06) != 0x00
    ):
        return "mp3"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "mp4"
    raise AudioValidationError("Unsupported or malformed audio header.")


def _validate_wav_alignment(wav_bytes: bytes) -> tuple[int, int, int, int]:
    """Verify RIFF/WAVE chunk sizes and sample block alignment.

    Returns (channels, sample_rate, bits_per_sample, data_bytes).
    """
    if len(wav_bytes) < 44 or wav_bytes[:4] != b"RIFF" or wav_bytes[8:12] != b"WAVE":
        raise AudioValidationError("Invalid RIFF/WAVE header.")

    offset = 12
    channels = 0
    sample_rate = 0
    block_align = 0
    bits_per_sample = 0
    data_size: int | None = None
    total = len(wav_bytes)

    while offset + 8 <= total:
        chunk_id = wav_bytes[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", wav_bytes, offset + 4)[0]
        payload_start = offset + 8
        payload_end = payload_start + chunk_size

        if chunk_id == b"fmt ":
            if chunk_size < 16 or payload_end > total:
                raise AudioValidationError("Truncated WAV fmt chunk.")
            audio_fmt, channels, sample_rate, _byte_rate, block_align, bits_per_sample = struct.unpack_from(
                "<HHIIHH", wav_bytes, payload_start
            )
            if audio_fmt not in (1, 3, 0xFFFE):
                raise AudioValidationError("Unsupported WAV sample format.")
        elif chunk_id == b"data":
            if chunk_size != 0xFFFFFFFF and payload_end > total:
                raise AudioValidationError("Truncated WAV data chunk.")
            data_size = (total - payload_start) if chunk_size == 0xFFFFFFFF else chunk_size
            break

        # RIFF chunks are padded to even byte lengths
        offset = payload_end + (chunk_size & 1)

    if channels < 1 or sample_rate <= 0 or block_align <= 0 or bits_per_sample <= 0:
        raise AudioValidationError("WAV file missing valid audio format metadata.")
    expected_align = channels * max(1, bits_per_sample // 8)
    if bits_per_sample % 8 != 0 or block_align != expected_align:
        raise AudioValidationError("WAV block alignment does not match channel/bit depth.")
    if data_size is None or data_size <= 0:
        raise AudioValidationError("WAV file contains no audio samples.")
    if data_size % block_align != 0:
        raise AudioValidationError("WAV audio data length is not sample-aligned.")
    return channels, sample_rate, bits_per_sample, data_size


def to_wav(
    audio_bytes: bytes,
    *,
    raw_pcm: bool = False,
    sample_rate: int = 16000,
    channels: int = 1,
    target_sample_rate: int = 16000,
    max_duration_s: float | None = None,
    min_duration_s: float = 0.0,
) -> tuple[bytes, float]:
    """Validate alignment/duration and convert PCM16 or decodable container audio to mono PCM16 WAV.

    Returns (wav_bytes, duration_seconds).
    """
    import numpy as np
    from scipy.signal import resample_poly

    eff_max = float(max_duration_s if max_duration_s is not None else get_settings().voice_max_turn_seconds)
    if eff_max <= 0:
        raise AudioValidationError("max_duration_s must be positive.")
    if target_sample_rate <= 0:
        raise AudioValidationError("target_sample_rate must be positive.")
    if not audio_bytes:
        raise AudioValidationError("Audio payload is empty.")

    if raw_pcm:
        if sample_rate <= 0 or channels < 1:
            raise AudioValidationError("Invalid raw PCM sample_rate or channels.")
        frame_bytes = 2 * channels
        if len(audio_bytes) % frame_bytes != 0:
            raise AudioValidationError("Raw PCM16 payload is not frame-aligned.")
        samples = np.frombuffer(audio_bytes, dtype="<i2").astype(np.float32) / 32768.0
        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1)
        orig_sr = int(sample_rate)
    else:
        fmt = validate_audio_header(audio_bytes)
        if fmt == "wav":
            _validate_wav_alignment(audio_bytes)
        try:
            import soundfile as sf

            with sf.SoundFile(io.BytesIO(audio_bytes)) as source:
                orig_sr = source.samplerate
                if source.channels > 8 or not 8000 <= orig_sr <= 192000:
                    raise AudioValidationError("Unsupported channel count or sample rate.")
                if source.frames > int(eff_max * orig_sr):
                    raise AudioValidationError("Audio duration exceeds turn limit.")
                data = source.read(frames=int(eff_max * orig_sr) + 1, dtype="float32")
        except AudioValidationError:
            raise
        except Exception as exc:
            raise AudioValidationError(f"Unable to decode audio container ({type(exc).__name__}).") from exc
        if getattr(data, "ndim", 1) == 2:
            samples = np.mean(data, axis=1)
        else:
            samples = np.asarray(data, dtype=np.float32)
        orig_sr = int(orig_sr)

    if orig_sr <= 0 or samples.size == 0:
        raise AudioValidationError("Audio contains no decodable frames.")
    if not bool(np.isfinite(samples).all()):
        raise AudioValidationError("Audio contains non-finite sample values.")

    duration_s = float(samples.shape[0]) / float(orig_sr)
    if duration_s < min_duration_s:
        raise AudioValidationError(f"Audio duration {duration_s:.2f}s is below minimum {min_duration_s:.2f}s.")
    if duration_s > eff_max:
        raise AudioValidationError(f"Audio duration {duration_s:.2f}s exceeds limit {eff_max:.2f}s.")

    if orig_sr != target_sample_rate:
        if target_sample_rate == SAMPLE_RATE:
            samples, _engine = resample_to_16k(samples, orig_sr)
        else:
            gcd = math.gcd(orig_sr, target_sample_rate)
            samples = resample_poly(samples, target_sample_rate // gcd, orig_sr // gcd).astype(np.float32, copy=False)

    pcm16 = np.round(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(target_sample_rate)
        wf.writeframes(pcm16.tobytes())
    return out.getvalue(), round(duration_s, 4)


def _float_to_wav_16k(samples: Any) -> bytes:
    import numpy as np

    pcm16 = np.round(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())
    return out.getvalue()


def _enhance_pcm16_wav(
    wav_bytes: bytes,
    *,
    denoise: bool = True,
    trim_silence: bool = True,
) -> tuple[bytes, SpeechMetrics | None]:
    """Run bandpass + Silero ONNX VAD + conditional STFT denoise + soft AGC on 16 kHz mono WAV."""
    import numpy as np

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            sr = wf.getframerate()
        if sr != SAMPLE_RATE or not frames:
            return wav_bytes, None
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
        enhanced, metrics = enhance_audio_for_stt(
            samples,
            trim_silence=trim_silence,
            denoise=denoise,
            target_dbfs=-20.0,
            pad_ms=320,
        )
        if enhanced.size < int(0.16 * SAMPLE_RATE):
            return wav_bytes, metrics
        return _float_to_wav_16k(enhanced), metrics
    except Exception as exc:
        logger.debug("STT audio enhancement skipped (%s)", type(exc).__name__)
        return wav_bytes, None


def build_domain_prompt(
    db: Session | None,
    hint_text: str = "",
    language: str = "auto",
) -> str:
    """Build a language-specific compact civic vocabulary prompt (<= 220/260 chars)."""
    return build_language_prompt(
        db,
        language=language,
        hint_text=hint_text,
        max_base_chars=MAX_BASE_PROMPT_CHARS,
        max_full_chars=MAX_FULL_PROMPT_CHARS,
    )


def _normalize_language(reported: str | None, requested: str | None) -> str:
    """Return explicit client language if given, else normalize provider-reported language honestly.

    No keyword-list guessing between Marathi and Hindi.
    """
    req = (requested or "").strip().lower()
    if req in {"mr", "hi", "en"}:
        return req
    rep = (reported or "").strip().lower()
    if rep in _LANG_NAME_MAP:
        return _LANG_NAME_MAP[rep]
    if len(rep) == 2 and rep.isascii() and rep.isalpha():
        return rep
    return "unknown"


def _provider_silence(result: Any) -> bool:
    """Suppress a turn only if every segment explicitly reports high no-speech probability."""
    segments = getattr(result, "segments", None)
    if not segments:
        return False
    for segment in segments:
        prob = (segment.get("no_speech_prob") if isinstance(segment, dict)
                else getattr(segment, "no_speech_prob", None))
        if not isinstance(prob, (int, float)) or not 0.85 < prob <= 1:
            return False
    return True


def _estimate_confidence(verbose_obj: Any) -> float | None:
    """Estimate acoustic confidence from Whisper segment avg_logprob only when genuinely reported."""
    try:
        segs = getattr(verbose_obj, "segments", None)
        if not segs:
            return None
        probs: list[float] = []
        for s in segs:
            avg_lp = s.get("avg_logprob") if isinstance(s, dict) else getattr(s, "avg_logprob", None)
            no_sp = s.get("no_speech_prob") if isinstance(s, dict) else getattr(s, "no_speech_prob", None)
            if isinstance(no_sp, (int, float)) and no_sp > 0.85:
                continue
            if isinstance(avg_lp, (int, float)) and math.isfinite(float(avg_lp)):
                probs.append(max(0.0, min(1.0, math.exp(float(avg_lp)))))
        if not probs:
            return None
        return round(sum(probs) / len(probs), 3)
    except Exception:
        return None


def _normalize_lang_param(language: str | None) -> str | None:
    req = (language or "auto").strip().lower().replace("_", "-").split("-", 1)[0]
    return _LANG_NAME_MAP.get(req)


def _normalize_upload(raw: bytes, fmt: str, max_seconds: float) -> tuple[bytes, float]:
    if fmt == "wav":
        channels, sr, bits, size = _validate_wav_alignment(raw)
        if channels > 8 or not 8000 <= sr <= 192000 or bits not in (8, 16, 24, 32):
            raise AudioValidationError("Unsupported audio format.")
        if size > max_seconds * sr * channels * (bits // 8):
            raise AudioValidationError("Audio duration exceeds turn limit.")
        return to_wav(raw, max_duration_s=max_seconds)

    # PyAV is already used by aiortc. Limit probing to the detected format,
    # an in-memory file and one audio track. Enforce duration during decoding.
    import av

    pcm = bytearray()
    try:
        with av.open(io.BytesIO(raw), format=fmt, options={"protocol_whitelist": "pipe"}) as media:
            if len(media.streams.audio) != 1:
                raise AudioValidationError("Expected one audio track.")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in media.decode(audio=0):
                for packet in resampler.resample(frame):
                    pcm.extend(packet.to_ndarray().tobytes())
                    if len(pcm) > max_seconds * 32000:
                        raise AudioValidationError("Audio duration exceeds turn limit.")
            for packet in resampler.resample(None):
                pcm.extend(packet.to_ndarray().tobytes())
    except AudioValidationError:
        raise
    except (ValueError, EOFError, av.FFmpegError, OSError) as exc:
        raise AudioValidationError("Invalid or unsupported audio container.") from exc
    return to_wav(bytes(pcm), raw_pcm=True, max_duration_s=max_seconds)


def _try_openrouter_audio_rescue(
    wav_bytes: bytes,
    *,
    lang_param: str | None,
    timeout_s: float,
) -> tuple[str | None, str | None]:
    """Optional STS-grade multimodal audio rescue via OpenRouter (strictly opt-in & fail-open).

    Returns (transcript, model_id) or (None, None) when disabled, unconfigured, or out of credits.
    """
    settings = get_settings()
    if not settings.voice_openrouter_audio_rescue:
        return None, None
    api_key = (settings.openrouter_api_key or "").strip()
    if not api_key or timeout_s <= 1.0:
        return None, None
    import base64
    import httpx

    model_id = (settings.voice_openrouter_audio_model or "google/gemini-3.5-flash-lite").strip()
    lang_hint = f" Expected language hint: {lang_param}." if lang_param else " Spoken in Marathi, Hindi, or Indian English."
    b64 = base64.b64encode(wav_bytes).decode("ascii")
    try:
        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model_id,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Transcribe this citizen civic-grievance audio verbatim in its original "
                                    "spoken script (Devanagari for Marathi/Hindi, Latin for English). "
                                    f"Do not translate or summarize. Return only the transcript.{lang_hint}"
                                ),
                            },
                            {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
                        ],
                    }
                ],
                "max_tokens": 220,
                "temperature": 0.0,
            },
            timeout=min(timeout_s, 10.0),
        )
        if resp.status_code != 200:
            logger.info("OpenRouter audio rescue skipped (status=%s)", resp.status_code)
            return None, None
        content = str(resp.json()["choices"][0]["message"].get("content") or "").strip()
        return (content if content else None), model_id
    except Exception as exc:
        logger.debug("OpenRouter audio rescue failed (%s)", type(exc).__name__)
        return None, None


def _select_models(mode: str | None) -> tuple[str, ...]:
    eff = (mode or get_settings().voice_stt_mode or "accuracy").strip().lower()
    if eff == "fast":
        return GROQ_FAST_MODELS
    return GROQ_MODELS


def _record_groq_stt_error(api_key: str, exc: Exception, model: str) -> bool:
    """Disable invalid keys and cool down throttled/failing keys for immediate STT failover."""
    status_code = getattr(exc, "status_code", None)
    err_type = type(exc).__name__
    if status_code in (401, 403) or err_type in ("AuthenticationError", "PermissionDeniedError"):
        with _pool_lock:
            _disabled_keys.add(api_key)
        mark_key_cooldown("groq", api_key, ttl_s=300)
        return True
    if status_code == 429 or err_type == "RateLimitError" or "429" in str(exc):
        mark_key_cooldown(f"groq_stt:{model}", api_key, ttl_s=30)
        return False  # The other Whisper model may have quota on this key.
    if err_type in ("APITimeoutError", "TimeoutError") or isinstance(exc, TimeoutError):
        mark_key_cooldown("groq_stt", api_key, ttl_s=30)
        return True
    if err_type in ("APIConnectionError", "InternalServerError") or (
        isinstance(status_code, int) and status_code >= 500
    ):
        mark_key_cooldown("groq_stt", api_key, ttl_s=20)
        return True
    return False


def _sync_groq_transcribe(
    *,
    audio_bytes: bytes,
    filename: str,
    mime_type: str,
    lang_param: str | None,
    prompt: str,
    key_chain: list[tuple[str, str]],
    duration_s: float | None,
    t0: float,
    models: tuple[str, ...] = GROQ_MODELS,
    metrics: SpeechMetrics | None = None,
    db: Session | None = None,
    is_final: bool = True,
) -> Hypothesis:
    last_err: Exception | None = None

    def _finalize(
        *,
        raw_text: str,
        reported_lang: str | None,
        conf: float | None,
        model_name: str,
        slot_name: str,
        fallback_used: bool,
        silent: bool = False,
        error: str | None = None,
    ) -> Hypothesis:
        text = "" if silent else raw_text
        norm_lang = _normalize_language(str(reported_lang or ""), lang_param)
        rescue_used = False
        final_model = model_name
        final_provider = "groq_whisper"

        needs_clar, reasons = assess_transcript_quality(
            text,
            requested_lang=lang_param,
            confidence=conf,
            snr_db=metrics.snr_db if metrics else None,
            vad_has_speech=metrics.vad_has_speech if metrics else True,
        )

        # Optional multimodal audio rescue only on final suspicious/low-confidence turns.
        if is_final and not silent and not error and (needs_clar or (conf is not None and conf < 0.55)):
            rem = 15.0 - (time.perf_counter() - t0)
            rescued, rescue_model = _try_openrouter_audio_rescue(audio_bytes, lang_param=lang_param, timeout_s=rem)
            if rescued:
                rescue_used = True
                text = rescued
                final_model = f"{model_name}+{rescue_model}"
                final_provider = "groq_whisper+openrouter_audio"
                needs_clar, reasons = assess_transcript_quality(
                    text,
                    requested_lang=lang_param,
                    confidence=None,
                    snr_db=metrics.snr_db if metrics else None,
                    vad_has_speech=metrics.vad_has_speech if metrics else True,
                )

        normalized, corrections = normalize_civic_entities(text, db=db) if (is_final and text) else (text, [])
        return Hypothesis(
            text=normalized if normalized else text,
            language=norm_lang,
            is_final=is_final,
            confidence=conf,
            language_confidence=None,
            provider=final_provider,
            model=final_model,
            key_slot=slot_name,
            latency_ms=round((time.perf_counter() - t0) * 1000),
            fallback_used=fallback_used,
            error=error,
            duration_s=duration_s,
            verbatim_text=text,
            normalized_text=normalized,
            corrections=tuple(corrections),
            snr_db=metrics.snr_db if metrics else None,
            speech_ratio=metrics.speech_ratio if metrics else None,
            vad_has_speech=metrics.vad_has_speech if metrics else None,
            vad_engine=metrics.vad_engine if metrics else None,
            denoised=bool(metrics.denoised) if metrics else False,
            needs_clarification=needs_clar,
            clarification_reasons=tuple(reasons),
            audio_rescue_used=rescue_used,
        )

    with _pool_lock:
        disabled = set(_disabled_keys)
    active_chain = [(slot, key) for slot, key in key_chain if key not in disabled]
    failed_keys: set[str] = set()

    for model_name in models:
        effective_chain = sorted(
            active_chain, key=lambda entry: _get_latency_ms("groq_stt", entry[1], model_name) or float("inf")
        )
        for idx, (slot_name, api_key) in enumerate(effective_chain):
            if (
                api_key in failed_keys or is_key_in_cooldown("groq_stt", api_key)
                or is_key_in_cooldown(f"groq_stt:{model_name}", api_key)
            ):
                continue
            remaining = 15.0 - (time.perf_counter() - t0)
            if remaining <= 0:
                raise TimeoutError("Transcription deadline exceeded.")
            attempt_timeout = min(3.0 if (duration_s or 0) <= 25 else 8.0, remaining)
            started = time.perf_counter()
            try:
                client = _get_groq_sdk(api_key)
                kwargs: dict[str, Any] = {
                    "file": (filename, audio_bytes, mime_type),
                    "model": model_name,
                    "prompt": prompt,
                    "response_format": "verbose_json",
                    "temperature": 0.0,
                    "timeout": max(0.1, attempt_timeout),
                }
                if lang_param:
                    kwargs["language"] = lang_param
                result = client.audio.transcriptions.create(**kwargs)
                _record_latency("groq_stt", api_key, model_name, (time.perf_counter() - started) * 1000, slot=slot_name)
                raw_text = str(getattr(result, "text", "") or "").strip()
                reported_lang = getattr(result, "language", None)
                return _finalize(
                    raw_text=raw_text,
                    reported_lang=reported_lang,
                    conf=_estimate_confidence(result),
                    model_name=model_name,
                    slot_name=slot_name,
                    fallback_used=(model_name != models[0] or idx > 0),
                    silent=_provider_silence(result),
                )
            except Exception as exc:
                last_err = exc
                err_type = type(exc).__name__
                if _record_groq_stt_error(api_key, exc, model_name):
                    failed_keys.add(api_key)
                logger.warning(
                    "Groq Whisper STT failed (model=%s, slot=%s, err_type=%s)",
                    model_name,
                    slot_name,
                    err_type,
                )
                if api_key not in failed_keys and err_type == "BadRequestError" and time.perf_counter() - t0 < 15:
                    try:
                        retry_res = client.audio.transcriptions.create(
                            file=(filename, audio_bytes, mime_type),
                            model=model_name,
                            response_format="verbose_json",
                            temperature=0.0,
                            timeout=max(0.1, min(attempt_timeout, 15.0 - (time.perf_counter() - t0))),
                        )
                        raw_text = str(getattr(retry_res, "text", "") or "").strip()
                        reported_lang = getattr(retry_res, "language", None)
                        return _finalize(
                            raw_text=raw_text,
                            reported_lang=reported_lang,
                            conf=_estimate_confidence(retry_res),
                            model_name=model_name,
                            slot_name=slot_name,
                            fallback_used=True,
                            silent=_provider_silence(retry_res),
                        )
                    except Exception as retry_exc:
                        last_err = retry_exc
                        if type(retry_exc).__name__ != "BadRequestError":
                            if _record_groq_stt_error(api_key, retry_exc, model_name):
                                failed_keys.add(api_key)
                            continue
                        logger.warning(
                            "Groq Whisper STT prompt-less retry failed (model=%s, slot=%s, err_type=%s)",
                            model_name,
                            slot_name,
                            type(retry_exc).__name__,
                        )
                        return _finalize(
                            raw_text="",
                            reported_lang=lang_param or "unknown",
                            conf=None,
                            model_name=model_name,
                            slot_name=slot_name,
                            fallback_used=True,
                            silent=True,
                            error="audio_rejected_fallback_to_live_stt",
                        )

    raise STTUnavailableError(
        f"Speech transcription temporarily unavailable ({type(last_err).__name__ if last_err else 'no_provider'})."
    )


class GroqWhisperSTT:
    """Bounded-concurrency Groq Whisper adapter implementing the StreamingSTT protocol."""

    def __init__(self, *, db: Session | None = None) -> None:
        self._db = db

    async def transcribe_utterance(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "utterance.webm",
        content_type: str | None = None,
        language: str = "auto",
        hint_text: str = "",
        prompt_override: str | None = None,
        mode: str | None = None,
        preprocess: bool = True,
        require_speech: bool = False,
        is_final: bool = True,
    ) -> Hypothesis:
        t0 = time.perf_counter()
        if not audio_bytes:
            raise AudioValidationError("Audio payload is empty.")
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise AudioValidationError("Audio file exceeds 15 MB limit.")

        detected_fmt = validate_audio_header(audio_bytes)
        settings = get_settings()
        if settings.voice_stt_engine != "groq_whisper":
            raise STTUnavailableError("This speech engine is disabled.")
        lang_param = _normalize_lang_param(language)
        key_chain = get_llm_client("intake").groq_key_chain("intake")
        max_turn = float(settings.voice_max_turn_seconds)
        models = _select_models(mode)
        deadline = t0 + 16.0

        def run():
            # Never pass client-provided filenames, MIME types or arbitrary
            # containers to the speech provider. Decode only bounded audio.
            wav, duration_s = _normalize_upload(audio_bytes, detected_fmt, max_turn)
            if duration_s < 0.16 or not any(wav[44:]):
                return Hypothesis(
                    text="", language=lang_param or "unknown", is_final=is_final,
                    confidence=None, language_confidence=None, provider="groq_whisper",
                    model="skipped_no_speech", latency_ms=round((time.perf_counter()-t0)*1000),
                    fallback_used=False, duration_s=duration_s, vad_has_speech=False,
                )
            if not key_chain:
                raise STTUnavailableError("Speech transcription is not configured.")
            metrics: SpeechMetrics | None = None
            enhanced_wav = wav
            if preprocess:
                enhanced_wav, metrics = _enhance_pcm16_wav(
                    wav,
                    denoise=is_final,
                    trim_silence=is_final,
                )
            # Exotel can deliver a whole recording of line noise. Avoid sending
            # it to Whisper or treating a hallucinated phrase as a command.
            if require_speech and metrics and not metrics.vad_has_speech:
                return Hypothesis(
                    text="", language=lang_param or "unknown", is_final=is_final,
                    confidence=None, language_confidence=None, provider="groq_whisper",
                    model="skipped_no_speech", latency_ms=round((time.perf_counter() - t0) * 1000),
                    fallback_used=False, duration_s=duration_s, vad_has_speech=False,
                    speech_ratio=metrics.speech_ratio, vad_engine=metrics.vad_engine,
                )
            prompt = prompt_override if prompt_override is not None else build_domain_prompt(
                self._db, hint_text=hint_text, language=lang_param or "auto")
            return _sync_groq_transcribe(
                audio_bytes=enhanced_wav, filename="utterance.wav", mime_type="audio/wav",
                lang_param=lang_param, prompt=prompt[:MAX_FULL_PROMPT_CHARS],
                key_chain=key_chain, duration_s=duration_s, t0=t0,
                models=models, metrics=metrics, db=self._db, is_final=is_final,
            )

        sem = _get_loop_semaphore()
        try:
            await asyncio.wait_for(sem.acquire(), 1.5)
        except TimeoutError as exc:
            raise STTUnavailableError("Speech worker busy.") from exc
        try:
            work = asyncio.get_running_loop().run_in_executor(_STT_EXECUTOR, run)
        except BaseException:
            sem.release()
            raise

        def release(future):
            sem.release()
            if not future.cancelled():
                future.exception()  # observe late exceptions after disconnect

        work.add_done_callback(release)
        # Cancelling an asyncio proxy does not stop the blocking SDK call.
        # Shield its slot until the worker actually finishes.
        return await asyncio.wait_for(asyncio.shield(work), max(.01, deadline - time.perf_counter()))

    async def transcribe_stream(
        self,
        chunks: AsyncIterator[bytes],
        *,
        language: str = "auto",
        hint_text: str = "",
    ) -> AsyncIterator[Hypothesis]:
        """Buffer a bounded live utterance stream and emit one final Groq Whisper hypothesis."""
        buf = bytearray()
        async for chunk in chunks:
            if not chunk:
                continue
            buf.extend(chunk)
            if len(buf) > MAX_AUDIO_BYTES:
                raise AudioValidationError("Audio stream exceeds 15 MB limit.")
        if buf:
            yield await self.transcribe_utterance(bytes(buf), language=language, hint_text=hint_text)


def clear_prompt_cache_for_tests() -> None:
    clear_lexicon_cache_for_tests()
