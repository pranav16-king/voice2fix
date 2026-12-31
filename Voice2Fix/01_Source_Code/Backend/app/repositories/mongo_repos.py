"""MongoDB Atlas repositories for authentication, operational records, and job leases."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db.models import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return None


def _attach_geojson(doc: dict[str, Any], *, lat_key: str = "latitude", lng_key: str = "longitude") -> dict[str, Any]:
    payload = dict(doc)
    lat = payload.get(lat_key)
    lng = payload.get(lng_key)
    try:
        if lat is not None and lng is not None:
            lat_f = float(lat)
            lng_f = float(lng)
            if -90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0:
                payload["location_geo"] = {"type": "Point", "coordinates": [lng_f, lat_f]}
    except (TypeError, ValueError):
        pass
    return payload


class MongoAuthRepository:
    """MongoDB Atlas repository for users and hashed password reset credentials."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self.users = db["users"]
        self.reset_tokens = db["password_reset_tokens"]

    def find_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        return self.users.find_one({"user_id": user_id})

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        norm = (email or "").strip().lower()
        if not norm:
            return None
        doc = self.users.find_one({"normalized_email": norm})
        if doc is None:
            doc = self.users.find_one({"email": norm})
        return doc

    def find_by_mobile(self, mobile_number: str | None) -> dict[str, Any] | None:
        norm = (mobile_number or "").strip()
        if not norm:
            return None
        doc = self.users.find_one({"normalized_mobile": norm})
        if doc is None:
            doc = self.users.find_one({"mobile_number": norm})
        return doc

    def find_by_mobile_variants(self, variants: list[str]) -> list[dict[str, Any]]:
        clean = [str(v).strip() for v in variants if str(v).strip()]
        if not clean:
            return []
        return list(
            self.users.find(
                {
                    "$or": [
                        {"normalized_mobile": {"$in": clean}},
                        {"mobile_number": {"$in": clean}},
                    ]
                }
            )
        )

    def find_department_user(self, department_id: str | None) -> dict[str, Any] | None:
        norm = (department_id or "").strip().upper()
        if not norm:
            return None
        return self.users.find_one({"department_id": norm, "role": "department"})

    def count_users(self) -> int:
        return int(self.users.count_documents({}))

    def count_by_role(self, role: str) -> int:
        return int(self.users.count_documents({"role": role}))

    def create_user(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        email_norm = str(doc["email"]).strip().lower()
        mobile_raw = doc.get("mobile_number")
        mobile_norm = str(mobile_raw).strip() if mobile_raw else None
        payload: dict[str, Any] = {
            "_id": str(doc["user_id"]),
            "user_id": str(doc["user_id"]),
            "full_name": str(doc["full_name"]),
            "email": email_norm,
            "normalized_email": email_norm,
            "mobile_number": mobile_norm,
            "password_hash": str(doc["password_hash"]),
            "role": str(doc.get("role") or "citizen"),
            "department_id": doc.get("department_id"),
            "pseudonym": str(doc["pseudonym"]),
            "preferred_language": str(doc.get("preferred_language") or "en"),
            "channels_json": dict(
                doc.get("channels_json")
                or {
                    "in_app": True,
                    "push": True,
                    "email": True,
                    "whatsapp": False,
                    "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
                }
            ),
            "is_active": bool(doc.get("is_active", True)),
            "email_verified": bool(doc.get("email_verified", False)),
            "token_version": int(doc.get("token_version", 0) or 0),
            "created_at": doc.get("created_at") or now,
            "updated_at": doc.get("updated_at") or now,
        }
        if mobile_norm:
            payload["normalized_mobile"] = mobile_norm
        self.users.insert_one(payload)
        return payload

    def update_profile(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        set_fields = dict(updates)
        set_fields["updated_at"] = _utc_now()
        unset_fields: dict[str, str] = {}
        if "mobile_number" in set_fields:
            mob = set_fields["mobile_number"]
            if mob:
                set_fields["normalized_mobile"] = str(mob).strip()
            else:
                unset_fields["normalized_mobile"] = ""
        update_doc: dict[str, Any] = {"$set": set_fields}
        if unset_fields:
            update_doc["$unset"] = unset_fields
        self.users.update_one({"user_id": user_id}, update_doc)
        return self.find_by_user_id(user_id)

    def update_email(self, user_id: str, new_email: str) -> dict[str, Any] | None:
        norm = new_email.strip().lower()
        self.users.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "email": norm,
                    "normalized_email": norm,
                    "email_verified": False,
                    "updated_at": _utc_now(),
                }
            },
        )
        return self.find_by_user_id(user_id)

    def create_reset_token(
        self,
        *,
        token_id: str,
        user_id: str,
        email: str,
        code_hash: str,
        token_hash: str,
        expires_at: datetime,
    ) -> dict[str, Any]:
        now = _utc_now()
        norm_email = email.strip().lower()
        self.reset_tokens.update_many(
            {"user_id": user_id, "used_at": None},
            {"$set": {"used_at": now}},
        )
        doc: dict[str, Any] = {
            "_id": token_id,
            "token_id": token_id,
            "user_id": user_id,
            "email": norm_email,
            "normalized_email": norm_email,
            "code_hash": code_hash,
            "token_hash": token_hash,
            "attempts": 0,
            "expires_at": expires_at,
            "used_at": None,
            "created_at": now,
        }
        self.reset_tokens.insert_one(doc)
        return doc

    def consume_reset_token(
        self,
        *,
        email: str,
        otp_hash: str,
        token_hash: str,
        new_password_hash: str,
        max_attempts: int = 5,
        now: datetime | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """Atomically consume a matching reset credential and increment user token_version."""
        ts = now or _utc_now()
        norm_email = email.strip().lower()

        try:
            from pymongo import ReturnDocument

            return_after = ReturnDocument.AFTER
        except Exception:
            return_after = True

        consumed = self.reset_tokens.find_one_and_update(
            {
                "normalized_email": norm_email,
                "used_at": None,
                "attempts": {"$lt": max_attempts},
                "expires_at": {"$gt": ts},
                "$or": [{"code_hash": otp_hash}, {"token_hash": token_hash}],
            },
            {"$set": {"used_at": ts}},
            return_document=return_after,
        )
        if consumed is not None:
            updated_user = self.users.find_one_and_update(
                {"user_id": consumed["user_id"]},
                {
                    "$set": {"password_hash": new_password_hash, "updated_at": ts},
                    "$inc": {"token_version": 1},
                },
                return_document=return_after,
            )
            return True, "ok", updated_user

        active = self.reset_tokens.find_one_and_update(
            {
                "normalized_email": norm_email,
                "used_at": None,
                "expires_at": {"$gt": ts},
            },
            {"$inc": {"attempts": 1}},
            sort=[("created_at", -1)],
            return_document=return_after,
        )
        if active is not None and int(active.get("attempts", 0)) >= max_attempts:
            self.reset_tokens.update_one(
                {"token_id": active["token_id"]},
                {"$set": {"used_at": ts}},
            )
            return False, "locked", None
        return False, "invalid", None

    @staticmethod
    def doc_to_user_model(doc: dict[str, Any]) -> User:
        """Convert a Mongo user document into a pure User document model instance."""
        return User.from_mongo_doc(doc)


class MongoOperationalRepository:
    """MongoDB Atlas repository for operational records, datasets, counters, and job leases."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self.tickets = db["tickets"]
        self.drafts = db["drafts"]
        self.datasets = db["data_assets"]
        self.counters = db["counters"]
        self.pipeline_jobs = db["pipeline_jobs"]

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        return self.tickets.find_one({"ticket_id": ticket_id})

    def upsert_ticket(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = _attach_geojson(doc)
        tid = str(payload["ticket_id"])
        payload["_id"] = tid
        self.tickets.replace_one({"_id": tid}, payload, upsert=True)
        return payload

    def list_tickets(
        self,
        query: dict[str, Any] | None = None,
        *,
        limit: int = 50,
        skip: int = 0,
    ) -> list[dict[str, Any]]:
        cursor = self.tickets.find(query or {}).sort("created_at", -1).skip(max(0, skip)).limit(max(1, limit))
        return list(cursor)

    def get_draft(self, draft_id: str) -> dict[str, Any] | None:
        return self.drafts.find_one({"draft_id": draft_id})

    def upsert_draft(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = dict(doc)
        did = str(payload["draft_id"])
        payload["_id"] = did
        self.drafts.replace_one({"_id": did}, payload, upsert=True)
        return payload

    def get_dataset(self, asset_name: str) -> dict[str, Any] | None:
        return self.datasets.find_one({"asset_name": asset_name})

    def upsert_dataset(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = dict(doc)
        name = str(payload["asset_name"])
        payload["_id"] = name
        self.datasets.replace_one({"_id": name}, payload, upsert=True)
        return payload

    def next_counter(self, name: str) -> int:
        from pymongo import ReturnDocument

        doc = self.counters.find_one_and_update(
            {"_id": name},
            {"$inc": {"seq": 1}, "$setOnInsert": {"name": name}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int((doc or {}).get("seq", 1))

    def acquire_job_lease(
        self,
        job_name: str,
        owner_id: str,
        *,
        ttl_seconds: int = 300,
        now: datetime | None = None,
    ) -> bool:
        """Acquire a distributed TTL job lease atomically via MongoDB find_one_and_update."""
        from pymongo.errors import DuplicateKeyError

        ts = now or _utc_now()
        expires_at = ts + timedelta(seconds=max(10, int(ttl_seconds)))
        job_id = f"lease:{job_name}"
        try:
            doc = self.pipeline_jobs.find_one_and_update(
                {
                    "_id": job_id,
                    "$or": [
                        {"lease_expires_at": {"$lte": ts}},
                        {"lease_owner": owner_id},
                        {"lease_expires_at": None},
                    ],
                },
                {
                    "$set": {
                        "job_id": job_id,
                        "job_name": job_name,
                        "status": "RUNNING",
                        "lease_owner": owner_id,
                        "lease_acquired_at": ts,
                        "lease_expires_at": expires_at,
                        "updated_at": ts,
                    }
                },
                upsert=True,
                return_document=True,
            )
            return bool(doc and doc.get("lease_owner") == owner_id)
        except DuplicateKeyError:
            return False

    def release_job_lease(
        self,
        job_name: str,
        owner_id: str,
        *,
        status: str = "IDLE",
        last_error: str | None = None,
        now: datetime | None = None,
    ) -> None:
        ts = now or _utc_now()
        job_id = f"lease:{job_name}"
        self.pipeline_jobs.update_one(
            {"_id": job_id, "lease_owner": owner_id},
            {
                "$set": {
                    "status": status,
                    "lease_expires_at": ts,
                    "last_error": last_error,
                    "updated_at": ts,
                }
            },
        )
