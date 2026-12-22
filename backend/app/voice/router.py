"""Voice REST, WebSocket duplex, and Pipecat SmallWebRTC router (Gemini Live/STT/TTS)."""

from __future__ import annotations

import asyncio
import json
import logging
from time import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.rbac import get_current_user
from app.core.security import decode_token
from app.db.models import ChatSession, User

from .config import CONFIG, VOICES, clamp_silence_ms, locale, recognition_locale
from .correction import assess_transcript_quality, correct_transcript_guarded
from .provider import VoiceError, speakable, synthesize_wav, transcribe_audio_bytes
from .session import Session
from .usage import claim, get_budget
from .vocabulary import load_civic_keyterms
from .webrtc_router import router as webrtc_router

router = APIRouter()
router.include_router(webrtc_router)

_MAX_AUDIO_UPLOAD_BYTES = 8 * 1024 * 1024
_ALLOWED_AUDIO_TYPES = frozenset({
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/webm",
    "audio/mp4",
    "audio/m4a",
    "audio/ogg",
    "audio/mpeg",
    "audio/aac",
    "application/octet-stream",
})
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_STT_MAX_CONCURRENT = 16
_TTS_MAX_CONCURRENT = 16
_stt_sems: dict[int, asyncio.Semaphore] = {}
_tts_sems: dict[int, asyncio.Semaphore] = {}


def _loop_sem(store: dict[int, asyncio.Semaphore], limit: int) -> asyncio.Semaphore:
    key = id(asyncio.get_running_loop())
    sem = store.get(key)
    if sem is None:
        if len(store) > 8:
            store.clear()
        sem = asyncio.Semaphore(limit)
        store[key] = sem
    return sem


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4096)
    language_code: str = Field(default="en-IN", max_length=16)


def _clean_key(raw: str | None) -> str:
    val = str(raw or "").strip()
    return "" if val in ("", "your_api_key_here") else val


def _gemini_api_key() -> str:
    return _clean_key(get_settings().gemini_api_key)


def _groq_api_keys() -> tuple[str, ...]:
    s = get_settings()
    candidates = (
        s.groq_api_key,
        s.groq_api_key_extra,
        s.groq_api_key_extra2,
        s.groq_api_key_fallback,
        s.groq_api_key_intake,
        s.groq_api_key_synth,
        s.groq_api_key_pillars,
        s.groq_api_key_arena,
    )
    out: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        cleaned = _clean_key(raw)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return tuple(out)


def gemini_voice_configured() -> bool:
    return bool(CONFIG.enabled and _gemini_api_key())


def voice_configured() -> bool:
    return bool(CONFIG.enabled and (_gemini_api_key() or _groq_api_keys()))


def _parse_bool_header(raw: str | None, default: bool = True) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _parse_pause_ms(raw: object) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return clamp_silence_ms(int(str(raw).strip()), CONFIG.silence_ms)
    except (TypeError, ValueError):
        return None


def authorize(header: str, chat: str):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise VoiceError("unauthorized")
    with get_session_factory()() as db:
        user = get_current_user(HTTPAuthorizationCredentials(scheme=scheme, credentials=token), db)
        existing = db.get(ChatSession, chat)
        if existing and existing.user_id != user.user_id:
            raise VoiceError("forbidden")
        return user.user_id, float(decode_token(token)["exp"])


def _voice_http_error(exc: VoiceError) -> HTTPException:
    status = {
        "disabled": 503,
        "unauthorized": 401,
        "forbidden": 403,
        "rate_limit": 429,
        "quota": 402,
        "timeout": 504,
        "turn_too_long": 413,
        "unsafe_text": 400,
        "configuration": 400,
    }.get(exc.code, 503)
    return HTTPException(status_code=status, detail=exc.code)


@router.get("/api/voice/status")
async def voice_status():
    """Return non-secret readiness metadata for Pipecat + Gemini Live/STT/TTS + SmallWebRTC."""
    s = get_settings()
    gemini_ready = gemini_voice_configured()
    groq_fallback = bool(_groq_api_keys())
    return {
        "enabled": CONFIG.enabled,
        "ready": gemini_ready or groq_fallback,
        "gemini_ready": gemini_ready,
        "stt_fallback_available": groq_fallback,
        "framework": CONFIG.framework,
        "provider": CONFIG.provider,
        "live_model": s.gemini_live_model,
        "live_fallback_model": s.gemini_live_fallback_model,
        "tts_model": s.gemini_tts_model,
        "tts_fallback_model": s.gemini_tts_fallback_model,
        "stt_model": s.gemini_stt_model,
        "voice_name": s.gemini_voice_name,
        "voices": VOICES,
        "vad": "silero",
        "webrtc": True,
        "ice_servers": list(CONFIG.ice_servers(s.webrtc_ice_servers)),
        "sample_rate": CONFIG.rate,
        "max_session_s": CONFIG.max_session_s,
    }


@router.post("/api/voice/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language_code: str = Form(default="auto"),
    mode: str = Form(default="transcribe"),
    current_user: User = Depends(get_current_user),
):
    """Verbatim multilingual STT using Gemini (with optional Groq Whisper fallback)."""
    del mode  # Kept for request-shape compatibility with existing clients.
    gemini_key = _gemini_api_key()
    groq_keys = _groq_api_keys()
    if not CONFIG.enabled or (not gemini_key and not groq_keys):
        raise HTTPException(status_code=503, detail="Voice transcription is not configured.")
    if CONFIG.pilot_users and current_user.user_id not in CONFIG.pilot_users:
        raise HTTPException(status_code=503, detail="Voice pilot is disabled for this account.")
    content_type = (file.content_type or "audio/wav").split(";")[0].strip().lower()
    if content_type not in _ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported audio content type.")
    sem = _loop_sem(_stt_sems, _STT_MAX_CONCURRENT)
    try:
        await asyncio.wait_for(sem.acquire(), timeout=1.0)
    except TimeoutError:
        raise HTTPException(status_code=429, detail="busy", headers={"Retry-After": "1"}) from None
    s = get_settings()
    try:
        audio = await file.read(_MAX_AUDIO_UPLOAD_BYTES + 1)
        if not audio:
            raise HTTPException(status_code=400, detail="Empty audio upload.")
        if len(audio) > _MAX_AUDIO_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Audio exceeds 8 MB limit.")
        usage = get_budget(current_user.user_id)
        usage.reserve(pcm=min(len(audio), 32000 * 35))
        keyterms = await run_in_threadpool(load_civic_keyterms)
        transcript, detected_bcp47, provider_used = await transcribe_audio_bytes(
            gemini_key,
            audio,
            filename=(file.filename or "utterance.wav")[:80],
            content_type=content_type,
            language_code=language_code,
            keyterms=keyterms,
            groq_keys=groq_keys,
            model=s.gemini_stt_model,
        )
    except VoiceError as exc:
        raise _voice_http_error(exc) from None
    finally:
        sem.release()
    model_used = s.gemini_stt_model if provider_used == "gemini" else "whisper-large-v3-turbo"
    short_lang = detected_bcp47.split("-")[0].lower() if detected_bcp47 else "en"
    if short_lang not in ("mr", "hi", "en"):
        short_lang = "en"
    quality = assess_transcript_quality(transcript)
    if quality["hallucination_filtered"]:
        return {
            "transcript": "",
            "verbatim_transcript": transcript,
            "corrected_transcript": "",
            "correction_applied": False,
            "needs_clarification": False,
            "clarification_reason": quality["reason"],
            "hallucination_filtered": True,
            "language_code": detected_bcp47,
            "language": short_lang,
            "model": model_used,
            "provider": provider_used,
        }
    correction = correct_transcript_guarded(transcript, language=short_lang)
    return {
        "transcript": correction["corrected"],
        "verbatim_transcript": correction["verbatim"],
        "corrected_transcript": correction["corrected"],
        "correction_applied": correction["changed"],
        "needs_clarification": quality["needs_clarification"],
        "clarification_reason": quality["reason"],
        "hallucination_filtered": False,
        "language_code": detected_bcp47,
        "language": short_lang,
        "model": model_used,
        "provider": provider_used,
    }


@router.post("/api/voice/speak")
async def speak_text(
    body: SpeakRequest,
    current_user: User = Depends(get_current_user),
):
    """Gemini TTS endpoint returning 16 kHz mono WAV."""
    gemini_key = _gemini_api_key()
    if not CONFIG.enabled or not gemini_key:
        raise HTTPException(status_code=503, detail="Gemini TTS is not configured.")
    if CONFIG.pilot_users and current_user.user_id not in CONFIG.pilot_users:
        raise HTTPException(status_code=503, detail="Voice pilot is disabled for this account.")
    clauses = speakable(body.text)
    if not clauses:
        raise HTTPException(status_code=400, detail="Text is not speakable.")
    tag = locale(body.language_code, "en-IN")
    size = sum(map(len, clauses))
    sem = _loop_sem(_tts_sems, _TTS_MAX_CONCURRENT)
    try:
        await asyncio.wait_for(sem.acquire(), timeout=1.0)
    except TimeoutError:
        raise HTTPException(status_code=429, detail="busy", headers={"Retry-After": "1"}) from None
    s = get_settings()
    try:
        usage = get_budget(current_user.user_id)
        usage.reserve(chars=size)
        last_err: VoiceError | None = None
        for voice in VOICES[tag]:
            try:
                wav = await synthesize_wav(
                    gemini_key,
                    tag,
                    voice,
                    clauses,
                    model=s.gemini_tts_model,
                    fallback_model=s.gemini_tts_fallback_model,
                )
                return Response(
                    content=wav,
                    media_type="audio/wav",
                    headers={
                        "Cache-Control": "no-store",
                        "X-Voice-Provider": CONFIG.provider,
                        "X-Voice-Framework": CONFIG.framework,
                        "X-Voice-Model": s.gemini_tts_model,
                        "X-Voice-Voice": voice,
                        "X-Voice-Language": tag,
                    },
                )
            except VoiceError as exc:
                logging.getLogger("voice2fix.voice").warning(
                    "tts_rest_error code=%s lang=%s voice=%s",
                    exc.code,
                    tag,
                    voice,
                )
                last_err = exc
                if exc.code not in ("speaker", "empty"):
                    raise
        raise last_err or VoiceError("speaker")
    except VoiceError as exc:
        raise _voice_http_error(exc) from None
    finally:
        sem.release()


@router.websocket("/api/voice/live")
async def voice(client: WebSocket):
    host = (client.url.hostname or "").lower()
    if client.url.scheme != "wss" and not (client.url.scheme == "ws" and host in _LOOPBACK_HOSTS):
        await client.close(code=1008)
        return
    await client.accept()
    usage = None
    error = None
    try:
        gemini_key = _gemini_api_key()
        if not CONFIG.enabled or not gemini_key:
            raise VoiceError("disabled")
        auth_header = client.headers.get("authorization", "")
        chat = client.headers.get("x-chat-session", "")
        raw_speech_lang = client.headers.get("x-speech-language", "auto")
        pause_ms = _parse_pause_ms(client.headers.get("x-pause-ms"))
        allow_interruptions = _parse_bool_header(
            client.headers.get("x-allow-interruptions"),
            default=True,
        )
        voice_mode = client.headers.get("x-voice-mode", "")
        # Browser WebSockets cannot set Authorization headers; support first-frame JSON auth
        # without ever placing JWTs in URL query strings.
        if not auth_header:
            try:
                raw_init = await asyncio.wait_for(client.receive_text(), 1.5)
                init = json.loads(raw_init) if len(raw_init) <= 4096 else {}
            except (TimeoutError, ValueError):
                raise VoiceError("unauthorized") from None
            if not isinstance(init, dict) or init.get("type") != "auth":
                raise VoiceError("unauthorized")
            token = str(init.get("token") or "").strip()
            auth_header = f"Bearer {token}" if token else ""
            chat = str(init.get("chat") or chat)
            raw_speech_lang = str(init.get("speech_language") or raw_speech_lang)
            if "pause_ms" in init:
                pause_ms = _parse_pause_ms(init.get("pause_ms"))
            if "allow_interruptions" in init:
                allow_interruptions = bool(init.get("allow_interruptions"))
            voice_mode = str(init.get("mode") or voice_mode)
        if not 0 < len(chat) <= 64:
            raise VoiceError("protocol")
        user, expiry = await run_in_threadpool(authorize, auth_header, chat)
        if CONFIG.pilot_users and user not in CONFIG.pilot_users:
            raise VoiceError("disabled")
        for attempt in range(5):
            try:
                usage = claim(user)
                break
            except VoiceError as exc:
                if exc.code != "busy" or attempt == 4:
                    raise
                await asyncio.sleep(0.15)
        speech_lang = recognition_locale(raw_speech_lang)
        keyterms = await run_in_threadpool(load_civic_keyterms)
        async with asyncio.timeout(min(CONFIG.max_session_s, expiry - time())):
            session = Session(
                client,
                gemini_key,
                usage,
                speech_lang=speech_lang,
                keyterms=keyterms,
                allow_interruptions=allow_interruptions,
                silence_ms=pause_ms,
            )
            if voice_mode == "playback":
                await session.playback_only()
            else:
                await session.run()
    except WebSocketDisconnect:
        return
    except HTTPException:
        error = "unauthorized"
    except VoiceError as exc:
        error = exc.code
    except TimeoutError:
        error = "expired"
    except Exception:
        error = "unavailable"
    finally:
        if usage:
            usage.active = False
    try:
        if error:
            logging.getLogger("voice2fix.voice").warning("voice_closed=%s", error)
            await client.send_json({"type": "error", "code": error})
        await client.close()
    except (RuntimeError, WebSocketDisconnect, OSError):
        pass
