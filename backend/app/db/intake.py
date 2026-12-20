"""Append-only publications and message evidence. Issue updates use optimistic locking."""

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, utc_now


class Publication(Base):
    __tablename__ = "intake_publications"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(64), index=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(64))
    created: Mapped[datetime] = mapped_column(default=utc_now)


class Message(Base):
    __tablename__ = "intake_messages"
    __table_args__ = (
        UniqueConstraint("owner", "request_key"),
        Index("ix_intake_thread", "conversation", "created"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("users.user_id"), index=True)
    conversation: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(128))
    original: Mapped[str] = mapped_column(Text)
    reply_to: Mapped[str | None] = mapped_column(String(36))
    input_type: Mapped[str] = mapped_column(String(16))
    created: Mapped[datetime] = mapped_column(default=utc_now)


@event.listens_for(Message, "before_update")
def immutable(*args):
    raise ValueError("Original messages cannot be modified")


class Issue(Base):
    __tablename__ = "grievance_issues"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("intake_messages.id"), index=True
    )
    revision: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(40), index=True)
    protected: Mapped[bool] = mapped_column(default=False)
    details: Mapped[str] = mapped_column(Text)
    updated: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    __mapper_args__ = {"version_id_col": revision}  # noqa: RUF012


class Attempt(Base):
    __tablename__ = "classification_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("intake_messages.id"), index=True
    )
    issue_id: Mapped[str] = mapped_column(ForeignKey("grievance_issues.id"), index=True)
    version: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[str] = mapped_column(Text)
    metrics: Mapped[dict] = mapped_column(JSON)
    created: Mapped[datetime] = mapped_column(default=utc_now)


class RoutingEvent(Base):
    __tablename__ = "intake_routing_outbox"
    issue_id: Mapped[str] = mapped_column(
        ForeignKey("grievance_issues.id"), primary_key=True
    )
    department: Mapped[str] = mapped_column(String(32), index=True)
    state: Mapped[str] = mapped_column(String(32), index=True)
    created: Mapped[datetime] = mapped_column(default=utc_now)
