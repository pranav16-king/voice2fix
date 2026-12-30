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
import { AlertTriangle, RefreshCw, Scale } from 'lucide-react';
import { toast } from 'sonner';
import {
  createAccountabilityReview,
  formatScoreBp,
  formatScoreOutOf100,
  getDepartmentAccountability,
  getDepartmentTransactions,
  listAccountabilityReviews,
  type ScoreTransaction,
} from '../../api/accountability';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { formatIstShort } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
  type StatusTone,
} from '../../components/ui/Primitives';
import { TransactionDetailDrawer } from '../../components/accountability/TransactionDetailDrawer';

const PAGE_SIZE = 20;

function parseEvidenceRefs(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function deltaToneClass(bp: number | null | undefined): string {
  if (bp === null || bp === undefined || !Number.isFinite(bp)) return 'text-muted';
  if (bp > 0) return 'text-allow';
  if (bp < 0) return 'text-block';
  return 'text-muted';
}

function statusTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (s === 'APPROVED' || s === 'VERIFIED' || s === 'ELIGIBLE') return 'success';
  if (s === 'REJECTED' || s === 'REVERSED' || s === 'DISPUTED') return 'danger';
  if (s === 'OPEN' || s === 'PENDING' || s === 'PARTIALLY_APPROVED' || s === 'PROVISIONAL' || s === 'UNDER_REVIEW') {
    return 'warning';
  }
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

function computeEvaluatedWos(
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
  return new Intl.NumberFormat('en-IN').format(within + breaches);
}

function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return new Intl.NumberFormat('en-IN').format(value);
}

const MetricTile: React.FC<{
  label: string;
  value: string;
  valueClassName?: string;
}> = ({ label, value, valueClassName = 'text-ink' }) => (
  <div className="rounded-[12px] border border-line bg-surface px-4 py-3.5 flex flex-col gap-1">
    <span className="text-[12px] font-medium text-muted leading-4">
      <Tr text={label} />
    </span>
    <span className={`text-[18px] font-semibold leading-6 tabular-nums ${valueClassName}`}>
      {value}
    </span>
  </div>
);

export const DepartmentAccountabilityPage: React.FC = () => {
  const queryClient = useQueryClient();
  const colors = useThemeColors();
  const user = useAuthStore((s) => s.user);
  const deptId = (user?.department_id ?? '').trim();

  const [txOffset, setTxOffset] = useState(0);
  const [selectedTxId, setSelectedTxId] = useState<string | null>(null);
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [reviewTxId, setReviewTxId] = useState('');
  const [reviewReason, setReviewReason] = useState('');
  const [reviewEvidence, setReviewEvidence] = useState('');
  const [reviewError, setReviewError] = useState<string | null>(null);

  const profileQuery = useQuery({
    queryKey: ['accountability', 'dept-profile', deptId],
    queryFn: ({ signal }) => getDepartmentAccountability(deptId, undefined, signal),
    enabled: Boolean(deptId),
    staleTime: 30_000,
    retry: 1,
  });

  const txQuery = useQuery({
    queryKey: ['accountability', 'dept-txs', deptId, txOffset],
    queryFn: ({ signal }) =>
      getDepartmentTransactions(deptId, { limit: PAGE_SIZE, offset: txOffset }, signal),
    enabled: Boolean(deptId),
    staleTime: 15_000,
    retry: 1,
  });

  const reviewsQuery = useQuery({
    queryKey: ['accountability', 'dept-reviews', deptId],
    queryFn: ({ signal }) => listAccountabilityReviews({ department_id: deptId, limit: 50 }, signal),
    enabled: Boolean(deptId),
    staleTime: 15_000,
    retry: 1,
  });

  const createReviewMutation = useMutation({
    mutationFn: createAccountabilityReview,
    onSuccess: () => {
      toast.success('Review request submitted');
      setReviewModalOpen(false);
      setReviewTxId('');
      setReviewReason('');
      setReviewEvidence('');
      setReviewError(null);
      void queryClient.invalidateQueries({ queryKey: ['accountability', 'dept-reviews', deptId] });
      void queryClient.invalidateQueries({ queryKey: ['accountability', 'dept-profile', deptId] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to submit review request'));
    },
  });

  const transactions: ScoreTransaction[] = txQuery.data?.transactions ?? [];
  const totalTransactions = txQuery.data?.total ?? 0;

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

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['accountability', 'dept-profile', deptId] });
    void queryClient.invalidateQueries({ queryKey: ['accountability', 'dept-txs', deptId] });
    void queryClient.invalidateQueries({ queryKey: ['accountability', 'dept-reviews', deptId] });
  };

  const openReviewForTx = (txId: string) => {
    setReviewTxId(txId);
    setReviewReason('');
    setReviewEvidence('');
    setReviewError(null);
    setReviewModalOpen(true);
  };

  const handleSubmitReview = (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewTxId.trim()) {
      setReviewError('Select a verified transaction to challenge.');
      return;
    }
    if (reviewReason.trim().length < 5) {
      setReviewError('Please provide a reason (at least 5 characters).');
      return;
    }
    setReviewError(null);
    createReviewMutation.mutate({
      tx_id: reviewTxId.trim(),
      reason: reviewReason.trim(),
      evidence_refs: parseEvidenceRefs(reviewEvidence),
    });
  };

  if (!deptId) {
    return (
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Department Performance"
          subtitle="Verified department score, ledger history, and review requests"
        />
        <EmptyState
          icon={<Scale className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />}
          title="Department assignment unavailable"
          description="Your account is not assigned to a department yet. Contact an administrator to view department accountability records."
        />
      </div>
    );
  }

  const profile = profileQuery.data;
  const isEvaluated =
    profile?.current_score_bp !== null &&
    profile?.current_score_bp !== undefined &&
    Number.isFinite(profile.current_score_bp);

  const deptLabel = profile?.department_name || user?.department_name || deptId;
  const deptCode = profile?.department_code || deptId;
  const rankingEligibility =
    profile?.ranking_eligibility ||
    (isEvaluated ? 'PROVISIONAL' : profile?.configuration_required ? 'CONFIGURATION_REQUIRED' : 'NOT_YET_EVALUATED');

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Department Performance"
        subtitle={`${deptLabel} (${deptCode}) · Read-only accountability ledger for your assigned department`}
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              disabled={transactions.length === 0}
              title={
                transactions.length === 0
                  ? 'A verified score transaction is required to request a review.'
                  : undefined
              }
              icon={<Scale className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
              onClick={() => openReviewForTx(transactions[0]?.tx_id ?? '')}
            >
              <Tr text="Request Review" />
            </Button>
            <Button
              variant="secondary"
              size="sm"
              loading={profileQuery.isFetching || txQuery.isFetching}
              icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
              onClick={refresh}
            >
              <Tr text="Refresh" />
            </Button>
          </>
        }
      />

      {profile?.configuration_required ? (
        <div
          role="status"
          className="rounded-[12px] border border-ask/30 bg-ask-bg px-4 py-3.5 flex items-start gap-3 text-[13px]"
        >
          <AlertTriangle className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <div>
            <div className="font-semibold text-ask">
              <Tr text="Configuration Required" />
            </div>
            <p className="m-0 mt-0.5 text-ink">
              <Tr text="Automatic scoring is disabled until an approved scoring policy is activated by administration." />
            </p>
          </div>
        </div>
      ) : null}

      {profileQuery.isLoading ? (
        <SkeletonCard lines={4} />
      ) : profileQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(profileQuery.error, 'Unable to load department performance')}
          onRetry={() => void profileQuery.refetch()}
        />
      ) : (
        <>
          {/* Score Header */}
          <Card className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[14px] font-semibold text-ink">{deptLabel}</span>
                <span className="text-[12px] font-mono-code text-muted">{deptCode}</span>
              </div>
              <div className="text-[28px] font-semibold leading-9 tabular-nums text-ink">
                {formatScoreOutOf100(profile?.current_score_bp)}
              </div>
              {!isEvaluated ? (
                <span className="text-[12px] text-muted">
                  <Tr text="Awaiting verified performance records" />
                </span>
              ) : null}
            </div>
            <div className="flex flex-col sm:items-end gap-1.5">
              <StatusChip label={rankingEligibility} tone={statusTone(rankingEligibility)} />
              {profile?.scoring_policy_version ? (
                <span className="text-[12px] font-mono-code text-muted">
                  <Tr text="Policy" />: {profile.scoring_policy_version}
                </span>
              ) : null}
            </div>
          </Card>

          {/* KPI Grid — Points breakdown + real Atlas operational counts */}
          <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
            <MetricTile
              label="Points deducted"
              value={formatScoreBp(profile?.total_deduction_bp, true)}
              valueClassName={deltaToneClass(profile?.total_deduction_bp)}
            />
            <MetricTile
              label="Points restored"
              value={formatScoreBp(profile?.total_restored_bp ?? profile?.total_recovery_bp, true)}
              valueClassName={deltaToneClass(profile?.total_restored_bp ?? profile?.total_recovery_bp)}
            />
            <MetricTile
              label="Positive rewards"
              value={formatScoreBp(profile?.total_rewards_bp, true)}
              valueClassName={deltaToneClass(profile?.total_rewards_bp)}
            />
            <MetricTile
              label="Net change"
              value={formatScoreBp(profile?.net_change_bp, true)}
              valueClassName={deltaToneClass(profile?.net_change_bp)}
            />
            <MetricTile
              label="SLA compliance"
              value={computeSlaPct(profile?.resolved_within_sla, profile?.sla_breaches)}
            />
            <MetricTile label="Ranking eligibility" value={humanizeToken(rankingEligibility)} />
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <MetricTile label="Total grievances" value={formatCount(profile?.tickets_total)} />
            <MetricTile label="Open grievances" value={formatCount(profile?.open_grievances)} />
            <MetricTile
              label="Overdue grievances"
              value={formatCount(profile?.overdue_grievances)}
              valueClassName={(profile?.overdue_grievances ?? 0) > 0 ? 'text-block' : 'text-ink'}
            />
            <MetricTile
              label="Reopened / disputed"
              value={formatCount(profile?.reopened_grievances)}
              valueClassName={(profile?.reopened_grievances ?? 0) > 0 ? 'text-ask' : 'text-ink'}
            />
            <MetricTile
              label="Evaluated WOs"
              value={computeEvaluatedWos(profile?.resolved_within_sla, profile?.sla_breaches)}
            />
          </div>
        </>
      )}

      {/* Score Movement Chart (real transactions only) */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="text-[14px] font-semibold text-ink">
            <Tr text="Score movement history" />
          </h2>
          <span className="text-[12px] text-muted">
            <Tr text="Exact verified point adjustments for your department" />
          </span>
        </div>
        {transactions.length === 0 ? (
          <div className="rounded-[10px] border border-line bg-raised px-4 py-8 text-center">
            <div className="text-[13px] font-semibold text-ink">
              <Tr text="No verified transactions available" />
            </div>
            <p className="m-0 mt-1 text-[12px] text-muted">
              <Tr text="Point movement charts will appear once actual verified performance events are recorded." />
            </p>
          </div>
        ) : (
          <div className="h-[220px] w-full min-w-0">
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

      {/* Point Transaction History */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3.5 bg-raised hairline-b">
          <h2 className="text-[15px] font-semibold text-ink">
            <Tr text="Point transaction history" />
          </h2>
          <p className="text-[12px] text-muted mt-0.5">
            <Tr text="Click any row to view the calculation breakdown or submit a review challenge." />
          </p>
        </div>

        {txQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={4} />
          </div>
        ) : txQuery.error ? (
          <div className="p-4">
            <ErrorBanner
              message={getApiErrorMessage(txQuery.error, 'Unable to load point transaction history')}
              onRetry={() => void txQuery.refetch()}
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
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Reason" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Change" /></th>
                    <th className="py-2.5 px-3 font-semibold text-right"><Tr text="Balance" /></th>
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Policy" /></th>
                    <th className="py-2.5 px-3 font-semibold"><Tr text="Verification" /></th>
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
                      <td className="py-2.5 px-3 text-ink max-w-[300px] truncate">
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
                            tone={statusTone(tx.verification_status)}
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

      {/* My Review Requests */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3.5 bg-raised hairline-b">
          <h2 className="text-[15px] font-semibold text-ink">
            <Tr text="My Review Requests" />
          </h2>
        </div>

        {reviewsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={2} />
          </div>
        ) : reviewsQuery.error ? (
          <div className="p-4">
            <ErrorBanner
              message={getApiErrorMessage(reviewsQuery.error, 'Unable to load review requests')}
              onRetry={() => void reviewsQuery.refetch()}
            />
          </div>
        ) : (reviewsQuery.data?.reviews ?? []).length === 0 ? (
          <div className="px-4 py-6 text-[13px] text-muted">
            <Tr text="You have not submitted any review requests yet." />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px] border-collapse">
              <thead>
                <tr className="hairline-b bg-surface text-[12px] text-muted whitespace-nowrap">
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Review ID" /></th>
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Tx ID" /></th>
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Reason" /></th>
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Status" /></th>
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Decision note" /></th>
                  <th className="py-2.5 px-3 font-semibold"><Tr text="Updated" /></th>
                </tr>
              </thead>
              <tbody>
                {(reviewsQuery.data?.reviews ?? []).map((rev) => (
                  <tr key={rev.review_id} className="hairline-t">
                    <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {rev.review_id}
                    </td>
                    <td className="py-2.5 px-3 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {rev.tx_id || '—'}
                    </td>
                    <td className="py-2.5 px-3 text-ink max-w-[260px]">{rev.reason}</td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <StatusChip label={humanizeToken(rev.status)} tone={statusTone(rev.status)} />
                    </td>
                    <td className="py-2.5 px-3 text-muted max-w-[240px]">
                      {rev.decision_note || '—'}
                    </td>
                    <td className="py-2.5 px-3 text-muted tabular-nums whitespace-nowrap">
                      {rev.decided_at
                        ? formatIstShort(rev.decided_at)
                        : rev.requested_at
                          ? formatIstShort(rev.requested_at)
                          : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Transaction Detail Drawer (strictly no reversal for department officers) */}
      <TransactionDetailDrawer
        txId={selectedTxId}
        onClose={() => setSelectedTxId(null)}
        canReview={true}
        canReverse={false}
        onRequestReview={(tx) => openReviewForTx(tx.tx_id)}
      />

      {/* Challenge / Request Review Modal */}
      <Modal
        open={reviewModalOpen}
        onClose={() => setReviewModalOpen(false)}
        title="Challenge / Request Review"
        subtitle="Submit supporting evidence for an independent administrative review"
      >
        <form onSubmit={handleSubmitReview} className="flex flex-col gap-3.5">
          {reviewError ? (
            <div role="alert" className="text-[12px] text-block bg-block-bg border border-block/30 rounded-[8px] px-3 py-2">
              {reviewError}
            </div>
          ) : null}
          <Select
            label="Transaction"
            value={reviewTxId}
            onChange={(e) => setReviewTxId(e.target.value)}
            required
          >
            {transactions.map((tx) => (
              <option key={tx.tx_id} value={tx.tx_id}>
                {tx.tx_id} ({formatScoreBp(tx.delta_bp, true)})
              </option>
            ))}
          </Select>
          <Textarea
            label="Reason (required)"
            value={reviewReason}
            onChange={(e) => setReviewReason(e.target.value)}
            placeholder="Explain why this score change should be reviewed"
            required
          />
          <Textarea
            label="Evidence references (optional, comma or newline separated)"
            value={reviewEvidence}
            onChange={(e) => setReviewEvidence(e.target.value)}
            placeholder="Work order logs, photo IDs, or official references"
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setReviewModalOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={createReviewMutation.isPending}
            >
              <Tr text="Submit Review Request" />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};

export default DepartmentAccountabilityPage;
