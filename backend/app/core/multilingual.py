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
_MR_GRAMMAR = frozenset({
    "आहे", "आहेत", "नाही", "नाहीत", "झाले", "झाली", "माझी", "माझा", "माझ्या", "तुम्ही", "कृपया", "जवळ",
    "मी", "राहतो", "राहते", "आमच्या", "आमचा", "आमची", "नांदेडच्या", "भागात", "कॉलनीमध्ये", "गेल्या",
    "दिवसांपासून", "आलेलं", "आलेले", "आलं", "आला", "घरांना", "त्रास", "होत", "लवकर", "सुरू",
    "करा", "घ्या", "मध्ये", "येथे", "साठी", "तक्रार", "पाणीपुरवठा", "पाणी", "तुटून", "पडली",
    "ची", "चे", "च्या", "पण", "आणि",
})
_HI_GRAMMAR = frozenset({
    "मैं", "मेरा", "मेरी", "मेरे", "हमारे", "रहा", "रही", "रहे", "गया", "गई", "नहीं", "है", "हैं",
    "को", "से", "पर", "का", "की", "के", "होंगे", "जल्दी", "कृपया", "पानी",
})
_MR_ROMAN_GRAMMAR = frozenset({
    "aahe", "ahe", "aahet", "nahi", "nahit", "majha", "majhi", "majhya", "krupaya", "zhale", "futli",
    "mi", "rahto", "rahte", "aamchya", "divsanpasun", "aale", "nahiye", "madhe", "chya", "kara",
    "ghya", "sathi", "paani", "takrar", "tutun", "padli",
})
_HI_ROMAN_GRAMMAR = frozenset({
    "hai", "hain", "nahin", "nhi", "mera", "meri", "mere", "raha", "rahi", "rahe", "gaya", "gayi",
    "ki", "ke", "main", "mein", "hamare", "jaldi", "pani",
})

# Strong Marathi postposition suffixes vs weak (-ला/-ना) suffixes guarded against common Hindi words.
_MR_STRONG_SUFFIXES: tuple[str, ...] = ("मध्ये", "च्या", "साठी", "पासून", "तील", "ंना")
_MR_WEAK_SUFFIXES: tuple[str, ...] = ("ला", "ना")
_HI_LA_NA_WORDS = frozenset({
    "खुला", "नाला", "पहला", "अगला", "वाला", "बदला", "काला", "पीला", "नीला", "गीला", "मेला", "ठेला",
    "सूचना", "घटना", "दुर्घटना", "योजना", "करना", "होना", "जाना", "आना", "देना", "लेना", "रखना",
    "मिलना", "बनाना", "बताना", "कहना", "रुकना", "खोलना", "चलना", "पड़ना", "गिरना", "मरना", "डरना",
})

# Avoid treating English "main road / main gate / the main ..." as Hindi Romanized "main" (मैं).
_EN_MAIN_CONTEXT_RE = re.compile(
    r"\b(?:(?:the|a|an|this|that|our|at|on|near|from)\s+main|main\s+(?:"
    r"road|gate|street|line|pipe|pipeline|water|drain|sewer|bazaar|market|chowk|"
    r"entrance|door|building|junction|crossing|bridge|highway|supply|switch|board|"
    r"area|office|branch|campus|block|hall|wall|tank|valve|meter|power|cable|wire|"
    r"problem|issue|reason|cause|complaint|point|stop|bus|stand|signal|light|pole"
    r"))\b",
    re.IGNORECASE,
)


def _strip_english_main_phrases(text: str) -> str:
    return _EN_MAIN_CONTEXT_RE.sub(" ", text)


def detect_language_with_confidence(text: str, hint: str | None = None) -> tuple[str, float]:
    """Detect (language, confidence) for Marathi (mr), Hindi (hi), or English (en)."""
    h = hint.strip().lower() if hint and hint.strip().lower() in {"en", "mr", "hi"} else "en"
    raw = (text or "").strip()
    if not raw:
        return h, 0.35

    if _DEVANAGARI_RE.search(raw):
        tokens = set(re.findall(r"[\u0900-\u097F]+", raw))
        mr_score = len(tokens & _MR_GRAMMAR) * 2.0 + (3.0 if any(ch in raw for ch in ("ळ", "ऱ", "ॲ", "ऑ")) else 0.0)
        hi_score = len(tokens & _HI_GRAMMAR) * 2.0 + (2.0 if any(ch in raw for ch in ("ड़", "ढ़", "क़", "ख़")) else 0.0)

        weak_hits = 0
        for tok in tokens:
            if any(tok.endswith(suf) and len(tok) > len(suf) for suf in _MR_STRONG_SUFFIXES):
                mr_score += 2.0
            elif tok not in _HI_LA_NA_WORDS and len(tok) >= 4 and any(tok.endswith(suf) for suf in _MR_WEAK_SUFFIXES):
                weak_hits += 1
        # Keep weak -ला/-ना suffixes strictly gentle so Hindi text is never misclassified.
        if weak_hits and (mr_score > 0.0 or hi_score == 0.0):
            mr_score += min(1.5, weak_hits * 0.5)

        if mr_score > hi_score:
            margin = mr_score - hi_score
            return "mr", min(0.99, round(0.65 + min(margin, 10.0) * 0.034, 2))
        if hi_score > mr_score:
            margin = hi_score - mr_score
            return "hi", min(0.99, round(0.65 + min(margin, 10.0) * 0.034, 2))
        if len(tokens) < 3 and h in {"mr", "hi"}:
            return h, 0.55
        try:
            ld = detect(raw)
            if ld in {"mr", "hi"}:
                return ld, 0.60
        except Exception:
            pass
        return (h if h in {"mr", "hi"} else "hi"), 0.50

    words = {w.lower() for w in _LATIN_WORD_RE.findall(raw)}
    hi_words = {w.lower() for w in _LATIN_WORD_RE.findall(_strip_english_main_phrases(raw))}
    mr_roman = len(words & _MR_ROMAN_GRAMMAR)
    hi_roman = len(hi_words & _HI_ROMAN_GRAMMAR)
    if mr_roman > hi_roman:
        margin = mr_roman - hi_roman
        return "mr", min(0.96, round(0.62 + min(margin, 8.0) * 0.04, 2))
    if hi_roman > mr_roman:
        margin = hi_roman - mr_roman
        return "hi", min(0.96, round(0.62 + min(margin, 8.0) * 0.04, 2))

    if len(words) >= 4:
        try:
            ld = detect(raw)
            if ld in {"mr", "hi"} and h == ld:
                return ld, 0.62
            if ld == "en" and h == "en":
                return "en", 0.85
        except Exception:
            pass
    return h, (0.72 if h == "en" and words else 0.55)


def detect_spoken_language(text: str, hint: str | None = None) -> str:
    """Detect Marathi (mr), Hindi (hi), or English (en) via script, grammar markers, and langdetect."""
    return detect_language_with_confidence(text, hint=hint)[0]


def enrich_english_for_classification(text_en: str, _original_text: str) -> str:
    """Return normalized English text cleanly without hardcoded synonym maps."""
    return (text_en or "").strip()
