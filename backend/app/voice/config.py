"""Server-owned voice rollout, Pipecat + Gemini Live/STT/TTS, and Silero VAD config."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

PRIMARY_VOICE = "Aoede"
FALLBACK_VOICE = "Kore"

# Consistent multilingual Gemini prebuilt voices across supported Indian locales.
VOICES: dict[str, tuple[str, ...]] = {
    "hi-IN": (PRIMARY_VOICE, FALLBACK_VOICE),
    "mr-IN": (PRIMARY_VOICE, FALLBACK_VOICE),
    "en-IN": (PRIMARY_VOICE, FALLBACK_VOICE),
}

# Bounded civic keyterm list injected into STT/Live instructions.
MAX_KEYTERMS = 50
MAX_KEYTERM_LEN = 64

DEFAULT_KEYTERMS: tuple[str, ...] = (
    "Nanded",
    "नांदेड",
    "महानगरपालिका",
    "पाणीपुरवठा",
    "ग्रामपंचायत",
    "वीजपुरवठा",
    "महावितरण",
    "रस्त्यावर खड्डे",
    "पाणी गळती",
    "कचरा गाडी",
    "गटार",
    "Street Light",
    "Drainage",
    "Water Leakage",
    "Public Works Department",
    "taluka",
    "ward",
    "grievance",
)


def locale(preference: str, detected: str = "", fallback: str = "en-IN") -> str:
    """Resolve a supported BCP-47 Indian locale tag (mr-IN, hi-IN, en-IN)."""
    for code in (preference, detected, fallback):
        raw = str(code or "").strip().lower()
        if not raw or raw in ("auto", "unknown", "none"):
            continue
        tag = raw.split("-")[0] + "-IN"
        if tag in VOICES:
            return tag
    return "en-IN"


def recognition_locale(preference: str | None) -> str:
    """Return explicit BCP-47 locale for recognition, or 'auto' when unset/auto."""
    raw = (preference or "").strip().lower()
    if not raw or raw in ("auto", "unknown"):
        return "auto"
    tag = raw.split("-")[0] + "-IN"
    return tag if tag in VOICES else "auto"


def clamp_silence_ms(raw_ms: int | None, default_ms: int = 1000) -> int:
    """Clamp VAD end-of-turn silence window to safe operating bounds (500..3000 ms)."""
    if raw_ms is None:
        return default_ms
    try:
        return max(500, min(3000, int(raw_ms)))
    except (TypeError, ValueError):
        return default_ms


def normalize_keyterms(terms: Sequence[str] | None) -> tuple[str, ...]:
    """Deduplicate, trim, and bound keyterms to 50 terms / 64 chars each."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in terms or ():
        clean = " ".join(str(raw).split()).strip()
        if not clean or len(clean) < 2:
            continue
        if len(clean) > MAX_KEYTERM_LEN:
            clean = clean[:MAX_KEYTERM_LEN].strip()
        key = clean.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(clean)
        if len(out) >= MAX_KEYTERMS:
            break
    return tuple(out)


def parse_ice_servers(raw: str | None = None) -> tuple[str, ...]:
    """Parse comma-separated STUN/TURN URLs, dropping invalid schemes."""
    default = ("stun:stun.l.google.com:19302",)
    if not raw or not raw.strip():
        return default
    urls: list[str] = []
    for part in raw.split(","):
        url = part.strip()
        if url.lower().startswith(("stun:", "stuns:", "turn:", "turns:")):
            urls.append(url)
    return tuple(urls) if urls else default


@dataclass(frozen=True)
class VoiceConfig:
    enabled: bool = True
    pilot_users: frozenset[str] = frozenset()
    framework: str = "pipecat"
    provider: str = "gemini"
    live_model: str = "gemini-3.1-flash-live-preview"
    live_fallback_model: str = "gemini-3.8-live"
    tts_model: str = "gemini-3.8-flash-lite-tts"
    tts_fallback_model: str = "gemini-3.1-flash-tts-preview"
    stt_model: str = "gemini-3.5-flash-lite"
    voice_name: str = PRIMARY_VOICE
    rate: int = 16000
    silence_ms: int = 1000
    min_speech_ms: int = 180
    max_session_s: int = 300
    max_chars: int = 450
    vad_confidence: float = 0.6
    vad_start_secs: float = 0.16
    vad_min_volume: float = 0.35
    preroll_secs: float = 0.35

    def ice_servers(self, raw: str | None = None) -> tuple[str, ...]:
        return parse_ice_servers(raw)


CONFIG = VoiceConfig()
