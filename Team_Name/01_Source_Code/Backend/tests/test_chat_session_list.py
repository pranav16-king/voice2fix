from datetime import datetime, timedelta, timezone

from app.api.chat import list_chat_sessions
from app.core.database import get_session_factory
from app.db.models import ChatSession, ChatSessionMessage, Draft, User


def test_session_list_scopes_counts_and_backfills_most_recent_legacy_draft_once():
    now = datetime.now(timezone.utc)
    user = User(user_id="owner")
    with get_session_factory()() as db:
        db.add(ChatSession(session_id="empty", user_id=user.user_id, updated_at=now))
        db.add(ChatSession(session_id="private", user_id="other"))
        db.add(Draft(draft_id="old", session_id="legacy", user_id=user.user_id,
                     description="older title", updated_at=now - timedelta(days=2)))
        db.add(Draft(draft_id="new", session_id="legacy", user_id=user.user_id,
                     description="latest title", updated_at=now - timedelta(days=1)))
        for idx, sid in enumerate(["legacy", "private", "legacy"]):
            db.add(ChatSessionMessage(message_id=str(idx), session_id=sid, content="message"))
        db.commit()
    for _ in range(2):
        with get_session_factory()() as db:
            rows = list_chat_sessions(user=user, db=db)["sessions"]
        assert [row["session_id"] for row in rows] == ["empty", "legacy"]
        assert [row["message_count"] for row in rows] == [0, 2]
        assert rows[1]["title"] == "latest title"
