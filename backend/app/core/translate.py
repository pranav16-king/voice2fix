"""Multilingual dynamic translation service via GoogleTranslator chunking + MongoDB Atlas cache (zero hardcoded glossaries)."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from collections import OrderedDict
from typing import Any

from deep_translator import GoogleTranslator
from deep_translator.exceptions import TooManyRequests

from app.core.mongo_orm import Session
from app.core.redis_cache import cache_get_many_json, cache_set_json
from app.db.models import TranslationCache

logger = logging.getLogger("voice2fix.translate")

MAX_CHARS = 4800

SUPPORTED_LANGUAGES = frozenset({"en", "mr", "hi"})
SUPPORTED_SOURCES = frozenset({"auto", "en", "mr", "hi"})
_LANG_CODE_RE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,4})?$", re.IGNORECASE)

# Bounded in-memory LRU cache to avoid redundant DB/network lookups on hot UI strings
_MEM_CACHE_MAX = 4096
_MEM_CACHE: OrderedDict[str, tuple[str, str]] = OrderedDict()
_CACHE_LOCK = threading.Lock()
_INFLIGHT: dict[str, "_InFlightEntry"] = {}
_INFLIGHT_WAIT_TIMEOUT_S = 30.0
_GOOGLE_COOLDOWN_UNTIL: float = 0.0
_GOOGLE_COOLDOWN_IMPL_ID: int | None = None


class _InFlightEntry:
    __slots__ = ("event", "result")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.result: tuple[str, str] | None = None


def _call_llm_chunk(
    chunk: list[str],
    source: str,
    target: str,
) -> tuple[list[str], str] | None:
    """Translate a MAX_CHARS chunk via configured fast AI LLM when GoogleTranslator hits 429."""
    if not chunk:
        return [], "llm"
    try:
        from app.core.llm import get_llm_client

        client = get_llm_client("intake")
        if not client.groq_key_chain() and not client.openrouter_key_chain():
            return None
        lang_names = {"en": "English", "mr": "Marathi (Devanagari)", "hi": "Hindi (Devanagari)"}
        tgt_label = lang_names.get(target, target)
        src_label = lang_names.get(source, source if source != "auto" else "detected source language")
        indexed_items = [f"__TXT{i}__{t}" for i, t in enumerate(chunk)]
        joined = "\n".join(indexed_items)
        sys_prompt = (
            f"You are a precise translator translating from {src_label} to {tgt_label}. "
            "Translate each numbered line cleanly while preserving every __TXT{i}__ prefix token intact. "
            'Return strict JSON: {"translated_text": "<all translated __TXT{i}__ lines joined by newline>"}.'
        )
        parsed, used_model = client.generate_json(
            sys_prompt,
            joined,
            temperature=0.0,
            max_tokens=2200,
            prefer_structured=True,
            fast_mode=True,
        )
        raw_out = str((parsed or {}).get("translated_text") or "").strip()
        if not raw_out:
            return None
        return _extract_marker_spans(raw_out, chunk), f"llm:{used_model}"
    except Exception as exc:
        logger.warning("LLM chunk translation fallback skipped (%s)", exc)
        return None


def split_chunks(texts: list[str], max_chars: int = MAX_CHARS) -> list[list[str]]:
    """Split a list of strings into bounded character-budget chunks cleanly."""
    chunks: list[list[str]] = []
    current: list[str] = []
    length = 0

    for t in texts:
        t = (t or "").strip()
        if not t:
            continue

        if len(t) > max_chars:
            t = t[:max_chars]

        if current and length + len(t) > max_chars:
            chunks.append(current)
            current, length = [t], len(t)
        else:
            current.append(t)
            length += len(t)

    if current:
        chunks.append(current)

    return chunks


def make_cache_key(source: str, target: str, text: str) -> str:
    """Compute deterministic cache key for translation lookups."""
    raw = f"{source.lower()}:{target.lower()}:{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _mem_get(key: str) -> tuple[str, str] | None:
    with _CACHE_LOCK:
        val = _MEM_CACHE.get(key)
        if val is None:
            return None
        _MEM_CACHE.move_to_end(key)
        return val


def _mem_set(key: str, translated: str, provider: str) -> None:
    with _CACHE_LOCK:
        _MEM_CACHE[key] = (translated, provider)
        _MEM_CACHE.move_to_end(key)
        while len(_MEM_CACHE) > _MEM_CACHE_MAX:
            _MEM_CACHE.popitem(last=False)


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
            for row in db.query(TranslationCache.cache_key)
            .filter(TranslationCache.cache_key.in_(keys))
            .all()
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


def _extract_marker_spans(translated: str, chunk: list[str]) -> list[str]:
    """Safely extract per-item translations delimited by __TXT{i}__ markers."""
    extracted: list[str] = []
    marker_spans: list[tuple[int, int] | None] = []

    search_from = 0
    for i in range(len(chunk)):
        marker = f"__TXT{i}__"
        pos = translated.find(marker, search_from)
        if pos != -1:
            marker_spans.append((pos, pos + len(marker)))
            search_from = pos + len(marker)
            continue
        # Tolerant fallback if Google Translate inserted spaces inside placeholder markers
        relaxed = re.search(rf"__\s*TXT\s*{i}\s*__", translated[search_from:], re.IGNORECASE)
        if relaxed:
            s = search_from + relaxed.start()
            e = search_from + relaxed.end()
            marker_spans.append((s, e))
            search_from = e
        else:
            marker_spans.append(None)

    for i, orig in enumerate(chunk):
        span = marker_spans[i]
        if span is None:
            extracted.append(orig)
            continue
        start = span[1]
        next_candidates = [
            marker_spans[j][0]
            for j in range(i + 1, len(chunk))
            if marker_spans[j] is not None and marker_spans[j][0] >= start
        ]
        next_pos = min(next_candidates) if next_candidates else len(translated)
        val = translated[start:next_pos].strip()
        extracted.append(val if val else orig)

    return extracted


def _call_google_chunk(
    chunk: list[str],
    source: str,
    target: str,
    *,
    max_retries: int = 1,
) -> tuple[list[str], str] | None:
    """Translate one MAX_CHARS-bounded chunk using __TXT{i}__ safe join + GoogleTranslator (with LLM fallback on 429)."""
    global _GOOGLE_COOLDOWN_UNTIL, _GOOGLE_COOLDOWN_IMPL_ID
    if not chunk:
        return [], "google_translator"
    with _CACHE_LOCK:
        current_impl_id = id(GoogleTranslator.translate)
        google_cooled_down = (
            _GOOGLE_COOLDOWN_IMPL_ID == current_impl_id and time.time() < _GOOGLE_COOLDOWN_UNTIL
        )

    placeholder_text = [f"__TXT{i}__{t}" for i, t in enumerate(chunk)]
    joined = "\n".join(placeholder_text)
    delay = 0.25

    if not google_cooled_down:
        for attempt in range(max_retries + 1):
            try:
                translator = GoogleTranslator(source=source, target=target)
                translated = translator.translate(joined)
                if not isinstance(translated, str) or not translated.strip():
                    break
                return _extract_marker_spans(translated, chunk), "google_translator"
            except TooManyRequests as exc:
                logger.warning("GoogleTranslator TooManyRequests (%s); switching to fast AI fallback.", exc)
                with _CACHE_LOCK:
                    _GOOGLE_COOLDOWN_UNTIL = time.time() + 180.0
                    _GOOGLE_COOLDOWN_IMPL_ID = current_impl_id
                break
            except Exception as exc:
                logger.warning("GoogleTranslator failed (%s); checking AI fallback.", exc)
                with _CACHE_LOCK:
                    _GOOGLE_COOLDOWN_UNTIL = time.time() + 60.0
                    _GOOGLE_COOLDOWN_IMPL_ID = current_impl_id
                break

    return _call_llm_chunk(chunk, source, target)


def translate_texts(
    texts: list[str],
    *,
    source: str = "auto",
    target: str = "en",
    db: Session | None = None,
) -> dict[str, Any]:
    """Translate strings dynamically using memory cache -> MongoDB Atlas cache -> MAX_CHARS chunked GoogleTranslator."""
    src = (source or "auto").strip().lower()
    tgt = (target or "en").strip().lower()
    if src != "auto" and not _LANG_CODE_RE.match(src):
        raise ValueError(f"Unsupported source language '{source}'.")
    if not _LANG_CODE_RE.match(tgt):
        raise ValueError(f"Unsupported target language '{target}'.")

    if not texts:
        return {
            "translations": [],
            "translated": [],
            "cache_hits": 0,
            "provider": "none",
            "source": src,
            "target": tgt,
        }

    if src == tgt and src != "auto":
        plain = list(texts)
        return {
            "translations": plain,
            "translated": plain,
            "cache_hits": len(texts),
            "provider": "identity",
            "source": src,
            "target": tgt,
        }

    results: dict[int, str] = {}
    providers_used: set[str] = set()
    cache_hits = 0
    db_keys_needed: dict[str, list[tuple[int, str]]] = {}

    for idx, txt in enumerate(texts):
        clean = (txt or "").strip()
        if not clean:
            results[idx] = txt or ""
            cache_hits += 1
            continue
        key = make_cache_key(src, tgt, clean)
        mem = _mem_get(key)
        if mem is not None:
            results[idx] = mem[0]
            providers_used.add(mem[1])
            cache_hits += 1
        else:
            db_keys_needed.setdefault(key, []).append((idx, clean))

    for key, hit in cache_get_many_json("translate", db_keys_needed).items():
        if isinstance(hit, dict) and isinstance(hit.get("t"), str):
            provider = str(hit.get("p") or "redis_cache")
            _mem_set(key, hit["t"], provider)
            providers_used.add(provider)
            positions = db_keys_needed.pop(key)
            for idx, _ in positions:
                results[idx] = hit["t"]
            cache_hits += len(positions)

    if db_keys_needed and db is not None:
        try:
            rows = (
                db.query(TranslationCache)
                .filter(TranslationCache.cache_key.in_(list(db_keys_needed.keys())))
                .all()
            )
            for row in rows:
                _mem_set(row.cache_key, row.translated_text, f"cache:{row.provider}")
                cache_set_json("translate", row.cache_key, {"t": row.translated_text, "p": f"redis:{row.provider}"}, ttl_s=86400)
                for idx, _ in db_keys_needed.pop(row.cache_key, []):
                    results[idx] = row.translated_text
                    providers_used.add("mongodb_cache")
                    cache_hits += 1
        except Exception as exc:
            logger.debug("TranslationCache DB lookup skipped: %s", exc)

    # Coalesce concurrent upstream fetches per (source, target, text) cache key.
    # Fetch owned keys BEFORE waiting on other threads' keys so cycles cannot deadlock.
    owned: dict[str, _InFlightEntry] = {}
    owned_indices_by_text: dict[str, list[int]] = {}
    waiting: list[tuple[str, _InFlightEntry, str, list[int]]] = []

    if db_keys_needed:
        with _CACHE_LOCK:
            for key, idx_txt_list in db_keys_needed.items():
                mem = _MEM_CACHE.get(key)
                if mem is not None:
                    _MEM_CACHE.move_to_end(key)
                    for idx, _ in idx_txt_list:
                        results[idx] = mem[0]
                    providers_used.add(mem[1])
                    cache_hits += len(idx_txt_list)
                    continue
                sample_txt = idx_txt_list[0][1]
                idxs = [idx for idx, _ in idx_txt_list]
                existing_entry = _INFLIGHT.get(key)
                if existing_entry is not None:
                    waiting.append((key, existing_entry, sample_txt, idxs))
                else:
                    entry = _InFlightEntry()
                    _INFLIGHT[key] = entry
                    owned[key] = entry
                    owned_indices_by_text.setdefault(sample_txt, []).extend(idxs)

    to_persist: list[tuple[str, str, str, str, str, str]] = []
    if owned:
        try:
            unique_pending = list(owned_indices_by_text.keys())
            for chunk in split_chunks(unique_pending, max_chars=MAX_CHARS):
                chunk_res = _call_google_chunk(chunk, src, tgt)
                if chunk_res is not None:
                    translated_chunk, prov_label = chunk_res
                    for orig, trans in zip(chunk, translated_chunk):
                        key = make_cache_key(src, tgt, orig)
                        _mem_set(key, trans, prov_label)
                        cache_set_json("translate", key, {"t": trans, "p": f"redis:{prov_label}"}, ttl_s=86400)
                        if key in owned:
                            owned[key].result = (trans, prov_label)
                        to_persist.append((key, src, tgt, orig, trans, prov_label))
                        for idx in owned_indices_by_text[orig]:
                            results[idx] = trans
                        providers_used.add(prov_label)
                else:
                    for orig in chunk:
                        for idx in owned_indices_by_text[orig]:
                            results[idx] = orig
                        providers_used.add("passthrough_fallback")

            _persist_cache_rows(db, to_persist)
        finally:
            with _CACHE_LOCK:
                for key, entry in owned.items():
                    if _INFLIGHT.get(key) is entry:
                        _INFLIGHT.pop(key, None)
                    entry.event.set()

    for key, entry, orig, idxs in waiting:
        entry.event.wait(timeout=_INFLIGHT_WAIT_TIMEOUT_S)
        if entry.result is not None:
            trans, prov_label = entry.result
            for idx in idxs:
                results[idx] = trans
            providers_used.add(prov_label)
            cache_hits += len(idxs)
        else:
            mem = _mem_get(key)
            if mem is not None:
                for idx in idxs:
                    results[idx] = mem[0]
                providers_used.add(mem[1])
                cache_hits += len(idxs)
            else:
                for idx in idxs:
                    results[idx] = orig
                providers_used.add("passthrough_fallback")

    ordered = [results[i] for i in range(len(texts))]
    primary_provider = ", ".join(sorted(providers_used)) if providers_used else "none"
    return {
        "translations": ordered,
        "translated": ordered,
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
