"""Durable copies of uploaded media.

The uploads folder is emptied on most hosts at each deploy, so it is treated as a cache.
With EVIDENCE_STORAGE_BACKEND=mongo (the default) the bytes are also kept in the existing
database and restored to the folder when a file is missing. Nothing here deletes originals.
"""

from __future__ import annotations

from datetime import datetime, timezone

from bson.binary import Binary

from app.core.config import get_settings
from app.core.mongo import get_mongo_database


def _blobs():
    return get_mongo_database()["media_blobs"]


def put(name: str, data: bytes) -> None:
    """Raises if the durable copy cannot be written, so a lost file is never silent."""
    if get_settings().evidence_storage_backend != "mongo":
        return
    _blobs().replace_one(
        {"_id": name},
        {"_id": name, "data": Binary(data), "size": len(data), "stored_at": datetime.now(timezone.utc).isoformat()},
        upsert=True,
    )


def get(name: str) -> bytes | None:
    if get_settings().evidence_storage_backend != "mongo":
        return None
    doc = _blobs().find_one({"_id": name})
    return bytes(doc["data"]) if doc else None
