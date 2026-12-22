"""Cached dynamic civic domain keyterms for Pipecat / Gemini voice STT (max 50 terms, <=64 chars each)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Sequence

from app.core.database import get_session_factory
from app.db.models import CategoryMaster, Department

from .config import DEFAULT_KEYTERMS, MAX_KEYTERM_LEN, MAX_KEYTERMS, normalize_keyterms

logger = logging.getLogger("voice2fix.voice.vocab")

_CACHE_TTL_S = 600.0
_lock = threading.Lock()
_cached_terms: tuple[str, ...] = DEFAULT_KEYTERMS
_cached_at: float = 0.0


def build_keyterms_from_db(db=None, *, seed: Sequence[str] = DEFAULT_KEYTERMS) -> tuple[str, ...]:
    """Merge canonical civic seed terms with Category Master, departments, and talukas."""
    candidates: list[str] = list(seed)
    owns_db = False
    session = db
    try:
        if session is None:
            session = get_session_factory()()
            owns_db = True
        for (name,) in session.query(Department.name).limit(30).all():
            if name:
                candidates.append(str(name))
        for (jurisdictions,) in session.query(Department.jurisdictions_json).limit(30).all():
            if isinstance(jurisdictions, list):
                for item in jurisdictions:
                    if item:
                        candidates.append(str(item))
        for cat, subcat in session.query(CategoryMaster.category, CategoryMaster.subcategory).limit(60).all():
            if cat:
                candidates.append(str(cat))
            if subcat and len(str(subcat).strip()) <= MAX_KEYTERM_LEN:
                candidates.append(str(subcat))
    except Exception as exc:
        logger.debug("Keyterm DB load skipped; using defaults (%s)", type(exc).__name__)
    finally:
        if owns_db and session is not None:
            try:
                session.close()
            except Exception:
                pass
    return normalize_keyterms(candidates)[:MAX_KEYTERMS]


def load_civic_keyterms(*, force_refresh: bool = False) -> tuple[str, ...]:
    """Return cached domain keyterms (refreshed every 10 minutes)."""
    global _cached_terms, _cached_at
    now = time.monotonic()
    with _lock:
        if not force_refresh and _cached_at > 0 and (now - _cached_at) < _CACHE_TTL_S:
            return _cached_terms
    terms = build_keyterms_from_db()
    with _lock:
        _cached_terms = terms
        _cached_at = time.monotonic()
    return terms
