import { apiClient } from './client';

export type AccountabilityVerificationStatus =
  | 'VERIFIED'
  | 'PROVISIONAL'
  | 'ESTIMATED'
  | 'UNVERIFIED'
  | 'PENDING'
  | 'REJECTED'
  | string;

export type AccountabilityApprovalStatus =
  | 'AUTO_APPROVED'
  | 'APPROVED'
  | 'PENDING_APPROVAL'
  | 'UNDER_REVIEW'
  | 'DISPUTED'
  | 'REVERSED'
  | 'REJECTED'
  | string;

export interface AccountabilityPeriod {
  period_id: string;
  label?: string | null;
  start_at?: string | null;
  end_at?: string | null;
  status?: string | null;
  is_active?: boolean;
}

export interface DepartmentScoreRef {
  department_id: string;
  department_name: string;
  current_score_bp?: number | null;
}

export interface CivicImpactSummary {
  period?: AccountabilityPeriod | null;
  configuration_required?: boolean;
  scoring_policy_version?: string | null;
  departments_evaluated?: number | null;
  departments_total?: number | null;
  average_score_bp?: number | null;
  top_department?: DepartmentScoreRef | null;
  lowest_department?: DepartmentScoreRef | null;
  total_deduction_bp?: number | null;
  total_restored_bp?: number | null;
  total_rewards_bp?: number | null;
  total_recovery_bp?: number | null;
  net_change_bp?: number | null;
  total_transactions?: number | null;
  pending_reviews?: number | null;
  tickets_total?: number | null;
  open_grievances?: number | null;
  overdue_grievances?: number | null;
  reopened_grievances?: number | null;
  resolved_within_sla?: number | null;
  sla_breaches?: number | null;
  affected_population_confirmed?: number | null;
  affected_population_estimated?: number | null;
  households_affected?: number | null;
  financial_impact_confirmed_paise?: number | null;
  financial_impact_estimated_paise?: number | null;
  overdue_impact_paise?: number | null;
  pending_impact_assessments?: number | null;
  verified_attributable_delay_seconds?: number | null;
  missing_data_sources?: string[];
  last_monitor_run_at?: string | null;
  last_reconciled_at?: string | null;
  reconciliation_ok?: boolean | null;
}

export interface DepartmentRanking {
  rank?: number | null;
  department_id: string;
  department_name: string;
  department_code?: string | null;
  starting_score_bp?: number | null;
  current_score_bp?: number | null;
  net_change_bp?: number | null;
  total_deduction_bp?: number | null;
  total_restored_bp?: number | null;
  total_rewards_bp?: number | null;
  total_recovery_bp?: number | null;
  rank_delta?: number | null;
  score_status?: string | null;
  evaluated?: boolean;
  evaluated_wo_count?: number | null;
  on_time_wo_count?: number | null;
  sla_compliance_pct_str?: string | null;
  incorrect_closure_count?: number | null;
  tickets_total?: number | null;
  open_grievances?: number | null;
  overdue_grievances?: number | null;
  reopened_grievances?: number | null;
  resolved_within_sla?: number | null;
  sla_breaches?: number | null;
  affected_population_confirmed?: number | null;
  affected_population_estimated?: number | null;
  financial_impact_confirmed_paise?: number | null;
  financial_impact_estimated_paise?: number | null;
  pending_reviews?: number | null;
  last_transaction_at?: string | null;
}

export interface RankingsResponse {
  period: AccountabilityPeriod | null;
  configuration_required: boolean;
  scoring_policy_version: string | null;
  rankings: DepartmentRanking[];
}

export interface ScoreTrendPoint {
  period_id?: string | null;
  date?: string | null;
  label?: string | null;
  score_bp: number | null;
  delta_bp?: number | null;
  transactions_count?: number | null;
}

export interface EventTypeBreakdown {
  event_type: string;
  count: number;
  net_change_bp: number;
}

export interface ScoreTransaction {
  tx_id: string;
  department_id: string;
  department_name?: string | null;
  period_id?: string | null;
  event_type: string;
  reason?: string | null;
  summary?: string | null;
  ticket_id?: string | null;
  work_order_id?: string | null;
  previous_score_bp: number | null;
  delta_bp: number | null;
  updated_score_bp: number | null;
  requested_delta_bp?: number | null;
  effective_delta_bp?: number | null;
  verification_status?: AccountabilityVerificationStatus | null;
  approval_status?: AccountabilityApprovalStatus | null;
  policy_version?: string | null;
  is_reversal?: boolean;
  reverses_tx_id?: string | null;
  reversed_by_tx_id?: string | null;
  created_by?: string | null;
  created_at?: string | null;
}

export interface DepartmentAccountabilityProfile {
  department_id: string;
  department_name: string;
  department_code?: string | null;
  period?: AccountabilityPeriod | null;
  scoring_policy_version?: string | null;
  configuration_required?: boolean;
  rank?: number | null;
  starting_score_bp?: number | null;
  current_score_bp?: number | null;
  net_change_bp?: number | null;
  total_deduction_bp?: number | null;
  total_restored_bp?: number | null;
  total_rewards_bp?: number | null;
  total_recovery_bp?: number | null;
  tickets_total?: number | null;
  open_grievances?: number | null;
  overdue_grievances?: number | null;
  reopened_grievances?: number | null;
  resolved_within_sla?: number | null;
  sla_breaches?: number | null;
  ranking_eligibility?: string | null;
  average_delay_hours?: number | null;
  affected_population_confirmed?: number | null;
  affected_population_estimated?: number | null;
  financial_impact_confirmed_paise?: number | null;
  financial_impact_estimated_paise?: number | null;
  pending_reviews?: number | null;
  recent_transactions?: ScoreTransaction[];
  score_trend?: ScoreTrendPoint[];
  breakdown_by_event_type?: EventTypeBreakdown[];
  missing_inputs?: string[];
}

export interface DepartmentTransactionsParams {
  period_id?: string;
  event_type?: string;
  limit?: number;
  offset?: number;
}

export interface DepartmentTransactionsResponse {
  transactions: ScoreTransaction[];
  total: number;
}

export interface TransactionCalculation {
  attributable_delay_hours?: number | null;
  attributable_delay_label?: string | null;
  deduction_rate_bp_per_hour?: number | null;
  deduction_rate_label?: string | null;
  severity_multiplier?: number | null;
  severity_label?: string | null;
  responsibility_factor?: number | null;
  responsibility_label?: string | null;
  workload_factor?: number | null;
  workload_label?: string | null;
  formula?: string | null;
  unrounded_result_bp?: number | null;
  unrounded_result_points?: number | null;
  unrounded_result_label?: string | null;
  rounding_method?: string | null;
  requested_delta_bp?: number | null;
  effective_delta_bp?: number | null;
  floor_applied?: boolean | null;
  cap_applied?: boolean | null;
  cap_reason?: string | null;
  final_delta_bp?: number | null;
}

export interface TransactionCommunityImpact {
  population_confirmed?: number | null;
  population_estimated?: number | null;
  population_method?: string | null;
  population_source_ref?: string | null;
  financial_confirmed_paise?: number | null;
  financial_estimated_paise?: number | null;
  financial_attributable_paise?: number | null;
  financial_basis?: string | null;
  missing_inputs?: string[];
}

export interface TransactionPolicyRef {
  version?: string | null;
  rule_id?: string | null;
  rule_name?: string | null;
  document_url?: string | null;
  effective_from?: string | null;
}

export interface TransactionEvidenceRef {
  evidence_id?: string | null;
  label?: string | null;
  type?: string | null;
  url?: string | null;
  source_ref?: string | null;
  verified_at?: string | null;
}

export interface TransactionAuditEntry {
  audit_id?: string | null;
  action: string;
  actor?: string | null;
  actor_role?: string | null;
  status?: string | null;
  note?: string | null;
  at?: string | null;
}

export interface ScoreTransactionDetail extends ScoreTransaction {
  grievance_title?: string | null;
  grievance_category?: string | null;
  work_order_status?: string | null;
  work_order_task_type?: string | null;
  calculation?: TransactionCalculation | null;
  community_impact?: TransactionCommunityImpact | null;
  policy_ref?: TransactionPolicyRef | null;
  evidence?: TransactionEvidenceRef[];
  audit_history?: TransactionAuditEntry[];
  review_id?: string | null;
  review_status?: string | null;
  restricted?: boolean;
}

export interface GrievancePopulationAssessment {
  affected_population_confirmed?: number | null;
  affected_population_estimated?: number | null;
  method?: string | null;
  status?: string | null;
  source_ref?: string | null;
  coverage?: string | null;
  verification_status?: AccountabilityVerificationStatus | null;
  confidence_note?: string | null;
  updated_at?: string | null;
}

export interface GrievanceFinancialImpact {
  status?: string | null;
  confirmed_paise?: number | null;
  estimated_paise?: number | null;
  pre_sla_paise?: number | null;
  post_sla_paise?: number | null;
  attributable_paise?: number | null;
  currency?: string | null;
  methodology?: string | null;
  source_ref?: string | null;
  missing_inputs?: string[];
  updated_at?: string | null;
}

export interface BlockingDepartmentRef {
  department_id?: string | null;
  department_name: string;
  work_order_id?: string | null;
  delay_hours?: number | null;
}

export interface GrievanceSlaAccountability {
  original_deadline?: string | null;
  current_deadline?: string | null;
  resolved_at?: string | null;
  is_overdue?: boolean | null;
  overdue_hours?: number | null;
  overdue_label?: string | null;
  attributable_delay_hours?: number | null;
  attributable_delay_label?: string | null;
  responsible_department_id?: string | null;
  responsible_department?: string | null;
  blocking_departments?: Array<BlockingDepartmentRef | string>;
}

export interface GrievanceAccountabilityBundle {
  ticket_id: string;
  restricted?: boolean;
  privacy_notice?: string | null;
  original_complaint?: string | null;
  ai_understood_issue?: string | null;
  supporting_source_text?: string | null;
  population?: GrievancePopulationAssessment | null;
  financial_impact?: GrievanceFinancialImpact | null;
  sla?: GrievanceSlaAccountability | null;
  total_deduction_bp?: number | null;
  total_recovery_bp?: number | null;
  net_change_bp?: number | null;
  current_deductions?: ScoreTransaction[];
  transactions?: ScoreTransaction[];
  configuration_required?: boolean;
  scoring_policy_version?: string | null;
}

export interface UpdateGrievanceImpactPayload {
  affected_population_confirmed?: number | null;
  affected_population_estimated?: number | null;
  population_method?: string | null;
  population_source_ref?: string | null;
  population_coverage?: string | null;
  population_verification_status?: string | null;
  financial_confirmed_paise?: number | null;
  financial_estimated_paise?: number | null;
  financial_pre_sla_paise?: number | null;
  financial_post_sla_paise?: number | null;
  financial_attributable_paise?: number | null;
  financial_methodology?: string | null;
  financial_source_ref?: string | null;
  notes?: string | null;
}

export interface AccountabilityPolicy {
  version: string;
  name?: string | null;
  description?: string | null;
  status?: string | null;
  is_active?: boolean;
  starting_score_bp?: number | null;
  floor_score_bp?: number | null;
  ceiling_score_bp?: number | null;
  deduction_rate_bp_per_hour?: number | null;
  rounding_method?: string | null;
  rules?: Record<string, unknown>;
  created_by?: string | null;
  created_at?: string | null;
  activated_by?: string | null;
  activated_at?: string | null;
}

export interface CreateAccountabilityPolicyPayload {
  version?: string;
  label?: string;
  name?: string;
  description?: string;
  base_score_bp?: number;
  starting_score_bp?: number;
  floor_score_bp?: number;
  ceiling_score_bp?: number;
  delay_unit?: string;
  deduction_rate_bp_per_hour?: number;
  rounding_mode?: string;
  rounding_method?: string;
  rates?: Record<string, string>;
  severity_multipliers?: Record<string, string>;
  positive_rules?: Record<string, string>;
  ranking_config?: Record<string, unknown>;
  rules?: Record<string, unknown>;
}

export interface ManualScoreTransactionPayload {
  department_id: string;
  period_id?: string;
  event_type: string;
  delta_bp: number;
  ticket_id?: string | null;
  work_order_id?: string | null;
  reason: string;
  evidence_refs?: string[];
  approval_note?: string;
}

export interface ReverseScoreTransactionPayload {
  reason: string;
  evidence_refs?: string[];
}

export interface AccountabilityReview {
  review_id: string;
  tx_id?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  ticket_id?: string | null;
  status: string;
  reason: string;
  requested_adjustment_bp?: number | null;
  approved_adjustment_bp?: number | null;
  evidence_refs?: string[];
  requested_by?: string | null;
  requested_at?: string | null;
  decided_by?: string | null;
  decided_at?: string | null;
  decision?: string | null;
  decision_note?: string | null;
}

export interface CreateReviewPayload {
  tx_id: string;
  reason: string;
  requested_adjustment_bp?: number | null;
  evidence_refs?: string[];
}

export interface DecideReviewPayload {
  decision: 'APPROVED' | 'REJECTED' | 'PARTIALLY_APPROVED' | string;
  approved_adjustment_bp?: number | null;
  decision_note: string;
}

export interface AccountabilityMonitorRunResult {
  run_id?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  evaluated_grievances?: number | null;
  transactions_created?: number | null;
  departments_updated?: number | null;
  skipped_reason?: string | null;
  configuration_required?: boolean;
  warnings?: string[];
}

export interface AccountabilityReconcileMismatch {
  department_id: string;
  department_name?: string | null;
  period_id?: string | null;
  stored_score_bp?: number | null;
  ledger_score_bp?: number | null;
  difference_bp?: number | null;
}

export interface AccountabilityReconcileResult {
  ok: boolean;
  checked_at?: string | null;
  departments_checked?: number | null;
  transactions_checked?: number | null;
  mismatches: AccountabilityReconcileMismatch[];
  notes?: string | null;
}

export interface DepartmentAiInsight {
  department_id: string;
  period_id?: string | null;
  summary?: string | null;
  key_drivers?: string[];
  recommendations?: string[];
  data_gaps?: string[];
  generated_at?: string | null;
  model?: string | null;
  unverified?: boolean;
}

export interface AccountabilityDataSource {
  source_id: string;
  name: string;
  source_type?: string | null;
  status?: string | null;
  coverage?: string | null;
  url?: string | null;
  last_synced_at?: string | null;
  record_count?: number | null;
  notes?: string | null;
}

export interface CreateDataSourcePayload {
  name: string;
  source_type?: string;
  status?: string;
  coverage?: string;
  url?: string;
  notes?: string;
}

const enc = encodeURIComponent;

function cleanParams(
  params: Record<string, string | number | undefined | null>,
): Record<string, string | number> {
  const out: Record<string, string | number> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    if (typeof value === 'string') {
      const trimmed = value.trim();
      if (trimmed.length > 0) out[key] = trimmed;
    } else if (typeof value === 'number' && Number.isFinite(value)) {
      out[key] = value;
    }
  }
  return out;
}

/**
 * Formats integer basis points (100 bp = 1.00 point) with exact two decimal places.
 * Examples:
 * - formatScoreBp(10000) -> "100.00"
 * - formatScoreBp(-1) -> "-0.01"
 * - formatScoreBp(1, true) -> "+0.01"
 * - formatScoreBp(null) -> "—"
 */
export function formatScoreBp(
  bp: number | null | undefined,
  signed = false,
): string {
  if (bp === null || bp === undefined || !Number.isFinite(bp)) return '—';
  const rounded = Math.round(bp);
  const abs = Math.abs(rounded);
  const whole = Math.floor(abs / 100);
  const frac = String(abs % 100).padStart(2, '0');
  const sign = rounded < 0 ? '-' : signed && rounded > 0 ? '+' : '';
  return `${sign}${whole}.${frac}`;
}

export function formatScoreOutOf100(bp: number | null | undefined): string {
  return `${formatScoreBp(bp)} / 100.00`;
}

/**
 * Formats integer INR paise (100 paise = ₹1.00) using Indian locale grouping, or "—" if missing.
 */
export function formatInrPaise(paise: number | null | undefined): string {
  if (paise === null || paise === undefined || !Number.isFinite(paise)) return '—';
  const rupees = Math.round(paise) / 100;
  try {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(rupees);
  } catch {
    const sign = rupees < 0 ? '-' : '';
    return `${sign}₹${Math.abs(rupees).toFixed(2)}`;
  }
}

/**
 * Allows only absolute http/https links so untrusted evidence or policy URLs cannot execute scripts.
 */
export function safeExternalUrl(url?: string | null): string | null {
  if (!url || typeof url !== 'string') return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

export async function getCivicImpactSummary(
  periodId?: string,
  signal?: AbortSignal,
): Promise<CivicImpactSummary> {
  const { data } = await apiClient.get<CivicImpactSummary>('/accountability/summary', {
    params: cleanParams({ period_id: periodId }),
    signal,
  });
  return data;
}

export async function getAccountabilityRankings(
  periodId?: string,
  signal?: AbortSignal,
): Promise<RankingsResponse> {
  const { data } = await apiClient.get<RankingsResponse>('/accountability/rankings', {
    params: cleanParams({ period_id: periodId }),
    signal,
  });
  return data;
}

export async function getDepartmentAccountability(
  deptId: string,
  periodId?: string,
  signal?: AbortSignal,
): Promise<DepartmentAccountabilityProfile> {
  const { data } = await apiClient.get<DepartmentAccountabilityProfile>(
    `/accountability/departments/${enc(deptId)}`,
    { params: cleanParams({ period_id: periodId }), signal },
  );
  return data;
}

export async function getDepartmentTransactions(
  deptId: string,
  params: DepartmentTransactionsParams = {},
  signal?: AbortSignal,
): Promise<DepartmentTransactionsResponse> {
  const { data } = await apiClient.get<DepartmentTransactionsResponse>(
    `/accountability/departments/${enc(deptId)}/transactions`,
    {
      params: cleanParams({
        period_id: params.period_id,
        event_type: params.event_type,
        limit: params.limit,
        offset: params.offset,
      }),
      signal,
    },
  );
  return data;
}

export async function getScoreTransactionDetail(
  txId: string,
  signal?: AbortSignal,
): Promise<ScoreTransactionDetail> {
  const { data } = await apiClient.get<ScoreTransactionDetail>(
    `/accountability/transactions/${enc(txId)}`,
    { signal },
  );
  return data;
}

export async function getGrievanceAccountability(
  ticketId: string,
  signal?: AbortSignal,
): Promise<GrievanceAccountabilityBundle> {
  const { data } = await apiClient.get<GrievanceAccountabilityBundle>(
    `/accountability/grievances/${enc(ticketId)}`,
    { signal },
  );
  return data;
}

export async function updateGrievanceImpact(
  ticketId: string,
  payload: UpdateGrievanceImpactPayload,
): Promise<GrievanceAccountabilityBundle> {
  const { data } = await apiClient.post<GrievanceAccountabilityBundle>(
    `/accountability/grievances/${enc(ticketId)}/impact`,
    payload,
  );
  return data;
}

export async function listAccountabilityPolicies(
  signal?: AbortSignal,
): Promise<{ policies: AccountabilityPolicy[] }> {
  const { data } = await apiClient.get<{ policies: AccountabilityPolicy[] }>(
    '/accountability/policies',
    { signal },
  );
  return data;
}

export async function createAccountabilityPolicy(
  payload: CreateAccountabilityPolicyPayload,
): Promise<AccountabilityPolicy> {
  const { data } = await apiClient.post<AccountabilityPolicy | { policy: AccountabilityPolicy }>(
    '/accountability/policies',
    payload,
  );
  return 'policy' in data ? data.policy : data;
}

export async function activateAccountabilityPolicy(
  version: string,
): Promise<AccountabilityPolicy> {
  const { data } = await apiClient.post<AccountabilityPolicy | { policy: AccountabilityPolicy }>(
    `/accountability/policies/${enc(version)}/activate`,
    {},
  );
  return 'policy' in data ? data.policy : data;
}

export async function createManualScoreTransaction(
  payload: ManualScoreTransactionPayload,
): Promise<ScoreTransactionDetail> {
  const { data } = await apiClient.post<
    ScoreTransactionDetail | { transaction: ScoreTransactionDetail }
  >('/accountability/transactions/manual', payload);
  return 'transaction' in data ? data.transaction : data;
}

export async function reverseScoreTransaction(
  txId: string,
  payload: ReverseScoreTransactionPayload,
): Promise<ScoreTransactionDetail> {
  const { data } = await apiClient.post<
    ScoreTransactionDetail | { transaction: ScoreTransactionDetail }
  >(`/accountability/transactions/${enc(txId)}/reverse`, payload);
  return 'transaction' in data ? data.transaction : data;
}

export async function listAccountabilityReviews(
  params: { status?: string; department_id?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<{ reviews: AccountabilityReview[]; total?: number }> {
  const { data } = await apiClient.get<{ reviews: AccountabilityReview[]; total?: number }>(
    '/accountability/reviews',
    { params: cleanParams(params), signal },
  );
  return data;
}

export async function createAccountabilityReview(
  payload: CreateReviewPayload,
): Promise<AccountabilityReview> {
  const { data } = await apiClient.post<AccountabilityReview>(
    '/accountability/reviews',
    payload,
  );
  return data;
}

export async function decideAccountabilityReview(
  reviewId: string,
  payload: DecideReviewPayload,
): Promise<AccountabilityReview> {
  const { data } = await apiClient.post<AccountabilityReview>(
    `/accountability/reviews/${enc(reviewId)}/decide`,
    payload,
  );
  return data;
}

export async function runAccountabilityMonitor(
  periodId?: string,
): Promise<AccountabilityMonitorRunResult> {
  const { data } = await apiClient.post<AccountabilityMonitorRunResult>(
    '/accountability/monitor/run',
    periodId ? { period_id: periodId } : {},
  );
  return data;
}

export async function reconcileAccountabilityLedger(
  periodId?: string,
  signal?: AbortSignal,
): Promise<AccountabilityReconcileResult> {
  const { data } = await apiClient.get<AccountabilityReconcileResult>(
    '/accountability/reconcile',
    { params: cleanParams({ period_id: periodId }), signal },
  );
  return data;
}

export async function getDepartmentAiInsight(
  deptId: string,
  periodId?: string,
  signal?: AbortSignal,
): Promise<DepartmentAiInsight> {
  const { data } = await apiClient.get<DepartmentAiInsight>(
    `/accountability/departments/${enc(deptId)}/ai-insight`,
    { params: cleanParams({ period_id: periodId }), signal },
  );
  return data;
}

export async function listAccountabilityDataSources(
  signal?: AbortSignal,
): Promise<{ data_sources: AccountabilityDataSource[] }> {
  const { data } = await apiClient.get<{ data_sources: AccountabilityDataSource[] }>(
    '/accountability/data-sources',
    { signal },
  );
  return data;
}

export async function createAccountabilityDataSource(
  payload: CreateDataSourcePayload,
): Promise<AccountabilityDataSource> {
  const { data } = await apiClient.post<AccountabilityDataSource>(
    '/accountability/data-sources',
    payload,
  );
  return data;
}
