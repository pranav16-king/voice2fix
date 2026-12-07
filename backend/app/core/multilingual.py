"""Pure stateless multilingual language detection and civic term normalization (EN / MR / HI)."""

from __future__ import annotations

import logging
import re

from langdetect import DetectorFactory, detect

DetectorFactory.seed = 42
logger = logging.getLogger("voice2fix.multilingual")

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[a-zA-Z]+")

_MARATHI_DEV_MARKERS = {
    "आहे", "नाही", "माझी", "माझा", "माझ्या", "तुम्ही", "येथे", "तेथे",
    "रस्ता", "खड्डे", "खड्डा", "पाणी", "गटार", "कचरा", "वीज", "दिवा",
    "तुटला", "तुटली", "तुटले", "बंद", "झाले", "झाली", "होत", "करा",
    "कृपया", "तक्रार", "मदत", "साचले", "साचला", "समस्या", "अडचण",
    "दिसेल", "सुरू", "लवकर", "तात्काळ", "घरासमोर", "परिसरात",
    "फुटला", "फुटली", "बदला", "नाहीत",
}

_HINDI_DEV_MARKERS = {
    "है", "हैं", "नहीं", "मेरा", "मेरी", "मेरे", "यहाँ", "यहां", "वहाँ",
    "सड़क", "सडक", "गड्ढे", "गड्ढा", "पानी", "नाली", "कचरा", "बिजली",
    "खंबा", "टूट", "टूटा", "टूटी", "खराब", "शिकायत", "मदद", "कृपया",
    "रहा", "रही", "रहे", "गया", "गई", "परेशानी", "समस्या", "जल्दी",
    "बंद", "चालू", "सफाई", "सप्लाई", "पाइप", "मोहल्ला", "कॉलोनी",
}

_MARATHI_ROMAN_MARKERS = {
    "aahe", "ahe", "aahet", "nahi", "nahit", "khadde", "khadda", "rasta",
    "gatar", "takrar", "madat", "krupaya", "majha", "majhi", "majhya",
    "gharacha", "gharasamor", "yetoy", "yetahe", "hotoy", "banda", "futli",
    "futla", "vichar", "vishnupuri", "padala", "diva", "vij", "kachara",
    "sachele", "sachalela", "badla", "lavkar",
}

_HINDI_ROMAN_MARKERS = {
    "hai", "hain", "nahin", "nhi", "sadak", "gaddhe", "gaddha", "paani",
    "naali", "nali", "bijli", "bijali", "khamba", "khambha", "toot", "toota",
    "tooti", "kharaab", "kharab", "shikayat", "shikayath", "madad", "kripya",
    "yahan", "yaha", "wahan", "waha", "mere", "meri", "mera", "raha", "rahi",
    "rahe", "pareshani", "samasya", "safai", "jaldi", "mohalla", "batti",
}

# Romanized & spoken Devanagari civic phrases normalized into clear English terms
# for reliable downstream CategoryMaster matching and priority extraction.
SPOKEN_CIVIC_SYNONYMS: dict[str, str] = {
    # Marathi spoken / Romanized
    "खड्डे": "road potholes",
    "खड्डा": "road pothole",
    "रस्ता": "road damage",
    "पाणी": "water supply",
    "गळती": "water leakage",
    "गटार": "drainage sewage blockage",
    "तुंबले": "drain blocked overflow",
    "कचरा": "garbage waste accumulation",
    "वीज": "electricity power fault",
    "दिवा": "streetlight",
    "पथदिवे": "streetlights",
    "खांब": "electric pole",
    "डास": "mosquito pest breeding",
    "धोकादायक": "dangerous hazardous urgent",
    "aahe": "",
    "rasta": "road",
    "khadde": "road potholes",
    "khadda": "road pothole",
    "paani": "water supply",
    "pani": "water supply",
    "gatar": "drainage sewage",
    "kachra": "garbage collection",
    "kachara": "garbage collection",
    "vij": "electricity",
    "diva": "streetlight",
    # Hindi spoken / Romanized
    "सड़क": "road damage",
    "गड्ढे": "road potholes",
    "गड्ढा": "road pothole",
    "नाली": "drainage sewage",
    "बिजली": "electricity power",
    "खंबा": "electric pole",
    "कचरा": "garbage waste",
    "सफाई": "sanitation cleaning",
    "मच्छर": "mosquito breeding",
    "sadak": "road",
    "gaddhe": "road potholes",
    "gaddha": "road pothole",
    "naali": "drainage sewage",
    "nali": "drainage sewage",
    "bijli": "electricity power",
    "bijali": "electricity power",
    "batti": "streetlight",
    "khamba": "electric pole",
    "safai": "sanitation cleaning",
    "pipeline": "water pipeline leakage",
    "leakage": "water pipeline leakage",
    "toot": "broken pipeline leakage",
    "tooti": "broken pipeline leakage",
    "futli": "broken pipeline leakage",
    "pothole": "road pothole",
}

def detect_spoken_language(text: str, hint: str | None = None) -> str:
    """Detect whether user input is Marathi (mr), Hindi (hi), or English (en).

    Handles both Devanagari and Romanized Hindi/Marathi speech cleanly without
    blindly locking onto an English UI hint.
    """
    h = hint.strip().lower() if hint and hint.strip().lower() in {"en", "mr", "hi"} else "en"
    raw = (text or "").strip()
    if not raw:
        return h

    if _DEVANAGARI_RE.search(raw):
        tokens = set(re.findall(r"[\u0900-\u097F]+", raw))
        mr_score = len(tokens & _MARATHI_DEV_MARKERS) * 2
        hi_score = len(tokens & _HINDI_DEV_MARKERS) * 2
        if "ळ" in raw or "ऱ" in raw or "ॲ" in raw or "ऑ" in raw:
            mr_score += 3
        if "ड़" in raw or "ढ़" in raw or "क़" in raw or "ख़" in raw:
            hi_score += 2
        if mr_score > hi_score:
            return "mr"
        if hi_score > mr_score:
            return "hi"
        if h in {"mr", "hi"}:
            return h
        try:
            ld = detect(raw)
            if ld in {"mr", "hi"}:
                return ld
        except Exception:
            pass
        return "hi"

    words = {w.lower() for w in _LATIN_WORD_RE.findall(raw)}
    mr_roman = len(words & _MARATHI_ROMAN_MARKERS)
    hi_roman = len(words & _HINDI_ROMAN_MARKERS)
    if mr_roman >= 2 or (mr_roman >= 1 and mr_roman > hi_roman):
        return "mr"
    if hi_roman >= 2 or (hi_roman >= 1 and hi_roman > mr_roman):
        return "hi"

    # Use langdetect for non-trivial multi-word text; fall back safely to hint.
    if len(words) >= 4:
        try:
            ld = detect(raw)
            if ld == "mr" and h == "mr":
                return "mr"
            if ld == "hi" and h == "hi":
                return "hi"
        except Exception:
            pass
    return h


def enrich_english_for_classification(text_en: str, original_text: str) -> str:
    """Append canonical English civic equivalents for spoken Hindi/Marathi terms."""
    combined = f"{text_en} {original_text}".lower()
    extras: list[str] = []
    for token, gloss in SPOKEN_CIVIC_SYNONYMS.items():
        if gloss and token in combined and gloss not in text_en.lower():
            extras.append(gloss)
    if not extras:
        return text_en
    return f"{text_en} ({', '.join(dict.fromkeys(extras))})".strip()
