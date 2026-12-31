"""FastAPI Application Entrypoint mounting all Voice2Fix routers, CORS, SLA worker, and health."""

from __future__ import annotations

import logging
import os
import re
import socket
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import (
    AutoReconnect,
    ConnectionFailure,
    NetworkTimeout,
    PyMongoError,
    ServerSelectionTimeoutError,
)
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agents.predictive.agent import run_predictive_scan
from app.agents.action.agent import ToolGatewayError
from app.api import (
    accountability,
    civic_assets,
    civic_intelligence,
    evidence,
    escalations,
    tasks,
    assets,
    assets_3d,
    auth,
    chat,
    classification,
    connectivity,
    department_portal,
    grievances,
    intelligence,
    intelligence_hybrid,
    media,
    operations,
    orchestrator,
    security,
    stt,
    translate,
    voice,
    voice_ws,
)
from app.whatsapp import (
    router as whatsapp_router,
    start_whatsapp_poller,
    stop_whatsapp_poller,
    whatsapp_poller_status,
)
from app.calling import (
    exotel_status as calling_exotel_status,
    router as calling_router,
)
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, mongo_status, session_scope
from app.core.llm import get_llm_client
from app.core.mongo import get_mongo_database
from app.core.tracing import langfuse_health
from app.db.models import CategoryMaster, Incident, Ticket
from app.repositories.mongo_repos import MongoOperationalRepository
from app.services.escalation import process_overdue
from app.services.tasks import process_overdue as process_overdue_tasks
from app.services.response_requests import process_due as process_due_requests
from app.services.recurrence import detect as detect_recurring
from app.services.reliability import run_followup_cycle
from app.services.grievance_index import IndexWorker
from app.services.vector import get_vector_store

logger = logging.getLogger("voice2fix.main")
# Prevent httpx/httpcore INFO logs from printing secret tokens embedded in URLs (e.g. Green API).
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_QUERY_SECRET_RE = re.compile(r"(?i)\b(token|access_token|api_key|key|secret)=[^&\s\"']+")


class _RedactQueryTokenFilter(logging.Filter):
    """Mask query-string tokens (e.g. SSE / WebSocket auth JWTs) in uvicorn access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg_hit = isinstance(record.msg, str) and ("token=" in record.msg.lower() or "key=" in record.msg.lower())
            arg_hit = bool(record.args) and any(
                "token=" in str(a).lower() or "key=" in str(a).lower()
                for a in (record.args if isinstance(record.args, tuple) else (record.args,))
            )
            if msg_hit or arg_hit:
                record.msg = _QUERY_SECRET_RE.sub(r"\1=[REDACTED]", record.getMessage())
                record.args = ()
        except Exception:
            pass
        return True


for _uvicorn_logger_name in ("uvicorn.access", "uvicorn.error"):
    _uv_logger = logging.getLogger(_uvicorn_logger_name)
    if not any(isinstance(f, _RedactQueryTokenFilter) for f in _uv_logger.filters):
        _uv_logger.addFilter(_RedactQueryTokenFilter())

_HOSTED_FRONTEND_ORIGINS = [
    "https://voice2fix.vercel.app",
]
_DEV_LOCAL_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    *_HOSTED_FRONTEND_ORIGINS,
]
_DEV_ORIGIN_REGEX = (
    r"https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?"
)


class _SlaScanWorker:
    """Background periodic SLA risk scanner using a Mongo lease or local process lock."""

    def __init__(self, interval_minutes: int) -> None:
        self.interval_minutes = max(1, int(interval_minutes))
        self.interval_seconds = self.interval_minutes * 60
        self.owner_id = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._stop_event = threading.Event()
        self._run_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._status_lock = threading.Lock()
        self._state: dict[str, Any] = {
            "enabled": True,
            "running": False,
            "interval_min": self.interval_minutes,
            "last_run_at": None,
            "last_status": "IDLE",
            "last_scanned_count": 0,
            "last_alerts_created": 0,
            "last_error": None,
        }

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        with self._status_lock:
            self._state["running"] = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="sla-scan-worker")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        with self._status_lock:
            self._state["running"] = False

    def status(self) -> dict[str, Any]:
        with self._status_lock:
            return dict(self._state)

    def _run_once(self) -> None:
        mongo_repo: MongoOperationalRepository | None = None
        local_locked = False

        mongo_db = get_mongo_database()
        if mongo_db is not None:
            mongo_repo = MongoOperationalRepository(mongo_db)
            if not mongo_repo.acquire_job_lease(
                "sla_scan",
                self.owner_id,
                ttl_seconds=max(60, self.interval_seconds),
            ):
                with self._status_lock:
                    self._state["last_status"] = "LEASE_HELD_ELSEWHERE"
                return
        else:
            if not self._run_lock.acquire(blocking=False):
                return
            local_locked = True

        now_iso = datetime.now(timezone.utc).isoformat()
        error_msg: str | None = None
        try:
            with session_scope() as db:
                result = run_predictive_scan(db, create_alerts=True)
            if get_settings().escalation_auto_enabled:
                with session_scope() as db:
                    process_overdue(db)
            with session_scope() as db:
                process_overdue_tasks(db, escalate=get_settings().escalation_auto_enabled)
            with session_scope() as db:
                process_due_requests(db)
            with session_scope() as db:
                detect_recurring(db)
            if get_settings().followup_auto_enabled:
                with session_scope() as db:
                    run_followup_cycle(db)
            with self._status_lock:
                self._state["last_run_at"] = now_iso
                self._state["last_status"] = "OK"
                self._state["last_scanned_count"] = int(result.get("scanned_count", 0))
                self._state["last_alerts_created"] = int(result.get("alerts_created", 0))
                self._state["last_error"] = None
        except Exception as exc:
            error_msg = f"{type(exc).__name__}: {exc}"
            logger.warning("Periodic SLA scan tick failed: %s", error_msg)
            with self._status_lock:
                self._state["last_run_at"] = now_iso
                self._state["last_status"] = "ERROR"
                self._state["last_error"] = type(exc).__name__
        finally:
            if mongo_repo is not None:
                try:
                    mongo_repo.release_job_lease(
                        "sla_scan",
                        self.owner_id,
                        status="ERROR" if error_msg else "IDLE",
                        last_error=error_msg,
                    )
                except Exception:
                    pass
            if local_locked:
                self._run_lock.release()

    def _loop(self) -> None:
        while not self._stop_event.wait(self.interval_seconds):
            self._run_once()


_sla_worker_ref: _SlaScanWorker | None = None


def _sla_worker_status(settings: Any) -> dict[str, Any]:
    if _sla_worker_ref is not None:
        return _sla_worker_ref.status()
    return {
        "enabled": settings.app_env != "test",
        "running": False,
        "interval_min": int(settings.sla_scan_interval_min),
        "last_run_at": None,
        "last_status": "DISABLED_IN_TEST" if settings.app_env == "test" else "STOPPED",
        "last_scanned_count": 0,
        "last_alerts_created": 0,
        "last_error": None,
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema and background workers cleanly on startup."""
    global _sla_worker_ref
    init_db()
    settings = get_settings()
    if settings.app_env == "test":
        yield
        return

    if os.getenv("AUTO_SEED_DATASETS", "").strip().lower() in ("1", "true", "yes"):
        try:
            from app.services.dataset_rag import ensure_reference_sql_seeded

            with session_scope() as db:
                seeded = ensure_reference_sql_seeded(db)
                if any(seeded.values()):
                    logger.info("Startup dataset bootstrap complete: %s", seeded)
        except Exception as exc:
            logger.warning("Startup dataset bootstrap deferred (%s)", type(exc).__name__)

    worker = IndexWorker()
    worker.start()
    sla_worker = _SlaScanWorker(interval_minutes=settings.sla_scan_interval_min)
    _sla_worker_ref = sla_worker
    sla_worker.start()
    start_whatsapp_poller()

    def _warm_telemetry() -> None:
        try:
            from app.core import redis_cache
            from app.core.llm import _ensure_openinference
            from app.core.tracing import get_langfuse_client

            r_stat = redis_cache.health(ping=True)
            if r_stat.get("reachable"):
                logger.info("Redis Cloud connected (ping_ms=%s, mode=%s).", r_stat.get("ping_ms"), r_stat.get("mode"))
                # Pre-warm Category Master into L1+L2 Redis so the first voice/chat turn is instant.
                try:
                    with session_scope() as warm_db:
                        from app.api.assets import _serialize_category
                        rows = warm_db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
                        redis_cache.cache_set_json(
                            "master_categories",
                            "all:all",
                            {"categories": [_serialize_category(r) for r in rows], "total": len(rows)},
                            ttl_s=600,
                            async_l2=False,
                        )
                except Exception:
                    pass
            get_langfuse_client()
            _ensure_openinference()
        except Exception:
            pass

    threading.Thread(target=_warm_telemetry, daemon=True, name="ai-warmup").start()
    if settings.exotel_calling_enabled:
        def _warm_calling() -> None:
            import asyncio
            from app.calling.tts import warm_call_prompts
            from app.core.llm import refresh_call_routes

            try:
                refresh_call_routes()
                asyncio.run(warm_call_prompts())
            except Exception as exc:
                logger.warning("Calling warm-up skipped (%s)", type(exc).__name__)

        threading.Thread(target=_warm_calling, daemon=True, name="calling-warmup").start()
    try:
        yield
    finally:
        stop_whatsapp_poller()
        sla_worker.stop()
        _sla_worker_ref = None
        worker.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with all Phase 1 & Phase 2 routers."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="Voice2Fix Agentic Civic Grievance Redressal Backend (6 Cooperative AI Agents)",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    is_prod = settings.app_env.strip().lower() == "production"
    configured_origins = settings.cors_origins_list
    if is_prod:
        cors_kwargs: dict[str, Any] = {
            "allow_origins": configured_origins or list(_HOSTED_FRONTEND_ORIGINS),
            "allow_credentials": True,
            "allow_methods": ["*"],
            "allow_headers": ["*"],
        }
    else:
        dev_origins = list(dict.fromkeys([*(configured_origins or _DEV_LOCAL_ORIGINS), *_HOSTED_FRONTEND_ORIGINS]))
        cors_kwargs = {
            "allow_origins": dev_origins,
            "allow_origin_regex": _DEV_ORIGIN_REGEX,
            "allow_credentials": True,
            "allow_methods": ["*"],
            "allow_headers": ["*"],
        }
    application.add_middleware(CORSMiddleware, **cors_kwargs)

    for r in (
        auth.router,
        assets.router,
        translate.public_router,
        translate.router,
        media.router,
        stt.router,
        voice.router,
        voice_ws.router,
        chat.router,
        classification.router,
        orchestrator.router,
        grievances.router,
        intelligence.router,
        intelligence_hybrid.router,
        operations.router,
        security.router,
        connectivity.router,
        department_portal.router,
        civic_assets.router,
        assets_3d.router,
        whatsapp_router,
        calling_router,
    ):
        application.include_router(r)
    application.include_router(escalations.router)
    application.include_router(tasks.router)
    application.include_router(accountability.router)
    application.include_router(evidence.router)
    application.include_router(civic_intelligence.router)

    _INTERNAL_ERROR_MSG = "Something went wrong on our side. Please try again in a moment."
    _UNAVAILABLE_ERROR_MSG = "We are temporarily unable to complete your request. Please try again in a moment."
    _TIMEOUT_ERROR_MSG = "This is taking longer than expected. Please try again in a moment."
    _FORBIDDEN_ERROR_MSG = "You do not have permission to perform this action."
    _BAD_REQUEST_ERROR_MSG = "Please check the details you entered and try again."
    _TECH_LEAK_RE = re.compile(
        r"api\s+(?:is\s+)?(?:not\s+)?unreachable|backend|server\s+(?:is\s+)?unreachable|"
        r"server\s+error|internal\s+server|dioexception|axioserror|network\s+error|"
        r"failed\s+to\s+fetch|econnrefused|econnreset|etimedout|enotfound|"
        r"mongodb|pymongo|mongomock|redis|qdrant|groq|gemini|openrouter|\bllm\b|\bbrevo\b|"
        r"sqlalchemy|psycopg|celery|uvicorn|fastapi|starlette|pydantic|\brbac\b|server-side|"
        r"stack\s*trace|traceback|\bjson\b|http\s*5\d\d|status\s+code\s+\d+|\bendpoint\b|"
        r"railway\.app|\brailway\b|localhost|127\.0\.0\.1|10\.0\.2\.2|https?://|wss?://|"
        r"\b(?:KeyError|ValueError|TypeError|RuntimeError|AttributeError|ConnectionError|"
        r"TimeoutError|OSError|OperationalError|PyMongoError)\b",
        re.IGNORECASE,
    )

    def _safe_error_message(raw: Any, fallback: str) -> str:
        if not isinstance(raw, str):
            return fallback
        cleaned = raw.strip()
        if not cleaned:
            return fallback
        if cleaned.startswith("Value error, "):
            cleaned = cleaned[len("Value error, "):].strip()
        if not cleaned or "Traceback (" in cleaned or _TECH_LEAK_RE.search(cleaned):
            return fallback
        return cleaned

    def _status_fallback(status_code: int) -> str:
        if status_code == 400:
            return _BAD_REQUEST_ERROR_MSG
        if status_code == 401:
            return "Your session has expired or your sign-in details are incorrect."
        if status_code == 403:
            return _FORBIDDEN_ERROR_MSG
        if status_code == 404:
            return "We could not find what you were looking for."
        if status_code in (408, 504):
            return _TIMEOUT_ERROR_MSG
        if status_code == 422:
            return "Please check the highlighted fields and try again."
        if status_code == 429:
            return "Too many requests right now. Please wait a moment and try again."
        if status_code == 503:
            return _UNAVAILABLE_ERROR_MSG
        if status_code >= 500:
            return _INTERNAL_ERROR_MSG
        return _BAD_REQUEST_ERROR_MSG

    @application.exception_handler(ToolGatewayError)
    async def _gateway_refusal(_request: Request, exc: ToolGatewayError):
        fallback = _status_fallback(exc.status_code)
        detail = fallback if exc.status_code >= 500 else _safe_error_message(exc.message, fallback)
        if detail != exc.message:
            logger.warning("Sanitized ToolGatewayError (%s %s): %s", exc.status_code, exc.code, exc.message)
        return JSONResponse(status_code=exc.status_code, content={"detail": detail, "code": exc.code})

    @application.exception_handler(RequestValidationError)
    async def _validation_error_handler(_request: Request, exc: RequestValidationError):
        sanitized_errors: list[dict[str, Any]] = []
        for item in exc.errors():
            raw_msg = str(item.get("msg", "")).strip()
            msg = _safe_error_message(raw_msg, "Please enter a valid value.")
            sanitized_errors.append(
                {
                    "loc": list(item.get("loc", ())),
                    "msg": msg,
                    "type": str(item.get("type", "validation_error")),
                }
            )
        return JSONResponse(status_code=422, content={"detail": sanitized_errors})

    @application.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
        headers = getattr(exc, "headers", None)
        if exc.status_code >= 500:
            logger.warning(
                "Sanitized HTTP %s on %s %s: %s",
                exc.status_code,
                request.method,
                request.url.path,
                exc.detail,
            )
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": _status_fallback(exc.status_code)},
                headers=headers,
            )
        if isinstance(exc.detail, str):
            detail = _safe_error_message(exc.detail, _status_fallback(exc.status_code))
            if detail != exc.detail:
                logger.warning(
                    "Sanitized HTTP %s detail on %s %s: %s",
                    exc.status_code,
                    request.method,
                    request.url.path,
                    exc.detail,
                )
            return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=headers)
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=headers)

    @application.exception_handler(PyMongoError)
    async def _mongo_exception_handler(request: Request, exc: PyMongoError):
        is_conn_issue = isinstance(
            exc,
            (AutoReconnect, ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError),
        )
        logger.exception("Database failure on %s %s", request.method, request.url.path)
        if is_conn_issue:
            return JSONResponse(
                status_code=503,
                content={"detail": _UNAVAILABLE_ERROR_MSG, "code": "SERVICE_UNAVAILABLE"},
            )
        return JSONResponse(
            status_code=500,
            content={"detail": _INTERNAL_ERROR_MSG, "code": "INTERNAL_ERROR"},
        )

    @application.exception_handler(httpx.HTTPError)
    async def _upstream_http_error_handler(request: Request, exc: httpx.HTTPError):
        logger.warning("Upstream request failure on %s %s: %s", request.method, request.url.path, type(exc).__name__)
        if isinstance(exc, httpx.TimeoutException):
            return JSONResponse(
                status_code=504,
                content={"detail": _TIMEOUT_ERROR_MSG, "code": "TIMEOUT"},
            )
        status_code = 503 if isinstance(exc, httpx.ConnectError) else 502
        return JSONResponse(
            status_code=status_code,
            content={"detail": _UNAVAILABLE_ERROR_MSG, "code": "SERVICE_UNAVAILABLE"},
        )

    @application.exception_handler(TimeoutError)
    async def _timeout_error_handler(request: Request, _exc: TimeoutError):
        logger.warning("Timeout on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=504,
            content={"detail": _TIMEOUT_ERROR_MSG, "code": "TIMEOUT"},
        )

    @application.exception_handler(ConnectionError)
    async def _connection_error_handler(request: Request, _exc: ConnectionError):
        logger.warning("Connection failure on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=503,
            content={"detail": _UNAVAILABLE_ERROR_MSG, "code": "SERVICE_UNAVAILABLE"},
        )

    @application.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, _exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": _INTERNAL_ERROR_MSG, "code": "INTERNAL_ERROR"},
        )

    _health_lock = threading.Lock()
    _health_cache: dict[str, Any] = {"ts": 0.0, "payload": None}
    _HEALTH_TTL_SECONDS = 30.0

    def _vector_health_snapshot() -> dict[str, Any]:
        vs = get_vector_store()
        status_info = vs.status()
        client = vs.get_client()
        out: dict[str, int] = {}
        for col_name in ("departments_v1", "category_master_v1", vs.collection_name):
            try:
                out[col_name] = (
                    int(client.count(collection_name=col_name, exact=True).count)
                    if client.collection_exists(col_name)
                    else 0
                )
            except Exception:
                out[col_name] = -1
        return {**status_info, "collections": out}

    def _mongo_counts_snapshot() -> dict[str, int]:
        db = get_session_factory()()
        try:
            raw_db = getattr(db, "_db", None)
            if raw_db is not None and "mongomock" not in type(raw_db).__module__:
                with ThreadPoolExecutor(max_workers=3) as cex:
                    f_cat = cex.submit(raw_db[CategoryMaster.__collection__].count_documents, {})
                    f_tkt = cex.submit(raw_db[Ticket.__collection__].count_documents, {})
                    f_inc = cex.submit(raw_db[Incident.__collection__].count_documents, {})
                    return {
                        "categories": int(f_cat.result()),
                        "tickets": int(f_tkt.result()),
                        "incidents": int(f_inc.result()),
                    }
            return {
                "categories": db.query(CategoryMaster).count(),
                "tickets": db.query(Ticket).count(),
                "incidents": db.query(Incident).count(),
            }
        finally:
            db.close()

    @application.get("/health", tags=["health"])
    @application.get("/api/health", tags=["health"])
    def health_check() -> dict[str, Any]:
        now_mono = time.monotonic()
        cached_payload = _health_cache["payload"]
        if cached_payload is not None and (now_mono - float(_health_cache["ts"])) < _HEALTH_TTL_SECONDS:
            return cached_payload
        with _health_lock:
            now_mono = time.monotonic()
            cached_payload = _health_cache["payload"]
            if cached_payload is not None and (now_mono - float(_health_cache["ts"])) < _HEALTH_TTL_SECONDS:
                return cached_payload

            with ThreadPoolExecutor(max_workers=2) as hex_:
                f_counts = hex_.submit(_mongo_counts_snapshot)
                f_vec = hex_.submit(_vector_health_snapshot)
                counts = f_counts.result()
                vector_snapshot = f_vec.result()

            provenance_file = settings.datasets_dir / "README_dataset_notes.txt"
            provenance_text = provenance_file.read_text(encoding="utf-8-sig").lower() if provenance_file.is_file() else ""
            is_synthetic_dataset = "all records in these files are synthetic" in provenance_text
            provenance_verified = any(line.strip() == "source_verified=true" for line in provenance_text.splitlines())

            payload = {
                "status": "ok",
                "app": settings.app_name,
                "env": settings.app_env,
                "database": "mongodb_atlas",
                "auth_store": "mongodb",
                "operational_store": "mongodb",
                "sla_scan_worker": _sla_worker_status(settings),
                "mongodb": mongo_status(),
                "vector_store": vector_snapshot,
                "langfuse": langfuse_health(verify_live=False),
                "redis": __import__("app.core.redis_cache", fromlist=["health"]).health(ping=False),
                "llm": get_llm_client().health(),
                "tts": {
                    "provider": settings.voice_tts_engine,
                    "server_tts_ready": False,
                    "note": "device_tts_readiness_is_client_reported",
                    "realtime_duplex_ready": voice._livekit_status()["ready"],
                },
                "whatsapp": {
                    "provider": "green_api",
                    "configured": settings.green_api_configured,
                    "poller": whatsapp_poller_status(),
                },
                "calling": calling_exotel_status(),
                "counts": counts,
                "data_provenance": {
                    "status": "synthetic_evaluation_data" if is_synthetic_dataset else "operator_source_unverified",
                    "is_synthetic": is_synthetic_dataset,
                    "provenance_documented": bool(provenance_text.strip()),
                    "provenance_verified": provenance_verified and not is_synthetic_dataset,
                },
            }
            _health_cache["payload"] = payload
            _health_cache["ts"] = time.monotonic()
            return payload

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host=host, port=port)
