"""Global pytest fixture isolating every test onto an in-memory mongomock database.

Guarantees tests NEVER connect to or mutate the live MongoDB Atlas cluster.
"""

from __future__ import annotations

import mongomock
import pytest

from app.core.mongo import reset_mongo_for_tests, set_mongo_database_for_tests

pytest_plugins = ["tests.test_agents_pipeline"]


@pytest.fixture(autouse=True)
def _isolate_mongomock_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    client = mongomock.MongoClient()
    set_mongo_database_for_tests(client["voice2fix_test"])
    yield
    reset_mongo_for_tests()
