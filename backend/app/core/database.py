"""Database engine, SQLite WAL session management, and optional MongoDB dual mirror."""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_mongo_client: Any = None
_mongo_async_client: Any = None
_mongo_checked: bool = False
_mongo_available: bool = False


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def get_engine() -> Engine:
    """Create or return the singleton SQLAlchemy engine."""
    global _engine, _SessionLocal
    if _engine is not None:
        return _engine

    settings = get_settings()
    url = settings.effective_database_url
    connect_args: dict[str, Any] = {}
    if settings.is_sqlite:
        connect_args["check_same_thread"] = False

    _engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)
    if settings.is_sqlite:
        event.listen(_engine, "connect", _configure_sqlite_pragmas)

    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return initialized SQLAlchemy sessionmaker."""
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def init_db() -> None:
    """Create tables and enforce append-only SQLite triggers on audit_log."""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    settings = get_settings()
    if settings.is_sqlite:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_update
                    BEFORE UPDATE ON audit_log
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_log is append-only');
                    END;
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_delete
                    BEFORE DELETE ON audit_log
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_log is append-only');
                    END;
                    """
                )
            )


def reset_engine_for_tests() -> None:
    """Dispose current engine/session factory (used by tests overriding settings)."""
    global _engine, _SessionLocal, _mongo_client, _mongo_async_client, _mongo_checked, _mongo_available
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
    if _mongo_client is not None:
        try:
            _mongo_client.close()
        except Exception:
            pass
    _mongo_client = None
    _mongo_async_client = None
    _mongo_checked = False
    _mongo_available = False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    init_db()
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Context manager for transactional scripts and background tasks."""
    init_db()
    factory = get_session_factory()
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Optional dual MongoDB mirror (pymongo + motor)
# ---------------------------------------------------------------------------


def _serialize_mongo_doc(doc: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in doc.items():
        if isinstance(v, datetime):
            out[k] = v
        elif isinstance(v, date):
            out[k] = v.isoformat()
        elif isinstance(v, dict):
            out[k] = _serialize_mongo_doc(v)
        elif isinstance(v, list):
            out[k] = [_serialize_mongo_doc(i) if isinstance(i, dict) else i for i in v]
        else:
            out[k] = v
    return out


def get_mongo_db() -> Any | None:
    """Return pymongo database if MONGODB_URI is set and reachable; else None."""
    global _mongo_client, _mongo_checked, _mongo_available
    settings = get_settings()
    if not settings.mongodb_uri:
        return None
    if _mongo_checked:
        return _mongo_client[settings.mongodb_db_name] if _mongo_available and _mongo_client is not None else None

    _mongo_checked = True
    try:
        from pymongo import MongoClient

        client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500, connectTimeoutMS=1500)
        client.admin.command("ping")
        _mongo_client = client
        _mongo_available = True
        return _mongo_client[settings.mongodb_db_name]
    except Exception as exc:
        logger.warning("MongoDB mirror unavailable (%s); continuing with SQLite primary.", exc)
        _mongo_available = False
        _mongo_client = None
        return None


def get_motor_db() -> Any | None:
    """Return Motor async database client if MONGODB_URI is configured and reachable."""
    global _mongo_async_client
    settings = get_settings()
    if not settings.mongodb_uri:
        return None
    if get_mongo_db() is None:
        return None
    if _mongo_async_client is None:
        from motor.motor_asyncio import AsyncIOMotorClient

        _mongo_async_client = AsyncIOMotorClient(
            settings.mongodb_uri, serverSelectionTimeoutMS=1500, connectTimeoutMS=1500
        )
    return _mongo_async_client[settings.mongodb_db_name]


def mirror_to_mongo(collection_name: str, doc_id: str, document: dict[str, Any]) -> bool:
    """Best-effort upsert of a SQL record into MongoDB mirror when configured & reachable."""
    mongo_db = get_mongo_db()
    if mongo_db is None:
        return False
    try:
        payload = _serialize_mongo_doc(document)
        payload["_id"] = str(doc_id)
        mongo_db[collection_name].replace_one({"_id": str(doc_id)}, payload, upsert=True)
        return True
    except Exception as exc:
        logger.debug("MongoDB mirror write skipped for %s/%s: %s", collection_name, doc_id, exc)
        return False


def mongo_status() -> dict[str, Any]:
    """Return MongoDB mirror connectivity status."""
    settings = get_settings()
    if not settings.mongodb_uri:
        return {"configured": False, "reachable": False}
    db = get_mongo_db()
    return {
        "configured": True,
        "reachable": db is not None,
        "database": settings.mongodb_db_name,
    }
