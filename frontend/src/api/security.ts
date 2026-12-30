import { apiClient } from './client';

export type SecurityInputSource = 'mobile' | 'whatsapp' | 'rag';
export type SecurityRole = 'citizen' | 'department' | 'officer';
export type SecuritySeverity = 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type SecurityAuditScope = 'production' | 'sandbox' | 'all';

export interface PlatformAuditIntegrity {
  status: 'VALID' | 'INVALID' | 'EMPTY' | string;
  valid: boolean;
  checked_count: number;
  first_invalid_audit_id?: string | null;
  reason?: string;
  checked_at?: string;
}

export interface SecurityAnalysisResult {
  event_id: string;
  is_sandbox: boolean;
  input_source: SecurityInputSource | string;
  grievance_id: string | null;
  draft_id?: string | null;
  authenticated_role?: string | null;
  prompt_injection_detected: boolean;
  attack_types: string[];
  severity: SecuritySeverity;
  genuine_grievance: string | null;
  category_id: string | null;
  category: string | null;
  subcategory: string | null;
  department_id: string | null;
  department: string | null;
  blocked_instructions: string[];
  blocked_actions: string[];
  rejection_reasons: string[];
  citizen_notice: string | null;
  role_before: string;
  role_after: string;
  permissions_before: string[];
  permissions_after: string[];
  permission_changed: boolean;
  identity_masking_status: string;
  masked_pii_types: string[];
  sanitized_input: string;
  genuine_processing_status: string;
  processing_status: string;
  tool_name?: string | null;
  policy_version: string;
  ai_model: string;
  processing_ms: number;
  sanitized_trace: Record<string, unknown>;
  review_status?: string;
  review_note?: string | null;
  trace_id?: string | null;
  no_side_effects?: boolean;
  tool_authorization_result?: string | null;
  sanitized_complaint_content?: string;
  created_at: string;
}

export interface SecuritySourceDistributionItem {
  source: string;
  total: number;
  injections: number;
  blocked: number;
}

export interface SecurityAttackTypeCountItem {
  attack_type: string;
  count: number;
}

export interface SecurityOverview {
  total_inputs_scanned: number;
  prompt_injections_detected: number;
  unauthorized_actions_blocked: number;
  genuine_grievances_preserved: number;
  identity_protection_events: number;
  unauthorized_permission_changes: number;
  attack_distribution: SecuritySourceDistributionItem[];
  attack_type_counts: SecurityAttackTypeCountItem[];
  recent_events: SecurityAnalysisResult[];
  active_policy_version: string;
  sandbox_tests_count: number;
}

export interface SecurityEventsParams {
  q?: string;
  source?: string;
  attack_type?: string;
  severity?: string;
  status?: string;
  offset?: number;
  limit?: number;
}

export interface SecurityEventsResponse {
  events: SecurityAnalysisResult[];
  total: number;
  offset: number;
  limit: number;
  next_offset: number | null;
}

export interface SecurityAuditLogItem {
  log_id: string;
  timestamp: string;
  scope: 'production' | 'sandbox';
  event_id?: string | null;
  actor: string;
  authenticated_role?: string | null;
  action: string;
  tool?: string | null;
  authorization_result: string;
  identity_masking_status?: string | null;
  policy_version?: string | null;
  reasoning: string;
  trace_id?: string | null;
}

export interface SecurityAuditLogsParams {
  scope?: SecurityAuditScope;
  q?: string;
  offset?: number;
  limit?: number;
}

export interface SecurityAuditLogsResponse {
  logs: SecurityAuditLogItem[];
  total: number;
  offset: number;
  limit: number;
  next_offset: number | null;
}

export interface AnalyzeSecurityPayload {
  source: SecurityInputSource;
  text: string;
  grievance_id?: string | null;
  lang?: string;
}

export interface SandboxTestPayload {
  input_source: SecurityInputSource;
  text: string;
  simulated_role?: SecurityRole;
  lang?: string;
}

export interface SandboxScenarioPayload extends SandboxTestPayload {
  ticket_id: string;
  completed_work_order_ids?: string[];
  candidate_policy?: Record<string, unknown>;
}

export interface SandboxScenarioResult {
  scenario_only: true;
  production_mutations: 0;
  security: SecurityAnalysisResult;
  workflow: {
    ticket_id: string;
    simulated_only: true;
    progress_pct: number;
    parent_status: string;
    execution_model: string;
    tasks: Array<{ work_order_id: string; current_status: string; simulated_status: string; waiting_for: Array<{ work_order_id: string; department?: string }> }>;
  };
  policy_impact?: { valid?: boolean; affected_work_orders?: number; unchanged_work_orders?: number; errors?: string[] } | null;
  simulation_note: string;
}

function cleanParams<T extends object>(params: T): Record<string, string | number> {
  const out: Record<string, string | number> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    if (typeof value === 'string') {
      const trimmed = value.trim();
      if (trimmed.length > 0) out[key] = trimmed;
    } else if (typeof value === 'number' && !Number.isNaN(value)) {
      out[key] = value;
    }
  }
  return out;
}

export async function analyzeSecurityInput(
  payload: AnalyzeSecurityPayload,
): Promise<SecurityAnalysisResult> {
  const { data } = await apiClient.post<SecurityAnalysisResult>('/security/analyze', payload);
  return data;
}

export async function runSecuritySandboxTest(
  payload: SandboxTestPayload,
): Promise<SecurityAnalysisResult> {
  const { data } = await apiClient.post<SecurityAnalysisResult>(
    '/admin/security/sandbox/test',
    payload,
  );
  return data;
}

export async function runSecuritySandboxScenario(payload: SandboxScenarioPayload): Promise<SandboxScenarioResult> {
  const { data } = await apiClient.post<SandboxScenarioResult>('/admin/security/sandbox/scenario', payload);
  return data;
}

export async function fetchSecurityOverview(): Promise<SecurityOverview> {
  const { data } = await apiClient.get<SecurityOverview>('/admin/security/overview');
  return data;
}

export async function fetchSecurityEvents(
  params: SecurityEventsParams = {},
): Promise<SecurityEventsResponse> {
  const { data } = await apiClient.get<SecurityEventsResponse>('/admin/security/events', {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchSecurityEventDetail(
  eventId: string,
): Promise<SecurityAnalysisResult> {
  const { data } = await apiClient.get<SecurityAnalysisResult>(
    `/admin/security/events/${encodeURIComponent(eventId)}`,
  );
  return data;
}

export async function fetchSecurityAuditLogs(
  params: SecurityAuditLogsParams = {},
): Promise<SecurityAuditLogsResponse> {
  const { data } = await apiClient.get<SecurityAuditLogsResponse>(
    '/admin/security/audit-logs',
    { params: cleanParams(params) },
  );
  return data;
}

export async function fetchPlatformAuditIntegrity(): Promise<PlatformAuditIntegrity> {
  const { data } = await apiClient.get<PlatformAuditIntegrity>('/audit/integrity');
  return data;
}
