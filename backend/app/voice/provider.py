"""Provider-neutral Gemini STT/TTS helpers with optional Groq Whisper STT fallback.

Never log raw audio, transcripts, provider messages, or API keys.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import math
import re
import wave
from collections.abc import AsyncIterator, Sequence

import numpy as np
from google import genai
from google.genai import types

from .config import CONFIG, locale, normalize_keyterms, recognition_locale

log = logging.getLogger("voice2fix.voice")

_LANG_NAMES: dict[str, str] = {
    "mr-IN": "Marathi (Devanagari script)",
    "hi-IN": "Hindi (Devanagari script)",
    "en-IN": "Indian English",
}

_EXT_MIME_MAP: dict[str, str] = {
    ".wav": "audio/wav",
    ".wave": "audio/wav",
    ".webm": "audio/webm",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".aac": "audio/aac",
}

_PCM_RATE_RE = re.compile(r"rate\s*=\s*(\d+)", re.IGNORECASE)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_MARATHI_MARKERS = ("आहे", "नाही", "माझ", "आमच", "मध्ये", "येथे", "कृपया", "पाणी", "रस्त", "तक्रार", "नांदेड")
_GROQ_STT_MODELS = ("whisper-large-v3", "whisper-large-v3-turbo")
_EN_CIVIC_FALLBACK_TERMS = (
    "Nanded",
    "CIDCO",
    "Vazirabad",
    "Shivaji Nagar",
    "Taroda Naka",
    "Itwara",
    "Ward",
    "taluka",
    "grievance",
    "ticket",
    "pothole",
    "water supply",
    "pipeline leakage",
    "streetlight",
    "drainage",
    "garbage",
)
_MR_CIVIC_FALLBACK_TERMS = (
    "नांदेड",
    "सिडको",
    "वजिराबाद",
    "शिवाजी नगर",
    "तरोडा",
    "इतवारा",
    "महानगरपालिका",
    "ग्रामपंचायत",
    "पाणीपुरवठा",
    "पाणी गळती",
    "वीजपुरवठा",
    "महावितरण",
    "रस्त्यावर खड्डे",
    "गटार",
    "कचरा गाडी",
    "तक्रार",
    "वॉर्ड",
)
_HI_CIVIC_FALLBACK_TERMS = (
    "नांदेड",
    "सिडको",
    "वजीराबाद",
    "शिवाजी नगर",
    "तरोडा",
    "इतवारा",
    "नगर निगम",
    "ग्राम पंचायत",
    "पानी की समस्या",
    "पाइपलाइन लीकेज",
    "बिजली आपूर्ति",
    "सड़क पर गड्ढे",
    "नाली",
    "कचरा",
    "शिकायत",
    "वॉर्ड",
)

_DEFAULT_TTS_FALLBACK_CODES = frozenset({"model", "empty", "unavailable", "timeout", "configuration"})
_TRANSIENT_STT_CODES = frozenset({"unavailable", "timeout", "rate_limit"})

# Cached google-genai & AsyncGroq clients keyed by (event_loop_id, sha256(api_key)) so raw keys
# are never stored and aiohttp/httpx transports never cross closed event loops.
_genai_clients: dict[tuple[int, str], genai.Client] = {}
_groq_clients: dict[tuple[int, str], object] = {}
_MAX_PCM_BYTES = CONFIG.rate * 2 * 40  # 40 s @ 16 kHz mono PCM16


class VoiceError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def classify(detail: object) -> str:
    value = str(detail).lower()
    for code, markers in (
        ("quota", ("402", "quota", "credit", "balance", "insufficient", "billing")),
        ("rate_limit", ("429", "rate_limit", "rate limit", "too many", "resource_exhausted")),
        ("unauthorized", ("401", "unauthorized", "invalid api key", "invalid_subscription_key", "api_key_invalid", "unauthenticated")),
        ("forbidden", ("403", "forbidden", "permission_denied", "permission denied")),
        ("speaker", ("speaker", "voice_name", "voice not found", "persona")),
        ("model", ("404", "not_found", "not found", "invalid_model", "invalid model", "model_not_found")),
        ("configuration", ("400", "invalid_request", "invalid_argument", "invalid_config", "422")),
        ("timeout", ("408", "timeout", "deadline_exceeded", "timed out")),
    ):
        if any(marker in value for marker in markers):
            return code
    return "unavailable"


def get_genai_client(api_key: str) -> genai.Client:
    """Return a cached v1beta google-genai Client scoped to the running event loop."""
    key_clean = (api_key or "").strip()
    if not key_clean:
        raise VoiceError("unauthorized")
    try:
        loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = 0
    digest = hashlib.sha256(key_clean.encode("utf-8")).hexdigest()
    cache_key = (loop_id, digest)
    client = _genai_clients.get(cache_key)
    if client is None:
        if len(_genai_clients) > 8:
            _genai_clients.clear()
        client = genai.Client(
            api_key=key_clean,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        _genai_clients[cache_key] = client
    return client


def pcm16_to_wav(pcm: bytes, sample_rate: int = CONFIG.rate) -> bytes:
    """Wrap raw little-endian mono PCM16 bytes in a standard RIFF/WAVE header."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def resample_pcm16(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Fast pure-numpy linear resampling for little-endian mono PCM16."""
    if not pcm:
        return b""
    if len(pcm) % 2 != 0:
        raise VoiceError("codec")
    if src_rate <= 0 or dst_rate <= 0:
        raise VoiceError("codec")
    if src_rate == dst_rate:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    src_len = samples.shape[0]
    if src_len == 0:
        return b""
    dst_len = max(1, int(round(src_len * dst_rate / src_rate)))
    if src_len == 1:
        resampled = np.full(dst_len, samples[0], dtype=np.float32)
    else:
        src_x = np.arange(src_len, dtype=np.float32)
        dst_x = np.linspace(0.0, float(src_len - 1), num=dst_len, dtype=np.float32)
        resampled = np.interp(dst_x, src_x, samples).astype(np.float32)
    return np.clip(np.rint(resampled), -32768.0, 32767.0).astype("<i2").tobytes()


def _wav_bytes_to_pcm16_16k(wav_bytes: bytes) -> bytes:
    """Parse WAV bytes (mono/stereo, 16-bit PCM) into 16 kHz mono PCM16."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError, ValueError):
        raise VoiceError("codec") from None
    if sampwidth != 2 or channels < 1 or not frames:
        raise VoiceError("codec")
    if channels > 1:
        arr = np.frombuffer(frames, dtype="<i2")
        usable = (arr.size // channels) * channels
        mono = arr[:usable].reshape(-1, channels).astype(np.float32).mean(axis=1)
        frames = np.clip(np.rint(mono), -32768.0, 32767.0).astype("<i2").tobytes()
    return resample_pcm16(frames, src_rate, CONFIG.rate)


def audio_part_to_pcm16(raw_bytes: bytes, mime_type: str | None) -> bytes:
    """Normalize Gemini inline audio (WAV or raw L16 PCM) into 16 kHz mono PCM16."""
    if not raw_bytes:
        raise VoiceError("empty")
    mime = (mime_type or "").lower()
    if raw_bytes[:4] == b"RIFF" or "wav" in mime:
        pcm = _wav_bytes_to_pcm16_16k(raw_bytes)
    else:
        rate_match = _PCM_RATE_RE.search(mime)
        src_rate = int(rate_match.group(1)) if rate_match else 24000
        if len(raw_bytes) % 2 != 0:
            raise VoiceError("codec")
        pcm = resample_pcm16(raw_bytes, src_rate, CONFIG.rate)
    if not pcm:
        raise VoiceError("empty")
    if len(pcm) > _MAX_PCM_BYTES:
        raise VoiceError("turn_too_long")
    return pcm


def audio_part_to_wav_16k(raw_bytes: bytes, mime_type: str | None) -> bytes:
    """Normalize Gemini inline audio (WAV or raw L16 PCM) into 16 kHz mono WAV."""
    return pcm16_to_wav(audio_part_to_pcm16(raw_bytes, mime_type), CONFIG.rate)


def speakable(text: str) -> list[str]:
    """Keep only sanitized public speech text, bounded and split into <=3 clauses."""
    text = re.sub(
        r"(?is)<(think|analysis|reasoning|tool\w*)\b[^>]*>.*?(?:</\1>|$)|\x60{3}.*?(?:\x60{3}|$)",
        "",
        text,
    )
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+|<[^>]+>|[*#_\x60]", "", text)
    if re.search(r"^\s*[\{\[]|[{}]|\x22[^\x22]+\x22\s*:|(?im:^\s*(?:tool|analysis|reasoning)\s*:)", text):
        return []
    text = " ".join(text.split())
    if len(text) > CONFIG.max_chars:
        text = text[: CONFIG.max_chars].rsplit(" ", 1)[0]
    return [part for part in re.split(r"(?<=[.!?।])\s+", text) if part][:3]


def _resolve_audio_mime(filename: str, content_type: str) -> str:
    clean = (content_type or "").split(";")[0].strip().lower()
    if clean and clean != "application/octet-stream":
        return clean
    lower_name = (filename or "").lower()
    for ext, mime in _EXT_MIME_MAP.items():
        if lower_name.endswith(ext):
            return mime
    return "audio/wav"


def _resolve_detected_locale(transcript: str, raw_lang: str, hint_lang: str) -> str:
    hint = recognition_locale(hint_lang)
    raw_norm = recognition_locale(raw_lang)
    if raw_norm != "auto":
        return raw_norm
    if _DEVANAGARI_RE.search(transcript or ""):
        if hint in ("mr-IN", "hi-IN"):
            return hint
        if any(marker in transcript for marker in _MARATHI_MARKERS):
            return "mr-IN"
        return "hi-IN"
    return hint if hint != "auto" else "en-IN"


def _build_stt_prompt(language_code: str, keyterms: Sequence[str] | None) -> str:
    eff_lang = recognition_locale(language_code)
    terms = normalize_keyterms(keyterms)
    lang_hint = (
        f"Expected language: {_LANG_NAMES[eff_lang]}."
        if eff_lang in _LANG_NAMES
        else "Detect spoken language automatically (Marathi mr-IN, Hindi hi-IN, or Indian English en-IN)."
    )
    vocab_hint = (
        f" Domain vocabulary hints (use exact spelling only if actually spoken): {', '.join(terms[:35])}."
        if terms
        else ""
    )
    return (
        "Transcribe the citizen's spoken audio verbatim. "
        "Preserve Marathi and Hindi in Devanagari script exactly as spoken. "
        "Do NOT translate, do NOT summarize, do NOT add extra words, and do NOT invent anything. "
        "If the audio contains only silence, static, or unintelligible noise, return an empty transcript string. "
        f"{lang_hint}{vocab_hint} "
        'Return strict JSON only: {"transcript": "<verbatim text>", "language_code": "<mr-IN|hi-IN|en-IN>"}.'
    )


async def _transcribe_with_gemini(
    gemini_key: str,
    audio: bytes,
    *,
    mime_type: str,
    language_code: str,
    keyterms: Sequence[str] | None,
    model: str,
) -> tuple[str, str]:
    client = get_genai_client(gemini_key)
    prompt = _build_stt_prompt(language_code, keyterms)
    audio_part = types.Part.from_bytes(data=audio, mime_type=mime_type)
    cfg = types.GenerateContentConfig(
        temperature=0.0,
        response_mime_type="application/json",
    )
    last_err: VoiceError | None = None
    for attempt in range(2):
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=model,
                    contents=[prompt, audio_part],
                    config=cfg,
                ),
                timeout=20.0,
            )
            raw_text = str(getattr(resp, "text", None) or "").strip()
            transcript = ""
            detected = ""
            if raw_text:
                try:
                    parsed = json.loads(raw_text)
                    if isinstance(parsed, dict):
                        transcript = str(parsed.get("transcript") or "").strip()
                        detected = str(parsed.get("language_code") or "").strip()
                    else:
                        transcript = raw_text
                except ValueError:
                    transcript = raw_text.strip("` \n")
            return transcript, _resolve_detected_locale(transcript, detected, language_code)
        except TimeoutError:
            last_err = VoiceError("timeout")
            log.warning("gemini_stt_timeout attempt=%d model=%s", attempt + 1, model)
            if attempt == 0:
                await asyncio.sleep(0.15)
        except Exception as exc:
            code = classify(exc)
            last_err = VoiceError(code)
            log.warning("gemini_stt_error code=%s attempt=%d model=%s", code, attempt + 1, model)
            if attempt == 0 and code in _TRANSIENT_STT_CODES:
                await asyncio.sleep(0.15)
                continue
            break
    raise last_err or VoiceError("unavailable")


def _get_groq_client(api_key: str):
    """Return a cached AsyncGroq client scoped to the running event loop (TLS connection reuse)."""
    from groq import AsyncGroq

    try:
        loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = 0
    digest = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    cache_key = (loop_id, digest)
    client = _groq_clients.get(cache_key)
    if client is None:
        if len(_groq_clients) > 16:
            _groq_clients.clear()
        client = AsyncGroq(api_key=api_key)
        _groq_clients[cache_key] = client
    return client


def _build_whisper_prompt(language_code: str, keyterms: Sequence[str] | None) -> str:
    """Build a language-scoped Whisper vocabulary prompt (<=550 chars).

    Prevents Devanagari vocabulary from leaking into English prompts (a major
    cause of silence/noise hallucinations on Whisper models).
    """
    eff_lang = recognition_locale(language_code)
    terms = normalize_keyterms(keyterms)
    ascii_terms = [t for t in terms if t.isascii()]
    deva_terms = [t for t in terms if not t.isascii()]

    if eff_lang == "en-IN":
        pool = list(dict.fromkeys([*_EN_CIVIC_FALLBACK_TERMS, *ascii_terms]))
    elif eff_lang == "mr-IN":
        pool = list(dict.fromkeys([*_MR_CIVIC_FALLBACK_TERMS, *deva_terms, "Nanded", "CIDCO", "Vazirabad", "Shivaji Nagar"]))
    elif eff_lang == "hi-IN":
        pool = list(dict.fromkeys([*_HI_CIVIC_FALLBACK_TERMS, *deva_terms, "Nanded", "CIDCO", "Vazirabad", "Shivaji Nagar"]))
    else:
        pool = list(
            dict.fromkeys([
                *_EN_CIVIC_FALLBACK_TERMS[:10],
                *_MR_CIVIC_FALLBACK_TERMS[:8],
                "शिकायत",
                "बिजली",
                "सड़क पर गड्ढे",
                *ascii_terms[:6],
            ])
        )

    out: list[str] = []
    total = 0
    for term in pool:
        add_len = len(term) + (2 if out else 0)
        if total + add_len > 540:
            break
        out.append(term)
        total += add_len
    return ", ".join(out)


def is_silent_audio_bytes(audio: bytes, mime_type: str | None = None) -> bool:
    """Fast local speech-energy gate for WAV/PCM16 bytes (<5 ms).

    Prevents sending pure silence or low-frequency fan hum to Whisper, eliminating
    silence hallucinations and wasted API calls. Returns False for compressed
    containers (webm/ogg/mp4) that cannot be trivially inspected here.
    """
    if not audio:
        return True
    mime = (mime_type or "").lower()
    raw_pcm = b""
    sample_rate = CONFIG.rate
    if audio[:4] == b"RIFF" or "wav" in mime:
        try:
            with wave.open(io.BytesIO(audio), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                sample_rate = wf.getframerate()
                frames = wf.readframes(wf.getnframes())
            if sampwidth != 2 or channels < 1 or not frames:
                return False
            arr = np.frombuffer(frames, dtype="<i2")
            if channels > 1:
                usable = (arr.size // channels) * channels
                arr = arr[:usable].reshape(-1, channels).astype(np.float32).mean(axis=1)
            else:
                arr = arr.astype(np.float32)
        except (wave.Error, EOFError, ValueError):
            return False
    elif "pcm" in mime or "l16" in mime:
        if len(audio) % 2 != 0:
            return False
        rate_match = _PCM_RATE_RE.search(mime)
        if rate_match:
            sample_rate = int(rate_match.group(1))
        arr = np.frombuffer(audio, dtype="<i2").astype(np.float32)
    else:
        return False

    del raw_pcm
    if arr.size < max(160, int(sample_rate * 0.12)):
        return True

    peak = float(np.max(np.abs(arr)))
    if peak < 450.0:  # ~-37 dBFS peak ceiling — pure silence / mic noise floor
        return True

    # Frame-level peak energy check after DC removal so steady low-frequency hum
    # does not masquerade as speech.
    centered = arr - float(np.mean(arr))
    frame_len = max(160, int(sample_rate * 0.02))
    n_frames = centered.size // frame_len
    if n_frames <= 0:
        return float(np.sqrt(np.mean(centered * centered))) < 140.0
    framed = centered[: n_frames * frame_len].reshape(n_frames, frame_len)
    # First difference emphasizes vocal frequencies over <200 Hz fan/hum rumble
    # while upper-bounding diff_rms/frame_rms rejects broadband white static/hiss (~1.41).
    diff = np.diff(framed, axis=1)
    diff_rms = np.sqrt(np.mean(diff * diff, axis=1))
    frame_rms = np.sqrt(np.mean(framed * framed, axis=1))
    safe_rms = np.where(frame_rms > 1e-6, frame_rms, 1.0)
    diff_ratio = diff_rms / safe_rms
    active_frames = int(
        np.sum((frame_rms > 160.0) & (diff_ratio >= 0.12) & (diff_ratio <= 1.20))
    )
    return active_frames < 3


def _extract_whisper_metrics(resp: object) -> tuple[float | None, float | None]:
    """Extract normalized confidence (0..1) and max no_speech_prob from verbose_json."""
    segs = getattr(resp, "segments", None) or []
    if not segs:
        return None, None
    logprobs: list[float] = []
    no_speech_vals: list[float] = []
    for seg in segs:
        if isinstance(seg, dict):
            lp = seg.get("avg_logprob")
            nsp = seg.get("no_speech_prob")
        else:
            lp = getattr(seg, "avg_logprob", None)
            nsp = getattr(seg, "no_speech_prob", None)
        if lp is not None:
            try:
                logprobs.append(float(lp))
            except (TypeError, ValueError):
                pass
        if nsp is not None:
            try:
                no_speech_vals.append(float(nsp))
            except (TypeError, ValueError):
                pass
    confidence: float | None = None
    if logprobs:
        avg_lp = sum(logprobs) / len(logprobs)
        confidence = round(max(0.0, min(1.0, math.exp(avg_lp))), 3)
    no_speech = round(max(no_speech_vals), 3) if no_speech_vals else None
    return confidence, no_speech


async def _transcribe_with_groq_whisper_meta(
    groq_keys: Sequence[str],
    audio: bytes,
    *,
    filename: str,
    mime_type: str,
    language_code: str,
    keyterms: Sequence[str] | None,
) -> tuple[str, str, str, float | None, float | None]:
    eff_lang = recognition_locale(language_code)
    short_lang = eff_lang.split("-")[0] if eff_lang in ("mr-IN", "hi-IN", "en-IN") else None
    prompt = _build_whisper_prompt(language_code, keyterms)
    last_err: VoiceError | None = None
    for model_name in _GROQ_STT_MODELS:
        for idx, key in enumerate(groq_keys):
            clean_key = str(key or "").strip()
            if not clean_key:
                continue
            client = _get_groq_client(clean_key)
            try:
                kwargs: dict = {
                    "model": model_name,
                    "file": (filename, audio, mime_type),
                    "response_format": "verbose_json",
                    "temperature": 0.0,
                }
                if short_lang:
                    kwargs["language"] = short_lang
                if prompt:
                    kwargs["prompt"] = prompt
                resp = await asyncio.wait_for(client.audio.transcriptions.create(**kwargs), timeout=18.0)
                transcript = str(getattr(resp, "text", None) or "").strip()
                raw_lang = str(getattr(resp, "language", None) or "")
                conf, no_speech = _extract_whisper_metrics(resp)
                return (
                    transcript,
                    _resolve_detected_locale(transcript, raw_lang, language_code),
                    model_name,
                    conf,
                    no_speech,
                )
            except TimeoutError:
                last_err = VoiceError("timeout")
                log.warning("groq_whisper_timeout model=%s key_idx=%d", model_name, idx)
            except Exception as exc:
                code = classify(exc)
                last_err = VoiceError(code)
                log.warning("groq_whisper_error model=%s code=%s key_idx=%d", model_name, code, idx)
                if code == "model":
                    break
                if code not in ("rate_limit", "quota", "unauthorized", "unavailable"):
                    raise last_err
    raise last_err or VoiceError("unavailable")


async def _transcribe_with_groq_whisper(
    groq_keys: Sequence[str],
    audio: bytes,
    *,
    filename: str,
    mime_type: str,
    language_code: str,
    keyterms: Sequence[str] | None,
) -> tuple[str, str]:
    text, detected, _model, _conf, _nsp = await _transcribe_with_groq_whisper_meta(
        groq_keys,
        audio,
        filename=filename,
        mime_type=mime_type,
        language_code=language_code,
        keyterms=keyterms,
    )
    return text, detected


async def transcribe_audio_with_meta(
    gemini_key: str,
    audio: bytes,
    *,
    filename: str = "utterance.wav",
    content_type: str = "audio/wav",
    language_code: str = "auto",
    keyterms: Sequence[str] | None = None,
    groq_keys: Sequence[str] = (),
    model: str | None = None,
) -> dict[str, object]:
    """Transcribe audio with silence gating and real confidence/no-speech metadata."""
    eff_mime = _resolve_audio_mime(filename, content_type)
    eff_lang = recognition_locale(language_code)
    fallback_lang = eff_lang if eff_lang != "auto" else "en-IN"
    if is_silent_audio_bytes(audio, eff_mime):
        return {
            "transcript": "",
            "language_code": fallback_lang,
            "provider": "vad_silence",
            "model": "local_vad_gate",
            "confidence": 0.0,
            "no_speech_prob": 1.0,
        }

    eff_model = (model or CONFIG.stt_model).strip()
    gemini_err: VoiceError | None = None
    if (gemini_key or "").strip():
        try:
            text, detected = await _transcribe_with_gemini(
                gemini_key,
                audio,
                mime_type=eff_mime,
                language_code=language_code,
                keyterms=keyterms,
                model=eff_model,
            )
            return {
                "transcript": text,
                "language_code": detected,
                "provider": "gemini",
                "model": eff_model,
                "confidence": None,
                "no_speech_prob": None,
            }
        except VoiceError as exc:
            gemini_err = exc
            if not groq_keys:
                raise
    if groq_keys:
        text, detected, used_model, conf, nsp = await _transcribe_with_groq_whisper_meta(
            groq_keys,
            audio,
            filename=filename,
            mime_type=eff_mime,
            language_code=language_code,
            keyterms=keyterms,
        )
        return {
            "transcript": text,
            "language_code": detected,
            "provider": "groq_whisper",
            "model": used_model,
            "confidence": conf,
            "no_speech_prob": nsp,
        }
    raise gemini_err or VoiceError("disabled")


async def transcribe_audio_bytes(
    gemini_key: str,
    audio: bytes,
    *,
    filename: str = "utterance.wav",
    content_type: str = "audio/wav",
    language_code: str = "auto",
    keyterms: Sequence[str] | None = None,
    groq_keys: Sequence[str] = (),
    model: str | None = None,
) -> tuple[str, str, str]:
    """Transcribe audio with Gemini STT, falling back to Groq Whisper if available.

    Returns ``(transcript, bcp47_lang, provider_used)``.
    """
    meta = await transcribe_audio_with_meta(
        gemini_key,
        audio,
        filename=filename,
        content_type=content_type,
        language_code=language_code,
        keyterms=keyterms,
        groq_keys=groq_keys,
        model=model,
    )
    return (
        str(meta["transcript"]),
        str(meta["language_code"]),
        str(meta["provider"]),
    )


def _extract_inline_audio(response: object) -> tuple[bytes, str | None]:
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            data = getattr(inline, "data", None) if inline is not None else None
            if data:
                return bytes(data), getattr(inline, "mime_type", None)
    return b"", None


async def _synthesize_once(
    gemini_key: str,
    *,
    language: str,
    voice: str,
    text: str,
    model: str,
) -> bytes:
    client = get_genai_client(gemini_key)
    lang_tag = locale(language, "en-IN")
    cfg = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
            ),
            language_code=lang_tag,
        ),
    )
    try:
        resp = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model,
                contents=text,
                config=cfg,
            ),
            timeout=25.0,
        )
    except TimeoutError:
        raise VoiceError("timeout") from None
    except Exception as exc:
        raise VoiceError(classify(exc)) from None
    raw_audio, mime_type = _extract_inline_audio(resp)
    if not raw_audio:
        raise VoiceError("empty")
    return audio_part_to_wav_16k(raw_audio, mime_type)


async def synthesize_wav(
    gemini_key: str,
    language: str,
    voice: str,
    clauses: Sequence[str],
    *,
    model: str | None = None,
    fallback_model: str | None = None,
) -> bytes:
    """Synthesize clauses via Gemini TTS into 16 kHz mono WAV with one model fallback."""
    joined = " ".join(part.strip() for part in clauses if part and part.strip()).strip()
    if not joined:
        raise VoiceError("empty")
    primary_model = (model or CONFIG.tts_model).strip()
    alt_model = (fallback_model or CONFIG.tts_fallback_model).strip()
    models = [primary_model]
    if alt_model and alt_model != primary_model:
        models.append(alt_model)
    last_err: VoiceError | None = None
    for idx, eff_model in enumerate(models):
        try:
            return await _synthesize_once(
                gemini_key,
                language=language,
                voice=voice,
                text=joined,
                model=eff_model,
            )
        except VoiceError as exc:
            last_err = exc
            log.warning(
                "gemini_tts_error code=%s model=%s lang=%s voice=%s attempt=%d",
                exc.code,
                eff_model,
                language,
                voice,
                idx + 1,
            )
            if idx + 1 >= len(models) or exc.code not in _DEFAULT_TTS_FALLBACK_CODES:
                raise
    raise last_err or VoiceError("unavailable")


async def stream_tts_pcm(
    gemini_key: str,
    language: str,
    voice: str,
    clauses: Sequence[str],
    *,
    model: str | None = None,
    fallback_model: str | None = None,
) -> AsyncIterator[bytes]:
    """Yield 16 kHz mono PCM16 blocks (<=8192 B), prefetching the next clause concurrently."""
    clean_clauses = [part.strip() for part in clauses if part and part.strip()]
    if not clean_clauses:
        raise VoiceError("empty")

    def _launch(clause: str) -> asyncio.Task[bytes]:
        return asyncio.create_task(
            synthesize_wav(
                gemini_key,
                language,
                voice,
                [clause],
                model=model,
                fallback_model=fallback_model,
            )
        )

    pending: asyncio.Task[bytes] | None = _launch(clean_clauses[0])
    total = 0
    try:
        for idx in range(len(clean_clauses)):
            current_task = pending
            pending = _launch(clean_clauses[idx + 1]) if idx + 1 < len(clean_clauses) else None
            assert current_task is not None
            wav_bytes = await current_task
            pcm = _wav_bytes_to_pcm16_16k(wav_bytes)
            total += len(pcm)
            if total > _MAX_PCM_BYTES:
                raise VoiceError("turn_too_long")
            for offset in range(0, len(pcm), 8192):
                yield pcm[offset : offset + 8192]
    finally:
        if pending is not None and not pending.done():
            pending.cancel()
            try:
                await pending
            except (asyncio.CancelledError, Exception):
                pass
