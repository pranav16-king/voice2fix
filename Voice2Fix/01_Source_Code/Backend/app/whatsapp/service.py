"""Outbound WhatsApp status notifications and MongoDB-leased Green API polling worker."""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.core.database import session_scope
from app.core.mongo import get_mongo_database
from app.db.models import Ticket, User
from app.repositories.mongo_repos import MongoOperationalRepository
from app.whatsapp.agent import handle_whatsapp_webhook
from app.whatsapp.client import GreenApiClient
from app.whatsapp.config import to_chat_id
from app.whatsapp.formatter import format_status_notification

logger = logging.getLogger("voice2fix.whatsapp.service")


def send_whatsapp_ticket_update(
    *,
    ticket: Ticket,
    user: User | None,
    status_to: str,
    message: str,
    restricted: bool,
) -> dict[str, Any]:
    """Deliver a real WhatsApp status update via Green API when configured and opted in."""
    settings = get_settings()
    if settings.app_env == "test":
        return {"status": "SIMULATED", "error": None, "message_id": None}
    client = GreenApiClient(timeout_s=8.0)
    if not client.is_configured:
        return {"status": "SIMULATED", "error": None, "message_id": None}
    if user is None or not user.mobile_number:
        return {"status": "SKIPPED", "error": "no_mobile_number", "message_id": None}
    chat_id = to_chat_id(user.mobile_number)
    if not chat_id:
        return {"status": "SKIPPED", "error": "invalid_mobile_number", "message_id": None}
    body = format_status_notification(
        ticket,
        status_to=status_to,
        message=message,
        restricted=restricted,
    )
    res = client.send_message(chat_id, body)
    if res.get("ok"):
        return {"status": "DELIVERED", "error": None, "message_id": res.get("message_id")}
    return {"status": "FAILED", "error": res.get("error"), "message_id": None}


class GreenApiPoller:
    """Background daemon polling Green API `receiveNotification` when no webhookUrl is set."""

    def __init__(self, *, receive_timeout_s: int = 15) -> None:
        self.receive_timeout_s = max(5, min(45, int(receive_timeout_s)))
        self.owner_id = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {
            "enabled": False,
            "running": False,
            "last_poll_at": None,
            "processed_count": 0,
            "last_error": None,
        }

    def start(self) -> None:
        client = GreenApiClient()
        settings = get_settings()
        if not client.is_configured or not settings.green_api_poll_enabled or settings.app_env == "test":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        with self._lock:
            self._state["enabled"] = True
            self._state["running"] = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="green-api-poller")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=4.0)
        with self._lock:
            self._state["running"] = False

    def status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def _run(self) -> None:
        client = GreenApiClient()
        # Check once whether a webhookUrl is already configured on Green API; skip polling if so.
        remote_settings = client.get_settings()
        if str(remote_settings.get("webhookUrl") or "").strip():
            logger.info("Green API webhookUrl is set; polling worker idling in webhook mode.")
            with self._lock:
                self._state["running"] = False
                self._state["mode"] = "webhook"
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        has_lease = False
        lease_renew_at = 0.0
        last_repo: MongoOperationalRepository | None = None
        try:
            while not self._stop.is_set():
                mongo_db = get_mongo_database()
                repo = MongoOperationalRepository(mongo_db) if mongo_db is not None else None
                last_repo = repo
                now_mono = time.monotonic()
                if repo is not None and (not has_lease or now_mono >= lease_renew_at):
                    try:
                        acquired = repo.acquire_job_lease("whatsapp_poller", self.owner_id, ttl_seconds=60)
                    except Exception as exc:
                        logger.warning("Green API poller lease check failed (%s); retrying.", type(exc).__name__)
                        with self._lock:
                            self._state["last_error"] = type(exc).__name__
                        has_lease = False
                        self._stop.wait(5.0)
                        continue
                    if not acquired:
                        has_lease = False
                        self._stop.wait(5.0)
                        continue
                    has_lease = True
                    lease_renew_at = now_mono + 20.0
                try:
                    notif = client.receive_notification(receive_timeout_s=self.receive_timeout_s)
                    with self._lock:
                        self._state["last_poll_at"] = datetime.now(timezone.utc).isoformat()
                        self._state["last_error"] = None
                    if not notif:
                        continue
                    receipt_id = notif.get("receiptId")
                    body = notif.get("body")
                    try:
                        if isinstance(body, dict):
                            with session_scope() as db:
                                res = loop.run_until_complete(handle_whatsapp_webhook(db, body, client=client, send_reply=True))
                            if res.get("handled"):
                                with self._lock:
                                    self._state["processed_count"] = int(self._state["processed_count"]) + 1
                    finally:
                        if receipt_id is not None:
                            client.delete_notification(int(receipt_id))
                except Exception as exc:
                    import re as _re
                    detail = _re.sub(
                        r"(?i)(token|api[_-]?key|password|secret|authorization)=[^&\s\"']+",
                        r"\1=[REDACTED]",
                        str(exc),
                    )[:180].replace("\n", " ")
                    logger.warning("Green API poll tick failed (%s: %s)", type(exc).__name__, detail)
                    with self._lock:
                        self._state["last_error"] = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
                    has_lease = False
                    self._stop.wait(3.0)
        finally:
            if has_lease and last_repo is not None:
                try:
                    last_repo.release_job_lease("whatsapp_poller", self.owner_id, status="IDLE", last_error=None)
                except Exception:
                    pass
            loop.close()


_poller_ref: GreenApiPoller | None = None


def start_whatsapp_poller() -> None:
    global _poller_ref
    if _poller_ref is None:
        _poller_ref = GreenApiPoller(receive_timeout_s=get_settings().green_api_poll_timeout_s)
    _poller_ref.start()


def stop_whatsapp_poller() -> None:
    global _poller_ref
    if _poller_ref is not None:
        _poller_ref.stop()
        _poller_ref = None


def whatsapp_poller_status() -> dict[str, Any]:
    if _poller_ref is not None:
        return _poller_ref.status()
    return {"enabled": False, "running": False, "last_poll_at": None, "processed_count": 0, "last_error": None}
