"""Targeted tests for translation in-flight coalescing, cache safety, and language endpoints."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import translate as translate_api
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.translate import (
    MAX_CHARS,
    _CACHE_LOCK,
    _INFLIGHT,
    _MEM_CACHE,
    split_chunks,
    translate_texts,
)
from app.db.models import TranslationCache


@pytest.fixture()
def isolated_translate_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "translate_coalesce.db"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-translate-coalesce-32b")

    with _CACHE_LOCK:
        _MEM_CACHE.clear()
        _INFLIGHT.clear()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_translate_coalescing"])
    init_db()

    app = FastAPI()
    app.include_router(translate_api.public_router)
    app.include_router(translate_api.router)
    return TestClient(app)


def test_four_concurrent_identical_translate_requests_coalesce(
    isolated_translate_app: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0
    count_lock = threading.Lock()
    entered = threading.Event()

    def _slow_google_translate(_self: Any, text: str) -> str:
        nonlocal call_count
        with count_lock:
            call_count += 1
        entered.set()
        time.sleep(0.15)
        return text.replace("Water Supply", "पाणीपुरवठा").replace("Submit", "सबमिट करा")

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _slow_google_translate)

    def _post_once(_idx: int) -> dict[str, Any]:
        resp = isolated_translate_app.post(
            "/translate",
            json={"texts": ["Water Supply", "Submit"], "source": "en", "target": "mr"},
        )
        assert resp.status_code == 200
        return resp.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_post_once, range(4)))

    assert entered.is_set()
    assert call_count == 1
    for body in results:
        assert body["translated"] == ["पाणीपुरवठा", "सबमिट करा"]
        assert "google_translator" in body["provider"]
    assert sum(1 for body in results if body["cache_hits"] == 2) == 3

    with _CACHE_LOCK:
        assert len(_INFLIGHT) == 0

    db = get_session_factory()()
    try:
        rows = db.query(TranslationCache).all()
        assert len(rows) == 2
    finally:
        db.close()

    # Follow-up call must hit cache immediately with zero extra upstream calls.
    cached = isolated_translate_app.post(
        "/translate",
        json={"texts": ["Water Supply", "Submit"], "source": "en", "target": "mr"},
    )
    assert cached.status_code == 200
    assert cached.json()["translated"] == ["पाणीपुरवठा", "सबमिट करा"]
    assert cached.json()["cache_hits"] == 2
    assert call_count == 1


def test_concurrent_overlapping_batches_do_not_deadlock(
    isolated_translate_app: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls_by_token: dict[str, int] = {}
    lock = threading.Lock()

    def _mock_google(_self: Any, text: str) -> str:
        time.sleep(0.05)
        out_lines = []
        for line in text.splitlines():
            for token in ("Alpha", "Beta", "Gamma"):
                if token in line:
                    with lock:
                        calls_by_token[token] = calls_by_token.get(token, 0) + 1
            out_lines.append(line.replace("Alpha", "अल्फा").replace("Beta", "बीटा").replace("Gamma", "गामा"))
        return "\n".join(out_lines)

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _mock_google)

    def _run(items: list[str]) -> list[str]:
        db = get_session_factory()()
        try:
            return translate_texts(items, source="en", target="mr", db=db)["translations"]
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        f1 = pool.submit(_run, ["Alpha", "Beta"])
        f2 = pool.submit(_run, ["Beta", "Gamma"])
        f3 = pool.submit(_run, ["Gamma", "Alpha"])
        f4 = pool.submit(_run, ["Alpha", "Beta", "Gamma"])
        r1, r2, r3, r4 = f1.result(timeout=5), f2.result(timeout=5), f3.result(timeout=5), f4.result(timeout=5)

    assert r1 == ["अल्फा", "बीटा"]
    assert r2 == ["बीटा", "गामा"]
    assert r3 == ["गामा", "अल्फा"]
    assert r4 == ["अल्फा", "बीटा", "गामा"]
    assert calls_by_token == {"Alpha": 1, "Beta": 1, "Gamma": 1}
    with _CACHE_LOCK:
        assert len(_INFLIGHT) == 0


def test_concurrent_rate_limit_coalesces_and_preserves_chunking(
    isolated_translate_app: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0
    lock = threading.Lock()

    def _raise_429(*_args: Any, **_kwargs: Any) -> str:
        from deep_translator.exceptions import TooManyRequests

        nonlocal call_count
        with lock:
            call_count += 1
        time.sleep(0.1)
        raise TooManyRequests()

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _raise_429)
    monkeypatch.setattr("app.core.translate._call_llm_chunk", lambda *_args, **_kwargs: None)

    def _post(_idx: int) -> dict[str, Any]:
        resp = isolated_translate_app.post(
            "/translate",
            json={"texts": ["Rate Limited Phrase"], "lang": "mr"},
        )
        assert resp.status_code == 200
        return resp.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_post, range(4)))

    assert call_count == 1
    for body in results:
        assert body["translated"] == ["Rate Limited Phrase"]
        assert body["provider"] == "passthrough_fallback"
    with _CACHE_LOCK:
        assert len(_INFLIGHT) == 0
        assert len(_MEM_CACHE) == 0

    # MAX_CHARS chunking budget remains intact.
    assert MAX_CHARS == 4800
    chunks = split_chunks(["x" * 3000, "y" * 3000, "z" * 1000], max_chars=MAX_CHARS)
    assert len(chunks) == 2
    assert sum(len(s) for s in chunks[0]) <= MAX_CHARS
    assert sum(len(s) for s in chunks[1]) <= MAX_CHARS


def test_get_language_not_stale_cached_and_updates_immediately(
    isolated_translate_app: TestClient,
) -> None:
    r1 = isolated_translate_app.get("/get-language")
    assert r1.status_code == 200
    assert r1.json() == {"lang": "en"}
    assert "max-age" not in (r1.headers.get("cache-control") or "").lower()

    set_r = isolated_translate_app.post("/set-language", json={"lang": "mr"})
    assert set_r.status_code == 200
    assert set_r.json() == {"lang": "mr"}

    r2 = isolated_translate_app.get("/get-language")
    assert r2.status_code == 200
    assert r2.json() == {"lang": "mr"}
