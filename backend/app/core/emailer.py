"""Transactional Brevo email service with mandatory outbox and notification_ledger persistence."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import mirror_to_mongo
from app.db.models import Notification, NotificationLedger, OutboxEvent

logger = logging.getLogger(__name__)

BREVO_SMTP_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"


def send_email(
    db: Session,
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str | None = None,
    event_type: str = "transactional.email",
    ticket_id: str | None = None,
    incident_id: str | None = None,
    user_id: str | None = None,
    to_name: str | None = None,
    restricted_redacted: bool = False,
    idempotency_key: str | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Send transactional email via Brevo API and record every outbound attempt in outbox + ledger."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    event_id = f"evt_{uuid.uuid4().hex[:16]}"
    ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
    notification_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
    idem = idempotency_key or f"email-{event_type}-{to_email}-{uuid.uuid4().hex[:10]}"

    # Check idempotency if explicit key passed
    if idempotency_key:
        existing = db.query(OutboxEvent).filter(OutboxEvent.idempotency_key == idempotency_key).first()
        if existing is not None:
            return {
                "ok": existing.status in {"SENT", "SIMULATED_OFFLINE", "SIMULATED_SYNTHETIC"},
                "idempotent_replay": True,
                "event_id": existing.event_id,
                "status": existing.status,
                "http_status": existing.http_status,
                "error": existing.last_error,
            }

    payload: dict[str, Any] = {
        "sender": {
            "name": settings.brevo_sender_name,
            "email": settings.brevo_sender_email or "noreply@voice2fix.local",
        },
        "to": [{"email": to_email, **({"name": to_name} if to_name else {})}],
        "subject": subject,
        "htmlContent": html_body,
    }
    if text_body:
        payload["textContent"] = text_body

    status_val = "PENDING"
    http_status: int | None = None
    provider_id: str | None = None
    error_msg: str | None = None
    delivered_at: datetime | None = None

    if not settings.brevo_configured:
        status_val = "SIMULATED_OFFLINE"
        error_msg = "Brevo credentials not configured; recorded locally in outbox/ledger."
        delivered_at = now
    elif to_email.lower().endswith(".invalid"):
        # RFC 2606 .invalid synthetic addresses (e.g. pwd@example.invalid) should not trigger real SMTP bounces
        status_val = "SIMULATED_SYNTHETIC"
        http_status = 202
        provider_id = f"synthetic-{uuid.uuid4().hex[:10]}"
        error_msg = "Synthetic RFC2606 .invalid recipient logged locally without external delivery."
        delivered_at = now
    else:
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(
                    BREVO_SMTP_EMAIL_URL,
                    headers={
                        "api-key": settings.brevo_api_key or "",
                        "Content-Type": "application/json",
                        "accept": "application/json",
                    },
                    json=payload,
                )
            http_status = resp.status_code
            if 200 <= resp.status_code < 300:
                status_val = "SENT"
                data = resp.json() if resp.content else {}
                provider_id = str(data.get("messageId") or data.get("messageIds") or "")
                delivered_at = now
            else:
                status_val = "SIMULATED_OFFLINE"
                error_msg = f"Brevo HTTP {resp.status_code}: {resp.text[:300]}"
                logger.warning("Brevo email non-2xx for %s: %s", to_email, error_msg)
        except Exception as exc:
            status_val = "SIMULATED_OFFLINE"
            error_msg = f"Brevo network fallback: {type(exc).__name__}: {exc}"
            logger.warning("Brevo email offline fallback for %s: %s", to_email, error_msg)

    # Store sanitized summary in outbox (never storing API key)
    outbox_row = OutboxEvent(
        event_id=event_id,
        event_type=event_type,
        target_id="BREVO_SMTP",
        target_url=BREVO_SMTP_EMAIL_URL,
        channel="EMAIL",
        idempotency_key=idem,
        payload_json={
            "to": to_email,
            "subject": subject,
            "ticket_id": ticket_id,
            "incident_id": incident_id,
            "provider_id": provider_id,
            "preview": (text_body or subject)[:240],
        },
        status=status_val,
        attempts=1,
        last_error=error_msg,
        http_status=http_status,
        sent_at=delivered_at,
    )
    db.add(outbox_row)

    ledger_row = NotificationLedger(
        ledger_id=ledger_id,
        incident_id=incident_id,
        event=event_type,
        ticket_id=ticket_id,
        channel="EMAIL",
        recipient=to_email,
        status=status_val,
        attempts=1,
        provider_id=provider_id,
        error_message=error_msg,
        delivered_at=delivered_at,
    )
    db.add(ledger_row)

    if ticket_id or user_id:
        notif_row = Notification(
            notification_id=notification_id,
            ticket_id=ticket_id,
            incident_id=incident_id,
            user_id=user_id,
            channel="EMAIL",
            recipient=to_email,
            subject=subject,
            body=text_body or subject,
            language="en",
            status=status_val,
            provider_id=provider_id,
            restricted_redacted=restricted_redacted,
        )
        db.add(notif_row)

    if commit:
        db.commit()
    else:
        db.flush()

    mirror_to_mongo(
        "outbox",
        event_id,
        {
            "event_id": event_id,
            "event_type": event_type,
            "channel": "EMAIL",
            "to": to_email,
            "subject": subject,
            "status": status_val,
            "http_status": http_status,
            "provider_id": provider_id,
            "created_at": now.isoformat(),
        },
    )

    return {
        "ok": True,
        "event_id": event_id,
        "ledger_id": ledger_id,
        "status": status_val,
        "http_status": http_status,
        "provider_id": provider_id,
        "fallback": status_val != "SENT",
        "error": error_msg,
    }
