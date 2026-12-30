"""Exotel calling configuration, phone normalization, SSRF guards, and token verification."""

from __future__ import annotations

import hmac
from urllib.parse import urlparse

from app.core.config import get_settings
from app.whatsapp.config import mask_chat_id, normalize_phone_digits, phone_variants

_ALLOWED_RECORDING_HOST_SUFFIXES = (
    ".exotel.com",
    ".exotel.in",
    ".amazonaws.com",
)


def exotel_is_configured() -> bool:
    """Return True when minimum Exotel REST credentials and caller ID are set."""
    return bool(get_settings().exotel_configured)


def exotel_subdomain() -> str:
    """Return normalized Exotel API host (defaults to Mumbai/India cluster)."""
    raw = (get_settings().exotel_subdomain or "api.in.exotel.com").strip().lower()
    raw = raw.removeprefix("https://").removeprefix("http://").strip("/")
    return raw or "api.in.exotel.com"


def exotel_base_url() -> str:
    """Return Exotel v1 Account base URL."""
    sid = (get_settings().exotel_account_sid or "").strip()
    return f"https://{exotel_subdomain()}/v1/Accounts/{sid}"


def to_exotel_number(raw: str | None) -> str | None:
    """Normalize a phone number to Exotel-friendly Indian/E.164 format (`+91XXXXXXXXXX`)."""
    digits = normalize_phone_digits(raw)
    if len(digits) < 10 or len(digits) > 15:
        return None
    if digits.startswith("91") and len(digits) == 12:
        return f"+{digits}"
    return f"+{digits}"


def mask_phone(raw: str | None) -> str:
    """Return PII-safe masked representation of a phone number for logs/APIs."""
    return mask_chat_id(raw)


def verify_exotel_token(supplied: str | None) -> bool:
    """Constant-time verification against EXOTEL_WEBHOOK_TOKEN (allows open only if unset)."""
    expected = (get_settings().exotel_webhook_token or "").strip()
    if not expected:
        return True
    clean = (supplied or "").strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()
    if not clean:
        return False
    return hmac.compare_digest(clean, expected)


def validate_recording_url(url: str | None) -> bool:
    """Guard recording downloads against SSRF (HTTPS only + trusted Exotel/S3 hosts)."""
    raw = (url or "").strip()
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0"}:
        return False
    return any(host == suffix.lstrip(".") or host.endswith(suffix) for suffix in _ALLOWED_RECORDING_HOST_SUFFIXES)


__all__ = [
    "exotel_base_url",
    "exotel_is_configured",
    "exotel_subdomain",
    "mask_phone",
    "normalize_phone_digits",
    "phone_variants",
    "to_exotel_number",
    "validate_recording_url",
    "verify_exotel_token",
]
