"""Exotel Voicebot Applet (AgentStream) bidirectional WebSocket handler.

Implements Exotel's documented JSON-over-WebSocket protocol:
  Incoming: connected · start · media (base64 PCM16 s16le mono) · dtmf · mark · stop
  Outgoing: media (real MR/HI/EN neural PCM16 chunks via edge-tts + PyAV) · clear (barge-in) · mark

Includes:
  - Token auth on either handshake URL OR `start.custom_parameters.token` (closes 4401 if bad/missing).
  - Both flat and nested `msg["start"]` metadata parsing (`from`, `call_sid`, `media_format`).
  - Pre-roll buffer (~576 ms) + onset debounce (prevents 32 ms clicks/echo from cutting off TTS).
  - Whisper hallucination suppression (stops burning LLM quota on "Thank you for watching." noise).
  - Non-blocking turn processing so Exotel heartbeats and `stop` events stay responsive.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
import time
import wave
from collections import deque
from typing import Any

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from app.calling.agent import handle_calling_turn, parse_language_choice, split_language_choice_and_text
from app.calling.audio import FRAME_SAMPLES, CallAudioProcessor
from app.calling.config import mask_phone, verify_exotel_token
from app.calling.formatter import (
    format_language_menu,
    format_language_selected,
    format_missing_caller_id,
    format_progress_prompt,
    format_voice_retry_prompt,
    is_static_cacheable_prompt,
    language_menu_segments,
    safe_spoken_text,
)
from app.calling.service import record_call_session
from app.calling.tts import calling_tts_available, iter_pcm16_chunks
from app.whatsapp.agent import _open_drafts_for_user, _set_pending_action, resolve_or_create_whatsapp_user
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.llm import refresh_call_routes
from app.voice.stt.groq import GroqWhisperSTT
from app.voice.stt.lexicon import _UNEXPECTED_SCRIPT_RE
from app.voice.stt.preprocess import SAMPLE_RATE, SileroVADSession, resample_to_16k

logger = logging.getLogger("voice2fix.calling.stream")

_FRAME_BYTES_16K = FRAME_SAMPLES * 2  # 32 ms @ 16 kHz
_PRE_ROLL_BYTES_16K = int(0.576 * SAMPLE_RATE) * 2
_MIN_FINAL_BYTES_16K = int(0.45 * SAMPLE_RATE) * 2  # ignore sub-450 ms blips
_MAX_TURN_BYTES_16K = 25 * SAMPLE_RATE * 2
_PAUSE_FRAMES = 32  # ~1.02 s silence
_IDLE_ONSET_FRAMES = 3  # ~96 ms continuous voice to start listening
_BARGE_IN_ONSET_FRAMES = 14  # ~448 ms sustained strong voice to interrupt bot TTS
_IDLE_PROB_THRESHOLD = 0.45
_SPEECH_HOLD_THRESHOLD = 0.35
_BARGE_IN_PROB_THRESHOLD = 0.78
_ECHO_GUARD_S = 0.096  # reference cancellation handles longer echoes
_DTMF_DEBOUNCE_S = 0.50
_LANG_SELECT_DUPLICATE_DEBOUNCE_S = 0.65
_STT_TIMEOUT_S = 16.0
_PROGRESS_AFTER_S = 4.0
_SELECT_LANG_TIMEOUT_S = 3.0
_STOP_FINALIZE_TIMEOUT_S = 12.0

# Known Whisper silence/background-noise hallucinations (never actionable civic complaints).
_ALWAYS_HALLUCINATION_RE = re.compile(
    r"^(?:thank(?:s|\s+you)\s+for\s+watching|please\s+subscribe|subscribe\s+to\s+my\s+channel|"
    r"subtitles?\s+by\b.*|amara\.org|transcribed\s+by\b.*)[.!?,\s]*$",
    re.IGNORECASE,
)
_LOW_CONF_NOISE_RE = re.compile(
    r"^(?:thank\s+you(?:\s+very\s+much|\s+so\s+much)?|thanks|you|okay|ok|hmm+|uh+|um+|bye|goodbye|"
    r"music|applause|laughter|silence)[.!?,\s]*$",
    re.IGNORECASE,
)


def _is_hallucination(
    text: str,
    *,
    confidence: float | None = None,
    speech_ratio: float | None = None,
    vad_has_speech: bool | None = None,
) -> bool:
    clean = (text or "").strip()
    if clean in {"1", "2", "3"}:
        return False
    if len(clean) < 2 or not re.search(r"[\w\u0900-\u097F]", clean):
        return True
    if _ALWAYS_HALLUCINATION_RE.match(clean):
        return True
    # Drop foreign-script Whisper hallucinations (Cyrillic, Arabic, CJK, Thai, etc.).
    if _UNEXPECTED_SCRIPT_RE.search(clean):
        return True
    if vad_has_speech is False:
        return True
    if _LOW_CONF_NOISE_RE.match(clean):
        # Citizens rarely call a grievance helpline solely to repeat "thank you" with low VAD/conf.
        if (confidence is None or confidence < 0.78) or (speech_ratio is not None and speech_ratio < 0.45):
            return True
    return False


def _pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _parse_int(val: Any, default: int) -> int:
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return default


def _run_turn_sync(
    *,
    caller_phone: str,
    text: str,
    call_sid: str,
    dtmf_digit: str | None = None,
    language_hint: str | None = None,
    locked_language: str | None = None,
) -> dict[str, Any]:
    """Run one blocking DB+LLM calling turn safely off the asyncio event loop."""
    with session_scope() as db:
        return handle_calling_turn(
            db,
            caller_phone=caller_phone,
            text=text,
            call_sid=call_sid,
            dtmf_digit=dtmf_digit,
            language_hint=language_hint,
            locked_language=locked_language,
            persist_session=False,
        )


def _select_language_sync(*, caller_phone: str, lang: str) -> tuple[str | None, bool]:
    """Persist caller's chosen call language and check whether an open draft exists."""
    with session_scope() as db:
        user, _reg = resolve_or_create_whatsapp_user(db, chat_id=caller_phone)
        if user.preferred_language != lang:
            user.preferred_language = lang
            db.commit()
        has_draft = bool(_open_drafts_for_user(db, user.user_id))
        return user.full_name, has_draft


def _run_record_sync(doc: dict[str, Any]) -> None:
    record_call_session(doc)


def _clear_draft_pending_sync(*, caller_phone: str) -> None:
    """Clear stale draft pending action when caller switches language mid-draft."""
    with session_scope() as db:
        user, _reg = resolve_or_create_whatsapp_user(db, chat_id=caller_phone)
        for d in _open_drafts_for_user(db, user.user_id):
            if (d.payload_json or {}).get("whatsapp_pending_action"):
                _set_pending_action(db, d, None)


def _normalize_custom_params(custom: Any) -> dict[str, Any]:
    """Normalize Exotel custom_parameters keys case- and separator-insensitively."""
    if not isinstance(custom, dict):
        return {}
    return {
        str(k).strip().lower().replace("_", "-"): v
        for k, v in custom.items()
        if str(k).strip()
    }


async def handle_exotel_stream(websocket: WebSocket) -> None:
    """Handle one Exotel Voicebot Applet WebSocket connection end-to-end."""
    handshake_token = (
        websocket.query_params.get("token")
        or websocket.headers.get("x-webhook-token")
        or websocket.headers.get("authorization")
    )
    token_required = bool((get_settings().exotel_webhook_token or "").strip())
    authenticated = not token_required
    if handshake_token is not None and str(handshake_token).strip():
        if not verify_exotel_token(handshake_token):
            logger.warning("Exotel stream rejected: invalid handshake token.")
            await websocket.close(code=4401)
            return
        authenticated = True

    await websocket.accept()
    stream_sid = ""
    call_sid = ""
    caller_phone = ""
    media_rate = 8000
    selected_language: str | None = None
    awaiting_language = True
    just_submitted_at = 0.0
    vad = await asyncio.to_thread(SileroVADSession, sample_rate=SAMPLE_RATE)
    audio = CallAudioProcessor(vad)
    pending_16k = bytearray()
    pre_roll: deque[bytes] = deque()
    pre_roll_bytes = 0
    utterance_16k = bytearray()
    in_speech = False
    onset_streak = 0
    voiced_frames = 0
    quiet_frames = 0
    send_lock = asyncio.Lock()
    tts_task: asyncio.Task[None] | None = None
    tts_owner: asyncio.Task[None] | None = None
    tts_active = False
    echo_guard_until = 0.0
    pending_turns: asyncio.Queue[bytes | str] = asyncio.Queue(maxsize=12)
    stopping = False
    started = False
    last_retry_at = float("-inf")
    last_media_sequence: int | None = None
    last_dtmf_sequence: int | None = None
    out_sequence = 0
    last_dtmf_digit = ""
    last_dtmf_at = 0.0
    last_lang_selected_at = 0.0
    bg_tasks: set[asyncio.Task[Any]] = set()
    record_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=128)
    max_turn_bytes = min(_MAX_TURN_BYTES_16K, int(get_settings().voice_max_turn_seconds) * SAMPLE_RATE * 2)

    async def _record_worker() -> None:
        while True:
            doc = await record_queue.get()
            try:
                if doc is None:
                    return
                await asyncio.to_thread(_run_record_sync, doc)
            except Exception as exc:
                logger.debug("Async call session record skipped (%s)", type(exc).__name__)
            finally:
                record_queue.task_done()

    record_worker_task = asyncio.create_task(_record_worker())

    def enqueue_record(doc: dict[str, Any]) -> None:
        try:
            record_queue.put_nowait(doc)
        except asyncio.QueueFull:
            logger.debug("Call session record queue full; dropping intermediate snapshot.")

    async def flush_records(*, timeout_s: float = 2.0) -> None:
        if record_worker_task.done():
            return
        try:
            record_queue.put_nowait(None)
        except asyncio.QueueFull:
            # Drain oldest snapshot so the shutdown sentinel always enters the queue.
            try:
                record_queue.get_nowait()
                record_queue.task_done()
                record_queue.put_nowait(None)
            except Exception:
                return
        try:
            await asyncio.wait_for(record_worker_task, timeout=timeout_s)
        except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
            record_worker_task.cancel()

    async def emit(event_payload: dict[str, Any]) -> None:
        nonlocal out_sequence
        payload = event_payload
        if event_payload.get("event") in {"media", "mark"} and "sequence_number" not in event_payload:
            out_sequence += 1
            payload = {**event_payload, "sequence_number": str(out_sequence)}
        async with send_lock:
            try:
                await websocket.send_text(json.dumps(payload))
            except Exception:
                pass

    def _is_playback_live() -> bool:
        return tts_active or (tts_task is not None and not tts_task.done())

    def _spawn_bg(coro: Any) -> None:
        task = asyncio.create_task(coro)
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)

    async def _refresh_routes() -> None:
        try:
            await asyncio.to_thread(refresh_call_routes)
        except Exception as exc:
            logger.debug("Using local provider health (%s)", type(exc).__name__)

    async def _safe_clear_draft_pending() -> None:
        try:
            await asyncio.to_thread(_clear_draft_pending_sync, caller_phone=caller_phone)
        except Exception as exc:
            logger.debug("Clear draft pending skipped (%s)", type(exc).__name__)

    async def stop_playback(*, clear_remote: bool = False) -> None:
        nonlocal tts_task, tts_owner, tts_active, echo_guard_until
        should_clear = clear_remote and bool(stream_sid)
        active_task = tts_task
        tts_task = None
        if active_task is not None and not active_task.done():
            active_task.cancel()
        if should_clear:
            # Send Exotel clear frame immediately so buffered remote audio cuts off in <1 ms.
            await emit({"event": "clear", "stream_sid": stream_sid})
        if active_task is not None and not active_task.done():
            try:
                await active_task
            except (asyncio.CancelledError, Exception):
                pass
        # Never clobber a newer TTS task that started while we awaited cancellation.
        if tts_task is None and (tts_active or tts_owner is active_task):
            tts_active = False
            tts_owner = None
            echo_guard_until = max(echo_guard_until, time.monotonic() + _ECHO_GUARD_S)

    async def run_backend_turn(**kwargs: Any) -> dict[str, Any]:
        # Cancelling to_thread cannot cancel the underlying DB transaction. Never start
        # another command against the same draft while the previous one is committing.
        work = asyncio.create_task(asyncio.to_thread(_run_turn_sync, **kwargs))
        try:
            done, _ = await asyncio.wait({work}, timeout=_PROGRESS_AFTER_S)
            if not done and not stopping and not in_speech and pending_turns.empty():
                lang = selected_language or "en"
                await speak_reply(format_progress_prompt(lang), language=lang, mark_name="progress")
            return await work
        finally:
            if not work.done():
                work.cancel()

    async def speak_reply(
        text: str,
        *,
        language: str,
        mark_name: str,
        segments: list[tuple[str, str]] | None = None,
        cache_l2: bool | None = None,
        force: bool = False,
    ) -> None:
        nonlocal tts_task, tts_owner, tts_active, echo_guard_until, last_retry_at
        if stopping or (not force and (in_speech or not pending_turns.empty())):
            return
        await stop_playback(clear_remote=False)
        spoken_text = text if segments else safe_spoken_text(text, language, fallback=format_voice_retry_prompt(language))
        if spoken_text == format_voice_retry_prompt(language):
            now = time.monotonic()
            if now - last_retry_at < 6.0:
                return
            last_retry_at = now
        else:
            last_retry_at = float("-inf")
        use_l2 = (
            bool(cache_l2)
            if cache_l2 is not None
            else (not segments and is_static_cacheable_prompt(spoken_text))
        )

        async def _stream_audio() -> None:
            nonlocal tts_active, tts_owner, echo_guard_until
            chunks_sent = 0
            bytes_sent = 0
            try:
                if tts_task is not my_tts_task:
                    return
                if calling_tts_available() and stream_sid and (segments or spoken_text.strip()):
                    tts_owner = my_tts_task
                    # Keep listening while Redis or the speech provider prepares audio.
                    logger.info(
                        "Exotel TTS starting call_sid=%s lang=%s mark=%s chars=%d cache_l2=%s",
                        call_sid,
                        language,
                        mark_name,
                        len(spoken_text.strip()),
                        use_l2,
                    )
                    async for chunk in iter_pcm16_chunks(
                        spoken_text,
                        language=language,
                        sample_rate=media_rate,
                        chunk_ms=100,
                        segments=segments,
                        cache_l2=use_l2,
                    ):
                        if tts_task is not my_tts_task:
                            return
                        if not chunks_sent:
                            if stopping or (not force and (in_speech or not pending_turns.empty())):
                                return
                            tts_active = True
                            echo_guard_until = time.monotonic() + _ECHO_GUARD_S
                            playback_start = time.monotonic()
                        await emit(
                            {
                                "event": "media",
                                "stream_sid": stream_sid,
                                "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                            }
                        )
                        audio.playback.remember(chunk, media_rate, time.monotonic())
                        chunks_sent += 1
                        bytes_sent += len(chunk)
                        # Limit remote buffering so a spoken or keypad interruption
                        # does not leave seconds of old audio queued at Exotel.
                        playback_end = playback_start + bytes_sent / (2 * media_rate)
                        await asyncio.sleep(max(0, playback_end - time.monotonic() - 0.12))
                    if chunks_sent == 0:
                        logger.warning("Exotel TTS empty call_sid=%s lang=%s mark=%s", call_sid, language, mark_name)
                    else:
                        logger.info(
                            "Exotel TTS sent call_sid=%s lang=%s chunks=%d bytes=%d rate=%d",
                            call_sid,
                            language,
                            chunks_sent,
                            bytes_sent,
                            media_rate,
                        )
                if stream_sid and tts_task is my_tts_task:
                    await emit(
                        {
                            "event": "mark",
                            "stream_sid": stream_sid,
                            "mark": {"name": f"{mark_name}:{'audio' if chunks_sent else 'text'}"},
                        }
                    )
            except asyncio.CancelledError:
                logger.info(
                    "Exotel TTS stopped call_sid=%s mark=%s chunks_sent=%d",
                    call_sid,
                    mark_name,
                    chunks_sent,
                )
                raise
            except Exception as exc:
                logger.warning(
                    "Exotel TTS stream issue call_sid=%s mark=%s err=%s",
                    call_sid,
                    mark_name,
                    type(exc).__name__,
                )
            finally:
                if tts_task is my_tts_task or tts_owner is my_tts_task:
                    tts_active = False
                    tts_owner = None
                    if chunks_sent:
                        echo_guard_until = time.monotonic() + _ECHO_GUARD_S

        my_tts_task = asyncio.create_task(_stream_audio())
        tts_task = my_tts_task

    def reset_utterance() -> None:
        nonlocal in_speech, onset_streak, voiced_frames, quiet_frames, pre_roll_bytes
        utterance_16k.clear()
        pre_roll.clear()
        pre_roll_bytes = 0
        in_speech = False
        onset_streak = 0
        voiced_frames = 0
        quiet_frames = 0
        vad.reset()

    async def apply_language_choice(lang_code: str) -> None:
        nonlocal selected_language, awaiting_language, last_lang_selected_at
        selected_language = lang_code
        awaiting_language = False
        last_lang_selected_at = time.monotonic()
        enqueue_record(
            {
                "call_sid": call_sid,
                "stream_sid": stream_sid,
                "language": lang_code,
                "stage": "active",
                "provider": "exotel",
            }
        )
        has_draft = False
        try:
            _, has_draft = await asyncio.wait_for(
                asyncio.to_thread(_select_language_sync, caller_phone=caller_phone, lang=lang_code),
                timeout=_SELECT_LANG_TIMEOUT_S,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Exotel select_language fallback call_sid=%s err=%s", call_sid, type(exc).__name__)
        confirm_msg = format_language_selected(lang_code, has_open_draft=has_draft)
        await speak_reply(
            confirm_msg,
            language=lang_code,
            mark_name=f"lang:{lang_code}",
            cache_l2=is_static_cacheable_prompt(confirm_msg),
            force=True,
        )

    async def run_dtmf_command(digit: str) -> None:
        nonlocal awaiting_language, selected_language, just_submitted_at
        try:
            if digit in {"9", "*"}:
                awaiting_language = True
                selected_language = None
                await _safe_clear_draft_pending()
                enqueue_record(
                    {
                        "call_sid": call_sid,
                        "stream_sid": stream_sid,
                        "language": None,
                        "stage": "select_language",
                        "provider": "exotel",
                    }
                )
                await speak_reply(
                    format_language_menu(),
                    language="en",
                    mark_name="lang_menu",
                    segments=language_menu_segments(),
                    cache_l2=True,
                    force=True,
                )
                return
            if awaiting_language:
                picked = parse_language_choice(None, dtmf_digit=digit)
                if picked:
                    await apply_language_choice(picked)
                else:
                    await speak_reply(
                        format_language_menu(),
                        language="en",
                        mark_name="lang_menu",
                        segments=language_menu_segments(),
                        cache_l2=True,
                        force=True,
                    )
                return
            turn = await run_backend_turn(
                caller_phone=caller_phone,
                text="",
                dtmf_digit=digit,
                call_sid=call_sid or stream_sid or "EXOTEL-WS",
                locked_language=selected_language,
            )
            enqueue_record(
                {
                    "call_sid": call_sid or stream_sid or "EXOTEL-WS",
                    "direction": "inbound",
                    "phone_masked": mask_phone(caller_phone),
                    "user_id": turn.get("user_id"),
                    "linked_profile": turn.get("linked_profile"),
                    "language": selected_language or str(turn.get("language") or "en"),
                    "ticket_id": turn.get("ticket_id"),
                    "draft_id": turn.get("draft_id"),
                    "last_reply": str(turn.get("reply") or "")[:500],
                    "provider": "exotel",
                }
            )
            if turn.get("screen") == "select_language":
                awaiting_language = True
                selected_language = None
                await speak_reply(
                    format_language_menu(),
                    language="en",
                    mark_name="lang_menu",
                    segments=language_menu_segments(),
                    cache_l2=True,
                )
                return
            if turn.get("screen") == "submitted":
                just_submitted_at = time.monotonic()
            reply_str = str(turn.get("reply") or "")
            await speak_reply(
                reply_str,
                language=selected_language or str(turn.get("language") or "en"),
                mark_name=f"dtmf:{digit}:{turn.get('ticket_id') or turn.get('draft_id') or 'ok'}",
                cache_l2=is_static_cacheable_prompt(reply_str),
                force=True,
            )
        except Exception as exc:
            logger.warning("Exotel DTMF failed call_sid=%s digit=%s err=%s", call_sid, digit, type(exc).__name__)
            lang = selected_language or "en"
            await speak_reply(format_voice_retry_prompt(lang), language=lang, mark_name="retry_prompt")

    async def process_utterance(snap: bytes, *, speak: bool = True) -> None:
        nonlocal selected_language, awaiting_language, last_lang_selected_at, just_submitted_at, stopping
        if len(snap) < _MIN_FINAL_BYTES_16K or not caller_phone:
            return
        try:
            with session_scope() as db:
                stt = GroqWhisperSTT(db=db)
                hyp = await asyncio.wait_for(
                    stt.transcribe_utterance(
                        _pcm16_to_wav(snap, SAMPLE_RATE),
                        filename="exotel_stream.wav",
                        require_speech=True,
                        language=selected_language or "auto",
                        mode="accuracy",
                        preprocess=True,
                    ),
                    timeout=_STT_TIMEOUT_S,
                )
                if hyp.error:
                    err_kind = "audio_rejected" if hyp.error == "audio_rejected_fallback_to_live_stt" else "stt_error"
                    logger.warning("Exotel STT skipped call_sid=%s kind=%s", call_sid, err_kind)
                    if speak and hyp.vad_has_speech is not False:
                        await speak_reply(
                            format_voice_retry_prompt(selected_language or "en"),
                            language=selected_language or "en",
                            mark_name="retry_prompt",
                            cache_l2=True,
                        )
                    return
                if not hyp.text.strip():
                    return
                suppressed = _is_hallucination(
                    hyp.text,
                    confidence=hyp.confidence,
                    speech_ratio=hyp.speech_ratio,
                    vad_has_speech=hyp.vad_has_speech,
                )
                logger.info(
                    "Exotel STT call_sid=%s lang=%s conf=%s sr=%s snr=%s denoised=%s suppressed=%s chars=%d",
                    call_sid,
                    hyp.language,
                    hyp.confidence,
                    hyp.speech_ratio,
                    getattr(hyp, "snr_db", None),
                    getattr(hyp, "denoised", False),
                    suppressed,
                    len(hyp.text.strip()),
                )
                if suppressed:
                    return
            spoken = hyp.text.strip()
            # Ignore tiny stray echo/noise fragments right after a ticket is submitted so the call does not loop.
            if (
                not awaiting_language
                and (time.monotonic() - just_submitted_at) < 6.0
                and len(spoken.split()) <= 3
                and spoken.lower().strip(" .,!?") not in {"bye", "goodbye", "thanks", "thank you", "done", "0", "9", "history", "bas", "nahi", "dhanyawad", "dhanyavad"}
            ):
                logger.info("Exotel ignored post-submit trailing fragment call_sid=%s chars=%d", call_sid, len(spoken))
                return
            effective_spoken = spoken
            if awaiting_language:
                picked, remainder = split_language_choice_and_text(spoken)
                if picked and not remainder:
                    if speak:
                        await apply_language_choice(picked)
                    else:
                        selected_language = picked
                        awaiting_language = False
                        last_lang_selected_at = time.monotonic()
                        await asyncio.wait_for(
                            asyncio.to_thread(_select_language_sync, caller_phone=caller_phone, lang=picked),
                            timeout=_SELECT_LANG_TIMEOUT_S,
                        )
                    return
                if picked and remainder:
                    # Caller gave language choice + complaint in one utterance (e.g. "Marathi, majhya ghari pani nahi yet").
                    selected_language = picked
                    awaiting_language = False
                    last_lang_selected_at = time.monotonic()
                    effective_spoken = remainder
                elif len(spoken.split()) < 4:
                    if speak:
                        await speak_reply(
                            format_language_menu(),
                            language="en",
                            mark_name="lang_menu",
                            segments=language_menu_segments(),
                            cache_l2=True,
                        )
                    return
                else:
                    auto_lang = hyp.language if hyp.language in {"mr", "hi", "en"} else "en"
                    selected_language = auto_lang
                    awaiting_language = False
                    last_lang_selected_at = time.monotonic()

            turn = await run_backend_turn(
                caller_phone=caller_phone,
                text=effective_spoken,
                call_sid=call_sid or stream_sid or "EXOTEL-WS",
                language_hint=selected_language or (hyp.language if hyp.language in {"mr", "hi", "en"} else None),
                locked_language=selected_language,
            )
            enqueue_record(
                {
                    "call_sid": call_sid or stream_sid or "EXOTEL-WS",
                    "direction": "inbound",
                    "phone_masked": mask_phone(caller_phone),
                    "user_id": turn.get("user_id"),
                    "linked_profile": turn.get("linked_profile"),
                    "language": selected_language or str(turn.get("language") or "en"),
                    "ticket_id": turn.get("ticket_id"),
                    "draft_id": turn.get("draft_id"),
                    "last_reply": str(turn.get("reply") or "")[:500],
                    "provider": "exotel",
                }
            )
            if not speak:
                return
            if turn.get("screen") == "select_language":
                awaiting_language = True
                selected_language = None
                await speak_reply(
                    format_language_menu(),
                    language="en",
                    mark_name="lang_menu",
                    segments=language_menu_segments(),
                    cache_l2=True,
                )
                return
            if turn.get("screen") == "submitted":
                just_submitted_at = time.monotonic()
            if turn.get("screen") == "goodbye":
                reply_str = str(turn.get("reply") or "")
                await speak_reply(
                    reply_str,
                    language=selected_language or str(turn.get("language") or "en"),
                    mark_name="goodbye",
                    cache_l2=is_static_cacheable_prompt(reply_str),
                    force=True,
                )
                if tts_task is not None:
                    try:
                        await asyncio.wait_for(tts_task, timeout=12.0)
                    except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
                        pass
                stopping = True
                try:
                    await websocket.close(code=1000)
                except Exception:
                    pass
                return
            reply_str = str(turn.get("reply") or "")
            await speak_reply(
                reply_str,
                language=selected_language or str(turn.get("language") or "en"),
                mark_name=f"turn:{turn.get('draft_id') or turn.get('ticket_id') or 'ok'}",
                cache_l2=is_static_cacheable_prompt(reply_str),
            )
        except Exception as exc:
            logger.warning("Exotel voice turn failed call_sid=%s err=%s", call_sid, type(exc).__name__)
            if speak:
                lang = selected_language or "en"
                await speak_reply(format_voice_retry_prompt(lang), language=lang, mark_name="retry_prompt")

    async def drain_turns() -> None:
        while True:
            item = await pending_turns.get()
            try:
                if isinstance(item, bytes):
                    await process_utterance(item, speak=not stopping)
                else:
                    await run_dtmf_command(item)
            except asyncio.CancelledError:
                # A provider may cancel its own future. Only end the consumer when
                # the stream itself is shutting down or its owner cancelled us.
                if asyncio.current_task().cancelling():
                    raise
                logger.info("Exotel turn interrupted upstream call_sid=%s", call_sid)
                lang = selected_language or "en"
                await speak_reply(format_voice_retry_prompt(lang), language=lang, mark_name="retry_prompt")
            finally:
                pending_turns.task_done()

    async def schedule_finalize() -> None:
        snap = bytes(utterance_16k)
        reset_utterance()
        if len(snap) >= _MIN_FINAL_BYTES_16K:
            await pending_turns.put(snap)

    turn_task = asyncio.create_task(drain_turns())
    try:
        while True:
            if not authenticated:
                try:
                    raw_msg = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
                except asyncio.TimeoutError:
                    logger.warning("Exotel stream closed: auth timeout waiting for start event.")
                    await websocket.close(code=4401)
                    return
            else:
                raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except (json.JSONDecodeError, ValueError):
                continue
            if not isinstance(msg, dict):
                continue
            event = str(msg.get("event") or "").strip().lower()

            if event in {"media", "dtmf"}:
                if not started or not caller_phone:
                    continue
                seq = _parse_int(msg.get("sequence_number", msg.get("sequenceNumber")), -1)
                if seq >= 0:
                    if event == "media":
                        if last_media_sequence is not None and seq <= last_media_sequence:
                            continue
                        last_media_sequence = seq
                    else:
                        if last_dtmf_sequence is not None and seq <= last_dtmf_sequence:
                            continue
                        last_dtmf_sequence = seq
            if event == "connected":
                logger.info("Exotel stream connected (pre_auth=%s).", authenticated)
            elif event == "start":
                if started:
                    continue
                start_obj = msg.get("start") if isinstance(msg.get("start"), dict) else {}
                custom = (
                    start_obj.get("custom_parameters")
                    or start_obj.get("customParameters")
                    or msg.get("custom_parameters")
                    or msg.get("customParameters")
                    or {}
                )
                if not isinstance(custom, dict):
                    custom = {}
                custom_norm = _normalize_custom_params(custom)
                if not authenticated:
                    start_token = str(
                        custom_norm.get("token")
                        or start_obj.get("token")
                        or start_obj.get("Token")
                        or msg.get("token")
                        or msg.get("Token")
                        or ""
                    ).strip()
                    if not verify_exotel_token(start_token):
                        logger.warning(
                            "Exotel stream rejected on start: missing/invalid token (custom_keys=%s).",
                            sorted(custom_norm.keys()),
                        )
                        await websocket.close(code=4401)
                        return
                    authenticated = True

                started = True
                if get_settings().app_env != "test":
                    _spawn_bg(_refresh_routes())
                stream_sid = str(
                    msg.get("stream_sid")
                    or msg.get("streamSid")
                    or start_obj.get("stream_sid")
                    or start_obj.get("streamSid")
                    or ""
                ).strip()
                call_sid = str(
                    start_obj.get("call_sid")
                    or start_obj.get("callSid")
                    or msg.get("call_sid")
                    or msg.get("callSid")
                    or stream_sid
                ).strip()
                caller_phone = str(
                    start_obj.get("from")
                    or start_obj.get("From")
                    or start_obj.get("call_from")
                    or start_obj.get("CallFrom")
                    or start_obj.get("caller")
                    or msg.get("from")
                    or msg.get("From")
                    or msg.get("call_from")
                    or msg.get("CallFrom")
                    or msg.get("caller")
                    or custom_norm.get("from")
                    or custom_norm.get("call-from")
                    or custom_norm.get("caller")
                    or custom_norm.get("caller-phone")
                    or custom_norm.get("phone")
                    or custom_norm.get("mobile")
                    or ""
                ).strip()
                fmt = (
                    start_obj.get("media_format")
                    or start_obj.get("mediaFormat")
                    or msg.get("media_format")
                    or msg.get("mediaFormat")
                    or {}
                )
                raw_rate = (
                    (fmt.get("sample_rate") or fmt.get("sampleRate") if isinstance(fmt, dict) else None)
                    or custom_norm.get("sample-rate")
                    or websocket.query_params.get("sample-rate")
                    or websocket.query_params.get("sample_rate")
                )
                media_rate = max(8000, min(24000, _parse_int(raw_rate, 8000)))
                logger.info(
                    "Exotel stream started call_sid=%s rate=%s phone=%s custom_keys=%s",
                    call_sid,
                    media_rate,
                    mask_phone(caller_phone),
                    sorted(custom_norm.keys()),
                )
                enqueue_record(
                    {
                        "call_sid": call_sid,
                        "stream_sid": stream_sid,
                        "direction": "inbound",
                        "phone_masked": mask_phone(caller_phone),
                        "status": "streaming",
                        "sample_rate": media_rate,
                        "provider": "exotel",
                    }
                )
                if caller_phone:
                    # Clear any leftover edit/location state from a prior call so the first words aren't misapplied.
                    _spawn_bg(_safe_clear_draft_pending())
                    # Play native trilingual welcome + language selection prompt first (1=MR, 2=HI, 3=EN).
                    awaiting_language = True
                    selected_language = None
                    await speak_reply(
                        format_language_menu(),
                        language="en",
                        mark_name="lang_menu",
                        segments=language_menu_segments(),
                        cache_l2=True,
                        force=True,
                    )
                else:
                    logger.warning("Exotel stream started without caller phone; call_sid=%s.", call_sid)
                    await speak_reply(
                        format_missing_caller_id(),
                        language="en",
                        mark_name="missing_caller_id",
                        cache_l2=True,
                        force=True,
                    )
            elif not authenticated:
                continue
            elif event == "media":
                media = msg.get("media") or {}
                if not isinstance(media, dict) or media.get("track") in {"outbound", "outbound_track"}:
                    continue
                payload_b64 = str(media.get("payload") or "").strip()
                if not payload_b64 or len(payload_b64) > 512 * 1024:
                    continue
                try:
                    raw_pcm = base64.b64decode(payload_b64, validate=False)
                except Exception:
                    continue
                if len(raw_pcm) < 2 or len(raw_pcm) % 2 != 0:
                    continue
                chunk_rate = max(8000, min(48000, _parse_int(media.get("sample_rate"), media_rate)))
                samples = np.frombuffer(raw_pcm, dtype="<i2").astype(np.float32) / 32768.0
                if chunk_rate != SAMPLE_RATE:
                    samples, _engine = resample_to_16k(samples, chunk_rate)
                pcm16 = np.round(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
                pending_16k.extend(pcm16)

                while len(pending_16k) >= _FRAME_BYTES_16K:
                    fb = bytes(pending_16k[:_FRAME_BYTES_16K])
                    del pending_16k[:_FRAME_BYTES_16K]
                    fs = np.frombuffer(fb, dtype="<i2").astype(np.float32) / 32768.0
                    now_mono = time.monotonic()
                    clean_fb, prob = audio.process(fs, now_mono, playback_active=tts_active)

                    # Ignore tiny echo blips immediately after bot starts/stops speaking.
                    if not in_speech and now_mono < echo_guard_until:
                        onset_streak = 0
                        continue

                    if not in_speech:
                        pre_roll.append(clean_fb)
                        pre_roll_bytes += _FRAME_BYTES_16K
                        while pre_roll_bytes > _PRE_ROLL_BYTES_16K and pre_roll:
                            pre_roll_bytes -= len(pre_roll.popleft())

                        thresh = _BARGE_IN_PROB_THRESHOLD if tts_active else _IDLE_PROB_THRESHOLD
                        needed = _BARGE_IN_ONSET_FRAMES if tts_active else _IDLE_ONSET_FRAMES
                        onset_streak = onset_streak + 1 if prob >= thresh else 0
                        if onset_streak >= needed:
                            in_speech = True
                            voiced_frames = onset_streak
                            quiet_frames = 0
                            for pr in pre_roll:
                                utterance_16k.extend(pr)
                            pre_roll.clear()
                            pre_roll_bytes = 0
                            if _is_playback_live():
                                await stop_playback(clear_remote=tts_active)
                        continue

                    is_voice = prob >= _SPEECH_HOLD_THRESHOLD
                    utterance_16k.extend(clean_fb)
                    if is_voice:
                        voiced_frames += 1
                        quiet_frames = 0
                    else:
                        quiet_frames += 1
                    if len(utterance_16k) >= max_turn_bytes or quiet_frames >= _PAUSE_FRAMES:
                        if voiced_frames >= 8:
                            await schedule_finalize()
                        else:
                            reset_utterance()
            elif event == "dtmf":
                dtmf_obj = msg.get("dtmf") if isinstance(msg.get("dtmf"), dict) else {}
                raw_digit = (
                    dtmf_obj.get("digit")
                    if dtmf_obj.get("digit") is not None
                    else (dtmf_obj.get("digits") if dtmf_obj.get("digits") is not None else msg.get("digit"))
                )
                digit = str(raw_digit if raw_digit is not None else "").strip()
                if len(digit) != 1 or digit not in "0123456789*#" or not caller_phone:
                    continue
                now_mono = time.monotonic()
                dup_window = _LANG_SELECT_DUPLICATE_DEBOUNCE_S if (
                    digit in {"1", "2", "3"} and (now_mono - last_lang_selected_at) < _LANG_SELECT_DUPLICATE_DEBOUNCE_S
                ) else _DTMF_DEBOUNCE_S
                if digit == last_dtmf_digit and now_mono - last_dtmf_at < dup_window:
                    continue
                last_dtmf_digit, last_dtmf_at = digit, now_mono
                # Never queue stale voice noise ahead of language-selection / menu DTMF keys.
                if awaiting_language or digit in {"9", "*"}:
                    reset_utterance()
                elif in_speech and voiced_frames >= 8:
                    await schedule_finalize()
                else:
                    reset_utterance()
                echo_guard_until = 0.0
                await stop_playback(clear_remote=tts_active)
                await pending_turns.put(digit)
            elif event == "stop":
                stopping = True
                await stop_playback(clear_remote=False)
                if voiced_frames >= 8:
                    await schedule_finalize()
                try:
                    await asyncio.wait_for(pending_turns.join(), timeout=_STOP_FINALIZE_TIMEOUT_S)
                except asyncio.TimeoutError:
                    logger.warning("Exotel final turn still pending call_sid=%s", call_sid)
                if call_sid:
                    enqueue_record(
                        {
                            "call_sid": call_sid,
                            "stream_sid": stream_sid,
                            "status": "completed",
                            "provider": "exotel",
                        }
                    )
                break
    except (WebSocketDisconnect, RuntimeError):
        logger.info("Exotel stream closed call_sid=%s.", call_sid)
    finally:
        stopping = True
        await stop_playback(clear_remote=False)
        if not turn_task.done():
            turn_task.cancel()
            try:
                await turn_task
            except (asyncio.CancelledError, Exception):
                pass
        for task in bg_tasks:
            task.cancel()
        if bg_tasks:
            await asyncio.gather(*list(bg_tasks), return_exceptions=True)
        await flush_records(timeout_s=2.0)
        pending_16k.clear()
        utterance_16k.clear()
