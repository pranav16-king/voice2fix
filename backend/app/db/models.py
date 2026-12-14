"""SQLAlchemy ORM models for all Voice2Fix persistence tables."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for Voice2Fix ORM models."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    mobile_number: Mapped[str | None] = mapped_column(String(24), unique=True, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="citizen")
    department_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("departments.department_id"), index=True, nullable=True
    )
    pseudonym: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    channels_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {
            "in_app": True,
            "push": True,
            "email": True,
            "whatsapp": False,
            "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
        },
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    service_scope: Mapped[str] = mapped_column(Text, nullable=False, default="")
    jurisdiction_type: Mapped[str] = mapped_column(String(64), nullable=False, default="District-wide")
    jurisdiction_mapping: Mapped[str] = mapped_column(Text, nullable=False, default="")
    jurisdictions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_channel: Mapped[str] = mapped_column(String(128), nullable=False, default="Email + Webhook")
    mock_webhook_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    is_real_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supervisor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    working_hours: Mapped[str] = mapped_column(String(64), nullable=False, default="09:30-18:00")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class CategoryMaster(Base):
    __tablename__ = "category_master"
    __table_args__ = (UniqueConstraint("category", "subcategory", name="uq_category_subcategory"),)

    category_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    category: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    subcategory: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    responsible_department_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("departments.department_id"), index=True, nullable=False
    )
    responsible_department: Mapped[str] = mapped_column(String(160), nullable=False)
    default_assignee: Mapped[str] = mapped_column(String(160), nullable=False)
    sla_days: Mapped[int] = mapped_column(Integer, nullable=False)
    sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    identity_hiding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_priority: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    policy_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    master_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class GrievanceHistory(Base):
    __tablename__ = "grievance_history"
    __table_args__ = (
        Index("ix_history_cat_taluka", "category_id", "broad_location_taluka"),
    )

    grievance_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    complaint_text: Mapped[str] = mapped_column(Text, nullable=False)
    text_scrubbed: Mapped[str] = mapped_column(Text, nullable=False)
    description_en: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    category_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("category_master.category_id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    subcategory: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("departments.department_id"), index=True, nullable=False
    )
    broad_location_taluka: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    broad_location_locality: Mapped[str] = mapped_column(String(160), nullable=False)
    location_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    submission_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    resolution_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    resolution_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resolution_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citizen_feedback: Mapped[str] = mapped_column(String(64), nullable=False, default="Not yet provided")
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    sla_days: Mapped[int] = mapped_column(Integer, nullable=False)
    breached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    identity_hiding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolution_actor: Mapped[str] = mapped_column(String(64), nullable=False, default="NOT_RESOLVED")
    ai_auto_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_origin: Mapped[str] = mapped_column(String(64), nullable=False, default="SYNTHETIC_ARCHIVE")
    unmapped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Draft(Base):
    __tablename__ = "drafts"

    draft_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True, nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="COLLECTING")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    category_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subcategory: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    broad_location_taluka: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    broad_location_locality: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    location_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    urgency: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    missing_details_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    sentiment_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_possibly_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    trace_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class DraftVersion(Base):
    __tablename__ = "draft_versions"
    __table_args__ = (UniqueConstraint("draft_id", "version", name="uq_draft_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[str] = mapped_column(String(64), ForeignKey("drafts.draft_id"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    changed_fields_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    change_source: Mapped[str] = mapped_column(String(32), nullable=False, default="CHAT")
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class ChatSessionMessage(Base):
    __tablename__ = "chat_session_messages"
    __table_args__ = (Index("ix_chat_messages_session_created", "session_id", "created_at"),)

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("chat_sessions.session_id", ondelete="CASCADE"), index=True, nullable=False)
    sender: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="text")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Incident(Base):
    __tablename__ = "incidents"

    incident_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    root_ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    category_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    department: Mapped[str] = mapped_column(String(160), nullable=False)
    location_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False, default="UNKNOWN")
    location_label: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    centroid_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    centroid_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    first_reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    member_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unique_reporters: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(48), index=True, nullable=False, default="RECEIVED")
    restricted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    work_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    priority_band: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    priority_factors_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    summary_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_chronic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    aliases_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Ticket(Base):
    __tablename__ = "tickets"

    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("drafts.draft_id"), index=True, nullable=True)
    incident_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("incidents.incident_id"), index=True, nullable=True
    )
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True, nullable=False)
    citizen_pseudonym: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    category_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("category_master.category_id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("departments.department_id"), index=True, nullable=False
    )
    department: Mapped[str] = mapped_column(String(160), nullable=False)
    assignee_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(48), index=True, nullable=False, default="RECEIVED")
    urgency: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    priority_band: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    priority_factors_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    description_scrubbed: Mapped[str] = mapped_column(Text, nullable=False)
    summary_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    broad_location_taluka: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    broad_location_locality: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    location_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False, default="UNKNOWN")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    identity_hiding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    restricted: Mapped[bool] = mapped_column(Boolean, index=True, nullable=False, default=False)
    sla_days: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    sla_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    was_disputed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reopen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_actor: Mapped[str] = mapped_column(String(32), nullable=False, default="CITIZEN")
    trace_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class TicketTimeline(Base):
    __tablename__ = "ticket_timeline"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status_from: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status_to: Mapped[str | None] = mapped_column(String(48), nullable=True)
    actor: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class IncidentMember(Base):
    __tablename__ = "incident_members"
    __table_args__ = (Index("ix_incident_member_active", "ticket_id", "is_active"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("incidents.incident_id"), index=True, nullable=False
    )
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    link_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ROOT")
    dup_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    factors_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    linked_by: Mapped[str] = mapped_column(String(64), nullable=False, default="AI_SYSTEM")
    reporter_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    unlinked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PolicyDecision(Base):
    __tablename__ = "policy_decisions"

    decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    rule_applied: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    flags_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    confidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    confidence_final: Mapped[float] = mapped_column(Float, nullable=False)
    retrieved_cases_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    priority_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    assessment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    risk: Mapped[float] = mapped_column(Float, nullable=False)
    band: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    p_base: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p_smooth: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    multipliers_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    data_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sample_size_n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    basis_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="predictive_survival_v1")
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class WorkOrder(Base):
    __tablename__ = "work_orders"

    work_order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("incidents.incident_id"), index=True, nullable=False
    )
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    department_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("departments.department_id"), index=True, nullable=False
    )
    department: Mapped[str] = mapped_column(String(160), nullable=False)
    assignee_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="CREATED")
    before_photo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    after_photo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ai_verification_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Alert(Base):
    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=True
    )
    incident_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("incidents.incident_id"), index=True, nullable=True
    )
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False, default="SLA_RISK")
    level: Mapped[str] = mapped_column(String(16), index=True, nullable=False, default="L1")
    state: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="OPEN")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Attachment(Base):
    __tablename__ = "attachments"

    att_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    work_order_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    file_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    thumbnail_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    cloudinary_public_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    contains_faces: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vision_note_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Notification(Base):
    __tablename__ = "notifications"

    notification_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="QUEUED")
    provider_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    restricted_redacted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class NotificationLedger(Base):
    __tablename__ = "notification_ledger"

    ledger_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    event: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    provider_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookTarget(Base):
    __tablename__ = "webhook_targets"

    target_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    secret: Mapped[str] = mapped_column(String(255), nullable=False)
    events_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="MOCK")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class OutboxEvent(Base):
    __tablename__ = "outbox"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    target_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    channel: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="WEBHOOK")
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ToolCall(Base):
    __tablename__ = "tool_calls"

    call_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tool: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    risk_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    actor: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    params_redacted_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="EXECUTED")
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    approval_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(64), ForeignKey("tool_calls.call_id"), index=True, nullable=False)
    tool: Mapped[str] = mapped_column(String(64), nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    requested_by: Mapped[str] = mapped_column(String(64), nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    params_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="PENDING")
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_actor_ticket", "actor", "ticket_id"),)

    audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False, default=utc_now)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    rule_applied: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    output_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entry_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class PolicyConfig(Base):
    __tablename__ = "policy_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    auto_resolve_confidence_min: Mapped[float] = mapped_column(Float, nullable=False, default=0.85)
    human_review_confidence_below: Mapped[float] = mapped_column(Float, nullable=False, default=0.60)
    rag_min_top_similarity: Mapped[float] = mapped_column(Float, nullable=False, default=0.78)
    rag_min_supporting_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    rag_min_resolution_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.70)
    max_urgency_for_auto_resolve: Mapped[str] = mapped_column(String(32), nullable=False, default="MEDIUM")
    auto_resolve_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reopen_sla_days: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="SYSTEM")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class TranslationCache(Base):
    __tablename__ = "translation_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    source_lang: Mapped[str] = mapped_column(String(16), nullable=False)
    target_lang: Mapped[str] = mapped_column(String(16), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="google_translator")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class DataAsset(Base):
    __tablename__ = "data_assets"

    asset_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    master_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quality_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class DedupSuggestion(Base):
    __tablename__ = "dedup_suggestions"

    suggestion_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    candidate_ticket_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    candidate_incident_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    dup_score: Mapped[float] = mapped_column(Float, nullable=False)
    factors_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    llm_check_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False, default="PENDING")
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class RevealLog(Base):
    __tablename__ = "reveal_log"

    reveal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), index=True, nullable=False)
    revealed_to_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    revealed_to_role: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class MockDeptInboxItem(Base):
    __tablename__ = "mock_dept_inbox"

    inbox_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    event_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    work_order_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    signature_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    headers_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class TraceSpanRecord(Base):
    __tablename__ = "trace_spans"

    span_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    ticket_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    actor: Mapped[str] = mapped_column(String(32), nullable=False, default="AI_SYSTEM")
    agent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    rule_applied: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class BottleneckReport(Base):
    __tablename__ = "bottleneck_reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    period: Mapped[str] = mapped_column(String(32), nullable=False, default="LIVE")
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    insights_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="deterministic-stats-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
