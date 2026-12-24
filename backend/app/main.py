"""FastAPI Application Entrypoint mounting all Voice2Fix routers, CORS, health, and live startup seed."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import classification, assets, assets_3d, auth, chat, department_portal, grievances, intelligence, media, operations, translate
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, mongo_status
from app.core.llm import get_llm_client
from app.core.tracing import langfuse_health
from app.db.models import CategoryMaster, Incident, Ticket
from app.services.vector import get_vector_store
from app.services.grievance_index import IndexWorker
from app.voice.router import gemini_voice_configured, sarvam_status, router as voice_router
from app.voice.config import CONFIG as voice_config, VOICES as VOICE_MAP

logger = logging.getLogger("voice2fix.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema cleanly on startup."""
    init_db()
    if get_settings().app_env == "test":
        yield
        return
    worker = IndexWorker()
    worker.start()

    def _warm_telemetry() -> None:
        try:
            from app.core.llm import _ensure_openinference
            from app.core.tracing import get_langfuse_client

            get_langfuse_client()
            _ensure_openinference()
        except Exception:
            pass

    import threading

    threading.Thread(target=_warm_telemetry, daemon=True, name="ai-warmup").start()
    try:
        yield
    finally:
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

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
        allow_origin_regex=(
            r"https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
            r"192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for r in (
        auth.router,
        assets.router,
        translate.public_router,
        translate.router,
        media.router,
        chat.router,
        voice_router,
        classification.router,
        grievances.router,
        intelligence.router,
        operations.router,
        department_portal.router,
        assets_3d.router,
    ):
        application.include_router(r)

    _health_lock = threading.Lock()
    _health_cache: dict[str, Any] = {"ts": 0.0, "payload": None}
    _HEALTH_TTL_SECONDS = 10.0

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

            db = get_session_factory()()
            try:
                counts = {
                    "categories": db.query(CategoryMaster).count(),
                    "tickets": db.query(Ticket).count(),
                    "incidents": db.query(Incident).count(),
                }
            finally:
                db.close()

            provenance_file = settings.datasets_dir / "README_dataset_notes.txt"
            provenance_text = provenance_file.read_text(encoding="utf-8-sig").lower() if provenance_file.is_file() else ""
            is_synthetic_dataset = "all records in these files are synthetic" in provenance_text
            provenance_verified = any(line.strip() == "source_verified=true" for line in provenance_text.splitlines())

            payload = {
                "status": "ok",
                "app": settings.app_name,
                "env": settings.app_env,
                "database": "sqlite_wal" if settings.is_sqlite else "postgres",
                "mongodb": mongo_status(),
                "vector_store": get_vector_store().status(),
                "langfuse": langfuse_health(verify_live=False),
                "llm": get_llm_client().health(),
                "tts": sarvam_status() or (
                    {
                        "provider": voice_config.provider,
                        "framework": voice_config.framework,
                        "mode": settings.gemini_tts_model,
                        "live_model": settings.gemini_live_model,
                        "stt_model": settings.gemini_stt_model,
                        "voice": settings.gemini_voice_name,
                        "voices": VOICE_MAP,
                        "vad": "silero",
                        "webrtc": True,
                        "ready": True,
                        "fallback": "client_tts",
                    }
                    if gemini_voice_configured()
                    else {"provider": "client_tts", "mode": "normal_voice", "ready": True}
                ),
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
