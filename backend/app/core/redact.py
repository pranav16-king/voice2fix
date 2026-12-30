"""Regex-based PII redactor and safe masking utilities."""

from __future__ import annotations

import re
from typing import Any

# Matches Indian & international phone formats: +91 98765-43210, 09876543210, 9876543210, etc.
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{5}[\s.-]?\d{5}(?!\d)|"
    r"(?<!\d)(?:\+91[\s.-]?)?[6-9]\d{9}(?!\d)"
)

# Matches standard email addresses
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Matches Aadhaar-like 12-digit identifiers (e.g. 1234 5678 9012 or 1234-5678-9012 or 123456789012)
# Excludes Voice2Fix ticket/incident/draft IDs like GRV-20261205-0001
_AADHAAR_RE = re.compile(
    r"(?<!GRV-)(?<!DRF-)(?<!INC-)(?<!WO-)(?<!\d)(?:\d{4}([\s-])\d{4}\1\d{4}|\d{12})(?!\d)"
)

# Matches PAN-like identifiers (5 letters + 4 digits + 1 letter)
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")


# API keys, tokens, connection strings and "password: x" pairs must never reach logs or prompts
_SECRET_RE = re.compile(
    r"\b(?:gsk_|sk-or-|sk-|AIza|xkeysib-)[A-Za-z0-9_\-]{16,}"
    r"|\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"
    r"|\bBearer\s+[A-Za-z0-9._\-]{16,}"
    r"|\b(?:mongodb(?:\+srv)?|rediss?|postgres(?:ql)?)://[^\s\"']+"
    r"|\b(?:password|passwd|api[_ -]?key|secret|access[_ -]?token|otp)\s*(?:is\s+|[:=]\s*)[^\s,;.]{4,}",
    re.IGNORECASE,
)


def redact_text(text: str | None) -> tuple[str, int]:
    """Scrub phones, emails, Aadhaar-like numbers, and PAN identifiers from text.

    Returns (scrubbed_text, replacement_count).
    """
    if not text:
        return "", 0

    total = 0
    result = text

    result, n_secret = _SECRET_RE.subn("[REDACTED_SECRET]", result)
    total += n_secret

    # Scrub Aadhaar before phone so 12-digit blocks don't partially match phone regex
    result, n_aadhaar = _AADHAAR_RE.subn("[REDACTED_AADHAAR]", result)
    total += n_aadhaar

    result, n_email = _EMAIL_RE.subn("[REDACTED_EMAIL]", result)
    total += n_email

    result, n_phone = _PHONE_RE.subn("[REDACTED_PHONE]", result)
    total += n_phone

    result, n_pan = _PAN_RE.subn("[REDACTED_PAN]", result)
    total += n_pan

    return result, total


def redact_dict(data: Any) -> Any:
    """Recursively redact PII strings inside dicts/lists without mutating caller data."""
    if isinstance(data, str):
        scrubbed, _ = redact_text(data)
        return scrubbed
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    if isinstance(data, tuple):
        return tuple(redact_dict(item) for item in data)
    if isinstance(data, dict):
        return {
            key: (
                "[REDACTED_SECRET]"
                if any(s in str(key).lower() for s in ("password", "secret", "api_key", "token"))
                else (
                    val
                    if isinstance(val, str) and re.fullmatch(r"sha256:[0-9a-f]{32,128}", val)
                    else redact_dict(val)
                )
            )
            for key, val in data.items()
        }
    return data


def mask_email(email: str | None) -> str:
    """Return a masked email string safe for UI hints and logs (e.g., p***a@example.com)."""
    if not email or "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = f"{local[0]}{'*' * min(len(local) - 2, 4)}{local[-1]}"
    return f"{masked_local}@{domain}"


def mask_phone(phone: str | None) -> str:
    """Return a masked mobile number showing only last 4 digits."""
    if not phone:
        return "***"
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "*" * len(digits)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
