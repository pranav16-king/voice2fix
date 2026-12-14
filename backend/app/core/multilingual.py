"""Stateless spoken language detection (EN / MR / HI) via script + grammar markers + langdetect."""

from __future__ import annotations

import logging
import re

from langdetect import DetectorFactory, detect

DetectorFactory.seed = 42
logger = logging.getLogger("voice2fix.multilingual")

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[a-zA-Z]+")

# Minimal grammatical copula/pronoun distinguishers for short Devanagari & Romanized text
# where statistical langdetect needs disambiguation between Marathi and Hindi.
_MR_GRAMMAR = frozenset({"आहे", "आहेत", "नाही", "नाहीत", "झाले", "झाली", "माझी", "माझा", "माझ्या", "तुम्ही", "कृपया", "जवळ"})
_HI_GRAMMAR = frozenset({"है", "हैं", "नहीं", "मेरा", "मेरी", "मेरे", "रहा", "रही", "रहे", "गया", "गई", "कृपया", "की", "के"})
_MR_ROMAN_GRAMMAR = frozenset({"aahe", "ahe", "aahet", "nahi", "nahit", "majha", "majhi", "majhya", "krupaya", "zhale", "futli"})
_HI_ROMAN_GRAMMAR = frozenset({"hai", "hain", "nahin", "nhi", "mera", "meri", "mere", "raha", "rahi", "rahe", "gaya", "gayi", "ki", "ke"})


def detect_spoken_language(text: str, hint: str | None = None) -> str:
    """Detect Marathi (mr), Hindi (hi), or English (en) without hardcoded domain wordlists."""
    h = hint.strip().lower() if hint and hint.strip().lower() in {"en", "mr", "hi"} else "en"
    raw = (text or "").strip()
    if not raw:
        return h

    if _DEVANAGARI_RE.search(raw):
        tokens = set(re.findall(r"[\u0900-\u097F]+", raw))
        mr_score = len(tokens & _MR_GRAMMAR) * 2 + (3 if any(ch in raw for ch in ("ळ", "ऱ", "ॲ", "ऑ")) else 0)
        hi_score = len(tokens & _HI_GRAMMAR) * 2 + (2 if any(ch in raw for ch in ("ड़", "ढ़", "क़", "ख़")) else 0)
        if mr_score > hi_score:
            return "mr"
        if hi_score > mr_score:
            return "hi"
        try:
            ld = detect(raw)
            if ld in {"mr", "hi"}:
                return ld
        except Exception:
            pass
        return h if h in {"mr", "hi"} else "hi"

    words = {w.lower() for w in _LATIN_WORD_RE.findall(raw)}
    mr_roman = len(words & _MR_ROMAN_GRAMMAR)
    hi_roman = len(words & _HI_ROMAN_GRAMMAR)
    if mr_roman > hi_roman:
        return "mr"
    if hi_roman > mr_roman:
        return "hi"

    if len(words) >= 4:
        try:
            ld = detect(raw)
            if ld in {"mr", "hi"} and h == ld:
                return ld
        except Exception:
            pass
    return h


def enrich_english_for_classification(text_en: str, _original_text: str) -> str:
    """Return normalized English text cleanly without hardcoded synonym maps."""
    return (text_en or "").strip()
