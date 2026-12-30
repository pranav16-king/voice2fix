"""FastAPI routes for Exotel calling agent webhooks, recordings, Voicebot WS, and outbound calls."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, status
from pydantic import BaseModel, Field

from app.calling.agent import handle_exotel_recording, handle_exotel_webhook
from app.calling.config import exotel_is_configured, verify_exotel_token
from app.calling.service import exotel_status, list_recent_calls, place_outbound_call
from app.calling.stream import handle_exotel_stream
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import Role, require_roles
from app.db.models import User

router = APIRouter(prefix="/api/calling", tags=["calling"])


class OutboundCallRequest(BaseModel):
    phone: str = Field(min_length=10, max_length=24)
    ticket_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="status_update", max_length=80)
    flow_url: str | None = Field(default=None, max_length=400)


class RecordingCallbackRequest(BaseModel):
    call_sid: str = Field(min_length=1, max_length=128)
    caller_phone: str = Field(min_length=10, max_length=24)
    recording_url: str = Field(min_length=8, max_length=1000)
    language_hint: str | None = Field(default=None, max_length=12)


def _check_exotel_auth(request: Request) -> None:
    supplied = (
        request.headers.get("authorization")
        or request.headers.get("x-webhook-token")
        or request.query_params.get("token")
    )
    if not verify_exotel_token(supplied):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Exotel webhook token.")


async def _collect_params(request: Request) -> dict[str, Any]:
    params: dict[str, Any] = dict(request.query_params)
    if request.method == "POST":
        ct = str(request.headers.get("content-type") or "").lower()
        if "application/json" in ct:
            try:
                body = await request.json()
                if isinstance(body, dict):
                    params.update(body)
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload.") from exc
        else:
            try:
                form = await request.form()
                for k, v in form.items():
                    params[k] = str(v)
            except Exception:
                pass
    return params


@router.get("/status")
def get_calling_status(
    verify: bool = Query(default=False),
) -> dict[str, Any]:
    """Return honest, secret-free Exotel calling integration readiness."""
    return exotel_status(verify_live=verify)


@router.get("/calls")
def get_recent_calls(
    limit: int = Query(default=25, ge=1, le=100),
    _admin: User = Depends(require_roles(Role.ADMIN)),
) -> dict[str, Any]:
    """Admin-only list of recent masked Exotel call sessions."""
    return {"calls": list_recent_calls(limit=limit)}


@router.get("/exotel/webhook")
@router.post("/exotel/webhook")
async def exotel_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive Exotel Passthru / StatusCallback requests (GET query, POST form, or JSON)."""
    _check_exotel_auth(request)
    params = await _collect_params(request)
    return await handle_exotel_webhook(db, params)


@router.post("/exotel/recording")
async def exotel_recording_callback(
    request: Request,
    body: RecordingCallbackRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Transcribe an Exotel call recording and route it through the shared grievance agent."""
    _check_exotel_auth(request)
    return await handle_exotel_recording(
        db,
        call_sid=body.call_sid.strip(),
        caller_phone=body.caller_phone.strip(),
        recording_url=body.recording_url.strip(),
        language_hint=body.language_hint,
    )


@router.post("/outbound")
def trigger_outbound_call(
    body: OutboundCallRequest,
    admin: User = Depends(require_roles(Role.ADMIN)),
) -> dict[str, Any]:
    """Admin-only outbound Exotel call trigger (returns 503 when Exotel is not configured)."""
    if not exotel_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Exotel calling is not configured yet. Add EXOTEL_* credentials to backend .env.",
        )
    res = place_outbound_call(
        to_phone=body.phone,
        ticket_id=body.ticket_id,
        user_id=admin.user_id,
        reason=body.reason,
        flow_url=body.flow_url,
    )
    if res.get("status") != "QUEUED":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Exotel outbound call failed ({res.get('error') or res.get('status')}).",
        )
    return {"ok": True, **res}


@router.websocket("/exotel/stream")
async def exotel_voicebot_stream(websocket: WebSocket) -> None:
    """Bidirectional Exotel Voicebot Applet (AgentStream) WebSocket endpoint."""
    await handle_exotel_stream(websocket)
