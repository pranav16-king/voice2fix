"""Manual live smoke probe for Pipecat + Gemini Live/STT/TTS (zero hardcoded secrets).

Usage:
    GEMINI_API_KEY=... python scripts/voice_smoke.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.voice.config import CONFIG, PRIMARY_VOICE
from app.voice.provider import synthesize_wav, transcribe_audio_bytes


SAMPLES: list[tuple[str, str]] = [
    ("mr-IN", "नमस्कार, आमच्या भागात दोन दिवसांपासून पाणीपुरवठा बंद आहे."),
    ("hi-IN", "नमस्ते, हमारे क्षेत्र में सड़क पर स्ट्रीट लाइट खराब है।"),
    ("en-IN", "Hello, there is a water leakage near Shivaji Nagar in Nanded."),
]


async def main() -> None:
    s = get_settings()
    key = (s.gemini_api_key or "").strip()
    if not key:
        print("GEMINI_API_KEY is not configured; skipping live probe.")
        return
    for lang, text in SAMPLES:
        t0 = time.perf_counter()
        wav = await synthesize_wav(key, lang, s.gemini_voice_name or PRIMARY_VOICE, [text])
        tts_ms = round((time.perf_counter() - t0) * 1000)
        t1 = time.perf_counter()
        tx, det_lang, prov = await transcribe_audio_bytes(
            key,
            wav,
            filename="probe.wav",
            content_type="audio/wav",
            language_code=lang,
        )
        stt_ms = round((time.perf_counter() - t1) * 1000)
        print(f"[{lang}] tts={tts_ms}ms bytes={len(wav)} | stt={stt_ms}ms prov={prov} det={det_lang} | tx={tx!r}")
    print(f"Configured models: live={CONFIG.live_model} tts={CONFIG.tts_model} stt={CONFIG.stt_model}")


if __name__ == "__main__":
    asyncio.run(main())
