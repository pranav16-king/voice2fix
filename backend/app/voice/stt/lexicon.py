"""Authoritative domain lexicon, language-specific prompts, entity normalizer & quality checks.

Loads real Nanded talukas, localities, categories, and departments from MongoDB,
docs/datasets/, and backend/app/core/places.json (handling [name, lat, lon] arrays).
Caches results in memory and Redis L1/L2 (when configured). Zero fake business data.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from app.core.config import get_settings
from app.core.mongo_orm import Session
from app.db.models import CategoryMaster, Department

logger = logging.getLogger("voice2fix.voice.stt.lexicon")

_PLACES_PATH = Path(__file__).resolve().parents[2] / "core" / "places.json"
_CACHE_TTL_S = 3600.0
_lock = threading.Lock()
_lexicon_cache: dict[str, Any] = {"data": None, "expires_at": 0.0}

# Language-specific compact anchor prompts keep Devanagari token counts safely below
# Groq Whisper's 224-token prompt ceiling while biasing civic vocabulary accurately.
_LANG_ANCHORS: dict[str, tuple[str, ...]] = {
    "mr": (
        "नांदेड",
        "अर्धापूर",
        "सिडको",
        "वजिराबाद",
        "पाणीपुरवठा",
        "पाणी गळती",
        "वीजपुरवठा",
        "महावितरण",
        "खड्डे",
        "कचरा",
        "गटार",
        "प्रभाग",
        "महानगरपालिका",
        "Nanded",
        "Ardhapur",
    ),
    "hi": (
        "नांदेड़",
        "अर्धापुर",
        "सिडको",
        "वजीराबाद",
        "पानी रिसाव",
        "बिजली",
        "सड़क",
        "गड्ढे",
        "कचरा",
        "नाली",
        "वार्ड",
        "नगरपालिका",
        "Nanded",
        "Ardhapur",
    ),
    "en": (
        "Voice2Fix",
        "Nanded",
        "Ardhapur",
        "Vazirabad",
        "CIDCO",
        "Itwara",
        "Shivaji Nagar",
        "Taroda",
        "Bhokar",
        "Degloor",
        "Mukhed",
        "pipeline leakage",
        "streetlight",
        "pothole",
        "drainage",
        "garbage",
        "ward",
        "taluka",
    ),
    "auto": (
        "Voice2Fix",
        "Nanded",
        "Ardhapur",
        "CIDCO",
        "Vazirabad",
        "पाणी गळती",
        "कचरा",
        "गटार",
        "पानी रिसाव",
        "बिजली",
        "pipeline leakage",
        "pothole",
        "drainage",
    ),
}

# Same-script spelling variants (README explicitly documents Vazirabad/Wazirabad & Deglur/Degloor).
# Never silently transliterate Devanagari place names into Latin inside citizen display text.
_CANONICAL_ALIASES: dict[str, tuple[str, str]] = {
    "wazirabad": ("Vazirabad", "locality"),
    "deglur": ("Degloor", "taluka"),
    "ardhapoor": ("Ardhapur", "taluka"),
    "shivajinagar": ("Shivaji Nagar", "locality"),
    "सिड़को": ("सिडको", "locality"),
    "ईतवारा": ("इतवारा", "locality"),
    "शिवाजीनगर": ("शिवाजी नगर", "locality"),
    "तरोड़ा": ("तरोडा", "locality"),
    "वजीराबाद": ("वजिराबाद", "locality"),
    "अर्धापुर": ("अर्धापूर", "taluka"),
}

_STOP_SKIP = frozenset({
    "there", "their", "where", "which", "would", "could", "should", "about", "after",
    "water", "house", "school", "street", "light", "drain", "power", "issue", "please",
    "complaint", "grievance", "status", "history", "today", "three", "days", "money",
    "people", "nagar", "colony", "market", "sector", "check", "update", "cancel", "submit",
})

# Scripts outside MR/HI/EN that reliably indicate Whisper hallucination on Indian civic speech.
_UNEXPECTED_SCRIPT_RE = re.compile(
    r"[\u0E00-\u0E7F\uAC00-\uD7AF\u0400-\u04FF\u4E00-\u9FFF\u3040-\u30FF\u0600-\u06FF\u0590-\u05FF]"
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_REPEATED_PHRASE_RE = re.compile(
    r"(?:^|\s)(\S+(?:\s+\S+){0,2})(?:\s+\1){3,}(?=\s|$)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)?")


def _extract_places_names(raw: Any) -> list[str]:
    """Extract clean place names from places.json (handles [name, lat, lon], dicts, and strings)."""
    names: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, list) and item:
                val = str(item[0] or "").strip()
            elif isinstance(item, dict):
                val = str(item.get("name") or item.get("taluka") or "").strip()
            elif isinstance(item, str):
                val = item.strip()
            else:
                val = ""
            if val and val not in names:
                names.append(val)
    elif isinstance(raw, dict):
        for key in ("talukas", "localities", "places"):
            vals = raw.get(key)
            if isinstance(vals, list):
                for name in _extract_places_names(vals):
                    if name not in names:
                        names.append(name)
    return names


def load_domain_lexicon(db: Session | None = None) -> dict[str, list[str]]:
    """Load real Nanded talukas, localities, categories, and departments (cached mem + Redis)."""
    now = time.monotonic()
    with _lock:
        if _lexicon_cache["data"] is not None and now < float(_lexicon_cache["expires_at"]):
            return _lexicon_cache["data"]

    try:
        from app.core import redis_cache

        cached = redis_cache.cache_get_json("stt_lexicon", "v1")
        if isinstance(cached, dict) and cached.get("talukas"):
            with _lock:
                _lexicon_cache["data"] = cached
                _lexicon_cache["expires_at"] = now + _CACHE_TTL_S
            return cached
    except Exception:
        pass

    talukas: set[str] = set()
    localities: set[str] = set()
    categories: set[str] = set()
    departments: set[str] = set()

    if _PLACES_PATH.is_file():
        try:
            raw_places = json.loads(_PLACES_PATH.read_text(encoding="utf-8"))
            for name in _extract_places_names(raw_places):
                talukas.add(name)
        except Exception as exc:
            logger.debug("places.json parse skipped: %s", type(exc).__name__)

    ds_dir = get_settings().datasets_dir
    hist_csv = ds_dir / "mock_grievance_history.csv"
    if hist_csv.is_file():
        try:
            with hist_csv.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    t = str(row.get("broad_location_taluka") or "").strip()
                    loc = str(row.get("broad_location_locality") or "").strip()
                    if t:
                        talukas.add(t)
                    if loc:
                        localities.add(loc)
        except Exception as exc:
            logger.debug("history CSV lexicon skipped: %s", type(exc).__name__)

    cat_csv = ds_dir / "grievance_category_master.csv"
    if cat_csv.is_file():
        try:
            with cat_csv.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    for col in ("category", "subcategory"):
                        val = str(row.get(col) or "").strip()
                        if val:
                            categories.add(val)
                    dep = str(row.get("responsible_department") or "").strip()
                    if dep:
                        departments.add(dep)
        except Exception as exc:
            logger.debug("category CSV lexicon skipped: %s", type(exc).__name__)

    if db is not None:
        try:
            for c in db.query(CategoryMaster).limit(60).all():
                for val in (getattr(c, "category", None), getattr(c, "subcategory", None)):
                    clean = str(val or "").strip()
                    if clean:
                        categories.add(clean)
            for d in db.query(Department).limit(60).all():
                clean = str(getattr(d, "department_name", None) or "").strip()
                if clean:
                    departments.add(clean)
        except Exception as exc:
            logger.debug("DB lexicon lookup skipped: %s", type(exc).__name__)

    data = {
        "talukas": sorted(talukas),
        "localities": sorted(localities),
        "categories": sorted(categories),
        "departments": sorted(departments),
    }
    with _lock:
        _lexicon_cache["data"] = data
        _lexicon_cache["expires_at"] = now + _CACHE_TTL_S
    try:
        from app.core import redis_cache

        redis_cache.cache_set_json("stt_lexicon", "v1", data, ttl_s=int(_CACHE_TTL_S))
    except Exception:
        pass
    return data


def _append_terms_bounded(terms: list[str], max_chars: int) -> str:
    parts: list[str] = []
    seen_lower: set[str] = set()
    length = 0
    for term in terms:
        clean = str(term or "").strip()
        low = clean.lower()
        if not clean or low in seen_lower:
            continue
        sep = 2 if parts else 0
        if length + sep + len(clean) > max_chars:
            if not parts:
                return clean[:max_chars]
            break
        parts.append(clean)
        seen_lower.add(low)
        length += sep + len(clean)
    return ", ".join(parts)


def build_language_prompt(
    db: Session | None = None,
    *,
    language: str | None = None,
    hint_text: str = "",
    max_base_chars: int = 220,
    max_full_chars: int = 260,
) -> str:
    """Build a language-specific compact civic prompt safely within Whisper's token limit."""
    lang_key = (language or "auto").strip().lower().split("-", 1)[0]
    if lang_key not in _LANG_ANCHORS:
        lang_key = "auto"

    lex = load_domain_lexicon(db)
    terms: list[str] = list(_LANG_ANCHORS[lang_key])
    # Fill remaining budget with real Nanded talukas, localities, and subcategories.
    for t in lex.get("talukas", []):
        terms.append(t)
    for loc in lex.get("localities", []):
        if " Town" not in loc:
            terms.append(loc)
    for cat in lex.get("categories", []):
        terms.append(cat)

    base = _append_terms_bounded(terms, max_base_chars)
    extra = (hint_text or "").strip()
    if not extra:
        return base[:max_base_chars]
    remaining = max_full_chars - len(base) - 2
    if remaining <= 0:
        return base[:max_full_chars]
    return f"{base}. {extra[:remaining]}"[:max_full_chars]


def normalize_civic_entities(
    text: str,
    *,
    db: Session | None = None,
    min_score: float = 89.0,
) -> tuple[str, list[dict[str, Any]]]:
    """Return (normalized_text, corrections) using conservative RapidFuzz matching on Nanded entities.

    Preserves the citizen's raw phrasing; only corrects high-confidence single-word or
    explicit alias matches against real dataset talukas and localities.
    """
    raw = (text or "").strip()
    if not raw:
        return raw, []

    lex = load_domain_lexicon(db)
    candidates: list[tuple[str, str, str]] = []  # (lower_key, canonical, kind)
    seen: set[str] = set()
    for t in lex.get("talukas", []):
        low = t.lower()
        if low not in seen and " " not in t and len(t) >= 5:
            candidates.append((low, t, "taluka"))
            seen.add(low)
    for loc in lex.get("localities", []):
        base = loc.replace(" Town", "").strip()
        low = base.lower()
        if low not in seen and " " not in base and len(base) >= 5:
            candidates.append((low, base, "locality"))
            seen.add(low)

    corrections: list[dict[str, Any]] = []
    out = raw

    # Explicit alias replacements (handles Wazirabad->Vazirabad, Deglur->Degloor, Devanagari names).
    for alias, (canonical, kind) in _CANONICAL_ALIASES.items():
        if alias == canonical.lower():
            continue
        if alias.isascii():
            pat = re.compile(rf"\b{re.escape(alias)}\b", re.IGNORECASE)
        else:
            pat = re.compile(re.escape(alias))
        if pat.search(out):
            new_out = pat.sub(canonical, out)
            if new_out != out:
                corrections.append({"from": alias, "to": canonical, "kind": kind, "score": 100.0})
                out = new_out

    # Conservative fuzzy fix for single Latin tokens (never touches short/common words).
    replacements: list[tuple[str, str, str, float]] = []
    for match in _TOKEN_RE.finditer(out):
        token = match.group(0)
        low = token.lower()
        if len(low) < 5 or low in _STOP_SKIP or low in seen or low in _CANONICAL_ALIASES:
            continue
        best_canon = ""
        best_kind = ""
        best_score = 0.0
        for cand_low, cand_canon, cand_kind in candidates:
            if abs(len(cand_low) - len(low)) > 2:
                continue
            score = float(fuzz.ratio(low, cand_low))
            if score > best_score:
                best_score = score
                best_canon = cand_canon
                best_kind = cand_kind
        if best_canon and best_score >= min_score and best_canon.lower() != low:
            # Guard against replacing arbitrary English words with same-first-letter mismatches
            if token[0].lower() == best_canon[0].lower():
                replacements.append((token, best_canon, best_kind, round(best_score, 1)))

    for src, dst, kind, score in replacements:
        pat = re.compile(rf"\b{re.escape(src)}\b")
        if pat.search(out):
            out = pat.sub(dst, out, count=1)
            corrections.append({"from": src, "to": dst, "kind": kind, "score": score})

    return out, corrections


def assess_transcript_quality(
    text: str,
    *,
    requested_lang: str | None = None,
    confidence: float | None = None,
    snr_db: float | None = None,
    vad_has_speech: bool = True,
) -> tuple[bool, list[str]]:
    """Honestly flag suspicious, low-confidence, looping, or foreign-script transcripts."""
    clean = (text or "").strip()
    if not clean:
        return False, []

    reasons: list[str] = []
    if _UNEXPECTED_SCRIPT_RE.search(clean):
        reasons.append("unexpected_script")
    if _REPEATED_PHRASE_RE.search(clean):
        reasons.append("repetition_loop")
    if confidence is not None and confidence < 0.45:
        reasons.append("low_acoustic_confidence")
    if not vad_has_speech and confidence is not None and confidence < 0.70:
        reasons.append("weak_vad_evidence")
    if snr_db is not None and snr_db < 3.0 and (confidence is None or confidence < 0.65):
        reasons.append("very_low_snr")

    req = (requested_lang or "").strip().lower().split("-", 1)[0]
    if req in {"mr", "hi"} and not _DEVANAGARI_RE.search(clean):
        latin_words = _LATIN_WORD_RE.findall(clean)
        if len(latin_words) >= 3 and (confidence is not None and confidence < 0.62):
            reasons.append("script_mismatch_low_confidence")

    return bool(reasons), reasons


def clear_lexicon_cache_for_tests() -> None:
    with _lock:
        _lexicon_cache["data"] = None
        _lexicon_cache["expires_at"] = 0.0
