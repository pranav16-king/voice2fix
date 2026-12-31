"""Security utilities: bcrypt password hashing, PyJWT bearer tokens, and agent service tokens."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings

_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_KNOWN_AGENTS = frozenset({"intake", "rag", "duplicate", "policy", "predictive", "action"})


def _prepare_bcrypt_secret(password: str) -> bytes:
    """Encode password safely within bcrypt's 72-byte limit.

    Passwords <= 72 UTF-8 bytes are passed directly; longer passphrases are SHA-256 pre-hashed.
    """
    raw = password.encode("utf-8")
    if len(raw) <= 72:
        return raw
    return hashlib.sha256(raw).hexdigest().encode("ascii")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    secret = _prepare_bcrypt_secret(password)
    hashed = bcrypt.hashpw(secret, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        secret = _prepare_bcrypt_secret(plain_password)
        return bcrypt.checkpw(secret, password_hash.encode("utf-8"))
    except Exception:
        return False


def normalize_email(email: str) -> str:
    """Validate basic email syntax (including .invalid synthetic domains) and lowercase."""
    cleaned = (email or "").strip().lower()
    if not _EMAIL_PATTERN.fullmatch(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def normalize_mobile(mobile_number: str) -> str:
    """Validate and normalize mobile number to 10-15 digits (preserving optional leading +)."""
    raw = (mobile_number or "").strip()
    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if not (10 <= len(digits) <= 15):
        raise ValueError("Mobile number must contain between 10 and 15 digits.")
    return f"+{digits}" if has_plus else digits


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    department_id: str | None = None,
    full_name: str | None = None,
    pseudonym: str | None = None,
    token_version: int = 0,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed HS256 JWT bearer token for a human or department user."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    ttl = expires_minutes if expires_minutes is not None else settings.jwt_expire_minutes
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": role,
        "department_id": department_id,
        "full_name": full_name,
        "pseudonym": pseudonym,
        "tv": int(token_version or 0),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_service_token(agent_name: str, *, expires_minutes: int = 60 * 24 * 30) -> str:
    """Create a signed service token for an internal Voice2Fix agent (agent:intake, etc.)."""
    normalized = agent_name.replace("agent:", "").strip().lower()
    if normalized not in _KNOWN_AGENTS:
        raise ValueError(f"Unknown agent name: {agent_name}")
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": f"agent:{normalized}",
        "agent": normalized,
        "role": "ai_agent",
        "type": "service",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and verify a PyJWT access or service token."""
    settings = get_settings()
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["exp", "sub", "type"]},
    )


def verify_service_token(token: str) -> dict[str, Any] | None:
    """Verify either a configured static agent token or a signed JWT service token."""
    if not token:
        return None
    settings = get_settings()
    token_bytes = token.encode("utf-8")
    for agent_name, static_val in settings.agent_static_tokens().items():
        if secrets.compare_digest(token_bytes, static_val.encode("utf-8")):
            return {
                "sub": f"agent:{agent_name}",
                "agent": agent_name,
                "role": "ai_agent",
                "type": "service",
            }
    try:
        claims = decode_token(token)
        if claims.get("type") == "service" and claims.get("agent") in _KNOWN_AGENTS:
            return claims
    except jwt.PyJWTError:
        return None
    return None


def generate_reset_code_and_token() -> tuple[str, str]:
    """Generate a 6-digit numeric OTP code and a URL-safe reset token."""
    code = f"{secrets.randbelow(900000) + 100000}"
    token = secrets.token_urlsafe(32)
    return code, token


def hash_reset_credential(purpose: str, value: str) -> str:
    """Compute a keyed HMAC-SHA256 hex digest for password reset credentials."""
    settings = get_settings()
    normalized = (value or "").strip()
    message = f"{purpose.strip().lower()}:{normalized}".encode("utf-8")
    return hmac.new(settings.jwt_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
