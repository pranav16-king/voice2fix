"""Role-Based Access Control (RBAC) dependencies and principal resolution."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
import copy
import logging
import threading
import time
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.core.security import decode_token, verify_service_token
from app.db.models import User
from app.repositories.mongo_repos import MongoAuthRepository

logger = logging.getLogger(__name__)


class Role(str, Enum):
    CITIZEN = "citizen"
    DEPARTMENT = "department"
    OFFICER = "officer"
    SENSITIVE_CELL = "sensitive_cell"
    SUPERVISOR = "supervisor"
    ADMIN = "admin"


STAFF_ROLES = frozenset({Role.OFFICER.value, Role.SENSITIVE_CELL.value, Role.SUPERVISOR.value, Role.ADMIN.value})
SENSITIVE_ROLES = frozenset({Role.SENSITIVE_CELL.value, Role.SUPERVISOR.value, Role.ADMIN.value})
DEPARTMENT_AND_STAFF_ROLES = STAFF_ROLES | {Role.DEPARTMENT.value}

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class ActorPrincipal:
    """Unified principal representing an authenticated human user or an AI service agent."""

    actor_type: str  # "CITIZEN" | "HUMAN" | "DEPARTMENT" | "AI_SYSTEM"
    actor_id: str
    role: str
    email: str | None = None
    full_name: str | None = None
    department_id: str | None = None
    agent_name: str | None = None
    user: User | None = None


def _role_to_audit_actor(role: str) -> str:
    if role == Role.CITIZEN.value:
        return "CITIZEN"
    if role == Role.DEPARTMENT.value:
        return "DEPARTMENT"
    if role == "ai_agent":
        return "AI_SYSTEM"
    return "HUMAN"


def get_mongo_auth_repo_or_none() -> MongoAuthRepository:
    """Return MongoAuthRepository backed by MongoDB Atlas; fail closed with 503 if unavailable."""
    mongo_db = get_mongo_database()
    if mongo_db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication datastore (MongoDB Atlas) is unavailable.",
        )
    return MongoAuthRepository(mongo_db)


def _token_version_matches(payload: dict, user: User) -> bool:
    current_tv = int(getattr(user, "token_version", 0) or 0)
    if "tv" not in payload:
        return current_tv == 0
    try:
        return int(payload["tv"]) == current_tv
    except (TypeError, ValueError):
        return False


_USER_CACHE_TTL_SECONDS = 15.0
_user_cache_lock = threading.Lock()
_user_cache: dict[tuple[int, str, str], tuple[float, dict[str, Any]]] = {}


def _should_bypass_user_cache(mongo_db: Any) -> bool:
    if get_settings().app_env.strip().lower() == "test":
        return True
    if mongo_db is not None and "mongomock" in type(mongo_db).__module__:
        return True
    return False


def _user_cache_key(mongo_db: Any, user_id: str) -> tuple[int, str, str]:
    client_obj = getattr(mongo_db, "client", mongo_db)
    return (id(client_obj), str(getattr(mongo_db, "name", "")), user_id)


def invalidate_user_cache(user_id: str | None = None) -> None:
    """Clear cached auth user snapshot(s) after profile, email, role, or token_version updates."""
    with _user_cache_lock:
        if user_id is None:
            _user_cache.clear()
            return
        stale_keys = [k for k in _user_cache if k[2] == user_id]
        for k in stale_keys:
            _user_cache.pop(k, None)


def _load_user_by_id(user_id: str, db: Session) -> User | None:
    repo = get_mongo_auth_repo_or_none()
    if repo is not None:
        mongo_db = repo.db
        bypass = _should_bypass_user_cache(mongo_db)
        if not bypass:
            ck = _user_cache_key(mongo_db, user_id)
            now = time.monotonic()
            with _user_cache_lock:
                entry = _user_cache.get(ck)
                if entry is not None:
                    exp, cached_doc = entry
                    if now < exp:
                        return MongoAuthRepository.doc_to_user_model(copy.deepcopy(cached_doc))
                    _user_cache.pop(ck, None)
        doc = repo.find_by_user_id(user_id)
        if doc is None:
            return None
        if not bypass:
            ck = _user_cache_key(mongo_db, user_id)
            snap = copy.deepcopy(doc)
            now = time.monotonic()
            with _user_cache_lock:
                if len(_user_cache) > 2048:
                    expired = [k for k, (e, _) in _user_cache.items() if now >= e]
                    for k in expired:
                        _user_cache.pop(k, None)
                _user_cache[ck] = (now + _USER_CACHE_TTL_SECONDS, snap)
        return MongoAuthRepository.doc_to_user_model(doc)
    return db.query(User).filter(User.user_id == user_id).first()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated database User from a JWT bearer token."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")

    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token.") from exc

    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User access token required.")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token subject missing.")

    user = _load_user_by_id(str(user_id), db)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or not found.")
    if not _token_version_matches(payload, user):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been invalidated. Please sign in again.",
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return authenticated User if valid bearer token provided, otherwise None."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access":
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
    except jwt.PyJWTError:
        return None
    user = _load_user_by_id(str(user_id), db)
    if user is None or not user.is_active or not _token_version_matches(payload, user):
        return None
    return user


def get_current_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> ActorPrincipal:
    """Resolve either an authenticated User or an internal AI agent service token."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    token = credentials.credentials
    svc_claims = verify_service_token(token)
    if svc_claims is not None:
        return ActorPrincipal(
            actor_type="AI_SYSTEM",
            actor_id=svc_claims["sub"],
            role="ai_agent",
            agent_name=svc_claims["agent"],
        )

    user = get_current_user(credentials=credentials, db=db)
    return ActorPrincipal(
        actor_type=_role_to_audit_actor(user.role),
        actor_id=user.user_id,
        role=user.role,
        email=user.email,
        full_name=user.full_name,
        department_id=user.department_id,
        user=user,
    )


def require_roles(*allowed_roles: str | Role) -> Callable[..., User]:
    """Build a FastAPI dependency enforcing that the user holds one of the allowed roles."""
    allowed = {r.value if isinstance(r, Role) else str(r) for r in allowed_roles}

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not authorized for this resource.",
            )
        return user

    return _checker


require_staff = require_roles(Role.OFFICER, Role.SENSITIVE_CELL, Role.SUPERVISOR, Role.ADMIN)
require_admin = require_roles(Role.ADMIN)
require_sensitive_access = require_roles(Role.SENSITIVE_CELL, Role.SUPERVISOR, Role.ADMIN)
require_department_or_staff = require_roles(
    Role.DEPARTMENT, Role.OFFICER, Role.SENSITIVE_CELL, Role.SUPERVISOR, Role.ADMIN
)
