"""Draft location validation and persistence checks in isolated SQLite."""

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.agents.intake.agent import manual_edit_and_polish_draft
from app.agents.intake.analyzer import build_live_voice_analysis_and_reply
from app.api.chat import ManualCreateDraftRequest, ManualEditDraftRequest
from app.db.models import Base, Draft, User


@pytest.mark.parametrize("schema", [ManualCreateDraftRequest, ManualEditDraftRequest])
@pytest.mark.parametrize("coords", [
    {"latitude": 0}, {"longitude": 0}, {"latitude": -91, "longitude": 0},
    {"latitude": 0, "longitude": 181}, {"latitude": float("nan"), "longitude": 0},
])
def test_invalid_coordinate_pair(schema, coords):
    with pytest.raises(ValidationError):
        schema(description="Location validation", **coords)


def test_location_update_and_address_correction():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        draft = Draft(draft_id="test", user_id="owner", session_id="session", language="en")
        user = User(user_id=draft.user_id)
        db.add(draft)
        db.commit()
        reply = build_live_voice_analysis_and_reply(db, draft=draft)
        assert "locality and taluka" in reply["speak_text"]
        data = ManualEditDraftRequest(
            location="Main Road, Buldhana", broad_location_locality="Main Road",
            broad_location_taluka="Buldhana", latitude=0.0, longitude=0.0,
        )
        saved = manual_edit_and_polish_draft(
            db, draft=draft, user=user, updates=data.model_dump(exclude_none=True)
        )["draft"]
        assert saved["location_source"] == "gps"
        assert saved["latitude"] == saved["longitude"] == 0.0
        assert saved["payload"]["broad_location_locality"] == "Main Road"
        assert "location" not in saved["missing_details"]
        updated = manual_edit_and_polish_draft(
            db, draft=draft, user=user, updates={"location": "Market Road"}
        )["draft"]
        assert updated["latitude"] is None and updated["longitude"] is None
        assert updated["location_source"] == "manual"
        assert updated["broad_location_taluka"] != "Buldhana"
