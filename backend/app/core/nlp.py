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

_GATE_WARD_RE = re.compile(
    r"(?:ward\s*(?:no\.?|number)?\s*\d+|वॉर्ड\s*\d+|प्रभाग\s*[\d०-९]+|gate\s*(?:no\.?)?\s*\d+|गेट\s*(?:क्रमांक)?\s*[\d०-९]+|sector\s*\d+|colony\s+[a-z]+)",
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

    # 2. Match known localities from GrievanceHistory + explicit area/road/ward/gate phrases.
    known_localities = [
        str(r[0]).strip()
        for r in db.query(GrievanceHistory.broad_location_locality).distinct().all()
        if r[0] and str(r[0]).strip()
    ]
    matched_locs: list[str] = []
    for cand in sorted(known_localities, key=len, reverse=True):
        if len(cand) < 4:
            continue
        if re.search(rf"\b{re.escape(cand.lower())}\b", lower):
            matched_locs.append(cand)
            break

    for m in _LOCALITY_PHRASE_RE.finditer(raw):
        phrase = re.sub(r"^(?:near|at|in|on|from|around|for)\s+", "", m.group(1).strip(), flags=re.IGNORECASE).strip()
        if phrase and phrase.lower() != taluka.lower() and phrase not in matched_locs:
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
    return any(kw in combined for kw in _SENSITIVE_HINT_KEYWORDS)


def sanitize_free_text(text: str) -> str:
    """Scrub phones/emails/IDs from text shown to non-privileged callers."""
    scrubbed, _ = redact_text(text or "")
    return scrubbed
