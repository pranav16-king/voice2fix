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
    # Bare new-grievance commands (including common typos & EN/MR/HI)
    ("File new gravaince", "new_grievance"),
    ("file new grievance", "new_grievance"),
    ("new complaint", "new_grievance"),
    ("I want to file a complaint", "new_grievance"),
    ("register new compalint", "new_grievance"),
    ("नवीन तक्रार नोंदवा", "new_grievance"),
    ("नई शिकायत दर्ज करें", "new_grievance"),
    # Real complaints & questions MUST NOT match new_grievance
    ("File new grievance about water pipeline leakage in CIDCO", None),
    ("My complaint was routed to the wrong department", None),
    ("How do I file a new grievance?", None),
    ("don't start a new grievance", None),
    ("तक्रार नोंदवा", "submit"),
])
def test_explicit_draft_command(phrase, expected):
    assert draft_command(phrase) == expected


def test_actions_target_only_current_open_draft():
    import mongomock
    from fastapi import HTTPException

    from app.api.chat import ChatMessageRequest, chat_message
    from app.core.mongo_orm import MongoSession
    from app.db.models import Draft, User

    with MongoSession(mongomock.MongoClient()["draft_cmd_test"]) as db:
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
