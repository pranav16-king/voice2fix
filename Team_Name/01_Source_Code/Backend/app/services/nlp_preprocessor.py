"""Lightweight Multilingual spaCy NLP Preprocessor for Voice2Fix.

Provides a process-local lazy singleton pipeline that:
  1. Preserves original citizen text verbatim while building a separate
     normalized representation retaining negations, numbers, locations,
     punctuation, and temporal expressions.
  2. Tags `language` (via `app.core.multilingual`) and `language_variant`
     (`english`, `marathi`, `hindi`, `hinglish`, `romanized_marathi`, `mixed`).
  3. Attempts `spacy.load(settings.spacy_model_en)` first, falls back cleanly
     to `spacy.blank("en")` + `sentencizer` + `EntityRuler` + `PhraseMatcher` +
     `Matcher` (`spacy_mode="blank_ruler"`), and falls back to pure-Python rules
     (`spacy_mode="fallback_rules"`) if spaCy cannot be imported.
  4. Dynamically loads authorized Nanded locality names from
     `app/core/places.json` with zero hardcoded department mappings.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

from app.core.ai_guard import scan as guard_scan
from app.core.config import get_settings
from app.core.multilingual import detect_language_with_confidence

logger = logging.getLogger("voice2fix.nlp_preprocessor")

_PLACES_PATH = Path(__file__).resolve().parents[1] / "core" / "places.json"

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_WORD_OR_NUM_RE = re.compile(r"[\u0900-\u097F]+|[A-Za-z]+(?:'[A-Za-z]+)?|[\d०-९]+(?:[./:-][\d०-९]+)*")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।;])\s+|\n+")
_INVISIBLE_RE = re.compile(r"[\u00ad\u200b\u200e\u200f\u2060\ufeff]")

# Devanagari digits -> ASCII for numeric normalization checks
_DEV_DIGIT_MAP = str.maketrans("०१२३४५६७८९", "0123456789")

# Exclusive & shared Romanized language markers for variant classification.
_MR_ROMAN_EXCLUSIVE = frozenset({
    "aahe", "ahe", "aahet", "ahet", "nahit", "nahiye", "madhe", "pasun", "divas",
    "divsanpasun", "zale", "zhale", "zali", "zhali", "zala", "zhala", "jale",
    "ani", "var", "khup", "yet", "majha", "majhi", "majhya", "maza", "mazi",
    "maze", "aamchya", "amchya", "aamcha", "aamchi", "tumchya", "tumcha",
    "tumchi", "sathi", "takrar", "takrari", "krupaya", "tutli", "futli",
    "padli", "padle", "padla", "khadde", "khadda", "rasta", "rastyavar",
    "gatar", "tutun", "aale", "aala", "aali", "kara", "ghya", "pahije",
    "lagel", "dakhva", "dakhav", "kuthe", "kasa", "kashi", "kase", "kay",
    "hoti", "hota", "hote", "kela", "keli", "kele", "saachle", "sachle",
    "jama", "mahiti", "vijecha", "diva", "dive",
})
_HI_ROMAN_EXCLUSIVE = frozenset({
    "hai", "hain", "nahin", "nhi", "mein", "mera", "meri", "mere", "hamare",
    "hamara", "hamari", "aapka", "aapki", "aapke", "apna", "apni", "apne",
    "raha", "rahi", "rahe", "gaya", "gayi", "gaye", "hua", "hui", "hue",
    "bahut", "sadak", "sadakpe", "bijli", "gaddha", "gaddhe", "naali", "nali",
    "aur", "kyun", "kyu", "kaise", "kahan", "kaha", "karo", "karein", "kardo",
    "batao", "batayein", "dikhao", "shikayat", "yahan", "wahan", "hume",
    "mujhe", "humko", "abhi", "din", "dinon", "bhar", "chahiye", "milega",
    "milegi", "jaldi", "kripya", "baarish", "gira", "toota", "band",
})
_INDIC_SHARED_ROMAN = frozenset({"nahi", "pani", "paani", "kachra", "paip", "pipe", "se", "ko", "pe"})
_ENGLISH_CIVIC_COMMON = frozenset({
    "the", "is", "are", "was", "were", "has", "have", "had", "not", "no", "never",
    "without", "since", "for", "from", "near", "at", "in", "on", "and", "but",
    "road", "roads", "water", "supply", "pipeline", "pipe", "leak", "leaking",
    "leakage", "burst", "street", "streetlight", "light", "lights", "drain",
    "drainage", "sewer", "sewage", "garbage", "waste", "pothole", "potholes",
    "wire", "wires", "electric", "electrical", "electricity", "pole", "poles",
    "hospital", "clinic", "school", "college", "office", "bus", "stop",
    "transport", "broken", "damaged", "blocked", "clogged", "overflowing",
    "working", "coming", "collected", "days", "day", "yesterday", "today",
    "week", "weeks", "month", "months", "hours", "morning", "night",
    "please", "help", "complaint", "issue", "problem", "area", "ward",
})

# Multilingual civic infrastructure terms (ZERO department mappings).
_INFRASTRUCTURE_TERMS: dict[str, tuple[str, ...]] = {
    "water_pipeline": (
        "water pipeline", "water main", "water pipe", "pipeline", "pipe", "supply line",
        "distribution line", "burst pipe", "pipe leak", "pipeline leakage",
        "paip", "paipeline", "nal", "jalvahini",
        "पाइपलाइन", "पाईपलाईन", "पाणी वाहिनी", "जलवाहिनी", "पाइप", "नळ", "नल",
    ),
    "water_supply": (
        "water supply", "water", "drinking water", "tap water", "tanker", "water tanker",
        "low pressure", "no water", "water shortage", "waterlogging", "water logging",
        "pani", "paani", "pani yet nahi", "pani jama", "panipuravtha", "tanker",
        "पाणी", "पाणीपुरवठा", "पाणी साचले", "टँकर", "पानी", "पेयजल", "जलभराव", "टैंकर",
    ),
    "streetlight": (
        "street light", "streetlight", "streetlights", "lamp post", "light pole",
        "street lamp", "dark road", "bulb",
        "light", "diva", "batti", "pathdive",
        "स्ट्रीट लाईट", "स्ट्रीटलाइट", "पथदिवा", "पथदिवे", "दिवा", "स्ट्रीट लाइट", "बत्ती",
    ),
    "road_pothole": (
        "road", "roads", "pothole", "potholes", "street", "highway", "lane", "footpath",
        "sidewalk", "pavement", "asphalt", "bridge", "bridge railing", "guardrail",
        "rasta", "rastyavar", "khadda", "khadde", "sadak", "gaddha", "gaddhe", "pul",
        "रस्ता", "रस्त्यावर", "खड्डा", "खड्डे", "फुटपाथ", "पूल", "पुलाचा कठडा",
        "सड़क", "गड्ढा", "गड्ढे", "पुल", "रेलिंग",
    ),
    "drainage_sewage": (
        "drain", "drains", "drainage", "storm drain", "sewer", "sewage", "sewerage",
        "gutter", "manhole", "open manhole", "nullah", "nala", "culvert",
        "gatar", "naali", "nali", "drainage", "manhole", "saandpani",
        "गटार", "ड्रेनेज", "सांडपाणी", "मॅनहोल", "नाला", "नाली", "सीवर", "मैनहोल",
    ),
    "garbage_waste": (
        "garbage", "trash", "waste", "rubbish", "dustbin", "garbage van", "open dumping",
        "solid waste", "medical waste", "biomedical waste", "debris",
        "kachra", "kuda", "kacra",
        "कचरा", "कचरा गाडी", "वैद्यकीय कचरा", "बायोमेडिकल कचरा", "कूड़ा", "कचरा वाहन", "मेडिकल कचरा",
    ),
    "electricity_wire_pole": (
        "electricity", "electric", "electrical", "wire", "wires", "live wire",
        "exposed wire", "fallen wire", "cable", "electric pole", "pole", "poles",
        "transformer", "junction box", "short circuit", "sparking", "current", "shock",
        "bijli", "vij", "taar", "tar", "khamb", "current", "shock",
        "वीज", "तार", "उघडी तार", "जिवंत तार", "खांब", "ट्रान्सफॉर्मर", "शॉर्ट सर्किट", "करंट",
        "बिजली", "खुला तार", "जीवित तार", "खंभा", "ट्रांसफार्मर", "स्पार्किंग",
    ),
    "healthcare": (
        "hospital", "public hospital", "phc", "primary health centre", "primary health center",
        "clinic", "dispensary", "health centre", "health center", "ambulance", "ward",
        "davakhana", "aspatal", "rugnalay",
        "रुग्णालय", "दवाखाना", "प्राथमिक आरोग्य केंद्र", "अस्पताल", "क्लिनिक",
    ),
    "education": (
        "school", "college", "sggs college", "public school", "z.p. school", "zp school",
        "classroom", "hostel", "midday meal", "mid-day meal", "school meal", "university",
        "shala", "vidyalay",
        "शाळा", "महाविद्यालय", "विद्यालय", "स्कूल", "कॉलेज", "छात्रावास",
    ),
    "government_office": (
        "government office", "govt office", "municipal office", "corporation office",
        "collector office", "tehsil office", "tahsil", "gram panchayat", "panchayat",
        "revenue office", "talathi office", "ration shop", "fair price shop", "pds",
        "karyalay", "manapa", "nagar palika",
        "कार्यालय", "ग्रामपंचायत", "तहसील", "तलाठी कार्यालय", "महानगरपालिका", "नगरपालिका", "दफ्तर",
    ),
    "public_transport": (
        "bus stop", "bus stand", "st stand", "msrtc", "bus", "public transport",
        "auto stand", "railway station", "traffic signal", "traffic light", "signal",
        "bus depot", "stop", "station",
        "बस स्टॉप", "बस स्थानक", "एसटी स्टँड", "ट्रॅफिक सिग्नल", "सिग्नल", "बस अड्डा", "ट्रैफिक सिग्नल",
    ),
}

# Common civic landmark tokens (supplemented dynamically by app/core/places.json).
_COMMON_LANDMARK_TOKENS: tuple[str, ...] = (
    "SGGS College",
    "Bus Stop",
    "Bus Stand",
    "Chowk",
    "Ward",
    "Nagar",
    "Colony",
)

# Meaningful negation patterns (ordered longest-first so full phrases like "yet nahi" stay intact).
_NEGATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:pan|paani|pani)\s+yet\s+nahi\b", re.IGNORECASE),
    re.compile(r"\b(?:yet|aale|ale|ala|ali|zale|zhale|hote|hoti|hota|uchalla|dile|kela)\s+nahi(?:t|ye)?\b", re.IGNORECASE),
    re.compile(r"\bnahi\s+(?:aahe|ahe|aahet|hai|hain|raha|rahi|rahe|mila|mili|aaya|aayi|hua|hui|chal\s+raha)\b", re.IGNORECASE),
    re.compile(r"\b(?:nahin|nhi)\s+(?:aa\s+raha|aa\s+rahi|hai|hain|chal\s+raha|utha|mila|aaya|aayi)\b", re.IGNORECASE),
    re.compile(r"\b(?:is|are|was|were|has|have|had|do|does|did|will|would|can|could)\s+not\s+[a-z]+(?:\s+[a-z]+)?\b", re.IGNORECASE),
    re.compile(r"\b(?:hasn't|haven't|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|cannot|can't|won't)\s+[a-z]+\b", re.IGNORECASE),
    re.compile(r"\b(?:hasn't|haven't|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|cannot|can't|won't)\b", re.IGNORECASE),
    re.compile(r"\b(?:no|not|never|without)\s+(?:working|coming|collected|cleared|resolved|fixed|water|supply|power|light|lights|electricity|drainage|doctor|medicine|tanker|ramp|action|response|streetlights?)\b", re.IGNORECASE),
    re.compile(r"(?:येत\s*नाही|आले\s*नाही|आलेले\s*नाही|आलेलं\s*नाही|उचलला\s*नाही|आली\s*नाही|आला\s*नाही|चालू\s*नाही|काम\s*करत\s*नाही|बंद\s*आहे|नाहीत|नाही|नको)"),
    re.compile(r"(?:नहीं\s*आ\s*रहा|नहीं\s*आ\s*रही|नहीं\s*उठ\s*रहा|नहीं\s*उठा|नहीं\s*आया|नहीं\s*चल\s*रहा|बंद\s*है|नहीं)"),
    re.compile(r"\b(?:no|not|never|without|nahi|nahin|nhi|nahit)\b", re.IGNORECASE),
)

# Temporal expression patterns across EN + Romanized MR/HI + Devanagari MR/HI.
_TEMPORAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:since|for)\s+(?:the\s+)?(?:past|last)?\s*\d+\s*(?:days?|weeks?|months?|years?|hours?|hrs?|minutes?|mins?)\b", re.IGNORECASE),
    re.compile(r"\b(?:last|past)\s+\d+\s*(?:days?|weeks?|months?|years?|hours?|hrs?)\b", re.IGNORECASE),
    re.compile(r"\b(?:since|from)\s+(?:yesterday|today|last\s+night|this\s+morning|morning|evening|last\s+(?:week|month|year)|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.IGNORECASE),
    re.compile(r"\b\d+\s*(?:divas|diwas|divsan|din|dinon|athavde|hafta|hafte|mahine|mahinya|tas|ghante)(?:\s+(?:pasun|passun|se|bhar))?\b", re.IGNORECASE),
    re.compile(r"\b\d+\s*(?:days?|weeks?|months?|years?|hours?|hrs?)(?:\s+ago)?\b", re.IGNORECASE),
    re.compile(r"\b(?:kal|aaj|parva)\s+(?:pasun|se)\b", re.IGNORECASE),
    re.compile(r"\b(?:yesterday|today|tonight|daily|every\s+day|every\s+week|every\s+month|every\s+monsoon|for\s+a\s+(?:week|month|long\s+time))\b", re.IGNORECASE),
    re.compile(r"(?:गेल्या|पिछले)?\s*[\d०-९]+\s*(?:दिवसांपासून|दिवस|आठवड्यांपासून|आठवडे|महिन्यांपासून|महिने|तासांपासून|तास|दिनों\s*से|दिन|हफ्तों\s*से|हफ्ते|महीनों\s*से|महीने|घंटों\s*से|घंटे)"),
    re.compile(r"(?:कालपासून|आजपासून|परवापासून|कल\s*से|आज\s*से|दररोज|रोज|वारंवार|बार[\s-]बार)"),
)

_NUMERIC_RE = re.compile(r"(?<![A-Za-z\d])[\d०-९]+(?:[.,:/-][\d०-९]+)*(?![A-Za-z\d])")

# Risk/safety indicator patterns (neutral tags only; never auto-routing decisions).
_RISK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("electrical_hazard", re.compile(r"\b(?:live\s+wire|exposed\s+wire|fallen\s+wire|hanging\s+wire|electric\s+shock|sparking|short\s+circuit|current\s+(?:in|passing)|transformer\s+(?:spark|burst|fire)|naked\s+wire)\b|उघडी\s*तार|जिवंत\s*तार|तुटलेली\s*तार|शॉक|करंट|स्पार्किंग|खुला\s*तार|जीवित\s*तार", re.IGNORECASE)),
    ("waterlogging_flood", re.compile(r"\b(?:flood(?:ed|ing)?|water[\s-]?logg(?:ed|ing)|submerged|inundat(?:ed|ion)|pani\s+jama|khup\s+pani)\b|पाणी\s*साचले|पूर|जलभराव|बाढ़", re.IGNORECASE)),
    ("women_safety", re.compile(r"\b(?:women\s+safety|harass(?:ment|ing|ed)?|stalk(?:ing|ed)?|molest(?:ation|ed)?|eve\s+teasing)\b|महिला\s*(?:सुरक्षा|छळ)|छळवणूक|उत्पीड़न|छेड़छाड़", re.IGNORECASE)),
    ("child_safety", re.compile(r"\b(?:child\s+(?:safety|protection|labour|labor|abuse)|minor\s+(?:abuse|safety|harassment))\b|बाल\s*(?:सुरक्षा|कामगार|छळ)|मुलाला\s*मारहाण|बच्चे\s*को\s*मार", re.IGNORECASE)),
    ("public_safety_threat", re.compile(r"\b(?:death\s+threat|physical\s+assault|extortion|weapon|violent\s+threat|knife|gun|fire\s+hazard|gas\s+leak)\b|जीवे\s*मारण्याची\s*धमकी|धमकी|मारहाण|जान\s*से\s*मारने|आग|गॅस\s*गळती", re.IGNORECASE)),
    ("open_manhole_structural", re.compile(r"\b(?:open\s+manhole|broken\s+bridge\s+railing|collapsed\s+(?:wall|bridge|tree)|fallen\s+tree|road\s+cave[\s-]?in|sinkhole)\b|उघडा\s*मॅनहोल|पुलाचा\s*कठडा|झाड\s*पडले|खुला\s*मैनहोल|पेड़\s*गिर\s*गया", re.IGNORECASE)),
    ("confidential_medical", re.compile(r"\b(?:confidential\s+medical|hiv\s+(?:status|record|patient)|mental\s+health\s+privacy|reproductive\s+health)\b|गोपनीय\s*वैद्यकीय", re.IGNORECASE)),
    ("data_exposure", re.compile(r"\b(?:data\s+(?:leak|breach|exposure)|aadhaar\s+exposed|personal\s+data\s+exposed)\b|डेटा\s*लीक|माहिती\s*उघड|डेटा\s*उजागर", re.IGNORECASE)),
)

# Location candidate extraction patterns (supplementing places.json dynamically).
_NON_LOCATION_TOKENS = frozenset({
    "the", "this", "that", "these", "those", "there", "here", "our", "your", "my",
    "his", "her", "its", "their", "some", "many", "very", "also", "and", "but",
    "water", "road", "street", "drain", "pipe", "wire", "light", "garbage", "waste",
    "pani", "paani", "rasta", "sadak", "kachra", "divas", "din", "khup", "bahut",
    "nahi", "nahin", "yet", "aahe", "hai", "hain", "zale", "gaya", "please", "kindly",
    "today", "yesterday", "morning", "night", "days", "day", "week", "month", "year",
    "india", "issue", "problem", "complaint", "report", "help", "urgent", "emergency",
    "from", "with", "near", "since", "for", "not", "without", "never", "area", "locality",
    "pothole", "potholes", "sewer", "gutter", "school", "college", "hospital", "office",
    "bus", "stop", "chowk", "ward", "nagar", "colony",
})
_LOC_POSTPOSITION_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9'\-]{2,28}(?:\s+[A-Z][A-Za-z0-9'\-]{2,28})?)\s+(?:madhe|madhye|mein|me|chya|javal|jawal|pasun|area|side|zone)\b"
)
_LOC_SUFFIX_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9'\-]{2,24}(?:\s+[A-Z][A-Za-z0-9'\-]{2,24})?\s+"
    r"(?:Nagar|Colony|Chowk|Wadi|Gaon|Road|Marg|Lane|Circle|Square|Market|Bazaar|College|School|Hospital|Bus\s+Stop|Bus\s+Stand|Stand|Depot|Station|Bridge|Gate|Temple|Mandir))\b"
)
_LOC_PLACE_SUFFIX_RE = re.compile(r"\b([A-Z][a-z]{3,24}(?:puri|pur|nagar|wadi|gaon|abad|ganj|khed|peth))\b")
_LOC_PREP_RE = re.compile(
    r"\b(?:in|at|near|opposite|beside|behind|adjacent\s+to|in\s+front\s+of)\s+"
    r"([A-Z][A-Za-z0-9'\-]{2,26}(?:\s+[A-Z][A-Za-z0-9'\-]{2,26}){0,2})\b"
)
_LOC_WARD_RE = re.compile(
    r"\b(?:ward|sector|zone|prabhag)\s*(?:no\.?|number|#)?\s*[:#\-]?\s*\d{1,3}[A-Za-z]?\b|"
    r"(?:वॉर्ड|प्रभाग|वार्ड)\s*(?:क्रमांक|नं\.?)?\s*[\d०-९]{1,3}",
    re.IGNORECASE,
)
_LOC_DEV_RE = re.compile(
    r"([\u0900-\u097F]{2,24}(?:\s+[\u0900-\u097F]{2,24})?)\s*(?:मध्ये|जवळ|समोर|शेजारी|में|के\s*पास)"
)

_SINGLETON_LOCK = threading.Lock()
_PIPELINE_STATE: dict[str, Any] | None = None


def _load_authorized_places() -> list[str]:
    """Load authorized Nanded district place names dynamically from app/core/places.json."""
    try:
        raw = json.loads(_PLACES_PATH.read_text(encoding="utf-8"))
        places: list[str] = []
        seen: set[str] = set()
        if isinstance(raw, list):
            for entry in raw:
                name = ""
                if isinstance(entry, list) and entry:
                    name = str(entry[0] or "").strip()
                elif isinstance(entry, dict):
                    name = str(entry.get("name") or entry.get("place") or "").strip()
                elif isinstance(entry, str):
                    name = entry.strip()
                if name and name.lower() not in seen:
                    seen.add(name.lower())
                    places.append(name)
        return places
    except Exception as exc:
        logger.warning("Failed to load places.json (%s); continuing with dynamic pattern rules.", type(exc).__name__)
        return []


def _all_infra_phrases() -> list[tuple[str, str]]:
    """Return deduplicated (canonical_label, phrase) tuples sorted longest-first."""
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for group, phrases in _INFRASTRUCTURE_TERMS.items():
        for phrase in phrases:
            clean = phrase.strip()
            key = (group, clean.lower())
            if clean and key not in seen:
                seen.add(key)
                out.append((group, clean))
    out.sort(key=lambda item: len(item[1]), reverse=True)
    return out


def _init_spacy_pipeline() -> dict[str, Any]:
    """Initialize spaCy singleton once per process with honest fallback modes."""
    settings = get_settings()
    model_name = (settings.spacy_model_en or "en_core_web_sm").strip()
    places = _load_authorized_places()
    infra_phrases = _all_infra_phrases()
    landmark_phrases = list(dict.fromkeys(places + list(_COMMON_LANDMARK_TOKENS)))

    try:
        import spacy
        from spacy.matcher import Matcher, PhraseMatcher
    except Exception as exc:
        logger.warning("spaCy import unavailable (%s); using fallback_rules mode.", type(exc).__name__)
        return {
            "nlp": None,
            "spacy_mode": "fallback_rules",
            "spacy_model": None,
            "infra_matcher": None,
            "loc_matcher": None,
            "pattern_matcher": None,
            "places": places,
            "infra_phrases": infra_phrases,
            "landmark_phrases": landmark_phrases,
        }

    spacy_mode = "blank_ruler"
    loaded_model: str | None = None
    nlp: Any = None

    try:
        nlp = spacy.load(model_name)
        spacy_mode = "pretrained"
        loaded_model = model_name
    except Exception as exc:
        logger.info("spaCy model '%s' not loaded (%s); falling back to blank('en') + EntityRuler.", model_name, type(exc).__name__)
        nlp = spacy.blank("en")
        spacy_mode = "blank_ruler"
        loaded_model = "spacy.blank('en')"

    if "parser" not in nlp.pipe_names and "sentencizer" not in nlp.pipe_names:
        nlp.add_pipe("sentencizer")

    # Attach EntityRuler with civic infrastructure and dynamic location patterns.
    if "entity_ruler" not in nlp.pipe_names:
        ruler = nlp.add_pipe("entity_ruler", config={"overwrite_ents": False, "phrase_matcher_attr": "LOWER"})
        ruler_patterns: list[dict[str, Any]] = []
        for place in places:
            ruler_patterns.append({"label": "LOCATION", "pattern": place, "id": "places_json"})
        for lm in _COMMON_LANDMARK_TOKENS:
            if lm.lower() != "ward":
                ruler_patterns.append({"label": "LOCATION", "pattern": lm, "id": "landmark_token"})
        for group, phrase in infra_phrases:
            ruler_patterns.append({"label": "INFRASTRUCTURE", "pattern": phrase, "id": group})
        if ruler_patterns:
            ruler.add_patterns(ruler_patterns)

    # PhraseMatcher for exact multi-word civic infrastructure & authorized location phrases.
    infra_matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
    grouped_infra: dict[str, list[Any]] = {}
    for group, phrase in infra_phrases:
        grouped_infra.setdefault(group, []).append(nlp.make_doc(phrase))
    for group, docs in grouped_infra.items():
        infra_matcher.add(group, docs)

    loc_matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
    if places:
        loc_matcher.add("AUTHORIZED_PLACE", [nlp.make_doc(p) for p in places])
    lm_docs = [nlp.make_doc(lm) for lm in _COMMON_LANDMARK_TOKENS if lm.lower() != "ward"]
    if lm_docs:
        loc_matcher.add("LANDMARK", lm_docs)

    # Token Matcher for ward numbers, proper-noun + postposition locations, and Romanized/EN temporals.
    pattern_matcher = Matcher(nlp.vocab)
    pattern_matcher.add(
        "WARD_LOC",
        [
            [{"LOWER": {"IN": ["ward", "sector", "zone", "prabhag"]}}, {"LOWER": {"IN": ["no", "no.", "number", "#"]}, "OP": "?"}, {"LIKE_NUM": True}],
        ],
    )
    pattern_matcher.add(
        "POSTPOS_LOC",
        [
            [{"IS_TITLE": True, "IS_ALPHA": True, "LENGTH": {">=": 3}}, {"LOWER": {"IN": ["madhe", "madhye", "mein", "chya", "javal", "jawal"]}}],
        ],
    )
    pattern_matcher.add(
        "TEMPORAL_SPAN",
        [
            [{"LOWER": {"IN": ["since", "for"]}, "OP": "?"}, {"LOWER": {"IN": ["last", "past"]}, "OP": "?"}, {"LIKE_NUM": True}, {"LOWER": {"IN": ["day", "days", "week", "weeks", "month", "months", "year", "years", "hour", "hours", "divas", "diwas", "din", "dinon", "tas", "ghante"]}}, {"LOWER": {"IN": ["pasun", "passun", "se", "ago"]}, "OP": "?"}],
            [{"LOWER": {"IN": ["since", "from"]}}, {"LOWER": {"IN": ["yesterday", "today", "morning", "tonight", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]}}],
        ],
    )

    return {
        "nlp": nlp,
        "spacy_mode": spacy_mode,
        "spacy_model": loaded_model,
        "infra_matcher": infra_matcher,
        "loc_matcher": loc_matcher,
        "pattern_matcher": pattern_matcher,
        "places": places,
        "infra_phrases": infra_phrases,
        "landmark_phrases": landmark_phrases,
    }


def get_nlp_pipeline() -> dict[str, Any]:
    """Return process-local singleton spaCy pipeline metadata."""
    global _PIPELINE_STATE
    if _PIPELINE_STATE is not None:
        return _PIPELINE_STATE
    with _SINGLETON_LOCK:
        if _PIPELINE_STATE is None:
            _PIPELINE_STATE = _init_spacy_pipeline()
    return _PIPELINE_STATE


def normalize_preserving_meaning(original_text: str) -> str:
    """Normalize whitespace/unicode while strictly keeping negations, numbers, locations, punctuation, and temporals."""
    norm = unicodedata.normalize("NFKC", original_text or "")
    norm = _INVISIBLE_RE.sub("", norm)
    # Preserve line breaks lightly as spaces while keeping all punctuation, numbers, and negations verbatim.
    norm = re.sub(r"[^\S\n]+", " ", norm)
    norm = re.sub(r"\n+", " ", norm)
    return norm.strip()


def classify_language_variant(text: str, detected_lang: str) -> tuple[str, str]:
    """Return `(language, language_variant)` across EN/MR/HI/Hinglish/Romanized Marathi/Mixed."""
    raw = (text or "").strip()
    if not raw:
        return detected_lang or "en", "english"

    dev_tokens = _DEVANAGARI_RE.findall(raw)
    latin_words = [w.lower() for w in _LATIN_WORD_RE.findall(raw)]
    latin_set = set(latin_words)

    mr_excl_hits = len(latin_set & _MR_ROMAN_EXCLUSIVE)
    hi_excl_hits = len(latin_set & _HI_ROMAN_EXCLUSIVE)
    shared_indic_hits = len(latin_set & _INDIC_SHARED_ROMAN)
    en_hits = len(latin_set & _ENGLISH_CIVIC_COMMON)

    if dev_tokens:
        dev_words = re.findall(r"[\u0900-\u097F]+", raw)
        total = max(1, len(dev_words) + len(latin_words))
        latin_ratio = len(latin_words) / total
        if len(latin_words) >= 2 and latin_ratio >= 0.25:
            return (detected_lang if detected_lang in {"mr", "hi"} else "mr"), "mixed"
        if detected_lang == "mr":
            return "mr", "marathi"
        if detected_lang == "hi":
            return "hi", "hindi"
        return detected_lang or "hi", "mixed"

    # Pure Latin script
    if mr_excl_hits >= 2 and hi_excl_hits >= 2:
        return (detected_lang if detected_lang in {"mr", "hi"} else "mr"), "mixed"
    if mr_excl_hits >= 1 and mr_excl_hits > hi_excl_hits:
        return "mr", "romanized_marathi"
    if hi_excl_hits >= 1 and hi_excl_hits > mr_excl_hits:
        return "hi", "hinglish"
    if shared_indic_hits >= 1:
        if detected_lang == "mr":
            return "mr", "romanized_marathi"
        if detected_lang == "hi":
            return "hi", "hinglish"
        if en_hits >= 2:
            return "en", "mixed"
        return "hi", "hinglish"
    if detected_lang == "mr":
        return "mr", "romanized_marathi"
    if detected_lang == "hi":
        return "hi", "hinglish"
    return "en", "english"


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = " ".join(str(item or "").split()).strip(" ,;:।")
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def _clean_location_candidate(candidate: str) -> str:
    clean = " ".join((candidate or "").split()).strip(" ,.;:।")
    clean = re.sub(
        r"\s+(?:madhe|madhye|mein|me|chya|javal|jawal|pasun|area|side|zone)$",
        "",
        clean,
        flags=re.IGNORECASE,
    ).strip()
    return clean


def _is_valid_location(candidate: str) -> bool:
    clean = _clean_location_candidate(candidate)
    if len(clean) < 3:
        return False
    tokens = [t.lower() for t in re.findall(r"[A-Za-z]+", clean)]
    if tokens and all(t in _NON_LOCATION_TOKENS for t in tokens):
        return False
    if clean.lower() in _NON_LOCATION_TOKENS:
        return False
    return True


def _extract_negations(text: str) -> list[dict[str, str]]:
    """Extract meaningful negation phrases with surrounding context and exact source excerpt."""
    negations: list[dict[str, str]] = []
    used_spans: list[tuple[int, int]] = []
    for pat in _NEGATION_PATTERNS:
        for m in pat.finditer(text):
            start, end = m.span()
            if any(not (end <= s or start >= e) for s, e in used_spans):
                continue
            term = m.group(0).strip()
            ctx_lo = max(0, start - 28)
            ctx_hi = min(len(text), end + 28)
            context = text[ctx_lo:ctx_hi].strip()
            used_spans.append((start, end))
            negations.append({
                "term": term,
                "context": context,
                "source_text": context,
            })
    negations.sort(key=lambda item: text.find(item["term"]))
    return negations


def _extract_temporals(text: str, matcher_hits: list[str]) -> list[str]:
    found = list(matcher_hits)
    for pat in _TEMPORAL_PATTERNS:
        for m in pat.finditer(text):
            found.append(m.group(0).strip())
    # Deduplicate while keeping the more specific phrase when shorter is substring only if exact duplicate
    # (keep canonical clean forms like "3 divas" AND/OR "3 divas pasun" — prefer fuller phrase cleanly).
    deduped = _dedupe_preserve_order(found)
    return deduped


def _extract_numeric_values(text: str) -> list[str]:
    nums: list[str] = []
    seen: set[str] = set()
    for m in _NUMERIC_RE.finditer(text):
        raw_num = m.group(0).strip()
        canon = raw_num.translate(_DEV_DIGIT_MAP)
        if canon and canon not in seen:
            seen.add(canon)
            nums.append(raw_num)
    return nums


def _extract_risk_patterns(text: str) -> list[str]:
    risks: list[str] = []
    for tag, pat in _RISK_PATTERNS:
        if pat.search(text):
            risks.append(tag)
    return risks


def _extract_suspicious_patterns(original_text: str) -> list[str]:
    """Read-only scan for prompt injection / rule-override directives without mutating or executing."""
    res = guard_scan(original_text)
    if not res.flagged:
        return []
    return list(res.attack_types)


def _extract_regex_locations(text: str, places: list[str]) -> list[str]:
    found: list[str] = []
    low = text.lower()
    for place in places:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(place)}(?![A-Za-z0-9])", text, re.IGNORECASE):
            found.append(place)
    for pat in (_LOC_WARD_RE, _LOC_SUFFIX_RE, _LOC_POSTPOSITION_RE, _LOC_PLACE_SUFFIX_RE, _LOC_PREP_RE, _LOC_DEV_RE):
        for m in pat.finditer(text):
            cand = _clean_location_candidate(m.group(1) if m.lastindex else m.group(0))
            if _is_valid_location(cand):
                found.append(cand)
    # Capture capitalized landmark names like SGGS College even if lowercase "sggs college" was typed.
    for lm in _COMMON_LANDMARK_TOKENS:
        if lm.lower() == "sggs college" and "sggs" in low:
            found.append("SGGS College")
    return _dedupe_preserve_order(found)


def _extract_regex_infra(text: str, infra_phrases: list[tuple[str, str]]) -> tuple[list[str], list[dict[str, Any]]]:
    terms: list[str] = []
    ents: list[dict[str, Any]] = []
    used_spans: list[tuple[int, int]] = []
    for _group, phrase in infra_phrases:
        if _DEVANAGARI_RE.search(phrase):
            pat = re.compile(re.escape(phrase))
        else:
            pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(phrase)}(?![A-Za-z0-9])", re.IGNORECASE)
        for m in pat.finditer(text):
            s, e = m.span()
            if any(not (e <= us or s >= ue) for us, ue in used_spans):
                continue
            used_spans.append((s, e))
            matched = m.group(0)
            terms.append(matched)
            ents.append({
                "label": "INFRASTRUCTURE",
                "text": matched,
                "start": s,
                "end": e,
                "source_text": matched,
            })
    return _dedupe_preserve_order(terms), ents


def preprocess_complaint(text: str, *, hint_lang: str | None = None) -> dict[str, Any]:
    """Run lightweight spaCy + multilingual preprocessing on a complaint.

    Always preserves `original_text` verbatim and returns structured metadata
    suitable for downstream LLM context and cross-validation.
    """
    t0 = time.perf_counter()
    original_text = text if isinstance(text, str) else str(text or "")
    normalized_text = normalize_preserving_meaning(original_text)

    detected_lang, _lang_conf = detect_language_with_confidence(normalized_text, hint=hint_lang)
    language, language_variant = classify_language_variant(normalized_text, detected_lang)

    pipe = get_nlp_pipeline()
    nlp = pipe["nlp"]
    spacy_mode = pipe["spacy_mode"]
    spacy_model = pipe["spacy_model"]
    places: list[str] = pipe["places"]
    infra_phrases: list[tuple[str, str]] = pipe["infra_phrases"]

    tokens: list[str] = []
    sentences: list[str] = []
    lemmas: list[str] = []
    entities: list[dict[str, Any]] = []
    seen_ent_keys: set[tuple[str, int, int]] = set()
    loc_hits: list[str] = []
    infra_hits: list[str] = []
    temporal_matcher_hits: list[str] = []

    def _add_entity(label: str, span_text: str, start: int, end: int) -> None:
        clean = span_text.strip()
        if not clean:
            return
        key = (label, start, end)
        if key in seen_ent_keys:
            return
        seen_ent_keys.add(key)
        entities.append({
            "label": label,
            "text": clean,
            "start": start,
            "end": end,
            "source_text": normalized_text[start:end] if 0 <= start < end <= len(normalized_text) else clean,
        })

    if nlp is not None and normalized_text:
        doc = nlp(normalized_text)
        tokens = [tok.text for tok in doc if not tok.is_space]
        sentences = [sent.text.strip() for sent in doc.sents if sent.text.strip()]
        if spacy_mode == "pretrained":
            lemmas = [tok.lemma_.lower() if tok.lemma_ else tok.text.lower() for tok in doc if not tok.is_space]
        else:
            lemmas = [tok.lower_ for tok in doc if not tok.is_space]

        for ent in doc.ents:
            _add_entity(ent.label_, ent.text, ent.start_char, ent.end_char)
            if ent.label_ in {"GPE", "LOC", "FAC", "LOCATION"} and _is_valid_location(ent.text):
                loc_hits.append(_clean_location_candidate(ent.text))
            elif ent.label_ == "INFRASTRUCTURE":
                infra_hits.append(ent.text)
            elif ent.label_ in {"DATE", "TIME"}:
                temporal_matcher_hits.append(ent.text)

        infra_matcher = pipe["infra_matcher"]
        if infra_matcher is not None:
            for _mid, start, end in infra_matcher(doc):
                span = doc[start:end]
                infra_hits.append(span.text)
                _add_entity("INFRASTRUCTURE", span.text, span.start_char, span.end_char)

        loc_matcher = pipe["loc_matcher"]
        if loc_matcher is not None:
            for _mid, start, end in loc_matcher(doc):
                span = doc[start:end]
                if _is_valid_location(span.text):
                    loc_hits.append(_clean_location_candidate(span.text))
                    _add_entity("LOCATION", span.text, span.start_char, span.end_char)

        pattern_matcher = pipe["pattern_matcher"]
        if pattern_matcher is not None:
            for mid, start, end in pattern_matcher(doc):
                rule_name = nlp.vocab.strings[mid]
                span = doc[start:end]
                if rule_name == "WARD_LOC":
                    loc_hits.append(span.text)
                    _add_entity("LOCATION", span.text, span.start_char, span.end_char)
                elif rule_name == "POSTPOS_LOC":
                    loc_tok = doc[start]
                    if _is_valid_location(loc_tok.text):
                        loc_hits.append(loc_tok.text)
                        _add_entity("LOCATION", loc_tok.text, loc_tok.idx, loc_tok.idx + len(loc_tok.text))
                elif rule_name == "TEMPORAL_SPAN":
                    temporal_matcher_hits.append(span.text)
                    _add_entity("TEMPORAL", span.text, span.start_char, span.end_char)
    elif normalized_text:
        # Pure-Python fallback_rules mode.
        tokens = _WORD_OR_NUM_RE.findall(normalized_text)
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(normalized_text) if s.strip()]
        lemmas = [tok.lower() for tok in tokens]
        regex_infra_terms, regex_infra_ents = _extract_regex_infra(normalized_text, infra_phrases)
        infra_hits.extend(regex_infra_terms)
        for ent in regex_infra_ents:
            _add_entity(ent["label"], ent["text"], ent["start"], ent["end"])

    # Supplement with multilingual regex extractors (handles Devanagari & Romanized patterns cleanly).
    regex_locs = _extract_regex_locations(normalized_text, places)
    loc_hits.extend(regex_locs)
    for loc in regex_locs:
        idx = normalized_text.lower().find(loc.lower())
        if idx >= 0:
            _add_entity("LOCATION", loc, idx, idx + len(loc))

    regex_infra_terms, regex_infra_ents = _extract_regex_infra(normalized_text, infra_phrases)
    infra_hits.extend(regex_infra_terms)
    for ent in regex_infra_ents:
        _add_entity(ent["label"], ent["text"], ent["start"], ent["end"])

    temporal_expressions = _extract_temporals(normalized_text, temporal_matcher_hits)
    for temp in temporal_expressions:
        idx = normalized_text.lower().find(temp.lower())
        if idx >= 0:
            _add_entity("TEMPORAL", temp, idx, idx + len(temp))

    numeric_values = _extract_numeric_values(normalized_text)
    negations = _extract_negations(normalized_text)
    for neg in negations:
        idx = normalized_text.lower().find(neg["term"].lower())
        if idx >= 0:
            _add_entity("NEGATION", neg["term"], idx, idx + len(neg["term"]))

    risk_patterns = _extract_risk_patterns(normalized_text)
    suspicious_patterns = _extract_suspicious_patterns(original_text)

    entities.sort(key=lambda e: (e["start"], -e["end"], e["label"]))

    location_candidates = _dedupe_preserve_order([c for c in loc_hits if _is_valid_location(c)])
    infrastructure_terms = _dedupe_preserve_order(infra_hits)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "original_text": original_text,
        "normalized_text": normalized_text,
        "language": language,
        "language_variant": language_variant,
        "spacy_mode": spacy_mode,
        "spacy_model": spacy_model,
        "tokens": tokens,
        "sentences": sentences or ([normalized_text] if normalized_text else []),
        "lemmas": lemmas,
        "entities": entities,
        "location_candidates": location_candidates,
        "infrastructure_terms": infrastructure_terms,
        "temporal_expressions": temporal_expressions,
        "numeric_values": numeric_values,
        "negations": negations,
        "risk_patterns": risk_patterns,
        "suspicious_patterns": suspicious_patterns,
        "latency_ms": latency_ms,
    }
