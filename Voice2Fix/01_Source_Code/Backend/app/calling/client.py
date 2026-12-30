"""Exotel v1 REST HTTP client for outbound calls, call lookups, and recording downloads.

Never logs EXOTEL_API_KEY, EXOTEL_API_TOKEN, EXOTEL_ACCOUNT_SID, or raw phone numbers.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import httpx

from app.calling.config import (
    exotel_base_url,
    exotel_is_configured,
    mask_phone,
    to_exotel_number,
    validate_recording_url,
)
from app.core.config import get_settings

logger = logging.getLogger("voice2fix.calling.client")

_MAX_RECORDING_BYTES = 15 * 1024 * 1024

_shared_lock = threading.Lock()
_shared_client: httpx.Client | None = None


def _get_http_client() -> httpx.Client:
    """Reuse a persistent keep-alive HTTP pool across Exotel requests."""
    global _shared_client
    client = _shared_client
    if client is not None and not client.is_closed:
        return client
    with _shared_lock:
        if _shared_client is None or _shared_client.is_closed:
            _shared_client = httpx.Client(
                limits=httpx.Limits(max_connections=12, max_keepalive_connections=6, keepalive_expiry=60.0),
                timeout=httpx.Timeout(connect=5.0, read=25.0, write=10.0, pool=5.0),
                follow_redirects=True,
            )
        return _shared_client


class ExotelClient:
    """Thin, defensive wrapper around Exotel v1 Calls API (HTTP Basic Auth)."""

    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._http = http_client

    @property
    def is_configured(self) -> bool:
        return exotel_is_configured()

    def _auth(self) -> tuple[str, str]:
        s = get_settings()
        return (str(s.exotel_api_key or "").strip(), str(s.exotel_api_token or "").strip())

    def _client(self) -> httpx.Client:
        return self._http if self._http is not None else _get_http_client()

    def connect_call(
        self,
        *,
        to_number: str,
        flow_url: str | None = None,
        status_callback: str | None = None,
        custom_field: str | None = None,
        record: bool | None = None,
        time_limit_s: int = 300,
    ) -> dict[str, Any]:
        """Connect a citizen phone number to the configured Exotel Voicebot/Passthru flow."""
        if not self.is_configured:
            return {"ok": False, "error": "exotel_unconfigured", "call_sid": None}
        settings = get_settings()
        dest = to_exotel_number(to_number)
        if not dest:
            return {"ok": False, "error": "invalid_phone_number", "call_sid": None}

        eff_flow = (flow_url or settings.exotel_flow_url or "").strip()
        if not eff_flow and settings.exotel_app_id:
            eff_flow = (
                f"http://my.exotel.com/{str(settings.exotel_account_sid or '').strip()}"
                f"/exoml/start_voice/{str(settings.exotel_app_id).strip()}"
            )
        if not eff_flow:
            return {"ok": False, "error": "missing_exotel_flow_url", "call_sid": None}

        payload: dict[str, str] = {
            "From": dest,
            "CallerId": str(settings.exotel_caller_id or "").strip(),
            "Url": eff_flow,
            "CallType": "trans",
            "TimeLimit": str(max(30, min(1800, int(time_limit_s)))),
            "Record": "true" if (settings.exotel_recording_enabled if record is None else record) else "false",
        }
        if status_callback:
            payload["StatusCallback"] = status_callback.strip()
        if custom_field:
            payload["CustomField"] = str(custom_field)[:250]

        url = f"{exotel_base_url()}/Calls/connect.json"
        try:
            resp = self._client().post(url, auth=self._auth(), data=payload)
            if resp.status_code >= 400:
                logger.warning(
                    "Exotel connect_call failed (to=%s, status=%s)",
                    mask_phone(dest),
                    resp.status_code,
                )
                return {"ok": False, "error": f"http_{resp.status_code}", "call_sid": None}
            data = resp.json() if resp.content else {}
            call_obj = data.get("Call") if isinstance(data, dict) else {}
            call_sid = str((call_obj or {}).get("Sid") or "").strip() or None
            status_val = str((call_obj or {}).get("Status") or "queued").strip()
            return {"ok": True, "call_sid": call_sid, "status": status_val, "error": None}
        except Exception as exc:
            logger.warning("Exotel connect_call error (to=%s, err=%s)", mask_phone(dest), type(exc).__name__)
            return {"ok": False, "error": type(exc).__name__, "call_sid": None}

    def get_account(self) -> dict[str, Any]:
        """Verify Exotel credentials and return secret-free account status."""
        if not self.is_configured:
            return {"ok": False, "error": "exotel_unconfigured"}
        url = f"{exotel_base_url()}.json"
        try:
            resp = self._client().get(url, auth=self._auth())
            if resp.status_code >= 400:
                return {"ok": False, "error": f"http_{resp.status_code}"}
            data = resp.json() if resp.content else {}
            acc = (data.get("Account") if isinstance(data, dict) else None) or {}
            return {
                "ok": True,
                "status": acc.get("Status"),
                "type": acc.get("Type"),
                "error": None,
            }
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    def list_incoming_numbers(self) -> dict[str, Any]:
        """List ExoPhone numbers attached to this Exotel account."""
        if not self.is_configured:
            return {"ok": False, "numbers": [], "error": "exotel_unconfigured"}
        url = f"{exotel_base_url()}/IncomingPhoneNumbers.json"
        try:
            resp = self._client().get(url, auth=self._auth())
            if resp.status_code >= 400:
                return {"ok": False, "numbers": [], "error": f"http_{resp.status_code}"}
            data = resp.json() if resp.content else {}
            raw = data.get("IncomingPhoneNumber") if isinstance(data, dict) else None
            items = [raw] if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            return {
                "ok": True,
                "numbers": [
                    {
                        "phone_masked": mask_phone(str(n.get("PhoneNumber") or "")),
                        "friendly_name": n.get("FriendlyName"),
                        "phone_number": str(n.get("PhoneNumber") or ""),
                    }
                    for n in items
                    if isinstance(n, dict)
                ],
                "error": None,
            }
        except Exception as exc:
            return {"ok": False, "numbers": [], "error": type(exc).__name__}

    def get_call(self, call_sid: str) -> dict[str, Any]:
        """Fetch live metadata for one Exotel call SID."""
        clean_sid = (call_sid or "").strip()
        if not self.is_configured or not clean_sid:
            return {"ok": False, "error": "exotel_unconfigured" if not self.is_configured else "missing_call_sid"}
        url = f"{exotel_base_url()}/Calls/{clean_sid}.json"
        try:
            resp = self._client().get(url, auth=self._auth())
            if resp.status_code >= 400:
                return {"ok": False, "error": f"http_{resp.status_code}"}
            data = resp.json() if resp.content else {}
            return {"ok": True, "call": data.get("Call") if isinstance(data, dict) else data}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    def download_recording(self, recording_url: str, *, max_bytes: int = _MAX_RECORDING_BYTES) -> tuple[bytes, str]:
        """Download an Exotel call recording safely (SSRF-guarded, size-capped)."""
        if not validate_recording_url(recording_url):
            raise ValueError("Unsupported or untrusted Exotel recording URL.")
        cap = max(1024, min(_MAX_RECORDING_BYTES, int(max_bytes)))
        chunks: list[bytes] = []
        total = 0
        auth = self._auth() if self.is_configured else None
        with self._client().stream("GET", recording_url.strip(), auth=auth) as resp:
            if resp.status_code >= 400:
                raise RuntimeError(f"Recording download failed (http_{resp.status_code}).")
            ct = str(resp.headers.get("content-type") or "audio/mpeg").split(";", 1)[0].strip().lower()
            for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                total += len(chunk)
                if total > cap:
                    raise ValueError("Recording exceeds maximum allowed audio size.")
                chunks.append(chunk)
        return b"".join(chunks), ct
