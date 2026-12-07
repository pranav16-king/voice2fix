"""Multilingual translation service (EN / MR / HI) via deep_translator + SQLite cache + civic glossary."""

from __future__ import annotations

import hashlib
import logging
import time
from collections import OrderedDict
from typing import Any

from deep_translator import GoogleTranslator
from deep_translator.exceptions import TooManyRequests
from sqlalchemy.orm import Session

from app.db.models import TranslationCache

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = frozenset({"en", "mr", "hi"})
SUPPORTED_SOURCES = frozenset({"auto", "en", "mr", "hi"})

# Bounded in-memory LRU cache to avoid redundant DB/network lookups on hot UI strings
_MEM_CACHE_MAX = 2048
_MEM_CACHE: OrderedDict[str, tuple[str, str]] = OrderedDict()
_GOOGLE_COOLDOWN_UNTIL: float = 0.0

# Curated civic + UI glossary (normalized lowercase source key -> {"mr": ..., "hi": ..., "en": ...})
# Ensures instantaneous, zero-network fallback during TooManyRequests or offline demos.
_CURATED_GLOSSARY: dict[str, dict[str, str]] = {
    "voice2fix": {"mr": "व्हॉइस२फिक्स", "hi": "वॉइस२फिक्स", "en": "Voice2Fix"},
    "submit grievance": {"mr": "तक्रार नोंदवा", "hi": "शिकायत दर्ज करें", "en": "Submit Grievance"},
    "track grievance": {"mr": "तक्रार तपासा", "hi": "शिकायत ट्रैक करें", "en": "Track Grievance"},
    "confirm": {"mr": "पुष्टी करा", "hi": "पुष्टि करें", "en": "Confirm"},
    "cancel": {"mr": "रद्द करा", "hi": "रद्द करें", "en": "Cancel"},
    "modify": {"mr": "सुधारणा करा", "hi": "संशोधित करें", "en": "Modify"},
    "dispute": {"mr": "आक्षेप नोंदवा", "hi": "आपत्ति दर्ज करें", "en": "Dispute"},
    "received": {"mr": "प्राप्त झाले", "hi": "प्राप्त हुआ", "en": "Received"},
    "in_review": {"mr": "मानवी पुनरावलोकनाखाली", "hi": "मानव समीक्षा में", "en": "In Review"},
    "in review": {"mr": "पुनरावलोकनाखाली", "hi": "समीक्षा में", "en": "In Review"},
    "assigned": {"mr": "विभागाकडे सोपवले", "hi": "विभाग को सौंपा गया", "en": "Assigned"},
    "in_progress": {"mr": "कार्य सुरू आहे", "hi": "प्रगति पर है", "en": "In Progress"},
    "in progress": {"mr": "कार्य सुरू आहे", "hi": "प्रगति पर है", "en": "In Progress"},
    "resolved": {"mr": "निराकरण झाले", "hi": "समाधान हो गया", "en": "Resolved"},
    "closed": {"mr": "बंद केले", "hi": "बंद किया गया", "en": "Closed"},
    "reopened": {"mr": "पुन्हा उघडले", "hi": "पुनः खोला गया", "en": "Reopened"},
    "potholes / damaged roads": {"mr": "रस्त्यावरील खड्डे / खराब रस्ते", "hi": "गड्ढे / क्षतिग्रस्त सड़कें", "en": "Potholes / damaged roads"},
    "pothole": {"mr": "खड्डा", "hi": "गड्ढा", "en": "Pothole"},
    "roads and infrastructure": {"mr": "रस्ते आणि पायाभूत सुविधा", "hi": "सड़कें और बुनियादी ढांचा", "en": "Roads and Infrastructure"},
    "water supply": {"mr": "पाणीपुरवठा", "hi": "जल आपूर्ति", "en": "Water Supply"},
    "pipeline leakage": {"mr": "पाइपलाइन गळती", "hi": "पाइपलाइन रिसाव", "en": "Pipeline leakage"},
    "irregular water supply": {"mr": "अनियमित पाणीपुरवठा", "hi": "अनियमित जल आपूर्ति", "en": "Irregular water supply"},
    "water quality concern": {"mr": "पाण्याच्या गुणवत्तेची तक्रार", "hi": "पानी की गुणवत्ता की समस्या", "en": "Water quality concern"},
    "sanitation and waste": {"mr": "स्वच्छता आणि कचरा", "hi": "स्वच्छता और कचरा", "en": "Sanitation and Waste"},
    "missed waste collection": {"mr": "कचरा संकलन चुकले", "hi": "कचरा संग्रह छूटा", "en": "Missed waste collection"},
    "blocked drainage": {"mr": "अवरुद्ध गटार / निचरा", "hi": "अवरुद्ध नाली", "en": "Blocked drainage"},
    "streetlight not working": {"mr": "रस्त्यावरील दिवा बंद आहे", "hi": "स्ट्रीटलाइट काम नहीं कर रही", "en": "Streetlight not working"},
    "exposed wire / electrical hazard": {"mr": "उघडी तार / विद्युत धोका", "hi": "खुला तार / बिजली का खतरा", "en": "Exposed wire / electrical hazard"},
    "women safety / harassment concern": {"mr": "महिला सुरक्षा / छळवणूक तक्रार", "hi": "महिला सुरक्षा / उत्पीड़न शिकायत", "en": "Women safety / harassment concern"},
    "child safety / protection concern": {"mr": "बाल सुरक्षा / संरक्षण तक्रार", "hi": "बाल सुरक्षा / संरक्षण शिकायत", "en": "Child safety / protection concern"},
    "public works department": {"mr": "सार्वजनिक बांधकाम विभाग", "hi": "लोक निर्माण विभाग", "en": "Public Works Department"},
    "water supply department": {"mr": "पाणीपुरवठा विभाग", "hi": "जल आपूर्ति विभाग", "en": "Water Supply Department"},
    "sanitation department": {"mr": "स्वच्छता विभाग", "hi": "स्वच्छता विभाग", "en": "Sanitation Department"},
    "low": {"mr": "कमी", "hi": "कम", "en": "Low"},
    "medium": {"mr": "मध्यम", "hi": "मध्यम", "en": "Medium"},
    "high": {"mr": "उच्च", "hi": "उच्च", "en": "High"},
    "critical": {"mr": "अत्यंत तातडीचे", "hi": "अत्यंत गंभीर", "en": "Critical"},
    "you have an update on your ticket": {
        "mr": "तुमच्या तक्रारीबाबत नवीन अद्यतन आहे.",
        "hi": "आपकी शिकायत पर नया अपडेट है।",
        "en": "You have an update on your ticket",
    },
    "ai-generated, unverified": {
        "mr": "एआय-निर्मित, असत्यापित",
        "hi": "एआई-निर्मित, असत्यापित",
        "en": "AI-generated, unverified",
    },
    "human review required": {
        "mr": "मानवी पुनरावलोकन आवश्यक आहे",
        "hi": "मानव समीक्षा आवश्यक है",
        "en": "Human review required",
    },
    "upload photo": {"mr": "फोटो अपलोड करा", "hi": "फोटो अपलोड करें", "en": "Upload photo"},
    "location": {"mr": "ठिकाण", "hi": "स्थान", "en": "Location"},
    "description": {"mr": "तपशील", "hi": "विवरण", "en": "Description"},
    "category": {"mr": "प्रकार", "hi": "श्रेणी", "en": "Category"},
    "urgency": {"mr": "तातडी", "hi": "तात्कालिकता", "en": "Urgency"},
    "dashboard": {"mr": "डॅशबोर्ड", "hi": "डैशबोर्ड", "en": "Dashboard"},
    "profile": {"mr": "प्रोफाइल", "hi": "प्रोफ़ाइल", "en": "Profile"},
    "logout": {"mr": "बाहेर पडा", "hi": "लॉग आउट", "en": "Logout"},
    "login": {"mr": "लॉगिन करा", "hi": "लॉग इन करें", "en": "Login"},
    "register": {"mr": "नोंदणी करा", "hi": "पंजीकरण करें", "en": "Register"},
}

# Build reverse lookup for non-English exact phrases in glossary
_REVERSE_GLOSSARY: dict[tuple[str, str], str] = {}
for _en_key, _translations in _CURATED_GLOSSARY.items():
    for _src_lang, _phrase in _translations.items():
        _norm = _phrase.strip().lower()
        for _tgt_lang, _tgt_phrase in _translations.items():
            if _src_lang != _tgt_lang:
                _REVERSE_GLOSSARY[(_norm, _tgt_lang)] = _tgt_phrase


def make_cache_key(source: str, target: str, text: str) -> str:
    """Compute deterministic cache key for translation lookups."""
    raw = f"{source.lower()}:{target.lower()}:{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _mem_get(key: str) -> tuple[str, str] | None:
    if key not in _MEM_CACHE:
        return None
    _MEM_CACHE.move_to_end(key)
    return _MEM_CACHE[key]


def _mem_set(key: str, translated: str, provider: str) -> None:
    _MEM_CACHE[key] = (translated, provider)
    _MEM_CACHE.move_to_end(key)
    while len(_MEM_CACHE) > _MEM_CACHE_MAX:
        _MEM_CACHE.popitem(last=False)


def _glossary_lookup(text: str, target: str) -> str | None:
    norm = text.strip().lower()
    if norm in _CURATED_GLOSSARY and target in _CURATED_GLOSSARY[norm]:
        return _CURATED_GLOSSARY[norm][target]
    if (norm, target) in _REVERSE_GLOSSARY:
        return _REVERSE_GLOSSARY[(norm, target)]

    # Partial token/phrase enrichment for civic phrases when offline/rate-limited
    if target in ("mr", "hi"):
        replaced = text
        matched_any = False
        for en_phrase in sorted(_CURATED_GLOSSARY, key=len, reverse=True):
            if len(en_phrase) < 4:
                continue
            if en_phrase in norm:
                idx = replaced.lower().find(en_phrase)
                if idx != -1:
                    rep = _CURATED_GLOSSARY[en_phrase][target]
                    replaced = replaced[:idx] + rep + replaced[idx + len(en_phrase) :]
                    matched_any = True
        if matched_any:
            return replaced
    return None


def _persist_cache_rows(
    db: Session | None,
    entries: list[tuple[str, str, str, str, str, str]],
) -> None:
    if db is None or not entries:
        return
    try:
        keys = [e[0] for e in entries]
        existing = {
            row.cache_key
            for row in db.query(TranslationCache.cache_key).filter(TranslationCache.cache_key.in_(keys)).all()
        }
        added = False
        for key, src, tgt, src_txt, tgt_txt, provider in entries:
            if key in existing:
                continue
            db.add(
                TranslationCache(
                    cache_key=key,
                    source_lang=src,
                    target_lang=tgt,
                    source_text=src_txt,
                    translated_text=tgt_txt,
                    provider=provider,
                )
            )
            existing.add(key)
            added = True
        if added:
            db.commit()
    except Exception as exc:
        logger.debug("TranslationCache DB write skipped: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass


def _call_google_batch(
    texts: list[str],
    source: str,
    target: str,
    *,
    max_retries: int = 1,
) -> list[str] | None:
    """Call deep_translator GoogleTranslator with cooldown back-off on TooManyRequests."""
    global _GOOGLE_COOLDOWN_UNTIL
    if not texts:
        return []
    if time.time() < _GOOGLE_COOLDOWN_UNTIL:
        return None
    delay = 0.25
    for attempt in range(max_retries + 1):
        try:
            translator = GoogleTranslator(source=source, target=target)
            if len(texts) == 1:
                out = translator.translate(texts[0])
                return [out if out is not None else texts[0]]
            out_batch = translator.translate_batch(texts)
            if isinstance(out_batch, list) and len(out_batch) == len(texts):
                return [item if item is not None else orig for item, orig in zip(out_batch, texts)]
        except TooManyRequests as exc:
            logger.warning("GoogleTranslator TooManyRequests (attempt %s/%s): %s", attempt + 1, max_retries + 1, exc)
            _GOOGLE_COOLDOWN_UNTIL = time.time() + 30.0
            if attempt < max_retries:
                time.sleep(delay)
                delay *= 2
        except Exception as exc:
            logger.warning("GoogleTranslator failed (%s); falling back to glossary/source.", exc)
            _GOOGLE_COOLDOWN_UNTIL = time.time() + 15.0
            break
    return None


def translate_texts(
    texts: list[str],
    *,
    source: str = "auto",
    target: str = "en",
    db: Session | None = None,
) -> dict[str, Any]:
    """Translate a list of strings cleanly using memory cache -> SQLite cache -> GoogleTranslator -> glossary."""
    src = (source or "auto").strip().lower()
    tgt = (target or "en").strip().lower()
    if src not in SUPPORTED_SOURCES:
        raise ValueError(f"Unsupported source language '{source}'. Must be one of {sorted(SUPPORTED_SOURCES)}.")
    if tgt not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported target language '{target}'. Must be one of {sorted(SUPPORTED_LANGUAGES)}.")

    if not texts:
        return {"translations": [], "cache_hits": 0, "provider": "none", "source": src, "target": tgt}

    if src == tgt and src != "auto":
        return {"translations": list(texts), "cache_hits": len(texts), "provider": "identity", "source": src, "target": tgt}

    results: dict[int, str] = {}
    providers_used: set[str] = set()
    cache_hits = 0
    uncached_indices_by_text: dict[str, list[int]] = {}

    # 1. Check in-memory cache and DB cache
    db_keys_needed: dict[str, list[tuple[int, str]]] = {}
    for idx, txt in enumerate(texts):
        if not txt or not txt.strip():
            results[idx] = txt
            cache_hits += 1
            continue
        key = make_cache_key(src, tgt, txt)
        mem = _mem_get(key)
        if mem is not None:
            results[idx] = mem[0]
            providers_used.add(mem[1])
            cache_hits += 1
        else:
            db_keys_needed.setdefault(key, []).append((idx, txt))

    if db_keys_needed and db is not None:
        try:
            rows = (
                db.query(TranslationCache)
                .filter(TranslationCache.cache_key.in_(list(db_keys_needed.keys())))
                .all()
            )
            for row in rows:
                _mem_set(row.cache_key, row.translated_text, f"cache:{row.provider}")
                for idx, _ in db_keys_needed.pop(row.cache_key, []):
                    results[idx] = row.translated_text
                    providers_used.add("sqlite_cache")
                    cache_hits += 1
        except Exception as exc:
            logger.debug("TranslationCache DB lookup skipped: %s", exc)

    # 2. Check exact curated glossary hits for remaining uncached texts BEFORE network calls
    for key, idx_txt_list in list(db_keys_needed.items()):
        sample_txt = idx_txt_list[0][1]
        norm = sample_txt.strip().lower()
        exact_hit = None
        if norm in _CURATED_GLOSSARY and tgt in _CURATED_GLOSSARY[norm]:
            exact_hit = _CURATED_GLOSSARY[norm][tgt]
        elif (norm, tgt) in _REVERSE_GLOSSARY:
            exact_hit = _REVERSE_GLOSSARY[(norm, tgt)]

        if exact_hit is not None:
            _mem_set(key, exact_hit, "glossary")
            for idx, _ in idx_txt_list:
                results[idx] = exact_hit
            providers_used.add("glossary")
            cache_hits += len(idx_txt_list)
            db_keys_needed.pop(key, None)

    for _key, idx_txt_list in db_keys_needed.items():
        sample_txt = idx_txt_list[0][1]
        uncached_indices_by_text.setdefault(sample_txt, []).extend(idx for idx, _ in idx_txt_list)

    # 3. Batch translate remaining uncached unique texts in bounded chunks
    unique_pending = list(uncached_indices_by_text.keys())
    to_persist: list[tuple[str, str, str, str, str, str]] = []

    chunk: list[str] = []
    chunk_chars = 0
    chunks: list[list[str]] = []
    for item in unique_pending:
        if chunk and (len(chunk) >= 15 or chunk_chars + len(item) > 3500):
            chunks.append(chunk)
            chunk = []
            chunk_chars = 0
        chunk.append(item)
        chunk_chars += len(item)
    if chunk:
        chunks.append(chunk)

    for batch in chunks:
        translated_batch = _call_google_batch(batch, src, tgt)
        if translated_batch is not None:
            for orig, trans in zip(batch, translated_batch):
                key = make_cache_key(src, tgt, orig)
                _mem_set(key, trans, "google_translator")
                to_persist.append((key, src, tgt, orig, trans, "google_translator"))
                for idx in uncached_indices_by_text[orig]:
                    results[idx] = trans
                providers_used.add("google_translator")
        else:
            # Graceful fallback to curated civic partial glossary or original text
            for orig in batch:
                fallback = _glossary_lookup(orig, tgt)
                if fallback is not None:
                    trans = fallback
                    prov = "glossary_fallback"
                else:
                    trans = orig
                    prov = "passthrough_fallback"
                key = make_cache_key(src, tgt, orig)
                _mem_set(key, trans, prov)
                for idx in uncached_indices_by_text[orig]:
                    results[idx] = trans
                providers_used.add(prov)

    _persist_cache_rows(db, to_persist)

    ordered = [results[i] for i in range(len(texts))]
    primary_provider = ", ".join(sorted(providers_used)) if providers_used else "none"
    return {
        "translations": ordered,
        "cache_hits": cache_hits,
        "provider": primary_provider,
        "source": src,
        "target": tgt,
    }


def translate_text(
    text: str,
    *,
    source: str = "auto",
    target: str = "en",
    db: Session | None = None,
) -> tuple[str, str]:
    """Translate a single string and return (translated_text, provider)."""
    res = translate_texts([text], source=source, target=target, db=db)
    return res["translations"][0], res["provider"]
