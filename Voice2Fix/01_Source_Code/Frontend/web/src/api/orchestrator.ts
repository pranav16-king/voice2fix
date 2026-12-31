import { apiClient } from './client';

export type GrievanceType = 'SINGLE' | 'MULTI_DEPARTMENT';
export type ExecutionModel = 'SINGLE' | 'PARALLEL' | 'SEQUENTIAL' | 'HYBRID';

export interface OrchestrationIssue {
  issue_id: string;
  issue_code: string;
  issue_key: string;
  category: string;
  category_id?: string | null;
  description: string;
  status: string;
  is_sensitive: boolean;
}

export interface WorkOrderBlocker {
  work_order_id: string;
  department: string;
  task_type: string;
}

export interface WorkOrder {
  work_order_id: string;
  issue_id: string;
  issue_code: string;
  task_type: string;
  department_id: string;
  department: string;
  assignee_id?: string | null;
  status: string;
  sla_hours: number;
  elapsed_hours: number;
  remaining_hours: number;
  pct_elapsed: number;
  due_at?: string | null;
  escalation_level?: string | null;
  is_mandatory: boolean;
  routing_approved: boolean;
  policy_version?: string | null;
  idempotency_key?: string | null;
  blocked_by: WorkOrderBlocker[];
  before_photo_url?: string | null;
  after_photo_url?: string | null;
  ai_verification?: Record<string, unknown> | null;
  completed_at?: string | null;
  verified_at?: string | null;
  waived_reason?: string | null;
}

export interface CollectedAttachment {
  att_id: string;
  work_order_id?: string | null;
  filename: string;
  content_type?: string | null;
  file_uri: string;
  thumbnail_uri?: string | null;
  source: string;
  role_kind: 'before' | 'after' | string;
  uploaded_by?: string | null;
  vision_note?: Record<string, unknown> | null;
  created_at?: string | null;
}

export interface DepartmentOfficerOption {
  user_id: string;
  name: string;
  availability: string;
  active_task_count: number;
  max_active_tasks: number;
  eligible: boolean;
}

export interface WorkOrderDependency {
  dependency_id: string;
  predecessor_id: string;
  successor_id: string;
  dependency_type: string;
  is_mandatory: boolean;
  release_condition: string;
}

export interface WorkOrderEvidence {
  evidence_id: string;
  work_order_id: string;
  evidence_type: string;
  file_url: string;
  notes?: string | null;
  verification_status: string;
  uploaded_by?: string | null;
  verified_by?: string | null;
  verified_at?: string | null;
  created_at?: string | null;
}

export interface OrchestrationHistoryEvent {
  event_id: string;
  type: string;
  message: string;
  actor_role?: string | null;
  actor_id?: string | null;
  at: string;
}

export interface OrchestrationSlaSummary {
  thresholds: number[];
  pause_sla_when_blocked: boolean;
  breached_count: number;
  at_risk_count: number;
}

export interface MissingInformation {
  required_fields: string[];
  missing_fields: string[];
  questions: string[];
}

export interface OrchestrationBundle {
  ticket_id: string;
  grievance_type: GrievanceType;
  orchestration_status: string;
  lead_department_id?: string | null;
  lead_department?: string | null;
  policy_version?: string | null;
  is_sensitive: boolean;
  review_required: boolean;
  progress_pct: number;
  departments_count: number;
  work_orders_count: number;
  execution_model: ExecutionModel;
  issues: OrchestrationIssue[];
  work_orders: WorkOrder[];
  dependencies: WorkOrderDependency[];
  evidence: WorkOrderEvidence[];
  attachments?: CollectedAttachment[];
  total_evidence_count?: number;
  history: OrchestrationHistoryEvent[];
  sla_summary: OrchestrationSlaSummary;
  missing_information: MissingInformation;
  can_close: boolean;
  closure_blockers: string[];
}

export interface SimulationTask {
  work_order_id: string;
  title: string;
  department: string;
  task_type: string;
  simulated_status: string;
  waiting_for: string[];
}

export interface SimulationResult {
  progress_pct: number;
  parent_status: string;
  tasks: SimulationTask[];
}

export interface OrchestrationPolicyResponse {
  policy_version?: string;
  version?: string;
  active?: boolean;
  updated_at?: string;
  updated_by?: string;
  policy?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface PolicyPreviewResult {
  valid?: boolean;
  errors?: string[];
  warnings?: string[];
  affected_work_orders_count?: number;
  unchanged_work_orders_count?: number;
  affected_count?: number;
  unchanged_count?: number;
  affected_work_orders?: Array<{
    work_order_id?: string;
    ticket_id?: string;
    department?: string;
    task_type?: string;
    change?: string;
    [key: string]: unknown;
  }>;
  changes?: Array<Record<string, unknown>>;
  summary?: string;
  [key: string]: unknown;
}

export interface PolicyApplyResult {
  policy_version?: string;
  version?: string;
  migrated_count?: number;
  affected_count?: number;
  unchanged_count?: number;
  message?: string;
  [key: string]: unknown;
}

const enc = encodeURIComponent;

export async function getOrchestration(
  ticketId: string,
  signal?: AbortSignal,
): Promise<OrchestrationBundle> {
  const { data } = await apiClient.get<OrchestrationBundle>(
    `/grievances/${enc(ticketId)}/orchestration`,
    { signal },
  );
  return data;
}

export async function approveRouting(ticketId: string, note: string): Promise<unknown> {
  const { data } = await apiClient.post(`/grievances/${enc(ticketId)}/approve-routing`, { note });
  return data;
}

export async function simulateOrchestration(
  ticketId: string,
  completedWorkOrderIds: string[],
): Promise<SimulationResult> {
  const { data } = await apiClient.post<SimulationResult>(
    `/grievances/${enc(ticketId)}/simulate`,
    { completed_work_order_ids: completedWorkOrderIds },
  );
  return data;
}

export async function updateWorkOrderStatus(
  workOrderId: string,
  payload: { status: string; note?: string; waive_reason?: string },
): Promise<unknown> {
  const { data } = await apiClient.patch(`/work-orders/${enc(workOrderId)}/status`, payload);
  return data;
}

export async function assignWorkOrder(
  workOrderId: string,
  payload: { assignee_id?: string; department_id?: string; note?: string },
): Promise<unknown> {
  const { data } = await apiClient.patch(`/work-orders/${enc(workOrderId)}/assign`, payload);
  return data;
}

export async function uploadWorkOrderEvidence(
  workOrderId: string,
  payload: { evidence_type: string; file_url: string; notes?: string },
): Promise<unknown> {
  const { data } = await apiClient.post(`/work-orders/${enc(workOrderId)}/evidence`, payload);
  return data;
}

export async function verifyWorkOrder(
  workOrderId: string,
  payload: { evidence_id?: string; decision: 'VERIFIED' | 'REJECTED'; notes?: string },
): Promise<unknown> {
  const { data } = await apiClient.post(`/work-orders/${enc(workOrderId)}/verify`, payload);
  return data;
}

export async function reopenWorkOrder(workOrderId: string, reason: string): Promise<unknown> {
  const { data } = await apiClient.post(`/work-orders/${enc(workOrderId)}/reopen`, { reason });
  return data;
}

export async function closeGrievance(
  ticketId: string,
  payload: {
    resolution_text?: string;
    note?: string;
    waive_work_order_ids?: string[];
    waive_reason?: string;
  },
): Promise<unknown> {
  const { data } = await apiClient.post(`/grievances/${enc(ticketId)}/close`, payload);
  return data;
}

export async function fetchDepartmentOfficers(
  departmentId: string,
  signal?: AbortSignal,
): Promise<DepartmentOfficerOption[]> {
  const { data } = await apiClient.get<{ officers?: DepartmentOfficerOption[] }>(
    `/tasks/officers?department_id=${enc(departmentId)}`,
    { signal },
  );
  return Array.isArray(data?.officers) ? data.officers : [];
}

export interface GalleryAnalyzeResult {
  ticket_id: string;
  before_analyzed: boolean;
  before_analyzed_count?: number;
  after_analyzed: boolean;
  vision_offline: boolean;
}

export async function analyzeTicketImages(ticketId: string): Promise<GalleryAnalyzeResult> {
  const { data } = await apiClient.post<GalleryAnalyzeResult>(
    `/evidence/gallery/${enc(ticketId)}/analyze`,
    undefined,
    { timeout: 60_000 },
  );
  return data;
}

export async function addGrievanceIssue(
  ticketId: string,
  payload: {
    category: string;
    description: string;
    is_sensitive?: boolean;
    depends_on_work_order_ids?: string[];
    sla_hours?: number;
    is_mandatory?: boolean;
  },
): Promise<unknown> {
  const { data } = await apiClient.post(`/grievances/${enc(ticketId)}/issues`, payload);
  return data;
}

export async function getOrchestrationPolicy(
  signal?: AbortSignal,
): Promise<OrchestrationPolicyResponse> {
  const { data } = await apiClient.get<OrchestrationPolicyResponse>('/policies/orchestration', {
    signal,
  });
  return data;
}

export interface PolicyHistory {
  applied: {
    config_version: number;
    policy_version: string;
    activated_at: string | null;
    author: string;
    note?: string | null;
  }[];
  rejected: { policy_version: string; errors: string[]; at: string | null }[];
}

export async function getPolicyHistory(signal?: AbortSignal): Promise<PolicyHistory> {
  const { data } = await apiClient.get<PolicyHistory>('/policies/history', { signal });
  return data;
}

export async function rollbackOrchestrationPolicy(note?: string): Promise<PolicyApplyResult> {
  const { data } = await apiClient.post<PolicyApplyResult>('/policies/rollback', { note: note ?? '' });
  return data;
}

export async function previewOrchestrationPolicy(
  policy: Record<string, unknown>,
): Promise<PolicyPreviewResult> {
  const { data } = await apiClient.post<PolicyPreviewResult>('/policies/preview', { policy });
  return data;
}

export async function applyOrchestrationPolicy(
  policy: Record<string, unknown>,
  note?: string,
): Promise<PolicyApplyResult> {
  const { data } = await apiClient.post<PolicyApplyResult>('/policies/apply', {
    policy,
    ...(note ? { note } : {}),
  });
  return data;
}
