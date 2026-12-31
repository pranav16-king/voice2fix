"""Authenticated WebSocket Streaming STT endpoint using Silero ONNX VAD + Groq Whisper.

Protocol (JSON control frames + binary 16 kHz mono PCM16 audio frames):
  Client -> Server:
    1) First frame (within 5s): {"type": "auth", "token": "<JWT>", "language": "auto|mr|hi|en",
       "pause_ms": 1000, "chat_session_id": "..."}
    2) Binary frames: mono 16 kHz PCM16 audio (even length, <= 64000 bytes/frame).
    3) Control JSON: {"type": "config", "language": ..., "pause_ms": ...}
                     {"type": "flush"} | {"type": "cancel"} | {"type": "ping"}
  Server -> Client:
    {"type": "ready", "seq": ..., "vad_engine": ..., "mode": ..., "models": [...]}
    {"type": "vad.state", "seq": ..., "turn_id": ..., "state": "speech_start"|"speech_end"|"idle"}
    {"type": "stt.partial", "seq": ..., "turn_id": ..., "text": ..., "language": ..., "latency_ms": ...}
    {"type": "stt.final", "seq": ..., "turn_id": ..., "text": ..., "verbatim_transcript": ..., ...}
    {"type": "pong", "seq": ...} | {"type": "error", "seq": ..., "code": ..., "detail": ...}

Never logs tokens, secrets, or raw citizen speech/transcripts. Zero Sarvam AI.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import threading
import time
import wave
from collections import deque
from typing import Any

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.rbac import _load_user_by_id, _token_version_matches
from app.core.security import decode_token
from app.voice.stt.groq import (
    AudioValidationError,
    GroqWhisperSTT,
    STTUnavailableError,
)
from app.voice.stt.preprocess import SAMPLE_RATE, SileroVADSession

router = APIRouter(prefix="/api/voice", tags=["voice-ws"])
logger = logging.getLogger("voice2fix.voice.ws")

_FRAME_SAMPLES = 512  # 32 ms @ 16 kHz for Silero ONNX VAD
_FRAME_BYTES = _FRAME_SAMPLES * 2
_PRE_ROLL_BYTES = int(0.384 * SAMPLE_RATE) * 2  # ~384 ms pre-roll protects word onsets
_MIN_FINAL_BYTES = int(0.28 * SAMPLE_RATE) * 2  # 280 ms minimum voiced utterance
_MIN_PARTIAL_BYTES = int(0.65 * SAMPLE_RATE) * 2  # 650 ms before first partial
_PARTIAL_INTERVAL_S = 0.9
_MAX_BINARY_FRAME_BYTES = 64_000
_VALID_LANGS = frozenset({"auto", "mr", "hi", "en"})

_conn_lock = threading.Lock()
_active_conns: dict[str, int] = {}


def _acquire_conn(user_id: str, max_per_user: int = 2) -> bool:
    with _conn_lock:
        cnt = _active_conns.get(user_id, 0)
        if cnt >= max_per_user:
            return False
        _active_conns[user_id] = cnt + 1
        return True


def _release_conn(user_id: str) -> None:
    with _conn_lock:
        cnt = _active_conns.get(user_id, 0)
        if cnt <= 1:
            _active_conns.pop(user_id, None)
        else:
            _active_conns[user_id] = cnt - 1


def _pcm_to_wav(pcm_bytes: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)
    return out.getvalue()


def _authenticate_ws_token(token: str) -> tuple[str | None, str | None]:
    """Validate Bearer JWT against current MongoDB user record & token_version."""
    clean = (token or "").strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()
    if not clean:
        return None, "missing_token"
    try:
        payload = decode_token(clean)
    except Exception:
        return None, "invalid_token"
    if payload.get("type") not in (None, "access"):
        return None, "invalid_token_type"
    user_id = str(payload.get("sub") or "").strip()
    if not user_id:
        return None, "invalid_subject"

    db = get_session_factory()()
    try:
        user = _load_user_by_id(user_id, db)
        if user is None or not _token_version_matches(payload, user):
            return None, "unauthorized"
        return user.user_id, None
    except Exception:
        return None, "auth_unavailable"
    finally:
        db.close()


def _normalize_ws_lang(raw: Any) -> str:
    val = str(raw or "auto").strip().lower().replace("_", "-").split("-", 1)[0]
    return val if val in _VALID_LANGS else "auto"


@router.websocket("/stt/ws")
async def stream_stt_websocket(websocket: WebSocket) -> None:
    """Persistent authenticated WebSocket for low-latency Silero VAD + streaming Groq Whisper STT."""
    await websocket.accept()
    seq = 0
    send_lock = asyncio.Lock()

    async def send_event(event_type: str, **fields: Any) -> bool:
        nonlocal seq
        seq += 1
        body = {"version": "v1", "type": event_type, "seq": seq, **fields}
        async with send_lock:
            try:
                await websocket.send_json(body)
                return True
            except Exception:
                return False

    # 1. Authenticate via initial JSON control message within 5 seconds
    try:
        raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
        auth_msg = json.loads(raw_auth)
    except asyncio.TimeoutError:
        await send_event("error", code="auth_timeout", detail="Authentication frame timed out.")
        await websocket.close(code=4408)
        return
    except (WebSocketDisconnect, json.JSONDecodeError, ValueError):
        try:
            await websocket.close(code=4401)
        except Exception:
            pass
        return

    if not isinstance(auth_msg, dict) or auth_msg.get("type") != "auth":
        await send_event("error", code="auth_required", detail="First message must be auth.")
        await websocket.close(code=4401)
        return

    user_id, auth_err = _authenticate_ws_token(str(auth_msg.get("token") or ""))
    if user_id is None:
        await send_event("error", code=auth_err or "unauthorized", detail="Invalid or expired token.")
        await websocket.close(code=4401)
        return

    settings = get_settings()
    max_conns = max(2, int(settings.voice_max_sessions_per_user) + 1)
    if not _acquire_conn(user_id, max_per_user=max_conns):
        await send_event("error", code="too_many_sessions", detail="Too many active STT sockets.")
        await websocket.close(code=4429)
        return

    closed = False
    partial_task: asyncio.Task[None] | None = None
    final_tasks: set[asyncio.Task[None]] = set()
    try:
        language = _normalize_ws_lang(auth_msg.get("language"))
        try:
            pause_ms = max(450, min(2800, int(auth_msg.get("pause_ms") or settings.voice_stt_silence_ms or 900)))
        except (TypeError, ValueError):
            pause_ms = max(450, min(2800, int(settings.voice_stt_silence_ms or 900)))
        max_turn_bytes = int(settings.voice_max_turn_seconds) * SAMPLE_RATE * 2
        vad = SileroVADSession(sample_rate=SAMPLE_RATE)
        pending_pcm = bytearray()
        pre_roll: deque[bytes] = deque()
        pre_roll_bytes = 0
        utterance = bytearray()
        in_speech = False
        onset_streak = 0
        voiced_frames = 0
        quiet_frames = 0
        turn_id = 1
        last_partial_at = 0.0
        last_partial_len = 0

        def cancel_partial() -> None:
            nonlocal partial_task
            if partial_task is not None and not partial_task.done():
                partial_task.cancel()
            partial_task = None

        def reset_buffer(*, bump_turn: bool = False) -> None:
            nonlocal in_speech, onset_streak, voiced_frames, quiet_frames, pre_roll_bytes, turn_id
            nonlocal last_partial_at, last_partial_len
            cancel_partial()
            utterance.clear()
            pre_roll.clear()
            pre_roll_bytes = 0
            pending_pcm.clear()
            in_speech = False
            onset_streak = 0
            voiced_frames = 0
            quiet_frames = 0
            last_partial_at = 0.0
            last_partial_len = 0
            vad.reset()
            if bump_turn:
                turn_id += 1

        async def run_partial(snapshot_pcm: bytes, expected_turn: int, req_lang: str) -> None:
            if len(snapshot_pcm) < _MIN_PARTIAL_BYTES:
                return
            db = get_session_factory()()
            try:
                adapter = GroqWhisperSTT(db=db)
                hyp = await adapter.transcribe_utterance(
                    _pcm_to_wav(snapshot_pcm),
                    filename="partial.wav",
                    language=req_lang,
                    mode="fast",
                    preprocess=False,
                    is_final=False,
                )
                if closed or expected_turn != turn_id or not in_speech:
                    return
                if hyp.text and not hyp.error:
                    await send_event(
                        "stt.partial",
                        turn_id=expected_turn,
                        text=hyp.text,
                        language=hyp.language,
                        confidence=hyp.confidence,
                        model=hyp.model,
                        latency_ms=hyp.latency_ms,
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("WS STT partial skipped (%s)", type(exc).__name__)
            finally:
                db.close()

        async def run_final(snapshot_pcm: bytes, expected_turn: int, req_lang: str, force_reason: str) -> None:
            if len(snapshot_pcm) < _MIN_FINAL_BYTES:
                await send_event(
                    "stt.final",
                    turn_id=expected_turn,
                    text="",
                    verbatim_transcript="",
                    normalized_text="",
                    corrections=[],
                    language=req_lang if req_lang != "auto" else "unknown",
                    is_final=True,
                    no_speech=True,
                    reason=force_reason,
                )
                return
            db = get_session_factory()()
            try:
                adapter = GroqWhisperSTT(db=db)
                hyp = await adapter.transcribe_utterance(
                    _pcm_to_wav(snapshot_pcm),
                    filename="utterance.wav",
                    language=req_lang,
                    mode="accuracy",
                    preprocess=True,
                    is_final=True,
                )
                if closed or expected_turn < turn_id - 2:
                    return
                await send_event(
                    "stt.final",
                    turn_id=expected_turn,
                    text=hyp.text,
                    verbatim_transcript=hyp.verbatim_text if hyp.verbatim_text is not None else hyp.text,
                    normalized_text=hyp.normalized_text if hyp.normalized_text is not None else hyp.text,
                    corrections=list(hyp.corrections),
                    language=hyp.language,
                    confidence=hyp.confidence,
                    language_confidence=hyp.language_confidence,
                    is_final=True,
                    no_speech=not hyp.text and not hyp.error,
                    needs_clarification=hyp.needs_clarification,
                    clarification_reasons=list(hyp.clarification_reasons),
                    snr_db=hyp.snr_db,
                    speech_ratio=hyp.speech_ratio,
                    vad_has_speech=hyp.vad_has_speech,
                    vad_engine=hyp.vad_engine,
                    denoised=hyp.denoised,
                    audio_rescue_used=hyp.audio_rescue_used,
                    provider=hyp.provider,
                    model=hyp.model,
                    latency_ms=hyp.latency_ms,
                    fallback_used=hyp.fallback_used,
                    error=hyp.error,
                    reason=force_reason,
                )
            except AudioValidationError as exc:
                await send_event("error", turn_id=expected_turn, code="invalid_audio", detail=str(exc))
            except TimeoutError:
                await send_event("error", turn_id=expected_turn, code="timeout", detail="Speech recognition timed out.")
            except STTUnavailableError:
                await send_event("error", turn_id=expected_turn, code="unavailable", detail="Speech recognition unavailable.")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("WS STT final failed (%s)", type(exc).__name__)
                await send_event("error", turn_id=expected_turn, code="internal", detail="Transcription failed.")
            finally:
                db.close()

        def spawn_final(reason: str) -> None:
            nonlocal turn_id
            if not utterance:
                return
            cancel_partial()
            snap = bytes(utterance)
            finished_turn = turn_id
            reset_buffer(bump_turn=True)
            task = asyncio.create_task(run_final(snap, finished_turn, language, reason))
            final_tasks.add(task)
            task.add_done_callback(final_tasks.discard)

        await send_event(
            "ready",
            vad_engine="silero_onnx" if vad.is_onnx else "energy_fallback",
            language=language,
            pause_ms=pause_ms,
            sample_rate=SAMPLE_RATE,
            frame_bytes=_FRAME_BYTES,
            mode=settings.voice_stt_mode,
            streaming_partials=True,
        )

        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if message.get("text") is not None:
                try:
                    ctrl = json.loads(message["text"])
                except (json.JSONDecodeError, ValueError):
                    await send_event("error", code="invalid_json", detail="Malformed JSON control frame.")
                    continue
                if not isinstance(ctrl, dict):
                    continue
                mtype = str(ctrl.get("type") or "").strip().lower()
                if mtype == "ping":
                    await send_event("pong")
                elif mtype == "config":
                    if "language" in ctrl:
                        language = _normalize_ws_lang(ctrl.get("language"))
                    if "pause_ms" in ctrl:
                        try:
                            pause_ms = max(450, min(2800, int(ctrl["pause_ms"])))
                        except (TypeError, ValueError):
                            pass
                    await send_event("config.ack", language=language, pause_ms=pause_ms)
                elif mtype == "cancel":
                    reset_buffer(bump_turn=True)
                    await send_event("vad.state", turn_id=turn_id, state="idle")
                elif mtype == "flush":
                    if in_speech or len(utterance) >= _MIN_FINAL_BYTES:
                        await send_event("vad.state", turn_id=turn_id, state="speech_end")
                        spawn_final("client_flush")
                    else:
                        reset_buffer(bump_turn=False)
                        await send_event("vad.state", turn_id=turn_id, state="idle")
                continue

            chunk = message.get("bytes")
            if not chunk:
                continue
            if len(chunk) > _MAX_BINARY_FRAME_BYTES or (len(chunk) % 2 != 0):
                await send_event("error", code="invalid_frame", detail="Expected even-length PCM16 <= 64 KB.")
                continue

            pending_pcm.extend(chunk)
            quiet_limit_frames = max(12, int(round(pause_ms / 32.0)))

            while len(pending_pcm) >= _FRAME_BYTES:
                frame_bytes = bytes(pending_pcm[:_FRAME_BYTES])
                del pending_pcm[:_FRAME_BYTES]
                samples = np.frombuffer(frame_bytes, dtype="<i2").astype(np.float32) / 32768.0
                prob = vad.score_frame(samples)
                is_voice = prob >= (0.35 if in_speech else 0.42)

                if not in_speech:
                    pre_roll.append(frame_bytes)
                    pre_roll_bytes += _FRAME_BYTES
                    while pre_roll_bytes > _PRE_ROLL_BYTES and pre_roll:
                        pre_roll_bytes -= len(pre_roll.popleft())
                    onset_streak = onset_streak + 1 if is_voice else 0
                    if onset_streak >= 2:
                        in_speech = True
                        voiced_frames = onset_streak
                        quiet_frames = 0
                        for pr in pre_roll:
                            utterance.extend(pr)
                        pre_roll.clear()
                        pre_roll_bytes = 0
                        last_partial_at = time.monotonic()
                        last_partial_len = len(utterance)
                        await send_event("vad.state", turn_id=turn_id, state="speech_start", prob=round(prob, 3))
                    continue

                utterance.extend(frame_bytes)
                if is_voice:
                    voiced_frames += 1
                    quiet_frames = 0
                else:
                    quiet_frames += 1

                if len(utterance) >= max_turn_bytes:
                    await send_event("vad.state", turn_id=turn_id, state="speech_end", reason="max_turn")
                    spawn_final("max_turn")
                    continue

                if quiet_frames >= quiet_limit_frames:
                    if voiced_frames >= 5:
                        await send_event("vad.state", turn_id=turn_id, state="speech_end", reason="silence")
                        spawn_final("silence")
                    else:
                        reset_buffer(bump_turn=False)
                        await send_event("vad.state", turn_id=turn_id, state="idle")
                    continue

                now = time.monotonic()
                if (
                    is_voice
                    and (partial_task is None or partial_task.done())
                    and len(utterance) >= _MIN_PARTIAL_BYTES
                    and (len(utterance) - last_partial_len) >= _FRAME_BYTES * 8
                    and (now - last_partial_at) >= _PARTIAL_INTERVAL_S
                ):
                    last_partial_at = now
                    last_partial_len = len(utterance)
                    partial_task = asyncio.create_task(run_partial(bytes(utterance), turn_id, language))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        closed = True
        if partial_task is not None and not partial_task.done():
            partial_task.cancel()
        for t in list(final_tasks):
            t.cancel()
        _release_conn(user_id)
