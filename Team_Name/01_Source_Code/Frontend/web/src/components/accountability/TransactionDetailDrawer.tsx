import React, { useCallback, useEffect, useId, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  FileSearch,
  History,
  RotateCcw,
  Scale,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react';
import {
  formatInrPaise,
  formatScoreBp,
  formatScoreOutOf100,
  getScoreTransactionDetail,
  safeExternalUrl,
  type ScoreTransactionDetail,
} from '../../api/accountability';
import { getApiErrorMessage } from '../../api/client';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { useAuthStore } from '../../store/auth';
import { formatIstShort } from '../../utils/formatters';
import { Button, SkeletonCard, StatusChip, type StatusTone } from '../ui/Primitives';

export interface TransactionDetailDrawerProps {
  txId: string | null;
  onClose: () => void;
  onRequestReview?: (tx: ScoreTransactionDetail) => void;
  onReverse?: (tx: ScoreTransactionDetail) => void;
  canReverse?: boolean;
  canReview?: boolean;
}

const STAFF_ROLES = new Set([
  'admin',
  'officer',
  'sensitive_cell',
  'supervisor',
  'department',
]);

function isStaffRole(role?: string | null): boolean {
  if (!role) return false;
  return STAFF_ROLES.has(role.trim().toLowerCase());
}

function isCanceledError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const e = err as { name?: string; code?: string };
  return e.name === 'CanceledError' || e.name === 'AbortError' || e.code === 'ERR_CANCELED';
}

function isNotFoundError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const response = (err as { response?: { status?: number } }).response;
  return response?.status === 404;
}

function isValidTransactionDetail(value: unknown): value is ScoreTransactionDetail {
  if (!value || typeof value !== 'object') return false;
  const record = value as Record<string, unknown>;
  return typeof record.tx_id === 'string' && record.tx_id.trim().length > 0;
}

function humanizeToken(raw?: string | null): string {
  if (!raw) return 'Not available';
  return raw
    .replace(/[_-]+/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' ');
}

function deltaToneClass(bp: number | null | undefined): string {
  if (bp === null || bp === undefined || !Number.isFinite(bp)) return 'text-muted';
  if (bp > 0) return 'text-allow';
  if (bp < 0) return 'text-block';
  return 'text-muted';
}

function statusChipTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (!s) return 'neutral';
  if (
    s.includes('VERIF') ||
    s.includes('APPROV') ||
    s.includes('INTACT') ||
    s.includes('RESOLVED')
  ) {
    return 'success';
  }
  if (
    s.includes('REJECT') ||
    s.includes('REVERS') ||
    s.includes('DISPUT') ||
    s.includes('BREACH')
  ) {
    return 'danger';
  }
  if (
    s.includes('PEND') ||
    s.includes('PROVIS') ||
    s.includes('ESTIM') ||
    s.includes('REVIEW')
  ) {
    return 'warning';
  }
  return 'neutral';
}

function formatNumberOrNA(value: number | null | undefined, suffix = ''): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Not available';
  }
  return `${new Intl.NumberFormat('en-IN').format(value)}${suffix}`;
}

function formatFactorOrNA(value: number | null | undefined, label?: string | null): string {
  if (label && label.trim()) return label.trim();
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Not available';
  }
  return `${value.toFixed(2)}×`;
}

function formatHoursOrNA(hours: number | null | undefined, label?: string | null): string {
  if (label && label.trim()) return label.trim();
  if (hours === null || hours === undefined || !Number.isFinite(hours)) {
    return 'Not available';
  }
  return `${hours.toFixed(2)} hrs`;
}

const CalcRow: React.FC<{
  label: string;
  value: React.ReactNode;
  mono?: boolean;
}> = ({ label, value, mono = false }) => (
  <tr className="hairline-t first:border-t-0 align-top">
    <th
      scope="row"
      className="py-2 pr-3 pl-3 text-left text-[12px] font-medium text-muted w-[44%]"
    >
      <Tr text={label} />
    </th>
    <td
      className={`py-2 pr-3 text-[12px] leading-5 text-ink break-words ${
        mono ? 'font-mono-code' : 'tabular-nums'
      }`}
    >
      {value}
    </td>
  </tr>
);

export const TransactionDetailDrawer: React.FC<TransactionDetailDrawerProps> = ({
  txId,
  onClose,
  onRequestReview,
  onReverse,
  canReverse = false,
  canReview = false,
}) => {
  const titleId = useId();
  const trClose = useTr('Close');
  const user = useAuthStore((s) => s.user);
  const staffCanNavigate = isStaffRole(user?.role);

  const [detail, setDetail] = useState<ScoreTransactionDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [showAuditTech, setShowAuditTech] = useState(false);

  const trimmedId = txId?.trim() ?? '';

  const loadTransaction = useCallback(
    async (signal?: AbortSignal) => {
      if (!trimmedId) {
        setDetail(null);
        setErrorMessage(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      setErrorMessage(null);
      try {
        const data = await getScoreTransactionDetail(trimmedId, signal);
        if (signal?.aborted) return;
        setDetail(isValidTransactionDetail(data) ? data : null);
      } catch (err) {
        if (signal?.aborted || isCanceledError(err)) return;
        setDetail(null);
        if (isNotFoundError(err)) {
          setErrorMessage(null);
        } else {
          setErrorMessage(getApiErrorMessage(err, 'Unable to load point transaction details.'));
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [trimmedId],
  );

  useEffect(() => {
    if (txId === null) return;
    setShowAuditTech(false);
    setDetail(null);
    const controller = new AbortController();
    void loadTransaction(controller.signal);
    return () => controller.abort();
  }, [txId, loadTransaction]);

  useEffect(() => {
    if (txId === null) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown, true);
    return () => document.removeEventListener('keydown', onKeyDown, true);
  }, [txId, onClose]);

  if (txId === null) {
    return null;
  }

  const calc = detail?.calculation;
  const impact = detail?.community_impact;
  const policyRef = detail?.policy_ref;
  const policyUrl = safeExternalUrl(policyRef?.document_url);
  const evidence = detail?.evidence ?? [];
  const auditHistory = detail?.audit_history ?? [];

  const finalBp =
    calc?.final_delta_bp !== undefined && calc?.final_delta_bp !== null
      ? calc.final_delta_bp
      : detail?.delta_bp;

  const requestedBp =
    calc?.requested_delta_bp !== undefined && calc?.requested_delta_bp !== null
      ? calc.requested_delta_bp
      : detail?.requested_delta_bp;

  const effectiveBp =
    calc?.effective_delta_bp !== undefined && calc?.effective_delta_bp !== null
      ? calc.effective_delta_bp
      : detail?.effective_delta_bp;

  const requestedVsEffective =
    requestedBp !== null && requestedBp !== undefined
      ? `${formatScoreBp(requestedBp, true)} requested vs ${
          effectiveBp !== null && effectiveBp !== undefined
            ? `${formatScoreBp(effectiveBp, true)} effective`
            : 'Not available'
        }`
      : effectiveBp !== null && effectiveBp !== undefined
        ? `Not available vs ${formatScoreBp(effectiveBp, true)} effective`
        : 'Not available';

  const unroundedDisplay = calc?.unrounded_result_label?.trim()
    ? calc.unrounded_result_label.trim()
    : calc?.unrounded_result_points !== null &&
        calc?.unrounded_result_points !== undefined &&
        Number.isFinite(calc.unrounded_result_points)
      ? `${calc.unrounded_result_points > 0 ? '+' : ''}${calc.unrounded_result_points.toFixed(6)}`
      : calc?.unrounded_result_bp !== null &&
          calc?.unrounded_result_bp !== undefined &&
          Number.isFinite(calc.unrounded_result_bp)
        ? `${calc.unrounded_result_bp > 0 ? '+' : ''}${(calc.unrounded_result_bp / 100).toFixed(6)}`
        : 'Not available';

  const deductionRateDisplay = calc?.deduction_rate_label?.trim()
    ? calc.deduction_rate_label.trim()
    : calc?.deduction_rate_bp_per_hour !== null &&
        calc?.deduction_rate_bp_per_hour !== undefined &&
        Number.isFinite(calc.deduction_rate_bp_per_hour)
      ? `${formatScoreBp(calc.deduction_rate_bp_per_hour)} / hr`
      : 'Not available';

  const showReviewButton = Boolean(detail && canReview && onRequestReview);
  const showReverseButton = Boolean(detail && canReverse && onReverse);
  const reverseBlocked = Boolean(detail?.is_reversal || detail?.reversed_by_tx_id);

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      onClick={onClose}
    >
      <aside
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[600px] h-full bg-surface border-l border-line flex flex-col overflow-hidden"
      >
        {/* Header */}
        <header className="px-5 py-4 bg-surface hairline-b flex items-start justify-between gap-4 shrink-0">
          <div className="min-w-0 flex flex-col gap-2">
            <div>
              <h2 id={titleId} className="text-[17px] font-semibold leading-6 text-ink">
                <Tr text="Point Transaction Details" />
              </h2>
              <div className="flex flex-wrap items-center gap-2 mt-0.5 text-[12px] text-muted">
                <span className="font-mono-code font-medium text-ink">
                  {detail?.tx_id || trimmedId || '—'}
                </span>
                {detail?.created_at ? (
                  <span className="tabular-nums">{formatIstShort(detail.created_at)}</span>
                ) : null}
              </div>
            </div>
            {detail ? (
              <div className="flex flex-wrap items-center gap-1.5">
                {detail.verification_status ? (
                  <StatusChip
                    label={humanizeToken(detail.verification_status)}
                    tone={statusChipTone(detail.verification_status)}
                  />
                ) : null}
                {detail.approval_status ? (
                  <StatusChip
                    label={humanizeToken(detail.approval_status)}
                    tone={statusChipTone(detail.approval_status)}
                  />
                ) : null}
                {detail.is_reversal ? <StatusChip label="Reversal" tone="warning" /> : null}
                {detail.reversed_by_tx_id ? <StatusChip label="Reversed" tone="danger" /> : null}
                {detail.event_type ? (
                  <StatusChip label={humanizeToken(detail.event_type)} tone="neutral" />
                ) : null}
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={trClose}
            className="w-9 h-9 rounded-[8px] inline-flex items-center justify-center shrink-0 transition-colors duration-120 hover:bg-raised text-muted cursor-pointer"
          >
            <X className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </header>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto px-5 py-4 flex flex-col gap-4 bg-surface text-ink">
          {loading ? (
            <div className="flex flex-col gap-3">
              <SkeletonCard lines={3} />
              <SkeletonCard lines={6} />
            </div>
          ) : errorMessage ? (
            <div
              role="alert"
              className="rounded-[10px] border border-block/30 bg-block-bg text-block p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-[13px]"
            >
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                <span>{errorMessage}</span>
              </div>
              <Button size="sm" variant="secondary" onClick={() => void loadTransaction()}>
                <Tr text="Retry" />
              </Button>
            </div>
          ) : !detail ? (
            <div className="rounded-[12px] border border-line bg-raised px-5 py-8 flex flex-col items-center text-center gap-2.5">
              <div className="w-10 h-10 rounded-[10px] border border-line bg-surface text-muted inline-flex items-center justify-center">
                <FileSearch className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
              </div>
              <p className="text-[13px] font-medium text-ink">
                <Tr text="Select an actual score transaction to populate this panel." />
              </p>
            </div>
          ) : (
            <>
              {/* 3-KPI strip */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div className="rounded-[10px] border border-line bg-raised px-3.5 py-3 flex flex-col gap-1">
                  <span className="text-[11px] font-semibold text-muted">
                    <Tr text="Previous score" />
                  </span>
                  <span className="text-[16px] font-semibold text-ink tabular-nums">
                    {formatScoreOutOf100(detail.previous_score_bp)}
                  </span>
                </div>

                <div className="rounded-[10px] border border-line bg-raised px-3.5 py-3 flex flex-col gap-1">
                  <span className="text-[11px] font-semibold text-muted">
                    <Tr text="Point change" />
                  </span>
                  <span
                    className={`text-[16px] font-semibold tabular-nums ${deltaToneClass(detail.delta_bp)}`}
                  >
                    {formatScoreBp(detail.delta_bp, true)}
                  </span>
                </div>

                <div className="rounded-[10px] border border-line bg-raised px-3.5 py-3 flex flex-col gap-1">
                  <span className="text-[11px] font-semibold text-muted">
                    <Tr text="Updated score" />
                  </span>
                  <span className="text-[16px] font-semibold text-ink tabular-nums">
                    {formatScoreOutOf100(detail.updated_score_bp)}
                  </span>
                </div>
              </div>

              {/* Reason / summary */}
              {detail.summary || detail.reason ? (
                <div className="rounded-[10px] border border-line bg-surface p-3.5">
                  <div className="text-[12px] font-semibold text-muted mb-1">
                    <Tr text="Adjustment rationale" />
                  </div>
                  <p className="text-[13px] leading-5 text-ink">
                    {detail.summary || detail.reason}
                  </p>
                  {detail.reverses_tx_id ? (
                    <p className="text-[12px] text-muted mt-1.5 font-mono-code">
                      <Tr text="Reverses transaction:" /> {detail.reverses_tx_id}
                    </p>
                  ) : null}
                  {detail.reversed_by_tx_id ? (
                    <p className="text-[12px] text-block mt-1.5 font-mono-code">
                      <Tr text="Reversed by transaction:" /> {detail.reversed_by_tx_id}
                    </p>
                  ) : null}
                </div>
              ) : null}

              {/* Grievance and work order */}
              <section className="rounded-[10px] border border-line bg-surface overflow-hidden">
                <div className="px-3.5 py-2.5 bg-raised hairline-b text-[13px] font-semibold text-ink">
                  <Tr text="Grievance and work order" />
                </div>
                <div className="p-3.5 grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px]">
                  <div className="flex flex-col gap-0.5 min-w-0">
                    <span className="text-muted">
                      <Tr text="Grievance" />
                    </span>
                    {detail.ticket_id ? (
                      staffCanNavigate ? (
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(detail.ticket_id)}`}
                          onClick={onClose}
                          className="font-mono-code font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80 inline-flex items-center gap-1 w-fit"
                        >
                          <span>{detail.ticket_id}</span>
                          <ExternalLink className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        </Link>
                      ) : (
                        <span className="font-mono-code font-semibold text-ink">
                          {detail.ticket_id}
                        </span>
                      )
                    ) : (
                      <span className="text-muted">
                        <Tr text="Not available" />
                      </span>
                    )}
                    {detail.grievance_category ? (
                      <span className="text-muted">{detail.grievance_category}</span>
                    ) : null}
                  </div>

                  <div className="flex flex-col gap-0.5 min-w-0">
                    <span className="text-muted">
                      <Tr text="Work order" />
                    </span>
                    {detail.work_order_id ? (
                      <span className="font-mono-code font-semibold text-ink">
                        {detail.work_order_id}
                      </span>
                    ) : (
                      <span className="text-muted">
                        <Tr text="Not available" />
                      </span>
                    )}
                    {detail.work_order_task_type || detail.work_order_status ? (
                      <span className="text-muted">
                        {[detail.work_order_task_type, detail.work_order_status]
                          .filter(Boolean)
                          .map((v) => humanizeToken(v))
                          .join(' · ')}
                      </span>
                    ) : null}
                  </div>

                  <div className="flex flex-col gap-0.5 min-w-0">
                    <span className="text-muted">
                      <Tr text="Department" />
                    </span>
                    <span className="font-medium text-ink break-words">
                      {detail.department_name || detail.department_id || 'Not available'}
                    </span>
                  </div>

                  <div className="flex flex-col gap-0.5 min-w-0">
                    <span className="text-muted">
                      <Tr text="Scoring period" />
                    </span>
                    <span className="font-mono-code text-ink">
                      {detail.period_id || 'Not available'}
                    </span>
                  </div>
                </div>
              </section>

              {/* Exact point calculation table */}
              <section className="rounded-[10px] border border-line bg-surface overflow-hidden">
                <div className="px-3.5 py-2.5 bg-raised hairline-b flex items-center gap-2 text-[13px] font-semibold text-ink">
                  <Scale className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Exact point calculation" />
                </div>
                <table className="w-full border-collapse">
                  <tbody>
                    <CalcRow
                      label="Attributable delay"
                      value={formatHoursOrNA(
                        calc?.attributable_delay_hours,
                        calc?.attributable_delay_label,
                      )}
                    />
                    <CalcRow label="Deduction rate" value={deductionRateDisplay} />
                    <CalcRow
                      label="Severity multiplier"
                      value={formatFactorOrNA(calc?.severity_multiplier, calc?.severity_label)}
                    />
                    <CalcRow
                      label="Responsibility factor"
                      value={formatFactorOrNA(
                        calc?.responsibility_factor,
                        calc?.responsibility_label,
                      )}
                    />
                    <CalcRow
                      label="Workload factor"
                      value={formatFactorOrNA(calc?.workload_factor, calc?.workload_label)}
                    />
                    <CalcRow
                      label="Formula"
                      value={calc?.formula?.trim() || 'Not available'}
                      mono
                    />
                    <CalcRow label="Unrounded result" value={unroundedDisplay} mono />
                    <CalcRow
                      label="Rounding method"
                      value={calc?.rounding_method?.trim() || 'Not available'}
                    />
                    <CalcRow
                      label="Requested vs effective adjustment"
                      value={requestedVsEffective}
                      mono
                    />
                    <CalcRow
                      label="Final point adjustment"
                      value={
                        finalBp !== null && finalBp !== undefined && Number.isFinite(finalBp) ? (
                          <span className={`font-semibold ${deltaToneClass(finalBp)}`}>
                            {formatScoreBp(finalBp, true)}
                          </span>
                        ) : (
                          'Not available'
                        )
                      }
                      mono
                    />
                  </tbody>
                </table>

                {calc?.floor_applied || calc?.cap_applied || calc?.cap_reason ? (
                  <div className="hairline-t">
                    <button
                      type="button"
                      aria-expanded={showAuditTech}
                      onClick={() => setShowAuditTech((v) => !v)}
                      className="w-full px-3.5 py-2 flex items-center justify-between gap-2 bg-raised text-[12px] font-medium text-muted hover:text-ink cursor-pointer"
                    >
                      <span className="inline-flex items-center gap-1.5">
                        {showAuditTech ? (
                          <ChevronDown className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
                        ) : (
                          <ChevronRight className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
                        )}
                        <Tr text="Floor and cap adjustments" />
                      </span>
                    </button>
                    {showAuditTech ? (
                      <div className="px-3.5 py-2.5 text-[12px] text-ink bg-surface hairline-t flex flex-col gap-1">
                        <div>
                          <span className="text-muted"><Tr text="Floor applied:" /> </span>
                          <span>{calc.floor_applied ? 'Yes' : 'No'}</span>
                        </div>
                        <div>
                          <span className="text-muted"><Tr text="Cap applied:" /> </span>
                          <span>{calc.cap_applied ? 'Yes' : 'No'}</span>
                        </div>
                        {calc.cap_reason ? (
                          <div>
                            <span className="text-muted"><Tr text="Reason:" /> </span>
                            <span>{calc.cap_reason}</span>
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </section>

              {/* Community impact */}
              <section className="rounded-[10px] border border-line bg-surface overflow-hidden">
                <div className="px-3.5 py-2.5 bg-raised hairline-b flex items-center gap-2 text-[13px] font-semibold text-ink">
                  <Users className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Community impact" />
                </div>
                <div className="p-3.5 grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px]">
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Confirmed population affected" />
                    </span>
                    <span className="font-semibold text-ink tabular-nums">
                      {formatNumberOrNA(impact?.population_confirmed)}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Estimated population affected" />
                    </span>
                    <span className="font-semibold text-ink tabular-nums">
                      {formatNumberOrNA(impact?.population_estimated)}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Confirmed financial impact" />
                    </span>
                    <span className="font-semibold text-ink tabular-nums">
                      {impact?.financial_confirmed_paise !== null &&
                      impact?.financial_confirmed_paise !== undefined
                        ? formatInrPaise(impact.financial_confirmed_paise)
                        : 'Not available'}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Estimated financial impact" />
                    </span>
                    <span className="font-semibold text-ink tabular-nums">
                      {impact?.financial_estimated_paise !== null &&
                      impact?.financial_estimated_paise !== undefined
                        ? formatInrPaise(impact.financial_estimated_paise)
                        : 'Not available'}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Attributable financial impact" />
                    </span>
                    <span className="font-semibold text-ink tabular-nums">
                      {impact?.financial_attributable_paise !== null &&
                      impact?.financial_attributable_paise !== undefined
                        ? formatInrPaise(impact.financial_attributable_paise)
                        : 'Not available'}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted">
                      <Tr text="Source / method" />
                    </span>
                    <span className="text-ink break-words">
                      {[impact?.population_method, impact?.population_source_ref]
                        .filter(Boolean)
                        .join(' · ') || 'Not available'}
                    </span>
                  </div>
                  {impact?.financial_basis ? (
                    <div className="sm:col-span-2 flex flex-col gap-0.5">
                      <span className="text-muted">
                        <Tr text="Financial basis" />
                      </span>
                      <span className="text-ink">{impact.financial_basis}</span>
                    </div>
                  ) : null}
                  {impact?.missing_inputs && impact.missing_inputs.length > 0 ? (
                    <div className="sm:col-span-2 rounded-[8px] border border-ask/25 bg-ask-bg p-2.5 text-ask">
                      <div className="font-semibold mb-1">
                        <Tr text="Missing impact inputs" />
                      </div>
                      <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                        {impact.missing_inputs.map((item, idx) => (
                          <li key={`${idx}-${item}`}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              </section>

              {/* Policy and evidence */}
              <section className="rounded-[10px] border border-line bg-surface overflow-hidden">
                <div className="px-3.5 py-2.5 bg-raised hairline-b flex items-center gap-2 text-[13px] font-semibold text-ink">
                  <ShieldCheck className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Policy and evidence" />
                </div>
                <div className="p-3.5 flex flex-col gap-3 text-[12px]">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="flex flex-col gap-0.5">
                      <span className="text-muted">
                        <Tr text="Policy version" />
                      </span>
                      <span className="font-mono-code font-semibold text-ink">
                        {policyRef?.version || detail.policy_version || 'Not available'}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5">
                      <span className="text-muted">
                        <Tr text="Rule" />
                      </span>
                      <span className="text-ink">
                        {[policyRef?.rule_id, policyRef?.rule_name].filter(Boolean).join(' · ') ||
                          'Not available'}
                      </span>
                    </div>
                  </div>

                  {policyUrl ? (
                    <a
                      href={policyUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80 w-fit"
                    >
                      <Tr text="Open policy document" />
                      <ExternalLink className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    </a>
                  ) : null}

                  <div className="hairline-t pt-3 flex flex-col gap-2">
                    <div className="font-semibold text-muted">
                      <Tr text="Evidence references" /> ({evidence.length})
                    </div>
                    {evidence.length > 0 ? (
                      <ul className="m-0 p-0 list-none flex flex-col gap-2">
                        {evidence.map((ev, idx) => {
                          const href = safeExternalUrl(ev.url);
                          return (
                            <li
                              key={ev.evidence_id || `${idx}-${ev.label || 'ev'}`}
                              className="rounded-[8px] border border-line bg-raised px-3 py-2 flex flex-col gap-0.5"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-semibold text-ink">
                                  {ev.label || ev.source_ref || ev.evidence_id || 'Evidence item'}
                                </span>
                                {ev.type ? (
                                  <span className="text-[11px] font-mono-code text-muted">
                                    {ev.type}
                                  </span>
                                ) : null}
                              </div>
                              {ev.source_ref ? (
                                <span className="text-[11px] font-mono-code text-muted break-all">
                                  {ev.source_ref}
                                </span>
                              ) : null}
                              <div className="flex flex-wrap items-center gap-3 mt-0.5">
                                {href ? (
                                  <a
                                    href={href}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 text-[12px] font-medium text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                                  >
                                    <Tr text="View evidence" />
                                    <ExternalLink className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                                  </a>
                                ) : null}
                                {ev.verified_at ? (
                                  <span className="text-[11px] text-muted tabular-nums">
                                    <Tr text="Verified" /> {formatIstShort(ev.verified_at)}
                                  </span>
                                ) : null}
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    ) : (
                      <p className="text-[12px] text-muted">
                        <Tr text="No evidence references attached." />
                      </p>
                    )}
                  </div>
                </div>
              </section>

              {/* Approval and audit history */}
              <section className="rounded-[10px] border border-line bg-surface overflow-hidden">
                <div className="px-3.5 py-2.5 bg-raised hairline-b flex items-center gap-2 text-[13px] font-semibold text-ink">
                  <History className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Approval and audit history" />
                </div>
                <div className="p-3.5">
                  {auditHistory.length > 0 ? (
                    <ol className="m-0 p-0 list-none flex flex-col gap-2.5">
                      {auditHistory.map((entry, idx) => (
                        <li
                          key={entry.audit_id || `${idx}-${entry.action}-${entry.at || ''}`}
                          className="rounded-[8px] border border-line bg-raised px-3 py-2 flex flex-col gap-1 text-[12px]"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-ink">
                              {humanizeToken(entry.action)}
                            </span>
                            {entry.status ? (
                              <StatusChip
                                label={humanizeToken(entry.status)}
                                tone={statusChipTone(entry.status)}
                              />
                            ) : null}
                          </div>
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
                            <span>{entry.actor || 'System'}</span>
                            {entry.actor_role ? <span>({entry.actor_role})</span> : null}
                            {entry.at ? (
                              <span className="tabular-nums">{formatIstShort(entry.at)}</span>
                            ) : null}
                          </div>
                          {entry.note ? (
                            <p className="text-[12px] leading-5 text-ink mt-0.5">{entry.note}</p>
                          ) : null}
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <p className="text-[12px] text-muted">
                      <Tr text="No audit history recorded." />
                    </p>
                  )}
                </div>
              </section>
            </>
          )}
        </div>

        {/* Role-gated action bar */}
        {(showReviewButton || showReverseButton) && detail ? (
          <footer className="px-5 py-3.5 bg-raised hairline-t flex flex-wrap items-center justify-end gap-2 shrink-0">
            {showReviewButton ? (
              <Button
                variant="secondary"
                size="sm"
                icon={<Scale className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                onClick={() => onRequestReview?.(detail)}
              >
                <Tr text="Challenge / Request Review" />
              </Button>
            ) : null}
            {showReverseButton ? (
              <Button
                variant="danger"
                size="sm"
                disabled={reverseBlocked}
                title={
                  reverseBlocked
                    ? 'This transaction is a reversal or has already been reversed.'
                    : undefined
                }
                icon={<RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                onClick={() => onReverse?.(detail)}
              >
                <Tr text="Compensating Reversal" />
              </Button>
            ) : null}
          </footer>
        ) : null}
      </aside>
    </div>
  );
};

export default TransactionDetailDrawer;
