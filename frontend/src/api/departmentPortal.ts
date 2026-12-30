import { apiClient, getStoredToken, resolveApiUrl } from './client';
import type { WorkOrder } from './types';

export interface DepartmentContextResponse {
  department: {
    department_id: string;
    department_name: string;
    service_scope: string;
    jurisdiction_type: string;
    jurisdiction_mapping: string;
    jurisdictions: string[];
    contact_email: string;
    contact_channel: string;
    mock_webhook_id: string;
    working_hours: string;
    is_active: boolean;
  };
  categories: Array<{
    category_id: string;
    category: string;
    subcategory: string;
    default_assignee: string;
    sla_days: number;
    sensitive: boolean;
    identity_hiding: boolean;
    default_priority: string;
    auto_resolution_allowed: boolean;
    policy_note: string;
  }>;
  officers: Array<{
    user_id: string;
    full_name: string;
    email: string;
    role: string;
  }>;
  permissions: {
    can_manage_workorders: boolean;
    can_update_department_email: boolean;
    can_export_csv: boolean;
    can_view_sensitive_identity: boolean;
    cross_department_access: boolean;
  };
  sla_policy: {
    min_days: number | null;
    max_days: number | null;
    avg_days: number | null;
    at_risk_window_hours: number;
    sensitive_categories_count: number;
    auto_resolution_allowed_count: number;
  };
}

export interface DepartmentDashboardResponse {
  department_id: string;
  days: number;
  all_time_tickets: number;
  kpis: {
    total: number;
    prev_total: number;
    in_progress: number;
    resolved: number;
    prev_resolved: number;
    within_sla: number;
    at_risk: number;
    overdue: number;
    sla_on_time_pct: number;
    avg_resolution_hours: number | null;
    grouped_incidents: number;
    grouped_reports: number;
    chronic_incidents: number;
    sensitive: number;
    high_priority: number;
    disputed: number;
    workorders_pending: number;
    workorders_ongoing: number;
    workorders_completed: number;
    workorders_total: number;
  };
  trend: Array<{
    date: string;
    label: string;
    received: number;
    resolved: number;
  }>;
  category_breakdown: Array<{
    category: string;
    subcategory: string;
    count: number;
    pct: number;
  }>;
  area_breakdown: Array<{
    area: string;
    count: number;
    open_count: number;
    overdue_count: number;
    prev_count: number;
    delta: number;
  }>;
  sensitive_summary: {
    total: number;
    high_priority: number;
    citizen_escalated: number;
    identity_protected: number;
  };
  ai_insights: {
    intake_classified: number;
    avg_confidence: number | null;
    policy_decisions: Record<string, number>;
    rag_precedents_tickets: number;
    dedup_grouped_incidents: number;
    dedup_linked_reports: number;
    risk_assessments_count: number;
    risk_bands: Record<string, number>;
    open_alerts: number;
    tool_calls_count: number;
    pending_approvals: number;
    bottleneck_report: {
      report_id: string;
      period: string;
      model: string;
      created_at: string | null;
      insights: Array<{
        title?: string;
        summary?: string;
        message?: string;
        severity?: string;
        category?: string;
      }>;
    } | null;
  };
}

export interface DepartmentGrievanceDetailResponse {
  ticket: {
    ticket_id: string;
    incident_id: string | null;
    category_id: string;
    category: string;
    subcategory: string;
    department_id: string;
    department: string;
    assignee_id: string | null;
    status: string;
    urgency: string;
    priority_score: number;
    priority_band: string;
    priority_factors: Record<string, unknown>;
    summary_en: string;
    description_scrubbed: string | null;
    language: string;
    location: string;
    locality: string | null;
    taluka: string | null;
    location_id: string | null;
    latitude: number | null;
    longitude: number | null;
    location_precision?: string | null;
    location_source?: string | null;
    data_origin?: string | null;
    citizen_pseudonym: string | null;
    sentiment: { label?: string; score?: number };
    sensitive: boolean;
    identity_hiding: boolean;
    restricted: boolean;
    sla_days: number;
    sla_deadline: string | null;
    was_disputed: boolean;
    reopen_count: number;
    resolution_text: string | null;
    resolved_at: string | null;
    closed_at: string | null;
    created_at: string | null;
    updated_at: string | null;
  };
  workorder: WorkOrder | null;
  timeline: Array<{
    event_id: string;
    event_type: string;
    status_from: string | null;
    status_to: string | null;
    actor: string;
    actor_role: string | null;
    model: string | null;
    confidence: number | null;
    reasoning: string;
    created_at: string | null;
  }>;
  incident_cluster: {
    incident_id: string;
    root_ticket_id: string | null;
    status: string;
    member_count: number;
    unique_reporters: number;
    priority_score: number;
    priority_band: string;
    is_chronic: boolean;
    restricted: boolean;
    location_label: string;
    summary_en: string;
    first_reported_at: string | null;
    last_reported_at: string | null;
    members: Array<{
      ticket_id: string;
      link_type: string;
      dup_score: number;
      linked_at: string | null;
    }>;
  } | null;
  policy_decision: {
    decision_id: string;
    decision: string;
    rule_applied: string;
    rule_text: string;
    confidence_final: number;
    flags: Record<string, unknown>;
    reasoning: string;
    model: string;
    created_at: string | null;
  } | null;
  risk_assessment: {
    assessment_id: string;
    risk: number;
    band: string;
    p_base: number;
    p_smooth: number;
    data_confidence: number;
    sample_size_n: number;
    low_data: boolean;
    basis_text: string;
    explanation: string;
    model: string;
    created_at: string | null;
  } | null;
  rag_precedents: Array<{
    grievance_id?: string;
    ticket_id?: string;
    category?: string;
    subcategory?: string;
    similarity?: number;
    score?: number;
    resolution_text?: string;
    resolution_days?: number;
    summary_en?: string;
  }>;
  attachments: Array<{
    att_id: string;
    url: string;
    thumbnail_url?: string | null;
    filename: string;
    content_type?: string | null;
  }>;
}

export interface DepartmentGeoResponse {
  department_id: string;
  days: number;
  data_origin?: string | null;
  markers: Array<{
    ticket_id: string;
    incident_id: string | null;
    category: string;
    subcategory: string;
    summary_en: string;
    location: string;
    taluka?: string | null;
    locality?: string | null;
    latitude: number;
    longitude: number;
    location_precision?: string | null;
    location_source?: string | null;
    priority_band: string;
    priority_score: number;
    status: string;
    sla_bucket: 'within_sla' | 'at_risk' | 'overdue';
    restricted: boolean;
  }>;
  missing_gps_count: number;
  taluka_coverage: Array<{
    taluka: string;
    total: number;
    open: number;
    at_risk: number;
    overdue: number;
    with_gps: number;
    localities: string[];
    ticket_ids: string[];
  }>;
  area_coverage: Array<{
    area: string;
    taluka: string | null;
    locality: string | null;
    location: string | null;
    total: number;
    open: number;
    at_risk: number;
    overdue: number;
    with_gps: number;
    ticket_ids: string[];
  }>;
  grouped_incidents: Array<{
    incident_id: string;
    category: string;
    subcategory: string;
    location_label: string;
    taluka?: string | null;
    locality?: string | null;
    latitude: number | null;
    longitude: number | null;
    member_count: number;
    unique_reporters: number;
    priority_band: string;
    status: string;
    is_chronic: boolean;
    last_reported_at: string | null;
  }>;
  work_orders_summary: {
    total: number;
    pending_accept: number;
    in_progress: number;
    disputed: number;
    resolved: number;
  };
}

function safeArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

function buildParams(extra: Record<string, string | number | undefined>): Record<string, string | number> {
  const out: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(extra)) {
    if (v === undefined) continue;
    if (typeof v === 'string') {
      const trimmed = v.trim();
      if (trimmed) out[k] = trimmed;
    } else if (Number.isFinite(v)) {
      out[k] = v;
    }
  }
  return out;
}

async function extractFetchErrorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const rawText = await res.text();
    if (!rawText.trim()) return fallback;
    try {
      const parsed = JSON.parse(rawText) as {
        detail?: string | Array<{ msg?: string }>;
        message?: string;
        error?: string;
      };
      if (typeof parsed?.detail === 'string' && parsed.detail.trim()) {
        return parsed.detail.trim();
      }
      if (Array.isArray(parsed?.detail) && parsed.detail.length > 0) {
        const joined = parsed.detail.map((d) => d?.msg).filter(Boolean).join('; ');
        if (joined) return joined;
      }
      if (typeof parsed?.message === 'string' && parsed.message.trim()) {
        return parsed.message.trim();
      }
      if (typeof parsed?.error === 'string' && parsed.error.trim()) {
        return parsed.error.trim();
      }
    } catch {
      return rawText.trim().slice(0, 240);
    }
  } catch {
    // fall back to HTTP status message
  }
  return fallback;
}

function parseCsvFilename(contentDisposition: string | null, fallback: string): string {
  if (!contentDisposition) return fallback;
  const utf8Match = /filename\*=UTF-8''([^;\s]+)/i.exec(contentDisposition);
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1]).replace(/[/\\?%*:|"<>]/g, '_').trim();
      if (decoded) return decoded;
    } catch {
      // fall through
    }
  }
  const plainMatch = /filename="?([^";\r\n]+)"?/i.exec(contentDisposition);
  if (plainMatch?.[1]) {
    const cleaned = plainMatch[1].replace(/[/\\?%*:|"<>]/g, '_').trim();
    if (cleaned) return cleaned;
  }
  return fallback;
}

export async function fetchDepartmentContext(departmentId?: string): Promise<DepartmentContextResponse> {
  const { data } = await apiClient.get<DepartmentContextResponse>('/department/context', {
    params: buildParams({ department_id: departmentId }),
  });
  return {
    ...data,
    department: {
      ...data.department,
      jurisdictions: safeArray<string>(data?.department?.jurisdictions),
    },
    categories: safeArray(data?.categories),
    officers: safeArray(data?.officers),
  };
}

export async function fetchDepartmentDashboard(
  days = 7,
  departmentId?: string,
): Promise<DepartmentDashboardResponse> {
  const { data } = await apiClient.get<DepartmentDashboardResponse>('/department/dashboard', {
    params: buildParams({ days, department_id: departmentId }),
  });
  return {
    ...data,
    trend: safeArray(data?.trend),
    category_breakdown: safeArray(data?.category_breakdown),
    area_breakdown: safeArray(data?.area_breakdown),
  };
}

export async function fetchDepartmentGrievanceDetail(
  ticketId: string,
): Promise<DepartmentGrievanceDetailResponse> {
  const cleanId = ticketId.trim();
  if (!cleanId) {
    throw new Error('Ticket ID is required to load grievance details.');
  }
  const { data } = await apiClient.get<DepartmentGrievanceDetailResponse>(
    `/department/grievances/${encodeURIComponent(cleanId)}/detail`,
  );
  return {
    ...data,
    timeline: safeArray(data?.timeline),
    rag_precedents: safeArray(data?.rag_precedents),
    attachments: safeArray(data?.attachments),
    incident_cluster: data?.incident_cluster
      ? {
          ...data.incident_cluster,
          members: safeArray(data.incident_cluster.members),
        }
      : null,
  };
}

export async function fetchDepartmentGeo(
  days = 30,
  departmentId?: string,
): Promise<DepartmentGeoResponse> {
  const { data } = await apiClient.get<DepartmentGeoResponse>('/department/geo', {
    params: buildParams({ days, department_id: departmentId }),
  });
  return {
    ...data,
    markers: safeArray(data?.markers),
    taluka_coverage: safeArray(data?.taluka_coverage),
    area_coverage: safeArray(data?.area_coverage),
    grouped_incidents: safeArray(data?.grouped_incidents),
  };
}

export async function downloadDepartmentCsv(days = 30, departmentId?: string): Promise<void> {
  const safeDays = Number.isFinite(days) && days >= 1 ? Math.round(days) : 30;
  const cleanDeptId = departmentId?.trim() || '';
  const qs = new URLSearchParams({ days: String(safeDays) });
  if (cleanDeptId) qs.set('department_id', cleanDeptId);
  const url = resolveApiUrl(`/department/export.csv?${qs.toString()}`);
  const token = getStoredToken();
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!res.ok) {
    const fallback = `CSV export failed (${res.status}${res.statusText ? ` ${res.statusText}` : ''})`;
    const detail = await extractFetchErrorMessage(res, fallback);
    throw new Error(detail);
  }
  const blob = await res.blob();
  const safeDeptSlug = (cleanDeptId || 'department').replace(/[^a-zA-Z0-9_-]/g, '_');
  const fallbackName = `voice2fix-${safeDeptSlug}-${safeDays}d-report.csv`;
  const filename = parseCsvFilename(res.headers.get('content-disposition'), fallbackName);
  const objectUrl = URL.createObjectURL(blob);
  try {
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }
}

export interface PredictiveSubcategoryProfile {
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  sla_days: number;
  raw_total: number;
  raw_resolved: number;
  raw_unresolved: number;
  fallback_level: string;
  effective_resolved: number;
  breach_rate: number | null;
  p50_days: number | null;
  p75_days: number | null;
  p90_days: number | null;
  evidence_quality: string;
}

export interface PredictiveTicketForecast {
  ticket_id: string;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  status: string;
  location: string;
  sensitive: boolean;
  sla: {
    sla_state: string;
    predicted_breach_risk: number | null;
    p_survival_km: number | null;
    p_smooth: number | null;
    sla_days: number;
    sla_deadline: string;
    age_days: number;
    remaining_hours: number;
    historical_sample_size: number;
    effective_sample_size: number;
    historical_breach_rate: number | null;
    fallback_level: string;
    evidence_quality: string;
    prediction_timestamp: string;
    data_provenance: string;
  };
  expected_resolution: {
    status: string;
    expected_total_days_range: [number, number] | null;
    expected_remaining_days_range: [number, number] | null;
    estimated_resolution_date_range: [string, string] | null;
    historical_p50_days: number | null;
    historical_p75_days: number | null;
    historical_p90_days: number | null;
    sample_size_n: number;
    fallback_level: string;
    evidence_quality: string;
    guaranteed_deadline: boolean;
    note?: string;
    prediction_timestamp: string;
    data_provenance: string;
  };
}

export interface PredictiveRecurrenceLocality {
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  normalized_locality: string;
  display_locality: string;
  taluka: string;
  window_days: number;
  historical_incidents: number;
  eligible_with_followup: number;
  confirmed_recurrences: number;
  probability: number | null;
  risk_level: string;
  avg_interval_days: number | null;
  last_recurrence_date: string | null;
  evidence_quality: string;
  supporting_refs: string[];
}

export interface DepartmentPredictionsResponse {
  department_id: string | null;
  window_days: number;
  calculated_at: string;
  observation_cutoff: string;
  data_provenance: string;
  no_ml_training: boolean;
  method: string;
  sla_state_counts: Record<string, number>;
  ticket_forecasts: PredictiveTicketForecast[];
  subcategory_profiles: PredictiveSubcategoryProfile[];
  recurrence: {
    window_days: number;
    smoothing: { alpha: number; beta: number };
    ground_truth_limitation: string;
    live_distinction: {
      independent_incidents: number;
      duplicate_ongoing_clusters: number;
      reopened_tickets: number;
    };
    by_subcategory: Array<{
      category_id: string;
      category: string;
      subcategory: string;
      window_days: number;
      historical_incidents: number;
      eligible_with_followup: number;
      confirmed_recurrences: number;
      locality_count: number;
      probability: number | null;
      risk_level: string;
      avg_interval_days: number | null;
      evidence_quality: string;
    }>;
    by_locality: PredictiveRecurrenceLocality[];
    prediction_timestamp: string;
    data_provenance: string;
  };
}

export async function fetchDepartmentPredictions(
  windowDays = 30,
  departmentId?: string,
): Promise<DepartmentPredictionsResponse> {
  const { data } = await apiClient.get<DepartmentPredictionsResponse>('/department/predictions', {
    params: buildParams({ window: windowDays, department_id: departmentId }),
  });
  return {
    ...data,
    ticket_forecasts: safeArray(data?.ticket_forecasts),
    subcategory_profiles: safeArray(data?.subcategory_profiles),
    recurrence: {
      ...data.recurrence,
      by_subcategory: safeArray(data?.recurrence?.by_subcategory),
      by_locality: safeArray(data?.recurrence?.by_locality),
    },
  };
}
