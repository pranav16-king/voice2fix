"""Server-side neural TTS adapter for Exotel Voicebot playback (MR / HI / EN -> PCM16 s16le).

Converts speech text to raw mono 16-bit little-endian PCM at Exotel's negotiated
sample rate (8 kHz default, or 16/24 kHz) in ~100 ms chunks using PyAV (`av`).
Returns empty bytes gracefully if unavailable so live calls never break.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import importlib.util
import io
import json
import logging
import re
import threading
from collections import OrderedDict
from typing import AsyncIterator

from app.calling.formatter import (
    format_language_selected, format_progress_prompt, format_voice_retry_prompt,
    is_static_cacheable_prompt, language_menu_segments, sanitize_for_speech,
)
from app.core.redis_cache import cache_get_json, cache_set_json, hash_value

logger = logging.getLogger("voice2fix.calling.tts")

_EDGE_VOICES: dict[str, str] = {
    "mr": "mr-IN-AarohiNeural",
    "hi": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
}
_PCM_CACHE_MAX = 64
_TTS_STREAM_TIMEOUT_S = 10.0
_TTS_L2_NAMESPACE = "call_tts"
_TTS_L2_TTL_S = 86400
_TTS_L2_MAX_TEXT_CHARS = 320
_TTS_L2_MAX_PCM_BYTES = 768 * 1024
_DYNAMIC_PII_RE = re.compile(r"(?:GRV|DRF|SES|USR|MSG)-|\b\d{6,}\b", re.IGNORECASE)
_cache_lock = threading.Lock()
_pcm_cache: OrderedDict[str, bytes] = OrderedDict()


def _is_l2_safe_text(text: str) -> bool:
    """Allow shared Redis L2 caching strictly for short, static, non-PII prompts."""
    clean = (text or "").strip()
    if not clean or len(clean) > _TTS_L2_MAX_TEXT_CHARS:
        return False
    return is_static_cacheable_prompt(clean) and not _DYNAMIC_PII_RE.search(clean)


def _is_l2_safe(text: str, pcm: bytes) -> bool:
    return bool(pcm) and len(pcm) <= _TTS_L2_MAX_PCM_BYTES and _is_l2_safe_text(text)


def _l2_get_pcm(cache_key: str, *, sample_rate: int) -> bytes | None:
    """Read base64 PCM16 from shared Redis L2 cache safely (never raises)."""
    try:
        payload = cache_get_json(_TTS_L2_NAMESPACE, cache_key)
    except Exception:
        return None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None
    if payload.get("rate") != sample_rate:
        return None
    b64 = payload.get("b64")
    if not isinstance(b64, str) or not b64:
        return None
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not raw or len(raw) > _TTS_L2_MAX_PCM_BYTES or len(raw) % 2 != 0:
        return None
    return raw


async def _cached_prompt(cache_key: str, sample_rate: int) -> bytes | None:
    # A slow Redis connection must not hold up the first audio frame.
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_l2_get_pcm, cache_key, sample_rate=sample_rate), timeout=1.6
        )
    except (TimeoutError, OSError):
        return None


def _l2_put_pcm(cache_key: str, pcm: bytes, *, sample_rate: int) -> None:
    """Write base64 PCM16 to Redis L2 asynchronously via shared helper (never blocks or raises)."""
    if not pcm or len(pcm) > _TTS_L2_MAX_PCM_BYTES:
        return
    try:
        cache_set_json(
            _TTS_L2_NAMESPACE,
            cache_key,
            {
                "v": 1,
                "rate": sample_rate,
                "b64": base64.b64encode(pcm).decode("ascii"),
            },
            ttl_s=_TTS_L2_TTL_S,
            async_l2=True,
        )
    except Exception:
        return


def _cache_get(key: str) -> bytes | None:
    with _cache_lock:
        val = _pcm_cache.get(key)
        if val is not None:
            _pcm_cache.move_to_end(key)
        return val


def _cache_put(key: str, value: bytes) -> None:
    if not value:
        return
    with _cache_lock:
        _pcm_cache[key] = value
        _pcm_cache.move_to_end(key)
        while len(_pcm_cache) > _PCM_CACHE_MAX:
            _pcm_cache.popitem(last=False)


def calling_tts_available() -> bool:
    """Return True when edge-tts and PyAV are installed for server-side Exotel playback."""
    try:
        return importlib.util.find_spec("edge_tts") is not None and importlib.util.find_spec("av") is not None
    except (ModuleNotFoundError, ImportError, ValueError):
        return False


def calling_tts_provider() -> str:
    return "edge_tts" if calling_tts_available() else "none"


def voice_for_language(lang: str | None) -> str:
    code = str(lang or "en").strip().lower().split("-", 1)[0]
    return _EDGE_VOICES.get(code, _EDGE_VOICES["en"])


def _mp3_to_pcm16(mp3_bytes: bytes, *, sample_rate: int = 8000) -> bytes:
    """Decode MP3 bytes to mono PCM16 s16le at the exact sample rate Exotel expects."""
    if not mp3_bytes:
        return b""
    import av

    target_rate = max(8000, min(24000, int(sample_rate)))
    pcm = bytearray()
    with av.open(io.BytesIO(mp3_bytes), format="mp3") as container:
        if not container.streams.audio:
            return b""
        resampler = av.AudioResampler(format="s16", layout="mono", rate=target_rate)
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                pcm.extend(resampled.to_ndarray().tobytes())
        for resampled in resampler.resample(None):
            pcm.extend(resampled.to_ndarray().tobytes())
    return bytes(pcm)


async def synthesize_pcm16(
    text: str,
    *,
    language: str = "en",
    sample_rate: int = 8000,
    cache_l2: bool = False,
) -> bytes:
    """Synthesize speech-safe text into raw mono PCM16 s16le bytes (L1 LRU + opt-in static Redis L2)."""
    clean = sanitize_for_speech(text)
    if not clean or not calling_tts_available():
        return b""
    target_rate = max(8000, min(24000, int(sample_rate)))
    voice = voice_for_language(language)
    cache_key = hash_value(f"{voice}:{target_rate}:{clean}")
    static = _is_l2_safe_text(clean)
    cached = _cache_get(cache_key) if static else None
    if cached is not None:
        return cached
    allow_l2 = bool(cache_l2) and static
    if allow_l2:
        l2_pcm = await _cached_prompt(cache_key, target_rate)
        if l2_pcm is not None:
            _cache_put(cache_key, l2_pcm)
            return l2_pcm
    import edge_tts

    mp3_buf = bytearray()

    async def _collect_audio() -> None:
        comm = edge_tts.Communicate(clean, voice=voice)
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                mp3_buf.extend(chunk["data"])

    pcm = b""
    for attempt in range(2):
        mp3_buf.clear()
        try:
            await asyncio.wait_for(_collect_audio(), timeout=_TTS_STREAM_TIMEOUT_S if not attempt else 4.0)
            if mp3_buf:
                pcm = await asyncio.to_thread(_mp3_to_pcm16, bytes(mp3_buf), sample_rate=target_rate)
                if pcm:
                    break
        except Exception as exc:
            logger.warning("Calling TTS failed (lang=%s, attempt=%d, err=%s)", language, attempt + 1, type(exc).__name__)
        # A concurrent warm-up may already have finished while the provider failed.
        if static and (ready := _cache_get(cache_key)):
            return ready
    if pcm and static:
        _cache_put(cache_key, pcm)
    if allow_l2 and _is_l2_safe(clean, pcm):
        _l2_put_pcm(cache_key, pcm, sample_rate=target_rate)
    return pcm


async def synthesize_segments_pcm16(
    segments: list[tuple[str, str]],
    *,
    sample_rate: int = 8000,
    pause_ms: int = 180,
    cache_l2: bool = False,
) -> bytes:
    """Synthesize multi-language (lang, text) segments with native voices and join cleanly."""
    if not segments or not calling_tts_available():
        return b""
    normalized = [
        (voice_for_language(seg_lang), sanitize_for_speech(seg_text), seg_lang)
        for seg_lang, seg_text in segments
    ]
    non_empty = [(v, t, l) for v, t, l in normalized if t]
    if not non_empty:
        return b""
    target_rate = max(8000, min(24000, int(sample_rate)))
    key_payload = json.dumps(
        {"r": target_rate, "p": pause_ms, "s": [[v, t] for v, t, _l in non_empty]},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    cache_key = hash_value(key_payload)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    joined_text = " ".join(clean_text for _voice, clean_text, _seg_lang in non_empty)
    allow_l2 = bool(cache_l2) and _is_l2_safe_text(joined_text)
    if allow_l2:
        l2_pcm = await _cached_prompt(cache_key, target_rate)
        if l2_pcm is not None:
            _cache_put(cache_key, l2_pcm)
            return l2_pcm
    silence = b"\x00\x00" * max(0, int(target_rate * (pause_ms / 1000.0)))
    # Synthesize MR/HI/EN segments concurrently for ~3x faster cold-start trilingual prompts.
    results = await asyncio.gather(
        *(
            synthesize_pcm16(clean_text, language=seg_lang, sample_rate=target_rate, cache_l2=allow_l2)
            for _voice, clean_text, seg_lang in non_empty
        ),
        return_exceptions=True,
    )
    parts: list[bytes] = []
    all_ok = True
    total_chars = len(joined_text)
    for res in results:
        if isinstance(res, bytes) and res:
            if parts and silence:
                parts.append(silence)
            parts.append(res)
        else:
            all_ok = False
    joined = b"".join(parts)
    if joined and all_ok and total_chars <= 640 and _is_l2_safe_text(joined_text):
        _cache_put(cache_key, joined)
    if allow_l2 and all_ok and _is_l2_safe(joined_text, joined):
        _l2_put_pcm(cache_key, joined, sample_rate=target_rate)
    return joined


async def warm_call_prompts() -> None:
    """Warm common IVR audio at both 8 kHz and 16 kHz Exotel rates outside the request path."""
    if not calling_tts_available():
        return
    for rate in (16000, 8000):
        await synthesize_segments_pcm16(language_menu_segments(), sample_rate=rate, cache_l2=True)
        for formatter in (format_language_selected, format_progress_prompt, format_voice_retry_prompt):
            await asyncio.gather(*(
                synthesize_pcm16(formatter(lang), language=lang, sample_rate=rate, cache_l2=True)
                for lang in ("mr", "hi", "en")
            ))


async def iter_pcm16_chunks(
    text: str,
    *,
    language: str = "en",
    sample_rate: int = 8000,
    chunk_ms: int = 100,
    segments: list[tuple[str, str]] | None = None,
    cache_l2: bool = False,
) -> AsyncIterator[bytes]:
    """Yield ~100 ms PCM16 frames suitable for Exotel Voicebot `media` messages."""
    pcm = (
        await synthesize_segments_pcm16(segments, sample_rate=sample_rate, cache_l2=cache_l2)
        if segments
        else await synthesize_pcm16(text, language=language, sample_rate=sample_rate, cache_l2=cache_l2)
    )
    if not pcm and not segments and text != format_voice_retry_prompt(language):
        # Reuse a local recovery prompt during provider outages without retrying the network.
        voice = voice_for_language(language)
        prompt = format_voice_retry_prompt(language)
        pcm = _cache_get(hash_value(f"{voice}:{sample_rate}:{prompt}"))
    if not pcm:
        return
    bytes_per_chunk = max(320, int(sample_rate * 2 * (max(20, min(500, chunk_ms)) / 1000.0)))
    # Ensure exact multiple of 320 bytes (Exotel Voicebot requirement for raw PCM s16le chunks).
    bytes_per_chunk -= bytes_per_chunk % 320
    for offset in range(0, len(pcm), bytes_per_chunk):
        piece = pcm[offset : offset + bytes_per_chunk]
        if not piece:
            continue
        rem = len(piece) % 320
        if rem:
            piece = piece + (b"\x00" * (320 - rem))
        yield piece
