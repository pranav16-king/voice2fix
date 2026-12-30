import { apiClient } from './client';
import type { StatusTone } from '../components/ui/Primitives';

export type SubmissionFilterStatus =
  | ''
  | 'PENDING'
  | 'FAILED'
  | 'RETRYING'
  | 'SYNCED'
  | 'ALREADY_SUBMITTED'
  | 'CONFLICT';

export interface ConnectivityOverview {
  saved_drafts: number;
  pending_submissions: number;
  recovered_submissions: number;
  duplicates_prevented: number;
  awaiting_response: number;
  reminders_scheduled: number;
  reminders_sent: number;
  failed_deliveries: number;
  urgent_escalations: number;
  resolution_feedback_pending: number;
}

export interface ConnectivityDraft {
  draft_id: string;
  citizen_masked: string | null;
  source: string;
  category: string | null;
  missing_fields: string[];
  last_activity: string | null;
  status: string;
  reminder_status: string | null;
  description: string | null;
}

export interface DraftsResponse {
  drafts: ConnectivityDraft[];
  total: number;
}

export interface RetryHistoryEntry {
  attempt?: number;
  timestamp?: string;
  at?: string;
  status?: string;
  outcome?: string;
  error?: string | null;
  detail?: string | null;
}

export interface ConnectivitySubmission {
  submission_id: string;
  draft_id: string | null;
  source: string;
  idempotency_key: string | null;
  attempt_count: number;
  last_attempt_at: string | null;
  status: string;
  ticket_id: string | null;
  duplicate_prevented: boolean;
  last_error?: string | null;
  retry_history: Array<RetryHistoryEntry | string>;
}

export interface SubmissionsResponse {
  submissions: ConnectivitySubmission[];
  total: number;
}

export interface ConnectivityFollowup {
  followup_id: string;
  reference_id: string | null;
  draft_id: string | null;
  ticket_id: string | null;
  category: string | null;
  source: string;
  question_type?: string | null;
  question_text: string | null;
  last_citizen_response: string | null;
  answered_at?: string | null;
  waiting_duration: string | null;
  reminder_count: number;
  max_reminders?: number;
  next_reminder_at: string | null;
  last_delivery_error?: string | null;
  urgency: string;
  status: string;
  cancel_reason?: string | null;
  escalation_id?: string | null;
}

export interface FollowupsResponse {
  followups: ConnectivityFollowup[];
  total: number;
}

export interface ConnectivityEscalation {
  escalation_id: string;
  ticket_id: string | null;
  draft_id: string | null;
  submission_status_note?: string | null;
  department: string | null;
  priority: string;
  reason: string | null;
  citizen_response_status: string | null;
  assigned_officer_id: string | null;
  created_at: string | null;
  status: string;
  notes: string | null;
  outcome: string | null;
  resolved_by?: string | null;
  resolved_at?: string | null;
}

export interface EscalationsResponse {
  escalations: ConnectivityEscalation[];
  total: number;
}

export interface DepartmentFollowupsResponse {
  department_id?: string;
  followups?: ConnectivityFollowup[];
  escalations: ConnectivityEscalation[];
  total_followups?: number;
  total_escalations?: number;
  open_escalations?: number;
  total?: number;
}

export interface ConnectivityAuditLog {
  log_id: string;
  timestamp: string | null;
  event_type: string;
  source: string | null;
  actor: string | null;
  reference_id: string | null;
  outcome: string | null;
  detail: string | null;
}

export interface ConnectivityAuditResponse {
  logs: ConnectivityAuditLog[];
  total: number;
}

export interface ResolveEscalationPayload {
  status?: 'IN_PROGRESS' | 'RESOLVED';
  notes: string;
  outcome: string;
  assigned_officer_id?: string | null;
}

export function formatTokenLabel(value?: string | null): string {
  if (!value) return '—';
  return value
    .replace(/[_-]+/g, ' ')
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function connectivityStatusTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (!s) return 'neutral';
  if (
    s.includes('SYNCED') ||
    s.includes('ALREADY_SUBMITTED') ||
    s.includes('RESOLVED') ||
    s.includes('COMPLETED') ||
    s.includes('RESPONDED') ||
    s.includes('ANSWERED') ||
    s.includes('RECOVERED') ||
    s.includes('SUCCESS') ||
    s === 'SENT' ||
    s === 'OK'
  ) {
    return 'success';
  }
  if (
    s.includes('FAIL') ||
    s.includes('CONFLICT') ||
    s.includes('CRITICAL') ||
    s.includes('URGENT') ||
    s.includes('HIGH') ||
    s.includes('ESCALATED') ||
    s.includes('CANCEL') ||
    s.includes('ERROR') ||
    s.includes('DENIED') ||
    s.includes('UNREACHABLE')
  ) {
    return 'danger';
  }
  if (
    s.includes('PENDING') ||
    s.includes('RETRY') ||
    s.includes('AWAIT') ||
    s.includes('SCHEDULED') ||
    s.includes('MEDIUM') ||
    s.includes('OPEN') ||
    s.includes('IN_PROGRESS') ||
    s.includes('REMIND')
  ) {
    return 'warning';
  }
  return 'neutral';
}

export async function fetchConnectivityOverview(): Promise<ConnectivityOverview> {
  const { data } = await apiClient.get<ConnectivityOverview>('/admin/connectivity/overview');
  return data;
}

export async function fetchConnectivityDrafts(): Promise<DraftsResponse> {
  const { data } = await apiClient.get<DraftsResponse>('/admin/connectivity/drafts');
  return data;
}

export async function fetchConnectivitySubmissions(
  status: SubmissionFilterStatus = '',
): Promise<SubmissionsResponse> {
  const params = status ? { status } : undefined;
  const { data } = await apiClient.get<SubmissionsResponse>('/admin/connectivity/submissions', {
    params,
  });
  return data;
}

export async function fetchConnectivityFollowups(): Promise<FollowupsResponse> {
  const { data } = await apiClient.get<FollowupsResponse>('/admin/connectivity/followups');
  return data;
}

export async function sendFollowupReminder(followupId: string): Promise<unknown> {
  const { data } = await apiClient.post(
    `/admin/connectivity/followups/${encodeURIComponent(followupId)}/remind`,
  );
  return data;
}

export async function escalateFollowup(followupId: string): Promise<unknown> {
  const { data } = await apiClient.post(
    `/admin/connectivity/followups/${encodeURIComponent(followupId)}/escalate`,
  );
  return data;
}

export async function cancelFollowup(followupId: string, reason: string): Promise<unknown> {
  const { data } = await apiClient.post(
    `/admin/connectivity/followups/${encodeURIComponent(followupId)}/cancel`,
    { reason },
  );
  return data;
}

export async function fetchConnectivityEscalations(): Promise<EscalationsResponse> {
  const { data } = await apiClient.get<EscalationsResponse>('/admin/connectivity/escalations');
  return data;
}

export async function resolveConnectivityEscalation(
  escalationId: string,
  payload: ResolveEscalationPayload,
): Promise<unknown> {
  const { data } = await apiClient.post(
    `/admin/connectivity/escalations/${encodeURIComponent(escalationId)}/resolve`,
    payload,
  );
  return data;
}

export async function fetchConnectivityAudit(): Promise<ConnectivityAuditResponse> {
  const { data } = await apiClient.get<ConnectivityAuditResponse>('/admin/connectivity/audit');
  return data;
}

export async function retryConnectivityOutbox(outboxId: string): Promise<unknown> {
  const { data } = await apiClient.post(
    `/admin/connectivity/outbox/${encodeURIComponent(outboxId)}/retry`,
  );
  return data;
}

export async function fetchDepartmentFollowups(
  departmentId?: string,
): Promise<DepartmentFollowupsResponse> {
  const params = departmentId ? { department_id: departmentId } : undefined;
  const { data } = await apiClient.get<DepartmentFollowupsResponse>('/dept/followups', {
    params,
  });
  return data;
}
