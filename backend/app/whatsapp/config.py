"""Green API WhatsApp configuration, phone normalization, and Nanded geo lookup helpers."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

_PLACES_PATH = Path(__file__).resolve().parents[1] / "core" / "places.json"
_places_cache: list[tuple[str, float, float]] | None = None
_DIGIT_RE = re.compile(r"\D+")


def normalize_phone_digits(raw: str | None) -> str:
    """Normalize phone/chatId strings into canonical digits (defaults 10-digit numbers to India +91)."""
    text = str(raw or "").strip()
    if "@" in text:
        text = text.split("@", 1)[0]
    digits = _DIGIT_RE.sub("", text)
    if len(digits) == 10:
        return f"91{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"91{digits[1:]}"
    return digits


def to_chat_id(raw: str | None) -> str | None:
    """Convert phone number or chatId to Green API individual chatId (<digits>@c.us)."""
    text = str(raw or "").strip()
    if text.endswith("@g.us"):
        return None  # Ignore group chats for private citizen grievance intake
    digits = normalize_phone_digits(text)
    if len(digits) < 10 or len(digits) > 15:
        return None
    return f"{digits}@c.us"


def phone_variants(raw: str | None) -> list[str]:
    """Return common stored formats for matching an existing citizen's mobile_number."""
    digits = normalize_phone_digits(raw)
    if not digits:
        return []
    variants: list[str] = [digits, f"+{digits}"]
    if digits.startswith("91") and len(digits) == 12:
        last10 = digits[2:]
        variants.extend([last10, f"0{last10}", f"+91 {last10}", f"+91-{last10}"])
    return list(dict.fromkeys(variants))


def mask_chat_id(chat_id: str | None) -> str:
    """Return PII-safe masked representation of a WhatsApp chatId for logs."""
    digits = normalize_phone_digits(chat_id)
    if len(digits) <= 4:
        return "****"
    return f"***{digits[-4:]}"


def _load_places() -> list[tuple[str, float, float]]:
    global _places_cache
    if _places_cache is not None:
        return _places_cache
    entries: list[tuple[str, float, float]] = []
    if _PLACES_PATH.is_file():
        try:
            raw = json.loads(_PLACES_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, list) and len(item) >= 3:
                        entries.append((str(item[0]).strip(), float(item[1]), float(item[2])))
        except Exception:
            entries = []
    _places_cache = entries
    return entries


def nearest_nanded_taluka(lat: float, lng: float) -> tuple[str | None, float | None]:
    """Find the closest Nanded taluka centroid using Haversine distance (km)."""
    places = _load_places()
    if not places:
        return None, None
    best_name: str | None = None
    best_km = float("inf")
    rlat = math.radians(lat)
    rlng = math.radians(lng)
    for name, plat, plng in places:
        dlat = math.radians(plat) - rlat
        dlng = math.radians(plng) - rlng
        a = math.sin(dlat / 2) ** 2 + math.cos(rlat) * math.cos(math.radians(plat)) * math.sin(dlng / 2) ** 2
        km = 6371.0 * 2.0 * math.asin(min(1.0, math.sqrt(a)))
        if km < best_km:
            best_km = km
            best_name = name
    if best_name is None or best_km > 120.0:
        return None, None
    return best_name, round(best_km, 2)
