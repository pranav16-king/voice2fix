"""Green API HTTP client for sending/receiving WhatsApp messages and downloading media.

Never logs GREEN_API_TOKEN, GREEN_API_INSTANCE_ID, or raw citizen phone numbers/speech.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import httpx

from app.core.config import get_settings
from app.whatsapp.config import mask_chat_id, to_chat_id

logger = logging.getLogger("voice2fix.whatsapp.client")

_MAX_MESSAGE_LEN = 3900
_MAX_MEDIA_BYTES = 15 * 1024 * 1024

_shared_http_lock = threading.Lock()
_shared_http_client: httpx.Client | None = None


def _get_http_client() -> httpx.Client:
    """Reuse a persistent keep-alive HTTP connection pool across Green API calls."""
    global _shared_http_client
    client = _shared_http_client
    if client is not None and not client.is_closed:
        return client
    with _shared_http_lock:
        if _shared_http_client is None or _shared_http_client.is_closed:
            _shared_http_client = httpx.Client(
                limits=httpx.Limits(
                    max_connections=16,
                    max_keepalive_connections=8,
                    keepalive_expiry=60.0,
                ),
                timeout=httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0),
                follow_redirects=True,
            )
        return _shared_http_client


def _chunk_text(text: str, max_len: int = _MAX_MESSAGE_LEN) -> list[str]:
    clean = (text or "").strip()
    if not clean:
        return []
    if len(clean) <= max_len:
        return [clean]
    chunks: list[str] = []
    remaining = clean
    while len(remaining) > max_len:
        split_at = remaining.rfind("\n", 0, max_len)
        if split_at < max_len // 3:
            split_at = remaining.rfind(" ", 0, max_len)
        if split_at < max_len // 3:
            split_at = max_len
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


class GreenApiClient:
    """Thin, defensive Green API REST wrapper."""

    def __init__(
        self,
        *,
        api_url: str | None = None,
        instance_id: str | None = None,
        token: str | None = None,
        timeout_s: float = 20.0,
    ) -> None:
        settings = get_settings()
        self._base_url = str(api_url if api_url is not None else (settings.green_api_url or "")).strip().rstrip("/")
        self._instance_id = str(
            instance_id if instance_id is not None else (settings.green_api_instance_id or "")
        ).strip()
        self._token = str(token if token is not None else (settings.green_api_token or "")).strip()
        self._timeout_s = float(timeout_s)

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._instance_id and self._token)

    def _endpoint(self, method: str) -> str:
        if not self.is_configured:
            raise RuntimeError("Green API credentials are not configured.")
        return f"{self._base_url}/waInstance{self._instance_id}/{method}/{self._token}"

    def get_state_instance(self) -> dict[str, Any]:
        if not self.is_configured:
            return {"configured": False, "state": "unconfigured"}
        try:
            resp = _get_http_client().get(self._endpoint("getStateInstance"), timeout=10.0)
            if resp.status_code == 200:
                data = resp.json()
                return {"configured": True, "state": data.get("stateInstance") or "unknown"}
            return {"configured": True, "state": f"http_{resp.status_code}"}
        except Exception as exc:
            logger.warning("Green API getStateInstance failed (%s)", type(exc).__name__)
            return {"configured": True, "state": "unreachable"}

    def get_settings(self) -> dict[str, Any]:
        if not self.is_configured:
            return {}
        try:
            resp = _get_http_client().get(self._endpoint("getSettings"), timeout=10.0)
            if resp.status_code == 200:
                raw = resp.json()
                return {
                    "webhookUrl": raw.get("webhookUrl") or "",
                    "incomingWebhook": raw.get("incomingWebhook") or "no",
                    "wid": raw.get("wid") or "",
                    "delaySendMessagesMilliseconds": raw.get("delaySendMessagesMilliseconds"),
                }
        except Exception as exc:
            logger.warning("Green API getSettings failed (%s)", type(exc).__name__)
        return {}

    def set_webhook_settings(
        self,
        *,
        webhook_url: str,
        webhook_token: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "webhookUrl": webhook_url.strip(),
            "incomingWebhook": "yes" if webhook_url.strip() else "no",
            "outgoingWebhook": "no",
            "outgoingMessageWebhook": "no",
            "outgoingAPIMessageWebhook": "no",
            "stateWebhook": "no",
        }
        if webhook_token:
            payload["webhookUrlToken"] = webhook_token.strip()
        resp = _get_http_client().post(self._endpoint("setSettings"), json=payload, timeout=15.0)
        resp.raise_for_status()
        return resp.json()

    def send_message(
        self,
        chat_id_or_phone: str,
        message: str,
        *,
        quoted_message_id: str | None = None,
    ) -> dict[str, Any]:
        chat_id = to_chat_id(chat_id_or_phone)
        if not chat_id:
            return {"ok": False, "error": "invalid_recipient"}
        if not self.is_configured:
            return {"ok": False, "error": "green_api_not_configured"}

        chunks = _chunk_text(message)
        if not chunks:
            return {"ok": False, "error": "empty_message"}

        message_ids: list[str] = []
        try:
            client = _get_http_client()
            for idx, chunk in enumerate(chunks):
                payload: dict[str, Any] = {"chatId": chat_id, "message": chunk}
                if idx == 0 and quoted_message_id:
                    payload["quotedMessageId"] = quoted_message_id
                resp = client.post(self._endpoint("sendMessage"), json=payload, timeout=self._timeout_s)
                if resp.status_code != 200:
                    logger.warning(
                        "Green API sendMessage failed (to=%s, status=%s)",
                        mask_chat_id(chat_id),
                        resp.status_code,
                    )
                    return {"ok": False, "error": f"http_{resp.status_code}", "status_code": resp.status_code}
                data = resp.json()
                mid = str(data.get("idMessage") or "")
                if mid:
                    message_ids.append(mid)
            return {"ok": True, "message_id": message_ids[0] if message_ids else "", "message_ids": message_ids}
        except Exception as exc:
            logger.warning("Green API sendMessage error (to=%s, err=%s)", mask_chat_id(chat_id), type(exc).__name__)
            return {"ok": False, "error": type(exc).__name__}

    def receive_notification(self, *, receive_timeout_s: int = 15) -> dict[str, Any] | None:
        if not self.is_configured:
            return None
        tmo = max(5, min(45, int(receive_timeout_s)))
        url = f"{self._endpoint('receiveNotification')}?receiveTimeout={tmo}"
        resp = _get_http_client().get(url, timeout=float(tmo + 10))
        if resp.status_code != 200:
            return None
        text = resp.text.strip()
        if not text or text == "null":
            return None
        data = resp.json()
        return data if isinstance(data, dict) else None

    def delete_notification(self, receipt_id: int) -> bool:
        if not self.is_configured:
            return False
        url = f"{self._endpoint('deleteNotification')}/{int(receipt_id)}"
        try:
            resp = _get_http_client().delete(url, timeout=10.0)
            return resp.status_code == 200
        except Exception as exc:
            logger.warning("Green API deleteNotification failed (%s)", type(exc).__name__)
            return False

    def download_file(self, download_url: str, *, max_bytes: int = _MAX_MEDIA_BYTES) -> tuple[bytes, str]:
        """Download incoming WhatsApp voice/image media safely with bounded streaming read."""
        clean_url = (download_url or "").strip()
        if not clean_url.startswith("https://"):
            raise ValueError("Refusing non-HTTPS media download URL.")
        buf = bytearray()
        content_type = "application/octet-stream"
        with _get_http_client().stream("GET", clean_url, timeout=25.0) as resp:
            resp.raise_for_status()
            content_type = str(resp.headers.get("content-type") or content_type).split(";", 1)[0].strip().lower()
            for chunk in resp.iter_bytes(chunk_size=65536):
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise ValueError("Media file exceeds allowed size limit.")
        return bytes(buf), content_type
