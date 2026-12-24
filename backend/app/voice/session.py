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

from . import sarvam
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
    pcm16_to_wav,
    speakable,
    stream_tts_pcm,
    transcribe_audio_with_meta,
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
        self._vad = None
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
        # Load Silero ONNX model off the asyncio loop concurrently with Gemini Live handshake.
        vad_task = asyncio.create_task(run_in_threadpool(create_silero_vad, self._silence_ms))
        last_err: VoiceError | None = None
        for idx, model_name in enumerate(models):
            cm = client.aio.live.connect(model=model_name, config=cfg)
            try:
                live_session = await asyncio.wait_for(cm.__aenter__(), timeout=6.0)
                if self._vad is None:
                    self._vad = await vad_task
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
        if not vad_task.done():
            vad_task.cancel()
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
            await asyncio.sleep(0.15)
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
                            # Guard against providers sending cumulative vs incremental text.
                            stripped_chunk = chunk.strip()
                            stripped_buf = self._text_buf.strip()
                            if stripped_buf and stripped_chunk.startswith(stripped_buf):
                                self._text_buf = chunk
                            elif stripped_buf and stripped_chunk == stripped_buf:
                                pass
                            else:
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
                    if self._vad is not None:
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
        if self._vad is None:
            self._vad = await run_in_threadpool(create_silero_vad, self._silence_ms)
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


class _WhisperSileroSttBridge:
    """Silero ONNX VAD + Groq whisper-large-v3 bridge for /api/voice/live fallback.

    Enables full duplex Android audio (AEC/NS/AGC + Silero VAD + pre-roll +
    Whisper v3 accuracy + confidence/hallucination filtering) when GEMINI_API_KEY
    is not configured on the host.
    """

    def __init__(
        self,
        groq_keys: Sequence[str],
        *,
        language_code: str = "auto",
        keyterms: Sequence[str] | None = None,
        silence_ms: int | None = None,
    ):
        self._groq_keys = tuple(groq_keys)
        self._lang = recognition_locale(language_code)
        self._terms = normalize_keyterms(keyterms)
        self._silence_ms = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
        self._vad = None
        self._vad_buf = bytearray()
        self._preroll = bytearray()
        self._preroll_max = int(CONFIG.rate * 2 * CONFIG.preroll_secs)
        self._utterance = bytearray()
        self._speaking = False
        self._speech_bytes = 0
        self._max_utterance_bytes = CONFIG.rate * 2 * 28
        self._min_speech_bytes = int(CONFIG.rate * 2 * 0.28)
        self._events: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=128)
        self._stt_tasks: set[asyncio.Task] = set()
        self._utterance_idx = 0
        self._closed = False

    async def start(self) -> None:
        if not self._groq_keys:
            raise VoiceError("disabled")
        self._vad = await run_in_threadpool(create_silero_vad, self._silence_ms)
        log.info("whisper_silero_stt_started lang=%s silence_ms=%d", self._lang, self._silence_ms)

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

    async def _finalize_pcm(self, pcm: bytes, idx: int) -> None:
        if self._closed or len(pcm) < self._min_speech_bytes:
            return
        try:
            wav_bytes = pcm16_to_wav(pcm, CONFIG.rate)
            meta = await transcribe_audio_with_meta(
                "",
                wav_bytes,
                filename=f"utt-{idx}.wav",
                content_type="audio/wav",
                language_code=self._lang,
                keyterms=self._terms,
                groq_keys=self._groq_keys,
            )
            if self._closed:
                return
            text = str(meta.get("transcript") or "").strip()
            if not text:
                self._enqueue_event({"event": "state.changed", "state": "listening"})
                return
            self._enqueue_event(
                {
                    "event": "transcript.final",
                    "utterance_idx": idx,
                    "text": text,
                    "language": str(meta.get("language_code") or "en-IN"),
                    "confidence": meta.get("confidence"),
                    "no_speech_prob": meta.get("no_speech_prob"),
                }
            )
        except VoiceError as exc:
            log.warning("whisper_silero_stt_error code=%s", exc.code)
            if not self._closed:
                self._enqueue_event({"event": "error", "code": exc.code})
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.warning("whisper_silero_stt_unexpected type=%s", type(exc).__name__)
            if not self._closed:
                self._enqueue_event({"event": "state.changed", "state": "listening"})

    def _flush_utterance(self) -> None:
        if not self._utterance:
            self._speaking = False
            self._speech_bytes = 0
            return
        pcm = bytes(self._utterance)
        speech_bytes = self._speech_bytes
        self._utterance.clear()
        self._speaking = False
        self._speech_bytes = 0
        if speech_bytes < self._min_speech_bytes:
            return
        idx = self._utterance_idx
        self._utterance_idx += 1
        task = asyncio.create_task(self._finalize_pcm(pcm, idx))
        self._stt_tasks.add(task)
        task.add_done_callback(self._stt_tasks.discard)

    async def send(self, frame: bytes | str) -> None:
        if self._closed:
            raise VoiceError("unavailable")
        if isinstance(frame, str):
            try:
                ctrl = json.loads(frame)
            except ValueError:
                return
            if isinstance(ctrl, dict) and ctrl.get("event") == "config.update":
                if "silence_duration_ms" in ctrl:
                    self._silence_ms = clamp_silence_ms(ctrl.get("silence_duration_ms"), self._silence_ms)
                    if self._vad is not None:
                        self._vad.set_params(
                            VADParams(
                                confidence=CONFIG.vad_confidence,
                                start_secs=CONFIG.vad_start_secs,
                                stop_secs=max(0.5, min(3.0, self._silence_ms / 1000.0)),
                                min_volume=CONFIG.vad_min_volume,
                            )
                        )
            return

        if self._vad is None:
            self._vad = await run_in_threadpool(create_silero_vad, self._silence_ms)
        self._vad_buf.extend(frame)
        while len(self._vad_buf) >= _SILERO_CHUNK_BYTES:
            window = bytes(self._vad_buf[:_SILERO_CHUNK_BYTES])
            del self._vad_buf[:_SILERO_CHUNK_BYTES]
            state = await self._vad.analyze_audio(window)
            if state == VADState.SPEAKING:
                if not self._speaking:
                    self._speaking = True
                    self._utterance.clear()
                    self._utterance.extend(self._preroll)
                    self._preroll.clear()
                    self._speech_bytes = 0
                    self._enqueue_event({"event": "vad.speech_start"})
                self._utterance.extend(window)
                self._speech_bytes += len(window)
                if len(self._utterance) >= self._max_utterance_bytes:
                    self._flush_utterance()
            elif state == VADState.STARTING:
                if self._speaking:
                    self._utterance.extend(window)
                else:
                    self._preroll.extend(window)
                    if len(self._preroll) > self._preroll_max:
                        del self._preroll[: len(self._preroll) - self._preroll_max]
            elif state == VADState.STOPPING:
                if self._speaking:
                    self._utterance.extend(window)
            else:
                if self._speaking:
                    self._flush_utterance()
                else:
                    self._preroll.extend(window)
                    if len(self._preroll) > self._preroll_max:
                        del self._preroll[: len(self._preroll) - self._preroll_max]

    async def recv(self) -> str:
        event = await self._events.get()
        if event is None:
            return '{"event":"session.end"}'
        return json.dumps(event, ensure_ascii=False)

    async def close(self) -> None:
        self._closed = True
        for task in list(self._stt_tasks):
            task.cancel()
        self._stt_tasks.clear()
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
    groq_keys: Sequence[str] = (),
):
    """Open a Silero VAD + Gemini Live bridge, or Silero VAD + Whisper v3 fallback."""
    if (key or "").strip():
        bridge = _GeminiLiveSttBridge(
            key,
            language_code=language_code,
            keyterms=keyterms,
            silence_ms=silence_ms,
        )
    else:
        bridge = _WhisperSileroSttBridge(
            groq_keys,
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
        groq_keys: tuple[str, ...] = (),
        recognition_factory=None,
        sarvam_key: str = "",
        playback_rate: int = 16000,
    ):
        self.client, self.key, self.usage = client, key, usage
        self.groq_keys = tuple(groq_keys)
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
        self.sarvam_key = sarvam_key
        self.playback_rate = 24000 if sarvam_key and playback_rate == 24000 else 16000
        self.provider = "sarvam" if sarvam_key else ("gemini" if key else "groq_whisper")
        self.playback_active = False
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
        echo = False
        while True:
            event = await receive(stt, 65)
            kind = event.get("event")
            if not kind:
                continue
            if kind == "session.end":
                raise VoiceError("unavailable")
            if kind == "vad.speech_start":
                echo = self.playback_active and not self.allow_interruptions
                if echo:
                    continue
                onset = monotonic()
                if (
                    self.allow_interruptions
                    and any(task is not None and not task.done() for task in (self.speaking, self.chunk_worker))
                ):
                    self.interrupt()
                await self.emit("state.changed", state="transcribing")
            if kind not in ("transcript.partial", "transcript.final"):
                continue
            if echo or (self.playback_active and not self.allow_interruptions):
                if kind == "transcript.final":
                    echo = False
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
            try:
                confidence = float(raw_conf) if raw_conf is not None else None
            except (TypeError, ValueError):
                confidence = None
            raw_nsp = event.get("no_speech_prob")
            try:
                no_speech_prob = float(raw_nsp) if raw_nsp is not None else None
            except (TypeError, ValueError):
                no_speech_prob = None
            quality = assess_transcript_quality(text, confidence=confidence, no_speech_prob=no_speech_prob)
            if quality["hallucination_filtered"]:
                log.info("stt_silence_hallucination_filtered")
                await self.emit("state.changed", state="listening")
                continue
            language = sarvam.final_language(event, self.speech_lang) if self.sarvam_key else event.get("language")
            self.detected = locale(language or "", self.detected)
            correction = correct_transcript_guarded(text, language=self.detected)
            self.interrupt()
            self.interrupted = False
            self.last_chunk_idx = -1
            self.turn += 1
            log.info("stt_final provider=%s lang=%s corrected=%s clarification=%s",
                     self.provider, self.detected, correction["changed"], quality["needs_clarification"])
            await self.emit(
                kind,
                text=correction["corrected"],
                verbatim_transcript=correction["verbatim"],
                corrected_transcript=correction["corrected"],
                correction_applied=correction["changed"],
                needs_clarification=quality["needs_clarification"],
                clarification_reason=quality["reason"],
                confidence=confidence,
                language=self.detected,
            )

    async def _run_chunk_worker(self, turn: int) -> None:
        """Synthesize streamed phrase/sentence chunks strictly in order with 1-ahead prefetch."""
        prefetch_task: asyncio.Task[bytes] | None = None
        prefetch_item: tuple[list[str], str, int, bool] | None = None
        app_settings = get_settings()

        def _start_prefetch(item: tuple[list[str], str, int, bool]) -> asyncio.Task[bytes] | None:
            cls_list, item_tag, _gen, _fin = item
            if (
                not cls_list
                or self.sarvam_key
                or synthesis is not _DEFAULT_SYNTHESIS
                or getattr(self.speak, "__func__", None) is not Session.speak
            ):
                return None

            async def _fetch_all() -> bytes:
                buf = bytearray()
                async for block in synthesis(
                    self.key,
                    item_tag,
                    VOICES[item_tag][0],
                    cls_list,
                    model=app_settings.gemini_tts_model,
                    fallback_model=app_settings.gemini_tts_fallback_model,
                ):
                    buf.extend(block)
                return bytes(buf)

            return asyncio.create_task(_fetch_all())

        try:
            while True:
                if prefetch_item is not None:
                    clauses, tag, gen, is_final = prefetch_item
                    ready_task = prefetch_task
                    prefetch_item = None
                    prefetch_task = None
                else:
                    clauses, tag, gen, is_final = await self.chunk_queue.get()
                    ready_task = None
                if self.interrupted or turn != self.turn:
                    if ready_task is not None and not ready_task.done():
                        ready_task.cancel()
                    continue
                # Immediately kick off TTS prefetch for the next queued sentence while current plays.
                if not self.chunk_queue.empty() and prefetch_item is None:
                    try:
                        nxt = self.chunk_queue.get_nowait()
                        prefetch_item = nxt
                        prefetch_task = _start_prefetch(nxt)
                    except asyncio.QueueEmpty:
                        pass
                if ready_task is not None:
                    try:
                        size = sum(map(len, clauses))
                        self.usage.reserve(chars=size)
                        self.chars += size
                        pcm = await asyncio.wait_for(ready_task, timeout=35)
                        if self.interrupted or turn != self.turn:
                            continue
                        if pcm:
                            for offset in range(0, len(pcm), 8192):
                                await self.emit(
                                    "audio.chunk",
                                    generation=gen,
                                    pcm=base64.b64encode(pcm[offset : offset + 8192]).decode(),
                                )
                            self.interrupted = False
                            if is_final:
                                await self.emit("audio.end", generation=gen)
                            continue
                    except Exception:
                        # Fall back cleanly to standard speak() path for error reporting/voice fallback.
                        pass
                if clauses:
                    await self.speak(clauses, tag, gen, emit_end=is_final)
                elif is_final:
                    await self.emit("audio.end", generation=gen)
        except asyncio.CancelledError:
            pass
        finally:
            if prefetch_task is not None and not prefetch_task.done():
                prefetch_task.cancel()

    async def speak(self, clauses, tag, generation, *, emit_end: bool = True):
        sent = 0
        start = monotonic()
        app_settings = get_settings()
        if not self.sarvam_key and not (self.key or "").strip() and synthesis is _DEFAULT_SYNTHESIS:
            await self.emit("audio.error", generation=generation, code="disabled")
            return
        try:
            for voice in (sarvam.SPEAKERS if self.sarvam_key else VOICES)[tag]:
                size = sum(map(len, clauses))
                self.usage.reserve(chars=size)
                self.chars += size
                try:
                    async with asyncio.timeout(35):
                        if self.sarvam_key:
                            stream = sarvam.synthesize(self.sarvam_key, tag, voice, clauses, self.playback_rate)
                        elif synthesis is _DEFAULT_SYNTHESIS:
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
                            if sent > self.playback_rate * 2 * 40:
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
            self.speech_lang = recognition_locale(str(data.get("language") or "auto"))
            self.detected = locale(self.speech_lang, self.detected)
            if self.sarvam_key and self._stt is not None:
                await asyncio.wait_for(self._stt.send(json.dumps({
                    "event": "config.update", "language_code": self.speech_lang,
                })), 2)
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
        if kind == "playback.state":
            if data.get("turn") == self.turn:
                self.playback_active = data.get("active") is True
            return True
        if kind == "playback.interrupt":
            self.playback_active = False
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
        """Read an existing chat answer without opening a live STT stream."""
        self.turn = 1
        await self.emit("session.ready", rate=CONFIG.rate, codec="linear16",
                                provider=self.provider, playback_rate=self.playback_rate)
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
            ctx = sarvam.recognition(
                self.sarvam_key, self.speech_lang, self.keyterms, self.silence_ms
            ) if self.sarvam_key else (
                factory(
                    self.key,
                    language_code=self.speech_lang,
                    keyterms=self.keyterms,
                    silence_ms=self.silence_ms,
                    groq_keys=self.groq_keys,
                )
                if factory is _DEFAULT_RECOGNITION
                else factory(self.key)
            )
            log.info(
                "stt_session_start framework=%s provider=%s lang=%s keyterms=%d silence_ms=%d allow_interrupt=%s",
                "websocket" if self.sarvam_key else CONFIG.framework,
                self.provider,
                self.speech_lang,
                len(self.keyterms or ()),
                self.silence_ms,
                self.allow_interruptions,
            )
            async with ctx as stt:
                self._stt = stt
                await self.emit("session.ready", rate=CONFIG.rate, codec="linear16",
                                provider=self.provider, playback_rate=self.playback_rate)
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
