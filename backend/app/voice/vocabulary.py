"""Cached dynamic civic domain keyterms for multilingual voice STT (max 50 terms, <=64 chars each)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import logging
import threading
import time
from collections.abc import Sequence

from app.core.database import get_session_factory
from app.db.models import CategoryMaster, Department, Draft

from .config import DEFAULT_KEYTERMS, MAX_KEYTERM_LEN, MAX_KEYTERMS, normalize_keyterms

logger = logging.getLogger("voice2fix.voice.vocab")

_CACHE_TTL_S = 600.0
_lock = threading.Lock()
_cached_terms: tuple[str, ...] = DEFAULT_KEYTERMS
_cached_at: float = 0.0

# Public taluka centres from frontend/src/pages/cmd/nandedTalukas.json.
# Additional approved ward and landmark rows use the same [name, lat, lon] shape.
_PLACES = json.loads(Path(__file__).with_name("places.json").read_text(encoding="utf-8"))
_LOCALITIES = ("CIDCO", "Itwara", "Shivaji Nagar", "Taroda", "Vazirabad", "सिडको", "इतवारा",
               "शिवाजी नगर", "तरोडा", "वजिराबाद")


def rank_places(payload: dict, civic: Sequence[str]) -> tuple[str, ...]:
    """Only public names leave the server. Never infer a draft location from hints."""
    places = _PLACES
    if payload.get("location_source") == "gps":
        lat, lon = payload.get("latitude"), payload.get("longitude")
        if (isinstance(lat, (float, int)) and isinstance(lon, (float, int))
                and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon)):
            scale = math.cos(math.radians(lat))
            places = sorted(places, key=lambda p: (lat - p[1]) ** 2 + ((lon - p[2]) * scale) ** 2)
    return normalize_keyterms([*(p[0] for p in places[:16]), *_LOCALITIES[:5], *civic, *_LOCALITIES[5:]])


def session_keyterms(user: str, chat: str) -> tuple[str, ...]:
    civic = load_civic_keyterms()
    try:
        with get_session_factory()() as db:
            row = db.query(Draft.payload_json).filter(
                Draft.user_id == user, Draft.session_id == chat,
                Draft.status.in_(("COLLECTING", "DRAFT_READY")),
                Draft.is_possibly_sensitive.is_(False),
            ).order_by(Draft.updated_at.desc()).first()
            if row and isinstance(row[0], dict):
                return rank_places(row[0], civic)
    except Exception as exc:
        logger.debug("Draft vocabulary unavailable (%s)", type(exc).__name__)
    return rank_places({}, civic)


def build_keyterms_from_db(db=None, *, seed: Sequence[str] = DEFAULT_KEYTERMS) -> tuple[str, ...]:
    """Merge canonical civic seed terms with Category Master, departments, and talukas."""
    candidates = [*seed, "पानी", "बिजली", "सड़क", "कचरा", "सीवर", "नगर निगम"]
    owns_db = False
    session = db
    try:
        if session is None:
            session = get_session_factory()()
            owns_db = True
        for (name,) in session.query(Department.department_name).limit(5).all():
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
