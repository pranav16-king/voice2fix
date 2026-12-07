"""Local multilingual Speech-to-Text powered by faster-whisper (English, Hindi, Marathi)."""

from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger("voice2fix.whisper_stt")

_MODEL_LOCK = threading.Lock()
_CACHED_MODEL: Any = None
_CACHED_MODEL_NAME: str | None = None

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

_PROMPTS = {
    "mr": "नमस्कार, माझी नागरी तक्रार आहे. रस्ता खड्डे, पाणी पुरवठा, कचरा, वीज आणि गटार समस्या.",
    "hi": "नमस्ते, मेरी नागरिक शिकायत है। सड़क गड्ढे, पानी की सप्लाई, कचरा, बिजली और नाली की समस्या।",
    "en": "Civic grievance report in English, Hindi, or Marathi about roads, water supply, electricity, sanitation.",
    "auto": "नमस्कार, माझी तक्रार आहे. नमस्ते, मेरी शिकायत है. Road pothole water electricity sanitation issue.",
}

_AUDIO_EXTENSIONS = {".m4a", ".aac", ".wav", ".mp3", ".webm", ".ogg", ".opus", ".flac", ".mp4", ".3gp"}


def _get_whisper_model(model_name: str | None = None) -> Any:
    """Thread-safe lazy singleton loader for Faster-Whisper CTranslate2 model."""
    global _CACHED_MODEL, _CACHED_MODEL_NAME
    resolved = (model_name or get_settings().faster_whisper_model or "base").strip()
    if _CACHED_MODEL is not None and _CACHED_MODEL_NAME == resolved:
        return _CACHED_MODEL
    with _MODEL_LOCK:
        if _CACHED_MODEL is not None and _CACHED_MODEL_NAME == resolved:
            return _CACHED_MODEL
        from faster_whisper import WhisperModel

        logger.info("Loading local faster-whisper model '%s' (cpu/int8)...", resolved)
        _CACHED_MODEL = WhisperModel(resolved, device="cpu", compute_type="int8")
        _CACHED_MODEL_NAME = resolved
        return _CACHED_MODEL


def _normalize_hint(language_hint: str | None) -> str | None:
    if not language_hint:
        return None
    h = language_hint.strip().lower()
    if h in {"auto", ""}:
        return None
    if h.startswith("mr"):
        return "mr"
    if h.startswith("hi"):
        return "hi"
    if h.startswith("en"):
        return "en"
    return None


def _run_whisper_pass(
    model: Any,
    audio_path: str,
    *,
    language: str | None,
    initial_prompt: str,
) -> tuple[str, str, float]:
    segments, info = model.transcribe(
        audio_path,
        language=language,
        task="transcribe",
        beam_size=5,
        best_of=5,
        temperature=0.0,
        condition_on_previous_text=False,
        no_speech_threshold=0.6,
        initial_prompt=initial_prompt,
        vad_filter=False,
    )
    seg_list = list(segments)
    kept: list[str] = []
    for seg in seg_list:
        txt = (seg.text or "").strip()
        if not txt:
            continue
        no_sp = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
        avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
        if no_sp >= 0.68 and avg_lp < -0.8:
            continue
        kept.append(txt)
    text = " ".join(kept).strip()
    if text and any(text.lower() == p.lower()[: len(text)] for p in _PROMPTS.values()):
        text = ""
    detected_lang = getattr(info, "language", None) or language or "en"
    lang_prob = float(getattr(info, "language_probability", 0.7) or 0.7)
    return text, detected_lang, lang_prob


def transcribe_audio_locally(
    audio_bytes: bytes,
    *,
    filename: str = "voice.m4a",
    language_hint: str | None = None,
) -> dict[str, Any] | None:
    """Transcribe real audio bytes locally using faster-whisper.

    Returns a transcription dict on valid audio decoding, or ``None`` only when
    ``audio_bytes`` is not a decodable binary audio container (e.g. plain-text unit fixtures).
    Raises ``ValueError`` when a genuine audio recording contains no intelligible speech.
    """
    if not audio_bytes:
        raise ValueError("Uploaded voice recording is empty.")

    suffix = Path(filename or "voice.m4a").suffix.lower()
    if suffix not in _AUDIO_EXTENSIONS:
        suffix = ".m4a"

    model_name = get_settings().faster_whisper_model or "base"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        # Quick container + signal energy probe so plain-UTF8 fixtures return None
        # while genuine silent recordings fail honestly instead of hallucinating prompts.
        import av
        import numpy as np

        peak_abs = 0.0
        try:
            with av.open(tmp_path) as container:
                if not container.streams.audio:
                    return None
                for frame in container.decode(audio=0):
                    arr = frame.to_ndarray()
                    if arr.size == 0:
                        continue
                    if arr.dtype.kind in {"i", "u"}:
                        max_val = float(np.iinfo(arr.dtype).max)
                        cur_peak = float(np.max(np.abs(arr.astype("float32")))) / (max_val or 1.0)
                    else:
                        cur_peak = float(np.max(np.abs(arr)))
                    if cur_peak > peak_abs:
                        peak_abs = cur_peak
        except Exception:
            return None

        if peak_abs < 0.002:
            raise ValueError(
                "The voice recording contains only silence. Please speak clearly into the microphone and try again."
            )

        model = _get_whisper_model(model_name)
        hinted = _normalize_hint(language_hint)
        # Default to multilingual auto-detection unless Hindi/Marathi is explicitly selected;
        # users whose app UI is in English frequently speak Hindi or Marathi.
        whisper_lang = hinted if hinted in {"mr", "hi"} else None
        prompt = _PROMPTS.get(hinted or "auto", _PROMPTS["auto"])

        text, detected_lang, prob = _run_whisper_pass(
            model,
            tmp_path,
            language=whisper_lang,
            initial_prompt=prompt,
        )

        # If Whisper picked Urdu/Arabic script for spoken Hindi/Marathi, re-transcribe in Devanagari.
        if detected_lang in {"ur", "sd", "pa"} or _ARABIC_RE.search(text):
            target_dev = hinted if hinted in {"mr", "hi"} else "hi"
            text, detected_lang, prob = _run_whisper_pass(
                model,
                tmp_path,
                language=target_dev,
                initial_prompt=_PROMPTS[target_dev],
            )

        if not text:
            raise ValueError(
                "No clear speech detected in the audio recording. Please speak clearly in English, Hindi, or Marathi."
            )

        normalized_lang = detected_lang if detected_lang in {"en", "hi", "mr"} else (hinted or "en")
        if _DEVANAGARI_RE.search(text) and normalized_lang == "en":
            normalized_lang = hinted if hinted in {"mr", "hi"} else "hi"

        return {
            "transcript": text,
            "language": normalized_lang,
            "language_probability": round(prob, 4),
            "model": f"faster-whisper-{model_name}",
            "provider": "faster_whisper_local",
            "fallback": False,
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
