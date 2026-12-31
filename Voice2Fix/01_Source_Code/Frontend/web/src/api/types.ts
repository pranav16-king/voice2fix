export type UserRole =
  | 'admin'
  | 'officer'
  | 'sensitive_cell'
  | 'supervisor'
  | 'department'
  | 'citizen';

export type PortalTab = 'command_centre' | 'department';

export type SseConnectionState = 'disconnected' | 'connecting' | 'connected' | 'error';

export type ActorType = 'AI_SYSTEM' | 'HUMAN' | 'CITIZEN' | 'DEPARTMENT' | 'SYSTEM';

export type PriorityBand = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' | 'UNKNOWN';

export type WorkOrderStatus =
  | 'OPEN'
  | 'PENDING'
  | 'ASSIGNED'
  | 'ACCEPTED'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'RESOLVED'
  | 'DISPUTED'
  | 'REOPENED';

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  department_id?: string | null;
  department_name?: string | null;
  jurisdiction?: string | null;
  must_reset_password?: boolean;
}

export interface LoginRequest {
  email?: string;
  password: string;
  role?: UserRole;
  role_portal?: PortalTab;
  department_id?: string;
}

export interface LoginResponse {
  access_token?: string;
  token?: string;
  token_type?: string;
  user?: AuthUser;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
  sent_via?: string;
  dev_reset_token?: string;
}

export interface ResetPasswordRequest {
  email?: string;
  token: string;
  new_password: string;
}

export interface ChangeEmailRequest {
  new_email: string;
  current_password?: string;
}

export interface Department {
  department_id: string;
  department_name: string;
  service_scope: string;
  jurisdiction_type: string;
  jurisdiction_mapping: string;
  contact_email: string;
  contact_channel: string;
  mock_webhook_id: string;
  is_real_contact?: boolean | string;
  notes?: string;
  active_tickets_count?: number;
  open_workorders_count?: number;
}

export interface AiPhotoCheck {
  appears_resolved: 'yes' | 'no' | 'unclear';
  observations: string;
  confidence: number;
  model?: string;
  verified: false;
  checked_at?: string;
  mode?: string;
  before_matches_complaint?: 'yes' | 'no' | 'unclear' | string;
  same_location?: 'yes' | 'no' | 'unclear' | string;
  improvement?: 'yes' | 'no' | 'unclear' | string;
  limitations?: string;
}

export interface CivicVisionIssue {
  category_id?: string | null;
  category?: string | null;
  subcategory?: string | null;
  department_id?: string | null;
  department?: string | null;
  visible_objects?: string[];
  observation?: string;
  severity?: 'P1' | 'P2' | 'P3' | 'P4' | null;
  emergency_risk?: 'YES' | 'NO' | 'UNCLEAR';
  confidence?: number;
  explanation?: string;
  visual_regions?: Array<{ x: number; y: number; width: number; height: number }>;
}

export interface CivicVisionReport {
  report_type?: string;
  observation?: string;
  inspection_report?: string;
  detected_issues?: CivicVisionIssue[];
  suggested_category?: string | null;
  suggested_subcategory?: string | null;
  suggested_department?: string | null;
  confidence?: number;
  model?: string;
  limitations?: string[];
  human_review_required?: boolean;
  human_review?: {
    decision?: 'CONFIRM' | 'CORRECT';
    category?: string;
    subcategory?: string;
    severity?: string;
    note?: string;
    reviewed_by?: string;
    reviewed_at?: string;
    routing_updated?: boolean;
  } | null;
  image_quality?: {
    width?: number;
    height?: number;
    blur_score?: number;
    brightness_score?: number;
    issues?: string[];
    usable_for_review?: boolean | null;
  };
  image_authenticity?: { status?: string; note?: string; metadata_is_not_proof?: boolean };
  duplicate_image?: { exact_match_found?: boolean; exact_match_count?: number; meaning?: string };
  emergency_review_required?: boolean;
  multimodal_fusion?: {
    image_used?: boolean;
    complaint_text_or_voice_transcript_used?: boolean;
    location_used_locally?: boolean;
    method?: string;
    structured_location_context_shared_with_external_provider?: boolean;
    all_claims_are_provisional?: boolean;
  };
  multi_issue_detected?: boolean;
  multi_department_review_required?: boolean;
  privacy_redaction?: { status?: string; faces_blurred?: number; plates_blurred?: number; note?: string };
}

export interface WorkOrderAttachment {
  att_id: string;
  url: string;
  thumbnail_url?: string | null;
  filename: string;
  content_type?: string | null;
}

export interface WorkOrder {
  workorder_id: string;
  ticket_id: string;
  incident_id?: string | null;
  department_id: string;
  department_name: string;
  assignee_id?: string | null;
  assignee_name?: string | null;
  category: string;
  subcategory: string;
  summary_en: string;
  summary_original?: string | null;
  original_lang?: string | null;
  ai_summary_unverified?: boolean;
  location: string;
  locality?: string | null;
  taluka?: string | null;
  location_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  urgency?: string | null;
  citizen_pseudonym?: string | null;
  ticket_status?: string | null;
  ticket_created_at?: string | null;
  priority_score: number;
  priority_band: PriorityBand;
  priority_rationale?: string | null;
  issue_duration?: {
    original_text?: string | null;
    value?: number | null;
    unit?: string | null;
    normalized_days?: number | null;
    is_approximate?: boolean;
    display?: string | null;
    source?: string;
  } | null;
  duration_text?: string | null;
  affected_people?: {
    count?: number | null;
    minimum?: number | null;
    maximum?: number | null;
    is_approximate?: boolean;
    qualifier?: string | null;
    display?: string | null;
    source?: string;
  } | null;
  affected_households?: number | string | null;
  affected_households_unit?: string | null;
  affected_scope?: string | null;
  sentiment_label?: string | null;
  sensitive?: boolean;
  identity_hiding?: boolean;
  restricted?: boolean;
  status: WorkOrderStatus | string;
  sla_deadline?: string | null;
  sla_days?: number;
  is_disputed?: boolean;
  dispute_reason?: string | null;
  dispute_count?: number;
  before_photo_url?: string | null;
  after_photo_url?: string | null;
  attachments?: WorkOrderAttachment[];
  resolution_note?: string | null;
  ai_photo_check?: AiPhotoCheck | null;
  created_at: string;
  updated_at?: string;
  accepted_at?: string | null;
  resolved_at?: string | null;
}

export interface TranslateRequest {
  texts: string[];
  target_lang: 'en' | 'mr' | 'hi';
  source_lang?: string;
}

export interface TranslateResponse {
  translations?: string[] | Record<string, string>;
  translated_texts?: string[];
  items?: Array<{ source?: string; translated?: string; text?: string }>;
}

/* =========================================================
   Command Centre Phase 2 Types
   ========================================================= */

export type SentimentLabel =
  | 'POSITIVE'
  | 'NEUTRAL'
  | 'NEGATIVE'
  | 'STRONGLY_NEGATIVE'
  | 'MIXED'
  | 'UNKNOWN'
  | 'DISTRESSED'
  | string;

export interface SentimentInfo {
  label: SentimentLabel;
  score: number;
  emotional_context?: string;
  indicators?: string[];
  explanation?: string;
  score_meaning?: string;
  independent_of_priority?: boolean;
  verified?: false;
}

export interface ConfidenceBreakdown {
  intake?: number;
  rag?: number;
  category_match?: number;
  final: number | null;
}

export interface PriorityFactors {
  severity?: number;
  urgency?: number;
  safety_risk?: number;
  service_impact?: number;
  affected_population?: number;
  excludes_group_count?: boolean;
  weights?: Record<string, number>;
  thresholds?: { medium_min?: number; high_min?: number; critical_min?: number };
  rationale?: string;
}

export interface AnalysisSnapshot {
  analysis_version?: number;
  draft_version?: number;
  policy_version?: string;
  priority?: PriorityBand;
  priority_score?: number;
  severity?: string;
  safety_risk?: string;
  urgency?: string;
  priority_reasons?: string[];
  unknown_factors?: string[];
  issue_duration?: {
    original_text?: string | null;
    value?: number | null;
    unit?: string | null;
    normalized_days?: number | null;
    is_approximate?: boolean;
    display?: string | null;
    source?: string;
  } | null;
  duration_text?: string | null;
  affected_people?: {
    count?: number | null;
    minimum?: number | null;
    maximum?: number | null;
    is_approximate?: boolean;
    qualifier?: string | null;
    display?: string | null;
    source?: string;
  } | null;
  affected_households?: number | string | null;
  affected_households_unit?: string | null;
  affected_scope?: string | null;
  routing_eligibility?: string;
  routing_reasons?: string[];
  ai_summary?: string;
  priority_reassessed?: boolean;
  previous_analysis?: { priority?: string; priority_score?: number };
  confidence?: ConfidenceBreakdown & { policy_evaluated?: boolean };
  sla_policy?: { sla_days?: number; sla_deadline?: string | null; breach_risk?: number | null; risk_band?: string | null };
}

export type PolicyDecisionType =
  | 'AUTO_RESOLVE'
  | 'AUTO_ROUTE'
  | 'HUMAN_REVIEW'
  | 'HUMAN_REVIEW_RESTRICTED'
  | string;

interface ReviewQueueItemBase {
  locality?: string;
  taluka?: string;
  latitude?: number | null;
  longitude?: number | null;
  location_precision?: string | null;
  location_source?: string | null;
  data_origin?: string | null;
  confidence_available?: boolean;
  sla_paused?: boolean;
  resolved_at?: string;
  closed_at?: string;
  ticket_id: string;
  incident_id?: string | null;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  status: string;
  urgency: string;
  priority_score: number;
  priority_band: PriorityBand;
  priority_factors?: PriorityFactors;
  issue_duration?: {
    original_text?: string | null;
    value?: number | null;
    unit?: string | null;
    normalized_days?: number | null;
    is_approximate?: boolean;
    display?: string | null;
    source?: string;
  } | null;
  duration_text?: string | null;
  affected_people?: {
    count?: number | null;
    minimum?: number | null;
    maximum?: number | null;
    is_approximate?: boolean;
    qualifier?: string | null;
    display?: string | null;
    source?: string;
  } | null;
  affected_households?: number | string | null;
  affected_households_unit?: string | null;
  affected_scope?: string | null;
  summary_en: string;
  description?: string;
  language: string;
  location: string;
  location_id?: string;
  sentiment: SentimentInfo;
  decision: PolicyDecisionType;
  rule_applied: string;
  rule_text?: string;
  policy_reasoning?: string;
  sensitive: boolean;
  identity_hiding: boolean;
  restricted: boolean;
  duplicate_count: number;
  sla_days: number;
  sla_deadline?: string | null;
  alert_level?: string | null;
  risk_band?: string | null;
  risk_score?: number | null;
  was_disputed?: boolean;
  reopen_count?: number;
  last_actor?: ActorType;
  trace_id?: string | null;
  created_at: string;
  updated_at?: string;
}

export type ReviewQueueItem =
  | (ReviewQueueItemBase & {
      has_policy_decision: true;
      confidence: ConfidenceBreakdown & { final: number };
    })
  | (ReviewQueueItemBase & {
      has_policy_decision?: false;
      confidence: ConfidenceBreakdown & { final: number | null };
    });

export interface CategoryMasterItem {
  category_id: string;
  category: string;
  subcategory: string;
  responsible_department_id: string;
  responsible_department: string;
  default_assignee: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  default_priority: PriorityBand | string;
  auto_resolution_allowed: boolean;
  policy_note: string;
  master_version?: number;
}

export interface RagPrecedent {
  case_id: string;
  similarity_score: number;
  category: string;
  subcategory?: string;
  location?: string;
  resolution_days?: number | null;
  status: string;
  resolution_text: string;
  citizen_feedback?: string | null;
}

export interface RagEvidencePack {
  evidence_id?: string;
  precedents: RagPrecedent[];
  median_days?: number | null;
  resolution_rate?: number | null;
  top_similarity?: number | null;
  synthesis_note?: string;
  disclaimer: string;
  verified: false;
}

export interface TimelineEvent {
  event_id: string;
  ticket_id: string;
  incident_id?: string | null;
  event_type: string;
  status_from?: string | null;
  status_to?: string | null;
  actor: ActorType;
  actor_id?: string | null;
  actor_role?: string | null;
  model?: string | null;
  confidence?: number | null;
  reasoning: string;
  rule_applied?: string | null;
  trace_id?: string | null;
  created_at: string;
}

export interface CaseAttachment {
  att_id: string;
  filename: string;
  file_uri: string;
  thumbnail_uri?: string | null;
  content_type?: string;
  work_order_id?: string | null;
  uploaded_by?: string | null;
  source?: string;
  created_at?: string | null;
  vision_note?: CivicVisionReport | AiPhotoCheck | null;
}

export interface CaseNextAction {
  accountable_owner: string;
  owner_kind: 'OFFICER' | 'MONITORED_DEPARTMENT_QUEUE' | string;
  current_department: string;
  current_status: string;
  pending_action: string;
  reason: string;
  next_authority?: string | null;
  stage_updated_at?: string | null;
  waiting_seconds?: number | null;
  deadline?: string | null;
  overdue: boolean;
  policy_version?: string | null;
  blocked_dependency_count?: number;
  source?: string;
}

export interface RevealedIdentity {
  full_name?: string;
  email?: string;
  mobile_number?: string;
  revealed_by?: string;
  revealed_at?: string;
  reason?: string;
}

export interface CaseDetail {
  ticket_id: string;
  incident_id?: string | null;
  citizen_pseudonym: string;
  identity_masked: boolean;
  revealed_identity?: RevealedIdentity | null;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  assignee_id?: string | null;
  status: string;
  urgency: string;
  priority_score: number;
  priority_band: PriorityBand;
  priority_factors: PriorityFactors;
  description_original: string;
  description_en: string;
  summary_en: string;
  ai_summary_unverified: true;
  language: string;
  location: string;
  location_id?: string;
  taluka?: string | null;
  locality?: string | null;
  broad_location_taluka?: string | null;
  broad_location_locality?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  location_precision?: string | null;
  location_source?: string | null;
  data_origin?: string | null;
  confidence_available?: boolean;
  sentiment: SentimentInfo;
  sensitive: boolean;
  identity_hiding: boolean;
  restricted: boolean;
  sla_days: number;
  sla_deadline?: string | null;
  was_disputed?: boolean;
  reopen_count?: number;
  last_actor: ActorType;
  trace_id?: string | null;
  trace_url?: string | null;
  langfuse_url?: string | null;
  master_row?: CategoryMasterItem | null;
  policy_decision?: {
    decision_id?: string;
    decision: PolicyDecisionType;
    rule_applied: string;
    rule_text?: string;
    confidence: ConfidenceBreakdown;
    reasoning: string;
    model?: string;
    flags?: Record<string, boolean>;
  } | null;
  rag_evidence: RagEvidencePack;
  before_photo_url?: string | null;
  after_photo_url?: string | null;
  ai_photo_check?: AiPhotoCheck | null;
  next_action?: CaseNextAction | null;
  attachments: CaseAttachment[];
  timeline: TimelineEvent[];
  created_at: string;
  updated_at?: string;
}

export type ReviewActionType =
  | 'accept-ai'
  | 'reroute'
  | 'request-info'
  | 'resolve'
  | 'escalate'
  | 'reveal-identity';

export interface IncidentMemberItem {
  ticket_id: string;
  citizen_pseudonym: string;
  language: string;
  preferred_channel?: string;
  link_type: string;
  dup_score: number;
  status: string;
  summary_en?: string;
  created_at?: string;
}

export interface IncidentCluster {
  incident_id: string;
  root_ticket_id?: string | null;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  location_id: string;
  location_label: string;
  centroid_lat?: number | null;
  centroid_lng?: number | null;
  member_count: number;
  unique_reporters: number;
  status: string;
  restricted: boolean;
  work_order_id?: string | null;
  priority_score: number;
  priority_band: PriorityBand;
  priority_factors: PriorityFactors;
  summary_en: string;
  is_chronic: boolean;
  first_reported_at?: string;
  last_reported_at?: string;
  members: IncidentMemberItem[];
}

export interface PredictiveBaseline {
  category_id: string;
  category: string;
  subcategory?: string;
  taluka?: string;
  department?: string;
  sample_size_n: number;
  p50_days: number;
  p75_days: number;
  p90_days: number;
  breach_rate: number;
  sla_days: number;
}

export type RiskBand = 'LOW' | 'WATCH' | 'HIGH' | 'CRITICAL' | string;

export interface RiskAssessmentItem {
  assessment_id: string;
  ticket_id: string;
  incident_id?: string | null;
  category?: string;
  department?: string;
  location?: string;
  risk: number;
  band: RiskBand;
  p_base: number;
  p_smooth: number;
  data_confidence: number;
  sample_size_n: number;
  low_data: boolean;
  basis_text: string;
  explanation: string;
  model?: string;
  sla_deadline?: string | null;
  created_at: string;
}

export interface SlaAlertItem {
  alert_id: string;
  ticket_id?: string | null;
  incident_id?: string | null;
  alert_type: string;
  level: string;
  state: string;
  title: string;
  message: string;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  snoozed_until?: string | null;
  created_at: string;
}

export interface BottleneckInsight {
  insight_id?: string;
  department?: string;
  category?: string;
  title: string;
  summary: string;
  recommendation?: string;
  breach_rate?: number;
  active_backlog?: number;
  model?: string;
  verified: false;
}

export interface ToolCallItem {
  call_id: string;
  tool: string;
  risk_tier: 'LOW' | 'MEDIUM' | 'HIGH' | string;
  idempotency_key: string;
  actor: ActorType;
  actor_id?: string | null;
  ticket_id?: string | null;
  status: string;
  params_redacted: Record<string, unknown>;
  result: Record<string, unknown>;
  trace_id?: string | null;
  created_at: string;
}

export interface ApprovalRequestItem {
  approval_id: string;
  call_id: string;
  tool: string;
  ticket_id?: string | null;
  requested_by: string;
  reasoning: string;
  params: Record<string, unknown>;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | string;
  decided_by?: string | null;
  decision_reason?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export interface OutboxEventItem {
  event_id: string;
  event_type: string;
  target_id?: string | null;
  target_url: string;
  channel: string;
  idempotency_key: string;
  status: 'PENDING' | 'SENT' | 'FAILED' | 'DLQ' | string;
  attempts: number;
  http_status?: number | null;
  last_error?: string | null;
  signature_header?: string | null;
  payload: Record<string, unknown>;
  created_at: string;
  sent_at?: string | null;
}

export interface WebhookTargetItem {
  target_id: string;
  name: string;
  department_id?: string | null;
  url: string;
  events: string[];
  mode: string;
  active: boolean;
  created_at?: string;
}

export interface ChannelMessageItem {
  message_id: string;
  ticket_id?: string | null;
  incident_id?: string | null;
  channel: 'EMAIL' | 'WHATSAPP' | 'SMS' | 'PUSH' | string;
  recipient: string;
  subject?: string;
  body: string;
  language?: string;
  status: string;
  provider_id?: string | null;
  restricted_redacted: boolean;
  created_at: string;
}

export interface DataAssetManifest {
  asset_name: string;
  filename: string;
  sha256: string;
  row_count: number;
  master_version: number;
  loaded_at?: string | null;
  quality_report: Record<string, unknown>;
}

export interface AssetsOverview {
  assets: DataAssetManifest[];
  live_counts: {
    departments: number;
    category_master: number;
    grievance_history: number;
  };
  vector_store: {
    mode?: string;
    collection?: string;
    points_count?: number;
    [key: string]: unknown;
  };
}

export interface GrievanceHistoryItem {
  grievance_id: string;
  complaint_text: string;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  broad_location_taluka: string;
  broad_location_locality: string;
  location_id: string;
  submission_date?: string | null;
  resolution_date?: string | null;
  resolution_days?: number | null;
  status: string;
  resolution_text: string;
  citizen_feedback: string;
  priority: string;
  sla_days: number;
  breached: boolean;
  sensitive: boolean;
  identity_hiding: boolean;
  resolution_actor: string;
  similarity_score?: number;
}

export interface AuditLogEntry {
  audit_id: string;
  actor: ActorType;
  actor_id?: string | null;
  agent?: string | null;
  model?: string | null;
  confidence?: number | null;
  timestamp: string;
  reasoning: string;
  action: string;
  ticket_id?: string | null;
  incident_id?: string | null;
  rule_applied?: string | null;
  tool?: string | null;
  input_hash?: string | null;
  output_ref?: string | null;
  trace_id?: string | null;
  prev_hash?: string | null;
  entry_hash?: string | null;
}

export interface TraceSpanNode {
  span_id?: string;
  name: string;
  actor?: ActorType;
  agent?: string | null;
  model?: string | null;
  confidence?: number | null;
  rule_applied?: string | null;
  reasoning?: string;
  timestamp: string;
  duration_ms?: number | null;
}

export interface TraceDirectoryItem {
  trace_id: string;
  ticket_id?: string | null;
  incident_id?: string | null;
  scenario?: string | null;
  language?: string | null;
  restricted?: boolean;
  is_public?: boolean;
  langfuse_url?: string | null;
  last_action?: string | null;
  created_at?: string | null;
  spans: TraceSpanNode[];
}

export interface PolicyConfigData {
  version: number;
  auto_resolve_confidence_min: number;
  human_review_confidence_below: number;
  rag_min_top_similarity: number;
  rag_min_supporting_cases: number;
  rag_min_resolution_rate: number;
  max_urgency_for_auto_resolve: string;
  auto_resolve_enabled: boolean;
  reopen_sla_days: number;
  dup_auto_link_threshold: number;
  dup_suggest_threshold: number;
  updated_by?: string;
  updated_at?: string;
}

export interface PolicyEvaluateResult {
  ticket_id: string;
  decision: PolicyDecisionType;
  rule_applied: string;
  rule_text?: string;
  confidence: ConfidenceBreakdown;
  reasoning: string;
  sensitive: boolean;
  identity_hiding: boolean;
  model?: string;
  verified: false;
}

export interface CreateDepartmentPayload {
  department_id?: string;
  department_name: string;
  service_scope: string;
  jurisdiction_type?: string;
  jurisdictions: string[];
  contact_email: string;
  initial_password?: string;
  contact_channel?: string;
  notes?: string;
  default_category?: {
    category: string;
    subcategory: string;
    sla_days: number;
    sensitive: boolean;
    identity_hiding: boolean;
    default_priority: string;
  };
}

export interface CreateDepartmentResponse {
  department: Department;
  department_user?: {
    user_id: string;
    email: string;
    role: string;
    department_id: string;
  };
  default_category?: CategoryMasterItem | null;
  email_delivery?: Record<string, unknown>;
  audit_id?: string;
}

export interface AgentKeyRoutingEntry {
  primary_env: string;
  primary_configured: boolean;
  groq_failover_keys: number;
  openrouter_backups: number;
}

export interface BackendHealth {
  status: string;
  app?: string;
  env?: string;
  database?: string;
  data_provenance?: {
    status?: string;
    is_synthetic?: boolean;
    provenance_documented?: boolean;
    provenance_verified?: boolean;
  };
  mongodb?: {
    configured?: boolean;
    reachable?: boolean;
  };
  vector_store?: {
    vector_db?: string;
    mode?: string;
    collection?: string;
    points_count?: number;
    embed_provider?: string;
  };
  langfuse?: {
    configured?: boolean;
    online?: boolean;
    host?: string;
  };
  llm?: {
    primary_provider?: string;
    groq_configured?: boolean;
    groq_unique_keys?: number;
    openrouter_configured?: boolean;
    openrouter_keys?: number;
    gemini_configured?: boolean;
    groq_llm_model?: string;
    groq_fallback_llm_model?: string;
    groq_stt_model?: string;
    faster_whisper_model?: string;
    openrouter_model?: string;
    mode?: string;
    agent_key_routing?: Record<string, AgentKeyRoutingEntry>;
    agent_usage_stats?: Record<string, number>;
  };
  counts?: {
    categories?: number;
    tickets?: number;
    incidents?: number;
  };
}
