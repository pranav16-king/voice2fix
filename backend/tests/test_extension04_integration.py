"""Extension 04 tied into the task engine: per-task evidence, durable photos, honest AI failures."""

from __future__ import annotations

from app.core import image_forensics as forensics  # noqa: F401
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.llm import get_llm_client
from app.db.models import Ticket
from app.services import evidence_storage, field_verification as evidence, tasks
from scripts import demo_images as art
from tests.test_extension04_evidence import api  # noqa: F401  (fixture)


def test_vision_failure_is_named_not_invented(api):
    result = get_llm_client().compare_images([("before", art.jpeg(art.scene(1)))], context="pothole")
    assert result == {"failure": "not_configured"}
    assert get_llm_client().compare_images([("before", b"not an image")]) == {"failure": "unsupported_image"}


def test_a_lost_upload_is_restored_from_the_database(api):
    from app.core.media import resolve_local_media_path

    evidence_storage.put("ATT-LOST.jpg", b"photo-bytes")
    assert not (get_settings().uploads_dir / "ATT-LOST.jpg").exists()
    assert resolve_local_media_path("ATT-LOST.jpg").read_bytes() == b"photo-bytes"


def test_each_task_needs_its_own_approval(api):
    def doc(evidence_id, version, task_id, status):
        return {"_id": evidence_id, "evidence_id": evidence_id, "ticket_id": "T-MULTI", "version": version,
                "task_id": task_id, "review_status": status, "reopen_count": 0, "created_at": str(version)}

    evidence._cases().insert_many([doc("E1", 1, "TSK-A", "REJECTED"), doc("E2", 2, "TSK-B", "APPROVED")])
    ticket = Ticket(ticket_id="T-MULTI", reopen_count=0)
    # an approval for one task does not certify the grievance
    assert "TSK-A" in evidence.blocks_resolution(ticket)
    assert evidence.blocks_task(ticket, "TSK-A")
    assert evidence.blocks_task(ticket, "TSK-B") is None
    evidence._cases().insert_one(doc("E3", 3, "TSK-A", "APPROVED"))
    assert evidence.blocks_resolution(ticket) is None
