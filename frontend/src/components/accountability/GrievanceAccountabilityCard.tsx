import React, { useCallback, useEffect, useState } from 'react';
import {
  Building2,
  ChevronDown,
  ChevronRight,
  Clock,
  IndianRupee,
  Lock,
  Scale,
  Users,
} from 'lucide-react';
import {
  formatInrPaise,
  formatScoreBp,
  getGrievanceAccountability,
  type BlockingDepartmentRef,
  type GrievanceAccountabilityBundle,
  type ScoreTransaction,
} from '../../api/accountability';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { SkeletonCard, StatusChip, type StatusTone } from '../ui/Primitives';
import { TransactionDetailDrawer } from './TransactionDetailDrawer';

export interface GrievanceAccountabilityCardProps {
  ticketId: string;
  userRole?: string;
}

const RESTRICTED_CONTENT_ROLES = new Set([
  'admin',
  'supervisor',
  'sensitive_cell',
  'commissioner',
  'auditor',
]);

function canViewRestrictedText(userRole?: string): boolean {
  const normalized = (userRole ?? '').trim().toLowerCase().replace(/-/g, '_');
  return RESTRICTED_CONTENT_ROLES.has(normalized);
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

function isAccountabilityBundle(value: unknown): value is GrievanceAccountabilityBundle {
  if (!value || typeof value !== 'object') return false;
  const record = value as Record<string, unknown>;
  return typeof record.ticket_id === 'string' && record.ticket_id.trim().length > 0;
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

function formatNumberOrNA(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Not available';
  }
  return new Intl.NumberFormat('en-IN').format(value);
}

function formatHoursLabel(hours: number | null | undefined, label?: string | null): string {
  if (label && label.trim()) return label.trim();
  if (hours === null || hours === undefined || !Number.isFinite(hours)) return '—';
  return `${hours.toFixed(1)}h`;
}

function deltaToneClass(bp: number | null | undefined): string {
  if (bp === null || bp === undefined || !Number.isFinite(bp)) return 'text-muted';
  if (bp > 0) return 'text-allow';
  if (bp < 0) return 'text-block';
  return 'text-muted';
}

function verificationTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (s.includes('VERIF') || s.includes('CONFIRM')) return 'success';
  if (s.includes('REJECT') || s.includes('DISPUT')) return 'danger';
  if (s.includes('ESTIM') || s.includes('PEND') || s.includes('PROVIS')) return 'warning';
  return 'neutral';
}

function formatBlockingDept(item: BlockingDepartmentRef | string): string {
  if (typeof item === 'string') return item;
  const parts = [item.department_name];
  if (item.work_order_id) parts.push(`(${item.work_order_id})`);
  if (item.delay_hours !== null && item.delay_hours !== undefined && Number.isFinite(item.delay_hours)) {
    parts.push(`· ${item.delay_hours.toFixed(1)}h`);
  }
  return parts.join(' ');
}

const LedgerRowButton: React.FC<{
  tx: ScoreTransaction;
  onSelect: (txId: string) => void;
}> = ({ tx, onSelect }) => (
  <button
    type="button"
    onClick={() => onSelect(tx.tx_id)}
    className="w-full text-left rounded-[8px] border border-line bg-surface hover:bg-raised px-3 py-2 flex flex-wrap items-center justify-between gap-2 transition-colors duration-120 cursor-pointer"
  >
    <div className="min-w-0 flex flex-col gap-0.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-mono-code text-[12px] font-semibold text-ink">{tx.tx_id}</span>
        <span className="text-[12px] text-muted">{humanizeToken(tx.event_type)}</span>
        {tx.is_reversal ? <StatusChip label="Reversal" tone="warning" /> : null}
        {tx.reversed_by_tx_id ? <StatusChip label="Reversed" tone="danger" /> : null}
      </div>
      <div className="text-[11px] text-muted flex flex-wrap items-center gap-x-2 gap-y-0.5">
        <span>{tx.department_name || tx.department_id}</span>
        {tx.created_at ? <span className="tabular-nums">{formatIstShort(tx.created_at)}</span> : null}
        {tx.summary || tx.reason ? (
          <span className="truncate max-w-[340px]">{tx.summary || tx.reason}</span>
        ) : null}
      </div>
    </div>

    <div className="flex items-center gap-3 shrink-0 tabular-nums">
      <span className={`text-[13px] font-semibold font-mono-code ${deltaToneClass(tx.delta_bp)}`}>
        {formatScoreBp(tx.delta_bp, true)}
      </span>
      <span className="text-[11px] text-muted font-mono-code">
        {formatScoreBp(tx.updated_score_bp)} / 100.00
      </span>
    </div>
  </button>
);

export const GrievanceAccountabilityCard: React.FC<GrievanceAccountabilityCardProps> = ({
  ticketId,
  userRole,
}) => {
  const [expanded, setExpanded] = useState(false);
  const [bundle, setBundle] = useState<GrievanceAccountabilityBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadUnavailable, setLoadUnavailable] = useState(false);
  const [selectedTxId, setSelectedTxId] = useState<string | null>(null);

  const allowRestricted = canViewRestrictedText(userRole);

  const fetchBundle = useCallback(
    async (signal?: AbortSignal) => {
      if (!ticketId.trim()) {
        setBundle(null);
        setLoadUnavailable(false);
        setLoading(false);
        return;
      }

      setLoading(true);
      setLoadUnavailable(false);
      try {
        const data = await getGrievanceAccountability(ticketId, signal);
        if (signal?.aborted) return;
        if (isAccountabilityBundle(data)) {
          setBundle(data);
        } else {
          setBundle(null);
        }
      } catch (err) {
        if (signal?.aborted || isCanceledError(err)) return;
        setBundle(null);
        // 404 or absent accountability record is an expected empty state without red clutter.
        if (!isNotFoundError(err)) {
          setLoadUnavailable(true);
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [ticketId],
  );

  useEffect(() => {
    setExpanded(false);
    setSelectedTxId(null);
    setBundle(null);
    const controller = new AbortController();
    void fetchBundle(controller.signal);
    return () => controller.abort();
  }, [fetchBundle]);

  const pop = bundle?.population ?? null;
  const fin = bundle?.financial_impact ?? null;
  const sla = bundle?.sla ?? null;

  const hasPopConfirmed =
    pop?.affected_population_confirmed !== null &&
    pop?.affected_population_confirmed !== undefined &&
    Number.isFinite(pop.affected_population_confirmed);
  const hasPopEstimated =
    pop?.affected_population_estimated !== null &&
    pop?.affected_population_estimated !== undefined &&
    Number.isFinite(pop.affected_population_estimated);
  const populationAvailable = hasPopConfirmed || hasPopEstimated;

  const populationPillText = loading
    ? 'Loading…'
    : hasPopConfirmed
      ? `Confirmed: ${formatNumberOrNA(pop?.affected_population_confirmed)}`
      : hasPopEstimated
        ? `Estimated: ${formatNumberOrNA(pop?.affected_population_estimated)}`
        : 'Population unavailable';

  const bestFinancialPaise =
    fin?.confirmed_paise !== null && fin?.confirmed_paise !== undefined
      ? fin.confirmed_paise
      : fin?.attributable_paise !== null && fin?.attributable_paise !== undefined
        ? fin.attributable_paise
        : fin?.estimated_paise !== null && fin?.estimated_paise !== undefined
          ? fin.estimated_paise
          : null;

  const financialPillText =
    bestFinancialPaise !== null ? formatInrPaise(bestFinancialPaise) : 'Pending';

  const delayPillText = sla?.is_overdue
    ? `Overdue ${formatHoursLabel(sla.overdue_hours, sla.overdue_label)}`
    : sla?.attributable_delay_hours !== null && sla?.attributable_delay_hours !== undefined
      ? `Delay ${formatHoursLabel(sla.attributable_delay_hours, sla.attributable_delay_label)}`
      : sla?.is_overdue === false
        ? 'Within SLA'
        : '—';

  const totalDeductionBp =
    bundle?.total_deduction_bp !== null && bundle?.total_deduction_bp !== undefined
      ? bundle.total_deduction_bp
      : null;

  const deductionPillTone: StatusTone =
    totalDeductionBp !== null && totalDeductionBp < 0
      ? 'danger'
      : totalDeductionBp !== null && totalDeductionBp > 0
        ? 'success'
        : 'neutral';

  const showRestrictedBody = Boolean(bundle?.restricted && !allowRestricted);
  const currentDeductions = bundle?.current_deductions ?? [];
  const historicalTransactions = bundle?.transactions ?? [];
  const missingInputs = fin?.missing_inputs ?? [];
  const blockingDepts = sla?.blocking_departments ?? [];

  return (
    <section
      aria-label="Impact & Accountability"
      className="bg-surface border border-line rounded-[12px] overflow-hidden"
    >
      {/* Collapsible header (collapsed by default) */}
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full px-4 py-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-surface hover:bg-raised transition-colors duration-120 text-left cursor-pointer"
      >
        <div className="flex items-center gap-2.5 min-w-0">
          {expanded ? (
            <ChevronDown className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
          ) : (
            <ChevronRight className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
          )}
          <span className="w-8 h-8 rounded-[8px] bg-raised border border-line text-ink inline-flex items-center justify-center shrink-0">
            <Scale className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold leading-5 text-ink">
              <Tr text="Impact & Accountability" />
            </h2>
            <p className="text-[12px] leading-4 text-muted mt-0.5">
              <Tr text="Affected population, financial impact, SLA delay, and ledger deductions" />
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 pl-6 lg:pl-0">
          <StatusChip
            label={populationPillText}
            tone={hasPopConfirmed ? 'success' : hasPopEstimated ? 'warning' : 'neutral'}
            icon={<Users className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
          <StatusChip
            label={financialPillText}
            tone={bestFinancialPaise !== null ? 'neutral' : 'warning'}
            icon={<IndianRupee className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
          <StatusChip
            label={delayPillText}
            tone={sla?.is_overdue ? 'danger' : sla?.is_overdue === false ? 'success' : 'neutral'}
            icon={<Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
          <StatusChip
            label={totalDeductionBp !== null ? `${formatScoreBp(totalDeductionBp, true)} pts` : '—'}
            tone={deductionPillTone}
            icon={<Scale className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
        </div>
      </button>

      {/* Expanded body */}
      {expanded ? (
        <div className="p-4 hairline-t bg-surface flex flex-col gap-4">
          {loading ? (
            <SkeletonCard lines={4} />
          ) : !bundle ? (
            <div className="rounded-[10px] border border-line bg-raised px-4 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[13px] text-muted">
              <span>
                <Tr
                  text={
                    loadUnavailable
                      ? 'Accountability data is temporarily unavailable.'
                      : 'No accountability record is available for this grievance yet.'
                  }
                />
              </span>
              {loadUnavailable ? (
                <button
                  type="button"
                  onClick={() => void fetchBundle()}
                  className="text-[12px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80 cursor-pointer w-fit"
                >
                  <Tr text="Retry" />
                </button>
              ) : null}
            </div>
          ) : (
            <>
              {/* Configuration notice */}
              {bundle.configuration_required ? (
                <div className="rounded-[8px] border border-ask/25 bg-ask-bg px-3 py-2 text-[12px] text-ask">
                  <Tr text="Scoring policy configuration is required before point deductions can be finalized." />
                </div>
              ) : null}

              {/* Complaint & AI issue context */}
              <div className="rounded-[10px] border border-line bg-raised p-3.5 flex flex-col gap-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[13px] font-semibold text-ink">
                    <Tr text="Complaint & issue basis" />
                  </h3>
                  {bundle.restricted ? (
                    <StatusChip
                      label="Restricted"
                      tone="warning"
                      icon={<Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
                    />
                  ) : null}
                </div>

                {showRestrictedBody ? (
                  <p className="text-[12px] text-muted">
                    {bundle.privacy_notice || (
                      <Tr text="Sensitive complaint text and supporting source excerpts are restricted for your role." />
                    )}
                  </p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="font-semibold text-muted">
                        <Tr text="Original complaint" />
                      </span>
                      <p className="text-ink leading-5 whitespace-pre-wrap break-words m-0">
                        {bundle.original_complaint?.trim() || 'Not available'}
                      </p>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="font-semibold text-muted">
                        <Tr text="AI-understood issue" />
                      </span>
                      <p className="text-ink leading-5 whitespace-pre-wrap break-words m-0">
                        {bundle.ai_understood_issue?.trim() || 'Not available'}
                      </p>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="font-semibold text-muted">
                        <Tr text="Supporting source text" />
                      </span>
                      <p className="text-ink leading-5 whitespace-pre-wrap break-words m-0">
                        {bundle.supporting_source_text?.trim() || 'Not available'}
                      </p>
                    </div>
                  </div>
                )}
              </div>

              {/* Population & Financial impact side-by-side */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                {/* Population assessment */}
                <div className="rounded-[10px] border border-line bg-surface p-3.5 flex flex-col gap-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-ink inline-flex items-center gap-1.5">
                      <Users className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <Tr text="Population assessment" />
                    </h3>
                    {pop?.verification_status ? (
                      <StatusChip
                        label={humanizeToken(pop.verification_status)}
                        tone={verificationTone(pop.verification_status)}
                      />
                    ) : null}
                  </div>

                  {!populationAvailable ? (
                    <p className="text-[12px] text-muted m-0">
                      <Tr text="Population estimate unavailable" />
                    </p>
                  ) : (
                    <div className="grid grid-cols-2 gap-2.5 text-[12px]">
                      <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                        <div className="text-muted text-[11px]">
                          <Tr text="Confirmed" />
                        </div>
                        <div className="text-[14px] font-semibold text-ink tabular-nums mt-0.5">
                          {formatNumberOrNA(pop?.affected_population_confirmed)}
                        </div>
                      </div>
                      <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                        <div className="text-muted text-[11px]">
                          <Tr text="Estimated" />
                        </div>
                        <div className="text-[14px] font-semibold text-ink tabular-nums mt-0.5">
                          {formatNumberOrNA(pop?.affected_population_estimated)}
                        </div>
                      </div>
                    </div>
                  )}

                  <dl className="m-0 grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1.5 text-[12px] hairline-t pt-2.5">
                    <div>
                      <dt className="text-muted"><Tr text="Source reference" /></dt>
                      <dd className="m-0 text-ink font-mono-code break-all">
                        {pop?.source_ref?.trim() || 'Not available'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted"><Tr text="Coverage" /></dt>
                      <dd className="m-0 text-ink">
                        {pop?.coverage?.trim() || 'Not available'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted"><Tr text="Method" /></dt>
                      <dd className="m-0 text-ink">
                        {pop?.method ? humanizeToken(pop.method) : 'Not available'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted"><Tr text="Updated" /></dt>
                      <dd className="m-0 text-ink tabular-nums">
                        {pop?.updated_at ? formatIstShort(pop.updated_at) : 'Not available'}
                      </dd>
                    </div>
                  </dl>
                  {pop?.confidence_note ? (
                    <p className="text-[11px] text-muted m-0">{pop.confidence_note}</p>
                  ) : null}
                </div>

                {/* Financial impact */}
                <div className="rounded-[10px] border border-line bg-surface p-3.5 flex flex-col gap-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[13px] font-semibold text-ink inline-flex items-center gap-1.5">
                      <IndianRupee className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <Tr text="Financial impact" />
                    </h3>
                    <StatusChip
                      label={
                        fin?.status
                          ? humanizeToken(fin.status)
                          : bestFinancialPaise !== null
                            ? 'Calculated'
                            : 'Pending'
                      }
                      tone={bestFinancialPaise !== null ? 'neutral' : 'warning'}
                    />
                  </div>

                  {!fin ? (
                    <p className="text-[12px] text-muted m-0">
                      <Tr text="Financial impact pending — required data not yet available." />
                    </p>
                  ) : (
                    <>
                      <dl className="m-0 grid grid-cols-2 sm:grid-cols-3 gap-2 text-[12px]">
                        <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                          <dt className="text-muted text-[11px]"><Tr text="Confirmed" /></dt>
                          <dd className="m-0 font-semibold text-ink tabular-nums mt-0.5">
                            {formatInrPaise(fin.confirmed_paise)}
                          </dd>
                        </div>
                        <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                          <dt className="text-muted text-[11px]"><Tr text="Estimated" /></dt>
                          <dd className="m-0 font-semibold text-ink tabular-nums mt-0.5">
                            {formatInrPaise(fin.estimated_paise)}
                          </dd>
                        </div>
                        <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                          <dt className="text-muted text-[11px]"><Tr text="Pre-SLA" /></dt>
                          <dd className="m-0 font-semibold text-ink tabular-nums mt-0.5">
                            {formatInrPaise(fin.pre_sla_paise)}
                          </dd>
                        </div>
                        <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2">
                          <dt className="text-muted text-[11px]"><Tr text="Post-SLA" /></dt>
                          <dd className="m-0 font-semibold text-ink tabular-nums mt-0.5">
                            {formatInrPaise(fin.post_sla_paise)}
                          </dd>
                        </div>
                        <div className="rounded-[8px] border border-line bg-raised px-2.5 py-2 col-span-2">
                          <dt className="text-muted text-[11px]"><Tr text="Attributable" /></dt>
                          <dd className="m-0 font-semibold text-ink tabular-nums mt-0.5">
                            {formatInrPaise(fin.attributable_paise)}
                          </dd>
                        </div>
                      </dl>

                      {missingInputs.length > 0 ? (
                        <div className="rounded-[8px] border border-ask/25 bg-ask-bg px-3 py-2 text-[12px]">
                          <div className="font-semibold text-ask mb-1">
                            <Tr text="Missing inputs required to calculate financial impact" />
                          </div>
                          <ul className="m-0 pl-4 list-disc text-ink flex flex-col gap-0.5">
                            {missingInputs.map((item, idx) => (
                              <li key={`${idx}-${item}`}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      {fin.methodology || fin.source_ref ? (
                        <div className="text-[11px] text-muted hairline-t pt-2">
                          {[fin.methodology, fin.source_ref].filter(Boolean).join(' · ')}
                        </div>
                      ) : null}
                    </>
                  )}
                </div>
              </div>

              {/* SLA deadlines & attribution */}
              <div className="rounded-[10px] border border-line bg-surface p-3.5 flex flex-col gap-2.5">
                <h3 className="text-[13px] font-semibold text-ink inline-flex items-center gap-1.5">
                  <Clock className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="SLA deadlines & delay attribution" />
                </h3>
                <dl className="m-0 grid grid-cols-2 lg:grid-cols-4 gap-3 text-[12px]">
                  <div>
                    <dt className="text-muted"><Tr text="Original deadline" /></dt>
                    <dd className="m-0 font-medium text-ink tabular-nums">
                      {sla?.original_deadline ? formatIstShort(sla.original_deadline) : 'Not available'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted"><Tr text="Current deadline" /></dt>
                    <dd className="m-0 font-medium text-ink tabular-nums">
                      {sla?.current_deadline ? formatIstShort(sla.current_deadline) : 'Not available'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted"><Tr text="Overdue duration" /></dt>
                    <dd
                      className={`m-0 font-semibold tabular-nums ${
                        sla?.is_overdue ? 'text-block' : 'text-ink'
                      }`}
                    >
                      {sla?.is_overdue
                        ? formatHoursLabel(sla.overdue_hours, sla.overdue_label)
                        : sla?.is_overdue === false
                          ? 'Within SLA'
                          : 'Not available'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted"><Tr text="Attributable delay" /></dt>
                    <dd className="m-0 font-semibold text-ink tabular-nums">
                      {sla?.attributable_delay_hours !== null &&
                      sla?.attributable_delay_hours !== undefined
                        ? formatHoursLabel(
                            sla.attributable_delay_hours,
                            sla.attributable_delay_label,
                          )
                        : sla?.attributable_delay_label?.trim() || 'Not available'}
                    </dd>
                  </div>
                </dl>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px] hairline-t pt-2.5">
                  <div className="flex flex-col gap-0.5">
                    <span className="text-muted inline-flex items-center gap-1">
                      <Building2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      <Tr text="Responsible department" />
                    </span>
                    <span className="font-medium text-ink">
                      {sla?.responsible_department || sla?.responsible_department_id || 'Not available'}
                    </span>
                  </div>
                  <div className="flex flex-col gap-1">
                    <span className="text-muted">
                      <Tr text="Blocking departments" />
                    </span>
                    {blockingDepts.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {blockingDepts.map((dept, idx) => (
                          <span
                            key={`${idx}-${typeof dept === 'string' ? dept : dept.department_name}`}
                            className="inline-flex items-center px-2 py-0.5 rounded-[6px] border border-ask/25 bg-ask-bg text-ink text-[11px] font-medium"
                          >
                            {formatBlockingDept(dept)}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="text-muted">
                        <Tr text="None recorded" />
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Point deductions & historical ledger */}
              <div className="rounded-[10px] border border-line bg-surface p-3.5 flex flex-col gap-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[13px] font-semibold text-ink">
                    <Tr text="Point deductions & ledger history" />
                  </h3>
                  <div className="flex flex-wrap items-center gap-3 text-[12px] tabular-nums">
                    <span className="text-muted">
                      <Tr text="Deductions:" />{' '}
                      <strong className={deltaToneClass(bundle.total_deduction_bp)}>
                        {formatScoreBp(bundle.total_deduction_bp, true)}
                      </strong>
                    </span>
                    <span className="text-muted">
                      <Tr text="Recoveries:" />{' '}
                      <strong className={deltaToneClass(bundle.total_recovery_bp)}>
                        {formatScoreBp(bundle.total_recovery_bp, true)}
                      </strong>
                    </span>
                    <span className="text-muted">
                      <Tr text="Net:" />{' '}
                      <strong className={deltaToneClass(bundle.net_change_bp)}>
                        {formatScoreBp(bundle.net_change_bp, true)}
                      </strong>
                    </span>
                  </div>
                </div>

                {currentDeductions.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[11px] font-semibold text-muted">
                      <Tr text="Current point deductions" /> ({currentDeductions.length})
                    </span>
                    {currentDeductions.map((tx) => (
                      <LedgerRowButton
                        key={`current-${tx.tx_id}`}
                        tx={tx}
                        onSelect={setSelectedTxId}
                      />
                    ))}
                  </div>
                ) : null}

                {historicalTransactions.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[11px] font-semibold text-muted">
                      <Tr text="Historical ledger" /> ({historicalTransactions.length})
                    </span>
                    {historicalTransactions.map((tx) => (
                      <LedgerRowButton
                        key={`hist-${tx.tx_id}`}
                        tx={tx}
                        onSelect={setSelectedTxId}
                      />
                    ))}
                  </div>
                ) : null}

                {currentDeductions.length === 0 && historicalTransactions.length === 0 ? (
                  <p className="text-[12px] text-muted m-0">
                    <Tr text="No score transactions recorded for this grievance." />
                  </p>
                ) : null}
              </div>
            </>
          )}
        </div>
      ) : null}

      <TransactionDetailDrawer
        txId={selectedTxId}
        onClose={() => setSelectedTxId(null)}
      />
    </section>
  );
};

export default GrievanceAccountabilityCard;
