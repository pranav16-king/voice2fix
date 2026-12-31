"""Unified multi-channel status notification & structured email builder for Voice2Fix."""

from __future__ import annotations

import html
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import get_settings
from app.core.emailer import post_brevo_email_http, send_email
from app.core.mongo_orm import Session
from app.core.redact import redact_text
from app.db.models import Notification, NotificationLedger, OutboxEvent, Ticket, User
from app.services.events import publish_event

_IST = timezone(timedelta(hours=5, minutes=30))

STATUS_METADATA: dict[str, dict[str, str]] = {
    "RECEIVED": {
        "title": "Grievance Registered",
        "color": "#2563EB",
        "bg": "#EFF6FF",
        "next_step": "Our system is routing your grievance to the responsible department.",
    },
    "IN_REVIEW": {
        "title": "Under Officer Review",
        "color": "#D97706",
        "bg": "#FFFBEB",
        "next_step": "An authorized officer is reviewing the details before dispatch.",
    },
    "ASSIGNED": {
        "title": "Assigned to Department",
        "color": "#2563EB",
        "bg": "#EFF6FF",
        "next_step": "The assigned department desk will schedule field inspection and action.",
    },
    "ACCEPTED": {
        "title": "Accepted by Field Team",
        "color": "#2563EB",
        "bg": "#EFF6FF",
        "next_step": "The field team has accepted your work order and will begin work shortly.",
    },
    "IN_PROGRESS": {
        "title": "Field Work In Progress",
        "color": "#0284C7",
        "bg": "#F0F9FF",
        "next_step": "Work is actively underway. You will be notified as soon as resolution is ready.",
    },
    "PENDING_CITIZEN": {
        "title": "Action Required: More Details Needed",
        "color": "#D97706",
        "bg": "#FFFBEB",
        "next_step": "Please open the Voice2Fix app and reply with the requested details. The SLA clock is paused.",
    },
    "INFO_REQUESTED": {
        "title": "Action Required: More Details Needed",
        "color": "#D97706",
        "bg": "#FFFBEB",
        "next_step": "Please open the Voice2Fix app and reply with the requested details. The SLA clock is paused.",
    },
    "RESOLVED_PENDING_CITIZEN": {
        "title": "Resolution Ready — Please Confirm",
        "color": "#16A34A",
        "bg": "#F0FDF4",
        "next_step": "Please open the Voice2Fix app to Confirm Resolution or Dispute it if the issue persists.",
    },
    "AUTO_RESOLVED_PENDING_CITIZEN": {
        "title": "Resolution Proposed — Please Confirm",
        "color": "#16A34A",
        "bg": "#F0FDF4",
        "next_step": "Please open the Voice2Fix app to Confirm or Dispute the proposed resolution.",
    },
    "RESOLVED": {
        "title": "Resolution Proposed — Please Confirm",
        "color": "#16A34A",
        "bg": "#F0FDF4",
        "next_step": "Please open the Voice2Fix app to Confirm Resolution or Dispute if more work is needed.",
    },
    "REOPENED": {
        "title": "Grievance Reopened for Review",
        "color": "#DC2626",
        "bg": "#FEF2F2",
        "next_step": "Your dispute has been logged and the case is reopened for senior officer review.",
    },
    "CITIZEN_DISPUTED": {
        "title": "Grievance Reopened for Review",
        "color": "#DC2626",
        "bg": "#FEF2F2",
        "next_step": "Your dispute has been recorded and assigned for priority re-examination.",
    },
    "CLOSED": {
        "title": "Grievance Closed",
        "color": "#475569",
        "bg": "#F8FAFC",
        "next_step": "Thank you for using Voice2Fix. You can raise a new grievance anytime if the issue recurs.",
    },
    "CLOSED_AUTO": {
        "title": "Grievance Closed",
        "color": "#475569",
        "bg": "#F8FAFC",
        "next_step": "This grievance has been closed. Contact us via the app if further assistance is needed.",
    },
    "REROUTED": {
        "title": "Transferred to Responsible Department",
        "color": "#7C3AED",
        "bg": "#F5F3FF",
        "next_step": "Your grievance has been redirected to the appropriate department for faster action.",
    },
    "TICKET_ASSIGNED": {
        "title": "Assigned to Responsible Department",
        "color": "#2563EB",
        "bg": "#EFF6FF",
        "next_step": "The assigned department officer will handle inspection and resolution.",
    },
    "ESCALATED": {
        "title": "Escalated for Priority Attention",
        "color": "#DC2626",
        "bg": "#FEF2F2",
        "next_step": "A supervisor has been alerted to expedite resolution.",
    },
}


def status_meta(key: str | None) -> dict[str, str]:
    norm = (key or "UPDATED").strip().upper()
    if norm in STATUS_METADATA:
        return STATUS_METADATA[norm]
    label = norm.replace("_", " ").title()
    return {
        "title": f"Status Update: {label}",
        "color": "#2563EB",
        "bg": "#EFF6FF",
        "next_step": "Open the Voice2Fix mobile app to view the latest timeline details.",
    }


def _fmt_ist(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(_IST).strftime("%d %b %Y, %I:%M %p IST")


def _human_status(st: str | None) -> str:
    return (st or "UPDATED").strip().replace("_", " ").title()


def build_structured_status_email(
    *,
    ticket: Ticket,
    status_to: str,
    status_from: str | None = None,
    event_type: str | None = None,
    recipient_name: str | None = None,
    message: str | None = None,
    note: str | None = None,
    restricted: bool = False,
    updated_at: datetime | None = None,
) -> tuple[str, str, str]:
    """Build a structured, escaped HTML + plain-text status email for citizens."""
    meta = status_meta(event_type or status_to)
    title = meta["title"]
    accent = meta["color"]
    badge_bg = meta["bg"]
    next_step = meta["next_step"]
    ts_str = _fmt_ist(updated_at or datetime.now(timezone.utc))
    sla_str = (
        "Paused (awaiting your response)"
        if status_to.upper() == "PENDING_CITIZEN"
        else _fmt_ist(ticket.sla_deadline)
    )
    status_line = (
        f"{_human_status(status_from)} -> {_human_status(status_to)}"
        if status_from and status_from.upper() != status_to.upper()
        else _human_status(status_to)
    )

    safe_greeting = "Hello Citizen," if restricted or not recipient_name else f"Hello {recipient_name.strip()},"
    if restricted:
        safe_message = (
            f"A confidential update is available for grievance {ticket.ticket_id}. "
            "For your safety and privacy, complaint details, location, and personal information "
            "are omitted from email and push notifications. Please sign in to the Voice2Fix app to view securely."
        )
        safe_note = ""
        subject = f"[Voice2Fix] {ticket.ticket_id} — Confidential Status Update"
    else:
        raw_msg = message or f"Your grievance {ticket.ticket_id} is now in '{_human_status(status_to)}' status."
        safe_message = redact_text(str(raw_msg).strip())[0]
        safe_note = redact_text(str(note).strip())[0] if note and str(note).strip() else ""
        subject = f"[Voice2Fix] {ticket.ticket_id} — {title}"

    rows: list[tuple[str, str]] = [
        ("Tracking ID", ticket.ticket_id),
        ("Status", status_line),
        ("Updated On", ts_str),
    ]
    if not restricted:
        rows.extend([
            ("Category", f"{ticket.category} · {ticket.subcategory}".strip(" ·")),
            ("Department", ticket.department or ticket.department_id),
            ("Location", (ticket.location or f"{ticket.broad_location_locality} {ticket.broad_location_taluka}").strip() or "Not specified"),
            ("Target SLA", sla_str),
        ])
    else:
        rows.append(("Privacy", "Identity & case details protected"))

    html_rows = "".join(
        f'<tr>'
        f'<td style="padding:10px 14px;border-bottom:1px solid #E2E8F0;color:#64748B;font-size:13px;width:36%;font-weight:500;">{html.escape(k)}</td>'
        f'<td style="padding:10px 14px;border-bottom:1px solid #E2E8F0;color:#0F172A;font-size:13px;font-weight:600;">{html.escape(v)}</td>'
        f'</tr>'
        for k, v in rows
    )

    note_block_html = ""
    if safe_note and not restricted and safe_note != safe_message:
        note_block_html = (
            f'<div style="margin:16px 0 0;padding:12px 14px;background:#F8FAFC;border-left:3px solid {accent};border-radius:6px;">'
            f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:0.04em;color:#64748B;font-weight:700;margin-bottom:4px;">Officer / System Note</div>'
            f'<div style="font-size:13px;line-height:1.5;color:#1E293B;">{html.escape(safe_note)}</div>'
            f'</div>'
        )

    html_body = f"""<!doctype html>
<html>
<body style="margin:0;padding:0;background:#F4F7FD;font-family:Inter,-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#F4F7FD;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="background:#2563EB;padding:20px 24px;">
              <div style="font-size:18px;font-weight:700;color:#FFFFFF;letter-spacing:-0.01em;">Voice2Fix</div>
              <div style="font-size:12px;color:#DBEAFE;margin-top:2px;">Civic Grievance Redressal · Official Status Update</div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;">
              <div style="display:inline-block;padding:5px 12px;border-radius:999px;background:{badge_bg};color:{accent};font-size:12px;font-weight:700;margin-bottom:14px;">
                {html.escape(title)}
              </div>
              <p style="margin:0 0 10px;font-size:15px;font-weight:600;color:#0F172A;">{html.escape(safe_greeting)}</p>
              <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#334155;">{html.escape(safe_message)}</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #E2E8F0;border-radius:10px;border-collapse:separate;overflow:hidden;">
                {html_rows}
              </table>
              {note_block_html}
              <div style="margin-top:18px;padding:12px 14px;background:#EFF6FF;border-radius:10px;font-size:13px;line-height:1.5;color:#1E3A8A;">
                <strong>Next step:</strong> {html.escape(next_step)}
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 24px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:11px;color:#64748B;line-height:1.5;">
              This is an automated status update from Voice2Fix. Open your Voice2Fix mobile app to view the full case timeline, reply, or manage notification preferences.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    text_lines = [
        f"Voice2Fix — {title}",
        "=" * 40,
        safe_greeting,
        "",
        safe_message,
        "",
    ]
    for k, v in rows:
        text_lines.append(f"{k}: {v}")
    if safe_note and not restricted and safe_note != safe_message:
        text_lines.extend(["", f"Note: {safe_note}"])
    text_lines.extend(["", f"Next step: {next_step}", "", "— Voice2Fix Civic Grievance Redressal"])
    text_body = "\n".join(text_lines)

    return subject, html_body, text_body


def _is_stub_email(email: str | None) -> bool:
    """Return True when email is absent or a synthetic WhatsApp/Calling placeholder."""
    clean = str(email or "").strip().lower()
    if not clean or "@" not in clean:
        return True
    return clean.endswith(".voice2fix.local") or clean.endswith("@whatsapp.invalid")


def dispatch_ticket_status_notifications(
    db: Session,
    *,
    ticket: Ticket,
    status_to: str,
    status_from: str | None = None,
    event_type: str | None = None,
    actor: str = "SYSTEM",
    message: str | None = None,
    note: str | None = None,
    skip_external_email: bool = False,
    skip_external_whatsapp: bool = False,
    idempotency_key: str | None = None,
    emit_sse: bool = True,
) -> dict[str, Any]:
    """Deliver in-app, mobile push (SSE + OS local notification), structured Brevo email, and WhatsApp."""
    now = datetime.now(timezone.utc)
    norm_status = (status_to or ticket.status or "UPDATED").strip().upper()
    norm_event = (event_type or f"STATUS_{norm_status}").strip().upper()
    meta = status_meta(event_type or norm_status)
    title = meta["title"]
    restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    user = db.query(User).filter(User.user_id == ticket.user_id).first()
    channels = dict((user.channels_json if user else None) or {})
    idem = idempotency_key or f"status-{ticket.ticket_id}-{norm_event}-{norm_status}"

    if restricted:
        short_body = f"You have a confidential update on {ticket.ticket_id}."
    else:
        raw_text = message or f"Your grievance {ticket.ticket_id} is now {_human_status(norm_status)} ({ticket.department or ticket.department_id})."
        short_body = redact_text(str(raw_text).strip())[0]

    # Fetch all ledger rows for this (ticket, event) in one round-trip instead of 3 separate queries.
    subject_line = f"{ticket.ticket_id} · {title}"
    event_ledgers = (
        db.query(NotificationLedger)
        .filter(
            NotificationLedger.ticket_id == ticket.ticket_id,
            NotificationLedger.event == norm_event,
        )
        .all()
    )
    ledger_channels = {row.channel for row in event_ledgers}
    has_in_app_ledger = "IN_APP" in ledger_channels
    has_push_ledger = "PUSH" in ledger_channels
    has_wa_ledger = "WHATSAPP" in ledger_channels
    existing_same_body = (
        db.query(Notification)
        .filter(
            Notification.ticket_id == ticket.ticket_id,
            Notification.channel == "IN_APP",
            Notification.subject == subject_line,
            Notification.body == short_body,
        )
        .first()
    )
    if (idempotency_key is not None and (has_in_app_ledger or has_push_ledger)) or (
        existing_same_body is not None and has_push_ledger
    ):
        return {"skipped_duplicate": True, "ticket_id": ticket.ticket_id, "event": norm_event}

    results: dict[str, Any] = {"ticket_id": ticket.ticket_id, "event": norm_event, "channels": {}}
    recipient_label = ticket.citizen_pseudonym or (user.user_id if user else "CITIZEN")

    # 1. In-App notification (always stored unless explicitly turned off)
    if channels.get("in_app", True) and existing_same_body is None:
        notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
        ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
        db.add(
            Notification(
                notification_id=notif_id,
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                user_id=ticket.user_id,
                channel="IN_APP",
                recipient=recipient_label,
                subject=subject_line,
                body=short_body,
                language=ticket.language or "en",
                status="DELIVERED",
                restricted_redacted=restricted,
            )
        )
        db.add(
            NotificationLedger(
                ledger_id=ledger_id,
                incident_id=ticket.incident_id,
                event=norm_event,
                ticket_id=ticket.ticket_id,
                channel="IN_APP",
                recipient=recipient_label,
                status="DELIVERED",
                attempts=1,
                delivered_at=now,
            )
        )
        results["channels"]["in_app"] = {"notification_id": notif_id, "status": "DELIVERED"}

    # 2. Mobile Push record + SSE real-time event (drives OS notification on mobile & live badge on web/mobile)
    if channels.get("push", True) and not (existing_same_body is not None or (idempotency_key is not None and has_push_ledger)):
        push_ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
        db.add(
            NotificationLedger(
                ledger_id=push_ledger_id,
                incident_id=ticket.incident_id,
                event=norm_event,
                ticket_id=ticket.ticket_id,
                channel="PUSH",
                recipient=recipient_label,
                status="DELIVERED",
                attempts=1,
                delivered_at=now,
            )
        )
        if emit_sse:
            publish_event(
                f"ticket.{norm_status.lower()}",
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                department_id=ticket.department_id,
                citizen_user_id=ticket.user_id,
                actor=actor,
                message=short_body,
                restricted=restricted,
                payload={
                    "title": f"{ticket.ticket_id} · {title}",
                    "status": norm_status,
                    "status_from": status_from,
                    "event_type": norm_event,
                },
            )
        results["channels"]["push"] = {"ledger_id": push_ledger_id, "status": "DELIVERED"}

    # 3 & 4. Prepare external Email (Brevo) and WhatsApp (Green API) delivery.
    # Run HTTP calls concurrently with zero DB access in worker threads so status
    # updates and submissions do not block sequentially on two remote APIs.
    settings = get_settings()
    want_email = bool(
        user
        and user.email
        and not _is_stub_email(user.email)
        and channels.get("email", True)
        and not skip_external_email
    )
    want_wa = bool(
        user
        and user.mobile_number
        and channels.get("whatsapp", True)
        and not skip_external_whatsapp
        and not has_wa_ledger
    )

    email_subject = email_html = email_text = ""
    email_idem = f"email-{idem}"
    precomputed_email: dict[str, Any] | None = None
    needs_email_http = False
    if want_email and user is not None:
        email_subject, email_html, email_text = build_structured_status_email(
            ticket=ticket,
            status_to=norm_status,
            status_from=status_from,
            event_type=norm_event,
            recipient_name=None if restricted else user.full_name,
            message=message,
            note=note,
            restricted=restricted,
            updated_at=now,
        )
        existing_email_outbox = (
            db.query(OutboxEvent).filter(OutboxEvent.idempotency_key == email_idem).first()
        )
        needs_email_http = bool(
            existing_email_outbox is None
            and settings.brevo_configured
            and not user.email.lower().endswith(".invalid")
        )

    def _run_email_http() -> dict[str, Any]:
        assert user is not None
        payload: dict[str, Any] = {
            "sender": {
                "name": settings.brevo_sender_name,
                "email": settings.brevo_sender_email or "noreply@voice2fix.local",
            },
            "to": [{"email": user.email, **({} if restricted or not user.full_name else {"name": user.full_name})}],
            "subject": email_subject,
            "htmlContent": email_html,
        }
        if email_text:
            payload["textContent"] = email_text
        return post_brevo_email_http(payload, settings.brevo_api_key or "", user.email)

    def _run_wa_http() -> dict[str, Any]:
        try:
            from app.whatsapp.service import send_whatsapp_ticket_update

            return send_whatsapp_ticket_update(
                ticket=ticket,
                user=user,
                status_to=norm_status,
                message=short_body,
                restricted=restricted,
            )
        except Exception as exc:
            return {"status": "FAILED", "error": type(exc).__name__, "message_id": None}

    wa_res: dict[str, Any] | None = None
    if needs_email_http and want_wa:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_email = pool.submit(_run_email_http)
            f_wa = pool.submit(_run_wa_http)
            precomputed_email = f_email.result()
            wa_res = f_wa.result()
    else:
        if needs_email_http:
            precomputed_email = _run_email_http()
        if want_wa:
            wa_res = _run_wa_http()

    if want_email and user is not None:
        email_res = send_email(
            db,
            to_email=user.email,
            to_name=None if restricted else user.full_name,
            subject=email_subject,
            html_body=email_html,
            text_body=email_text,
            event_type=f"ticket.{norm_event.lower()}",
            ticket_id=ticket.ticket_id,
            incident_id=ticket.incident_id,
            user_id=user.user_id,
            restricted_redacted=restricted,
            idempotency_key=email_idem,
            precomputed_delivery=precomputed_email,
            commit=False,
        )
        results["channels"]["email"] = email_res
    elif user and _is_stub_email(user.email):
        results["channels"]["email"] = {"status": "SKIPPED_NO_EMAIL", "reason": "no_registered_email"}

    if want_wa and user is not None and wa_res is not None:
        wa_status = str(wa_res.get("status") or "FAILED")
        wa_ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
        wa_notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
        wa_recipient = str(user.mobile_number).strip()
        masked_wa = wa_recipient[-4:].rjust(len(wa_recipient), "*") if len(wa_recipient) > 4 else wa_recipient
        db.add(
            NotificationLedger(
                ledger_id=wa_ledger_id,
                incident_id=ticket.incident_id,
                event=norm_event,
                ticket_id=ticket.ticket_id,
                channel="WHATSAPP",
                recipient=masked_wa,
                status=wa_status,
                attempts=1,
                provider_id=wa_res.get("message_id"),
                error_message=wa_res.get("error"),
                delivered_at=now if wa_status == "DELIVERED" else None,
            )
        )
        db.add(
            Notification(
                notification_id=wa_notif_id,
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                user_id=user.user_id,
                channel="WHATSAPP",
                recipient=masked_wa,
                subject=subject_line,
                body=short_body,
                language=ticket.language or "en",
                status=wa_status,
                provider_id=wa_res.get("message_id"),
                restricted_redacted=restricted,
            )
        )
        results["channels"]["whatsapp"] = {
            "ledger_id": wa_ledger_id,
            "notification_id": wa_notif_id,
            "status": wa_status,
            "error": wa_res.get("error"),
        }

    return results
