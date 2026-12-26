"""MongoDB Atlas-only database session management (zero SQLite, zero SQLAlchemy)."""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException, status

from app.core.mongo import (
    ensure_mongo_indexes,
    get_mongo_database,
    get_mongo_database_required,
    mongo_health_summary,
    reset_mongo_for_tests,
)
from app.core.mongo_orm import MongoSession

logger = logging.getLogger(__name__)


def init_db(*, force: bool = False) -> None:
    """Connect to MongoDB Atlas (or installed test DB) and bootstrap indexes idempotently."""
    db = get_mongo_database_required()
    ensure_mongo_indexes(db, force=force)


def get_session_factory() -> Any:
    """Return a callable creating a MongoSession bound to the active MongoDB database."""
    def _factory() -> MongoSession:
        db = get_mongo_database_required()
        return MongoSession(db)

    return _factory


def reset_engine_for_tests() -> None:
    """Reset cached MongoDB client/test database handle."""
    reset_mongo_for_tests()


def get_db() -> Generator[MongoSession, None, None]:
    """FastAPI dependency yielding a MongoDB Atlas session (fails closed with HTTP 503)."""
    try:
        db = get_mongo_database_required()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication/operational datastore (MongoDB Atlas) is unavailable.",
        ) from exc
    ensure_mongo_indexes(db)
    session = MongoSession(db)
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Generator[MongoSession, None, None]:
    """Context manager for scripts and background tasks committing to MongoDB Atlas."""
    db = get_mongo_database_required()
    ensure_mongo_indexes(db)
    session = MongoSession(db)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_mongo_db() -> Any | None:
    """Return active PyMongo database handle (or None when unreachable)."""
    return get_mongo_database()


def mongo_status() -> dict[str, Any]:
    """Return MongoDB Atlas connectivity status."""
    return mongo_health_summary()
