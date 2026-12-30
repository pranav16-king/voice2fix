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
import logging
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
_pcm_cache: OrderedDict[str, bytes] = OrderedDict()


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
    cached = _pcm_cache.get(cache_key)
    if cached is not None:
        _pcm_cache.move_to_end(cache_key)
        return cached
    import edge_tts

    mp3_buf = bytearray()
    try:
        comm = edge_tts.Communicate(clean, voice=voice)
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                mp3_buf.extend(chunk["data"])
    except Exception as exc:
        logger.warning(
            "Calling TTS synthesis failed (lang=%s, err=%s, msg=%s)",
            language,
            type(exc).__name__,
            str(exc)[:140],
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
        _pcm_cache[cache_key] = pcm
        _pcm_cache.move_to_end(cache_key)
        while len(_pcm_cache) > _PCM_CACHE_MAX:
            _pcm_cache.popitem(last=False)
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
    target_rate = max(8000, min(24000, int(sample_rate)))
    cache_key = hashlib.sha256(
        f"multi:{target_rate}:{pause_ms}:{repr(segments)}".encode("utf-8")
    ).hexdigest()
    cached = _pcm_cache.get(cache_key)
    if cached is not None:
        _pcm_cache.move_to_end(cache_key)
        return cached
    silence = b"\x00\x00" * max(0, int(target_rate * (pause_ms / 1000.0)))
    parts: list[bytes] = []
    for seg_lang, seg_text in segments:
        chunk = await synthesize_pcm16(seg_text, language=seg_lang, sample_rate=target_rate)
        if chunk:
            if parts and silence:
                parts.append(silence)
            parts.append(chunk)
    joined = b"".join(parts)
    if joined:
        _pcm_cache[cache_key] = joined
        _pcm_cache.move_to_end(cache_key)
        while len(_pcm_cache) > _PCM_CACHE_MAX:
            _pcm_cache.popitem(last=False)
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
