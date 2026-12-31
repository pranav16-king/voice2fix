"""Authentication, profile management, and password reset API endpoints."""

from __future__ import annotations

import hashlib
import hmac
import html
import secrets
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import DuplicateKeyError
from app.core.mongo_orm import DuplicateRecordError, Session

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.emailer import send_email
from app.core.rbac import STAFF_ROLES, get_current_user, get_mongo_auth_repo_or_none, invalidate_user_cache
from app.core.redact import mask_email
from app.core.security import (
    create_access_token,
    generate_reset_code_and_token,
    hash_password,
    hash_reset_credential,
    normalize_email,
    normalize_mobile,
    verify_password,
)
from app.db.models import CategoryMaster, Department, PasswordResetToken, User
from app.repositories.mongo_repos import MongoAuthRepository

router = APIRouter(prefix="/api/auth", tags=["auth"])

_ALLOWED_LANGUAGES = frozenset({"en", "mr", "hi"})
_RESET_MAX_ATTEMPTS = 5
_FORGOT_RATE_LIMIT = 5
_RESET_RATE_LIMIT = 15
_RATE_WINDOW_SECONDS = 15 * 60
_rate_lock = threading.Lock()
_rate_buckets: dict[str, deque[float]] = {}


def clear_auth_rate_limits() -> None:
    """Clear in-memory auth rate limit buckets (used by tests)."""
    with _rate_lock:
        _rate_buckets.clear()


def _rate_key(bucket: str, email: str, request: Request) -> str:
    client_ip = request.client.host if request.client and request.client.host else "unknown"
    raw = f"{bucket}:{email.strip().lower()}:{client_ip}".encode("utf-8")
    return hmac.new(get_settings().jwt_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def _enforce_rate_limit(key: str, *, limit: int, window_seconds: int = _RATE_WINDOW_SECONDS) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _rate_lock:
        if len(_rate_buckets) > 5000:
            stale = [k for k, q in _rate_buckets.items() if not q or q[-1] < cutoff]
            for k in stale:
                _rate_buckets.pop(k, None)
        bucket = _rate_buckets.setdefault(key, deque())
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait before trying again.",
            )
        bucket.append(now)


def _serialize_user(user: User) -> dict[str, Any]:
    return {
        "user_id": user.user_id,
        "full_name": user.full_name,
        "email": user.email,
        "mobile_number": user.mobile_number,
        "role": user.role,
        "department_id": user.department_id,
        "pseudonym": user.pseudonym,
        "preferred_language": user.preferred_language,
        "channels": user.channels_json,
        "is_active": user.is_active,
        "email_verified": user.email_verified,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _audit_actor_for_user(user: User) -> str:
    if user.role == "citizen":
        return "CITIZEN"
    if user.role == "department":
        return "DEPARTMENT"
    return "HUMAN"


def _issue_user_token(user: User) -> str:
    return create_access_token(
        user_id=user.user_id,
        email=user.email,
        role=user.role,
        department_id=user.department_id,
        full_name=user.full_name,
        pseudonym=user.pseudonym,
        token_version=int(getattr(user, "token_version", 0) or 0),
    )


def _validate_login_portal(
    *,
    user_role: str,
    user_dept_id: str | None,
    role: str | None,
    role_portal: str | None,
    department_id: str | None,
) -> None:
    if role:
        requested = role.strip().lower()
        if requested == "staff":
            if user_role not in STAFF_ROLES:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff role required.")
        elif user_role != requested:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account role '{user_role}' does not match requested role '{requested}'.",
            )
    if role_portal:
        portal = role_portal.strip().lower()
        if portal == "command_centre" and user_role not in STAFF_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Command Centre portal requires Officer, Supervisor, Sensitive Cell, or Admin role.",
            )
        if portal == "department" and user_role != "department":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department portal requires a department officer account.",
            )
        if portal == "department" and department_id and user_dept_id != department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account belongs to department '{user_dept_id}', not '{department_id}'.",
            )


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    mobile_number: str = Field(min_length=10, max_length=24)
    preferred_language: str = Field(default="en")

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("full_name must contain at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("mobile_number")
    @classmethod
    def _clean_mobile(cls, v: str) -> str:
        return normalize_mobile(v)

    @field_validator("preferred_language")
    @classmethod
    def _clean_lang(cls, v: str) -> str:
        lang = v.strip().lower()
        if lang not in _ALLOWED_LANGUAGES:
            raise ValueError("preferred_language must be one of: en, mr, hi.")
        return lang


class LoginRequest(BaseModel):
    email: str | None = None
    password: str = Field(min_length=1)
    role: str | None = None
    role_portal: str | None = None
    department_id: str | None = None

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return normalize_email(v)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    mobile_number: str | None = Field(default=None, min_length=10, max_length=24)
    preferred_language: str | None = None
    channels: dict[str, Any] | None = None

    @field_validator("mobile_number")
    @classmethod
    def _clean_mobile(cls, v: str | None) -> str | None:
        return normalize_mobile(v) if v is not None else None

    @field_validator("preferred_language")
    @classmethod
    def _clean_lang(cls, v: str | None) -> str | None:
        if v is None:
            return None
        lang = v.strip().lower()
        if lang not in _ALLOWED_LANGUAGES:
            raise ValueError("preferred_language must be one of: en, mr, hi.")
        return lang


class ChangeEmailRequest(BaseModel):
    new_email: str
    current_password: str = Field(min_length=1)

    @field_validator("new_email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return normalize_email(v)


class ForgotPasswordRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return normalize_email(v)


class ResetPasswordRequest(BaseModel):
    email: str
    new_password: str = Field(min_length=8, max_length=128)
    code: str | None = None
    token: str | None = None
    code_or_token: str | None = None

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return normalize_email(v)


def _is_unclaimed_stub_citizen(user_id: str, email: str, role: str) -> bool:
    """Return True only for auto-created citizen stubs that still lack a real email."""
    clean_email = str(email or "").strip().lower()
    return (
        str(role or "").strip().lower() == "citizen"
        and clean_email.endswith(".voice2fix.local")
    )


def _clear_wa_user_cache() -> None:
    try:
        from app.whatsapp.agent import _wa_user_cache

        _wa_user_cache.clear()
    except Exception:
        pass


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Register a citizen account, attaching email/credentials onto an existing WhatsApp/Call stub if mobile matches."""
    from app.whatsapp.config import phone_variants

    repo = get_mongo_auth_repo_or_none()
    pw_hash = hash_password(body.password)
    user_id = f"USR-{uuid.uuid4().hex[:12].upper()}"
    pseudonym = f"ANON-{uuid.uuid4().hex[:8].upper()}"
    variants = list(dict.fromkeys([body.mobile_number, *phone_variants(body.mobile_number)]))
    channels_default = {
        "in_app": True,
        "push": True,
        "email": True,
        "whatsapp": True,
        "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
    }

    if repo is not None:
        if repo.find_by_email(body.email) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
        existing_docs = repo.find_by_mobile_variants(variants)
        stub_doc: dict[str, Any] | None = None
        for cand in existing_docs:
            if _is_unclaimed_stub_citizen(str(cand.get("user_id") or ""), str(cand.get("email") or ""), str(cand.get("role") or "")):
                stub_doc = cand
            else:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered.")
        if stub_doc is not None:
            stub_id = str(stub_doc["user_id"])
            updated_doc = repo.update_profile(
                stub_id,
                {
                    "full_name": body.full_name,
                    "email": body.email,
                    "normalized_email": body.email,
                    "mobile_number": body.mobile_number,
                    "password_hash": pw_hash,
                    "preferred_language": body.preferred_language,
                    "channels_json": {**dict(stub_doc.get("channels_json") or {}), **channels_default},
                    "email_verified": False,
                    "token_version": int(stub_doc.get("token_version") or 0) + 1,
                },
            )
            invalidate_user_cache(stub_id)
            _clear_wa_user_cache()
            user = MongoAuthRepository.doc_to_user_model(updated_doc or stub_doc)
            log_human_audit(
                db,
                actor="CITIZEN",
                actor_id=user.user_id,
                action="USER_REGISTERED",
                reasoning="Citizen linked email and credentials onto existing WhatsApp/Calling mobile account.",
                output_ref=f"users/{user.user_id}",
                commit=True,
            )
            return {
                "access_token": _issue_user_token(user),
                "token_type": "bearer",
                "user": _serialize_user(user),
            }
        try:
            doc = repo.create_user(
                {
                    "user_id": user_id,
                    "full_name": body.full_name,
                    "email": body.email,
                    "mobile_number": body.mobile_number,
                    "password_hash": pw_hash,
                    "role": "citizen",
                    "pseudonym": pseudonym,
                    "preferred_language": body.preferred_language,
                    "channels_json": channels_default,
                    "is_active": True,
                    "email_verified": False,
                    "token_version": 0,
                }
            )
        except (DuplicateKeyError, DuplicateRecordError) as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email or mobile number is already registered.",
            ) from exc
        _clear_wa_user_cache()
        user = MongoAuthRepository.doc_to_user_model(doc)
        log_human_audit(
            db,
            actor="CITIZEN",
            actor_id=user.user_id,
            action="USER_REGISTERED",
            reasoning="Citizen registered via /api/auth/register with validated email and mobile.",
            output_ref=f"users/{user.user_id}",
            commit=True,
        )
        return {
            "access_token": _issue_user_token(user),
            "token_type": "bearer",
            "user": _serialize_user(user),
        }

    if db.query(User).filter(User.email == body.email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    existing_users = db.query(User).filter(User.mobile_number.in_(variants)).all()
    stub_user: User | None = None
    for cand in existing_users:
        if _is_unclaimed_stub_citizen(cand.user_id, cand.email, cand.role):
            stub_user = cand
        else:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered.")

    if stub_user is not None:
        stub_user.full_name = body.full_name
        stub_user.email = body.email
        stub_user.mobile_number = body.mobile_number
        stub_user.password_hash = pw_hash
        stub_user.preferred_language = body.preferred_language
        stub_user.channels_json = {**dict(stub_user.channels_json or {}), **channels_default}
        stub_user.email_verified = False
        stub_user.token_version = int(getattr(stub_user, "token_version", 0) or 0) + 1
        db.flush()
        invalidate_user_cache(stub_user.user_id)
        _clear_wa_user_cache()
        log_human_audit(
            db,
            actor="CITIZEN",
            actor_id=stub_user.user_id,
            action="USER_REGISTERED",
            reasoning="Citizen linked email and credentials onto existing WhatsApp/Calling mobile account.",
            output_ref=f"users/{stub_user.user_id}",
            commit=True,
        )
        db.refresh(stub_user)
        return {
            "access_token": _issue_user_token(stub_user),
            "token_type": "bearer",
            "user": _serialize_user(stub_user),
        }

    user = User(
        user_id=user_id,
        full_name=body.full_name,
        email=body.email,
        mobile_number=body.mobile_number,
        password_hash=pw_hash,
        role="citizen",
        pseudonym=pseudonym,
        preferred_language=body.preferred_language,
        channels_json=channels_default,
        is_active=True,
        email_verified=False,
        token_version=0,
    )
    db.add(user)
    db.flush()
    _clear_wa_user_cache()

    log_human_audit(
        db,
        actor="CITIZEN",
        actor_id=user.user_id,
        action="USER_REGISTERED",
        reasoning="Citizen registered via /api/auth/register with validated email and mobile.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )
    db.refresh(user)

    serialized_user = _serialize_user(user)
    return {
        "access_token": _issue_user_token(user),
        "token_type": "bearer",
        "user": serialized_user,
    }


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Authenticate a citizen, department desk (by email or selected department_id), or Command Centre staff user."""
    repo = get_mongo_auth_repo_or_none()
    if repo is not None:
        if body.email:
            doc = repo.find_by_email(body.email)
        elif (body.role_portal or "").strip().lower() == "department" and body.department_id:
            doc = repo.find_department_user(body.department_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Enter your email address or select a department to sign in.",
            )
        if doc is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
        user = MongoAuthRepository.doc_to_user_model(doc)
        pw_hash = user.password_hash
    else:
        if body.email:
            user = db.query(User).filter(User.email == body.email).first()
        elif (body.role_portal or "").strip().lower() == "department" and body.department_id:
            user = (
                db.query(User)
                .filter(User.department_id == body.department_id.strip().upper(), User.role == "department")
                .first()
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Enter your email address or select a department to sign in.",
            )
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
        pw_hash = user.password_hash
        user_snapshot = _serialize_user(user)
        user_id = user.user_id
        user_role = user.role
        user_dept_id = user.department_id
        user_active = bool(user.is_active)
        audit_actor = _audit_actor_for_user(user)
        token_value = _issue_user_token(user)
        db.rollback()
        if not verify_password(body.password, pw_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
        if not user_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
        _validate_login_portal(
            user_role=user_role,
            user_dept_id=user_dept_id,
            role=body.role,
            role_portal=body.role_portal,
            department_id=body.department_id,
        )
        log_human_audit(
            db,
            actor=audit_actor,  # type: ignore[arg-type]
            actor_id=user_id,
            action="USER_LOGIN",
            reasoning=f"Authenticated session issued for role={user_role}.",
            output_ref=f"users/{user_id}",
            commit=True,
        )
        return {
            "access_token": token_value,
            "token_type": "bearer",
            "user": user_snapshot,
        }

    if not verify_password(body.password, pw_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
    _validate_login_portal(
        user_role=user.role,
        user_dept_id=user.department_id,
        role=body.role,
        role_portal=body.role_portal,
        department_id=body.department_id.strip().upper() if body.department_id else None,
    )
    log_human_audit(
        db,
        actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
        actor_id=user.user_id,
        action="USER_LOGIN",
        reasoning=f"Authenticated session issued for role={user.role}.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )
    return {
        "access_token": _issue_user_token(user),
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return currently authenticated user profile."""
    serialized = _serialize_user(user)
    return {**serialized, "user": serialized}


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return full editable profile and notification channel settings."""
    return {"profile": _serialize_user(user)}


def _apply_profile_update(body: ProfileUpdateRequest, user: User, db: Session) -> dict[str, Any]:
    repo = get_mongo_auth_repo_or_none()
    changed: list[str] = []
    updates: dict[str, Any] = {}

    if body.full_name is not None:
        cleaned = body.full_name.strip()
        user.full_name = cleaned
        updates["full_name"] = cleaned
        changed.append("full_name")
    if body.mobile_number is not None and body.mobile_number != user.mobile_number:
        if repo is not None:
            conflict_doc = repo.find_by_mobile(body.mobile_number)
            if conflict_doc is not None and conflict_doc.get("user_id") != user.user_id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already in use.")
        else:
            conflict = (
                db.query(User)
                .filter(User.mobile_number == body.mobile_number, User.user_id != user.user_id)
                .first()
            )
            if conflict is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already in use.")
        user.mobile_number = body.mobile_number
        updates["mobile_number"] = body.mobile_number
        changed.append("mobile_number")
    if body.preferred_language is not None:
        user.preferred_language = body.preferred_language
        updates["preferred_language"] = body.preferred_language
        changed.append("preferred_language")
    if body.channels is not None:
        merged = dict(user.channels_json or {})
        merged.update(body.channels)
        user.channels_json = merged
        updates["channels_json"] = merged
        changed.append("channels")

    if changed:
        if repo is not None:
            updated_doc = repo.update_profile(user.user_id, updates)
            if updated_doc is not None:
                user = MongoAuthRepository.doc_to_user_model(updated_doc)
            invalidate_user_cache(user.user_id)
            log_human_audit(
                db,
                actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
                actor_id=user.user_id,
                action="PROFILE_UPDATED",
                reasoning=f"Updated profile fields: {', '.join(changed)}.",
                output_ref=f"users/{user.user_id}",
                commit=True,
            )
        else:
            log_human_audit(
                db,
                actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
                actor_id=user.user_id,
                action="PROFILE_UPDATED",
                reasoning=f"Updated profile fields: {', '.join(changed)}.",
                output_ref=f"users/{user.user_id}",
                commit=True,
            )
            db.refresh(user)

    return {"profile": _serialize_user(user), "updated_fields": changed}


@router.put("/profile")
def update_profile_put(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _apply_profile_update(body, user, db)


@router.patch("/profile")
def update_profile_patch(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _apply_profile_update(body, user, db)


@router.post("/change-email")
def change_email(
    body: ChangeEmailRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify password, update email uniquely, and send Brevo confirmation email."""
    repo = get_mongo_auth_repo_or_none()
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")

    if body.new_email == user.email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New email matches current email.")

    old_email = user.email
    if repo is not None:
        conflict_doc = repo.find_by_email(body.new_email)
        if conflict_doc is not None and conflict_doc.get("user_id") != user.user_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
        try:
            updated_doc = repo.update_email(user.user_id, body.new_email)
        except (DuplicateKeyError, DuplicateRecordError) as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already registered.",
            ) from exc
        if updated_doc is not None:
            user = MongoAuthRepository.doc_to_user_model(updated_doc)
        invalidate_user_cache(user.user_id)
    else:
        conflict = db.query(User).filter(User.email == body.new_email, User.user_id != user.user_id).first()
        if conflict is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
        user.email = body.new_email
        user.email_verified = False

    if user.role == "department" and user.department_id:
        dept = db.get(Department, user.department_id)
        if dept is not None:
            dept.contact_email = body.new_email
    db.commit()

    email_result = send_email(
        db,
        to_email=body.new_email,
        to_name=user.full_name,
        subject="Voice2Fix Email Address Updated",
        html_body=(
            f"<p>Hello {html.escape(user.full_name)},</p>"
            f"<p>Your Voice2Fix account email was updated from <b>{html.escape(mask_email(old_email))}</b> "
            f"to <b>{html.escape(body.new_email)}</b>.</p>"
        ),
        text_body=f"Your Voice2Fix account email was updated to {body.new_email}.",
        event_type="auth.email_changed",
        user_id=user.user_id,
        commit=False,
    )

    log_human_audit(
        db,
        actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
        actor_id=user.user_id,
        action="USER_EMAIL_CHANGED",
        reasoning=f"Account email updated from {mask_email(old_email)} to {mask_email(body.new_email)}.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )
    if repo is None:
        db.refresh(user)

    return {
        "user": _serialize_user(user),
        "access_token": _issue_user_token(user),
        "token_type": "bearer",
        "email_delivery": email_result,
    }


@router.post("/forgot-password")
def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create hashed reset credentials and dispatch email without account enumeration."""
    _enforce_rate_limit(_rate_key("forgot", body.email, request), limit=_FORGOT_RATE_LIMIT)

    masked = mask_email(body.email)
    expires_minutes = 15
    generic_response: dict[str, Any] = {
        "ok": True,
        "message": f"If an account exists for {masked}, a password reset code has been dispatched.",
        "email_masked": masked,
        "expires_in_minutes": expires_minutes,
    }

    repo = get_mongo_auth_repo_or_none()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)

    if repo is not None:
        user_doc = repo.find_by_email(body.email)
        if user_doc is None or not user_doc.get("is_active", True):
            return generic_response
        user = MongoAuthRepository.doc_to_user_model(user_doc)
        code, token = generate_reset_code_and_token()
        token_id = f"RST-{uuid.uuid4().hex[:12].upper()}"
        repo.create_reset_token(
            token_id=token_id,
            user_id=user.user_id,
            email=user.email,
            code_hash=hash_reset_credential("otp", code),
            token_hash=hash_reset_credential("token", token),
            expires_at=expires_at,
        )
        send_email(
            db,
            to_email=user.email,
            to_name=user.full_name,
            subject="Voice2Fix Password Reset Code",
            html_body=(
                f"<p>Hello {html.escape(user.full_name)},</p>"
                f"<p>Your Voice2Fix password reset code is <b>{code}</b> (valid for {expires_minutes} minutes).</p>"
                f"<p>Reset token: <code>{token}</code></p>"
            ),
            text_body=f"Your Voice2Fix password reset code is {code} (valid for {expires_minutes} minutes).",
            event_type="auth.password_reset",
            user_id=user.user_id,
            commit=True,
        )
        log_human_audit(
            db,
            actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
            actor_id=user.user_id,
            action="PASSWORD_RESET_REQUESTED",
            reasoning=f"Generated hashed reset credentials for {masked}.",
            output_ref=f"password_reset_tokens/{token_id}",
            commit=True,
        )
        return generic_response

    return generic_response


@router.post("/reset-password")
def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate hashed reset code/token atomically, enforce 5-attempt lockout, and rotate token_version."""
    _enforce_rate_limit(_rate_key("reset", body.email, request), limit=_RESET_RATE_LIMIT)

    secret_input = (body.code_or_token or body.code or body.token or "").strip()
    if not secret_input:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Provide 'code' or 'token'.")

    otp_hash = hash_reset_credential("otp", secret_input)
    token_hash = hash_reset_credential("token", secret_input)
    # Hash password before opening any DB write transaction.
    new_pw_hash = hash_password(body.new_password)
    now = datetime.now(timezone.utc)

    repo = get_mongo_auth_repo_or_none()
    user_doc = repo.find_by_email(body.email)
    if user_doc is None or not user_doc.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset credential.")
    ok, reason, updated_doc = repo.consume_reset_token(
        email=body.email,
        otp_hash=otp_hash,
        token_hash=token_hash,
        new_password_hash=new_pw_hash,
        max_attempts=_RESET_MAX_ATTEMPTS,
        now=now,
    )
    if not ok or updated_doc is None:
        detail = (
            "Reset code locked after too many failed attempts."
            if reason == "locked"
            else "Invalid or expired reset credential."
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
    invalidate_user_cache(str(updated_doc.get("user_id") or user_doc.get("user_id") or ""))
    user = MongoAuthRepository.doc_to_user_model(updated_doc)
    log_human_audit(
        db,
        actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
        actor_id=user.user_id,
        action="PASSWORD_RESET_COMPLETED",
        reasoning="Password updated and token_version incremented after validating active reset credential.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )
    return {"ok": True, "message": "Password reset successfully."}


@router.get("/setup-status")
def get_setup_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Report live DB initialization counts cleanly so UI handles zero-data state honestly."""
    repo = get_mongo_auth_repo_or_none()
    if repo is not None:
        users_count = repo.count_users()
        admin_count = repo.count_by_role("admin")
    else:
        users_count = db.query(User).count()
        admin_count = db.query(User).filter(User.role == "admin").count()
    return {
        "users_count": users_count,
        "staff_initialized": admin_count > 0,
        "departments_count": db.query(Department).count(),
        "categories_count": db.query(CategoryMaster).count(),
    }


@router.post("/bootstrap-admin", status_code=status.HTTP_201_CREATED)
def bootstrap_initial_admin(body: RegisterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create the initial Admin account strictly when zero admin users exist in the database."""
    repo = get_mongo_auth_repo_or_none()
    pw_hash = hash_password(body.password)
    user_id = f"USR-ADMIN-{uuid.uuid4().hex[:8].upper()}"
    pseudonym = f"STAFF-{uuid.uuid4().hex[:8].upper()}"

    if repo is not None:
        if repo.count_by_role("admin") > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An administrator account already exists. Sign in or use user management.",
            )
        if repo.find_by_email(body.email) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
        if repo.find_by_mobile(body.mobile_number) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered.")
        try:
            doc = repo.create_user(
                {
                    "user_id": user_id,
                    "full_name": body.full_name,
                    "email": body.email,
                    "mobile_number": body.mobile_number,
                    "password_hash": pw_hash,
                    "role": "admin",
                    "pseudonym": pseudonym,
                    "preferred_language": body.preferred_language,
                    "is_active": True,
                    "email_verified": True,
                    "token_version": 0,
                }
            )
        except (DuplicateKeyError, DuplicateRecordError) as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email or mobile number is already registered.",
            ) from exc
        user = MongoAuthRepository.doc_to_user_model(doc)
        log_human_audit(
            db,
            actor="HUMAN",
            actor_id=user.user_id,
            action="ADMIN_BOOTSTRAPPED",
            reasoning="Initial system administrator initialized via /api/auth/bootstrap-admin.",
            output_ref=f"users/{user.user_id}",
            commit=True,
        )
        return {
            "access_token": _issue_user_token(user),
            "token_type": "bearer",
            "user": _serialize_user(user),
        }

    if db.query(User).filter(User.role == "admin").count() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An administrator account already exists. Sign in or use user management.",
        )
    if db.query(User).filter(User.email == body.email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    if db.query(User).filter(User.mobile_number == body.mobile_number).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered.")

    user = User(
        user_id=user_id,
        full_name=body.full_name,
        email=body.email,
        mobile_number=body.mobile_number,
        password_hash=pw_hash,
        role="admin",
        pseudonym=pseudonym,
        preferred_language=body.preferred_language,
        is_active=True,
        email_verified=True,
        token_version=0,
    )
    db.add(user)
    db.flush()

    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=user.user_id,
        action="ADMIN_BOOTSTRAPPED",
        reasoning="Initial system administrator initialized via /api/auth/bootstrap-admin.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )
    db.refresh(user)

    return {
        "access_token": _issue_user_token(user),
        "token_type": "bearer",
        "user": _serialize_user(user),
    }
