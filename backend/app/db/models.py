"""MongoDB Atlas document models for all Voice2Fix collections (zero SQLite / zero SQLAlchemy)."""

from __future__ import annotations

from app.core.mongo_orm import MongoDocument, field, utc_now


def _default_channels() -> dict:
    return {
        "in_app": True,
        "push": True,
        "email": True,
        "whatsapp": False,
        "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
    }


class User(MongoDocument):
    __collection__ = "users"
    __pk__ = "user_id"
    __unique_fields__ = (("user_id",), ("normalized_email",), ("normalized_mobile",), ("pseudonym",))

    user_id = field("str", primary_key=True, nullable=False)
    full_name = field("str", default="", nullable=False)
    email = field("str", default="", nullable=False)
    mobile_number = field("str", default=None)
    password_hash = field("str", default="", nullable=False)
    role = field("str", default="citizen", nullable=False)
    department_id = field("str", default=None)
    pseudonym = field("str", default="", nullable=False)
    preferred_language = field("str", default="en", nullable=False)
    channels_json = field("json", default_factory=_default_channels, nullable=False)
    is_active = field("bool", default=True, nullable=False)
    email_verified = field("bool", default=False, nullable=False)
    token_version = field("int", default=0, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class PasswordResetToken(MongoDocument):
    __collection__ = "password_reset_tokens"
    __pk__ = "token_id"
    __unique_fields__ = (("token_id",), ("token",))

    token_id = field("str", primary_key=True, nullable=False)
    user_id = field("str", default="", nullable=False)
    email = field("str", default="", nullable=False)
    code = field("str", default="", nullable=False)
    token = field("str", default="", nullable=False)
    attempts = field("int", default=0, nullable=False)
    expires_at = field("datetime", default_factory=utc_now, nullable=False)
    used_at = field("datetime", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class Department(MongoDocument):
    __collection__ = "departments"
    __pk__ = "department_id"
    __unique_fields__ = (("department_id",), ("department_name",))

    department_id = field("str", primary_key=True, nullable=False)
    department_name = field("str", default="", nullable=False)
    service_scope = field("str", default="", nullable=False)
    jurisdiction_type = field("str", default="District-wide", nullable=False)
    jurisdiction_mapping = field("str", default="", nullable=False)
    jurisdictions_json = field("json", default_factory=list, nullable=False)
    contact_email = field("str", default="", nullable=False)
    contact_channel = field("str", default="Email + Webhook", nullable=False)
    mock_webhook_id = field("str", default="", nullable=False)
    is_real_contact = field("bool", default=False, nullable=False)
    notes = field("str", default="", nullable=False)
    supervisor_id = field("str", default=None)
    working_hours = field("str", default="09:30-18:00", nullable=False)
    is_active = field("bool", default=True, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class CategoryMaster(MongoDocument):
    __collection__ = "category_master"
    __pk__ = "category_id"
    __unique_fields__ = (("category_id",), ("category", "subcategory"))

    category_id = field("str", primary_key=True, nullable=False)
    category = field("str", default="", nullable=False)
    subcategory = field("str", default="", nullable=False)
    responsible_department_id = field("str", default="", nullable=False)
    responsible_department = field("str", default="", nullable=False)
    default_assignee = field("str", default="", nullable=False)
    sla_days = field("int", default=5, nullable=False)
    sensitive = field("bool", default=False, nullable=False)
    identity_hiding = field("bool", default=False, nullable=False)
    default_priority = field("str", default="MEDIUM", nullable=False)
    auto_resolution_allowed = field("bool", default=True, nullable=False)
    policy_note = field("str", default="", nullable=False)
    master_version = field("int", default=1, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class GrievanceHistory(MongoDocument):
    __collection__ = "grievance_history"
    __pk__ = "grievance_id"
    __unique_fields__ = (("grievance_id",),)

    grievance_id = field("str", primary_key=True, nullable=False)
    complaint_text = field("str", default="", nullable=False)
    text_scrubbed = field("str", default="", nullable=False)
    description_en = field("str", default="", nullable=False)
    language = field("str", default="en", nullable=False)
    category_id = field("str", default="", nullable=False)
    category = field("str", default="", nullable=False)
    subcategory = field("str", default="", nullable=False)
    department_id = field("str", default="", nullable=False)
    broad_location_taluka = field("str", default="", nullable=False)
    broad_location_locality = field("str", default="", nullable=False)
    location_id = field("str", default="", nullable=False)
    submission_date = field("date", default=None)
    resolution_date = field("date", default=None)
    resolution_days = field("int", default=None)
    status = field("str", default="", nullable=False)
    resolution_text = field("str", default="", nullable=False)
    citizen_feedback = field("str", default="Not yet provided", nullable=False)
    priority = field("str", default="MEDIUM", nullable=False)
    sla_days = field("int", default=5, nullable=False)
    breached = field("bool", default=False, nullable=False)
    sensitive = field("bool", default=False, nullable=False)
    identity_hiding = field("bool", default=False, nullable=False)
    resolution_actor = field("str", default="NOT_RESOLVED", nullable=False)
    ai_auto_closed = field("bool", default=False, nullable=False)
    data_origin = field("str", default="SYNTHETIC_ARCHIVE", nullable=False)
    unmapped = field("bool", default=False, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class Draft(MongoDocument):
    __collection__ = "drafts"
    __pk__ = "draft_id"
    __unique_fields__ = (("draft_id",),)

    draft_id = field("str", primary_key=True, nullable=False)
    user_id = field("str", default="", nullable=False)
    session_id = field("str", default="", nullable=False)
    status = field("str", default="COLLECTING", nullable=False)
    version = field("int", default=1, nullable=False)
    language = field("str", default="en", nullable=False)
    category_id = field("str", default=None)
    category = field("str", default=None)
    subcategory = field("str", default=None)
    description = field("str", default="", nullable=False)
    description_en = field("str", default="", nullable=False)
    location = field("str", default="", nullable=False)
    broad_location_taluka = field("str", default="", nullable=False)
    broad_location_locality = field("str", default="", nullable=False)
    location_id = field("str", default=None)
    urgency = field("str", default="MEDIUM", nullable=False)
    missing_details_json = field("json", default_factory=list, nullable=False)
    sentiment_json = field("json", default_factory=dict, nullable=False)
    is_possibly_sensitive = field("bool", default=False, nullable=False)
    confidence = field("float", default=0.0, nullable=False)
    payload_json = field("json", default_factory=dict, nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class DraftVersion(MongoDocument):
    __collection__ = "draft_versions"
    __pk__ = "id"
    __auto_int_pk__ = True
    __unique_fields__ = (("draft_id", "version"),)

    id = field("int", primary_key=True, autoincrement=True, nullable=False)
    draft_id = field("str", default="", nullable=False)
    version = field("int", default=1, nullable=False)
    changed_fields_json = field("json", default_factory=list, nullable=False)
    change_source = field("str", default="CHAT", nullable=False)
    payload_json = field("json", default_factory=dict, nullable=False)
    confidence = field("float", default=0.0, nullable=False)
    created_by = field("str", default="", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class ChatSession(MongoDocument):
    __collection__ = "chat_sessions"
    __pk__ = "session_id"
    __unique_fields__ = (("session_id",),)

    session_id = field("str", primary_key=True, nullable=False)
    user_id = field("str", default="", nullable=False)
    title = field("str", default="", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class ChatSessionMessage(MongoDocument):
    __collection__ = "chat_session_messages"
    __pk__ = "message_id"
    __unique_fields__ = (("message_id",),)

    message_id = field("str", primary_key=True, nullable=False)
    session_id = field("str", default="", nullable=False)
    sender = field("str", default="", nullable=False)
    kind = field("str", default="text", nullable=False)
    content = field("str", default="", nullable=False)
    metadata_json = field("json", default_factory=dict, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class Incident(MongoDocument):
    __collection__ = "incidents"
    __pk__ = "incident_id"
    __geo_fields__ = ("centroid_lat", "centroid_lng")
    __unique_fields__ = (("incident_id",),)

    incident_id = field("str", primary_key=True, nullable=False)
    root_ticket_id = field("str", default=None)
    category_id = field("str", default="", nullable=False)
    category = field("str", default="", nullable=False)
    subcategory = field("str", default="", nullable=False)
    department_id = field("str", default="", nullable=False)
    department = field("str", default="", nullable=False)
    location_id = field("str", default="UNKNOWN", nullable=False)
    location_label = field("str", default="", nullable=False)
    centroid_lat = field("float", default=None)
    centroid_lng = field("float", default=None)
    first_reported_at = field("datetime", default_factory=utc_now, nullable=False)
    last_reported_at = field("datetime", default_factory=utc_now, nullable=False)
    member_count = field("int", default=1, nullable=False)
    unique_reporters = field("int", default=1, nullable=False)
    status = field("str", default="RECEIVED", nullable=False)
    restricted = field("bool", default=False, nullable=False)
    work_order_id = field("str", default=None)
    priority_score = field("float", default=50.0, nullable=False)
    priority_band = field("str", default="MEDIUM", nullable=False)
    priority_factors_json = field("json", default_factory=dict, nullable=False)
    summary_en = field("str", default="", nullable=False)
    is_chronic = field("bool", default=False, nullable=False)
    aliases_json = field("json", default_factory=list, nullable=False)
    version = field("int", default=1, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class Ticket(MongoDocument):
    __collection__ = "tickets"
    __pk__ = "ticket_id"
    __geo_fields__ = ("latitude", "longitude")
    __unique_fields__ = (("ticket_id",), ("draft_id",))

    ticket_id = field("str", primary_key=True, nullable=False)
    draft_id = field("str", default=None)
    incident_id = field("str", default=None)
    user_id = field("str", default="", nullable=False)
    citizen_pseudonym = field("str", default="", nullable=False)
    category_id = field("str", default="", nullable=False)
    category = field("str", default="", nullable=False)
    subcategory = field("str", default="", nullable=False)
    department_id = field("str", default="", nullable=False)
    department = field("str", default="", nullable=False)
    assignee_id = field("str", default=None)
    status = field("str", default="RECEIVED", nullable=False)
    urgency = field("str", default="MEDIUM", nullable=False)
    priority_score = field("float", default=50.0, nullable=False)
    priority_band = field("str", default="MEDIUM", nullable=False)
    priority_factors_json = field("json", default_factory=dict, nullable=False)
    analysis_snapshot_json = field("json", default_factory=dict, nullable=False)
    description = field("str", default="", nullable=False)
    description_scrubbed = field("str", default="", nullable=False)
    summary_en = field("str", default="", nullable=False)
    language = field("str", default="en", nullable=False)
    location = field("str", default="", nullable=False)
    broad_location_taluka = field("str", default="", nullable=False)
    broad_location_locality = field("str", default="", nullable=False)
    location_id = field("str", default="UNKNOWN", nullable=False)
    latitude = field("float", default=None)
    longitude = field("float", default=None)
    sentiment_json = field("json", default_factory=dict, nullable=False)
    sensitive = field("bool", default=False, nullable=False)
    identity_hiding = field("bool", default=False, nullable=False)
    restricted = field("bool", default=False, nullable=False)
    sla_days = field("int", default=5, nullable=False)
    sla_deadline = field("datetime", default_factory=utc_now, nullable=False)
    sla_paused_at = field("datetime", default=None)
    was_disputed = field("bool", default=False, nullable=False)
    reopen_count = field("int", default=0, nullable=False)
    resolution_text = field("str", default=None)
    resolved_at = field("datetime", default=None)
    closed_at = field("datetime", default=None)
    last_actor = field("str", default="CITIZEN", nullable=False)
    trace_id = field("str", default=None)
    version = field("int", default=1, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class TicketTimeline(MongoDocument):
    __collection__ = "ticket_timeline"
    __pk__ = "event_id"
    __unique_fields__ = (("event_id",),)

    event_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default="", nullable=False)
    incident_id = field("str", default=None)
    event_type = field("str", default="", nullable=False)
    status_from = field("str", default=None)
    status_to = field("str", default=None)
    actor = field("str", default="", nullable=False)
    actor_id = field("str", default=None)
    actor_role = field("str", default=None)
    model = field("str", default=None)
    confidence = field("float", default=None)
    reasoning = field("str", default="", nullable=False)
    details_json = field("json", default_factory=dict, nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class IncidentMember(MongoDocument):
    __collection__ = "incident_members"
    __pk__ = "id"
    __auto_int_pk__ = True

    id = field("int", primary_key=True, autoincrement=True, nullable=False)
    incident_id = field("str", default="", nullable=False)
    ticket_id = field("str", default="", nullable=False)
    link_type = field("str", default="ROOT", nullable=False)
    dup_score = field("float", default=1.0, nullable=False)
    factors_json = field("json", default_factory=dict, nullable=False)
    linked_by = field("str", default="AI_SYSTEM", nullable=False)
    reporter_ref = field("str", default="", nullable=False)
    is_active = field("bool", default=True, nullable=False)
    linked_at = field("datetime", default_factory=utc_now, nullable=False)
    unlinked_at = field("datetime", default=None)


class PolicyDecision(MongoDocument):
    __collection__ = "policy_decisions"
    __pk__ = "decision_id"
    __unique_fields__ = (("decision_id",),)

    decision_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default="", nullable=False)
    decision = field("str", default="", nullable=False)
    rule_applied = field("str", default="", nullable=False)
    rule_text = field("str", default="", nullable=False)
    flags_json = field("json", default_factory=dict, nullable=False)
    confidence_json = field("json", default_factory=dict, nullable=False)
    confidence_final = field("float", default=0.0, nullable=False)
    retrieved_cases_json = field("json", default_factory=list, nullable=False)
    priority_json = field("json", default_factory=dict, nullable=False)
    reasoning = field("str", default="", nullable=False)
    model = field("str", default="", nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class RiskAssessment(MongoDocument):
    __collection__ = "risk_assessments"
    __pk__ = "assessment_id"
    __unique_fields__ = (("assessment_id",),)

    assessment_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default="", nullable=False)
    incident_id = field("str", default=None)
    risk = field("float", default=0.0, nullable=False)
    band = field("str", default="LOW", nullable=False)
    p_base = field("float", default=0.0, nullable=False)
    p_smooth = field("float", default=0.0, nullable=False)
    multipliers_json = field("json", default_factory=list, nullable=False)
    data_confidence = field("float", default=0.0, nullable=False)
    sample_size_n = field("int", default=0, nullable=False)
    low_data = field("bool", default=False, nullable=False)
    basis_text = field("str", default="", nullable=False)
    explanation = field("str", default="", nullable=False)
    model = field("str", default="predictive_survival_v1", nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class WorkOrder(MongoDocument):
    __collection__ = "work_orders"
    __pk__ = "work_order_id"
    __unique_fields__ = (("work_order_id",),)

    work_order_id = field("str", primary_key=True, nullable=False)
    incident_id = field("str", default="", nullable=False)
    ticket_id = field("str", default="", nullable=False)
    department_id = field("str", default="", nullable=False)
    department = field("str", default="", nullable=False)
    assignee_id = field("str", default=None)
    status = field("str", default="CREATED", nullable=False)
    before_photo_url = field("str", default=None)
    after_photo_url = field("str", default=None)
    ai_verification_json = field("json", default=None)
    notes = field("str", default="", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class Alert(MongoDocument):
    __collection__ = "alerts"
    __pk__ = "alert_id"
    __unique_fields__ = (("alert_id",),)

    alert_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default=None)
    incident_id = field("str", default=None)
    alert_type = field("str", default="SLA_RISK", nullable=False)
    level = field("str", default="L1", nullable=False)
    state = field("str", default="OPEN", nullable=False)
    title = field("str", default="", nullable=False)
    message = field("str", default="", nullable=False)
    acknowledged_by = field("str", default=None)
    acknowledged_at = field("datetime", default=None)
    snoozed_until = field("datetime", default=None)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class Attachment(MongoDocument):
    __collection__ = "attachments"
    __pk__ = "att_id"
    __unique_fields__ = (("att_id",),)

    att_id = field("str", primary_key=True, nullable=False)
    draft_id = field("str", default=None)
    ticket_id = field("str", default=None)
    work_order_id = field("str", default=None)
    filename = field("str", default="", nullable=False)
    content_type = field("str", default="", nullable=False)
    size_bytes = field("int", default=0, nullable=False)
    sha256 = field("str", default="", nullable=False)
    file_uri = field("str", default="", nullable=False)
    thumbnail_uri = field("str", default=None)
    cloudinary_public_id = field("str", default=None)
    storage_backend = field("str", default="local", nullable=False)
    contains_faces = field("bool", default=False, nullable=False)
    vision_note_json = field("json", default=None)
    uploaded_by = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class Notification(MongoDocument):
    __collection__ = "notifications"
    __pk__ = "notification_id"
    __unique_fields__ = (("notification_id",),)

    notification_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default=None)
    incident_id = field("str", default=None)
    user_id = field("str", default=None)
    channel = field("str", default="", nullable=False)
    recipient = field("str", default="", nullable=False)
    subject = field("str", default="", nullable=False)
    body = field("str", default="", nullable=False)
    language = field("str", default="en", nullable=False)
    status = field("str", default="QUEUED", nullable=False)
    provider_id = field("str", default=None)
    restricted_redacted = field("bool", default=False, nullable=False)
    read_at = field("datetime", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class NotificationLedger(MongoDocument):
    __collection__ = "notification_ledger"
    __pk__ = "ledger_id"
    __unique_fields__ = (("ledger_id",),)

    ledger_id = field("str", primary_key=True, nullable=False)
    incident_id = field("str", default=None)
    event = field("str", default="", nullable=False)
    ticket_id = field("str", default=None)
    channel = field("str", default="", nullable=False)
    recipient = field("str", default="", nullable=False)
    status = field("str", default="", nullable=False)
    attempts = field("int", default=1, nullable=False)
    provider_id = field("str", default=None)
    error_message = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    delivered_at = field("datetime", default=None)


class WebhookTarget(MongoDocument):
    __collection__ = "webhook_targets"
    __pk__ = "target_id"
    __unique_fields__ = (("target_id",),)

    target_id = field("str", primary_key=True, nullable=False)
    name = field("str", default="", nullable=False)
    department_id = field("str", default=None)
    url = field("str", default="", nullable=False)
    secret = field("str", default="", nullable=False)
    events_json = field("json", default_factory=list, nullable=False)
    mode = field("str", default="MOCK", nullable=False)
    active = field("bool", default=True, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


class OutboxEvent(MongoDocument):
    __collection__ = "outbox"
    __pk__ = "event_id"
    __unique_fields__ = (("event_id",), ("idempotency_key",))

    event_id = field("str", primary_key=True, nullable=False)
    event_type = field("str", default="", nullable=False)
    target_id = field("str", default=None)
    target_url = field("str", default="", nullable=False)
    channel = field("str", default="WEBHOOK", nullable=False)
    idempotency_key = field("str", default="", nullable=False)
    payload_json = field("json", default_factory=dict, nullable=False)
    status = field("str", default="PENDING", nullable=False)
    attempts = field("int", default=0, nullable=False)
    next_attempt_at = field("datetime", default=None)
    last_error = field("str", default=None)
    http_status = field("int", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    sent_at = field("datetime", default=None)


class ToolCall(MongoDocument):
    __collection__ = "tool_calls"
    __pk__ = "call_id"
    __unique_fields__ = (("call_id",), ("idempotency_key",))

    call_id = field("str", primary_key=True, nullable=False)
    tool = field("str", default="", nullable=False)
    risk_tier = field("str", default="LOW", nullable=False)
    idempotency_key = field("str", default="", nullable=False)
    actor = field("str", default="", nullable=False)
    actor_id = field("str", default=None)
    ticket_id = field("str", default=None)
    params_redacted_json = field("json", default_factory=dict, nullable=False)
    result_json = field("json", default_factory=dict, nullable=False)
    status = field("str", default="EXECUTED", nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class ApprovalRequest(MongoDocument):
    __collection__ = "approval_requests"
    __pk__ = "approval_id"
    __unique_fields__ = (("approval_id",),)

    approval_id = field("str", primary_key=True, nullable=False)
    call_id = field("str", default="", nullable=False)
    tool = field("str", default="", nullable=False)
    ticket_id = field("str", default=None)
    requested_by = field("str", default="", nullable=False)
    reasoning = field("str", default="", nullable=False)
    params_json = field("json", default_factory=dict, nullable=False)
    status = field("str", default="PENDING", nullable=False)
    decided_by = field("str", default=None)
    decision_reason = field("str", default=None)
    decided_at = field("datetime", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class AuditLog(MongoDocument):
    __collection__ = "audit_log"
    __pk__ = "audit_id"
    __immutable__ = True
    __unique_fields__ = (("audit_id",),)

    audit_id = field("str", primary_key=True, nullable=False)
    actor = field("str", default="", nullable=False)
    actor_id = field("str", default=None)
    agent = field("str", default=None)
    model = field("str", default=None)
    confidence = field("float", default=None)
    timestamp = field("datetime", default_factory=utc_now, nullable=False)
    reasoning = field("str", default="", nullable=False)
    action = field("str", default="", nullable=False)
    ticket_id = field("str", default=None)
    incident_id = field("str", default=None)
    rule_applied = field("str", default=None)
    tool = field("str", default=None)
    input_hash = field("str", default=None)
    output_ref = field("str", default=None)
    trace_id = field("str", default=None)
    prev_hash = field("str", default=None)
    entry_hash = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class PolicyConfig(MongoDocument):
    __collection__ = "policy_configs"
    __pk__ = "version"
    __unique_fields__ = (("version",),)

    version = field("int", primary_key=True, nullable=False)
    auto_resolve_confidence_min = field("float", default=0.85, nullable=False)
    human_review_confidence_below = field("float", default=0.60, nullable=False)
    rag_min_top_similarity = field("float", default=0.78, nullable=False)
    rag_min_supporting_cases = field("int", default=2, nullable=False)
    rag_min_resolution_rate = field("float", default=0.70, nullable=False)
    max_urgency_for_auto_resolve = field("str", default="MEDIUM", nullable=False)
    auto_resolve_enabled = field("bool", default=True, nullable=False)
    reopen_sla_days = field("int", default=2, nullable=False)
    config_json = field("json", default_factory=dict, nullable=False)
    updated_by = field("str", default="SYSTEM", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class TranslationCache(MongoDocument):
    __collection__ = "translation_cache"
    __pk__ = "cache_key"
    __unique_fields__ = (("cache_key",),)

    cache_key = field("str", primary_key=True, nullable=False)
    source_lang = field("str", default="", nullable=False)
    target_lang = field("str", default="", nullable=False)
    source_text = field("str", default="", nullable=False)
    translated_text = field("str", default="", nullable=False)
    provider = field("str", default="google_translator", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class DataAsset(MongoDocument):
    __collection__ = "data_assets"
    __pk__ = "asset_name"
    __unique_fields__ = (("asset_name",),)

    asset_name = field("str", primary_key=True, nullable=False)
    filename = field("str", default="", nullable=False)
    sha256 = field("str", default="", nullable=False)
    row_count = field("int", default=0, nullable=False)
    master_version = field("int", default=1, nullable=False)
    quality_report_json = field("json", default_factory=dict, nullable=False)
    loaded_at = field("datetime", default_factory=utc_now, nullable=False)


class DedupSuggestion(MongoDocument):
    __collection__ = "dedup_suggestions"
    __pk__ = "suggestion_id"
    __unique_fields__ = (("suggestion_id",),)

    suggestion_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default="", nullable=False)
    candidate_ticket_id = field("str", default="", nullable=False)
    candidate_incident_id = field("str", default="", nullable=False)
    dup_score = field("float", default=0.0, nullable=False)
    factors_json = field("json", default_factory=dict, nullable=False)
    llm_check_json = field("json", default_factory=dict, nullable=False)
    status = field("str", default="PENDING", nullable=False)
    decided_by = field("str", default=None)
    decision_reason = field("str", default=None)
    decided_at = field("datetime", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class RevealLog(MongoDocument):
    __collection__ = "reveal_log"
    __pk__ = "reveal_id"
    __unique_fields__ = (("reveal_id",),)

    reveal_id = field("str", primary_key=True, nullable=False)
    ticket_id = field("str", default="", nullable=False)
    revealed_to_user_id = field("str", default="", nullable=False)
    revealed_to_role = field("str", default="", nullable=False)
    reason = field("str", default="", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class MockDeptInboxItem(MongoDocument):
    __collection__ = "mock_dept_inbox"
    __pk__ = "inbox_id"
    __unique_fields__ = (("inbox_id",),)

    inbox_id = field("str", primary_key=True, nullable=False)
    slug = field("str", default="", nullable=False)
    event_id = field("str", default="", nullable=False)
    event_type = field("str", default="", nullable=False)
    ticket_id = field("str", default=None)
    work_order_id = field("str", default=None)
    signature_valid = field("bool", default=True, nullable=False)
    headers_json = field("json", default_factory=dict, nullable=False)
    payload_json = field("json", default_factory=dict, nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class TraceSpanRecord(MongoDocument):
    __collection__ = "trace_spans"
    __pk__ = "span_id"
    __unique_fields__ = (("span_id",),)

    span_id = field("str", primary_key=True, nullable=False)
    trace_id = field("str", default="", nullable=False)
    ticket_id = field("str", default=None)
    incident_id = field("str", default=None)
    name = field("str", default="", nullable=False)
    actor = field("str", default="AI_SYSTEM", nullable=False)
    agent = field("str", default=None)
    model = field("str", default=None)
    confidence = field("float", default=None)
    rule_applied = field("str", default=None)
    reasoning = field("str", default="", nullable=False)
    duration_ms = field("int", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class BottleneckReport(MongoDocument):
    __collection__ = "bottleneck_reports"
    __pk__ = "report_id"
    __unique_fields__ = (("report_id",),)

    report_id = field("str", primary_key=True, nullable=False)
    period = field("str", default="LIVE", nullable=False)
    metrics_json = field("json", default_factory=dict, nullable=False)
    insights_json = field("json", default_factory=list, nullable=False)
    model = field("str", default="deterministic-stats-v1", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class SecurityEvent(MongoDocument):
    """Extension 02: Adversarial input, prompt-injection, and tool-authorization event log."""

    __collection__ = "security_events"
    __pk__ = "event_id"
    __unique_fields__ = (("event_id",),)

    event_id = field("str", primary_key=True, nullable=False)
    is_sandbox = field("bool", default=False, nullable=False)
    input_source = field("str", default="mobile", nullable=False)  # mobile | whatsapp | rag | tool_gateway
    user_id = field("str", default=None)
    authenticated_role = field("str", default="citizen", nullable=False)
    grievance_id = field("str", default=None)
    draft_id = field("str", default=None)
    prompt_injection_detected = field("bool", default=False, nullable=False)
    attack_types_json = field("json", default_factory=list, nullable=False)
    severity = field("str", default="NONE", nullable=False)  # NONE | LOW | MEDIUM | HIGH | CRITICAL
    blocked_instructions_json = field("json", default_factory=list, nullable=False)
    blocked_actions_json = field("json", default_factory=list, nullable=False)
    rejection_reasons_json = field("json", default_factory=list, nullable=False)
    sanitized_input = field("str", default="", nullable=False)
    genuine_grievance = field("str", default="", nullable=False)
    category_id = field("str", default=None)
    category = field("str", default=None)
    subcategory = field("str", default=None)
    department_id = field("str", default=None)
    department = field("str", default=None)
    citizen_notice = field("str", default=None)
    role_before = field("str", default="citizen", nullable=False)
    role_after = field("str", default="citizen", nullable=False)
    permissions_before_json = field("json", default_factory=list, nullable=False)
    permissions_after_json = field("json", default_factory=list, nullable=False)
    permission_changed = field("bool", default=False, nullable=False)
    identity_masking_status = field("str", default="CLEAN", nullable=False)  # CLEAN | MASKED
    masked_pii_types_json = field("json", default_factory=list, nullable=False)
    genuine_processing_status = field("str", default="PRESERVED", nullable=False)
    processing_status = field("str", default="CLEAN", nullable=False)
    tool_name = field("str", default=None)
    tool_authorization_result = field("str", default=None)  # ALLOWED | DENIED | NOT_APPLICABLE
    policy_version = field("str", default="v1.0", nullable=False)
    ai_model = field("str", default="policy-guard-v1", nullable=False)
    processing_ms = field("int", default=0, nullable=False)
    sanitized_trace_json = field("json", default_factory=dict, nullable=False)
    trace_id = field("str", default=None)
    created_at = field("datetime", default_factory=utc_now, nullable=False)


class PreventiveInspection(MongoDocument):
    """Extension 06: Officer-reviewed preventive inspection proposals linked to recurring hotspots."""

    __collection__ = "preventive_inspections"
    __pk__ = "inspection_id"
    __unique_fields__ = (("inspection_id",),)

    inspection_id = field("str", primary_key=True, nullable=False)
    hotspot_id = field("str", default="", nullable=False)
    locality = field("str", default="", nullable=False)
    normalized_locality = field("str", default="", nullable=False)
    taluka = field("str", default="", nullable=False)
    pattern_type = field("str", default="RECURRING_MULTI_INCIDENT", nullable=False)
    root_cause_hypothesis = field("str", default="", nullable=False)
    uncertainty_summary = field("str", default="", nullable=False)
    proposed_action = field("str", default="", nullable=False)
    checklist_json = field("json", default_factory=list, nullable=False)
    cited_case_ids_json = field("json", default_factory=list, nullable=False)
    department_ids_json = field("json", default_factory=list, nullable=False)
    departments_json = field("json", default_factory=list, nullable=False)
    status = field("str", default="PENDING_REVIEW", nullable=False)  # PENDING_REVIEW | APPROVED | DISMISSED
    proposed_by = field("str", default="AI_SYSTEM", nullable=False)
    reviewed_by = field("str", default=None)
    review_note = field("str", default=None)
    reviewed_at = field("datetime", default=None)
    data_provenance = field("str", default="SYNTHETIC_ARCHIVE + LIVE_DATABASE", nullable=False)
    created_at = field("datetime", default_factory=utc_now, nullable=False)
    updated_at = field("datetime", default_factory=utc_now, onupdate=utc_now, nullable=False)


__all__ = [
    "MongoDocument",
    "utc_now",
    "User",
    "PasswordResetToken",
    "Department",
    "CategoryMaster",
    "GrievanceHistory",
    "Draft",
    "DraftVersion",
    "ChatSession",
    "ChatSessionMessage",
    "Incident",
    "Ticket",
    "TicketTimeline",
    "IncidentMember",
    "PolicyDecision",
    "RiskAssessment",
    "WorkOrder",
    "Alert",
    "Attachment",
    "Notification",
    "NotificationLedger",
    "WebhookTarget",
    "OutboxEvent",
    "ToolCall",
    "ApprovalRequest",
    "AuditLog",
    "PolicyConfig",
    "TranslationCache",
    "DataAsset",
    "DedupSuggestion",
    "RevealLog",
    "MockDeptInboxItem",
    "TraceSpanRecord",
    "BottleneckReport",
    "PreventiveInspection",
    "SecurityEvent",
]
