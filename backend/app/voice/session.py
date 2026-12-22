"""Ephemeral duplex audio transport over /api/voice/live.

Uses Pipecat SileroVADAnalyzer (server-side ONNX VAD) + Gemini Live bidi
transcription for STT and Gemini TTS (stream_tts_pcm) for spoken responses.
Wire contract remains 100% compatible with mobile live_duplex_io.dart.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from collections.abc import Sequence
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

from fastapi import WebSocket
from google.genai import types
from pipecat.audio.vad.vad_analyzer import VADParams, VADState
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings

from .config import CONFIG, VOICES, clamp_silence_ms, locale, normalize_keyterms, recognition_locale
from .correction import (
    assess_transcript_quality,
    correct_transcript_guarded,
    speculative_warm_context,
)
from .pipecat_pipeline import create_silero_vad
from .provider import (
    VoiceError,
    classify,
    get_genai_client,
    speakable,
    stream_tts_pcm,
)
from .usage import Usage

log = logging.getLogger("voice2fix.voice")

_SILERO_CHUNK_BYTES = 1024  # 512 samples @ 16 kHz mono PCM16 (32 ms)


class _GeminiLiveSttBridge:
    """Bridges raw PCM16 frames through Silero VAD into a Gemini Live STT session."""

    def __init__(
        self,
        key: str,
        *,
        language_code: str = "auto",
        keyterms: Sequence[str] | None = None,
        silence_ms: int | None = None,
    ):
        self._key = key
        self._lang = recognition_locale(language_code)
        self._terms = normalize_keyterms(keyterms)
        self._silence_ms = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
        self._vad = create_silero_vad(self._silence_ms)
        self._vad_buf = bytearray()
        self._vad_speaking = False
        self._events: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=128)
        self._live_session = None
        self._live_cm = None
        self._reader_task: asyncio.Task | None = None
        self._flush_task: asyncio.Task | None = None
        self._text_buf = ""
        self._utterance_idx = 0
        self._detected_lang = "en-IN" if self._lang == "auto" else self._lang
        self._closed = False

    def _build_live_config(self) -> types.LiveConnectConfig:
        vocab_hint = f" Civic vocabulary: {', '.join(self._terms[:35])}." if self._terms else ""
        lang_hint = (
            f"Citizen is expected to speak {self._lang}."
            if self._lang != "auto"
            else "Citizen may speak Marathi (Devanagari), Hindi (Devanagari), or Indian English."
        )
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=(
                "You are a silent transcription relay. Listen carefully to the citizen's speech "
                "and output only a single period '.' when a turn finishes. Do not answer questions."
                f" {lang_hint}{vocab_hint}"
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    silence_duration_ms=self._silence_ms,
                )
            ),
        )

    async def start(self) -> None:
        settings = get_settings()
        client = get_genai_client(self._key)
        primary = (settings.gemini_live_model or CONFIG.live_model).strip()
        fallback = (settings.gemini_live_fallback_model or CONFIG.live_fallback_model).strip()
        models = [primary] + ([fallback] if fallback and fallback != primary else [])
        cfg = self._build_live_config()
        last_err: VoiceError | None = None
        for idx, model_name in enumerate(models):
            cm = client.aio.live.connect(model=model_name, config=cfg)
            try:
                live_session = await asyncio.wait_for(cm.__aenter__(), timeout=12.0)
                self._live_cm = cm
                self._live_session = live_session
                self._reader_task = asyncio.create_task(self._read_loop(), name="gemini-live-stt")
                log.info("gemini_live_stt_connected model=%s lang=%s", model_name, self._lang)
                return
            except TimeoutError:
                last_err = VoiceError("timeout")
                log.warning("gemini_live_stt_connect_timeout model=%s attempt=%d", model_name, idx + 1)
            except Exception as exc:
                code = classify(exc)
                last_err = VoiceError(code)
                log.warning("gemini_live_stt_connect_error code=%s model=%s attempt=%d", code, model_name, idx + 1)
                if code in ("unauthorized", "forbidden", "quota"):
                    break
        raise last_err or VoiceError("unavailable")

    def _enqueue_event(self, payload: dict | None) -> None:
        if self._events.full():
            try:
                self._events.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._events.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    def _cancel_flush_timer(self) -> None:
        task = self._flush_task
        self._flush_task = None
        if task is not None and not task.done():
            task.cancel()

    def _flush_final(self) -> None:
        self._cancel_flush_timer()
        final_text = self._text_buf.strip()
        self._text_buf = ""
        if not final_text:
            return
        idx = self._utterance_idx
        self._utterance_idx += 1
        self._enqueue_event(
            {
                "event": "transcript.final",
                "utterance_idx": idx,
                "text": final_text,
                "language": self._detected_lang,
            }
        )

    async def _delayed_flush(self) -> None:
        try:
            await asyncio.sleep(0.35)
            self._flush_final()
        except asyncio.CancelledError:
            pass

    async def _read_loop(self) -> None:
        assert self._live_session is not None
        try:
            while not self._closed:
                async for message in self._live_session.receive():
                    if self._closed:
                        return
                    sc = getattr(message, "server_content", None)
                    if sc is None:
                        continue
                    it = getattr(sc, "input_transcription", None)
                    if it is not None:
                        raw_lang = str(getattr(it, "language_code", None) or "").strip()
                        if raw_lang:
                            self._detected_lang = locale(raw_lang, self._detected_lang)
                        chunk = str(getattr(it, "text", None) or "")
                        if chunk:
                            self._cancel_flush_timer()
                            if chunk.startswith(" ") and not self._text_buf:
                                chunk = chunk.lstrip()
                            self._text_buf += chunk
                            self._enqueue_event(
                                {
                                    "event": "transcript.partial",
                                    "utterance_idx": self._utterance_idx,
                                    "text": self._text_buf.strip(),
                                }
                            )
                        if getattr(it, "finished", False):
                            self._flush_final()
                    if getattr(sc, "turn_complete", False) or getattr(sc, "generation_complete", False):
                        if self._text_buf.strip():
                            self._flush_final()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            if not self._closed:
                log.warning("gemini_live_stt_read_error code=%s", classify(exc))
                self._enqueue_event({"event": "session.end"})

    async def send(self, frame: bytes | str) -> None:
        if self._closed or self._live_session is None:
            raise VoiceError("unavailable")
        if isinstance(frame, str):
            try:
                ctrl = json.loads(frame)
            except ValueError:
                return
            if isinstance(ctrl, dict) and ctrl.get("event") == "config.update":
                if "silence_duration_ms" in ctrl:
                    self._silence_ms = clamp_silence_ms(ctrl.get("silence_duration_ms"), self._silence_ms)
                    self._vad.set_params(
                        VADParams(
                            confidence=CONFIG.vad_confidence,
                            start_secs=CONFIG.vad_start_secs,
                            stop_secs=max(0.5, min(3.0, self._silence_ms / 1000.0)),
                            min_volume=CONFIG.vad_min_volume,
                        )
                    )
            return

        # 1) Local Pipecat Silero ONNX VAD for fast barge-in & end-of-turn flush timing.
        self._vad_buf.extend(frame)
        while len(self._vad_buf) >= _SILERO_CHUNK_BYTES:
            window = bytes(self._vad_buf[:_SILERO_CHUNK_BYTES])
            del self._vad_buf[:_SILERO_CHUNK_BYTES]
            state = await self._vad.analyze_audio(window)
            if state == VADState.SPEAKING and not self._vad_speaking:
                self._vad_speaking = True
                self._cancel_flush_timer()
                self._enqueue_event({"event": "vad.speech_start"})
            elif state == VADState.QUIET and self._vad_speaking:
                self._vad_speaking = False
                if self._text_buf.strip() and (self._flush_task is None or self._flush_task.done()):
                    self._flush_task = asyncio.create_task(self._delayed_flush())

        # 2) Forward raw 16 kHz mono PCM16 to Gemini Live bidi stream.
        try:
            await self._live_session.send_realtime_input(
                audio=types.Blob(data=frame, mime_type=f"audio/pcm;rate={CONFIG.rate}")
            )
        except Exception as exc:
            raise VoiceError(classify(exc)) from None

    async def recv(self) -> str:
        event = await self._events.get()
        if event is None:
            return '{"event":"session.end"}'
        return json.dumps(event, ensure_ascii=False)

    async def close(self) -> None:
        self._closed = True
        self._cancel_flush_timer()
        reader = self._reader_task
        self._reader_task = None
        if reader is not None and not reader.done():
            reader.cancel()
            try:
                await asyncio.wait_for(reader, timeout=1.0)
            except (asyncio.CancelledError, TimeoutError, Exception):
                pass
        cm = self._live_cm
        self._live_cm = None
        self._live_session = None
        if cm is not None:
            try:
                await asyncio.wait_for(cm.__aexit__(None, None, None), timeout=1.5)
            except Exception:
                pass
        self._enqueue_event(None)


async def receive(stt, seconds: int = 10) -> dict:
    """Read and validate the next JSON event from an active STT bridge."""
    raw = await asyncio.wait_for(stt.recv(), seconds)
    event = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    if not isinstance(event, dict):
        raise VoiceError("protocol")
    if event.get("event") == "error" or event.get("type") == "error":
        raise VoiceError(classify(event))
    return event


@asynccontextmanager
async def recognition(
    key: str,
    *,
    language_code: str = "auto",
    keyterms: Sequence[str] | None = None,
    silence_ms: int | None = None,
):
    """Open a Silero VAD + Gemini Live bidi transcription bridge."""
    bridge = _GeminiLiveSttBridge(
        key,
        language_code=language_code,
        keyterms=keyterms,
        silence_ms=silence_ms,
    )
    await bridge.start()
    try:
        yield bridge
    finally:
        await bridge.close()


# Module-level aliases preserved for clean dependency injection in tests.
synthesis = stream_tts_pcm
_DEFAULT_SYNTHESIS = stream_tts_pcm
_DEFAULT_RECOGNITION = recognition


class Session:
    def __init__(
        self,
        client: WebSocket,
        key: str,
        usage: Usage,
        *,
        speech_lang: str = "auto",
        keyterms: tuple[str, ...] | None = None,
        allow_interruptions: bool = True,
        silence_ms: int | None = None,
        recognition_factory=None,
    ):
        self.client, self.key, self.usage = client, key, usage
        self.id = uuid4().hex
        self.seq = self.in_seq = self.turn = self.generation = 0
        self.last_final = -1
        self.started = monotonic()
        self.bytes = self.chars = self.errors = self.controls = 0
        self._bytes_since_ack = 0
        self.speaking: asyncio.Task | None = None
        self.chunk_queue: asyncio.Queue[tuple[list[str], str, int, bool]] = asyncio.Queue(maxsize=12)
        self.chunk_worker: asyncio.Task | None = None
        self.last_chunk_idx = -1
        self.send_lock = asyncio.Lock()
        # 32 frames x 20 ms = 640 ms jitter buffer headroom (or 1.28 s at legacy 40 ms).
        self.frames: asyncio.Queue[bytes] = asyncio.Queue(32)
        self._spec_task: asyncio.Task | None = None
        self._last_spec_partial = ""
        self._spec_context: dict = {}
        self.speech_lang = recognition_locale(speech_lang)
        self.keyterms = keyterms
        self.allow_interruptions = bool(allow_interruptions)
        self.silence_ms = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
        self._stt = None
        self._recognition_factory = recognition_factory
        self.detected = "en-IN" if self.speech_lang == "auto" else self.speech_lang
        self.interrupted = False

    async def emit(self, event, **data):
        async with self.send_lock:
            self.seq += 1
            await asyncio.wait_for(
                self.client.send_json(dict(type=event, session=self.id, seq=self.seq, turn=self.turn, **data)),
                3,
            )

    def interrupt(self):
        self.interrupted = True
        if self.chunk_worker:
            self.chunk_worker.cancel()
            self.chunk_worker = None
        while not self.chunk_queue.empty():
            try:
                self.chunk_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        if self.speaking:
            self.speaking.cancel()

    def _cancel_speculative(self):
        task = self._spec_task
        self._spec_task = None
        if task is not None and not task.done():
            task.cancel()

    async def _run_speculative_prep(self, partial_text: str) -> None:
        try:
            ctx = await run_in_threadpool(speculative_warm_context, partial_text)
            self._spec_context = ctx
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def transcripts(self, stt):
        onset = None
        while True:
            event = await receive(stt, 65)
            kind = event.get("event")
            if not kind:
                continue
            if kind == "session.end":
                raise VoiceError("unavailable")
            if kind == "vad.speech_start":
                onset = monotonic()
                if (
                    self.allow_interruptions
                    and self.speaking is not None
                    and not self.speaking.done()
                ):
                    self.interrupt()
                await self.emit("state.changed", state="transcribing")
            if kind not in ("transcript.partial", "transcript.final"):
                continue
            idx = event.get("utterance_idx", self.last_final + 1)
            if idx <= self.last_final:
                continue
            text = str(event.get("text") or "")
            if len(text) > 4096:
                raise VoiceError("turn_too_long")
            if kind == "transcript.partial":
                if onset is not None:
                    log.info("vad_to_interim_ms=%d", (monotonic() - onset) * 1000)
                    onset = None
                cleaned_partial = text.strip()
                if (
                    len(cleaned_partial.split()) >= 4
                    and cleaned_partial != self._last_spec_partial
                    and hasattr(self, "tasks")
                ):
                    self._last_spec_partial = cleaned_partial
                    self._cancel_speculative()
                    self._spec_task = self.tasks.create_task(self._run_speculative_prep(cleaned_partial))
                await self.emit(kind, text=text)
                continue
            self.last_final = idx
            self._cancel_speculative()
            self._last_spec_partial = ""
            if not text.strip():
                await self.emit("state.changed", state="listening")
                continue
            raw_conf = event.get("confidence")
            if raw_conf is None:
                raw_conf = event.get("language_probability")
            try:
                confidence = float(raw_conf) if raw_conf is not None else None
            except (TypeError, ValueError):
                confidence = None
            quality = assess_transcript_quality(text, confidence=confidence)
            if quality["hallucination_filtered"]:
                log.info("stt_silence_hallucination_filtered")
                await self.emit("state.changed", state="listening")
                continue
            correction = correct_transcript_guarded(text, language=self.detected)
            self.interrupt()
            self.interrupted = False
            self.last_chunk_idx = -1
            self.turn += 1
            self.detected = locale(event.get("language") or "", self.detected)
            await self.emit(
                kind,
                text=correction["corrected"],
                verbatim_transcript=correction["verbatim"],
                corrected_transcript=correction["corrected"],
                correction_applied=correction["changed"],
                needs_clarification=quality["needs_clarification"],
                clarification_reason=quality["reason"],
                language=self.detected,
            )

    async def _run_chunk_worker(self, turn: int) -> None:
        """Synthesize streamed phrase/sentence chunks strictly in order via Gemini TTS."""
        try:
            while True:
                clauses, tag, gen, is_final = await self.chunk_queue.get()
                if self.interrupted or turn != self.turn:
                    continue
                if clauses:
                    await self.speak(clauses, tag, gen, emit_end=is_final)
                elif is_final:
                    await self.emit("audio.end", generation=gen)
        except asyncio.CancelledError:
            pass

    async def speak(self, clauses, tag, generation, *, emit_end: bool = True):
        sent = 0
        start = monotonic()
        app_settings = get_settings()
        try:
            for voice in VOICES[tag]:
                size = sum(map(len, clauses))
                self.usage.reserve(chars=size)
                self.chars += size
                try:
                    async with asyncio.timeout(35):
                        if synthesis is _DEFAULT_SYNTHESIS:
                            stream = synthesis(
                                self.key,
                                tag,
                                voice,
                                clauses,
                                model=app_settings.gemini_tts_model,
                                fallback_model=app_settings.gemini_tts_fallback_model,
                            )
                        else:
                            stream = synthesis(self.key, tag, voice, clauses)
                        async for block in stream:
                            if not sent:
                                log.info(
                                    "tts_first_pcm_ms=%d lang=%s voice=%s",
                                    (monotonic() - start) * 1000,
                                    tag,
                                    voice,
                                )
                            sent += len(block)
                            if sent > CONFIG.rate * 2 * 40:
                                raise VoiceError("turn_too_long")
                            for offset in range(0, len(block), 8192):
                                await self.emit(
                                    "audio.chunk",
                                    generation=generation,
                                    pcm=base64.b64encode(block[offset : offset + 8192]).decode(),
                                )
                    self.interrupted = False
                    if emit_end:
                        await self.emit("audio.end", generation=generation)
                    return
                except VoiceError as exc:
                    log.warning("tts_attempt_error code=%s lang=%s voice=%s sent=%d", exc.code, tag, voice, sent)
                    if sent or exc.code not in ("speaker", "empty"):
                        raise
            raise VoiceError("speaker")
        except (VoiceError, TimeoutError) as exc:
            self.errors += 1
            code = getattr(exc, "code", "timeout")
            log.warning("tts_error code=%s lang=%s sent=%d", code, tag, sent)
            await self.emit("audio.error", generation=generation, code=code)

    async def control(self, data):
        if data.get("session") != self.id or data.get("seq") != self.in_seq + 1:
            raise VoiceError("sequence")
        self.in_seq += 1
        kind = data.get("type")
        if kind == "session.stop":
            return False
        if kind == "language.set":
            self.detected = locale(str(data.get("language") or ""), self.detected)
            return True
        if kind == "settings.update":
            if "allow_interruptions" in data:
                self.allow_interruptions = bool(data["allow_interruptions"])
            if "pause_ms" in data:
                self.silence_ms = clamp_silence_ms(data.get("pause_ms"), self.silence_ms)
                if self._stt is not None:
                    try:
                        await asyncio.wait_for(
                            self._stt.send(
                                json.dumps(
                                    {
                                        "event": "config.update",
                                        "silence_duration_ms": self.silence_ms,
                                    }
                                )
                            ),
                            2,
                        )
                    except Exception:
                        pass
            return True
        if kind == "playback.interrupt":
            self.interrupt()
        elif kind == "assistant.chunk":
            if not self.turn or self.interrupted or data.get("turn") != self.turn:
                return True
            try:
                chunk_idx = int(data.get("chunk_idx", -1))
            except (TypeError, ValueError):
                raise VoiceError("protocol") from None
            if chunk_idx <= self.last_chunk_idx:
                return True
            is_final = bool(data.get("final", False))
            text = str(data.get("text") or "")
            if len(text) > 1024:
                raise VoiceError("invalid_text")
            clauses = speakable(text) if text.strip() else []
            if not clauses and not is_final:
                return True
            self.last_chunk_idx = chunk_idx
            self.generation = self.turn
            tag = locale(str(data.get("language")), self.detected)
            if self.chunk_worker is None or self.chunk_worker.done():
                self.chunk_worker = self.tasks.create_task(self._run_chunk_worker(self.turn))
            if self.chunk_queue.full():
                raise VoiceError("backpressure")
            self.chunk_queue.put_nowait((clauses, tag, self.turn, is_final))
        elif kind == "assistant.final":
            if (
                not self.turn
                or self.interrupted
                or data.get("turn") != self.turn
                or self.generation >= self.turn
            ):
                return True
            self.generation = self.turn
            text = data.get("text")
            if not isinstance(text, str) or len(text) > 4096:
                raise VoiceError("invalid_text")
            clauses = speakable(text)
            if not clauses:
                await self.emit("audio.error", generation=self.turn, code="unsafe_text")
            else:
                tag = locale(str(data.get("language")), self.detected)
                self.speaking = self.tasks.create_task(self.speak(clauses, tag, self.turn))
        else:
            raise VoiceError("protocol")
        return True

    async def read_client(self, *, playback_only=False):
        while True:
            msg = await self.client.receive()
            if msg["type"] == "websocket.disconnect":
                return
            raw = msg.get("bytes")
            if raw is not None:
                if playback_only:
                    raise VoiceError("invalid_frame")
                # Accept both 20 ms (640 B + 4 B seq = 644 B) and legacy 40 ms (1284 B) PCM16 frames.
                if len(raw) not in (644, 1284) or int.from_bytes(raw[:4], "big") != self.in_seq + 1:
                    raise VoiceError("invalid_frame")
                payload_len = len(raw) - 4
                self.in_seq += 1
                self.bytes += payload_len
                self._bytes_since_ack += payload_len
                if self.bytes > (monotonic() - self.started + 2) * CONFIG.rate * 2:
                    raise VoiceError("rate_limit")
                self.usage.reserve(pcm=payload_len)
                if self.frames.full():
                    raise VoiceError("backpressure")
                self.frames.put_nowait(raw[4:])
                if self._bytes_since_ack >= 10240:
                    self._bytes_since_ack = 0
                    await self.emit("audio.ack", accepted=self.in_seq)
            else:
                self.controls += 1
                value = msg.get("text") or ""
                if len(value) > 8192 or self.controls > 180:
                    raise VoiceError("rate_limit")
                try:
                    data = json.loads(value)
                except (ValueError, RecursionError):
                    raise VoiceError("protocol") from None
                if not isinstance(data, dict):
                    raise VoiceError("protocol")
                if not await self.control(data):
                    return

    async def send_audio(self, stt):
        while True:
            try:
                frame = await asyncio.wait_for(self.frames.get(), 25)
            except TimeoutError:
                frame = '{"event":"ping"}'
            await asyncio.wait_for(stt.send(frame), 3)

    async def playback_only(self):
        """Read an existing chat answer via Gemini TTS without opening a live STT stream."""
        self.turn = 1
        await self.emit("session.ready", rate=CONFIG.rate, codec="linear16")
        try:
            async with asyncio.TaskGroup() as self.tasks:
                await self.read_client(playback_only=True)
                self.interrupt()
        except ExceptionGroup as group:
            raise group.exceptions[0] from None
        finally:
            log.info("playback_chars=%d errors=%d", self.chars, self.errors)

    async def run(self):
        try:
            factory = self._recognition_factory or recognition
            ctx = (
                factory(
                    self.key,
                    language_code=self.speech_lang,
                    keyterms=self.keyterms,
                    silence_ms=self.silence_ms,
                )
                if factory is _DEFAULT_RECOGNITION
                else factory(self.key)
            )
            log.info(
                "stt_session_start framework=%s provider=%s lang=%s keyterms=%d silence_ms=%d allow_interrupt=%s",
                CONFIG.framework,
                CONFIG.provider,
                self.speech_lang,
                len(self.keyterms or ()),
                self.silence_ms,
                self.allow_interruptions,
            )
            async with ctx as stt:
                self._stt = stt
                await self.emit("session.ready", rate=CONFIG.rate, codec="linear16")
                async with asyncio.TaskGroup() as self.tasks:
                    send = self.tasks.create_task(self.send_audio(stt))
                    listen = self.tasks.create_task(self.transcripts(stt))
                    await self.read_client()
                    self.interrupt()
                    send.cancel()
                    listen.cancel()
        except ExceptionGroup as group:
            raise group.exceptions[0] from None
        finally:
            self._stt = None
            self._cancel_speculative()
            self.interrupt()
            log.info(
                "session_audio_s=%.2f tts_chars=%d turns=%d synthesis_errors=%d",
                self.bytes / (2 * CONFIG.rate),
                self.chars,
                self.turn,
                self.errors,
            )
