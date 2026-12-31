"""Server-side neural TTS adapter for Exotel Voicebot playback (MR / HI / EN -> PCM16 s16le).

Converts speech text to raw mono 16-bit little-endian PCM at Exotel's negotiated
sample rate (8 kHz default, or 16/24 kHz) in ~100 ms chunks using PyAV (`av`).
Returns empty bytes gracefully if unavailable so live calls never break.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import io
import json
import logging
import threading
from collections import OrderedDict
from typing import AsyncIterator

from app.calling.formatter import sanitize_for_speech

logger = logging.getLogger("voice2fix.calling.tts")

_EDGE_VOICES: dict[str, str] = {
    "mr": "mr-IN-AarohiNeural",
    "hi": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
}
_PCM_CACHE_MAX = 64
_TTS_STREAM_TIMEOUT_S = 10.0
_cache_lock = threading.Lock()
_pcm_cache: OrderedDict[str, bytes] = OrderedDict()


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
) -> bytes:
    """Synthesize speech-safe text into raw mono PCM16 s16le bytes (LRU-cached for instant greetings)."""
    clean = sanitize_for_speech(text)
    if not clean or not calling_tts_available():
        return b""
    target_rate = max(8000, min(24000, int(sample_rate)))
    voice = voice_for_language(language)
    cache_key = hashlib.sha256(f"{voice}:{target_rate}:{clean}".encode("utf-8")).hexdigest()
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    import edge_tts

    mp3_buf = bytearray()

    async def _collect_audio() -> None:
        comm = edge_tts.Communicate(clean, voice=voice)
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                mp3_buf.extend(chunk["data"])

    try:
        await asyncio.wait_for(_collect_audio(), timeout=_TTS_STREAM_TIMEOUT_S)
    except asyncio.TimeoutError:
        logger.warning("Calling TTS synthesis timed out (lang=%s, timeout_s=%s)", language, _TTS_STREAM_TIMEOUT_S)
        return b""
    except Exception as exc:
        logger.warning(
            "Calling TTS synthesis failed (lang=%s, err=%s)",
            language,
            type(exc).__name__,
        )
        return b""
    if not mp3_buf:
        return b""
    try:
        pcm = await asyncio.to_thread(_mp3_to_pcm16, bytes(mp3_buf), sample_rate=target_rate)
    except Exception as exc:
        logger.warning("Calling TTS MP3->PCM decode failed (%s)", type(exc).__name__)
        return b""
    if pcm and len(clean) <= 320:
        _cache_put(cache_key, pcm)
    return pcm


async def synthesize_segments_pcm16(
    segments: list[tuple[str, str]],
    *,
    sample_rate: int = 8000,
    pause_ms: int = 180,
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
    cache_key = hashlib.sha256(key_payload.encode("utf-8")).hexdigest()
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    silence = b"\x00\x00" * max(0, int(target_rate * (pause_ms / 1000.0)))
    # Synthesize MR/HI/EN segments concurrently for ~3x faster cold-start trilingual prompts.
    results = await asyncio.gather(
        *(
            synthesize_pcm16(clean_text, language=seg_lang, sample_rate=target_rate)
            for _voice, clean_text, seg_lang in non_empty
        ),
        return_exceptions=True,
    )
    parts: list[bytes] = []
    all_ok = True
    total_chars = sum(len(clean_text) for _voice, clean_text, _seg_lang in non_empty)
    for res in results:
        if isinstance(res, bytes) and res:
            if parts and silence:
                parts.append(silence)
            parts.append(res)
        else:
            all_ok = False
    joined = b"".join(parts)
    if joined and all_ok and total_chars <= 640:
        _cache_put(cache_key, joined)
    return joined


async def iter_pcm16_chunks(
    text: str,
    *,
    language: str = "en",
    sample_rate: int = 8000,
    chunk_ms: int = 100,
    segments: list[tuple[str, str]] | None = None,
) -> AsyncIterator[bytes]:
    """Yield ~100 ms PCM16 frames suitable for Exotel Voicebot `media` messages."""
    pcm = (
        await synthesize_segments_pcm16(segments, sample_rate=sample_rate)
        if segments
        else await synthesize_pcm16(text, language=language, sample_rate=sample_rate)
    )
    if not pcm:
        return
    bytes_per_chunk = max(320, int(sample_rate * 2 * (max(20, min(500, chunk_ms)) / 1000.0)))
    # Ensure even sample-aligned chunk size
    bytes_per_chunk -= bytes_per_chunk % 2
    for offset in range(0, len(pcm), bytes_per_chunk):
        piece = pcm[offset : offset + bytes_per_chunk]
        if piece:
            yield piece
