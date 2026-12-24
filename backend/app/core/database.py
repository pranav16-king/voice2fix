"""Database engine, SQLite WAL session management, and optional MongoDB dual mirror."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any

import certifi
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base
from app.db import intake  # noqa: F401 - register intake tables for CLI migrations

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_init_lock = threading.RLock()
_mongo_lock = threading.RLock()
_mongo_executor: ThreadPoolExecutor | None = None
_initialized_url: str | None = None
_mongo_client: Any = None
_mongo_async_client: Any = None
_mongo_available: bool = False
_mongo_retry_after: float = 0.0
_mongo_last_error: str | None = None


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=30000;")
    cursor.execute("PRAGMA cache_size=-32000;")
    cursor.execute("PRAGMA temp_store=MEMORY;")
    cursor.execute("PRAGMA wal_autocheckpoint=1000;")
    cursor.close()


def is_sqlite_lock_error(exc: BaseException) -> bool:
    """Return True when SQLAlchemy/sqlite3 reports a transient lock/busy error."""
    msg = str(exc).lower()
    return "database is locked" in msg or "database table is locked" in msg or "sqlite_busy" in msg


@contextmanager
def sqlite_write_guard(db: Session | None = None, *, begin_immediate: bool = False) -> Generator[None, None, None]:
    """Use SQLite BEGIN IMMEDIATE (zero Python mutex -> zero AB-BA deadlock) while keeping reads parallel."""
    if not get_settings().is_sqlite:
        yield
        return
    if begin_immediate and db is not None and not db.in_transaction():
        try:
            db.execute(text("BEGIN IMMEDIATE"))
        except Exception:
            # Caller may already be inside a managed transaction; let SQLite busy_timeout handle it.
            pass
    yield


def get_engine() -> Engine:
    """Create or return the singleton SQLAlchemy engine."""
    global _engine, _SessionLocal
    if _engine is not None:
        return _engine

    with _init_lock:
        if _engine is not None:
            return _engine
        settings = get_settings()
        url = settings.effective_database_url
        connect_args: dict[str, Any] = {}
        engine_kwargs: dict[str, Any] = {"pool_pre_ping": True, "future": True}
        if settings.is_sqlite:
            connect_args["check_same_thread"] = False
            connect_args["timeout"] = 30.0
            if ":memory:" not in url:
                engine_kwargs["pool_size"] = 20
                engine_kwargs["max_overflow"] = 30
                engine_kwargs["pool_timeout"] = 15
        else:
            engine_kwargs["pool_size"] = 20
            engine_kwargs["max_overflow"] = 30
            engine_kwargs["pool_timeout"] = 15
            engine_kwargs["pool_recycle"] = 1800

        _engine = create_engine(url, connect_args=connect_args, **engine_kwargs)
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


def init_db(*, force: bool = False) -> None:
    """Create tables, safely add columns/indexes, and enforce audit_log triggers (once per DB URL)."""
    global _initialized_url
    settings = get_settings()
    url = settings.effective_database_url
    if not force and _initialized_url == url and _engine is not None:
        return
    with _init_lock:
        if not force and _initialized_url == url and _engine is not None:
            return
        engine = get_engine()
        Base.metadata.create_all(bind=engine)
        if settings.is_sqlite:
            with engine.begin() as conn:
                for tbl in ("drafts", "tickets"):
                    cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({tbl});")).fetchall()}
                    if "broad_location_taluka" not in cols:
                        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN broad_location_taluka VARCHAR(120) NOT NULL DEFAULT '';"))
                    if "broad_location_locality" not in cols:
                        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN broad_location_locality VARCHAR(160) NOT NULL DEFAULT '';"))
                # Hot composite read indexes for dashboard/listing scale.
                for idx_sql in (
                    "CREATE INDEX IF NOT EXISTS ix_tickets_user_created ON tickets(user_id, created_at DESC);",
                    "CREATE INDEX IF NOT EXISTS ix_tickets_status_priority ON tickets(status, priority_score DESC);",
                    "CREATE INDEX IF NOT EXISTS ix_drafts_user_updated ON drafts(user_id, updated_at DESC);",
                    "CREATE INDEX IF NOT EXISTS ix_audit_log_created_id ON audit_log(created_at DESC, audit_id DESC);",
                ):
                    conn.execute(text(idx_sql))
                # DB-level duplicate-ticket guard (safe if legacy duplicates exist).
                try:
                    conn.execute(
                        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_tickets_draft_id ON tickets(draft_id) WHERE draft_id IS NOT NULL;")
                    )
                except Exception as exc:
                    logger.warning("Skipping uq_tickets_draft_id index (existing duplicates?): %s", exc)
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
        _initialized_url = url


def reset_engine_for_tests() -> None:
    """Dispose current engine/session factory (used by tests overriding settings)."""
    global _engine, _SessionLocal, _initialized_url, _mongo_client, _mongo_async_client, _mongo_available, _mongo_retry_after, _mongo_last_error
    with _init_lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _SessionLocal = None
        _initialized_url = None
    if _mongo_client is not None:
        try:
            _mongo_client.close()
        except Exception:
            pass
    _mongo_client = None
    _mongo_async_client = None
    _mongo_available = False
    _mongo_retry_after = 0.0
    _mongo_last_error = None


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
    global _mongo_client, _mongo_available, _mongo_retry_after, _mongo_last_error
    settings = get_settings()
    if not settings.mongodb_uri:
        _mongo_last_error = "MONGODB_URI is not configured."
        return None
    if _mongo_available and _mongo_client is not None:
        return _mongo_client[settings.mongodb_db_name]
    if time.monotonic() < _mongo_retry_after:
        return None

    with _mongo_lock:
        if _mongo_available and _mongo_client is not None:
            return _mongo_client[settings.mongodb_db_name]
        if time.monotonic() < _mongo_retry_after:
            return None
        try:
            from pymongo import MongoClient

            client = MongoClient(
                settings.mongodb_uri,
                tlsCAFile=certifi.where(),
                appName="Voice2Fix",
                serverSelectionTimeoutMS=2500,
                connectTimeoutMS=2500,
            )
            client.admin.command("ping")
            _mongo_client = client
            _mongo_available = True
            _mongo_last_error = None
            return _mongo_client[settings.mongodb_db_name]
        except Exception as exc:
            _mongo_last_error = type(exc).__name__
            _mongo_retry_after = time.monotonic() + 300.0
            short_err = _mongo_last_error.splitlines()[0]
            if len(short_err) > 160:
                short_err = short_err[:157] + "..."
            logger.warning("MongoDB Atlas unavailable (%s); continuing with SQLite primary.", short_err)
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
            settings.mongodb_uri,
            tlsCAFile=certifi.where(),
            appName="Voice2Fix",
            serverSelectionTimeoutMS=6000,
            connectTimeoutMS=6000,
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
        logger.warning("MongoDB mirror write failed for %s (%s)", collection_name, type(exc).__name__)
        return False


def mirror_to_mongo_async(collection_name: str, doc_id: str, document: dict[str, Any]) -> None:
    """Dispatch best-effort MongoDB mirror upsert off the request thread & DB lock."""
    global _mongo_executor
    settings = get_settings()
    if not settings.mongodb_uri or time.monotonic() < _mongo_retry_after:
        return
    with _mongo_lock:
        if _mongo_executor is None:
            _mongo_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mongo-mirror")
        executor = _mongo_executor
    snapshot = dict(document)
    try:
        executor.submit(mirror_to_mongo, collection_name, doc_id, snapshot)
    except Exception:
        pass


def bulk_mirror_to_mongo(
    collection_name: str,
    id_field: str,
    documents: list[dict[str, Any]],
) -> dict[str, int] | None:
    """Bulk idempotent upsert into MongoDB when configured & reachable."""
    mongo_db = get_mongo_db()
    if mongo_db is None:
        return None
    if not documents:
        return {"upserted": 0, "modified": 0, "matched": 0, "collection_count": mongo_db[collection_name].count_documents({})}

    from pymongo import ReplaceOne

    ops: list[Any] = []
    for doc in documents:
        doc_id = str(doc[id_field])
        payload = _serialize_mongo_doc(doc)
        payload["_id"] = doc_id
        ops.append(ReplaceOne({"_id": doc_id}, payload, upsert=True))

    res = mongo_db[collection_name].bulk_write(ops, ordered=False)
    total_count = int(mongo_db[collection_name].count_documents({}))
    return {
        "upserted": int(res.upserted_count),
        "modified": int(res.modified_count),
        "matched": int(res.matched_count),
        "collection_count": total_count,
    }


def _orm_row_to_dict(row: Any) -> dict[str, Any]:
    # SQL is the authentication authority. Public profile mirrors must never
    # contain a password verifier, even during a bulk reconciliation.
    return {col.name: getattr(row, col.name) for col in row.__table__.columns
            if col.name != "password_hash"}


def sync_sqlite_to_mongo(db: Session) -> dict[str, Any]:
    """Sync all core SQLite tables into MongoDB Atlas idempotently when reachable."""
    mongo_db = get_mongo_db()
    if mongo_db is None:
        return {"synced": False, "error": _mongo_last_error or "MongoDB Atlas unreachable"}

    from app.db.models import (
        CategoryMaster,
        DataAsset,
        Department,
        Draft,
        GrievanceHistory,
        Incident,
        Notification,
        PolicyConfig,
        Ticket,
        User,
    )

    specs: list[tuple[str, Any, str]] = [
        ("departments", Department, "department_id"),
        ("category_master", CategoryMaster, "category_id"),
        ("grievance_history", GrievanceHistory, "grievance_id"),
        ("data_assets", DataAsset, "asset_name"),
        ("tickets", Ticket, "ticket_id"),
        ("drafts", Draft, "draft_id"),
        ("incidents", Incident, "incident_id"),
        ("users", User, "user_id"),
        ("policy_configs", PolicyConfig, "version"),
        ("notifications", Notification, "notification_id"),
    ]
    summary: dict[str, Any] = {"synced": True, "database": get_settings().mongodb_db_name, "collections": {}}
    for coll_name, model_cls, pk_field in specs:
        docs = [_orm_row_to_dict(r) for r in db.query(model_cls).all()]
        summary["collections"][coll_name] = bulk_mirror_to_mongo(coll_name, pk_field, docs)
    return summary


def mongo_status() -> dict[str, Any]:
    """Return MongoDB mirror connectivity status."""
    settings = get_settings()
    if not settings.mongodb_uri:
        return {"configured": False, "reachable": False}
    db = get_mongo_db()
    out: dict[str, Any] = {
        "configured": True,
        "reachable": db is not None,
        "database": settings.mongodb_db_name,
    }
    if db is None and _mongo_last_error:
        out["error"] = _mongo_last_error
    return out
