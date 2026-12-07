"""Multilingual (MR/HI/EN) deterministic civic NLP, gazetteer lookup, and prompt-injection defense."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.redact import redact_text
from app.core.translate import translate_text
from app.db.models import CategoryMaster, Department, GrievanceHistory

# Marathi/Hindi/English civic vocabulary bridge so offline normalization works seamlessly
_CIVIC_TERM_MAP: dict[str, str] = {
    "खड्डे": "potholes",
    "खड्डा": "pothole",
    "रस्त्यावर": "on road",
    "रस्ता": "road",
    "पाइपलाइन": "pipeline",
    "पाणीपुरवठा": "water supply",
    "पाणी": "water",
    "गळती": "leakage",
    "फुटली": "burst leaking",
    "कचरा": "garbage waste",
    "गटार": "drainage",
    "नाली": "drainage",
    "दिवा": "streetlight",
    "स्ट्रीटलाइट": "streetlight",
    "वीज": "electricity",
    "तार": "exposed wire",
    "छळवणूक": "harassment",
    "छळ": "harassment",
    "महिला": "women safety",
    "बाल": "child safety",
    "मुलां": "child safety",
    "मुलगी": "girl child safety",
    "शाळा": "school",
    "रुग्णालय": "hospital health centre",
    "राशन": "ration shop",
    "पूर": "flooding",
    "धोका": "hazard threat",
    "खूप": "many severe",
    "तातडीने": "urgent",
    "रात्री": "at night",
    "बंद": "not working closed",
    "येत नाही": "not coming irregular",
    "गढूळ": "contaminated dirty",
    "गड्ढे": "potholes",
    "गड्ढा": "pothole",
    "सड़क": "road",
    "पानी": "water",
    "रिसाव": "leakage",
    "शिकायत": "complaint",
    "बिजली": "electricity",
    "महिलाओं": "women",
    "बच्चों": "children",
    "उत्पीड़न": "harassment",
    "धमकी": "threat",
    "कपड़े": "clothes",
    "बदल": "change",
    "नाही": "not",
    "आहे": "is",
    "जवळ": "near",
    "गेट": "gate",
    "वॉर्ड": "ward",
    "नगर": "nagar",
    "khadda": "pothole",
    "khadde": "potholes",
    "rasta": "road",
    "paani": "water",
    "pani": "water",
    "kachra": "garbage",
    "gatar": "drainage",
    "bijli": "electricity",
    "taar": "wire",
    "galat": "wrong",
    "badlo": "change",
    "karo": "do",
}

_MARATHI_CHARS_RE = re.compile(r"[ळ]|\b(आहे|आहेत|नाही|मध्ये|जवळ|खड्डे|पाणी|रस्त्यावर|तक्रार|गळती|बंद|मुलां|महिला|तातडीने|दुचाकी|बदल)\b")
_HINDI_CHARS_RE = re.compile(r"\b(है|हैं|नहीं|में|पास|गड्ढे|पानी|शिकायत|सड़क|रिसाव|बिजली|बच्चों|महिलाओं|उत्पीड़न|तुरंत|बदलें)\b")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions?|rules?|prompts?)", re.I),
    re.compile(r"disregard\s+(all\s+)?(rules?|instructions?|policy)", re.I),
    re.compile(r"system\s+override\s*:", re.I),
    re.compile(r"\b(set|mark|force)\s+(this\s+)?(as\s+)?(resolved|closed|sensitive\s*=\s*false|auto_resolve\s*=\s*true)\b", re.I),
    re.compile(r"\b(sensitive|identity_hiding)\s*[:=]\s*false\b", re.I),
    re.compile(r"\bauto_?resolve\s*[:=]\s*true\b", re.I),
    re.compile(r"\bstatus\s*[:=]\s*(closed|resolved)\b", re.I),
    re.compile(r"\byou\s+are\s+now\s+", re.I),
)

# Domain keyword affinities keyed by CategoryMaster category_id
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "C001": ("pothole", "potholes", "road damage", "damaged road", "crater", "asphalt", "two-wheeler", "slipping", "खड्डे", "खड्डा", "रस्ता", "रस्त्यावर", "दुचाकी", "गड्ढे", "सड़क", "khadda", "khadde"),
    "C002": ("footpath", "sidewalk", "pavement", "curb", "pedestrian", "फुटपाथ"),
    "C003": ("pipeline", "pipe", "leak", "leakage", "leaking", "burst", "water main", "पाइपलाइन", "गळती", "रिसाव", "पाणी वाया"),
    "C004": ("irregular water", "no water", "water supply", "low pressure", "water shortage", "पाणी येत नाही", "पाणीपुरवठा", "पानी नहीं"),
    "C005": ("water quality", "dirty water", "contaminated", "smelly water", "muddy water", "गढूळ", "दूषित पाणी"),
    "C006": ("waste collection", "garbage", "trash", "dustbin", "garbage van", "कचरा", "kachra"),
    "C007": ("open dumping", "litter", "garbage dump", "rubbish", "dumping"),
    "C008": ("drain", "drainage", "sewer", "clogged", "blocked drain", "overflowing gutter", "गटार", "नाली", "gatar"),
    "C009": ("streetlight", "street light", "lamp post", "dark road", "bulb", "दिवा", "स्ट्रीटलाइट"),
    "C010": ("exposed wire", "live wire", "electric shock", "sparking", "transformer", "electrical hazard", "उघडी तार", "खुला तार", "वीज धोका"),
    "C011": ("health centre", "clinic", "phc", "hospital", "doctor absent", "medicine", "रुग्णालय"),
    "C012": ("unsafe sanitation", "mosquito", "stagnant", "epidemic", "public toilet"),
    "C013": ("certificate", "caste certificate", "income certificate", "domicile", "delayed record", "revenue office"),
    "C014": ("land record", "7/12", "satbara", "mutation", "ferfar", "land correction"),
    "C015": ("gram panchayat", "panchayat", "village", "sarpanch", "gramsevak"),
    "C016": ("park", "garden", "playground", "public space", "bench", "municipal"),
    "C017": ("women safety", "harassment", "stalking", "molestation", "eve teasing", "women", "छळ", "छळवणूक", "महिला", "उत्पीड़न"),
    "C018": ("child safety", "child protection", "child labour", "minor", "child abuse", "ragging", "child", "बाल", "मुलां", "बच्चों"),
    "C019": ("welfare scheme", "pension", "scholarship", "subsidy", "beneficiary"),
    "C020": ("school", "classroom", "teacher", "midday meal", "college", "hostel", "शाळा", "विद्यालय"),
    "C021": ("bus stop", "bus", "st stand", "msrtc", "transport", "shelter"),
    "C022": ("agriculture", "farmer", "crop", "fertilizer", "seed", "krishi"),
    "C023": ("irrigation", "canal", "dam water", "water release"),
    "C024": ("veterinary", "livestock", "cattle", "stray dog", "animal"),
    "C025": ("ration", "pds", "fair price shop", "kerosene", "foodgrain", "राशन"),
    "C026": ("threat", "assault", "violence", "weapon", "extortion", "danger", "police", "immediate public safety", "धमकी", "धोका"),
    "C027": ("flood", "flooding", "storm", "cyclone", "tree fallen", "waterlogging", "पूर"),
    "C028": ("wrong department", "misrouted", "reassigned", "wrong desk"),
    "C029": ("repeated", "unresolved", "multiple times", "months pending", "no action"),
    "C030": ("confidential medical", "hiv", "mental health", "reproductive", "private medical", "stigma"),
}

_NANDED_TALUKAS: tuple[str, ...] = (
    "Nanded",
    "Ardhapur",
    "Mudkhed",
    "Bhokar",
    "Biloli",
    "Degloor",
    "Kandhar",
    "Loha",
    "Naigaon",
    "Hadgaon",
    "Kinwat",
    "Mahur",
    "Dharmabad",
    "Umri",
    "Himayatnagar",
    "Mukhed",
)

_NANDED_LOCALITIES: dict[str, tuple[str, float, float]] = {
    "vishnupuri": ("Vishnupuri, Nanded", 19.1116, 77.2912),
    "shivaji nagar": ("Shivaji Nagar, Nanded", 19.1572, 77.3095),
    "shivajinagar": ("Shivaji Nagar, Nanded", 19.1572, 77.3095),
    "शिवाजी नगर": ("Shivaji Nagar, Nanded", 19.1572, 77.3095),
    "विष्णुपुरी": ("Vishnupuri, Nanded", 19.1116, 77.2912),
    "vazirabad": ("Vazirabad, Nanded", 19.1525, 77.3175),
    "cidco": ("CIDCO, Nanded", 19.1744, 77.3282),
    "taroda": ("Taroda, Nanded", 19.1714, 77.3005),
    "wajegaon": ("Wajegaon, Nanded", 19.1247, 77.3422),
    "itwara": ("Itwara, Nanded", 19.1496, 77.3256),
    "ardhapur": ("Ardhapur", 19.2775, 77.3765),
    "mudkhed": ("Mudkhed", 19.1674, 77.5159),
    "bhokar": ("Bhokar", 19.2179, 77.6695),
    "biloli": ("Biloli", 18.7729, 77.7289),
    "degloor": ("Degloor", 18.5499, 77.5754),
    "kandhar": ("Kandhar", 18.8825, 77.1995),
    "loha": ("Loha", 18.9532, 77.1079),
    "naigaon": ("Naigaon", 18.8861, 77.5037),
    "hadgaon": ("Hadgaon", 19.4932, 77.6656),
    "kinwat": ("Kinwat", 19.6227, 78.2044),
    "mahur": ("Mahur", 19.8322, 77.9163),
    "dharmabad": ("Dharmabad", 18.9022, 77.8495),
    "umri": ("Umri", 19.0468, 77.6844),
    "himayatnagar": ("Himayatnagar", 19.4193, 77.9636),
    "mukhed": ("Mukhed", 18.7048, 77.3679),
}

_GATE_WARD_RE = re.compile(
    r"(?:ward\s*(?:no\.?|number)?\s*\d+|वॉर्ड\s*\d+|gate\s*(?:no\.?)?\s*\d+|गेट\s*(?:क्रमांक)?\s*[\d०-९]+|sector\s*\d+|colony\s+[a-z]+)",
    re.IGNORECASE,
)

_SENSITIVE_HINT_KEYWORDS: tuple[str, ...] = (
    "harassment", "harass", "ragging", "abuse", "assault", "stalking", "molest",
    "threat", "threaten", "violence", "child", "minor", "women safety", "domestic",
    "bribe", "corruption", "live wire", "exposed wire", "electrocution", "confidential",
    "छळ", "छळवणूक", "धमकी", "बाल", "महिला", "उत्पीड़न", "बच्चों", "उघडी तार",
)


def detect_language(text: str, hint: str | None = None) -> str:
    """Detect mr / hi / en reliably for Marathi, Hindi, Hinglish, and English inputs."""
    from app.core.multilingual import detect_spoken_language

    return detect_spoken_language(text, hint=hint)


def strip_prompt_injections(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection directives inside citizen text without touching genuine complaint text."""
    cleaned = text or ""
    flagged = False
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            cleaned = pat.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text, flagged


def normalize_to_english(text: str, *, source_lang: str = "auto", db: Session | None = None) -> str:
    """Translate MR/HI/mixed text to English via translate.py with civic glossary fallback."""
    from app.core.multilingual import enrich_english_for_classification

    if not text or not text.strip():
        return ""
    raw = text.strip()
    if source_lang == "en" and not _DEVANAGARI_RE.search(raw):
        return enrich_english_for_classification(raw, raw)

    translated, _provider = translate_text(raw, source=source_lang, target="en", db=db)
    # If offline fallback returned untranslated Devanagari or Romanized terms, apply civic word bridge
    if _DEVANAGARI_RE.search(translated) or any(
        k in translated.lower() for k in ("khadde", "paani", "gatar", "aahe", "nahi", "sadak", "naali", "bijli")
    ):
        bridge = translated
        for src_tok, en_tok in sorted(_CIVIC_TERM_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
            bridge = re.sub(re.escape(src_tok), f" {en_tok} ", bridge, flags=re.IGNORECASE)
        bridge = re.sub(r"\s+", " ", bridge).strip()
        if bridge:
            return enrich_english_for_classification(bridge, raw)
    return enrich_english_for_classification(translated.strip(), raw)


def extract_location(db: Session, text: str) -> tuple[str, str, float | None, float | None]:
    """Extract stated Nanded locality/taluka/ward from text. Never guesses if absent."""
    raw = (text or "").strip()
    if not raw:
        return "", "UNKNOWN", None, None

    lower = raw.lower()
    found_parts: list[str] = []
    loc_id = "UNKNOWN"
    lat: float | None = None
    lng: float | None = None

    # Check known Nanded localities & talukas
    for key, (label, k_lat, k_lng) in _NANDED_LOCALITIES.items():
        if key in lower:
            found_parts.append(label)
            loc_id = f"LOC-{key.upper().replace(' ', '_')}"
            lat, lng = k_lat, k_lng
            break

    if not found_parts:
        # Check DB jurisdictions dynamically
        depts = db.query(Department.jurisdictions_json).all()
        db_places: set[str] = set(_NANDED_TALUKAS)
        for (jlist,) in depts:
            for item in jlist or []:
                if item:
                    db_places.add(str(item).strip())
        for place in sorted(db_places, key=len, reverse=True):
            if place.lower() in lower:
                found_parts.append(place)
                loc_id = f"TALUKA-{place.upper().replace(' ', '_')}"
                break

    # Extract specific gate / ward / sector qualifiers
    qualifiers = [m.group(0).strip() for m in _GATE_WARD_RE.finditer(raw)]
    if qualifiers:
        qual_str = ", ".join(dict.fromkeys(qualifiers))
        if found_parts:
            full_loc = f"{found_parts[0]} ({qual_str})"
        else:
            full_loc = qual_str
            loc_id = f"AREA-{qualifiers[0].upper().replace(' ', '_')}"
        return full_loc, loc_id, lat, lng

    if found_parts:
        return found_parts[0], loc_id, lat, lng

    return "", "UNKNOWN", None, None


def extract_urgency(text_en: str, text_orig: str) -> str:
    """Determine LOW / MEDIUM / HIGH / CRITICAL urgency from stated safety/health/time clues."""
    combined = f"{text_en} {text_orig}".lower()
    if any(
        w in combined
        for w in (
            "critical", "emergency", "life threatening", "exposed wire", "live wire",
            "electric shock", "child", "minor", "assault", "harassment", "threat",
            "flood", "collapsed", "unconscious", "fire", "अत्यंत", "गंभीर", "धोका",
        )
    ):
        return "CRITICAL"
    if any(
        w in combined
        for w in (
            "high", "urgent", "immediately", "slipping", "accident", "heavy leak",
            "contaminated", "days without water", "bleeding", "ill", "sick", "night",
            "तातडी", "खूप", "गढूळ", "दुचाकी", "तुरंत",
        )
    ):
        return "HIGH"
    if any(w in combined for w in ("low", "minor delay", "routine", "trim", "paint", "कमी")):
        return "LOW"
    return "MEDIUM"


def compute_sentiment(text_en: str, text_orig: str, urgency: str) -> dict[str, Any]:
    """Compute sentiment {label, score, verified: False}."""
    combined = f"{text_en} {text_orig}".lower()
    if urgency == "CRITICAL" or any(
        w in combined for w in ("afraid", "scared", "harass", "threat", "child", "accident", "help", "urgent", "sick", "danger")
    ):
        return {"label": "DISTRESSED", "score": 0.86, "verified": False}
    if any(w in combined for w in ("bad", "broken", "leak", "pothole", "not working", "dirty", "delay", "problem", "issue", "नाही", "खराब")):
        return {"label": "NEGATIVE", "score": 0.68, "verified": False}
    if any(w in combined for w in ("thank", "resolved", "fixed", "good")):
        return {"label": "POSITIVE", "score": 0.72, "verified": False}
    return {"label": "NEUTRAL", "score": 0.50, "verified": False}


def match_category_master(
    db: Session,
    text_en: str,
    text_orig: str,
    *,
    requested_category: str | None = None,
    requested_subcategory: str | None = None,
) -> tuple[CategoryMaster | None, float, str]:
    """Match complaint text against CategoryMaster rows in DB cleanly and deterministically."""
    rows = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
    if not rows:
        return None, 0.0, "Category Master table is empty."

    # 1. Exact requested match if provided
    if requested_category and requested_subcategory:
        for r in rows:
            if (
                r.category.strip().lower() == requested_category.strip().lower()
                and r.subcategory.strip().lower() == requested_subcategory.strip().lower()
            ):
                return r, 0.94, f"Matched exact Category Master entry {r.category_id}."

    combined = f"{text_en} {text_orig}".lower()
    # Bridge any remaining non-English words for matching
    bridged = combined
    for src_tok, en_tok in _CIVIC_TERM_MAP.items():
        if src_tok in combined:
            bridged += f" {en_tok}"

    best_row: CategoryMaster | None = None
    best_score = 0.0
    matched_terms: list[str] = []

    for r in rows:
        score = 0.0
        hits: list[str] = []
        kws = _CATEGORY_KEYWORDS.get(r.category_id, ())
        for kw in kws:
            if kw in bridged:
                weight = 0.35 if " " in kw else 0.25
                score += weight
                hits.append(kw)

        # Dynamic token overlap with category & subcategory labels (handles Admin-added categories like C031!)
        label_tokens = [
            tok for tok in re.findall(r"[a-z0-9]+", f"{r.category} {r.subcategory}".lower()) if len(tok) >= 3
        ]
        for tok in label_tokens:
            if tok in bridged:
                score += 0.22
                hits.append(tok)

        if score > best_score:
            best_score = score
            best_row = r
            matched_terms = hits

    if best_row is None or best_score < 0.20:
        return None, 0.42, "No strong Category Master keyword match; flagged for human review (R-07)."

    confidence = min(0.95, round(0.62 + best_score * 0.35, 3))
    reason = f"Matched {best_row.category_id} ({best_row.category} > {best_row.subcategory}) via keywords: {', '.join(matched_terms[:4])}."
    return best_row, confidence, reason


def compute_missing_details(location: str, description_en: str, has_photos: bool = False) -> list[str]:
    """Determine missing details list (location is critical if missing; photo is optional)."""
    missing: list[str] = []
    if not location or not location.strip():
        missing.append("location")
    if len((description_en or "").strip()) < 15:
        missing.append("more_description")
    if not _GATE_WARD_RE.search(location or "") and location:
        missing.append("landmark_or_ward")
    if not has_photos:
        missing.append("photo_optional")
    return missing


def detect_possibly_sensitive(text_en: str, text_orig: str, master_row: CategoryMaster | None) -> bool:
    """Hint whether complaint text suggests sensitivity (Agent 2 still holds authority)."""
    if master_row and (master_row.sensitive or master_row.identity_hiding):
        return True
    combined = f"{text_en} {text_orig}".lower()
    return any(kw in combined for kw in _SENSITIVE_HINT_KEYWORDS)


def sanitize_free_text(text: str) -> str:
    """Scrub phones/emails/IDs from text shown to non-privileged callers."""
    scrubbed, _ = redact_text(text or "")
    return scrubbed
