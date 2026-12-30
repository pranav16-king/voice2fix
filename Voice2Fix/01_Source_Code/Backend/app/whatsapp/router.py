"""FastAPI routes for Green API WhatsApp webhook, honest status, and admin test send."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import Role, require_roles
from app.db.models import User
from app.whatsapp.agent import handle_whatsapp_webhook
from app.whatsapp.client import GreenApiClient
from app.whatsapp.service import whatsapp_poller_status

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])


class SendTestMessageRequest(BaseModel):
    phone: str = Field(min_length=10, max_length=24)
    message: str = Field(
        default="Namaskar! Test message from Voice2Fix WhatsApp AI Grievance Assistant.",
        min_length=1,
        max_length=1000,
    )


def _verify_webhook_secret(request: Request) -> None:
    secret = (get_settings().green_api_webhook_token or "").strip()
    if not secret:
        return
    auth = (request.headers.get("authorization") or "").strip()
    header_tok = (request.headers.get("x-webhook-token") or "").strip()
    supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else (auth or header_tok)
    if not supplied or not hmac.compare_digest(supplied, secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook token.")


@router.get("/status")
def get_whatsapp_status() -> dict[str, Any]:
    """Return honest, secret-free Green API WhatsApp integration status."""
    client = GreenApiClient()
    if not client.is_configured:
        return {
            "provider": "green_api",
            "configured": False,
            "mode": "disabled",
            "instance_state": "unconfigured",
            "webhook_url_set": False,
            "poller": whatsapp_poller_status(),
        }
    st = client.get_state_instance()
    rs = client.get_settings()
    webhook_set = bool(str(rs.get("webhookUrl") or "").strip())
    return {
        "provider": "green_api",
        "configured": True,
        "mode": "webhook" if webhook_set else "polling",
        "instance_state": st.get("state"),
        "webhook_url_set": webhook_set,
        "poller": whatsapp_poller_status(),
    }


@router.post("/webhook")
async def green_api_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive incoming Green API webhook events and run the WhatsApp AI Grievance Agent."""
    _verify_webhook_secret(request)
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON webhook payload.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expected JSON object payload.")
    return await handle_whatsapp_webhook(db, payload, send_reply=True)


@router.post("/send-test")
def send_test_whatsapp_message(
    body: SendTestMessageRequest,
    _admin: User = Depends(require_roles(Role.ADMIN)),
) -> dict[str, Any]:
    """Admin-only test send endpoint using Green API."""
    client = GreenApiClient()
    if not client.is_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Green API is not configured.")
    res = client.send_message(body.phone, body.message)
    if not res.get("ok"):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Green API send failed ({res.get('error')}).")
    return {"ok": True, "message_id": res.get("message_id")}
