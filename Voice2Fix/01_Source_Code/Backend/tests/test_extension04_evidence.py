"""Extension 04: field verification, anti-spoofing, review, pending replies and recurring issues.

Photos are drawn by scripts/demo_images.py. Real database operations run on mongomock; the
only thing replaced is the external vision model.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core import image_forensics as forensics
from app.core.config import Settings, get_settings
from app.core.database import session_scope
from app.core.llm import LLMClient
from app.db.models import Notification, Ticket
from app.services import field_verification
from app.services import response_requests
from scripts import demo_ext04 as demo
from scripts import demo_images as art

NOW = datetime.now(timezone.utc)


def test_temporary_repair_evidence_does_not_allow_closure():
    ticket = Ticket(ticket_id="GRV-TEMP-1", reopen_count=0)
    evidence = {"evidence_id": "EVD-TEMP", "review_status": "APPROVED", "reopen_count": 0,
                "repair_type": "TEMPORARY"}
    assert "permanent repair evidence" in field_verification._why_not_approved(ticket, evidence)
    evidence["repair_type"] = "PERMANENT"
    assert field_verification._why_not_approved(ticket, evidence) is None


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2", "GEMINI_API_KEY", "BREVO_API_KEY",
                "QDRANT_URL", "CLOUDINARY_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("EVIDENCE_DEMO_ENABLED", "true")
    get_settings.cache_clear()
    from app.main import create_app

    demo.seed()
    # Taken per test, after the complaints exist: a time fixed at import predates them in a long run.
    # One value per test keeps repeat uploads byte-identical.
    monkeypatch.setitem(globals(), "SENT_AT", datetime.now(timezone.utc))
    yield demo.Api(TestClient(create_app()))
    get_settings.cache_clear()


def _print(image: Image.Image, **kw):
    return forensics.fingerprint(art.jpeg(image, **kw))


def _match(a, b) -> str:
    return forensics.compare(a, b, phash_max=6, correlation_min=0.9)["match_type"]


@pytest.mark.parametrize("change", [
    lambda i: (i, 35),                                             # recompressed
    lambda i: (i.resize((400, 300)), 90),                          # resized
    lambda i: (i.crop((120, 90, 700, 540)), 90),                   # cropped
    lambda i: (i.point(lambda v: min(255, int(v * 1.25))), 90),    # brighter
])
def test_copies_of_one_photo_are_detected(change):
    base = art.scene(7, shot=1, patch=True)
    copy, quality = change(base)
    assert _match(_print(base), _print(copy, quality=quality)) == forensics.HIGH


def test_exact_new_and_separately_taken_photos_are_told_apart():
    base = _print(art.scene(7, shot=1, patch=True))
    assert _match(base, _print(art.scene(7, shot=1, patch=True))) == forensics.EXACT
    assert _match(base, _print(art.scene(27, shot=1, patch=True))) == forensics.NONE
    # the same place photographed again is a similarity to review, not a copy
    assert _match(base, _print(art.scene(7, shot=3, pothole=True))) == forensics.POSSIBLE
    flat = _print(Image.new("RGB", (640, 480), (128, 128, 128)))
    assert _match(base, flat) == forensics.UNKNOWN


def test_poor_quality_and_broken_files():
    assert "blurred or featureless" in _print(art.soften(art.scene(7)))["quality_issues"]
    assert "very dark" in _print(art.scene(7).point(lambda v: v // 5))["quality_issues"]
    for bad in (b"", b"not an image", art.jpeg(art.scene(7))[:500]):
        with pytest.raises(forensics.ImageReadError):
            forensics.fingerprint(bad)
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, format="GIF")
    with pytest.raises(forensics.ImageReadError):
        forensics.fingerprint(gif.getvalue())


def test_exif_is_read_and_missing_exif_is_not_an_error():
    exif = _print(art.scene(7), captured=NOW, gps=demo.STAND)["exif"]
    assert abs(exif["latitude"] - demo.STAND[0]) < 1e-4 and abs(exif["longitude"] - demo.STAND[1]) < 1e-4
    assert datetime.fromisoformat(exif["captured_at"]) == NOW.replace(microsecond=0)
    assert _print(art.scene(7))["exif"]["captured_at"] is None


def _send(api, point=(19.1502, 77.3201), captured=timedelta(0), ticket="GRV-DEMO-001", who="road", completed=None,
          extra=None, expect=201, place=7):
    if captured is not None:
        captured = SENT_AT + captured
    before = art.jpeg(art.scene(place, shot=3, pothole=True), captured=captured)
    after = art.jpeg(art.scene(place, shot=1, patch=True), captured=captured)
    form = {"description": "Repair carried out", "completion_date": (completed or date.today()).isoformat()}
    if point:
        form.update(latitude=str(point[0]), longitude=str(point[1]))
    form.update(extra or {})
    status, data = api("POST", f"/api/grievances/{ticket}/evidence", who, data=form,
                       files={"before": ("b.jpg", before, "image/jpeg"), "after": ("a.jpg", after, "image/jpeg")})
    assert status == expect, data
    return data


@pytest.mark.parametrize("point,expected", [
    ((19.1500, 77.3200), "LOCATION_MATCH"),
    ((19.1518, 77.3200), "APPROXIMATE_MATCH"),
    ((19.2000, 77.4000), "LOCATION_MISMATCH"),
    (None, "GPS_NOT_AVAILABLE"),
])
def test_location_results(api, point, expected):
    case = _send(api, point=point)
    assert case["location"]["status"] == expected
    categories = {f["category"] for f in case["findings"] if f["check"].startswith("location")}
    assert ("SUSPICIOUS" in categories) == (expected == "LOCATION_MISMATCH")


def test_invalid_coordinates_are_refused(api):
    _send(api, point=(120.0, 77.0), expect=422)
    _send(api, point=None, extra={"latitude": "19.1"}, expect=422)


@pytest.mark.parametrize("captured,completed,expected", [
    (timedelta(0), None, "CONSISTENT"),
    (None, None, "MISSING"),
    (timedelta(days=-30), None, "INCONSISTENT"),   # before the complaint existed
    (timedelta(days=3), None, "INCONSISTENT"),    # future
    (timedelta(0), date.today() + timedelta(days=5), "INCONSISTENT"),
])
def test_timestamp_results(api, captured, completed, expected):
    case = _send(api, captured=captured, completed=completed)
    assert case["timestamps"]["status"] == expected
    if expected == "MISSING":
        assert not [f for f in case["findings"] if f["category"] == "SUSPICIOUS"]


def test_without_a_vision_model_nothing_visual_is_claimed(api):
    case = _send(api)
    assert case["ai"] == {"available": False, "reason": "not_configured"} and case["overall"] == "UNCERTAIN"
    assert case["review_status"] == "PENDING_REVIEW"


@pytest.mark.parametrize("answer,overall", [("yes", "MATCHED"), ("no", "SUSPICIOUS"), ("unclear", "UNCERTAIN")])
def test_vision_answers_become_explained_findings(api, monkeypatch, answer, overall):
    monkeypatch.setattr(LLMClient, "compare_images", lambda self, images, context="": {
        "model": "test", "before_matches_complaint": answer, "same_location": answer, "improvement": answer,
        "observations": "o", "limitations": "l"})
    citizen = art.jpeg(art.scene(7, shot=2, pothole=True))
    demo.complain_photo(api, "GRV-DEMO-001", citizen)
    case = _send(api)
    assert case["overall"] == overall and case["complaint_photos"]
    assert case["review_status"] == "PENDING_REVIEW"  # never approved automatically


def test_reuse_across_grievances_and_department_redaction(api):
    first = _send(api)
    second = _send(api, ticket="GRV-DEMO-002", who="power", point=None)
    assert second["overall"] == "SUSPICIOUS"
    assert all("matched_ticket_id" not in m for m in second["matches"])  # a department sees no other record
    _, full = api("GET", f"/api/evidence/{second['evidence_id']}", "officer")
    assert full["matches"][0]["matched_evidence_id"] == first["evidence_id"]
    assert full["matches"][0]["match_type"] == "EXACT_MATCH"
    assert api("GET", f"/api/evidence/{first['evidence_id']}", "power")[0] == 403


def _review(api, evidence_id, action, who="officer", remarks="Checked carefully"):
    return api("POST", f"/api/evidence/{evidence_id}/review", who, json={"action": action, "remarks": remarks})


def test_review_permissions_and_resolution_gate(api):
    eid = _send(api)["evidence_id"]
    assert _review(api, eid, "approve", who="road")[0] == 403
    assert _review(api, eid, "approve", who="citizen")[0] == 403
    assert api("GET", "/api/evidence", "citizen")[0] == 403
    assert _review(api, eid, "reject", remarks="")[0] == 422
    resolve = lambda: api("POST", "/api/grievances/GRV-DEMO-001/status", "officer", json={"status": "RESOLVED"})[0]
    assert resolve() == 403
    assert _review(api, eid, "approve")[0] == 200
    assert _review(api, eid, "reject")[0] == 409
    _send(api, expect=409)  # approved evidence cannot be replaced
    with session_scope() as db:
        assert db.get(Ticket, "GRV-DEMO-001").status == "ASSIGNED"  # approval alone closes nothing
    assert resolve() == 200


def test_work_order_resolution_is_gated_too(api):
    api.ok("POST", "/api/response-requests", "officer", 201,
           json={"ticket_id": "GRV-DEMO-001", "assignee_id": "U-ROAD", "note": "Please verify on site"})
    status, data = api("POST", "/api/grievances/GRV-DEMO-001/status", "officer", json={"status": "RESOLVED"})
    assert status == 403 and "waiting for the requested field verification" in data["detail"]


def test_tickets_without_verification_resolve_as_before(api):
    assert api("POST", "/api/grievances/GRV-DEMO-001/status", "officer", json={"status": "RESOLVED"})[0] == 200


def test_more_evidence_keeps_every_version(api):
    first = _send(api)["evidence_id"]
    assert _review(api, first, "request_more", remarks="Show the whole road section")[0] == 200
    second = _send(api, place=11)
    assert second["version"] == 2
    _, both = api("GET", "/api/grievances/GRV-DEMO-001/evidence", "officer")
    assert [s["review_status"] for s in both["submissions"]] == ["SUPERSEDED", "PENDING_REVIEW"]
    assert [h["action"] for h in both["submissions"][0]["history"]] == ["SUBMITTED", "REQUEST_MORE", "SUPERSEDED"]
    originals = list((get_settings().uploads_dir / "originals").iterdir())
    assert len(originals) == 4
    request = next(r for r in api("GET", "/api/response-requests", "road")[1]["requests"] if r["kind"] == "MORE_EVIDENCE")
    assert request["status"] == "RESPONSE_SUBMITTED"


def test_reinspection_and_escalation(api):
    eid = _send(api)["evidence_id"]
    assert _review(api, eid, "escalate")[1]["review_status"] == "ESCALATED"
    assert _review(api, eid, "approve")[0] == 403
    assert _review(api, eid, "reinspect", who="senior")[1]["review_status"] == "REINSPECTION_REQUIRED"


def test_missing_reply_overdue_reminders_escalation_and_late_answer(api):
    asked = api.ok("POST", "/api/response-requests", "officer", 201,
                   json={"ticket_id": "GRV-DEMO-001", "assignee_id": "U-ROAD", "note": "Submit field verification"})
    start = datetime.fromisoformat(asked["created_at"])

    def run(hours):
        with session_scope() as db:
            return response_requests.process_due(db, now=start + timedelta(hours=hours))

    assert run(1) == {"overdue": 0, "reminded": 0, "escalated": 0, "closed": 0}
    assert run(25) == {"overdue": 1, "reminded": 1, "escalated": 0, "closed": 0}
    assert run(25)["reminded"] == 0  # not twice within the interval
    assert run(32)["reminded"] == 1
    assert run(39)["escalated"] == 1
    assert run(100) == {"overdue": 0, "reminded": 0, "escalated": 0, "closed": 0}
    assert api("POST", f"/api/response-requests/{asked['request_id']}/respond", "power",
               json={"note": "Not my request"})[0] == 403
    done = api.ok("POST", f"/api/response-requests/{asked['request_id']}/respond", "road",
                  json={"note": "Visited the site today"})
    assert done["status"] == "RESPONSE_SUBMITTED" and done["late"] and done["escalated"]
    assert [e["event"] for e in done["history"]] == [
        "CREATED", "OVERDUE", "REMINDER", "REMINDER", "ESCALATED", "RESPONSE_SUBMITTED"]
    with session_scope() as db:
        assert db.get(Ticket, "GRV-DEMO-001").status == "ASSIGNED"
        assert db.query(Notification).filter(Notification.user_id == "U-SENIOR").count() >= 1


def test_on_time_reply_and_demo_clock_permission(api):
    asked = api.ok("POST", "/api/response-requests", "officer", 201,
                   json={"ticket_id": "GRV-DEMO-001", "assignee_id": "U-ROAD", "note": "Submit field verification"})
    api.ok("POST", f"/api/response-requests/{asked['request_id']}/acknowledge", "road")
    done = api.ok("POST", f"/api/response-requests/{asked['request_id']}/respond", "road",
                  json={"note": "On my way there"})
    assert not done["late"]
    assert api("POST", "/api/response-requests/demo/advance", "road", json={"hours": 48})[0] == 403


def _issues(api):
    return api.ok("GET", "/api/recurring-issues", "officer")["issues"]


def test_recurring_issue_linking_and_repeat_failure(api):
    demo.add_ticket("GRV-DEMO-009", "light", demo.STAND, "Streetlight out near the bus stand.")
    assert _issues(api) == []  # a different problem at the same place is not linked
    demo.add_ticket("GRV-DEMO-003", "road", (19.1505, 77.3203), "Another pothole close by.")
    (issue,) = _issues(api)
    assert issue["kind"] == "SIMILAR_REPORTS" and issue["repeat_failures"] == 0
    api.ok("POST", "/api/grievances/GRV-DEMO-001/status", "officer", json={"status": "RESOLVED"})
    demo.add_ticket("GRV-DEMO-004", "road", demo.STAND, "The pothole is back.")
    (issue,) = _issues(api)
    assert issue["kind"] == "REPEAT_FAILURE" and issue["grievance_count"] == 3 and issue["high_recurrence"]
    assert issue["repair_attempts"] == 1 and len(_issues(api)) == 1
    for ticket_id in issue["ticket_ids"]:
        assert api("GET", f"/api/grievances/{ticket_id}", "officer")[0] == 200  # nothing was merged
    path = f"/api/recurring-issues/{issue['issue_id']}"
    api.ok("POST", path, "officer", json={"action": "unlink", "ticket_id": "GRV-DEMO-003", "remarks": "Different lane"})
    assert "GRV-DEMO-003" not in _issues(api)[0]["ticket_ids"]  # stays unlinked after re-detection
    assessed = api.ok("POST", path, "officer",
                      json={"action": "assess", "cause": "REPAIR_FAILED", "remarks": "Patch broke up"})
    assert assessed["cause"] == "REPAIR_FAILED" and len(assessed["notes"]) == 2
    assert api("POST", path, "road", json={"action": "assess", "cause": "NEW_DAMAGE", "remarks": "Not ours"})[0] == 403


def test_all_four_demo_scenarios(api):
    lines: list[str] = []
    demo.walk(api, lines.append)
    text = "\n".join(lines)
    for expected in ("LOCATION_MATCH", "SUSPICIOUS", "REPEAT_FAILURE", "ESCALATED", "(late)"):
        assert expected in text


def test_citizen_before_auto_link_preserves_attribution_and_scoring(api):
    citizen_photo = art.jpeg(art.scene(7, shot=2, pothole=True), captured=SENT_AT - timedelta(days=2))
    demo.complain_photo(api, "GRV-DEMO-001", citizen_photo)
    after_photo = art.jpeg(art.scene(7, shot=1, patch=True), captured=SENT_AT)
    form = {
        "description": "Pothole patched using citizen baseline",
        "completion_date": date.today().isoformat(),
        "latitude": "19.1502",
        "longitude": "77.3201",
        "capture_session_id": "CAP-SESSION-001",
    }
    status, case = api(
        "POST",
        "/api/grievances/GRV-DEMO-001/evidence",
        "road",
        data=form,
        files={"after": ("after.jpg", after_photo, "image/jpeg")},
    )
    assert status == 201, case
    assert case["before_is_citizen_baseline"] is True
    assert case["photos"][0]["role"] == "before"
    assert case["photos"][0]["evidence_source"] == "CITIZEN_BEFORE"
    citizen_records = [m for m in case["metadata_records"] if m["evidence_type"] == "CITIZEN"]
    assert len(citizen_records) == 1
    assert citizen_records[0]["officer"]["officer_id"] is None
    assert citizen_records[0]["capture_source"] == "CITIZEN_UPLOAD"
    assert citizen_records[0]["fingerprints"]["embedding_id"] is None
    assert citizen_records[0]["provenance"]["device_attestation"] == "UNAVAILABLE"
    assert not [f for f in case["findings"] if f["check"] == "scene:complaint" and "copy of the citizen" in f["message"]]
    assert not [f for f in case["findings"] if f["category"] == "SUSPICIOUS"]
    assert case["scoring"]["auto_close_allowed"] is False
    assert case["scoring"]["human_review_required"] is True
    assert case["department_checklist"]["domain"] == "Roads & Public Works"
    assert "environmental_matching" in case
    assert case["review_status"] == "PENDING_REVIEW"


def test_missing_both_citizen_and_officer_before_photo_returns_422(api):
    after_photo = art.jpeg(art.scene(7, shot=1, patch=True), captured=SENT_AT)
    status, data = api(
        "POST",
        "/api/grievances/GRV-DEMO-001/evidence",
        "road",
        data={"description": "Repair completed", "completion_date": date.today().isoformat()},
        files={"after": ("after.jpg", after_photo, "image/jpeg")},
    )
    assert status == 422
    assert "before repair photo is required" in data["detail"].lower()


def test_idempotency_key_returns_existing_submission_without_new_version(api):
    first = _send(api, extra={"idempotency_key": "IDEM-KEY-001"})
    retry = _send(api, extra={"idempotency_key": "IDEM-KEY-001"}, place=11)
    assert retry["evidence_id"] == first["evidence_id"]
    assert retry["version"] == first["version"] == 1
    _, ticket_data = api("GET", "/api/grievances/GRV-DEMO-001/evidence", "officer")
    assert len(ticket_data["submissions"]) == 1


def test_camera_viewpoint_circular_wrap_and_missing_sensor_honesty(api):
    with_sensors = _send(
        api,
        extra={
            "before_heading_deg": "355",
            "after_heading_deg": "5",
            "before_pitch_deg": "10",
            "after_pitch_deg": "14",
            "before_roll_deg": "0",
            "after_roll_deg": "2",
        },
    )
    vp = with_sensors["camera_viewpoint"]
    assert vp["heading_diff_deg"] == 10.0
    assert vp["assessment"] == "SIMILAR_VIEWPOINT"

    without_sensors = _send(api, ticket="GRV-DEMO-002", who="power", point=None, captured=None, place=22)
    vp_missing = without_sensors["camera_viewpoint"]
    assert vp_missing["heading_diff_deg"] is None
    assert vp_missing["assessment"] == "UNAVAILABLE"


def test_evidence_policy_get_update_rbac_and_safety_lock(api):
    from app.core.security import hash_password
    from app.db.models import User

    with session_scope() as db:
        if db.get(User, "U-ADMIN") is None:
            db.add(User(
                user_id="U-ADMIN",
                full_name="Admin",
                email="admin@demo.example.com",
                normalized_email="admin@demo.example.com",
                mobile_number="9000000099",
                normalized_mobile="9000000099",
                pseudonym="P-ADMIN",
                role="admin",
                password_hash=hash_password(demo.PASSWORD),
            ))

    status, initial = api("GET", "/api/evidence/policy", "road")
    assert status == 200, initial
    assert initial["auto_close_by_ai"] is False
    assert initial["require_human_review_for_doubtful"] is True

    assert api("PUT", "/api/evidence/policy", "officer", json={"location_match_m": 150})[0] == 403
    assert api("PUT", "/api/evidence/policy", "road", json={"location_match_m": 150})[0] == 403

    updated = api.ok(
        "PUT",
        "/api/evidence/policy",
        "admin",
        json={
            "location_match_m": 150,
            "auto_close_by_ai": True,
            "require_human_review_for_doubtful": False,
        },
    )
    assert updated["location_match_m"] == 150
    assert updated["auto_close_by_ai"] is False
    assert updated["require_human_review_for_doubtful"] is True
    assert updated["policy_version"] == "V2"
    assert updated["updated_by"] == "U-ADMIN"

    # Second update bumps version and preserves earlier field verification override
    updated2 = api.ok("PUT", "/api/evidence/policy", "admin", json={"heading_similar_deg": 30})
    assert updated2["location_match_m"] == 150
    assert updated2["heading_similar_deg"] == 30.0
    assert updated2["policy_version"] == "V3"


def test_evidence_matches_endpoint_redacts_for_department(api):
    first = _send(api)
    second = _send(api, ticket="GRV-DEMO-002", who="power", point=None)

    dept_status, dept_data = api("GET", f"/api/evidence/{second['evidence_id']}/matches", "power")
    assert dept_status == 200, dept_data
    assert dept_data["evidence_id"] == second["evidence_id"]
    assert len(dept_data["matches"]) >= 1
    assert all("matched_ticket_id" not in m and "matched_evidence_id" not in m for m in dept_data["matches"])

    staff_status, staff_data = api("GET", f"/api/evidence/{second['evidence_id']}/matches", "officer")
    assert staff_status == 200, staff_data
    assert staff_data["matches"][0]["matched_ticket_id"] == "GRV-DEMO-001"
    assert staff_data["matches"][0]["matched_evidence_id"] == first["evidence_id"]

    assert api("GET", f"/api/evidence/{first['evidence_id']}/matches", "power")[0] == 403


def test_explainable_scoring_excludes_missing_exif_gps_and_ai_without_suspicion(api):
    case = _send(api, point=None, captured=None)
    scoring = case["scoring"]
    assert scoring["max_available_points"] < 100.0
    assert scoring["evidence_coverage_pct"] < 100.0
    assert scoring["auto_close_allowed"] is False
    assert scoring["human_review_required"] is True
    by_key = {c["key"]: c for c in scoring["components"]}
    for key in (
        "complaint_relevance",
        "visible_repair_improvement",
        "environmental_matching",
        "location_consistency",
        "timestamp_consistency",
    ):
        assert by_key[key]["status"] == "UNAVAILABLE"
        assert by_key[key]["earned_points"] is None
    assert scoring["assessment"] == "NEEDS_ADDITIONAL_EVIDENCE"
    assert not [f for f in case["findings"] if f["category"] == "SUSPICIOUS"]

    _, queue = api("GET", "/api/evidence", "officer")
    row = next(r for r in queue["cases"] if r["evidence_id"] == case["evidence_id"])
    assert row["normalized_score"] == scoring["normalized_score"]
    assert row["evidence_coverage_pct"] == scoring["evidence_coverage_pct"]
    assert row["assessment"] == scoring["assessment"]
    assert row["viewpoint_assessment"] == case["camera_viewpoint"]["assessment"]
    assert row["policy_version"] == scoring["policy_version"]
