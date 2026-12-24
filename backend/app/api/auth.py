"""Authentication, profile management, and password reset API endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.audit import log_human_audit
from app.core.database import get_db, mirror_to_mongo, mirror_to_mongo_async, sqlite_write_guard
from app.core.emailer import send_email
from app.core.rbac import STAFF_ROLES, get_current_user
from app.core.redact import mask_email
from app.core.security import (
    create_access_token,
    generate_reset_code_and_token,
    hash_password,
    normalize_email,
    normalize_mobile,
    verify_password,
)
from app.db.models import CategoryMaster, Department, PasswordResetToken, User

router = APIRouter(prefix="/api/auth", tags=["auth"])

_ALLOWED_LANGUAGES = frozenset({"en", "mr", "hi"})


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
    email: str
    password: str = Field(min_length=1)
    role: str | None = None
    role_portal: str | None = None
    department_id: str | None = None

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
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


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Register a new citizen account with strict validation and unique email/mobile checks."""
    # Hash password before opening any DB write transaction (avoids holding locks during bcrypt CPU work).
    pw_hash = hash_password(body.password)
    user_id = f"USR-{uuid.uuid4().hex[:12].upper()}"
    pseudonym = f"ANON-{uuid.uuid4().hex[:8].upper()}"

    with sqlite_write_guard(db, begin_immediate=True):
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
            role="citizen",
            pseudonym=pseudonym,
            preferred_language=body.preferred_language,
            is_active=True,
            email_verified=False,
        )
        db.add(user)
        db.flush()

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
    mirror_to_mongo_async("users", user.user_id, serialized_user)

    access_token = create_access_token(
        user_id=user.user_id,
        email=user.email,
        role=user.role,
        department_id=user.department_id,
        full_name=user.full_name,
        pseudonym=user.pseudonym,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": serialized_user,
    }


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Authenticate a citizen, department desk, or Command Centre staff user."""
    user = db.query(User).filter(User.email == body.email).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    # Detach snapshot before ~350ms bcrypt work so we never hold a stale SQLite read tx into the audit INSERT.
    pw_hash = user.password_hash
    user_snapshot = _serialize_user(user)
    user_id = user.user_id
    user_email = user.email
    user_role = user.role
    user_dept_id = user.department_id
    user_full_name = user.full_name
    user_pseudonym = user.pseudonym
    user_active = bool(user.is_active)
    audit_actor = _audit_actor_for_user(user)
    db.rollback()

    if not verify_password(body.password, pw_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")

    if body.role:
        requested = body.role.strip().lower()
        if requested == "staff":
            if user_role not in STAFF_ROLES:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff role required.")
        elif user_role != requested:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account role '{user_role}' does not match requested role '{requested}'.",
            )
    if body.role_portal:
        portal = body.role_portal.strip().lower()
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
        if portal == "department" and body.department_id and user_dept_id != body.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account belongs to department '{user_dept_id}', not '{body.department_id}'.",
            )

    with sqlite_write_guard(db, begin_immediate=True):
        log_human_audit(
            db,
            actor=audit_actor,  # type: ignore[arg-type]
            actor_id=user_id,
            action="USER_LOGIN",
            reasoning=f"Authenticated session issued for role={user_role}.",
            output_ref=f"users/{user_id}",
            commit=True,
        )

    access_token = create_access_token(
        user_id=user_id,
        email=user_email,
        role=user_role,
        department_id=user_dept_id,
        full_name=user_full_name,
        pseudonym=user_pseudonym,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_snapshot,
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
    changed: list[str] = []
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
        changed.append("full_name")
    if body.mobile_number is not None and body.mobile_number != user.mobile_number:
        conflict = (
            db.query(User)
            .filter(User.mobile_number == body.mobile_number, User.user_id != user.user_id)
            .first()
        )
        if conflict is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already in use.")
        user.mobile_number = body.mobile_number
        changed.append("mobile_number")
    if body.preferred_language is not None:
        user.preferred_language = body.preferred_language
        changed.append("preferred_language")
    if body.channels is not None:
        merged = dict(user.channels_json or {})
        merged.update(body.channels)
        user.channels_json = merged
        changed.append("channels")

    if changed:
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
        mirror_to_mongo("users", user.user_id, _serialize_user(user))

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
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")

    if body.new_email == user.email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New email matches current email.")

    conflict = db.query(User).filter(User.email == body.new_email, User.user_id != user.user_id).first()
    if conflict is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    old_email = user.email
    user.email = body.new_email
    user.email_verified = False

    if user.role == "department" and user.department_id:
        dept = db.get(Department, user.department_id)
        if dept is not None:
            dept.contact_email = body.new_email

    email_result = send_email(
        db,
        to_email=body.new_email,
        to_name=user.full_name,
        subject="Voice2Fix Email Address Updated",
        html_body=(
            f"<p>Hello {user.full_name},</p>"
            f"<p>Your Voice2Fix account email was updated from <b>{mask_email(old_email)}</b> "
            f"to <b>{body.new_email}</b>.</p>"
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
    db.refresh(user)
    mirror_to_mongo("users", user.user_id, _serialize_user(user))

    new_token = create_access_token(
        user_id=user.user_id,
        email=user.email,
        role=user.role,
        department_id=user.department_id,
        full_name=user.full_name,
        pseudonym=user.pseudonym,
    )
    return {
        "user": _serialize_user(user),
        "access_token": new_token,
        "token_type": "bearer",
        "email_delivery": email_result,
    }


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create 6-digit password reset code + token and dispatch via Brevo."""
    user = db.query(User).filter(User.email == body.email).first()
    masked = mask_email(body.email)
    expires_minutes = 15

    if user is None:
        return {
            "ok": True,
            "message": f"If an account exists for {masked}, a password reset code has been dispatched.",
            "email_masked": masked,
            "test_hint_masked": f"Account lookup masked for {masked}",
            "expires_in_minutes": expires_minutes,
        }

    code, token = generate_reset_code_and_token()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    reset_row = PasswordResetToken(
        token_id=f"RST-{uuid.uuid4().hex[:12].upper()}",
        user_id=user.user_id,
        email=user.email,
        code=code,
        token=token,
        expires_at=expires_at,
    )
    db.add(reset_row)
    db.flush()

    email_result = send_email(
        db,
        to_email=user.email,
        to_name=user.full_name,
        subject="Voice2Fix Password Reset Code",
        html_body=(
            f"<p>Hello {user.full_name},</p>"
            f"<p>Your Voice2Fix password reset code is <b>{code}</b> (valid for {expires_minutes} minutes).</p>"
            f"<p>Reset token: <code>{token}</code></p>"
        ),
        text_body=f"Your Voice2Fix password reset code is {code} (valid for {expires_minutes} minutes).",
        event_type="auth.password_reset",
        user_id=user.user_id,
        commit=False,
    )

    log_human_audit(
        db,
        actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
        actor_id=user.user_id,
        action="PASSWORD_RESET_REQUESTED",
        reasoning=f"Generated 6-digit reset code & token for {masked}.",
        output_ref=f"password_reset_tokens/{reset_row.token_id}",
        commit=True,
    )

    return {
        "ok": True,
        "message": f"Password reset code dispatched to {masked}.",
        "email_masked": masked,
        "test_hint_masked": f"Reset code {code[:2]}**** sent to {masked}",
        "expires_in_minutes": expires_minutes,
        "email_delivery": {
            "event_id": email_result["event_id"],
            "status": email_result["status"],
        },
    }


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Validate 6-digit code or reset token and update bcrypt password hash."""
    secret_input = (body.code_or_token or body.code or body.token or "").strip()
    if not secret_input:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Provide 'code' or 'token'.")

    user = db.query(User).filter(User.email == body.email).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email or reset credential.")

    now = datetime.now(timezone.utc)
    reset_row = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.email == body.email,
            PasswordResetToken.used_at.is_(None),
            (PasswordResetToken.code == secret_input) | (PasswordResetToken.token == secret_input),
        )
        .order_by(PasswordResetToken.created_at.desc())
        .first()
    )
    if reset_row is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset code.")

    exp = reset_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset code has expired.")

    reset_row.used_at = now
    user.password_hash = hash_password(body.new_password)

    log_human_audit(
        db,
        actor=_audit_actor_for_user(user),  # type: ignore[arg-type]
        actor_id=user.user_id,
        action="PASSWORD_RESET_COMPLETED",
        reasoning="Password updated after validating active reset code/token.",
        output_ref=f"users/{user.user_id}",
        commit=True,
    )

    return {"ok": True, "message": "Password reset successfully."}


@router.get("/setup-status")
def get_setup_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Report live DB initialization counts cleanly so UI handles zero-data state honestly."""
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
    if db.query(User).filter(User.role == "admin").count() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An administrator account already exists. Sign in or use user management.",
        )
    if db.query(User).filter(User.email == body.email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    if db.query(User).filter(User.mobile_number == body.mobile_number).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mobile number is already registered.")

    user_id = f"USR-ADMIN-{uuid.uuid4().hex[:8].upper()}"
    user = User(
        user_id=user_id,
        full_name=body.full_name,
        email=body.email,
        mobile_number=body.mobile_number,
        password_hash=hash_password(body.password),
        role="admin",
        pseudonym=f"STAFF-{uuid.uuid4().hex[:8].upper()}",
        preferred_language=body.preferred_language,
        is_active=True,
        email_verified=True,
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
    access_token = create_access_token(
        user_id=user.user_id,
        email=user.email,
        role=user.role,
        department_id=user.department_id,
        full_name=user.full_name,
        pseudonym=user.pseudonym,
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }
