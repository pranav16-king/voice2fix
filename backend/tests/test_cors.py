"""CORS allowlist verification for hosted Vercel frontend and preflight requests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


def _make_client(monkeypatch, env: str, cors_origins: str = "") -> TestClient:
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", cors_origins)
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    if env == "production":
        monkeypatch.setenv("JWT_SECRET", "prod-test-jwt-secret-at-least-32-chars-long")
        monkeypatch.setenv("WEBHOOK_SIGNING_DEFAULT_SECRET", "prod-test-webhook-secret-at-least-32-chars")
    get_settings.cache_clear()
    return TestClient(create_app())


def test_cors_allows_vercel_frontend_in_development(monkeypatch):
    client = _make_client(monkeypatch, "development")
    try:
        opt = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://voice2fix.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert opt.status_code == 200
        assert opt.headers.get("access-control-allow-origin") == "https://voice2fix.vercel.app"
        assert opt.headers.get("access-control-allow-credentials") == "true"

        evil = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert evil.status_code == 400
        assert "access-control-allow-origin" not in evil.headers
    finally:
        get_settings.cache_clear()


def test_cors_defaults_to_vercel_frontend_in_production_without_override(monkeypatch):
    client = _make_client(monkeypatch, "production", "")
    try:
        opt = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://voice2fix.vercel.app",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert opt.status_code == 200
        assert opt.headers.get("access-control-allow-origin") == "https://voice2fix.vercel.app"
    finally:
        get_settings.cache_clear()


def test_cors_respects_explicit_production_allowlist(monkeypatch):
    client = _make_client(monkeypatch, "production", "https://custom.example")
    try:
        ok = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://custom.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert ok.status_code == 200
        assert ok.headers.get("access-control-allow-origin") == "https://custom.example"

        blocked = client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://voice2fix.vercel.app",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert blocked.status_code == 400
    finally:
        get_settings.cache_clear()
