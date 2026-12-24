"""Sarvam realtime STT and streaming synthesis. No payload or header logging."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import wave
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

from app.core.multilingual import detect_language_with_confidence

from .config import CONFIG, clamp_silence_ms, normalize_keyterms, recognition_locale
from .provider import VoiceError, classify, pcm16_to_wav

STT = "saaras:v4"
TTS = "bulbul:v4-flash"
SPEAKERS = {
    "mr-IN": ("ishita_mr_conversational", "simran_hi_conversation"),
    "hi-IN": ("simran_hi_assistant", "ishita_enhi_customer"),
    "en-IN": ("simran_en_customer", "ishita_en_customer"),
}
log = logging.getLogger("voice2fix.voice.sarvam")
wire_log = logging.getLogger("voice2fix.voice.sarvam.socket")
wire_log.setLevel(logging.WARNING)


def final_language(event, preference):
    """On short auto turns the service may omit language and emit Latin script."""
    requested = recognition_locale(preference)
    if requested != "auto":
        return requested
    tag = recognition_locale(event.get("language"))
    if tag != "auto" and event.get("language_confidence") is not None:
        return tag
    if tag in ("auto", "en-IN"):
        lang, confidence = detect_language_with_confidence(str(event.get("text") or ""))
        if lang in {"mr", "hi"} and confidence >= 0.65:
            return recognition_locale(lang)
    return tag


def stt_url(language, terms, silence_ms):
    params = dict(
        model=STT, mode="transcribe", stream_type="fast", endpointing="vad",
        language_code=recognition_locale(language), encoding="linear16", sample_rate=CONFIG.rate,
        prefix_padding_ms=300, silence_duration_ms=clamp_silence_ms(silence_ms),
        min_speech_duration_ms=CONFIG.min_speech_ms,
    )
    if terms:
        params["keyterms"] = json.dumps(normalize_keyterms(terms), ensure_ascii=False)
    return "wss://api.sarvam.ai/speech-to-text-realtime/ws?" + urlencode(params)


@asynccontextmanager
async def connection(url, key):
    try:
        async with connect(url, additional_headers={"Api-Subscription-Key": key},
                           compression=None, open_timeout=5, close_timeout=1,
                           max_size=512_000, max_queue=12, proxy=None, logger=wire_log) as ws:
            yield ws
    except InvalidStatus as exc:
        raise VoiceError(classify(exc.response.status_code)) from None
    except ConnectionClosed as exc:
        reason = classify(exc.rcvd.reason) if exc.rcvd else "unavailable"
        if exc.rcvd and exc.rcvd.code == 1003:
            log.warning("sarvam_close=1003 credential_budget_or_rate_limit")
            if reason == "unavailable":
                reason = "provider_rejected"
        raise VoiceError(reason) from None
    except TimeoutError:
        raise VoiceError("timeout") from None
    except (OSError, WebSocketException):
        raise VoiceError("unavailable") from None


async def read_event(ws):
    try:
        msg = json.loads(await ws.recv())
    except (TypeError, ValueError):
        raise VoiceError("protocol") from None
    if not isinstance(msg, dict):
        raise VoiceError("protocol")
    if msg.get("event") == "error" or msg.get("type") == "error":
        code = classify(msg)
        log.warning("sarvam_error=%s", code)
        raise VoiceError(code)
    return msg


class Realtime:
    """Coalesce 20 ms or legacy 40 ms frames without dropping quiet samples."""
    def __init__(self, ws):
        self.ws = ws
        self.buffer = bytearray()
        self.lock = asyncio.Lock()

    async def recv(self):
        return await read_event(self.ws)

    async def send(self, frame):
        async with self.lock:
            if isinstance(frame, bytes):
                self.buffer.extend(frame)
                while len(self.buffer) >= 3200:
                    await self.ws.send(bytes(self.buffer[:3200]))
                    del self.buffer[:3200]
            else:
                if self.buffer:
                    await self.ws.send(bytes(self.buffer))
                    self.buffer.clear()
                await self.ws.send(frame)


@asynccontextmanager
async def recognition(key, language, terms, silence_ms):
    async with connection(stt_url(language, terms, silence_ms), key) as ws:
        if (await asyncio.wait_for(read_event(ws), 5)).get("event") != "session.begin":
            raise VoiceError("protocol")
        stream = Realtime(ws)
        yield stream
        # Drain the session gracefully, with a short bound after client disconnect.
        try:
            async with asyncio.timeout(1.5):
                await stream.send('{"event":"end"}')
                while (await stream.recv()).get("event") != "session.end":
                    pass
        except (TimeoutError, ConnectionClosed):
            pass


async def transcribe_wav(key, audio, language, terms):
    """Use the same recognizer for the web client's bounded mono WAV turns."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as clip:
            if (clip.getframerate(), clip.getsampwidth(), clip.getnchannels()) != (16000, 2, 1):
                raise VoiceError("configuration")
            if clip.getnframes() > 35 * 16000:
                raise VoiceError("turn_too_long")
            pcm = clip.readframes(clip.getnframes())
            if not pcm or len(pcm) != 2 * clip.getnframes():
                raise VoiceError("configuration")
    except (EOFError, wave.Error, ValueError):
        raise VoiceError("configuration") from None
    parts = []
    detected = recognition_locale(language)
    try:
        async with asyncio.timeout(25):
            async with connection(stt_url(language, terms, 1000), key) as ws:
                if (await read_event(ws)).get("event") != "session.begin":
                    raise VoiceError("protocol")
                stream = Realtime(ws)
                await stream.send(pcm)
                await stream.send('{"event":"end"}')
                while True:
                    msg = await stream.recv()
                    if msg.get("event") == "session.end":
                        break
                    if msg.get("event") == "transcript.final":
                        parts.append(str(msg.get("text") or ""))
                        detected = final_language(msg, language)
    except TimeoutError:
        raise VoiceError("timeout") from None
    return " ".join(parts).strip(), detected


async def synthesize(key, language, speaker, clauses, rate):
    url = "wss://api.sarvam.ai/text-to-speech/ws?" + urlencode(
        dict(model=TTS, send_completion_event="true"))
    async with connection(url, key) as ws:
        await ws.send(json.dumps({"type": "config", "data": {
            "language_code": language, "speaker": speaker, "speech_sample_rate": rate,
            "output_audio_codec": "linear16", "pace": 1.0,
        }}))
        for text in clauses:
            await ws.send(json.dumps({"type": "text", "data": {"text": text}}))
            await ws.send('{"type":"flush"}')
            heard = False
            while True:
                msg = await asyncio.wait_for(read_event(ws), 10)
                data = msg.get("data") or {}
                if not isinstance(data, dict):
                    raise VoiceError("protocol")
                if msg.get("type") == "event" and data.get("event_type") == "final":
                    if not heard:
                        raise VoiceError("empty")
                    break
                if msg.get("type") == "audio":
                    try:
                        pcm = base64.b64decode(data["audio"], validate=True)
                    except (KeyError, ValueError, TypeError):
                        raise VoiceError("protocol") from None
                    if not pcm or len(pcm) % 2 or pcm.startswith(b"RIFF"):
                        raise VoiceError("codec")
                    heard = True
                    yield pcm


async def wav(key, language, speaker, clauses):
    data = bytearray()
    try:
        async with asyncio.timeout(35):
            async for piece in synthesize(key, language, speaker, clauses, 24000):
                data.extend(piece)
                if len(data) > 24000 * 2 * 40:
                    raise VoiceError("turn_too_long")
    except TimeoutError:
        raise VoiceError("timeout") from None
    return pcm16_to_wav(bytes(data), 24000)
