import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Database,
  FilePlus2,
  Play,
  Plus,
  RefreshCw,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  activateAccountabilityPolicy,
  createAccountabilityDataSource,
  createAccountabilityPolicy,
  createManualScoreTransaction,
  decideAccountabilityReview,
  formatInrPaise,
  formatScoreBp,
  formatScoreOutOf100,
  getAccountabilityRankings,
  getCivicImpactSummary,
  getDepartmentAccountability,
  getDepartmentAiInsight,
  getDepartmentTransactions,
  listAccountabilityDataSources,
  listAccountabilityPolicies,
  listAccountabilityReviews,
  reconcileAccountabilityLedger,
  reverseScoreTransaction,
  runAccountabilityMonitor,
  safeExternalUrl,
  type AccountabilityMonitorRunResult,
  type AccountabilityPolicy,
  type AccountabilityReconcileResult,
  type AccountabilityReview,
  type DepartmentAiInsight,
  type DepartmentRanking,
  type ScoreTransaction,
  type ScoreTransactionDetail,
} from '../../api/accountability';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { formatIstShort } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
  UnverifiedAiBadge,
  type StatusTone,
} from '../../components/ui/Primitives';
import { TransactionDetailDrawer } from '../../components/accountability/TransactionDetailDrawer';

type TabKey =
  | 'overview'
  | 'rankings'
  | 'profile'
  | 'reviews'
  | 'policy'
  | 'reconcile';

const PAGE_SIZE = 20;

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: 'overview', label: 'Overview' },
  { key: 'rankings', label: 'Rankings' },
  { key: 'profile', label: 'Department Profile' },
  { key: 'reviews', label: 'Reviews & Appeals' },
  { key: 'policy', label: 'Scoring Policy' },
  { key: 'reconcile', label: 'Reconciliation' },
];

const DEFAULT_POLICY_RULES_JSON = JSON.stringify(
  {
    impact_rules: {},
    workload_config: { enabled: false },
  },
  null,
  2,
);

function formatDelaySeconds(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  return `${(seconds / 3600).toFixed(1)}h`;
}

function parseEvidenceRefs(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return new Intl.NumberFormat('en-IN').format(value);
}

function computeSlaPct(
  within: number | null | undefined,
  breaches: number | null | undefined,
): string {
  if (
    within === null ||
    within === undefined ||
    !Number.isFinite(within) ||
    breaches === null ||
    breaches === undefined ||
    !Number.isFinite(breaches)
  ) {
    return '—';
  }
  const total = within + breaches;
  if (total <= 0) return '—';
  return `${((within / total) * 100).toFixed(1)}%`;
}

function deltaToneClass(bp: number | null | undefined): string {
  if (bp === null || bp === undefined || !Number.isFinite(bp)) return 'text-muted';
  if (bp > 0) return 'text-allow';
  if (bp < 0) return 'text-block';
  return 'text-muted';
}

function eligibilityLabel(row: DepartmentRanking): string {
  if (row.score_status && row.score_status.trim()) {
    return row.score_status.trim().toUpperCase().replace(/\s+/g, '_');
  }
  return row.evaluated ? 'PROVISIONAL' : 'NOT_YET_EVALUATED';
}

function eligibilityTone(status: string): StatusTone {
  const s = status.toUpperCase();
  if (s === 'ELIGIBLE' || s === 'ACTIVE' || s === 'VERIFIED' || s === 'APPROVED') return 'success';
  if (s === 'PROVISIONAL' || s === 'OPEN' || s === 'PENDING' || s === 'PARTIALLY_APPROVED' || s === 'UNDER_REVIEW') {
    return 'warning';
  }
  if (s === 'REJECTED' || s === 'REVERSED' || s === 'DISPUTED' || s === 'BREACHED') return 'danger';
  return 'neutral';
}

function humanizeToken(raw?: string | null): string {
  if (!raw) return '—';
  return raw
    .replace(/[_-]+/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(' ');
}

const KpiTile: React.FC<{
  label: string;
  value: string;
  hint?: string;
  valueClassName?: string;
}> = ({ label, value, hint, valueClassName = 'text-ink' }) => (
  <div className="rounded-[12px] border border-line bg-surface px-4 py-3.5 flex flex-col gap-1 min-w-0">
    <span className="text-[12px] font-medium text-muted leading-4">
      <Tr text={label} />
    </span>
    <span className={`text-[20px] font-semibold leading-7 tabular-nums break-words ${valueClassName}`}>
      {value}
    </span>
    {hint ? (
      <span className="text-[11px] text-muted leading-4">
        <Tr text={hint} />
      </span>
    ) : null}
  </div>
);

const ConfigRequiredBanner: React.FC<{ message?: string }> = ({ message }) => (
  <div
    role="status"
    className="rounded-[12px] border border-ask/30 bg-ask-bg px-4 py-3.5 flex items-start gap-3 text-[13px]"
  >
    <AlertTriangle className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
    <div className="min-w-0">
      <div className="font-semibold text-ask">
        <Tr text="Configuration Required" />
      </div>
      <p className="m-0 mt-0.5 text-ink leading-5">
        <Tr
          text={
            message ||
            'Automatic scoring is disabled until an approved scoring policy is activated. Verified records can still be inspected without fabricated point changes.'
          }
        />
      </p>
    </div>
  </div>
);

export const AccountabilityPage: React.FC = () => {
  const queryClient = useQueryClient();
  const colors = useThemeColors();
  const user = useAuthStore((s) => s.user);
  const role = user?.role ?? '';
  const isAdmin = role === 'admin';
  const canSupervise = role === 'admin' || role === 'supervisor';

  const [tab, setTab] = useState<TabKey>('overview');
  const [selectedDeptId, setSelectedDeptId] = useState<string>('');
  const [eventTypeFilter, setEventTypeFilter] = useState<string>('');
  const [txOffset, setTxOffset] = useState<number>(0);
  const [selectedTxId, setSelectedTxId] = useState<string | null>(null);
  const [monitorResult, setMonitorResult] = useState<AccountabilityMonitorRunResult | null>(null);
  const [reconcileResult, setReconcileResult] = useState<AccountabilityReconcileResult | null>(null);
  const [aiInsight, setAiInsight] = useState<DepartmentAiInsight | null>(null);
  const [reviewStatusFilter, setReviewStatusFilter] = useState<string>('ALL');

  // Reversal modal
  const [reversalTx, setReversalTx] = useState<ScoreTransactionDetail | null>(null);
  const [reversalReason, setReversalReason] = useState('');
  const [reversalEvidence, setReversalEvidence] = useState('');

  // Manual adjustment modal
  const [manualOpen, setManualOpen] = useState(false);
  const [manualEventType, setManualEventType] = useState('CORRECTION');
  const [manualDeltaPoints, setManualDeltaPoints] = useState('');
  const [manualTicketId, setManualTicketId] = useState('');
  const [manualWorkOrderId, setManualWorkOrderId] = useState('');
  const [manualReason, setManualReason] = useState('');
  const [manualEvidence, setManualEvidence] = useState('');
  const [manualApprovalNote, setManualApprovalNote] = useState('');
  const [manualError, setManualError] = useState<string | null>(null);

  // Review decision modal
  const [activeReview, setActiveReview] = useState<AccountabilityReview | null>(null);
  const [reviewDecision, setReviewDecision] = useState<'APPROVED' | 'REJECTED'>('APPROVED');
  const [reviewApprovedPoints, setReviewApprovedPoints] = useState('');
  const [reviewDecisionNote, setReviewDecisionNote] = useState('');
  const [reviewError, setReviewError] = useState<string | null>(null);

  // Draft policy builder modal (explicit admin inputs — zero fake auto-seeded rates)
  const [policyModalOpen, setPolicyModalOpen] = useState(false);
  const [policyName, setPolicyName] = useState('');
  const [policyDescription, setPolicyDescription] = useState('');
  const [policyBaseScore, setPolicyBaseScore] = useState('100.00');
  const [policyFloorScore, setPolicyFloorScore] = useState('0.00');
  const [policyCeilingScore, setPolicyCeilingScore] = useState('100.00');
  const [policyDelayUnit, setPolicyDelayUnit] = useState('HOUR');
  const [policySlaDelayRate, setPolicySlaDelayRate] = useState('');
  const [policyReopenRate, setPolicyReopenRate] = useState('');
  const [policyOnTimeReward, setPolicyOnTimeReward] = useState('');
  const [policySevLow, setPolicySevLow] = useState('1.00');
  const [policySevMedium, setPolicySevMedium] = useState('1.00');
  const [policySevHigh, setPolicySevHigh] = useState('1.50');
  const [policySevCritical, setPolicySevCritical] = useState('2.00');
  const [policyMinEvaluatedWos, setPolicyMinEvaluatedWos] = useState('1');
  const [policyRounding, setPolicyRounding] = useState('ROUND_HALF_UP');
  const [policyShowAdvanced, setPolicyShowAdvanced] = useState(false);
  const [policyRulesJson, setPolicyRulesJson] = useState(DEFAULT_POLICY_RULES_JSON);
  const [policyError, setPolicyError] = useState<string | null>(null);

  // Data source modal
  const [sourceModalOpen, setSourceModalOpen] = useState(false);
  const [sourceName, setSourceName] = useState('');
  const [sourceType, setSourceType] = useState('');
  const [sourceCoverage, setSourceCoverage] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [sourceNotes, setSourceNotes] = useState('');

  const trEventTypePlaceholder = useTr('Filter by event type');

  const summaryQuery = useQuery({
    queryKey: ['accountability', 'summary'],
    queryFn: ({ signal }) => getCivicImpactSummary(undefined, signal),
    staleTime: 60_000,
    retry: 1,
  });

  const rankingsQuery = useQuery({
    queryKey: ['accountability', 'rankings'],
    queryFn: ({ signal }) => getAccountabilityRankings(undefined, signal),
    staleTime: 60_000,
    retry: 1,
  });

  const dataSourcesQuery = useQuery({
    queryKey: ['accountability', 'data-sources'],
    queryFn: ({ signal }) => listAccountabilityDataSources(signal),
    enabled: tab === 'overview',
    staleTime: 60_000,
    retry: 1,
  });

  const rankings = rankingsQuery.data?.rankings ?? [];
  const effectiveDeptId = selectedDeptId || rankings[0]?.department_id || '';

  const deptProfileQuery = useQuery({
    queryKey: ['accountability', 'department', effectiveDeptId],
    queryFn: ({ signal }) => getDepartmentAccountability(effectiveDeptId, undefined, signal),
    enabled: tab === 'profile' && Boolean(effectiveDeptId),
    staleTime: 60_000,
    retry: 1,
  });

  const deptTxQuery = useQuery({
    queryKey: ['accountability', 'department-txs', effectiveDeptId, eventTypeFilter, txOffset],
    queryFn: ({ signal }) =>
      getDepartmentTransactions(
        effectiveDeptId,
        {
          event_type: eventTypeFilter.trim() || undefined,
          limit: PAGE_SIZE,
          offset: txOffset,
        },
        signal,
      ),
    enabled: tab === 'profile' && Boolean(effectiveDeptId),
    staleTime: 60_000,
    placeholderData: (previous) => previous,
    retry: 1,
  });

  const reviewsQuery = useQuery({
    queryKey: ['accountability', 'reviews', reviewStatusFilter],
    queryFn: ({ signal }) =>
      listAccountabilityReviews(
        { status: reviewStatusFilter === 'ALL' ? undefined : reviewStatusFilter, limit: 100 },
        signal,
      ),
    enabled: tab === 'reviews',
    staleTime: 60_000,
    placeholderData: (previous) => previous,
    retry: 1,
  });

  const policiesQuery = useQuery({
    queryKey: ['accountability', 'policies'],
    queryFn: ({ signal }) => listAccountabilityPolicies(signal),
    enabled: tab === 'policy',
    staleTime: 60_000,
    retry: 1,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['accountability'] });
  };

  const monitorMutation = useMutation({
    mutationFn: () => runAccountabilityMonitor(),
    onSuccess: (res) => {
      setMonitorResult(res);
      if (res.configuration_required) {
        toast.info('Monitor sweep skipped: configuration required');
      } else {
        toast.success('Monitor sweep completed');
      }
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to run accountability monitor sweep'));
    },
  });

  const reconcileMutation = useMutation({
    mutationFn: () => reconcileAccountabilityLedger(),
    onSuccess: (res) => {
      setReconcileResult(res);
      if (res.ok) {
        toast.success('Ledger reconciliation verified');
      } else {
        toast.error(`Reconciliation found ${res.mismatches.length} mismatch(es)`);
      }
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to reconcile ledger'));
    },
  });

  const aiInsightMutation = useMutation({
    mutationFn: (deptId: string) => getDepartmentAiInsight(deptId),
    onSuccess: (data) => {
      setAiInsight(data);
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to generate accountability insight'));
    },
  });

  const reverseMutation = useMutation({
    mutationFn: (vars: { txId: string; reason: string; evidence_refs: string[] }) =>
      reverseScoreTransaction(vars.txId, {
        reason: vars.reason,
        evidence_refs: vars.evidence_refs.length > 0 ? vars.evidence_refs : undefined,
      }),
    onSuccess: () => {
      toast.success('Compensating reversal recorded');
      setReversalTx(null);
      setReversalReason('');
      setReversalEvidence('');
      setSelectedTxId(null);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to reverse transaction'));
    },
  });

  const manualMutation = useMutation({
    mutationFn: createManualScoreTransaction,
    onSuccess: () => {
      toast.success('Manual score adjustment recorded');
      setManualOpen(false);
      setManualDeltaPoints('');
      setManualTicketId('');
      setManualWorkOrderId('');
      setManualReason('');
      setManualEvidence('');
      setManualApprovalNote('');
      setManualError(null);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to record manual adjustment'));
    },
  });

  const decideReviewMutation = useMutation({
    mutationFn: (vars: {
      reviewId: string;
      decision: 'APPROVED' | 'REJECTED';
      approved_adjustment_bp?: number | null;
      decision_note: string;
    }) =>
      decideAccountabilityReview(vars.reviewId, {
        decision: vars.decision,
        approved_adjustment_bp: vars.approved_adjustment_bp,
        decision_note: vars.decision_note,
      }),
    onSuccess: () => {
      toast.success('Review decision recorded');
      setActiveReview(null);
      setReviewDecisionNote('');
      setReviewApprovedPoints('');
      setReviewError(null);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to record review decision'));
    },
  });

  const createPolicyMutation = useMutation({
    mutationFn: createAccountabilityPolicy,
    onSuccess: (created) => {
      toast.success(`Draft policy V${String(created.version ?? '').replace(/^V/i, '')} created`);
      setPolicyModalOpen(false);
      setPolicyName('');
      setPolicyDescription('');
      setPolicySlaDelayRate('');
      setPolicyReopenRate('');
      setPolicyOnTimeReward('');
      setPolicyError(null);
      void queryClient.invalidateQueries({ queryKey: ['accountability', 'policies'] });
      void queryClient.invalidateQueries({ queryKey: ['accountability', 'summary'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to create scoring policy'));
    },
  });

  const activatePolicyMutation = useMutation({
    mutationFn: (version: string) => activateAccountabilityPolicy(version),
    onSuccess: (activated) => {
      toast.success(`Policy ${activated.version} activated`);
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to activate scoring policy'));
    },
  });

  const createSourceMutation = useMutation({
    mutationFn: createAccountabilityDataSource,
    onSuccess: () => {
      toast.success('Data source registered');
      setSourceModalOpen(false);
      setSourceName('');
      setSourceType('');
      setSourceCoverage('');
      setSourceUrl('');
      setSourceNotes('');
      void queryClient.invalidateQueries({ queryKey: ['accountability', 'data-sources'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to register data source'));
    },
  });

  const summary = summaryQuery.data;
  const transactions: ScoreTransaction[] = deptTxQuery.data?.transactions ?? [];
  const totalTransactions = deptTxQuery.data?.total ?? 0;

  const chartData = useMemo(
    () =>
      transactions
        .slice()
        .reverse()
        .map((tx) => ({
          label: tx.created_at ? formatIstShort(tx.created_at) : tx.tx_id,
          txId: tx.tx_id,
          delta:
            tx.delta_bp !== null && tx.delta_bp !== undefined && Number.isFinite(tx.delta_bp)
              ? tx.delta_bp / 100
              : 0,
          rawBp: tx.delta_bp ?? 0,
        })),
    [transactions],
  );

  const tooltipStyle = useMemo(
    () => ({
      backgroundColor: colors.surface,
      borderColor: colors.border,
      borderRadius: 8,
      color: colors.text,
      fontSize: 12,
    }),
    [colors],
  );

  const policies: AccountabilityPolicy[] = policiesQuery.data?.policies ?? [];
  const activePolicy = policies.find((p) => p.is_active) ?? null;

  const configurationRequired = Boolean(
    summary?.configuration_required || rankingsQuery.data?.configuration_required,
  );

  const openDepartmentProfile = (deptId: string) => {
    setSelectedDeptId(deptId);
    setTxOffset(0);
    setEventTypeFilter('');
    setAiInsight(null);
    setTab('profile');
  };

  const handleSubmitReversal = (e: React.FormEvent) => {
    e.preventDefault();
    if (!reversalTx) return;
    if (reversalReason.trim().length < 5) {
      toast.error('Please enter a reversal reason (at least 5 characters)');
      return;
    }
    reverseMutation.mutate({
      txId: reversalTx.tx_id,
      reason: reversalReason.trim(),
      evidence_refs: parseEvidenceRefs(reversalEvidence),
    });
  };

  const handleSubmitManual = (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveDeptId) {
      setManualError('Select a department first.');
      return;
    }
    const parsedPoints = Number(manualDeltaPoints);
    if (!Number.isFinite(parsedPoints) || parsedPoints === 0) {
      setManualError('Enter a non-zero point adjustment (e.g. -0.50 or +1.00).');
      return;
    }
    if (manualReason.trim().length < 5) {
      setManualError('Provide a reason of at least 5 characters.');
      return;
    }
    setManualError(null);
    manualMutation.mutate({
      department_id: effectiveDeptId,
      event_type: manualEventType.trim() || 'CORRECTION',
      delta_bp: Math.round(parsedPoints * 100),
      ticket_id: manualTicketId.trim() || undefined,
      work_order_id: manualWorkOrderId.trim() || undefined,
      reason: manualReason.trim(),
      evidence_refs: parseEvidenceRefs(manualEvidence),
      approval_note: manualApprovalNote.trim() || undefined,
    });
  };

  const handleSubmitDecision = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeReview) return;
    if (reviewDecisionNote.trim().length < 5) {
      setReviewError('Decision note is required (at least 5 characters).');
      return;
    }
    let approvedBp: number | null | undefined = undefined;
    if (reviewApprovedPoints.trim()) {
      const parsed = Number(reviewApprovedPoints);
      if (!Number.isFinite(parsed)) {
        setReviewError('Approved adjustment must be a valid number.');
        return;
      }
      approvedBp = Math.round(parsed * 100);
    }
    setReviewError(null);
    decideReviewMutation.mutate({
      reviewId: activeReview.review_id,
      decision: reviewDecision,
      approved_adjustment_bp: approvedBp,
      decision_note: reviewDecisionNote.trim(),
    });
  };

  const handleSubmitPolicy = (e: React.FormEvent) => {
    e.preventDefault();
    if (!policyName.trim()) {
      setPolicyError('Policy label / name is required.');
      return;
    }
    const basePts = Number(policyBaseScore);
    const floorPts = Number(policyFloorScore);
    const ceilingPts = Number(policyCeilingScore);
    const minWos = Number(policyMinEvaluatedWos);
    if (!Number.isFinite(basePts) || !Number.isFinite(floorPts) || !Number.isFinite(ceilingPts)) {
      setPolicyError('Base, floor, and ceiling scores must be valid decimal numbers.');
      return;
    }
    if (floorPts < 0 || ceilingPts <= floorPts || basePts < floorPts || basePts > ceilingPts) {
      setPolicyError('Ensure 0 <= floor <= base <= ceiling.');
      return;
    }
    if (!Number.isInteger(minWos) || minWos < 1) {
      setPolicyError('Minimum evaluated work orders must be an integer >= 1.');
      return;
    }
    const rates: Record<string, string> = {};
    if (policySlaDelayRate.trim()) {
      const r = Number(policySlaDelayRate.trim());
      if (!Number.isFinite(r) || r < 0) {
        setPolicyError('SLA delay rate must be a non-negative decimal number.');
        return;
      }
      rates.SLA_DELAY = policySlaDelayRate.trim();
    }
    if (policyReopenRate.trim()) {
      const r = Number(policyReopenRate.trim());
      if (!Number.isFinite(r) || r < 0) {
        setPolicyError('Reopen / dispute penalty must be a non-negative decimal number.');
        return;
      }
      rates.REOPEN_PENALTY = policyReopenRate.trim();
    }
    const positiveRules: Record<string, string> = {};
    if (policyOnTimeReward.trim()) {
      const r = Number(policyOnTimeReward.trim());
      if (!Number.isFinite(r) || r < 0) {
        setPolicyError('On-time citizen-confirmed reward must be a non-negative decimal number.');
        return;
      }
      positiveRules.ON_TIME_CITIZEN_CONFIRMED = policyOnTimeReward.trim();
    }
    if (!Object.keys(rates).length && !Object.keys(positiveRules).length) {
      setPolicyError('Enter at least one approved rate (SLA delay, reopen penalty, or positive reward).');
      return;
    }
    const severityMultipliers: Record<string, string> = {
      LOW: policySevLow.trim() || '1.00',
      MEDIUM: policySevMedium.trim() || '1.00',
      HIGH: policySevHigh.trim() || '1.50',
      CRITICAL: policySevCritical.trim() || '2.00',
    };
    let advancedRules: Record<string, unknown> = {};
    if (policyShowAdvanced && policyRulesJson.trim()) {
      try {
        const parsed = JSON.parse(policyRulesJson);
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setPolicyError('Advanced rules JSON must be an object.');
          return;
        }
        advancedRules = parsed as Record<string, unknown>;
      } catch {
        setPolicyError('Advanced rules JSON is invalid.');
        return;
      }
    }
    setPolicyError(null);
    createPolicyMutation.mutate({
      label: policyName.trim(),
      name: policyName.trim(),
      description: policyDescription.trim() || undefined,
      base_score_bp: Math.round(basePts * 100),
      starting_score_bp: Math.round(basePts * 100),
      floor_score_bp: Math.round(floorPts * 100),
      ceiling_score_bp: Math.round(ceilingPts * 100),
      delay_unit: policyDelayUnit,
      rounding_mode: policyRounding,
      rounding_method: policyRounding,
      rates,
      severity_multipliers: severityMultipliers,
      positive_rules: positiveRules,
      ranking_config: { min_evaluated_work_orders: minWos },
      rules: advancedRules,
    });
  };

  const handleSubmitSource = (e: React.FormEvent) => {
    e.preventDefault();
    if (!sourceName.trim()) {
      toast.error('Data source name is required');
      return;
    }
    createSourceMutation.mutate({
      name: sourceName.trim(),
      source_type: sourceType.trim() || undefined,
      coverage: sourceCoverage.trim() || undefined,
      url: sourceUrl.trim() || undefined,
      notes: sourceNotes.trim() || undefined,
    });
  };

  const profile = deptProfileQuery.data;
  const profileEvaluated =
    profile?.current_score_bp !== null &&
    profile?.current_score_bp !== undefined &&
    Number.isFinite(profile.current_score_bp);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Impact & Accountability"
        subtitle="Verified civic impact, workload-adjusted department scores, immutable ledger transactions, and scoring policies"
        actions={
          <>
            {canSupervise && tab === 'overview' ? (
              <Button
                variant="primary"
                size="sm"
                loading={monitorMutation.isPending}
                icon={<Play className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                onClick={() => monitorMutation.mutate()}
              >
                <Tr text="Run Monitor Sweep" />
              </Button>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              loading={summaryQuery.isFetching || rankingsQuery.isFetching}
              icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
              onClick={invalidateAll}
            >
              <Tr text="Refresh" />
            </Button>
          </>
        }
      />

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Impact & Accountability sections"
        className="flex items-center gap-1.5 overflow-x-auto pb-1 hairline-b"
      >
        {TABS.map((t) => {
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.key)}
              className={`h-9 px-3.5 rounded-[8px] text-[13px] font-semibold whitespace-nowrap shrink-0 transition-colors duration-120 cursor-pointer border ${
                active
                  ? 'bg-accent text-on-accent border-transparent'
                  : 'bg-surface text-muted border-transparent hover:bg-raised hover:text-ink'
              }`}
            >
              <Tr text={t.label} />
            </button>
          );
        })}
      </div>

      {configurationRequired && tab !== 'policy' ? <ConfigRequiredBanner /> : null}

      {/* Monitor Sweep Result Banner */}
      {monitorResult && tab === 'overview' ? (
        <div
          role="status"
          className={`rounded-[12px] border px-4 py-3 text-[13px] flex flex-col gap-1.5 ${
            monitorResult.configuration_required
              ? 'border-ask/30 bg-ask-bg text-ink'
              : 'border-allow/30 bg-allow-bg text-ink'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">
              <Tr
                text={
                  monitorResult.configuration_required
                    ? 'Monitor sweep: configuration_required'
                    : 'Monitor sweep completed'
                }
              />
            </span>
            {monitorResult.completed_at ? (
              <span className="text-[12px] text-muted tabular-nums">
                {formatIstShort(monitorResult.completed_at)}
              </span>
            ) : null}
          </div>
          {monitorResult.skipped_reason ? (
            <p className="m-0 text-ink">{monitorResult.skipped_reason}</p>
          ) : (
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted tabular-nums">
              <span>
                <Tr text="Evaluated grievances:" /> {formatCount(monitorResult.evaluated_grievances)}
              </span>
              <span>
                <Tr text="Transactions created:" /> {formatCount(monitorResult.transactions_created)}
              </span>
              <span>
                <Tr text="Departments updated:" /> {formatCount(monitorResult.departments_updated)}
              </span>
            </div>
          )}
          {monitorResult.warnings && monitorResult.warnings.length > 0 ? (
            <ul className="m-0 pl-4 list-disc text-[12px] text-ink">
              {monitorResult.warnings.map((w, i) => (
                <li key={`${i}-${w}`}>{w}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {/* OVERVIEW TAB */}
      {tab === 'overview' ? (
        summaryQuery.isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
            <SkeletonCard lines={2} />
            <SkeletonCard lines={2} />
            <SkeletonCard lines={2} />
            <SkeletonCard lines={2} />
          </div>
        ) : summaryQuery.error ? (
          <ErrorBanner
            message={getApiErrorMessage(summaryQuery.error, 'Unable to load civic impact summary')}
            onRetry={() => void summaryQuery.refetch()}
          />
        ) : (
          <div className="flex flex-col gap-5">
            {/* Score Summary Header Card */}
            <Card className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="flex flex-col gap-1">
                <span className="text-[12px] font-medium text-muted">
                  <Tr text="Average department score" />
                </span>
                <div className="text-[28px] font-semibold leading-9 tabular-nums text-ink">
                  {formatScoreOutOf100(summary?.average_score_bp)}
                </div>
                {summary?.average_score_bp == null ? (
                  <span className="text-[12px] text-muted">
                    <Tr text="Awaiting verified performance records" />
                  </span>
                ) : null}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 lg:gap-6">
                <div className="flex flex-col gap-0.5">
                  <span className="text-[11px] font-medium text-muted">
                    <Tr text="Points deducted" />
                  </span>
                  <span className={`text-[16px] font-semibold tabular-nums ${deltaToneClass(summary?.total_deduction_bp)}`}>
                    {formatScoreBp(summary?.total_deduction_bp, true)}
                  </span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-[11px] font-medium text-muted">
                    <Tr text="Points restored" />
                  </span>
                  <span className={`text-[16px] font-semibold tabular-nums ${deltaToneClass(summary?.total_restored_bp ?? summary?.total_recovery_bp)}`}>
                    {formatScoreBp(summary?.total_restored_bp ?? summary?.total_recovery_bp, true)}
                  </span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-[11px] font-medium text-muted">
                    <Tr text="Positive rewards" />
                  </span>
                  <span className={`text-[16px] font-semibold tabular-nums ${deltaToneClass(summary?.total_rewards_bp)}`}>
                    {formatScoreBp(summary?.total_rewards_bp, true)}
                  </span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-[11px] font-medium text-muted">
                    <Tr text="Net change" />
                  </span>
                  <span className={`text-[16px] font-semibold tabular-nums ${deltaToneClass(summary?.net_change_bp)}`}>
                    {formatScoreBp(summary?.net_change_bp, true)}
                  </span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-[11px] font-medium text-muted">
                    <Tr text="Active policy" />
                  </span>
                  <span className="text-[14px] font-semibold font-mono-code text-ink">
                    {summary?.scoring_policy_version || '—'}
                  </span>
                </div>
              </div>
            </Card>

            {/* Real Operational Grievance Stats (from DB) */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <KpiTile
                label="Total grievances"
                value={formatCount(summary?.tickets_total)}
                hint="Live database count"
              />
              <KpiTile
                label="Open grievances"
                value={formatCount(summary?.open_grievances)}
                hint="Pending completion"
              />
              <KpiTile
                label="Overdue grievances"
                value={formatCount(summary?.overdue_grievances)}
                valueClassName={(summary?.overdue_grievances ?? 0) > 0 ? 'text-block' : 'text-ink'}
                hint="Past SLA deadline"
              />
              <KpiTile
                label="Reopened / disputed"
                value={formatCount(summary?.reopened_grievances)}
                valueClassName={(summary?.reopened_grievances ?? 0) > 0 ? 'text-ask' : 'text-ink'}
                hint="Extra penalty applies"
              />
            </div>

            {/* 10 Required Civic Impact KPIs */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <KpiTile
                label="Verified affected population"
                value={formatCount(summary?.affected_population_confirmed)}
                hint={
                  summary?.affected_population_confirmed == null ? 'Data unavailable' : undefined
                }
              />
              <KpiTile
                label="Estimated affected population"
                value={formatCount(summary?.affected_population_estimated)}
                hint={
                  summary?.affected_population_estimated == null ? 'Data unavailable' : undefined
                }
              />
              <KpiTile
                label="Affected households"
                value={formatCount(summary?.households_affected)}
                hint={summary?.households_affected == null ? 'Data unavailable' : undefined}
              />
              <KpiTile
                label="Confirmed financial losses"
                value={formatInrPaise(summary?.financial_impact_confirmed_paise)}
                hint={
                  summary?.financial_impact_confirmed_paise == null ? 'Data unavailable' : undefined
                }
              />
              <KpiTile
                label="Estimated economic impact"
                value={formatInrPaise(summary?.financial_impact_estimated_paise)}
                hint={
                  summary?.financial_impact_estimated_paise == null ? 'Data unavailable' : undefined
                }
              />
              <KpiTile
                label="Additional overdue impact"
                value={formatInrPaise(summary?.overdue_impact_paise)}
                hint={summary?.overdue_impact_paise == null ? 'Data unavailable' : undefined}
              />
              <KpiTile
                label="Active overdue grievances"
                value={formatCount(summary?.overdue_grievances)}
                hint={summary?.overdue_grievances == null ? 'Data unavailable' : undefined}
              />
              <KpiTile
                label="Verified attributable delay"
                value={formatDelaySeconds(summary?.verified_attributable_delay_seconds)}
                hint={summary?.verified_attributable_delay_seconds == null ? 'Data unavailable' : undefined}
              />
              <KpiTile
                label="Departments evaluated"
                value={
                  summary?.departments_evaluated != null && summary?.departments_total != null
                    ? `${formatCount(summary.departments_evaluated)} / ${formatCount(summary.departments_total)}`
                    : formatCount(summary?.departments_evaluated)
                }
                hint={summary?.departments_evaluated == null ? 'Data unavailable' : undefined}
              />
              <KpiTile
                label="Pending impact assessments"
                value={formatCount(summary?.pending_impact_assessments)}
                hint={summary?.pending_impact_assessments == null ? 'Data unavailable' : undefined}
              />
            </div>

            {/* Operational metadata */}
            <Card className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-[13px]">
              <div>
                <div className="text-[11px] font-medium text-muted">
                  <Tr text="Verified transactions" />
                </div>
                <div className="font-semibold text-ink tabular-nums mt-0.5">
                  {formatCount(summary?.total_transactions)}
                </div>
              </div>
              <div>
                <div className="text-[11px] font-medium text-muted">
                  <Tr text="Pending reviews" />
                </div>
                <div className="font-semibold text-ink tabular-nums mt-0.5">
                  {formatCount(summary?.pending_reviews)}
                </div>
              </div>
              <div>
                <div className="text-[11px] font-medium text-muted">
                  <Tr text="Last monitor sweep" />
                </div>
                <div className="font-medium text-ink tabular-nums mt-0.5">
                  {summary?.last_monitor_run_at ? formatIstShort(summary.last_monitor_run_at) : '—'}
                </div>
              </div>
              <div>
                <div className="text-[11px] font-medium text-muted">
                  <Tr text="Reconciliation status" />
                </div>
                <div className="mt-0.5">
                  {summary?.reconciliation_ok === true ? (
                    <StatusChip label="Verified" tone="success" />
                  ) : summary?.reconciliation_ok === false ? (
                    <StatusChip label="Discrepancy" tone="danger" />
                  ) : (
                    <span className="text-muted font-medium">—</span>
                  )}
                </div>
              </div>
            </Card>

            {summary?.missing_data_sources && summary.missing_data_sources.length > 0 ? (
              <div className="rounded-[10px] border border-ask/30 bg-ask-bg px-4 py-3 text-[13px]">
                <div className="font-semibold text-ask mb-1">
                  <Tr text="Missing data sources" />
                </div>
                <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                  {summary.missing_data_sources.map((src, i) => (
                    <li key={`${i}-${src}`}>{src}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            {/* Data Sources Section */}
            <Card padding="none" className="overflow-hidden">
              <div className="px-4 py-3.5 bg-raised hairline-b flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Database className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <h2 className="text-[15px] font-semibold text-ink">
                    <Tr text="Data Sources" />
                  </h2>
                </div>
                {isAdmin ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Plus className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                    onClick={() => setSourceModalOpen(true)}
                  >
                    <Tr text="Register Source" />
                  </Button>
                ) : null}
              </div>

              {dataSourcesQuery.isLoading ? (
                <div className="p-4">
                  <SkeletonCard lines={2} />
                </div>
              ) : dataSourcesQuery.error ? (
                <div className="p-4 text-[13px] text-muted">
                  <Tr text="Unable to load registered data sources." />
                </div>
              ) : (dataSourcesQuery.data?.data_sources ?? []).length === 0 ? (
                <div className="px-4 py-6 text-[13px] text-muted">
                  <Tr text="No external data sources registered yet. Connect verified census, municipal asset, or financial reference feeds before estimating community impact." />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px] border-collapse">
                    <thead>
                      <tr className="hairline-b bg-surface text-[12px] text-muted">
                        <th className="py-2.5 px-4 font-semibold"><Tr text="Source" /></th>
                        <th className="py-2.5 px-3 font-semibold"><Tr text="Type" /></th>
                        <th className="py-2.5 px-3 font-semibold"><Tr text="Status" /></th>
                        <th className="py-2.5 px-3 font-semibold"><Tr text="Coverage" /></th>
                        <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Records" /></th>
                        <th className="py-2.5 px-4 font-semibold"><Tr text="Last synced" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {(dataSourcesQuery.data?.data_sources ?? []).map((src) => {
                        const href = safeExternalUrl(src.url);
                        return (
                          <tr key={src.source_id} className="hairline-t hover:bg-raised/60">
                            <td className="py-2.5 px-4 font-medium text-ink">
                              {href ? (
                                <a
                                  href={href}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                                >
                                  {src.name}
                                </a>
                              ) : (
                                src.name
                              )}
                              {src.notes ? (
                                <div className="text-[11px] text-muted font-normal mt-0.5">
                                  {src.notes}
                                </div>
                              ) : null}
                            </td>
                            <td className="py-2.5 px-3 text-muted">{humanizeToken(src.source_type)}</td>
                            <td className="py-2.5 px-3">
                              {src.status ? (
                                <StatusChip
                                  label={humanizeToken(src.status)}
                                  tone={eligibilityTone(src.status)}
                                />
                              ) : (
                                <span className="text-muted">—</span>
                              )}
                            </td>
                            <td className="py-2.5 px-3 text-ink">{src.coverage || '—'}</td>
                            <td className="py-2.5 px-3 text-right tabular-nums text-ink">
                              {formatCount(src.record_count)}
                            </td>
                            <td className="py-2.5 px-4 text-muted tabular-nums">
                              {src.last_synced_at ? formatIstShort(src.last_synced_at) : '—'}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        )
      ) : null}

      {/* RANKINGS TAB */}
      {tab === 'rankings' ? (
        rankingsQuery.isLoading ? (
          <SkeletonCard lines={6} />
        ) : rankingsQuery.error ? (
          <ErrorBanner
            message={getApiErrorMessage(rankingsQuery.error, 'Unable to load department rankings')}
            onRetry={() => void rankingsQuery.refetch()}
          />
        ) : rankings.length === 0 ? (
          <EmptyState
            icon={<Scale className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />}
            title="No department rankings available"
            description="Verified department evaluations will appear here once an approved scoring policy is active and performance records are collected."
          />
        ) : (
          <Card padding="none" className="overflow-hidden">
            <div className="px-4 py-3.5 bg-raised hairline-b flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-[15px] font-semibold text-ink">
                  <Tr text="Workload-Adjusted Department Leaderboard" />
                </h2>
                <p className="text-[12px] text-muted mt-0.5">
                  <Tr text="Select any department row to inspect its score breakdown and transaction ledger." />
                </p>
              </div>
              {rankingsQuery.data?.scoring_policy_version ? (
                <span className="text-[12px] font-mono-code text-muted">
                  <Tr text="Policy" />: {rankingsQuery.data.scoring_policy_version}
                </span>
              ) : null}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px] border-collapse">
                <thead>
                  <tr className="hairline-b bg-surface text-[12px] text-muted whitespace-nowrap">
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Rank" /></th>
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Department" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Score" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Net change" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Deducted" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Restored" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Rewards" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Evaluated WOs" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="SLA %" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Open" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Overdue" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Reopened" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Verified pop" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Est. impact" /></th>
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Eligibility" /></th>
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Updated" /></th>
                  </tr>
                </thead>
                <tbody>
                  {rankings.map((row) => {
                    const elig = eligibilityLabel(row);
                    return (
                      <tr
                        key={row.department_id}
                        tabIndex={0}
                        onClick={() => openDepartmentProfile(row.department_id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            openDepartmentProfile(row.department_id);
                          }
                        }}
                        className="hairline-t hover:bg-raised cursor-pointer transition-colors duration-120 whitespace-nowrap"
                      >
                        <td className="py-2.5 px-3 tabular-nums font-medium text-ink">
                          {row.rank != null ? `#${row.rank}` : '—'}
                        </td>
                        <td className="py-2.5 px-3">
                          <div className="font-semibold text-ink">{row.department_name}</div>
                          <div className="text-[11px] font-mono-code text-muted">
                            {row.department_code || row.department_id}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono-code font-semibold text-ink tabular-nums">
                          {formatScoreOutOf100(row.current_score_bp)}
                        </td>
                        <td className={`py-2.5 px-3 text-right font-mono-code tabular-nums ${deltaToneClass(row.net_change_bp)}`}>
                          {formatScoreBp(row.net_change_bp, true)}
                        </td>
                        <td className={`py-2.5 px-3 text-right font-mono-code tabular-nums ${deltaToneClass(row.total_deduction_bp)}`}>
                          {formatScoreBp(row.total_deduction_bp, true)}
                        </td>
                        <td className={`py-2.5 px-3 text-right font-mono-code tabular-nums ${deltaToneClass(row.total_restored_bp ?? row.total_recovery_bp)}`}>
                          {formatScoreBp(row.total_restored_bp ?? row.total_recovery_bp, true)}
                        </td>
                        <td className={`py-2.5 px-3 text-right font-mono-code tabular-nums ${deltaToneClass(row.total_rewards_bp)}`}>
                          {formatScoreBp(row.total_rewards_bp, true)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-ink tabular-nums">
                          {formatCount(row.evaluated_wo_count)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-ink tabular-nums">
                          {row.sla_compliance_pct_str
                            ? `${row.sla_compliance_pct_str}%`
                            : computeSlaPct(row.resolved_within_sla, row.sla_breaches)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-ink tabular-nums">
                          {formatCount(row.open_grievances)}
                        </td>
                        <td className={`py-2.5 px-3 text-right tabular-nums ${(row.overdue_grievances ?? 0) > 0 ? 'text-block font-semibold' : 'text-ink'}`}>
                          {formatCount(row.overdue_grievances)}
                        </td>
                        <td className={`py-2.5 px-3 text-right tabular-nums ${(row.reopened_grievances ?? 0) > 0 ? 'text-ask font-semibold' : 'text-ink'}`}>
                          {formatCount(row.reopened_grievances)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-ink tabular-nums">
                          {formatCount(row.affected_population_confirmed)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-ink tabular-nums">
                          {formatInrPaise(row.financial_impact_estimated_paise)}
                        </td>
                        <td className="py-2.5 px-3">
                          <StatusChip label={elig} tone={eligibilityTone(elig)} />
                        </td>
                        <td className="py-2.5 px-3 text-muted tabular-nums">
                          {row.last_transaction_at ? formatIstShort(row.last_transaction_at) : '—'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        )
      ) : null}

      {/* DEPARTMENT PROFILE TAB */}
      {tab === 'profile' ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
            <div className="w-full sm:max-w-[340px]">
              <Select
                label="Department"
                value={effectiveDeptId}
                onChange={(e) => {
                  setSelectedDeptId(e.target.value);
                  setTxOffset(0);
                  setEventTypeFilter('');
                  setAiInsight(null);
                }}
              >
                {rankings.length === 0 ? (
                  <option value="">No departments available</option>
                ) : (
                  rankings.map((d) => (
                    <option key={d.department_id} value={d.department_id}>
                      {d.department_name} ({d.department_code || d.department_id})
                    </option>
                  ))
                )}
              </Select>
            </div>

            {effectiveDeptId ? (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  loading={aiInsightMutation.isPending}
                  icon={<BrainCircuit className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                  onClick={() => aiInsightMutation.mutate(effectiveDeptId)}
                >
                  <Tr text="AI Accountability Insight" />
                </Button>
                {isAdmin ? (
                  <Button
                    variant="primary"
                    size="sm"
                    icon={<Plus className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                    onClick={() => {
                      setManualError(null);
                      setManualOpen(true);
                    }}
                  >
                    <Tr text="Manual Adjustment" />
                  </Button>
                ) : null}
              </div>
            ) : null}
          </div>

          {!effectiveDeptId ? (
            <EmptyState
              icon={<Scale className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />}
              title="No department selected"
              description="Departments will appear here once accountability rankings are available."
            />
          ) : deptProfileQuery.isLoading ? (
            <SkeletonCard lines={6} />
          ) : deptProfileQuery.error ? (
            <ErrorBanner
              message={getApiErrorMessage(deptProfileQuery.error, 'Unable to load department profile')}
              onRetry={() => void deptProfileQuery.refetch()}
            />
          ) : (
            <>
              {/* Profile Header Card */}
              <Card className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-[18px] font-semibold text-ink">
                      {profile?.department_name || effectiveDeptId}
                    </h2>
                    <span className="text-[12px] font-mono-code text-muted">
                      {profile?.department_code || effectiveDeptId}
                    </span>
                    {profile?.rank != null ? (
                      <StatusChip label={`Rank #${profile.rank}`} tone="neutral" />
                    ) : null}
                  </div>
                  <div className="text-[28px] font-semibold leading-9 tabular-nums text-ink mt-1">
                    {formatScoreOutOf100(profile?.current_score_bp)}
                  </div>
                  {!profileEvaluated ? (
                    <span className="text-[12px] text-muted">
                      <Tr text="Awaiting verified performance records" />
                    </span>
                  ) : null}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 lg:gap-6">
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Points deducted" />
                    </div>
                    <div className={`text-[16px] font-semibold font-mono-code tabular-nums ${deltaToneClass(profile?.total_deduction_bp)}`}>
                      {formatScoreBp(profile?.total_deduction_bp, true)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Points restored" />
                    </div>
                    <div className={`text-[16px] font-semibold font-mono-code tabular-nums ${deltaToneClass(profile?.total_restored_bp ?? profile?.total_recovery_bp)}`}>
                      {formatScoreBp(profile?.total_restored_bp ?? profile?.total_recovery_bp, true)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Positive rewards" />
                    </div>
                    <div className={`text-[16px] font-semibold font-mono-code tabular-nums ${deltaToneClass(profile?.total_rewards_bp)}`}>
                      {formatScoreBp(profile?.total_rewards_bp, true)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Net change" />
                    </div>
                    <div className={`text-[16px] font-semibold font-mono-code tabular-nums ${deltaToneClass(profile?.net_change_bp)}`}>
                      {formatScoreBp(profile?.net_change_bp, true)}
                    </div>
                  </div>
                </div>
              </Card>

              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                <KpiTile
                  label="SLA compliance"
                  value={computeSlaPct(profile?.resolved_within_sla, profile?.sla_breaches)}
                />
                <KpiTile label="Total grievances" value={formatCount(profile?.tickets_total)} />
                <KpiTile label="Open grievances" value={formatCount(profile?.open_grievances)} />
                <KpiTile
                  label="Overdue grievances"
                  value={formatCount(profile?.overdue_grievances)}
                  valueClassName={(profile?.overdue_grievances ?? 0) > 0 ? 'text-block' : 'text-ink'}
                />
                <KpiTile
                  label="Reopened / disputed"
                  value={formatCount(profile?.reopened_grievances)}
                  valueClassName={(profile?.reopened_grievances ?? 0) > 0 ? 'text-ask' : 'text-ink'}
                />
              </div>

              {/* Lazy AI Insight Panel */}
              {aiInsight ? (
                <Card className="flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <BrainCircuit className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <h3 className="text-[14px] font-semibold text-ink">
                        <Tr text="AI Accountability Insight" />
                      </h3>
                    </div>
                    <UnverifiedAiBadge />
                  </div>
                  {aiInsight.summary ? (
                    <p className="m-0 text-[13px] leading-5 text-ink">{aiInsight.summary}</p>
                  ) : null}
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
                    <div>
                      <div className="font-semibold text-muted mb-1"><Tr text="Key drivers" /></div>
                      {aiInsight.key_drivers && aiInsight.key_drivers.length > 0 ? (
                        <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                          {aiInsight.key_drivers.map((d, i) => <li key={`${i}-${d}`}>{d}</li>)}
                        </ul>
                      ) : <span className="text-muted">—</span>}
                    </div>
                    <div>
                      <div className="font-semibold text-muted mb-1"><Tr text="Recommendations" /></div>
                      {aiInsight.recommendations && aiInsight.recommendations.length > 0 ? (
                        <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                          {aiInsight.recommendations.map((r, i) => <li key={`${i}-${r}`}>{r}</li>)}
                        </ul>
                      ) : <span className="text-muted">—</span>}
                    </div>
                    <div>
                      <div className="font-semibold text-muted mb-1"><Tr text="Data gaps" /></div>
                      {aiInsight.data_gaps && aiInsight.data_gaps.length > 0 ? (
                        <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                          {aiInsight.data_gaps.map((g, i) => <li key={`${i}-${g}`}>{g}</li>)}
                        </ul>
                      ) : <span className="text-muted">—</span>}
                    </div>
                  </div>
                </Card>
              ) : null}

              {/* Score Movement Chart (ONLY when real transactions exist) */}
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h3 className="text-[14px] font-semibold text-ink">
                    <Tr text="Score movement waterfall" />
                  </h3>
                  <span className="text-[12px] text-muted">
                    <Tr text="Basis points converted to exact 2-decimal score deltas" />
                  </span>
                </div>
                {transactions.length === 0 ? (
                  <div className="rounded-[10px] border border-line bg-raised px-4 py-8 text-center">
                    <div className="text-[13px] font-semibold text-ink">
                      <Tr text="No verified transactions available" />
                    </div>
                    <p className="m-0 mt-1 text-[12px] text-muted">
                      <Tr text="Score movement bars will appear once actual ledger transactions are recorded." />
                    </p>
                  </div>
                ) : (
                  <div className="h-[240px] w-full min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke={colors.border} vertical={false} />
                        <XAxis
                          dataKey="label"
                          tick={{ fill: colors.muted, fontSize: 11 }}
                          axisLine={{ stroke: colors.border }}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{ fill: colors.muted, fontSize: 11 }}
                          axisLine={{ stroke: colors.border }}
                          tickLine={false}
                          tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${v.toFixed(2)}`}
                        />
                        <ReferenceLine y={0} stroke={colors.muted} />
                        <Tooltip
                          contentStyle={tooltipStyle}
                          formatter={(val: unknown) => {
                            const num = typeof val === 'number' ? val : Number(val);
                            return [`${num > 0 ? '+' : ''}${num.toFixed(2)} pts`, 'Change'];
                          }}
                        />
                        <Bar dataKey="delta" radius={[4, 4, 0, 0]}>
                          {chartData.map((entry) => (
                            <Cell
                              key={entry.txId}
                              fill={entry.rawBp >= 0 ? colors.allow : colors.block}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Card>

              {/* Point Transaction Ledger */}
              <Card padding="none" className="overflow-hidden">
                <div className="px-4 py-3.5 bg-raised hairline-b flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h3 className="text-[15px] font-semibold text-ink">
                      <Tr text="Point Transaction Ledger" />
                    </h3>
                    <p className="text-[12px] text-muted mt-0.5">
                      <Tr text="Click any transaction row to inspect exact formula, policy rule, evidence, and audit trail." />
                    </p>
                  </div>
                  <div className="w-full sm:w-[220px]">
                    <Input
                      aria-label="Filter by event type"
                      placeholder={trEventTypePlaceholder}
                      value={eventTypeFilter}
                      onChange={(e) => {
                        setEventTypeFilter(e.target.value);
                        setTxOffset(0);
                      }}
                    />
                  </div>
                </div>

                {deptTxQuery.isLoading ? (
                  <div className="p-4">
                    <SkeletonCard lines={4} />
                  </div>
                ) : deptTxQuery.error ? (
                  <div className="p-4">
                    <ErrorBanner
                      message={getApiErrorMessage(deptTxQuery.error, 'Unable to load point transaction ledger')}
                      onRetry={() => void deptTxQuery.refetch()}
                    />
                  </div>
                ) : transactions.length === 0 ? (
                  <div className="px-6 py-10 text-center">
                    <div className="text-[14px] font-semibold text-ink">
                      <Tr text="No verified transactions available" />
                    </div>
                    <p className="m-0 mt-1.5 text-[13px] text-muted max-w-[520px] mx-auto leading-5">
                      <Tr text="Point changes will appear after actual performance events are recorded. Every score change requires a policy rule and supporting evidence." />
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-[13px] border-collapse">
                        <thead>
                          <tr className="hairline-b bg-surface text-[12px] text-muted whitespace-nowrap">
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Date" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Tx ID" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Grievance" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="WO" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Reason" /></th>
                            <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Change" /></th>
                            <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Balance" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Policy" /></th>
                            <th className="py-2.5 px-3 font-semibold"><Tr text="Status" /></th>
                          </tr>
                        </thead>
                        <tbody>
                          {transactions.map((tx) => (
                            <tr
                              key={tx.tx_id}
                              tabIndex={0}
                              onClick={() => setSelectedTxId(tx.tx_id)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault();
                                  setSelectedTxId(tx.tx_id);
                                }
                              }}
                              className="hairline-t hover:bg-raised cursor-pointer transition-colors duration-120"
                            >
                              <td className="py-2.5 px-3 text-muted tabular-nums whitespace-nowrap">
                                {tx.created_at ? formatIstShort(tx.created_at) : '—'}
                              </td>
                              <td className="py-2.5 px-3 font-mono-code text-[12px] font-medium text-ink whitespace-nowrap">
                                {tx.tx_id}
                              </td>
                              <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                                {tx.ticket_id || '—'}
                              </td>
                              <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                                {tx.work_order_id || '—'}
                              </td>
                              <td className="py-2.5 px-3 text-ink max-w-[260px] truncate">
                                {tx.summary || tx.reason || humanizeToken(tx.event_type)}
                              </td>
                              <td
                                className={`py-2.5 px-3 text-right font-mono-code font-semibold tabular-nums whitespace-nowrap ${deltaToneClass(tx.delta_bp)}`}
                              >
                                {formatScoreBp(tx.delta_bp, true)}
                              </td>
                              <td className="py-2.5 px-3 text-right font-mono-code text-ink tabular-nums whitespace-nowrap">
                                {formatScoreOutOf100(tx.updated_score_bp)}
                              </td>
                              <td className="py-2.5 px-3 font-mono-code text-[12px] text-muted whitespace-nowrap">
                                {tx.policy_version || '—'}
                              </td>
                              <td className="py-2.5 px-3 whitespace-nowrap">
                                {tx.verification_status ? (
                                  <StatusChip
                                    label={humanizeToken(tx.verification_status)}
                                    tone={eligibilityTone(tx.verification_status)}
                                  />
                                ) : tx.approval_status ? (
                                  <StatusChip
                                    label={humanizeToken(tx.approval_status)}
                                    tone={eligibilityTone(tx.approval_status)}
                                  />
                                ) : (
                                  <span className="text-muted">—</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {totalTransactions > PAGE_SIZE ? (
                      <div className="px-4 py-3 hairline-t bg-raised flex items-center justify-between gap-2 text-[12px] text-muted">
                        <span className="tabular-nums">
                          {txOffset + 1}–{Math.min(txOffset + PAGE_SIZE, totalTransactions)} / {totalTransactions}
                        </span>
                        <div className="flex items-center gap-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={txOffset === 0}
                            onClick={() => setTxOffset((o) => Math.max(0, o - PAGE_SIZE))}
                          >
                            <Tr text="Previous" />
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={txOffset + PAGE_SIZE >= totalTransactions}
                            onClick={() => setTxOffset((o) => o + PAGE_SIZE)}
                          >
                            <Tr text="Next" />
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </>
                )}
              </Card>
            </>
          )}
        </div>
      ) : null}

      {/* REVIEWS & APPEALS TAB */}
      {tab === 'reviews' ? (
        <div className="flex flex-col gap-4">
          <div className="flex items-end justify-between gap-3">
            <div className="w-full max-w-[220px]">
              <Select
                label="Status filter"
                value={reviewStatusFilter}
                onChange={(e) => setReviewStatusFilter(e.target.value)}
              >
                <option value="ALL">All statuses</option>
                <option value="OPEN">Open</option>
                <option value="APPROVED">Approved</option>
                <option value="PARTIALLY_APPROVED">Partially Approved</option>
                <option value="REJECTED">Rejected</option>
              </Select>
            </div>
          </div>

          {reviewsQuery.isLoading ? (
            <SkeletonCard lines={5} />
          ) : reviewsQuery.error ? (
            <ErrorBanner
              message={getApiErrorMessage(reviewsQuery.error, 'Unable to load review requests')}
              onRetry={() => void reviewsQuery.refetch()}
            />
          ) : (reviewsQuery.data?.reviews ?? []).length === 0 ? (
            <EmptyState
              icon={<Scale className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />}
              title="No review requests"
              description="Department challenges and appeal requests will appear here when submitted."
            />
          ) : (
            <Card padding="none" className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px] border-collapse">
                  <thead>
                    <tr className="hairline-b bg-surface text-[12px] text-muted whitespace-nowrap">
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Review ID" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Department" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Tx ID" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Reason" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Status" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Requested" /></th>
                      <th className="py-2.5 px-3 font-semibold"><Tr text="Decision note" /></th>
                      {canSupervise ? (
                        <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Action" /></th>
                      ) : null}
                    </tr>
                  </thead>
                  <tbody>
                    {(reviewsQuery.data?.reviews ?? []).map((rev) => {
                      const isOpen = rev.status.toUpperCase() === 'OPEN' || rev.status.toUpperCase() === 'PENDING';
                      return (
                        <tr key={rev.review_id} className="hairline-t hover:bg-raised/60">
                          <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                            {rev.review_id}
                          </td>
                          <td className="py-2.5 px-3 text-ink whitespace-nowrap">
                            {rev.department_name || rev.department_id || '—'}
                          </td>
                          <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                            {rev.tx_id || '—'}
                          </td>
                          <td className="py-2.5 px-3 text-ink max-w-[260px]">{rev.reason}</td>
                          <td className="py-2.5 px-3 whitespace-nowrap">
                            <StatusChip
                              label={humanizeToken(rev.status)}
                              tone={eligibilityTone(rev.status)}
                            />
                          </td>
                          <td className="py-2.5 px-3 text-muted tabular-nums whitespace-nowrap">
                            {rev.requested_at ? formatIstShort(rev.requested_at) : '—'}
                          </td>
                          <td className="py-2.5 px-3 text-muted max-w-[220px]">
                            {rev.decision_note || '—'}
                          </td>
                          {canSupervise ? (
                            <td className="py-2.5 px-3 text-right whitespace-nowrap">
                              {isOpen ? (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => {
                                    setActiveReview(rev);
                                    setReviewDecision('APPROVED');
                                    setReviewApprovedPoints('');
                                    setReviewDecisionNote('');
                                    setReviewError(null);
                                  }}
                                >
                                  <Tr text="Decide" />
                                </Button>
                              ) : (
                                <span className="text-[12px] text-muted">—</span>
                              )}
                            </td>
                          ) : null}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      ) : null}

      {/* SCORING POLICY TAB */}
      {tab === 'policy' ? (
        <div className="flex flex-col gap-4">
          {policiesQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : policiesQuery.error ? (
            <ErrorBanner
              message={getApiErrorMessage(policiesQuery.error, 'Unable to load scoring policies')}
              onRetry={() => void policiesQuery.refetch()}
            />
          ) : (
            <>
              {!activePolicy ? (
                <ConfigRequiredBanner message="Automatic scoring is disabled until an approved scoring policy is activated. Create a draft policy JSON and activate it to begin live evaluations." />
              ) : (
                <Card className="flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="w-4 h-4 text-allow shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <h2 className="text-[15px] font-semibold text-ink">
                        <Tr text="Active Approved Policy" />: <span className="font-mono-code">{activePolicy.version}</span>
                      </h2>
                    </div>
                    <StatusChip label="ACTIVE" tone="success" />
                  </div>
                  {activePolicy.description ? (
                    <p className="m-0 text-[13px] text-muted">{activePolicy.description}</p>
                  ) : null}
                  <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-[12px]">
                    <div>
                      <div className="text-muted"><Tr text="Starting score" /></div>
                      <div className="font-mono-code font-semibold text-ink mt-0.5">
                        {formatScoreOutOf100(activePolicy.starting_score_bp)}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted"><Tr text="SLA rate / unit" /></div>
                      <div className="font-mono-code font-semibold text-ink mt-0.5">
                        {String((activePolicy.rules?.rates as Record<string, unknown> | undefined)?.SLA_DELAY ?? formatScoreBp(activePolicy.deduction_rate_bp_per_hour))}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted"><Tr text="Reopen penalty" /></div>
                      <div className="font-mono-code font-semibold text-block mt-0.5">
                        {String((activePolicy.rules?.rates as Record<string, unknown> | undefined)?.REOPEN_PENALTY ?? '—')}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted"><Tr text="On-time reward" /></div>
                      <div className="font-mono-code font-semibold text-allow mt-0.5">
                        {String((activePolicy.rules?.positive_rules as Record<string, unknown> | undefined)?.ON_TIME_CITIZEN_CONFIRMED ?? '—')}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted"><Tr text="Floor / Ceiling" /></div>
                      <div className="font-mono-code font-semibold text-ink mt-0.5">
                        {formatScoreBp(activePolicy.floor_score_bp)} / {formatScoreBp(activePolicy.ceiling_score_bp)}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted"><Tr text="Rounding" /></div>
                      <div className="font-mono-code font-semibold text-ink mt-0.5">
                        {activePolicy.rounding_method || '—'}
                      </div>
                    </div>
                  </div>
                </Card>
              )}

              <Card padding="none" className="overflow-hidden">
                <div className="px-4 py-3.5 bg-raised hairline-b flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[15px] font-semibold text-ink">
                    <Tr text="Policy Versions" />
                  </h3>
                  {isAdmin ? (
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<FilePlus2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                      onClick={() => {
                        setPolicyError(null);
                        setPolicyModalOpen(true);
                      }}
                    >
                      <Tr text="Create Draft Policy" />
                    </Button>
                  ) : null}
                </div>

                {policies.length === 0 ? (
                  <div className="px-4 py-8 text-center text-[13px] text-muted">
                    <Tr text="No scoring policy versions exist yet." />
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-[13px] border-collapse">
                      <thead>
                        <tr className="hairline-b bg-surface text-[12px] text-muted whitespace-nowrap">
                          <th className="py-2.5 px-4 font-semibold"><Tr text="Version" /></th>
                          <th className="py-2.5 px-3 font-semibold"><Tr text="Name" /></th>
                          <th className="py-2.5 px-3 font-semibold"><Tr text="Status" /></th>
                          <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Rate / hr" /></th>
                          <th className="py-2.5 px-3 font-semibold"><Tr text="Created" /></th>
                          {isAdmin ? (
                            <th className="py-2.5 px-4 font-semibold text-right"><Tr text="Action" /></th>
                          ) : null}
                        </tr>
                      </thead>
                      <tbody>
                        {policies.map((p) => (
                          <tr key={p.version} className="hairline-t hover:bg-raised/60">
                            <td className="py-2.5 px-4 font-mono-code font-semibold text-ink">
                              {p.version}
                            </td>
                            <td className="py-2.5 px-3 text-ink">{p.name || '—'}</td>
                            <td className="py-2.5 px-3">
                              <StatusChip
                                label={p.is_active ? 'ACTIVE' : humanizeToken(p.status || 'DRAFT')}
                                tone={p.is_active ? 'success' : 'neutral'}
                              />
                            </td>
                            <td className="py-2.5 px-3 text-right font-mono-code tabular-nums text-ink">
                              {formatScoreBp(p.deduction_rate_bp_per_hour)}
                            </td>
                            <td className="py-2.5 px-3 text-muted tabular-nums whitespace-nowrap">
                              {p.created_at ? formatIstShort(p.created_at) : '—'}
                            </td>
                            {isAdmin ? (
                              <td className="py-2.5 px-4 text-right">
                                {p.is_active ? (
                                  <span className="text-[12px] text-allow font-medium">
                                    <Tr text="Live" />
                                  </span>
                                ) : (
                                  <Button
                                    size="sm"
                                    variant="secondary"
                                    loading={
                                      activatePolicyMutation.isPending &&
                                      activatePolicyMutation.variables === p.version
                                    }
                                    onClick={() => activatePolicyMutation.mutate(p.version)}
                                  >
                                    <Tr text="Activate" />
                                  </Button>
                                )}
                              </td>
                            ) : null}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </>
          )}
        </div>
      ) : null}

      {/* RECONCILIATION TAB */}
      {tab === 'reconcile' ? (
        <div className="flex flex-col gap-4">
          <Card className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">
                <Tr text="Ledger Reconciliation" />
              </h2>
              <p className="m-0 mt-1 text-[13px] text-muted">
                <Tr text="Verifies that every department score matches 100.00 + sum(effective_delta) across all recorded ledger transactions." />
              </p>
            </div>
            <Button
              variant="primary"
              size="sm"
              loading={reconcileMutation.isPending}
              icon={<CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
              onClick={() => reconcileMutation.mutate()}
            >
              <Tr text="Run Reconciliation" />
            </Button>
          </Card>

          {reconcileResult ? (
            <Card className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusChip
                    label={reconcileResult.ok ? 'Reconciled' : 'Discrepancies Found'}
                    tone={reconcileResult.ok ? 'success' : 'danger'}
                  />
                  {reconcileResult.checked_at ? (
                    <span className="text-[12px] text-muted tabular-nums">
                      {formatIstShort(reconcileResult.checked_at)}
                    </span>
                  ) : null}
                </div>
                <div className="flex items-center gap-4 text-[12px] text-muted tabular-nums">
                  <span>
                    <Tr text="Departments checked:" /> {formatCount(reconcileResult.departments_checked)}
                  </span>
                  <span>
                    <Tr text="Transactions checked:" /> {formatCount(reconcileResult.transactions_checked)}
                  </span>
                </div>
              </div>

              {reconcileResult.notes ? (
                <p className="m-0 text-[13px] text-ink">{reconcileResult.notes}</p>
              ) : null}

              {reconcileResult.mismatches.length === 0 ? (
                <div className="rounded-[10px] border border-allow/30 bg-allow-bg px-4 py-3 text-[13px] text-allow font-medium">
                  <Tr text="All checked department scores reconcile exactly with the immutable transaction ledger." />
                </div>
              ) : (
                <div className="overflow-x-auto rounded-[10px] border border-line">
                  <table className="w-full text-left text-[13px] border-collapse">
                    <thead>
                      <tr className="hairline-b bg-raised text-[12px] text-muted">
                        <th className="py-2.5 px-3 font-semibold"><Tr text="Department" /></th>
                        <th className="py-2.5 px-3 font-semibold"><Tr text="Period" /></th>
                        <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Stored Score" /></th>
                        <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Ledger Score" /></th>
                        <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Difference" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {reconcileResult.mismatches.map((m, idx) => (
                        <tr key={`${m.department_id}-${m.period_id ?? idx}`} className="hairline-t">
                          <td className="py-2.5 px-3 font-medium text-ink">
                            {m.department_name || m.department_id}
                          </td>
                          <td className="py-2.5 px-3 font-mono-code text-[12px] text-muted">
                            {m.period_id || '—'}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono-code tabular-nums text-ink">
                            {formatScoreOutOf100(m.stored_score_bp)}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono-code tabular-nums text-ink">
                            {formatScoreOutOf100(m.ledger_score_bp)}
                          </td>
                          <td className={`py-2.5 px-3 text-right font-mono-code font-semibold tabular-nums ${deltaToneClass(m.difference_bp)}`}>
                            {formatScoreBp(m.difference_bp, true)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          ) : null}
        </div>
      ) : null}

      {/* Transaction Detail Drawer */}
      <TransactionDetailDrawer
        txId={selectedTxId}
        onClose={() => setSelectedTxId(null)}
        canReverse={isAdmin}
        onReverse={(tx) => {
          setReversalTx(tx);
          setReversalReason('');
          setReversalEvidence('');
        }}
      />

      {/* Reversal Modal (Admin only) */}
      <Modal
        open={Boolean(reversalTx)}
        onClose={() => setReversalTx(null)}
        title="Compensating Reversal"
        subtitle={reversalTx ? `Transaction ${reversalTx.tx_id}` : undefined}
      >
        <form onSubmit={handleSubmitReversal} className="flex flex-col gap-4">
          <p className="m-0 text-[13px] text-muted">
            <Tr text="Reversals append a new compensating entry to preserve the immutable ledger. Original transactions are never deleted." />
          </p>
          <Textarea
            label="Reason (required)"
            value={reversalReason}
            onChange={(e) => setReversalReason(e.target.value)}
            placeholder="Explain why this transaction requires a compensating reversal"
            required
          />
          <Textarea
            label="Evidence references (comma or newline separated)"
            value={reversalEvidence}
            onChange={(e) => setReversalEvidence(e.target.value)}
            placeholder="Optional audit report IDs or document links"
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setReversalTx(null)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="danger"
              size="sm"
              loading={reverseMutation.isPending}
            >
              <Tr text="Confirm Reversal" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Manual Adjustment Modal (Admin only) */}
      <Modal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        title="Manual Score Adjustment"
        subtitle={effectiveDeptId ? `Department: ${effectiveDeptId}` : undefined}
      >
        <form onSubmit={handleSubmitManual} className="flex flex-col gap-3.5">
          {manualError ? (
            <div role="alert" className="text-[12px] text-block bg-block-bg border border-block/30 rounded-[8px] px-3 py-2">
              {manualError}
            </div>
          ) : null}
          <Select
            label="Event type"
            value={manualEventType}
            onChange={(e) => setManualEventType(e.target.value)}
            required
          >
            <option value="CORRECTION">CORRECTION (Authorized adjustment)</option>
            <option value="RESTORATION">RESTORATION (Restore deducted points)</option>
            <option value="REWARD">REWARD (Positive performance bonus)</option>
            <option value="DEDUCTION">DEDUCTION (Policy-backed penalty)</option>
          </Select>
          <Input
            label="Point delta (e.g. -0.50 or +1.00)"
            type="number"
            step="0.01"
            value={manualDeltaPoints}
            onChange={(e) => setManualDeltaPoints(e.target.value)}
            required
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Grievance ticket ID (optional)"
              value={manualTicketId}
              onChange={(e) => setManualTicketId(e.target.value)}
            />
            <Input
              label="Work order ID (optional)"
              value={manualWorkOrderId}
              onChange={(e) => setManualWorkOrderId(e.target.value)}
            />
          </div>
          <Textarea
            label="Reason (required)"
            value={manualReason}
            onChange={(e) => setManualReason(e.target.value)}
            required
          />
          <Textarea
            label="Evidence references (optional)"
            value={manualEvidence}
            onChange={(e) => setManualEvidence(e.target.value)}
          />
          <Input
            label="Approval note (optional)"
            value={manualApprovalNote}
            onChange={(e) => setManualApprovalNote(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setManualOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={manualMutation.isPending}
            >
              <Tr text="Record Adjustment" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Review Decision Modal */}
      <Modal
        open={Boolean(activeReview)}
        onClose={() => setActiveReview(null)}
        title="Decide Review Request"
        subtitle={activeReview ? `Review ${activeReview.review_id}` : undefined}
      >
        <form onSubmit={handleSubmitDecision} className="flex flex-col gap-3.5">
          {reviewError ? (
            <div role="alert" className="text-[12px] text-block bg-block-bg border border-block/30 rounded-[8px] px-3 py-2">
              {reviewError}
            </div>
          ) : null}
          <Select
            label="Decision"
            value={reviewDecision}
            onChange={(e) =>
              setReviewDecision(e.target.value as 'APPROVED' | 'REJECTED')
            }
          >
            <option value="APPROVED">Approved (issues compensating reversal)</option>
            <option value="REJECTED">Rejected</option>
          </Select>
          <Input
            label="Approved point adjustment (optional)"
            type="number"
            step="0.01"
            value={reviewApprovedPoints}
            onChange={(e) => setReviewApprovedPoints(e.target.value)}
          />
          <Textarea
            label="Decision note (required)"
            value={reviewDecisionNote}
            onChange={(e) => setReviewDecisionNote(e.target.value)}
            required
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setActiveReview(null)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={decideReviewMutation.isPending}
            >
              <Tr text="Submit Decision" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Create Draft Policy Modal — Guided Builder (Zero Auto-Seeded Fake Rates) */}
      <Modal
        open={policyModalOpen}
        onClose={() => setPolicyModalOpen(false)}
        title="Create Draft Scoring Policy"
        subtitle="Configure approved deduction rates, escalating reopen penalties, and positive rewards"
        size="lg"
      >
        <form onSubmit={handleSubmitPolicy} className="flex flex-col gap-3.5">
          {policyError ? (
            <div role="alert" className="text-[12px] text-block bg-block-bg border border-block/30 rounded-[8px] px-3 py-2">
              {policyError}
            </div>
          ) : null}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Policy name / label"
              placeholder="e.g. Nanded Accountability Policy V1"
              value={policyName}
              onChange={(e) => setPolicyName(e.target.value)}
              required
            />
            <Input
              label="Description (optional)"
              value={policyDescription}
              onChange={(e) => setPolicyDescription(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Input
              label="Base score (pts)"
              type="number"
              step="0.01"
              value={policyBaseScore}
              onChange={(e) => setPolicyBaseScore(e.target.value)}
            />
            <Input
              label="Floor (pts)"
              type="number"
              step="0.01"
              value={policyFloorScore}
              onChange={(e) => setPolicyFloorScore(e.target.value)}
            />
            <Input
              label="Ceiling (pts)"
              type="number"
              step="0.01"
              value={policyCeilingScore}
              onChange={(e) => setPolicyCeilingScore(e.target.value)}
            />
            <Select
              label="Delay unit"
              value={policyDelayUnit}
              onChange={(e) => setPolicyDelayUnit(e.target.value)}
            >
              <option value="HOUR">Per Hour</option>
              <option value="DAY">Per Day</option>
              <option value="MINUTE">Per Minute</option>
            </Select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Input
              label="SLA delay rate (pts/unit)"
              type="number"
              step="0.01"
              min="0"
              placeholder="e.g. 0.10"
              value={policySlaDelayRate}
              onChange={(e) => setPolicySlaDelayRate(e.target.value)}
            />
            <Input
              label="Reopen penalty (× reopen #)"
              type="number"
              step="0.01"
              min="0"
              placeholder="e.g. 2.00"
              value={policyReopenRate}
              onChange={(e) => setPolicyReopenRate(e.target.value)}
            />
            <Input
              label="On-time reward (pts)"
              type="number"
              step="0.01"
              min="0"
              placeholder="e.g. 0.50"
              value={policyOnTimeReward}
              onChange={(e) => setPolicyOnTimeReward(e.target.value)}
            />
          </div>
          <p className="m-0 text-[11px] text-muted leading-4">
            <Tr text="When a citizen reopens/disputes a resolved grievance, deduction = reopen_number × reopen_penalty × severity_multiplier (repeat reactivations reduce more points). Rewards apply only on explicit on-time citizen confirmation." />
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Input label="LOW mult." value={policySevLow} onChange={(e) => setPolicySevLow(e.target.value)} />
            <Input label="MEDIUM mult." value={policySevMedium} onChange={(e) => setPolicySevMedium(e.target.value)} />
            <Input label="HIGH mult." value={policySevHigh} onChange={(e) => setPolicySevHigh(e.target.value)} />
            <Input label="CRITICAL mult." value={policySevCritical} onChange={(e) => setPolicySevCritical(e.target.value)} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select
              label="Rounding mode"
              value={policyRounding}
              onChange={(e) => setPolicyRounding(e.target.value)}
            >
              <option value="ROUND_HALF_UP">ROUND_HALF_UP</option>
              <option value="ROUND_HALF_EVEN">ROUND_HALF_EVEN</option>
              <option value="ROUND_DOWN">ROUND_DOWN</option>
            </Select>
            <Input
              label="Min evaluated WOs for ranking"
              type="number"
              min="1"
              step="1"
              value={policyMinEvaluatedWos}
              onChange={(e) => setPolicyMinEvaluatedWos(e.target.value)}
            />
          </div>
          <div>
            <button
              type="button"
              className="text-[12px] font-medium text-muted underline cursor-pointer bg-transparent border-0 p-0"
              onClick={() => setPolicyShowAdvanced((v) => !v)}
            >
              {policyShowAdvanced ? 'Hide advanced JSON overrides' : 'Show advanced JSON overrides (optional)'}
            </button>
          </div>
          {policyShowAdvanced ? (
            <Textarea
              label="Advanced rules JSON (optional)"
              value={policyRulesJson}
              onChange={(e) => setPolicyRulesJson(e.target.value)}
              className="font-mono-code text-[12px] min-h-[120px]"
            />
          ) : null}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setPolicyModalOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={createPolicyMutation.isPending}
            >
              <Tr text="Create Draft" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Register Data Source Modal */}
      <Modal
        open={sourceModalOpen}
        onClose={() => setSourceModalOpen(false)}
        title="Register Data Source"
      >
        <form onSubmit={handleSubmitSource} className="flex flex-col gap-3.5">
          <Input
            label="Name"
            value={sourceName}
            onChange={(e) => setSourceName(e.target.value)}
            required
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Source type"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
            />
            <Input
              label="Coverage"
              value={sourceCoverage}
              onChange={(e) => setSourceCoverage(e.target.value)}
            />
          </div>
          <Input
            label="URL (optional)"
            value={sourceUrl}
            onChange={(e) => setSourceUrl(e.target.value)}
          />
          <Textarea
            label="Notes (optional)"
            value={sourceNotes}
            onChange={(e) => setSourceNotes(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setSourceModalOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={createSourceMutation.isPending}
            >
              <Tr text="Save Source" />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};

export default AccountabilityPage;
