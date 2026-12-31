import { apiClient } from './client';

export type HotspotPatternType =
  | 'CHRONIC_POST_REPAIR'
  | 'RECURRING_MULTI_INCIDENT'
  | 'CROSS_CATEGORY_SIGNAL'
  | 'WATCH_SEPARATED_EPISODES'
  | 'SINGLE_INCIDENT_BURST'
  | 'ISOLATED_INCIDENT';

export interface HotspotEpisode {
  episode_number: number;
  primary_case_id: string;
  incident_id: string | null;
  linked_case_ids: string[];
  report_count: number;
  source: string;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  locality: string;
  taluka: string;
  submitted_date: string;
  last_reported_date: string;
  resolved_date: string | null;
  status: string;
  reopened: boolean;
  post_repair_return: boolean;
  gap_days_from_previous: number | null;
}

export interface PreventiveInspectionRecord {
  inspection_id: string;
  hotspot_id: string;
  locality: string;
  normalized_locality: string;
  taluka: string;
  pattern_type: string;
  root_cause_hypothesis: string;
  uncertainty_summary: string;
  proposed_action: string;
  checklist: string[];
  cited_case_ids: string[];
  department_ids: string[];
  departments: string[];
  status: 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED' | 'DISMISSED' | 'COMPLETED';
  history?: Array<{
    status: string;
    by: string;
    role?: string;
    note?: string;
    at?: string;
  }>;
  proposed_by: string;
  reviewed_by: string | null;
  review_note: string | null;
  reviewed_at: string | null;
  data_provenance: string;
  created_at: string | null;
}

export interface RecurringHotspot {
  hotspot_id: string;
  locality: string;
  normalized_locality: string;
  taluka: string;
  pattern_type: HotspotPatternType;
  is_recurring: boolean;
  is_cross_category: boolean;
  root_cause_code: string;
  root_cause_title: string;
  root_cause_hypothesis: string;
  confidence_level: 'LOW' | 'MEDIUM';
  verified: boolean;
  independent_incidents: number;
  total_reports: number;
  post_repair_returns: number;
  span_days: number;
  explanation: string;
  uncertainty_factors: string[];
  department_ids: string[];
  departments: string[];
  data_provenance: string;
  proposed_inspection: {
    title: string;
    departments: string[];
    department_ids: string[];
    checklist: string[];
    requires_officer_review: boolean;
    auto_dispatched: boolean;
  };
  cited_cases: HotspotEpisode[];
  existing_inspection: PreventiveInspectionRecord | null;
}

export interface SingleIncidentBurst {
  hotspot_id: string;
  locality: string;
  normalized_locality: string;
  taluka: string;
  pattern_type: 'SINGLE_INCIDENT_BURST';
  is_recurring: false;
  independent_incidents: number;
  total_reports: number;
  span_days: number;
  explanation: string;
  cited_cases: HotspotEpisode[];
}

export interface RecurringHotspotsResponse {
  lookback_days: number;
  reference_end_date: string;
  data_provenance: string;
  burst_window_days: number;
  distinct_gap_days: number;
  summary: {
    recurring_hotspots: number;
    post_repair_hotspots: number;
    cross_category_signals: number;
    single_incident_bursts_excluded: number;
    pending_inspections: number;
    approved_inspections: number;
    completed_inspections?: number;
  };
  hotspots: RecurringHotspot[];
  single_incident_bursts: SingleIncidentBurst[];
  inspections: PreventiveInspectionRecord[];
  comparison?: HotspotCompareResponse;
}

export interface HotspotCompareResponse {
  data_provenance: string;
  burst_window_days: number;
  distinct_gap_days: number;
  single_incident_burst: SingleIncidentBurst | null;
  recurring_hotspot: RecurringHotspot | null;
  why_only_recurring_counts: string[];
}

export async function fetchRecurringHotspots(params?: {
  lookback_days?: number;
  department_id?: string;
  min_incidents?: number;
}): Promise<RecurringHotspotsResponse> {
  const { data } = await apiClient.get<RecurringHotspotsResponse>('/hotspots/recurring', {
    params: {
      lookback_days: params?.lookback_days ?? 365,
      ...(params?.department_id ? { department_id: params.department_id } : {}),
      min_incidents: params?.min_incidents ?? 2,
      include_single_bursts: true,
    },
  });
  return data;
}

export async function compareBurstVsRecurring(params?: {
  burst_hotspot_id?: string;
  recurring_hotspot_id?: string;
  lookback_days?: number;
}): Promise<HotspotCompareResponse> {
  const { data } = await apiClient.post<HotspotCompareResponse>('/hotspots/compare', {
    burst_hotspot_id: params?.burst_hotspot_id || null,
    recurring_hotspot_id: params?.recurring_hotspot_id || null,
    lookback_days: params?.lookback_days ?? 365,
  });
  return data;
}

export async function reviewHotspotInspection(
  hotspotId: string,
  payload: { decision: 'PROPOSE' | 'APPROVE' | 'REJECT' | 'DISMISS' | 'COMPLETE'; note?: string; lookback_days?: number },
): Promise<PreventiveInspectionRecord> {
  const { data } = await apiClient.post<{ inspection: PreventiveInspectionRecord }>(
    `/hotspots/inspections/${encodeURIComponent(hotspotId)}/review`,
    payload,
  );
  return data.inspection;
}
