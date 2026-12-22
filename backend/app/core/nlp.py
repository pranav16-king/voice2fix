"""Multilingual (MR/HI/EN) deterministic civic NLP, gazetteer lookup, and prompt-injection defense."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.redact import redact_text
from app.core.translate import translate_text
from app.db.models import CategoryMaster, Department, GrievanceHistory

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
    "C004": (
        "irregular water", "no water", "water supply", "low pressure", "water shortage",
        "पाणी येत नाही", "पाणी आले नाही", "आलेलं नाही", "आलेले नाही", "पाणी बंद", "पाणी नाही",
        "पाणीपुरवठा", "पानी नहीं",
    ),
    "C005": ("water quality", "dirty water", "contaminated", "smelly water", "muddy water", "गढूळ", "दूषित पाणी"),
    "C006": ("waste collection", "garbage", "trash", "dustbin", "garbage van", "कचरा", "kachra"),
    "C007": ("open dumping", "litter", "garbage dump", "rubbish", "dumping"),
    "C008": ("drain", "drainage", "sewer", "clogged", "blocked drain", "overflowing gutter", "गटार", "नाली", "gatar"),
    "C009": ("streetlight", "street light", "lamp post", "dark road", "bulb", "दिवा", "स्ट्रीटलाइट"),
    "C010": (
        "exposed wire", "live wire", "electric shock", "sparking", "transformer", "electrical hazard",
        "electric pole", "broken pole", "wire", "fallen wire", "उघडी तार", "खुला तार",
        "वीज धोका", "वीज", "खांब", "तार", "तुटून", "शॉर्ट सर्किट", "करंट",
    ),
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

_GATE_WARD_RE = re.compile(
    r"(?:ward\s*(?:no\.?|number)?\s*\d+|वॉर्ड\s*\d+|प्रभाग\s*[\d०-९]+|gate\s*(?:no\.?)?\s*\d+|गेट\s*(?:क्रमांक)?\s*[\d०-९]+|sector\s*\d+)",
    re.IGNORECASE,
)

# Canonical Nanded district localities mapping MR/HI/EN spelling variants to dataset entities.
_NANDED_LOCALITY_ALIASES: dict[str, str] = {
    "cidco": "CIDCO",
    "सिडको": "CIDCO",
    "सिडकोत": "CIDCO",
    "सिड़को": "CIDCO",
    "itwara": "Itwara",
    "इतवारा": "Itwara",
    "ईतवारा": "Itwara",
    "shivaji nagar": "Shivaji Nagar",
    "shivajinagar": "Shivaji Nagar",
    "शिवाजी नगर": "Shivaji Nagar",
    "शिवाजीनगर": "Shivaji Nagar",
    "taroda": "Taroda",
    "तरोडा": "Taroda",
    "तरोड़ा": "Taroda",
    "vazirabad": "Vazirabad",
    "wazirabad": "Vazirabad",
    "वजिराबाद": "Vazirabad",
    "वजीराबाद": "Vazirabad",
}

_GENERIC_LOCALITY_WORDS = frozenset({
    "colony", "road", "nagar", "marg", "lane", "area", "society",
    "sector", "street", "chowk", "stop", "village",
})
_LOCALITY_STOPWORDS = frozenset({
    "the", "a", "an", "this", "that", "our", "my", "your", "their", "his", "her",
    "near", "at", "in", "on", "from", "around", "for", "of", "to", "by", "with",
    "is", "are", "was", "were", "no", "not", "has", "have", "had",
    "hai", "hain", "raha", "rahi", "rahe", "humse", "hamare", "mera", "meri", "mere",
    "ke", "ki", "ka", "ko", "se", "me", "mein", "par", "pe", "per",
    "ahe", "aahe", "nahi", "majha", "majhi", "majhya", "aamchya", "aamcha", "aamchi",
    "mandi",
})

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_WORD_NUMBERS: dict[str, int] = {
    "one": 1, "एक": 1,
    "two": 2, "दोन": 2, "दो": 2,
    "three": 3, "तीन": 3,
    "four": 4, "चार": 4,
    "five": 5, "पाच": 5, "पाँच": 5, "पांच": 5,
    "six": 6, "सहा": 6, "छह": 6, "छे": 6,
    "seven": 7, "सात": 7,
    "eight": 8, "आठ": 8,
    "nine": 9, "नऊ": 9, "नौ": 9,
    "ten": 10, "दहा": 10, "दस": 10,
    "twelve": 12, "बारा": 12, "बारह": 12,
    "fifteen": 15, "पंधरा": 15, "पंद्रह": 15,
    "twenty": 20, "वीस": 20, "बीस": 20,
    "twenty-five": 25, "twenty five": 25, "पंचवीस": 25, "पच्चीस": 25,
    "thirty": 30, "तीस": 30,
    "forty": 40, "चाळीस": 40, "चालीस": 40,
    "fifty": 50, "पन्नास": 50, "पचास": 50,
    "sixty": 60, "साठ": 60,
    "seventy": 70, "सत्तर": 70,
    "seventy-five": 75, "seventy five": 75, "पंच्याहत्तर": 75, "पचहत्तर": 75,
    "eighty": 80, "ऐंशी": 80, "अस्सी": 80,
    "ninety": 90, "नव्वद": 90, "नब्बे": 90,
    "hundred": 100, "शंभर": 100, "सौ": 100,
    "दीडशे": 150, "दोनशे": 200, "दो सौ": 200,
    "पाचशे": 500, "पाँच सौ": 500, "पांच सौ": 500,
}
_NUM_PATTERN = "|".join(re.escape(k) for k in sorted(_WORD_NUMBERS, key=len, reverse=True))
_DURATION_UNIT_MAP: tuple[tuple[str, str], ...] = (
    ("दिवसांपासून|दिवसांचे|दिवसांची|दिवसां|दिवस|दिनों\\s+से|दिन\\s+से|दिन|days|day", "day"),
    ("आठवड्यांपासून|आठवड्या|आठवडे|हफ्तों\\s+से|हफ्ते\\s+से|हफ्ते|हफ्ता|weeks|week", "week"),
    ("महिन्यांपासून|महिन्या|महिने|महीनों\\s+से|महीने\\s+से|महीने|महीना|months|month", "month"),
    ("तासांपासून|तासां|तास|घंटों\\s+से|घंटे\\s+से|घंटे|घंटा|hours|hour", "hour"),
)
_DURATION_RES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (
        re.compile(
            rf"(?:^|[\s,.;:।()\-])(?P<num>\d+|{_NUM_PATTERN})\s+(?:{units})(?:$|[\s,.;:।()\-])",
            re.IGNORECASE,
        ),
        singular,
    )
    for units, singular in _DURATION_UNIT_MAP
)
_HOUSEHOLDS_RE = re.compile(
    rf"(?:^|[\s,.;:।()\-])(?P<num>\d+|{_NUM_PATTERN})\s+(?:घरांना|घरांची|घरांचा|घरां|घरे|कुटुंबांना|कुटुंबे|घरों|घर|परिवारों|परिवार|households|household|houses|house|homes|home|families|family)(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)

_TALUKA_ALIASES: dict[str, str] = {
    "nanded": "Nanded",
    "नांदेड": "Nanded",
    "ardhapur": "Ardhapur",
    "अर्धापूर": "Ardhapur",
    "mudkhed": "Mudkhed",
    "मुदखेड": "Mudkhed",
    "bhokar": "Bhokar",
    "भोकर": "Bhokar",
    "biloli": "Biloli",
    "बिलोली": "Biloli",
    "degloor": "Degloor",
    "देगलूर": "Degloor",
    "kandhar": "Kandhar",
    "कंधार": "Kandhar",
    "loha": "Loha",
    "लोहा": "Loha",
    "naigaon": "Naigaon",
    "नायगाव": "Naigaon",
    "hadgaon": "Hadgaon",
    "हदगाव": "Hadgaon",
    "kinwat": "Kinwat",
    "किनवट": "Kinwat",
    "mahur": "Mahur",
    "माहूर": "Mahur",
    "dharmabad": "Dharmabad",
    "धर्माबाद": "Dharmabad",
    "umri": "Umri",
    "उमरी": "Umri",
    "himayatnagar": "Himayatnagar",
    "हिमायतनगर": "Himayatnagar",
    "mukhed": "Mukhed",
    "मुखेड": "Mukhed",
}

_LOCALITY_PHRASE_RE = re.compile(
    r"\b([A-Za-z][A-Za-z0-9\-']*(?:\s+[A-Za-z0-9\-']+){0,3}\s+(?:town|nagar|colony|road|marg|lane|chowk|bazaar|market|village|gram|sector|ward|gate|society|camp|peth|wadi|pada|stop))\b",
    re.IGNORECASE,
)

_SENSITIVE_HINT_KEYWORDS: tuple[str, ...] = (
    "harassment", "harass", "ragging", "abuse", "assault", "stalking", "molest",
    "threat", "threaten", "violence", "child", "minor", "women safety", "domestic",
    "bribe", "corruption", "live wire", "exposed wire", "electrocution", "confidential",
    "electric pole", "fallen wire", "तार तुटून", "उघडी तार", "वीज धोका", "current",
    "छळ", "छळवणूक", "धमकी", "बाल", "महिला", "उत्पीड़न", "बच्चों",
)

_ELECTRICAL_CURRENT_RE = re.compile(
    r"\b(?:electric(?:al)?\s+current|current\s+(?:shock|leak|flow|wire|pole)|(?:wire|pole|shock|transformer|वीज|तार|खांब).{0,25}\bcurrent\b)",
    re.IGNORECASE,
)


def normalize_locality_alias(name: str) -> str:
    """Normalize known Nanded locality variants (e.g. Wazirabad -> Vazirabad, सिडको -> CIDCO)."""
    clean = (name or "").strip()
    if not clean:
        return ""
    return _NANDED_LOCALITY_ALIASES.get(clean.lower(), clean)


def is_valid_locality_name(name: str, taluka: str = "") -> bool:
    """Reject bare generic locality terms and stopword-only phrases."""
    clean = (name or "").strip(" ,.-")
    if not clean or len(clean) < 4:
        return False
    if taluka and clean.lower() == taluka.lower():
        return False
    if clean.lower() in _NANDED_LOCALITY_ALIASES:
        return True
    if not clean.isascii():
        return True
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9\-']+", clean)]
    if not tokens:
        return False
    if len(tokens) == 1 and tokens[0] in _GENERIC_LOCALITY_WORDS:
        return False
    if all(t in _GENERIC_LOCALITY_WORDS or t in _LOCALITY_STOPWORDS for t in tokens):
        return False
    head_tokens = tokens[:-1] if tokens[-1] in _GENERIC_LOCALITY_WORDS else tokens
    if not head_tokens or all(t in _GENERIC_LOCALITY_WORDS or t in _LOCALITY_STOPWORDS for t in head_tokens):
        return False
    return True


def _parse_numeric_token(token: str) -> int | None:
    norm = (token or "").strip().lower()
    if not norm:
        return None
    if norm in _WORD_NUMBERS:
        return _WORD_NUMBERS[norm]
    if norm.isdigit():
        val = int(norm)
        return val if val > 0 else None
    return None


def extract_duration_and_households(text: str) -> dict[str, str | int | None]:
    """Extract grounded duration_text and affected_households from citizen text without inventing numbers."""
    raw = (text or "").translate(_DEVANAGARI_DIGITS).strip()
    if not raw:
        return {"duration_text": None, "affected_households": None}

    duration_text: str | None = None
    for pat, singular in _DURATION_RES:
        m = pat.search(raw)
        if m:
            num = _parse_numeric_token(m.group("num"))
            if num and num > 0:
                unit = singular if num == 1 else f"{singular}s"
                duration_text = f"{num} {unit}"
                break

    affected_households: int | None = None
    m_hh = _HOUSEHOLDS_RE.search(raw)
    if m_hh:
        num = _parse_numeric_token(m_hh.group("num"))
        if num and num > 0:
            affected_households = num

    return {
        "duration_text": duration_text,
        "affected_households": affected_households,
    }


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
    """Translate MR/HI/mixed text dynamically to English via GoogleTranslator + cache."""
    if not text or not text.strip():
        return ""
    raw = text.strip()
    if source_lang == "en" and not _DEVANAGARI_RE.search(raw):
        return raw

    translated, _provider = translate_text(raw, source=source_lang, target="en", db=db)
    return (translated or raw).strip()


def extract_taluka_and_locality(
    db: Session, text: str
) -> tuple[str, str, str, str, float | None, float | None]:
    """Extract grounded (combined_location, taluka, locality, location_id, lat, lng) from citizen text."""
    raw = (text or "").strip()
    if not raw:
        return "", "", "", "UNKNOWN", None, None

    lower = raw.lower()
    taluka = ""
    locality = ""
    loc_id = "UNKNOWN"
    lat: float | None = None
    lng: float | None = None

    # 1. Resolve Taluka against active Department jurisdictions + localized taluka aliases.
    depts = db.query(Department.jurisdictions_json).all()
    taluka_map: dict[str, str] = dict(_TALUKA_ALIASES)
    for (jlist,) in depts:
        for item in jlist or []:
            clean = str(item or "").strip()
            if clean:
                taluka_map.setdefault(clean.lower(), clean)

    for token_lower, canonical in sorted(taluka_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        if token_lower.isascii():
            if re.search(rf"\b{re.escape(token_lower)}\b", lower):
                taluka = canonical
                loc_id = f"JURISDICTION-{canonical.upper().replace(' ', '_')}"
                break
        elif token_lower in lower:
            taluka = canonical
            loc_id = f"JURISDICTION-{canonical.upper().replace(' ', '_')}"
            break

    # 2. Match canonical Nanded locality aliases FIRST, then GrievanceHistory rows, then guarded phrases.
    matched_locs: list[str] = []
    for alias, canonical in sorted(_NANDED_LOCALITY_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if alias.isascii():
            if re.search(rf"\b{re.escape(alias)}\b", lower):
                matched_locs.append(canonical)
                break
        elif alias in lower:
            matched_locs.append(canonical)
            break

    if not matched_locs:
        known_localities = [
            str(r[0]).strip()
            for r in db.query(GrievanceHistory.broad_location_locality).distinct().all()
            if r[0] and str(r[0]).strip()
        ]
        for cand in sorted(known_localities, key=len, reverse=True):
            if len(cand) < 4:
                continue
            if re.search(rf"\b{re.escape(cand.lower())}\b", lower):
                canonical = normalize_locality_alias(cand)
                if is_valid_locality_name(canonical, taluka):
                    matched_locs.append(canonical)
                    break

    if not matched_locs:
        for m in _LOCALITY_PHRASE_RE.finditer(raw):
            phrase = re.sub(
                r"^(?:(?:near|at|in|on|from|around|for|the|a|an|our|my|this|that|raha|rahi|rahe|hai|hain|to|of|by|me|mein|se|ke|ki|ka)\s+)+",
                "",
                m.group(1).strip(),
                flags=re.IGNORECASE,
            ).strip()
            phrase = normalize_locality_alias(phrase)
            if is_valid_locality_name(phrase, taluka) and phrase not in matched_locs:
                matched_locs.append(phrase)

    qualifiers = [m.group(0).strip() for m in _GATE_WARD_RE.finditer(raw)]
    if matched_locs:
        locality = matched_locs[0]
        if qualifiers:
            extra_quals = [q for q in qualifiers if q.lower() not in locality.lower()]
            if extra_quals:
                locality = f"{locality} ({', '.join(dict.fromkeys(extra_quals))})"
    elif qualifiers:
        locality = ", ".join(dict.fromkeys(qualifiers))

    if taluka and locality:
        combined = locality if taluka.lower() in locality.lower() else f"{locality}, {taluka}"
    elif locality:
        combined = locality
        if loc_id == "UNKNOWN":
            loc_id = f"AREA-{locality.split()[0].upper().replace(' ', '_')}"
    elif taluka:
        combined = taluka
    else:
        combined = ""

    return combined, taluka, locality, loc_id, lat, lng


def extract_location(db: Session, text: str) -> tuple[str, str, float | None, float | None]:
    """Extract a stated locality/taluka/ward. Never manufacture coordinates."""
    combined, _, _, loc_id, lat, lng = extract_taluka_and_locality(db, text)
    return combined, loc_id, lat, lng


def extract_urgency(text_en: str, text_orig: str) -> str:
    """Determine LOW / MEDIUM / HIGH / CRITICAL urgency from stated safety/health/time clues."""
    combined = f"{text_en} {text_orig}".lower()
    if any(
        w in combined
        for w in (
            "critical", "emergency", "life threatening", "exposed wire", "live wire",
            "electric shock", "electric pole", "fallen wire", "broken pole", "short circuit",
            "तार तुटून", "उघडी तार", "वीज धोका", "शॉर्ट सर्किट", "करंट",
            "child", "minor", "assault", "harassment", "threat",
            "flood", "collapsed", "unconscious", "fire", "अत्यंत", "गंभीर", "धोका",
        )
    ) or ("wire" in combined and any(t in combined for t in ("तुटून", "fallen", "broken", "down", "hanging"))):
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
    bridged = combined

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


def compute_missing_details(
    location: str,
    description_en: str,
    *,
    taluka: str = "",
    locality: str = "",
    has_photos: bool = False,
    photo_declined: bool = False,
) -> list[str]:
    """Determine missing details list (location is critical if missing; photo is optional)."""
    missing: list[str] = []
    has_loc = bool((location or "").strip() or (taluka or "").strip() or (locality or "").strip())
    if not has_loc:
        missing.append("location")
    if len((description_en or "").strip()) < 15:
        missing.append("more_description")
    if has_loc and not (taluka or "").strip() and not (locality or "").strip():
        pass
    elif has_loc and not _GATE_WARD_RE.search(location or "") and not (locality or "").strip():
        missing.append("landmark_or_ward")
    if not has_photos and not photo_declined:
        missing.append("photo_optional")
    return missing


def detect_possibly_sensitive(text_en: str, text_orig: str, master_row: CategoryMaster | None) -> bool:
    """Hint whether complaint text suggests sensitivity (Agent 2 still holds authority)."""
    if master_row and (master_row.sensitive or master_row.identity_hiding):
        return True
    combined = f"{text_en} {text_orig}".lower()
    for kw in _SENSITIVE_HINT_KEYWORDS:
        if kw == "current":
            if _ELECTRICAL_CURRENT_RE.search(combined):
                return True
        elif kw in combined:
            return True
    return False


def sanitize_free_text(text: str) -> str:
    """Scrub phones/emails/IDs from text shown to non-privileged callers."""
    scrubbed, _ = redact_text(text or "")
    return scrubbed
