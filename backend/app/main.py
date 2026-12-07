"""FastAPI Application Entrypoint mounting all Voice2Fix routers, CORS, health, and live startup seed."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import assets, auth, chat, grievances, intelligence, media, operations, translate
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, mongo_status
from app.core.llm import get_llm_client
from app.core.tracing import langfuse_health
from app.db.models import CategoryMaster, Incident, Ticket
from app.services.vector import get_vector_store

logger = logging.getLogger("voice2fix.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite WAL schema cleanly without inserting hardcoded or demo records."""
    init_db()
    yield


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
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for r in (
        auth.router,
        assets.router,
        translate.router,
        media.router,
        chat.router,
        grievances.router,
        intelligence.router,
        operations.router,
    ):
        application.include_router(r)

    @application.get("/health", tags=["health"])
    @application.get("/api/health", tags=["health"])
    def health_check() -> dict[str, Any]:
        init_db()
        db = get_session_factory()()
        try:
            counts = {
                "categories": db.query(CategoryMaster).count(),
                "tickets": db.query(Ticket).count(),
                "incidents": db.query(Incident).count(),
            }
        finally:
            db.close()

        return {
            "status": "ok",
            "app": settings.app_name,
            "env": settings.app_env,
            "database": "sqlite_wal" if settings.is_sqlite else "postgres",
            "mongodb": mongo_status(),
            "vector_store": get_vector_store().status(),
            "langfuse": langfuse_health(verify_live=False),
            "llm": get_llm_client().health(),
            "counts": counts,
        }

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8001"))
    uvicorn.run(app, host=host, port=port)
