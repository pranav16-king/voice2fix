"""Exotel Voicebot Applet (AgentStream) bidirectional WebSocket handler.

Implements Exotel's documented JSON-over-WebSocket protocol:
  Incoming: connected · start · media (base64 PCM16 s16le mono) · dtmf · mark · stop
  Outgoing: media (real MR/HI/EN neural PCM16 chunks via edge-tts + PyAV) · clear (barge-in) · mark

Includes:
  - Token auth on either handshake URL OR `start.custom_parameters.token` (closes 4401 if bad/missing).
  - Both flat and nested `msg["start"]` metadata parsing (`from`, `call_sid`, `media_format`).
  - Pre-roll buffer (~384 ms) + onset debounce (prevents 32 ms clicks/echo from cutting off TTS).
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
from app.calling.config import mask_phone, verify_exotel_token
from app.calling.formatter import format_language_menu, format_language_selected, language_menu_segments
from app.calling.service import record_call_session
from app.calling.tts import calling_tts_available, iter_pcm16_chunks
from app.whatsapp.agent import _open_drafts_for_user, _set_pending_action, resolve_or_create_whatsapp_user
from app.core.config import get_settings
from app.core.database import session_scope
from app.voice.stt.groq import GroqWhisperSTT
from app.voice.stt.lexicon import _UNEXPECTED_SCRIPT_RE
from app.voice.stt.preprocess import SAMPLE_RATE, SileroVADSession, resample_to_16k

logger = logging.getLogger("voice2fix.calling.stream")

_FRAME_BYTES_16K = 512 * 2  # 32 ms @ 16 kHz
_PRE_ROLL_BYTES_16K = int(0.384 * SAMPLE_RATE) * 2
_MIN_FINAL_BYTES_16K = int(0.45 * SAMPLE_RATE) * 2  # ignore sub-450 ms blips
_MAX_TURN_BYTES_16K = 25 * SAMPLE_RATE * 2
_PAUSE_FRAMES = 32  # ~1.02 s silence
_IDLE_ONSET_FRAMES = 3  # ~96 ms continuous voice to start listening
_BARGE_IN_ONSET_FRAMES = 7  # ~224 ms strong voice to interrupt bot TTS
_IDLE_PROB_THRESHOLD = 0.45
_SPEECH_HOLD_THRESHOLD = 0.35
_BARGE_IN_PROB_THRESHOLD = 0.68
_ECHO_GUARD_S = 0.35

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
    vad = SileroVADSession(sample_rate=SAMPLE_RATE)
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
    turn_task: asyncio.Task[None] | None = None
    tts_active = False
    echo_guard_until = 0.0
    interaction_gen = 0
    pending_voice_snap: tuple[bytes, int] | None = None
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
        async with send_lock:
            try:
                await websocket.send_text(json.dumps(event_payload))
            except Exception:
                pass

    def _is_playback_live() -> bool:
        return tts_active or (tts_task is not None and not tts_task.done())

    async def stop_playback(*, clear_remote: bool = False) -> None:
        nonlocal tts_task, tts_active, echo_guard_until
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
        if tts_active:
            tts_active = False
            echo_guard_until = time.monotonic() + _ECHO_GUARD_S

    async def preempt_for_dtmf() -> int:
        """Immediately halt TTS + cancel any in-flight voice/DTMF task + drop buffered audio."""
        nonlocal interaction_gen, turn_task, pending_voice_snap
        interaction_gen += 1
        my_gen = interaction_gen
        pending_voice_snap = None
        old_turn = turn_task
        turn_task = None
        if old_turn is not None and not old_turn.done():
            old_turn.cancel()
        was_speaking = _is_playback_live()
        reset_utterance()
        await stop_playback(clear_remote=was_speaking)
        return my_gen

    async def speak_reply(
        text: str,
        *,
        language: str,
        mark_name: str,
        protect_s: float = 0.0,
        segments: list[tuple[str, str]] | None = None,
        expected_gen: int | None = None,
    ) -> None:
        nonlocal tts_task, tts_active, echo_guard_until
        if expected_gen is not None and expected_gen != interaction_gen:
            return
        await stop_playback(clear_remote=False)
        if expected_gen is not None and expected_gen != interaction_gen:
            return

        async def _stream_audio() -> None:
            nonlocal tts_active, echo_guard_until
            chunks_sent = 0
            bytes_sent = 0
            try:
                if calling_tts_available() and stream_sid and (segments or text.strip()):
                    tts_active = True
                    echo_guard_until = max(echo_guard_until, time.monotonic() + max(_ECHO_GUARD_S, protect_s))
                    logger.info(
                        "Exotel TTS starting call_sid=%s lang=%s mark=%s chars=%d",
                        call_sid,
                        language,
                        mark_name,
                        len(text.strip()),
                    )
                    async for chunk in iter_pcm16_chunks(
                        text,
                        language=language,
                        sample_rate=media_rate,
                        chunk_ms=100,
                        segments=segments,
                    ):
                        if expected_gen is not None and expected_gen != interaction_gen:
                            return
                        await emit(
                            {
                                "event": "media",
                                "stream_sid": stream_sid,
                                "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                            }
                        )
                        chunks_sent += 1
                        bytes_sent += len(chunk)
                        # Prime first 2 chunks immediately, then pace gently below real-time 100 ms.
                        await asyncio.sleep(0.0 if chunks_sent <= 2 else 0.055)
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
                if stream_sid and (expected_gen is None or expected_gen == interaction_gen):
                    await emit(
                        {
                            "event": "mark",
                            "stream_sid": stream_sid,
                            "mark": {"name": f"{mark_name}:{'audio' if chunks_sent else 'text'}"},
                        }
                    )
            except asyncio.CancelledError:
                logger.info(
                    "Exotel TTS cancelled call_sid=%s mark=%s chunks_sent=%d",
                    call_sid,
                    mark_name,
                    chunks_sent,
                )
                raise
            except Exception as exc:
                logger.warning(
                    "Exotel TTS stream error call_sid=%s mark=%s err=%s",
                    call_sid,
                    mark_name,
                    type(exc).__name__,
                )
            finally:
                if tts_task is my_tts_task:
                    tts_active = False
                    echo_guard_until = max(echo_guard_until, time.monotonic() + _ECHO_GUARD_S)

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

    async def apply_language_choice(lang_code: str, *, my_gen: int | None = None) -> None:
        nonlocal selected_language, awaiting_language
        if my_gen is not None and my_gen != interaction_gen:
            return
        selected_language = lang_code
        awaiting_language = False
        enqueue_record(
            {
                "call_sid": call_sid,
                "stream_sid": stream_sid,
                "language": lang_code,
                "stage": "active",
                "provider": "exotel",
            }
        )
        profile_name, has_draft = await asyncio.to_thread(
            _select_language_sync, caller_phone=caller_phone, lang=lang_code,
        )
        if my_gen is not None and my_gen != interaction_gen:
            return
        confirm_msg = format_language_selected(lang_code, profile_name=profile_name, has_open_draft=has_draft)
        await speak_reply(
            confirm_msg,
            language=lang_code,
            mark_name=f"lang:{lang_code}",
            protect_s=2.0,
            expected_gen=my_gen,
        )

    async def run_dtmf_command(digit: str, my_gen: int) -> None:
        nonlocal awaiting_language, selected_language
        try:
            if my_gen != interaction_gen:
                return
            if digit in {"9", "*"}:
                awaiting_language = True
                selected_language = None
                asyncio.create_task(asyncio.to_thread(_clear_draft_pending_sync, caller_phone=caller_phone))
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
                    protect_s=3.0,
                    segments=language_menu_segments(),
                    expected_gen=my_gen,
                )
                return
            if awaiting_language:
                picked = parse_language_choice(None, dtmf_digit=digit)
                if picked:
                    await apply_language_choice(picked, my_gen=my_gen)
                else:
                    await speak_reply(
                        format_language_menu(),
                        language="en",
                        mark_name="lang_menu",
                        protect_s=3.0,
                        segments=language_menu_segments(),
                        expected_gen=my_gen,
                    )
                return
            turn = await asyncio.to_thread(
                _run_turn_sync,
                caller_phone=caller_phone,
                text="",
                dtmf_digit=digit,
                call_sid=call_sid or stream_sid or "EXOTEL-WS",
                locked_language=selected_language,
            )
            if my_gen != interaction_gen:
                return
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
                    protect_s=3.0,
                    segments=language_menu_segments(),
                    expected_gen=my_gen,
                )
                return
            await speak_reply(
                str(turn.get("reply") or ""),
                language=selected_language or str(turn.get("language") or "en"),
                mark_name=f"dtmf:{digit}:{turn.get('ticket_id') or turn.get('draft_id') or 'ok'}",
                expected_gen=my_gen,
            )
        except asyncio.CancelledError:
            logger.info("Exotel DTMF command cancelled call_sid=%s digit=%s", call_sid, digit)
            raise
        except Exception as exc:
            logger.warning("Exotel DTMF command failed call_sid=%s digit=%s err=%s", call_sid, digit, type(exc).__name__)

    async def process_utterance(snap: bytes, *, speak: bool = True, my_gen: int | None = None) -> None:
        nonlocal selected_language, awaiting_language
        if len(snap) < _MIN_FINAL_BYTES_16K or not caller_phone:
            return
        try:
            if my_gen is not None and my_gen != interaction_gen:
                return
            with session_scope() as db:
                stt = GroqWhisperSTT(db=db)
                hyp = await stt.transcribe_utterance(
                    _pcm16_to_wav(snap, SAMPLE_RATE),
                    filename="exotel_stream.wav",
                    language=selected_language or "auto",
                    mode="accuracy",
                    preprocess=True,
                )
                if my_gen is not None and my_gen != interaction_gen:
                    return
                if hyp.error or not hyp.text.strip():
                    return
                suppressed = _is_hallucination(
                    hyp.text,
                    confidence=hyp.confidence,
                    speech_ratio=hyp.speech_ratio,
                    vad_has_speech=hyp.vad_has_speech,
                )
                logger.info(
                    "Exotel STT call_sid=%s lang=%s conf=%s sr=%s suppressed=%s chars=%d",
                    call_sid,
                    hyp.language,
                    hyp.confidence,
                    hyp.speech_ratio,
                    suppressed,
                    len(hyp.text.strip()),
                )
                if suppressed:
                    return
            spoken = hyp.text.strip()
            effective_spoken = spoken
            if awaiting_language:
                picked, remainder = split_language_choice_and_text(spoken)
                if picked and not remainder:
                    if speak:
                        await apply_language_choice(picked, my_gen=my_gen)
                    else:
                        selected_language = picked
                        awaiting_language = False
                        await asyncio.to_thread(_select_language_sync, caller_phone=caller_phone, lang=picked)
                    return
                if picked and remainder:
                    # Caller gave language choice + complaint in one utterance (e.g. "Marathi, majhya ghari pani nahi yet").
                    selected_language = picked
                    awaiting_language = False
                    effective_spoken = remainder
                elif len(spoken.split()) < 4:
                    if speak:
                        await speak_reply(
                            format_language_menu(),
                            language="en",
                            mark_name="lang_menu",
                            protect_s=2.5,
                            segments=language_menu_segments(),
                            expected_gen=my_gen,
                        )
                    return
                else:
                    auto_lang = hyp.language if hyp.language in {"mr", "hi", "en"} else "en"
                    selected_language = auto_lang
                    awaiting_language = False

            if my_gen is not None and my_gen != interaction_gen:
                return
            turn = await asyncio.to_thread(
                _run_turn_sync,
                caller_phone=caller_phone,
                text=effective_spoken,
                call_sid=call_sid or stream_sid or "EXOTEL-WS",
                language_hint=selected_language or (hyp.language if hyp.language in {"mr", "hi", "en"} else None),
                locked_language=selected_language,
            )
            if my_gen is not None and my_gen != interaction_gen:
                return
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
                    protect_s=2.5,
                    segments=language_menu_segments(),
                    expected_gen=my_gen,
                )
                return
            await speak_reply(
                str(turn.get("reply") or ""),
                language=selected_language or str(turn.get("language") or "en"),
                mark_name=f"turn:{turn.get('draft_id') or turn.get('ticket_id') or 'ok'}",
                expected_gen=my_gen,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Exotel stream utterance failed (%s)", type(exc).__name__)

    def schedule_finalize() -> None:
        nonlocal turn_task, pending_voice_snap
        snap = bytes(utterance_16k)
        reset_utterance()
        if len(snap) < _MIN_FINAL_BYTES_16K:
            return
        my_gen = interaction_gen
        if turn_task is not None and not turn_task.done():
            # Bounded single-slot queue (latest voice utterance wins; purged instantly by any DTMF).
            pending_voice_snap = (snap, my_gen)
            logger.info("Exotel stream queued latest utterance behind active turn.")
            return

        async def _run_voice_and_drain(initial_snap: bytes, initial_gen: int) -> None:
            nonlocal pending_voice_snap
            cur_snap, cur_gen = initial_snap, initial_gen
            while True:
                if cur_gen != interaction_gen:
                    return
                await process_utterance(cur_snap, my_gen=cur_gen)
                if pending_voice_snap is None:
                    return
                nxt_snap, nxt_gen = pending_voice_snap
                pending_voice_snap = None
                if nxt_gen != interaction_gen:
                    return
                cur_snap, cur_gen = nxt_snap, nxt_gen

        turn_task = asyncio.create_task(_run_voice_and_drain(snap, my_gen))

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

            if event == "connected":
                logger.info("Exotel stream connected (pre_auth=%s).", authenticated)
            elif event == "start":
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
                    # Play native trilingual welcome + language selection prompt first (1=MR, 2=HI, 3=EN).
                    awaiting_language = True
                    selected_language = None
                    await speak_reply(
                        format_language_menu(),
                        language="en",
                        mark_name="lang_menu",
                        protect_s=4.0,
                        segments=language_menu_segments(),
                        expected_gen=interaction_gen,
                    )
                else:
                    logger.warning("Exotel stream started without caller phone; call_sid=%s.", call_sid)
                    await speak_reply(
                        "We could not detect your phone number for this call. Please call again with caller ID enabled or use the Voice2Fix mobile app or WhatsApp helpline.",
                        language="en",
                        mark_name="missing_caller_id",
                        protect_s=3.0,
                    )
            elif not authenticated:
                continue
            elif event == "media":
                media = msg.get("media") or {}
                if not isinstance(media, dict):
                    continue
                payload_b64 = str(media.get("payload") or "").strip()
                if not payload_b64:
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
                    prob = vad.score_frame(fs)
                    now_mono = time.monotonic()

                    # Ignore tiny echo blips immediately after bot starts/stops speaking.
                    if not in_speech and now_mono < echo_guard_until:
                        onset_streak = 0
                        continue

                    if not in_speech:
                        pre_roll.append(fb)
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
                            if tts_active:
                                await stop_playback(clear_remote=True)
                        continue

                    is_voice = prob >= _SPEECH_HOLD_THRESHOLD
                    utterance_16k.extend(fb)
                    if is_voice:
                        voiced_frames += 1
                        quiet_frames = 0
                    else:
                        quiet_frames += 1
                    if len(utterance_16k) >= max_turn_bytes or quiet_frames >= _PAUSE_FRAMES:
                        if voiced_frames >= 8:
                            schedule_finalize()
                        else:
                            reset_utterance()
            elif event == "dtmf":
                dtmf_obj = msg.get("dtmf") if isinstance(msg.get("dtmf"), dict) else {}
                raw_digit = (
                    dtmf_obj.get("digit")
                    if dtmf_obj.get("digit") is not None
                    else (dtmf_obj.get("digits") if dtmf_obj.get("digits") is not None else msg.get("digit"))
                )
                digit = str(raw_digit or "").strip()
                if len(digit) > 1:
                    digit = digit[-1]
                if digit and caller_phone:
                    logger.info(
                        "Exotel DTMF preempt call_sid=%s digit=%s awaiting_lang=%s tts_live=%s",
                        call_sid,
                        digit,
                        awaiting_language,
                        _is_playback_live(),
                    )
                    my_gen = await preempt_for_dtmf()
                    turn_task = asyncio.create_task(run_dtmf_command(digit, my_gen))
            elif event == "stop":
                interaction_gen += 1
                pending_voice_snap = None
                await stop_playback(clear_remote=False)
                if len(utterance_16k) >= _MIN_FINAL_BYTES_16K and voiced_frames >= 8:
                    await process_utterance(bytes(utterance_16k), speak=False)
                    reset_utterance()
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
        interaction_gen += 1
        pending_voice_snap = None
        await stop_playback(clear_remote=False)
        if turn_task is not None and not turn_task.done():
            turn_task.cancel()
            try:
                await turn_task
            except (asyncio.CancelledError, Exception):
                pass
        await flush_records(timeout_s=2.0)
        pending_16k.clear()
        utterance_16k.clear()
