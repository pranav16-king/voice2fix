"""MongoDB Atlas intake publication, evidence, issue, attempt, and routing models."""

from __future__ import annotations

from app.core.mongo_orm import MongoDocument, field, utc_now


class Publication(MongoDocument):
    __collection__ = "intake_publications"
    __pk__ = "id"
    __auto_int_pk__ = True

    id = field("int", primary_key=True, autoincrement=True, nullable=False)
    version = field("str", default="", nullable=False)
    snapshot = field("json", default_factory=dict, nullable=False)
    actor = field("str", default="", nullable=False)
    created = field("datetime", default_factory=utc_now, nullable=False)


class Message(MongoDocument):
    __collection__ = "intake_messages"
    __pk__ = "id"
    __immutable__ = True
    __unique_fields__ = (("id",), ("owner", "request_key"))

    id = field("str", primary_key=True, nullable=False)
    owner = field("str", default="", nullable=False)
    conversation = field("str", default="", nullable=False)
    request_key = field("str", default="", nullable=False)
    original = field("str", default="", nullable=False)
    reply_to = field("str", default=None)
    input_type = field("str", default="text", nullable=False)
    created = field("datetime", default_factory=utc_now, nullable=False)


class Issue(MongoDocument):
    __collection__ = "grievance_issues"
    __pk__ = "id"
    __version_col__ = "revision"
    __unique_fields__ = (("id",),)

    id = field("str", primary_key=True, nullable=False)
    message_id = field("str", default="", nullable=False)
    revision = field("int", default=1, nullable=False)
    status = field("str", default="", nullable=False)
    protected = field("bool", default=False, nullable=False)
    details = field("str", default="{}", nullable=False)
    updated = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class Attempt(MongoDocument):
    __collection__ = "classification_attempts"
    __pk__ = "id"
    __auto_int_pk__ = True

    id = field("int", primary_key=True, autoincrement=True, nullable=False)
    message_id = field("str", default="", nullable=False)
    issue_id = field("str", default="", nullable=False)
    version = field("str", default="", nullable=False)
    actor = field("str", default="", nullable=False)
    status = field("str", default="", nullable=False)
    evidence = field("str", default="", nullable=False)
    metrics = field("json", default_factory=dict, nullable=False)
    created = field("datetime", default_factory=utc_now, nullable=False)


class RoutingEvent(MongoDocument):
    __collection__ = "intake_routing_outbox"
    __pk__ = "issue_id"
    __unique_fields__ = (("issue_id",),)

    issue_id = field("str", primary_key=True, nullable=False)
    department = field("str", default="", nullable=False)
    state = field("str", default="", nullable=False)
    created = field("datetime", default_factory=utc_now, nullable=False)
