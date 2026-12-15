import pytest

from app.agents.intake.draft_commands import draft_command


@pytest.mark.parametrize("phrase,expected", [
    ("submit", "submit"), ("Please submit now!", "submit"),
    ("without photo and submit", "submit"), ("Submit the draft without a photo", "submit"),
    ("cancel draft", "cancel"), ("रद्द करा", "cancel"), ("सबमिट करो", "submit"),
    ("use my current location", "location"), ("detect live location", "location"),
    ("can I submit?", None), ("submit?", None), ("do not submit", None),
    ("cancel and submit", None), ("submit later", None), ("cancel the bus", None),
    ("without photo", None), ("now", None), ("yes", None),
])
def test_explicit_draft_command(phrase, expected):
    assert draft_command(phrase) == expected


def test_actions_target_only_current_open_draft():
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.api.chat import ChatMessageRequest, chat_message
    from app.db.models import Base, Draft, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(user_id="owner")
        draft = Draft(draft_id="draft", session_id="session", user_id=owner.user_id,
                      language="en", status="DRAFT", description="Road surface")
        db.add(draft)
        db.commit()
        for text, expected in [("without photo and submit", "submit"), ("cancel", "cancel"),
                               ("use my current location", "location")]:
            body = ChatMessageRequest(text=text, session_id="session", draft_id="draft")
            result = chat_message(body, owner, db)
            assert result["draft_action"] == expected
            assert result["action_draft_id"] == draft.draft_id
            assert draft.description == "Road surface"
        body.session_id = "different"
        with pytest.raises(HTTPException) as error:
            chat_message(body, owner, db)
        assert error.value.status_code == 409
        body.session_id = "session"
        draft.status = "SUBMITTED"
        with pytest.raises(HTTPException) as error:
            chat_message(body, owner, db)
        assert error.value.status_code == 409
