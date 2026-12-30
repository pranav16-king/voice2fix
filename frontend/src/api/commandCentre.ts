import { apiClient } from './client';
import type {
  ActorType,
  AiPhotoCheck,
  ApprovalRequestItem,
  AssetsOverview,
  AuditLogEntry,
  BackendHealth,
  BottleneckInsight,
  CaseAttachment,
  CaseDetail,
  CategoryMasterItem,
  ChannelMessageItem,
  ConfidenceBreakdown,
  CreateDepartmentPayload,
  CreateDepartmentResponse,
  Department,
  GrievanceHistoryItem,
  IncidentCluster,
  IncidentMemberItem,
  OutboxEventItem,
  PolicyConfigData,
  PolicyEvaluateResult,
  PredictiveBaseline,
  PriorityBand,
  RagEvidencePack,
  RagPrecedent,
  ReviewActionType,
  ReviewQueueItem,
  RiskAssessmentItem,
  SlaAlertItem,
  TimelineEvent,
  ToolCallItem,
  TraceDirectoryItem,
  TraceSpanNode,
  WebhookTargetItem,
} from './types';

type AnyObj = Record<string, unknown>;

function asObj(val: unknown): AnyObj {
  return val && typeof val === 'object' && !Array.isArray(val) ? (val as AnyObj) : {};
}

function asArr(val: unknown): unknown[] {
  return Array.isArray(val) ? val : [];
}

function asStr(val: unknown, fallback = ''): string {
  if (typeof val === 'string') return val;
  if (typeof val === 'number' || typeof val === 'boolean') return String(val);
  return fallback;
}

function asNum(val: unknown, fallback = 0): number {
  if (typeof val === 'number' && !Number.isNaN(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const parsed = Number(val);
    if (!Number.isNaN(parsed)) return parsed;
  }
  return fallback;
}

function asOptNum(val: unknown): number | null {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const parsed = Number(val);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

function asBool(val: unknown, fallback = false): boolean {
  if (typeof val === 'boolean') return val;
  if (typeof val === 'string') {
    const up = val.trim().toUpperCase();
    if (up === 'TRUE' || up === 'YES' || up === 'Y' || up === '1') return true;
    if (up === 'FALSE' || up === 'NO' || up === 'N' || up === '0') return false;
  }
  return fallback;
}

function normActor(raw: unknown): ActorType {
  const s = asStr(raw, 'SYSTEM').toUpperCase();
  if (s === 'AI_SYSTEM' || s === 'HUMAN' || s === 'CITIZEN' || s === 'DEPARTMENT' || s === 'SYSTEM') {
    return s;
  }
  if (s.includes('AI')) return 'AI_SYSTEM';
  if (s.includes('DEPT')) return 'DEPARTMENT';
  if (s.includes('CITIZEN')) return 'CITIZEN';
  if (s.includes('OFFICER') || s.includes('ADMIN') || s.includes('SUPERVISOR')) return 'HUMAN';
  return 'SYSTEM';
}

function normPriorityBand(band: unknown, score: number): PriorityBand {
  const s = asStr(band).toUpperCase();
  if (s === 'CRITICAL' || s === 'HIGH' || s === 'MEDIUM' || s === 'LOW') return s;
  if (score >= 80) return 'CRITICAL';
  if (score >= 60) return 'HIGH';
  if (score >= 35) return 'MEDIUM';
  return 'LOW';
}

function extractList<T>(data: unknown, keys: string[]): T[] {
  if (Array.isArray(data)) return data as T[];
  const obj = asObj(data);
  for (const key of keys) {
    if (Array.isArray(obj[key])) return obj[key] as T[];
  }
  return [];
}

function normConfidence(
  raw: unknown,
  fallbackFinal: number | null = null,
): ConfidenceBreakdown {
  if (typeof raw === 'number' && Number.isFinite(raw)) {
    return { final: raw };
  }
  if (raw === null || raw === undefined) {
    return { final: fallbackFinal };
  }
  const obj = asObj(raw);
  const finalVal = asOptNum(obj.final ?? obj.confidence_final ?? obj.score) ?? fallbackFinal;
  return {
    intake: asOptNum(obj.intake) ?? undefined,
    rag: asOptNum(obj.rag) ?? undefined,
    category_match: asOptNum(obj.category_match) ?? undefined,
    final: finalVal,
  };
}

export function normReviewItem(raw: unknown): ReviewQueueItem {
  const r = asObj(raw);
  const policyObj = asObj(r.policy_decision);
  const priorityRaw = r.priority_score ?? asObj(r.priority).score;
  const priorityScore = asNum(priorityRaw, 0);
  const sentimentRaw = asObj(r.sentiment ?? r.sentiment_json);
  const confRaw = r.confidence ?? policyObj.confidence ?? r.confidence_json ?? r.confidence_final;
  const confidence = normConfidence(confRaw, asOptNum(r.confidence_final));
  const confidenceAvailable =
    r.confidence_available !== undefined
      ? asBool(r.confidence_available) && confidence.final !== null
      : confidence.final !== null;
  const rawHasPolicy = r.has_policy_decision == null ? undefined : asBool(r.has_policy_decision);
  const sensitive = asBool(r.sensitive);
  const identityHiding = asBool(r.identity_hiding);
  const restricted = asBool(r.restricted, sensitive || identityHiding);

  const base = {
    ticket_id: asStr(r.ticket_id ?? r.id),
    locality: asStr(r.locality ?? r.broad_location_locality),
    taluka: asStr(r.taluka ?? r.broad_location_taluka),
    latitude: asOptNum(r.latitude),
    longitude: asOptNum(r.longitude),
    location_precision: r.location_precision ? asStr(r.location_precision) : null,
    location_source: r.location_source ? asStr(r.location_source) : null,
    data_origin: r.data_origin ? asStr(r.data_origin) : null,
    confidence_available: confidenceAvailable,
    sla_paused: asBool(r.sla_paused),
    resolved_at: asStr(r.resolved_at),
    closed_at: asStr(r.closed_at),
    incident_id: r.incident_id ? asStr(r.incident_id) : null,
    category_id: asStr(r.category_id),
    category: asStr(r.category, 'Unclassified'),
    subcategory: asStr(r.subcategory),
    department_id: asStr(r.department_id),
    department: asStr(r.department ?? r.department_name, 'Unassigned'),
    status: asStr(r.status, 'UNKNOWN').toUpperCase(),
    urgency: asStr(r.urgency, 'UNKNOWN').toUpperCase(),
    priority_score: Math.round(priorityScore),
    priority_band: r.priority_band ?? asObj(r.priority).band
      ? normPriorityBand(r.priority_band ?? asObj(r.priority).band, priorityScore)
      : typeof priorityRaw === 'number'
        ? normPriorityBand(undefined, priorityScore)
        : 'UNKNOWN' as PriorityBand,
    priority_factors: asObj(r.priority_factors ?? r.priority_factors_json) as ReviewQueueItem['priority_factors'],
    issue_duration:
      r.issue_duration && typeof r.issue_duration === 'object'
        ? (r.issue_duration as ReviewQueueItem['issue_duration'])
        : null,
    duration_text: r.duration_text ? asStr(r.duration_text) : null,
    affected_people:
      r.affected_people && typeof r.affected_people === 'object'
        ? (r.affected_people as ReviewQueueItem['affected_people'])
        : null,
    affected_households:
      typeof r.affected_households === 'number' || typeof r.affected_households === 'string'
        ? r.affected_households
        : null,
    affected_households_unit: r.affected_households_unit ? asStr(r.affected_households_unit) : null,
    affected_scope: r.affected_scope ? asStr(r.affected_scope) : null,
    summary_en: asStr(r.summary_en ?? r.description_en ?? r.description, 'No summary available'),
    description: r.description ? asStr(r.description) : undefined,
    language: asStr(r.language, 'en'),
    location: asStr(r.location ?? r.location_label, 'Unknown'),
    location_id: r.location_id ? asStr(r.location_id) : undefined,
    sentiment: {
      label: asStr(sentimentRaw.label, 'UNKNOWN').toUpperCase(),
      score: asNum(sentimentRaw.score, 0),
      emotional_context: sentimentRaw.emotional_context ? asStr(sentimentRaw.emotional_context) : undefined,
      indicators: Array.isArray(sentimentRaw.indicators) ? sentimentRaw.indicators.map(String) : undefined,
      explanation: sentimentRaw.explanation ? asStr(sentimentRaw.explanation) : undefined,
      score_meaning: sentimentRaw.score_meaning ? asStr(sentimentRaw.score_meaning) : undefined,
      independent_of_priority: sentimentRaw.independent_of_priority !== undefined ? asBool(sentimentRaw.independent_of_priority) : undefined,
      verified: false as const,
    },
    decision: asStr(r.decision ?? policyObj.decision, 'UNAVAILABLE'),
    rule_applied: asStr(r.rule_applied ?? policyObj.rule_applied),
    rule_text: asStr(r.rule_text ?? policyObj.rule_text),
    policy_reasoning: asStr(r.policy_reasoning ?? r.reasoning ?? policyObj.reasoning),
    sensitive,
    identity_hiding: identityHiding,
    restricted,
    duplicate_count: asNum(r.duplicate_count ?? r.member_count ?? r.incident_member_count, 0),
    sla_days: asNum(r.sla_days, 0),
    sla_deadline: r.sla_deadline ? asStr(r.sla_deadline) : null,
    alert_level: r.alert_level ? asStr(r.alert_level) : null,
    risk_band: r.risk_band ? asStr(r.risk_band) : null,
    risk_score: r.risk_score !== undefined && r.risk_score !== null ? asNum(r.risk_score) : null,
    was_disputed: asBool(r.was_disputed),
    reopen_count: asNum(r.reopen_count, 0),
    last_actor: normActor(r.last_actor),
    trace_id: r.trace_id ? asStr(r.trace_id) : null,
    created_at: asStr(r.created_at),
    updated_at: r.updated_at ? asStr(r.updated_at) : undefined,
  };

  if (rawHasPolicy === true && confidence.final !== null) {
    return {
      ...base,
      has_policy_decision: true,
      confidence: { ...confidence, final: confidence.final },
    };
  }
  return {
    ...base,
    has_policy_decision: rawHasPolicy === undefined ? undefined : false,
    confidence,
  };
}

function normTimelineEvent(raw: unknown): TimelineEvent {
  const e = asObj(raw);
  return {
    event_id: asStr(e.event_id ?? e.id ?? `${e.ticket_id}-${e.created_at}`),
    ticket_id: asStr(e.ticket_id),
    incident_id: e.incident_id ? asStr(e.incident_id) : null,
    event_type: asStr(e.event_type ?? e.action, 'EVENT'),
    status_from: e.status_from ? asStr(e.status_from) : null,
    status_to: e.status_to ? asStr(e.status_to) : null,
    actor: normActor(e.actor),
    actor_id: e.actor_id ? asStr(e.actor_id) : null,
    actor_role: e.actor_role ? asStr(e.actor_role) : null,
    model: e.model ? asStr(e.model) : null,
    confidence: e.confidence !== undefined && e.confidence !== null ? asNum(e.confidence) : null,
    reasoning: asStr(e.reasoning ?? e.message),
    rule_applied: e.rule_applied ? asStr(e.rule_applied) : null,
    trace_id: e.trace_id ? asStr(e.trace_id) : null,
    created_at: asStr(e.created_at ?? e.timestamp, new Date().toISOString()),
  };
}

/* =========================================================
   1. Review Queue & Case Detail
   ========================================================= */

export async function fetchReviewQueue(params?: {
  filter?: string;
  q?: string;
  limit?: number;
}): Promise<ReviewQueueItem[]> {
  const { data } = await apiClient.get<unknown>('/review/queue', { params });
  const list = extractList<unknown>(data, ['queue', 'items', 'tickets', 'cases', 'results']);
  return list.map(normReviewItem);
}

export async function fetchOverviewTickets(since?: string) {
  const tickets = new Map<string, ReviewQueueItem>();
  let offset = 0;
  const limit = 500;
  while (true) {
    const { data } = await apiClient.get('/review/queue', {
      params: { created_since: since, offset, limit },
    });
    const rows = extractList<unknown>(data, ['queue', 'items', 'tickets']);
    for (const row of rows.map(normReviewItem)) tickets.set(row.ticket_id, row);
    const next = data?.next_offset;
    if (typeof next !== 'number' || next <= offset) {
      return { tickets: [...tickets.values()], limited: next === undefined && rows.length === limit };
    }
    offset = next;
  }
}

export async function fetchCaseDetail(ticketId: string): Promise<CaseDetail> {
  const { data } = await apiClient.get<unknown>(`/review/${encodeURIComponent(ticketId)}`);
  const root = asObj(data);
  const ticketObj = Object.keys(asObj(root.ticket)).length > 0 ? asObj(root.ticket) : root;
  const masterObj = asObj(root.master_row ?? root.category_master ?? ticketObj.master_row);
  const policyObj = asObj(root.policy_decision ?? ticketObj.policy_decision);
  const ragObj = asObj(root.rag_evidence ?? root.evidence_pack ?? ticketObj.rag_evidence);
  const workOrderObj = asObj(root.work_order ?? ticketObj.work_order);

  const priorityScore = asNum(ticketObj.priority_score, 50);
  const sensitive = asBool(ticketObj.sensitive ?? masterObj.sensitive);
  const identityHiding = asBool(ticketObj.identity_hiding ?? masterObj.identity_hiding);
  const restricted = asBool(ticketObj.restricted, sensitive || identityHiding);
  const sentimentRaw = asObj(ticketObj.sentiment ?? ticketObj.sentiment_json);

  const precedentsRaw = asArr(
    ragObj.precedents ?? ragObj.retrieved_cases ?? root.retrieved_cases ?? policyObj.retrieved_cases_json,
  );
  const precedents: RagPrecedent[] = precedentsRaw.map((p) => {
    const item = asObj(p);
    return {
      case_id: asStr(item.case_id ?? item.grievance_id),
      similarity_score: asNum(item.similarity_score ?? item.score, 0),
      category: asStr(item.category),
      subcategory: item.subcategory ? asStr(item.subcategory) : undefined,
      location: item.location ? asStr(item.location) : undefined,
      resolution_days:
        item.resolution_days !== undefined && item.resolution_days !== null
          ? asNum(item.resolution_days)
          : null,
      status: asStr(item.status, 'RESOLVED'),
      resolution_text: asStr(item.resolution_text ?? item.resolution_summary),
      citizen_feedback: item.citizen_feedback ? asStr(item.citizen_feedback) : null,
    };
  });

  const ragEvidence: RagEvidencePack = {
    evidence_id: ragObj.evidence_id ? asStr(ragObj.evidence_id) : undefined,
    precedents,
    median_days:
      ragObj.median_days !== undefined && ragObj.median_days !== null
        ? asNum(ragObj.median_days)
        : null,
    resolution_rate:
      ragObj.resolution_rate !== undefined && ragObj.resolution_rate !== null
        ? asNum(ragObj.resolution_rate)
        : null,
    top_similarity:
      ragObj.top_similarity !== undefined && ragObj.top_similarity !== null
        ? asNum(ragObj.top_similarity)
        : precedents[0]?.similarity_score ?? null,
    synthesis_note: ragObj.synthesis_note ? asStr(ragObj.synthesis_note) : undefined,
    disclaimer: asStr(
      ragObj.disclaimer,
      'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.',
    ),
    verified: false,
  };

  let timelineRaw = asArr(root.timeline ?? ticketObj.timeline);
  if (timelineRaw.length === 0) {
    try {
      const tlRes = await apiClient.get<unknown>(
        `/grievances/${encodeURIComponent(ticketId)}/timeline`,
      );
      timelineRaw = extractList<unknown>(tlRes.data, ['timeline', 'events', 'items']);
    } catch {
      timelineRaw = [];
    }
  }

  const attachmentsRaw = asArr(root.attachments ?? ticketObj.attachments);
  const attachments: CaseAttachment[] = attachmentsRaw.map((a) => {
    const obj = asObj(a);
    return {
      att_id: asStr(obj.att_id ?? obj.id),
      filename: asStr(obj.filename, 'attachment'),
      file_uri: asStr(obj.file_uri ?? obj.url),
      thumbnail_uri: obj.thumbnail_uri ? asStr(obj.thumbnail_uri) : null,
      content_type: obj.content_type ? asStr(obj.content_type) : undefined,
      vision_note: (obj.vision_note ?? obj.vision_note_json)
        ? ((obj.vision_note ?? obj.vision_note_json) as AiPhotoCheck)
        : null,
    };
  });

  const aiPhotoRaw = root.ai_photo_check ?? workOrderObj.ai_verification_json ?? ticketObj.ai_photo_check;
  const aiPhotoCheck: AiPhotoCheck | null =
    aiPhotoRaw && typeof aiPhotoRaw === 'object'
      ? {
          appears_resolved: (asStr(asObj(aiPhotoRaw).appears_resolved, 'unclear') as AiPhotoCheck['appears_resolved']),
          observations: asStr(asObj(aiPhotoRaw).observations),
          confidence: asNum(asObj(aiPhotoRaw).confidence, 0),
          model: asObj(aiPhotoRaw).model ? asStr(asObj(aiPhotoRaw).model) : undefined,
          verified: false,
          checked_at: asObj(aiPhotoRaw).checked_at ? asStr(asObj(aiPhotoRaw).checked_at) : undefined,
        }
      : null;
  const nextActionRaw = root.next_action ?? ticketObj.next_action;

  const revealedRaw = asObj(root.revealed_identity ?? ticketObj.revealed_identity);
  const hasRevealed = Object.keys(revealedRaw).length > 0;

  return {
    ticket_id: asStr(ticketObj.ticket_id, ticketId),
    incident_id: ticketObj.incident_id ? asStr(ticketObj.incident_id) : null,
    citizen_pseudonym: asStr(ticketObj.citizen_pseudonym, 'ANON-CITIZEN'),
    identity_masked: asBool(root.identity_masked ?? ticketObj.identity_masked, identityHiding && !hasRevealed),
    revealed_identity: hasRevealed
      ? {
          full_name: revealedRaw.full_name ? asStr(revealedRaw.full_name) : undefined,
          email: revealedRaw.email ? asStr(revealedRaw.email) : undefined,
          mobile_number: revealedRaw.mobile_number ? asStr(revealedRaw.mobile_number) : undefined,
          revealed_by: revealedRaw.revealed_by ? asStr(revealedRaw.revealed_by) : undefined,
          revealed_at: revealedRaw.revealed_at ? asStr(revealedRaw.revealed_at) : undefined,
          reason: revealedRaw.reason ? asStr(revealedRaw.reason) : undefined,
        }
      : null,
    category_id: asStr(ticketObj.category_id, asStr(masterObj.category_id, 'C000')),
    category: asStr(ticketObj.category, asStr(masterObj.category, 'General')),
    subcategory: asStr(ticketObj.subcategory, asStr(masterObj.subcategory)),
    department_id: asStr(ticketObj.department_id, asStr(masterObj.responsible_department_id)),
    department: asStr(ticketObj.department, asStr(masterObj.responsible_department, 'Unassigned')),
    assignee_id: ticketObj.assignee_id ? asStr(ticketObj.assignee_id) : null,
    status: asStr(ticketObj.status, 'OPEN').toUpperCase(),
    urgency: asStr(ticketObj.urgency, 'MEDIUM').toUpperCase(),
    priority_score: Math.round(priorityScore),
    priority_band: normPriorityBand(ticketObj.priority_band, priorityScore),
    priority_factors: asObj(ticketObj.priority_factors ?? ticketObj.priority_factors_json) as CaseDetail['priority_factors'],
    description_original: asStr(ticketObj.description ?? ticketObj.description_scrubbed),
    description_en: asStr(ticketObj.description_en ?? ticketObj.summary_en ?? ticketObj.description),
    summary_en: asStr(ticketObj.summary_en ?? ticketObj.description_en ?? ticketObj.description),
    ai_summary_unverified: true,
    language: asStr(ticketObj.language, 'en'),
    location: asStr(ticketObj.location, 'Nanded'),
    location_id: ticketObj.location_id ? asStr(ticketObj.location_id) : undefined,
    taluka: ticketObj.taluka ? asStr(ticketObj.taluka) : null,
    locality: ticketObj.locality ? asStr(ticketObj.locality) : null,
    broad_location_taluka: ticketObj.broad_location_taluka ? asStr(ticketObj.broad_location_taluka) : null,
    broad_location_locality: ticketObj.broad_location_locality ? asStr(ticketObj.broad_location_locality) : null,
    latitude: asOptNum(ticketObj.latitude),
    longitude: asOptNum(ticketObj.longitude),
    location_precision: ticketObj.location_precision ? asStr(ticketObj.location_precision) : null,
    location_source: ticketObj.location_source ? asStr(ticketObj.location_source) : null,
    data_origin: ticketObj.data_origin ? asStr(ticketObj.data_origin) : null,
    confidence_available:
      ticketObj.confidence_available !== undefined
        ? asBool(ticketObj.confidence_available)
        : Object.keys(policyObj).length > 0
          ? normConfidence(policyObj.confidence ?? policyObj.confidence_json ?? policyObj.confidence_final).final !== null
          : false,
    sentiment: {
      label: asStr(sentimentRaw.label, 'UNKNOWN').toUpperCase(),
      score: asNum(sentimentRaw.score, 0),
      emotional_context: sentimentRaw.emotional_context ? asStr(sentimentRaw.emotional_context) : undefined,
      indicators: Array.isArray(sentimentRaw.indicators) ? sentimentRaw.indicators.map(String) : undefined,
      explanation: sentimentRaw.explanation ? asStr(sentimentRaw.explanation) : undefined,
      score_meaning: sentimentRaw.score_meaning ? asStr(sentimentRaw.score_meaning) : undefined,
      independent_of_priority: sentimentRaw.independent_of_priority !== undefined ? asBool(sentimentRaw.independent_of_priority) : undefined,
      verified: false,
    },
    sensitive,
    identity_hiding: identityHiding,
    restricted,
    sla_days: asNum(ticketObj.sla_days, asNum(masterObj.sla_days, 5)),
    sla_deadline: ticketObj.sla_deadline ? asStr(ticketObj.sla_deadline) : null,
    was_disputed: asBool(ticketObj.was_disputed),
    reopen_count: asNum(ticketObj.reopen_count, 0),
    last_actor: normActor(ticketObj.last_actor),
    trace_id: ticketObj.trace_id ? asStr(ticketObj.trace_id) : null,
    trace_url: root.trace_url ?? ticketObj.trace_url ? asStr(root.trace_url ?? ticketObj.trace_url) : null,
    langfuse_url:
      root.langfuse_url ?? ticketObj.langfuse_url
        ? asStr(root.langfuse_url ?? ticketObj.langfuse_url)
        : null,
    master_row: Object.keys(masterObj).length > 0
      ? {
          category_id: asStr(masterObj.category_id, asStr(ticketObj.category_id)),
          category: asStr(masterObj.category, asStr(ticketObj.category)),
          subcategory: asStr(masterObj.subcategory, asStr(ticketObj.subcategory)),
          responsible_department_id: asStr(
            masterObj.responsible_department_id,
            asStr(ticketObj.department_id),
          ),
          responsible_department: asStr(
            masterObj.responsible_department,
            asStr(ticketObj.department),
          ),
          default_assignee: asStr(masterObj.default_assignee),
          sla_days: asNum(masterObj.sla_days, asNum(ticketObj.sla_days, 5)),
          sensitive: asBool(masterObj.sensitive, sensitive),
          identity_hiding: asBool(masterObj.identity_hiding, identityHiding),
          default_priority: asStr(masterObj.default_priority, 'MEDIUM'),
          auto_resolution_allowed: asBool(masterObj.auto_resolution_allowed, !sensitive),
          policy_note: asStr(masterObj.policy_note),
        }
      : null,
    policy_decision: Object.keys(policyObj).length > 0
      ? {
          decision_id: policyObj.decision_id ? asStr(policyObj.decision_id) : undefined,
          decision: asStr(policyObj.decision, 'HUMAN_REVIEW'),
          rule_applied: asStr(policyObj.rule_applied, 'R-05'),
          rule_text: policyObj.rule_text ? asStr(policyObj.rule_text) : undefined,
          confidence: normConfidence(policyObj.confidence ?? policyObj.confidence_json ?? policyObj.confidence_final),
          reasoning: asStr(policyObj.reasoning),
          model: policyObj.model ? asStr(policyObj.model) : undefined,
          flags: asObj(policyObj.flags ?? policyObj.flags_json) as Record<string, boolean>,
        }
      : null,
    rag_evidence: ragEvidence,
    before_photo_url:
      (ticketObj.before_photo_url ?? workOrderObj.before_photo_url)
        ? asStr(ticketObj.before_photo_url ?? workOrderObj.before_photo_url)
        : attachments[0]?.file_uri ?? null,
    after_photo_url:
      (ticketObj.after_photo_url ?? workOrderObj.after_photo_url)
        ? asStr(ticketObj.after_photo_url ?? workOrderObj.after_photo_url)
        : null,
    ai_photo_check: aiPhotoCheck,
    next_action: nextActionRaw && typeof nextActionRaw === 'object'
      ? (nextActionRaw as CaseDetail['next_action'])
      : null,
    attachments,
    timeline: timelineRaw.map(normTimelineEvent),
    created_at: asStr(ticketObj.created_at, new Date().toISOString()),
    updated_at: ticketObj.updated_at ? asStr(ticketObj.updated_at) : undefined,
  };
}

export async function performReviewAction(
  ticketId: string,
  action: ReviewActionType,
  payload: Record<string, unknown> = {},
): Promise<{ message: string; status?: string; revealed_identity?: CaseDetail['revealed_identity'] }> {
  const { data } = await apiClient.post<AnyObj>(
    `/review/${encodeURIComponent(ticketId)}/${action}`,
    payload,
  );
  return {
    message: asStr(data?.message, `Action ${action} completed`),
    status: data?.status ? asStr(data.status) : undefined,
    revealed_identity: (data?.revealed_identity ?? data?.identity) as CaseDetail['revealed_identity'],
  };
}

/* =========================================================
   2. Duplicate Groups & Incidents
   ========================================================= */

function normIncident(raw: unknown): IncidentCluster {
  const r = asObj(raw);
  const priorityScore = asNum(r.priority_score, 50);
  const membersRaw = asArr(r.members ?? r.tickets ?? r.incident_members);
  const members: IncidentMemberItem[] = membersRaw.map((m) => {
    const obj = asObj(m);
    return {
      ticket_id: asStr(obj.ticket_id),
      citizen_pseudonym: asStr(obj.citizen_pseudonym ?? obj.reporter_ref, 'ANON-CITIZEN'),
      language: asStr(obj.language, 'en'),
      preferred_channel: obj.preferred_channel ? asStr(obj.preferred_channel) : undefined,
      link_type: asStr(obj.link_type, 'CLUSTER'),
      dup_score: asNum(obj.dup_score, 1),
      status: asStr(obj.status, 'OPEN'),
      summary_en: obj.summary_en ? asStr(obj.summary_en) : undefined,
      created_at: obj.created_at ? asStr(obj.created_at) : undefined,
    };
  });

  return {
    incident_id: asStr(r.incident_id ?? r.id),
    root_ticket_id: r.root_ticket_id ? asStr(r.root_ticket_id) : null,
    category_id: asStr(r.category_id),
    category: asStr(r.category, 'General'),
    subcategory: asStr(r.subcategory),
    department_id: asStr(r.department_id),
    department: asStr(r.department, 'Unassigned'),
    location_id: asStr(r.location_id, 'UNKNOWN'),
    location_label: asStr(r.location_label ?? r.location, 'Nanded'),
    centroid_lat: r.centroid_lat !== undefined && r.centroid_lat !== null ? asNum(r.centroid_lat) : null,
    centroid_lng: r.centroid_lng !== undefined && r.centroid_lng !== null ? asNum(r.centroid_lng) : null,
    member_count: asNum(r.member_count, members.length || 1),
    unique_reporters: asNum(r.unique_reporters, members.length || 1),
    status: asStr(r.status, 'RECEIVED').toUpperCase(),
    restricted: asBool(r.restricted),
    work_order_id: r.work_order_id ? asStr(r.work_order_id) : null,
    priority_score: Math.round(priorityScore),
    priority_band: normPriorityBand(r.priority_band, priorityScore),
    priority_factors: {
      ...(asObj(r.priority_factors ?? r.priority_factors_json) as IncidentCluster['priority_factors']),
      excludes_group_count: true,
    },
    summary_en: asStr(r.summary_en),
    is_chronic: asBool(r.is_chronic),
    first_reported_at: r.first_reported_at ? asStr(r.first_reported_at) : undefined,
    last_reported_at: r.last_reported_at ? asStr(r.last_reported_at) : undefined,
    members,
  };
}

export async function fetchIncidents(params?: {
  category?: string;
  department_id?: string;
  chronic?: boolean;
}): Promise<IncidentCluster[]> {
  const { data } = await apiClient.get<unknown>('/incidents', { params });
  const list = extractList<unknown>(data, ['incidents', 'items', 'clusters', 'results']);
  return list.map(normIncident);
}

export async function fetchIncidentDetail(incidentId: string): Promise<IncidentCluster> {
  const { data } = await apiClient.get<unknown>(`/incidents/${encodeURIComponent(incidentId)}`);
  const obj = asObj(data);
  const target = Object.keys(asObj(obj.incident)).length > 0 ? obj.incident : obj;
  const incident = normIncident(target);
  if (incident.members.length === 0 && Array.isArray(obj.members)) {
    incident.members = normIncident({ ...asObj(target), members: obj.members }).members;
  }
  return incident;
}

export interface IncidentLedgerEntry {
  ledger_id: string;
  ticket_id: string;
  event: string;
  channel: string;
  recipient: string;
  status: string;
  attempts: number;
  created_at: string | null;
}

export async function fetchIncidentLedger(incidentId: string): Promise<IncidentLedgerEntry[]> {
  const { data } = await apiClient.get<{ ledger?: IncidentLedgerEntry[] }>(
    `/incidents/${encodeURIComponent(incidentId)}/ledger`,
  );
  return Array.isArray(data?.ledger) ? data.ledger : [];
}

export async function splitIncidentMember(
  incidentId: string,
  payload: { ticket_id: string; reason: string },
): Promise<{ message: string; new_incident_id?: string }> {
  const { data } = await apiClient.post<AnyObj>(
    `/incidents/${encodeURIComponent(incidentId)}/split`,
    payload,
  );
  return {
    message: asStr(data?.message, `Ticket ${payload.ticket_id} unlinked into its own incident`),
    new_incident_id: data?.new_incident_id ? asStr(data.new_incident_id) : undefined,
  };
}

export async function notifyAllIncidentMembers(
  incidentId: string,
  payload: { message: string; channel?: string },
): Promise<{ message: string; notified_count?: number }> {
  const { data } = await apiClient.post<AnyObj>(
    `/incidents/${encodeURIComponent(incidentId)}/notify-all`,
    payload,
  );
  return {
    message: asStr(data?.message, 'Notification dispatched to all linked citizens'),
    notified_count: data?.notified_count !== undefined ? asNum(data.notified_count) : undefined,
  };
}

/* =========================================================
   3. Predictive SLA, Risk & Bottlenecks
   ========================================================= */

export async function triggerPredictiveScan(): Promise<{ message: string; scanned_count?: number; alerts_created?: number }> {
  const { data } = await apiClient.post<AnyObj>('/predict/scan', {});
  return {
    message: asStr(data?.message, 'Predictive SLA scan completed'),
    scanned_count: data?.scanned_count !== undefined ? asNum(data.scanned_count) : undefined,
    alerts_created: data?.alerts_created !== undefined ? asNum(data.alerts_created) : undefined,
  };
}

export async function fetchPredictiveRisk(): Promise<{
  risks: RiskAssessmentItem[];
  baselines: PredictiveBaseline[];
}> {
  const { data } = await apiClient.get<unknown>('/predict/risk');
  const obj = asObj(data);
  const rawRisks = extractList<unknown>(data, ['risks', 'assessments', 'items', 'queue']);
  const rawBaselines = asArr(obj.baselines ?? obj.empirical_baselines);

  const risks: RiskAssessmentItem[] = rawRisks.map((r) => {
    const item = asObj(r);
    return {
      assessment_id: asStr(item.assessment_id ?? item.id ?? item.ticket_id),
      ticket_id: asStr(item.ticket_id),
      incident_id: item.incident_id ? asStr(item.incident_id) : null,
      category: item.category ? asStr(item.category) : undefined,
      department: item.department ? asStr(item.department) : undefined,
      location: item.location ? asStr(item.location) : undefined,
      risk: asNum(item.risk ?? item.breach_probability, 0),
      band: asStr(item.band, 'LOW').toUpperCase(),
      p_base: asNum(item.p_base, 0),
      p_smooth: asNum(item.p_smooth, 0),
      data_confidence: asNum(item.data_confidence, 0),
      sample_size_n: asNum(item.sample_size_n, 0),
      low_data: asBool(item.low_data),
      basis_text: asStr(item.basis_text),
      explanation: asStr(item.explanation),
      model: item.model ? asStr(item.model) : undefined,
      sla_deadline: item.sla_deadline ? asStr(item.sla_deadline) : null,
      created_at: asStr(item.created_at, new Date().toISOString()),
    };
  });

  const baselines: PredictiveBaseline[] = rawBaselines.map((b) => {
    const item = asObj(b);
    return {
      category_id: asStr(item.category_id),
      category: asStr(item.category, 'General'),
      subcategory: item.subcategory ? asStr(item.subcategory) : undefined,
      taluka: item.taluka ? asStr(item.taluka) : undefined,
      department: item.department ? asStr(item.department) : undefined,
      sample_size_n: asNum(item.sample_size_n ?? item.n, 0),
      p50_days: asNum(item.p50_days ?? item.p50, 0),
      p75_days: asNum(item.p75_days ?? item.p75, 0),
      p90_days: asNum(item.p90_days ?? item.p90, 0),
      breach_rate: asNum(item.breach_rate, 0),
      sla_days: asNum(item.sla_days, 5),
    };
  });

  return { risks, baselines };
}

export async function fetchAlerts(params?: { state?: string; level?: string }): Promise<SlaAlertItem[]> {
  const { data } = await apiClient.get<unknown>('/alerts', { params });
  const list = extractList<unknown>(data, ['alerts', 'items', 'results']);
  return list.map((a) => {
    const item = asObj(a);
    return {
      alert_id: asStr(item.alert_id ?? item.id),
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      incident_id: item.incident_id ? asStr(item.incident_id) : null,
      alert_type: asStr(item.alert_type, 'SLA_RISK'),
      level: asStr(item.level, 'L1'),
      state: asStr(item.state, 'OPEN').toUpperCase(),
      title: asStr(item.title, 'SLA Breach Risk Alert'),
      message: asStr(item.message),
      acknowledged_by: item.acknowledged_by ? asStr(item.acknowledged_by) : null,
      acknowledged_at: item.acknowledged_at ? asStr(item.acknowledged_at) : null,
      snoozed_until: item.snoozed_until ? asStr(item.snoozed_until) : null,
      created_at: asStr(item.created_at, new Date().toISOString()),
    };
  });
}

export async function actOnAlert(
  alertId: string,
  action: 'ack' | 'snooze' | 'dismiss' | 'escalate',
  payload: Record<string, unknown> = {},
): Promise<{ message: string; state?: string }> {
  const { data } = await apiClient.post<AnyObj>(
    `/alerts/${encodeURIComponent(alertId)}/${action}`,
    payload,
  );
  return {
    message: asStr(data?.message, `Alert ${action} succeeded`),
    state: data?.state ? asStr(data.state) : undefined,
  };
}

export async function fetchBottleneckInsights(): Promise<BottleneckInsight[]> {
  const { data } = await apiClient.get<unknown>('/insights/bottlenecks');
  const list = extractList<unknown>(data, ['insights', 'bottlenecks', 'items', 'results']);
  return list.map((i) => {
    const item = asObj(i);
    return {
      insight_id: item.insight_id ? asStr(item.insight_id) : undefined,
      department: item.department ? asStr(item.department) : undefined,
      category: item.category ? asStr(item.category) : undefined,
      title: asStr(item.title ?? item.department ?? 'Department Bottleneck'),
      summary: asStr(item.summary ?? item.explanation ?? item.insight),
      recommendation: item.recommendation ? asStr(item.recommendation) : undefined,
      breach_rate: item.breach_rate !== undefined ? asNum(item.breach_rate) : undefined,
      active_backlog: item.active_backlog !== undefined ? asNum(item.active_backlog) : undefined,
      model: item.model ? asStr(item.model) : undefined,
      verified: false,
    };
  });
}

/* =========================================================
   4. Actions, Approvals, Outbox, Webhooks & Channels
   ========================================================= */

export async function fetchToolCalls(params?: { ticket_id?: string }): Promise<ToolCallItem[]> {
  const { data } = await apiClient.get<unknown>('/tool-calls', { params });
  const list = extractList<unknown>(data, ['tool_calls', 'calls', 'items']);
  return list.map((c) => {
    const item = asObj(c);
    return {
      call_id: asStr(item.call_id ?? item.id),
      tool: asStr(item.tool),
      risk_tier: asStr(item.risk_tier, 'LOW').toUpperCase(),
      idempotency_key: asStr(item.idempotency_key),
      actor: normActor(item.actor),
      actor_id: item.actor_id ? asStr(item.actor_id) : null,
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      status: asStr(item.status, 'EXECUTED').toUpperCase(),
      params_redacted: asObj(item.params_redacted ?? item.params_redacted_json),
      result: asObj(item.result ?? item.result_json),
      trace_id: item.trace_id ? asStr(item.trace_id) : null,
      created_at: asStr(item.created_at, new Date().toISOString()),
    };
  });
}

export async function fetchApprovals(): Promise<ApprovalRequestItem[]> {
  const { data } = await apiClient.get<unknown>('/approvals');
  const list = extractList<unknown>(data, ['approvals', 'requests', 'items']);
  return list.map((a) => {
    const item = asObj(a);
    return {
      approval_id: asStr(item.approval_id ?? item.id),
      call_id: asStr(item.call_id),
      tool: asStr(item.tool),
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      requested_by: asStr(item.requested_by, 'AI_SYSTEM'),
      reasoning: asStr(item.reasoning),
      params: asObj(item.params ?? item.params_json),
      status: asStr(item.status, 'PENDING').toUpperCase(),
      decided_by: item.decided_by ? asStr(item.decided_by) : null,
      decision_reason: item.decision_reason ? asStr(item.decision_reason) : null,
      decided_at: item.decided_at ? asStr(item.decided_at) : null,
      created_at: asStr(item.created_at, new Date().toISOString()),
    };
  });
}

export async function decideApproval(
  approvalId: string,
  decision: 'approve' | 'reject',
  reason?: string,
): Promise<{ message: string }> {
  const { data } = await apiClient.post<AnyObj>(
    `/approvals/${encodeURIComponent(approvalId)}/${decision}`,
    { reason: reason ?? '' },
  );
  return { message: asStr(data?.message, `Approval ${decision}d`) };
}

export async function fetchOutbox(params?: { status?: string }): Promise<OutboxEventItem[]> {
  const { data } = await apiClient.get<unknown>('/outbox', { params });
  const list = extractList<unknown>(data, ['outbox', 'events', 'items']);
  return list.map((e) => {
    const item = asObj(e);
    return {
      event_id: asStr(item.event_id ?? item.id),
      event_type: asStr(item.event_type),
      target_id: item.target_id ? asStr(item.target_id) : null,
      target_url: asStr(item.target_url),
      channel: asStr(item.channel, 'WEBHOOK').toUpperCase(),
      idempotency_key: asStr(item.idempotency_key),
      status: asStr(item.status, 'PENDING').toUpperCase(),
      attempts: asNum(item.attempts, 0),
      http_status: item.http_status !== undefined && item.http_status !== null ? asNum(item.http_status) : null,
      last_error: item.last_error ? asStr(item.last_error) : null,
      signature_header: item.signature_header ? asStr(item.signature_header) : null,
      payload: asObj(item.payload ?? item.payload_json),
      created_at: asStr(item.created_at, new Date().toISOString()),
      sent_at: item.sent_at ? asStr(item.sent_at) : null,
    };
  });
}

export async function replayOutboxEvent(eventId: string): Promise<{ message: string }> {
  const { data } = await apiClient.post<AnyObj>(`/outbox/${encodeURIComponent(eventId)}/replay`, {});
  return { message: asStr(data?.message, `Outbox event ${eventId} replayed`) };
}

export async function fetchWebhookTargets(): Promise<WebhookTargetItem[]> {
  const { data } = await apiClient.get<unknown>('/webhooks/targets');
  const list = extractList<unknown>(data, ['targets', 'webhooks', 'items']);
  return list.map((w) => {
    const item = asObj(w);
    return {
      target_id: asStr(item.target_id ?? item.id),
      name: asStr(item.name),
      department_id: item.department_id ? asStr(item.department_id) : null,
      url: asStr(item.url),
      events: asArr(item.events ?? item.events_json).map((x) => asStr(x)),
      mode: asStr(item.mode, 'MOCK'),
      active: asBool(item.active, true),
      created_at: item.created_at ? asStr(item.created_at) : undefined,
    };
  });
}

export async function createWebhookTarget(payload: {
  name: string;
  department_id?: string;
  url: string;
  events: string[];
  mode?: string;
}): Promise<WebhookTargetItem> {
  const { data } = await apiClient.post<AnyObj>('/webhooks/targets', payload);
  const target = asObj(data?.target ?? data);
  return {
    target_id: asStr(target.target_id ?? target.id),
    name: asStr(target.name, payload.name),
    department_id: target.department_id ? asStr(target.department_id) : payload.department_id ?? null,
    url: asStr(target.url, payload.url),
    events: asArr(target.events ?? target.events_json).map((x) => asStr(x)),
    mode: asStr(target.mode, payload.mode ?? 'MOCK'),
    active: asBool(target.active, true),
  };
}

export async function testWebhookTarget(targetId: string): Promise<{ message: string; http_status?: number }> {
  const { data } = await apiClient.post<AnyObj>(
    `/webhooks/targets/${encodeURIComponent(targetId)}/test`,
    {},
  );
  return {
    message: asStr(data?.message, 'Test webhook dispatched'),
    http_status: data?.http_status !== undefined ? asNum(data.http_status) : undefined,
  };
}

export async function fetchChannelMessages(params?: { channel?: string }): Promise<ChannelMessageItem[]> {
  const { data } = await apiClient.get<unknown>('/channels/messages', { params });
  const list = extractList<unknown>(data, ['messages', 'notifications', 'items']);
  return list.map((m) => {
    const item = asObj(m);
    return {
      message_id: asStr(item.message_id ?? item.notification_id ?? item.id),
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      incident_id: item.incident_id ? asStr(item.incident_id) : null,
      channel: asStr(item.channel, 'EMAIL').toUpperCase(),
      recipient: asStr(item.recipient),
      subject: item.subject ? asStr(item.subject) : undefined,
      body: asStr(item.body),
      language: item.language ? asStr(item.language) : undefined,
      status: asStr(item.status, 'SENT').toUpperCase(),
      provider_id: item.provider_id ? asStr(item.provider_id) : null,
      restricted_redacted: asBool(item.restricted_redacted),
      created_at: asStr(item.created_at, new Date().toISOString()),
    };
  });
}

/* =========================================================
   5. Departments, Categories, History & Data Assets
   ========================================================= */

export async function fetchAssetsManifest(): Promise<AssetsOverview> {
  const { data } = await apiClient.get<AnyObj>('/assets');
  const assetsRaw = asArr(data?.assets);
  return {
    assets: assetsRaw.map((a) => {
      const item = asObj(a);
      return {
        asset_name: asStr(item.asset_name),
        filename: asStr(item.filename),
        sha256: asStr(item.sha256),
        row_count: asNum(item.row_count, 0),
        master_version: asNum(item.master_version, 1),
        loaded_at: item.loaded_at ? asStr(item.loaded_at) : null,
        quality_report: asObj(item.quality_report),
      };
    }),
    live_counts: {
      departments: asNum(asObj(data?.live_counts).departments, 0),
      category_master: asNum(asObj(data?.live_counts).category_master, 0),
      grievance_history: asNum(asObj(data?.live_counts).grievance_history, 0),
    },
    vector_store: asObj(data?.vector_store),
  };
}

export async function fetchMasterCategories(params?: {
  department_id?: string;
  sensitive?: boolean;
}): Promise<CategoryMasterItem[]> {
  const { data } = await apiClient.get<unknown>('/master/categories', { params });
  const list = extractList<unknown>(data, ['categories', 'items']);
  return list.map((c) => {
    const item = asObj(c);
    return {
      category_id: asStr(item.category_id),
      category: asStr(item.category),
      subcategory: asStr(item.subcategory),
      responsible_department_id: asStr(item.responsible_department_id),
      responsible_department: asStr(item.responsible_department),
      default_assignee: asStr(item.default_assignee),
      sla_days: asNum(item.sla_days, 5),
      sensitive: asBool(item.sensitive),
      identity_hiding: asBool(item.identity_hiding),
      default_priority: asStr(item.default_priority, 'MEDIUM'),
      auto_resolution_allowed: asBool(item.auto_resolution_allowed, true),
      policy_note: asStr(item.policy_note),
      master_version: item.master_version !== undefined ? asNum(item.master_version) : 1,
    };
  });
}

export async function fetchDirectoryDepartments(activeOnly = true): Promise<Department[]> {
  const { data } = await apiClient.get<unknown>('/directory/departments', {
    params: { active_only: activeOnly },
  });
  const list = extractList<unknown>(data, ['departments', 'items']);
  return list.map((d) => {
    const item = asObj(d);
    return {
      department_id: asStr(item.department_id ?? item.id),
      department_name: asStr(item.department_name ?? item.name),
      service_scope: asStr(item.service_scope),
      jurisdiction_type: asStr(item.jurisdiction_type, 'District-wide'),
      jurisdiction_mapping: asStr(item.jurisdiction_mapping),
      contact_email: asStr(item.contact_email ?? item.email),
      contact_channel: asStr(item.contact_channel, 'Email + Webhook'),
      mock_webhook_id: asStr(item.mock_webhook_id),
      is_real_contact: item.is_real_contact as boolean | string | undefined,
      notes: item.notes ? asStr(item.notes) : undefined,
      active_tickets_count:
        item.active_tickets_count !== undefined ? asNum(item.active_tickets_count) : undefined,
      open_workorders_count:
        item.open_workorders_count !== undefined ? asNum(item.open_workorders_count) : undefined,
    };
  });
}

export async function createDirectoryDepartment(
  payload: CreateDepartmentPayload,
): Promise<CreateDepartmentResponse> {
  const { data } = await apiClient.post<AnyObj>('/directory/departments', payload);
  const deptObj = asObj(data?.department ?? data);
  return {
    department: {
      department_id: asStr(deptObj.department_id),
      department_name: asStr(deptObj.department_name, payload.department_name),
      service_scope: asStr(deptObj.service_scope, payload.service_scope),
      jurisdiction_type: asStr(deptObj.jurisdiction_type, payload.jurisdiction_type ?? 'District-wide'),
      jurisdiction_mapping: asStr(deptObj.jurisdiction_mapping),
      contact_email: asStr(deptObj.contact_email, payload.contact_email),
      contact_channel: asStr(deptObj.contact_channel, 'Email + Webhook'),
      mock_webhook_id: asStr(deptObj.mock_webhook_id),
      is_real_contact: deptObj.is_real_contact as boolean | undefined,
      notes: deptObj.notes ? asStr(deptObj.notes) : undefined,
    },
    department_user: data?.department_user as CreateDepartmentResponse['department_user'],
    default_category: data?.default_category as CategoryMasterItem | null | undefined,
    email_delivery: data?.email_delivery as Record<string, unknown> | undefined,
    audit_id: data?.audit_id ? asStr(data.audit_id) : undefined,
  };
}

export async function updateDirectoryDepartmentEmail(
  deptId: string,
  contactEmail: string,
): Promise<{ department: Department; email_delivery?: Record<string, unknown>; audit_id?: string }> {
  const { data } = await apiClient.put<AnyObj>(
    `/directory/departments/${encodeURIComponent(deptId)}/email`,
    { contact_email: contactEmail },
  );
  const deptObj = asObj(data?.department ?? data);
  return {
    department: {
      department_id: asStr(deptObj.department_id, deptId),
      department_name: asStr(deptObj.department_name),
      service_scope: asStr(deptObj.service_scope),
      jurisdiction_type: asStr(deptObj.jurisdiction_type, 'District-wide'),
      jurisdiction_mapping: asStr(deptObj.jurisdiction_mapping),
      contact_email: asStr(deptObj.contact_email, contactEmail),
      contact_channel: asStr(deptObj.contact_channel, 'Email + Webhook'),
      mock_webhook_id: asStr(deptObj.mock_webhook_id),
      is_real_contact: deptObj.is_real_contact as boolean | undefined,
      notes: deptObj.notes ? asStr(deptObj.notes) : undefined,
    },
    email_delivery: data?.email_delivery as Record<string, unknown> | undefined,
    audit_id: data?.audit_id ? asStr(data.audit_id) : undefined,
  };
}

export async function searchGrievanceHistory(params?: {
  q?: string;
  category?: string;
  taluka?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<{ total: number; mode: string; results: GrievanceHistoryItem[] }> {
  const { data } = await apiClient.get<AnyObj>('/history/search', { params });
  const resultsRaw = extractList<unknown>(data, ['results', 'items']);
  return {
    total: asNum(data?.total, resultsRaw.length),
    mode: asStr(data?.mode, 'mongodb_atlas'),
    results: resultsRaw.map((r) => {
      const item = asObj(r);
      return {
        grievance_id: asStr(item.grievance_id ?? item.case_id),
        complaint_text: asStr(item.complaint_text ?? item.text_scrubbed),
        category_id: asStr(item.category_id),
        category: asStr(item.category),
        subcategory: asStr(item.subcategory),
        department_id: asStr(item.department_id),
        broad_location_taluka: asStr(item.broad_location_taluka),
        broad_location_locality: asStr(item.broad_location_locality),
        location_id: asStr(item.location_id),
        submission_date: item.submission_date ? asStr(item.submission_date) : null,
        resolution_date: item.resolution_date ? asStr(item.resolution_date) : null,
        resolution_days:
          item.resolution_days !== undefined && item.resolution_days !== null
            ? asNum(item.resolution_days)
            : null,
        status: asStr(item.status),
        resolution_text: asStr(item.resolution_text),
        citizen_feedback: asStr(item.citizen_feedback),
        priority: asStr(item.priority, 'MEDIUM'),
        sla_days: asNum(item.sla_days, 5),
        breached: asBool(item.breached),
        sensitive: asBool(item.sensitive),
        identity_hiding: asBool(item.identity_hiding),
        resolution_actor: asStr(item.resolution_actor),
        similarity_score:
          item.similarity_score !== undefined ? asNum(item.similarity_score) : undefined,
      };
    }),
  };
}

/* =========================================================
   6. Audit, Traces & Policy Config
   ========================================================= */

export async function fetchAuditLogs(params?: {
  actor?: string;
  ticket?: string;
  ticket_id?: string;
  agent?: string;
  limit?: number;
}): Promise<AuditLogEntry[]> {
  const { data } = await apiClient.get<unknown>('/audit', { params });
  const list = extractList<unknown>(data, ['audit', 'entries', 'logs', 'items']);
  return list.map((row) => {
    const item = asObj(row);
    return {
      audit_id: asStr(item.audit_id ?? item.id),
      actor: normActor(item.actor),
      actor_id: item.actor_id ? asStr(item.actor_id) : null,
      agent: item.agent ? asStr(item.agent) : null,
      model: item.model ? asStr(item.model) : null,
      confidence:
        item.confidence !== undefined && item.confidence !== null
          ? asNum(item.confidence)
          : null,
      timestamp: asStr(item.timestamp ?? item.created_at, new Date().toISOString()),
      reasoning: asStr(item.reasoning),
      action: asStr(item.action),
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      incident_id: item.incident_id ? asStr(item.incident_id) : null,
      rule_applied: item.rule_applied ? asStr(item.rule_applied) : null,
      tool: item.tool ? asStr(item.tool) : null,
      input_hash: item.input_hash ? asStr(item.input_hash) : null,
      output_ref: item.output_ref ? asStr(item.output_ref) : null,
      trace_id: item.trace_id ? asStr(item.trace_id) : null,
      prev_hash: item.prev_hash ? asStr(item.prev_hash) : null,
      entry_hash: item.entry_hash ? asStr(item.entry_hash) : null,
    };
  });
}

export async function fetchTraces(params?: { ticket_id?: string }): Promise<TraceDirectoryItem[]> {
  const { data } = await apiClient.get<unknown>('/traces', { params });
  const list = extractList<unknown>(data, ['traces', 'items', 'results']);
  return list.map((t) => {
    const item = asObj(t);
    const spansRaw = asArr(item.spans ?? item.fallback_spans ?? item.timeline);
    const spans: TraceSpanNode[] = spansRaw.map((s) => {
      const sp = asObj(s);
      return {
        span_id: sp.span_id ? asStr(sp.span_id) : undefined,
        name: asStr(sp.name ?? sp.action ?? sp.agent, 'span'),
        actor: sp.actor ? normActor(sp.actor) : undefined,
        agent: sp.agent ? asStr(sp.agent) : null,
        model: sp.model ? asStr(sp.model) : null,
        confidence:
          sp.confidence !== undefined && sp.confidence !== null ? asNum(sp.confidence) : null,
        rule_applied: sp.rule_applied ? asStr(sp.rule_applied) : null,
        reasoning: sp.reasoning ? asStr(sp.reasoning) : undefined,
        timestamp: asStr(sp.timestamp ?? sp.created_at, new Date().toISOString()),
        duration_ms:
          sp.duration_ms !== undefined && sp.duration_ms !== null ? asNum(sp.duration_ms) : null,
      };
    });

    return {
      trace_id: asStr(item.trace_id),
      ticket_id: item.ticket_id ? asStr(item.ticket_id) : null,
      incident_id: item.incident_id ? asStr(item.incident_id) : null,
      scenario: item.scenario ? asStr(item.scenario) : null,
      language: item.language ? asStr(item.language) : null,
      restricted: asBool(item.restricted),
      is_public: asBool(item.is_public, Boolean(item.langfuse_url)),
      langfuse_url: item.langfuse_url ?? item.trace_url ? asStr(item.langfuse_url ?? item.trace_url) : null,
      last_action: item.last_action ? asStr(item.last_action) : null,
      created_at: item.created_at ? asStr(item.created_at) : undefined,
      spans,
    };
  });
}

export async function fetchPolicyConfig(): Promise<PolicyConfigData> {
  const { data } = await apiClient.get<AnyObj>('/policy/config');
  const c = asObj(data?.config ?? data);
  const extra = asObj(c.config_json ?? c.thresholds);
  return {
    version: asNum(c.version, 1),
    auto_resolve_confidence_min: asNum(
      c.auto_resolve_confidence_min ?? c.auto_resolve_confidence,
      0.85,
    ),
    human_review_confidence_below: asNum(
      c.human_review_confidence_below ?? c.human_review_floor,
      0.60,
    ),
    rag_min_top_similarity: asNum(
      c.rag_min_top_similarity ?? c.rag_min_similarity,
      0.78,
    ),
    rag_min_supporting_cases: asNum(c.rag_min_supporting_cases, 2),
    rag_min_resolution_rate: asNum(c.rag_min_resolution_rate, 0.70),
    max_urgency_for_auto_resolve: asStr(c.max_urgency_for_auto_resolve, 'MEDIUM'),
    auto_resolve_enabled: asBool(c.auto_resolve_enabled, true),
    reopen_sla_days: asNum(c.reopen_sla_days, 2),
    dup_auto_link_threshold: asNum(
      c.dup_auto_link_threshold ?? extra.dup_auto_link_threshold,
      0.85,
    ),
    dup_suggest_threshold: asNum(
      c.dup_suggest_threshold ?? extra.dup_suggest_threshold,
      0.65,
    ),
    updated_by: c.updated_by ? asStr(c.updated_by) : undefined,
    updated_at: c.updated_at ?? c.created_at ? asStr(c.updated_at ?? c.created_at) : undefined,
  };
}

export async function updatePolicyConfig(
  payload: Partial<PolicyConfigData>,
): Promise<PolicyConfigData> {
  const { data } = await apiClient.put<AnyObj>('/policy/config', payload);
  const c = asObj(data?.config ?? data);
  const extra = asObj(c.config_json ?? c.thresholds);
  return {
    version: asNum(c.version, (payload.version ?? 1) + 1),
    auto_resolve_confidence_min: asNum(
      c.auto_resolve_confidence_min ?? payload.auto_resolve_confidence_min,
      0.85,
    ),
    human_review_confidence_below: asNum(
      c.human_review_confidence_below ?? payload.human_review_confidence_below,
      0.60,
    ),
    rag_min_top_similarity: asNum(
      c.rag_min_top_similarity ?? payload.rag_min_top_similarity,
      0.78,
    ),
    rag_min_supporting_cases: asNum(
      c.rag_min_supporting_cases ?? payload.rag_min_supporting_cases,
      2,
    ),
    rag_min_resolution_rate: asNum(
      c.rag_min_resolution_rate ?? payload.rag_min_resolution_rate,
      0.70,
    ),
    max_urgency_for_auto_resolve: asStr(
      c.max_urgency_for_auto_resolve ?? payload.max_urgency_for_auto_resolve,
      'MEDIUM',
    ),
    auto_resolve_enabled: asBool(c.auto_resolve_enabled, payload.auto_resolve_enabled ?? true),
    reopen_sla_days: asNum(c.reopen_sla_days ?? payload.reopen_sla_days, 2),
    dup_auto_link_threshold: asNum(
      c.dup_auto_link_threshold ?? extra.dup_auto_link_threshold ?? payload.dup_auto_link_threshold,
      0.85,
    ),
    dup_suggest_threshold: asNum(
      c.dup_suggest_threshold ?? extra.dup_suggest_threshold ?? payload.dup_suggest_threshold,
      0.65,
    ),
    updated_by: c.updated_by ? asStr(c.updated_by) : undefined,
    updated_at: c.updated_at ?? c.created_at ? asStr(c.updated_at ?? c.created_at) : undefined,
  };
}

export async function evaluatePolicyForTicket(
  ticketId: string,
  overrideConfig?: Partial<PolicyConfigData>,
): Promise<PolicyEvaluateResult> {
  const { data } = await apiClient.post<AnyObj>(
    `/policy/evaluate/${encodeURIComponent(ticketId)}`,
    overrideConfig ? { config_override: overrideConfig } : {},
  );
  const res = asObj(data?.decision && typeof data.decision === 'object' ? data.decision : data);
  return {
    ticket_id: asStr(res.ticket_id ?? data?.ticket_id, ticketId),
    decision: asStr(res.decision ?? data?.decision, 'HUMAN_REVIEW'),
    rule_applied: asStr(res.rule_applied ?? data?.rule_applied, 'R-05'),
    rule_text: res.rule_text ? asStr(res.rule_text) : undefined,
    confidence: normConfidence(res.confidence ?? res.confidence_json ?? res.confidence_final),
    reasoning: asStr(res.reasoning),
    sensitive: asBool(res.sensitive),
    identity_hiding: asBool(res.identity_hiding),
    model: res.model ? asStr(res.model) : undefined,
    verified: false,
  };
}

/* =========================================================
   9. Runtime Health & 6 Cooperative Subagents Telemetry
   ========================================================= */

export interface SubagentMeta {
  key: 'intake' | 'policy' | 'rag' | 'duplicate' | 'predictive' | 'action';
  name: string;
  role: string;
  description: string;
}

export const SUBAGENT_CATALOG: SubagentMeta[] = [
  {
    key: 'intake',
    name: 'Intake Agent',
    role: 'Multilingual Voice & Draft Structurer',
    description: 'Transcribes Marathi/Hindi/English audio, extracts category and location, and scrubs PII.',
  },
  {
    key: 'policy',
    name: 'Policy Gatekeeper',
    role: 'Safety & Routing Compliance Engine',
    description: 'Enforces R-01 through R-06 invariants, Category Master supremacy, and human review gates.',
  },
  {
    key: 'rag',
    name: 'RAG Case Memory',
    role: 'Historical Precedent Retriever',
    description: 'Retrieves grounded resolution times and comparable past municipal records from Qdrant.',
  },
  {
    key: 'duplicate',
    name: 'Duplicate Cluster Agent',
    role: 'Zero Silent Drops Linker',
    description: 'Links related ward reports into unified incidents while protecting priority independence.',
  },
  {
    key: 'predictive',
    name: 'Predictive SLA Agent',
    role: 'Survival & Bottleneck Forecaster',
    description: 'Computes breach risk bands and L1/L2/L3 escalation alerts from empirical category baselines.',
  },
  {
    key: 'action',
    name: 'Action Execution Agent',
    role: 'Work Order & Channel Dispatcher',
    description: 'Coordinates idempotent tool calls, approval queues, department webhooks, and citizen updates.',
  },
];

export async function fetchBackendHealth(): Promise<BackendHealth | null> {
  try {
    const { data } = await apiClient.get<unknown>('/health');
    const obj = asObj(data);
    if (!obj.status) return null;
    return obj as unknown as BackendHealth;
  } catch {
    return null;
  }
}
