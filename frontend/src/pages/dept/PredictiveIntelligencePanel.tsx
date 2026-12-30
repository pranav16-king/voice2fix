import React, { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  Clock,
  Info,
  Repeat,
  ShieldCheck,
  Timer,
} from 'lucide-react';
import type { DepartmentPredictionsResponse } from '../../api/departmentPortal';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { formatIstTimestamp } from '../../utils/formatters';
import { Button, Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';

interface Props {
  data?: DepartmentPredictionsResponse;
  isLoading: boolean;
  isError: boolean;
  errorText?: string;
  windowDays: number;
  onChangeWindow: (days: 7 | 30 | 90) => void;
  onRetry: () => void;
}

const WINDOW_OPTS = [7, 30, 90] as const;

function num(val: number | null | undefined): number {
  return typeof val === 'number' && Number.isFinite(val) ? val : 0;
}

function qualityTone(q?: string | null): 'success' | 'warning' | 'danger' | 'neutral' {
  const norm = (q ?? '').toUpperCase();
  if (norm === 'HIGH') return 'success';
  if (norm === 'MEDIUM' || norm === 'LOW') return 'warning';
  if (norm === 'INSUFFICIENT') return 'danger';
  return 'neutral';
}

function slaStateTone(st?: string | null): 'success' | 'warning' | 'danger' | 'neutral' | 'info' {
  const norm = (st ?? '').toUpperCase();
  if (norm === 'ALREADY_BREACHED' || norm === 'PREDICTED_HIGH_RISK' || norm === 'RESOLVED_AFTER_SLA') {
    return 'danger';
  }
  if (norm === 'PREDICTED_AT_RISK') return 'warning';
  if (norm === 'WITHIN_SLA' || norm === 'RESOLVED_WITHIN_SLA') return 'success';
  return 'neutral';
}

function formatDays(val?: number | null): string {
  return typeof val === 'number' && Number.isFinite(val) ? `${val}d` : '—';
}

export const PredictiveIntelligencePanel: React.FC<Props> = ({
  data,
  isLoading,
  isError,
  errorText,
  windowDays,
  onChangeWindow,
  onRetry,
}) => {
  const colors = useThemeColors();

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

  const subcatProfiles = useMemo(
    () => (Array.isArray(data?.subcategory_profiles) ? data.subcategory_profiles : []),
    [data?.subcategory_profiles],
  );

  const subcatChart = useMemo(
    () =>
      subcatProfiles
        .filter((p) => p && (typeof p.p50_days === 'number' || typeof p.p90_days === 'number'))
        .slice(0, 8)
        .map((p) => {
          const label = p.subcategory || p.category || p.category_id || 'Unknown';
          return {
            name: label.length > 22 ? `${label.slice(0, 21)}…` : label,
            p50: typeof p.p50_days === 'number' && Number.isFinite(p.p50_days) ? p.p50_days : null,
            p90: typeof p.p90_days === 'number' && Number.isFinite(p.p90_days) ? p.p90_days : null,
          };
        }),
    [subcatProfiles],
  );

  if (isLoading && !data) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
      </div>
    );
  }

  if (isError) {
    return (
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-block shrink-0 mt-0.5" strokeWidth={1.75} />
            <div>
              <div className="text-[14px] font-semibold text-ink">
                <Tr text="Unable to load predictive intelligence" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">
                {errorText || 'Please verify your connection and retry.'}
              </p>
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <Tr text="Retry" />
          </Button>
        </div>
      </Card>
    );
  }

  if (!data || !data.sla_state_counts || !data.recurrence) {
    return (
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-2.5">
            <Info className="w-5 h-5 text-muted shrink-0 mt-0.5" strokeWidth={1.75} />
            <div>
              <div className="text-[14px] font-semibold text-ink">
                <Tr text="No predictive intelligence data available yet" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">
                <Tr text="Once sufficient historical or live grievance data is available, statistical SLA and recurrence forecasts will appear here." />
              </p>
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <Tr text="Retry" />
          </Button>
        </div>
      </Card>
    );
  }

  const sc = data.sla_state_counts;
  const ticketForecasts = Array.isArray(data.ticket_forecasts) ? data.ticket_forecasts : [];
  const byLocality = Array.isArray(data.recurrence.by_locality) ? data.recurrence.by_locality : [];
  const liveDistinction = data.recurrence.live_distinction;
  const smoothing = data.recurrence.smoothing;
  const hasLowData =
    ticketForecasts.some(
      (tf) =>
        tf?.sla?.evidence_quality === 'LOW' || tf?.sla?.evidence_quality === 'INSUFFICIENT',
    ) ||
    subcatProfiles.some(
      (p) => p?.evidence_quality === 'LOW' || p?.evidence_quality === 'INSUFFICIENT',
    ) ||
    (data.data_provenance ?? '').toUpperCase().includes('SYNTHETIC');

  return (
    <div className="flex flex-col gap-6">
      {/* Method, Provenance & Underline Window Selector */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 border-b border-line pb-2 text-[12px]">
        <div className="flex flex-wrap items-center gap-2 text-muted pb-1">
          <ShieldCheck className="w-4 h-4 text-allow shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="font-semibold text-ink">
            <Tr text="Deterministic Kaplan-Meier + Beta-Binomial + Qdrant RAG" />
          </span>
          <StatusChip label="No custom ML training" tone="success" />
          {data.data_provenance ? (
            <StatusChip label={data.data_provenance} tone="neutral" />
          ) : null}
          <span className="font-mono-code">
            {formatIstTimestamp(data.calculated_at)}
          </span>
        </div>

        <div className="inline-flex items-center gap-4 self-start md:self-auto" role="group" aria-label="Recurrence window">
          <span className="text-[11px] font-medium text-muted pb-2">
            <Tr text="Recurrence window" />
          </span>
          {WINDOW_OPTS.map((opt) => {
            const active = windowDays === opt;
            return (
              <button
                key={opt}
                type="button"
                onClick={() => onChangeWindow(opt)}
                aria-pressed={active}
                className={`pb-2 -mb-[9px] text-[12px] font-semibold border-b-2 transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'border-accent text-ink'
                    : 'border-transparent text-muted hover:text-ink'
                }`}
              >
                {opt}d
              </button>
            );
          })}
        </div>
      </div>

      {hasLowData ? (
        <div
          role="status"
          className="rounded-[12px] border border-line bg-ask-bg text-ink px-4 py-2.5 text-[12px] flex items-start gap-2.5"
        >
          <Info className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <span>
            <Tr text="One or more cohorts have limited sample size or archive-backed provenance. Forecasts are statistical planning estimates only and require human verification." />
          </span>
        </div>
      ) : null}

      {/* 1. SLA Breach Prediction Section */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3.5 border-b border-line">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-ask" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="1. SLA Breach Prediction" />
            </h2>
          </div>
          <span className="text-[12px] text-muted font-mono-code">
            P(T &gt; D | T &gt; a) = S(D) / S(a)
          </span>
        </div>

        <div className="bg-line grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-px border-b border-line text-center">
          {(
            [
              ['Within SLA', num(sc.WITHIN_SLA), 'text-allow'],
              ['At Risk', num(sc.PREDICTED_AT_RISK), 'text-ask'],
              ['High Risk', num(sc.PREDICTED_HIGH_RISK), 'text-block'],
              ['Breached', num(sc.ALREADY_BREACHED), 'text-block'],
              ['Res. On-Time', num(sc.RESOLVED_WITHIN_SLA), 'text-allow'],
              ['Res. Late', num(sc.RESOLVED_AFTER_SLA), 'text-ask'],
              ['Insufficient', num(sc.INSUFFICIENT_EVIDENCE), 'text-muted'],
            ] as const
          ).map(([label, val, cls]) => (
            <div key={label} className="bg-surface p-3">
              <div className={`text-[22px] font-semibold tabular-nums leading-none ${cls}`}>
                {val}
              </div>
              <div className="text-[11px] text-muted mt-1.5">{label}</div>
            </div>
          ))}
        </div>

        {ticketForecasts.length === 0 ? (
          <p className="p-6 text-center text-[13px] text-muted">
            <Tr text="No live tickets currently assigned to this scope." />
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead className="bg-raised border-b border-line text-muted font-semibold">
                <tr className="h-9">
                  <th className="px-4"><Tr text="Ticket" /></th>
                  <th className="px-3"><Tr text="Subcategory" /></th>
                  <th className="px-3"><Tr text="SLA State" /></th>
                  <th className="px-3 text-right"><Tr text="Breach Risk" /></th>
                  <th className="px-3 text-right"><Tr text="Remaining" /></th>
                  <th className="px-4"><Tr text="Fallback & Evidence" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {ticketForecasts.slice(0, 15).map((tf) => {
                  const slaState = tf?.sla?.sla_state || 'INSUFFICIENT_EVIDENCE';
                  const riskVal = tf?.sla?.predicted_breach_risk;
                  const remHours = tf?.sla?.remaining_hours;
                  return (
                    <tr key={tf.ticket_id} className="hover:bg-raised">
                      <td className="px-4 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                        {tf.ticket_id}
                      </td>
                      <td className="px-3 py-2.5 text-ink">
                        {tf.subcategory || tf.category || '—'}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <StatusChip
                          label={slaState.replace(/_/g, ' ')}
                          tone={slaStateTone(slaState)}
                        />
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono-code font-semibold tabular-nums text-ink">
                        {typeof riskVal === 'number' && Number.isFinite(riskVal)
                          ? `${Math.round(riskVal * 100)}%`
                          : '—'}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-muted whitespace-nowrap">
                        {slaState.startsWith('RESOLVED')
                          ? 'Closed'
                          : typeof remHours === 'number' && Number.isFinite(remHours)
                            ? remHours < 0
                              ? `${Math.abs(remHours).toFixed(0)}h overdue`
                              : `${remHours.toFixed(0)}h left`
                            : '—'}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <StatusChip
                            label={tf?.sla?.evidence_quality || 'INSUFFICIENT'}
                            tone={qualityTone(tf?.sla?.evidence_quality)}
                          />
                          <span className="text-[11px] text-muted">
                            {tf?.sla?.fallback_level || 'insufficient_evidence'} (n=
                            {num(tf?.sla?.effective_sample_size)})
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {ticketForecasts.length > 15 ? (
              <div className="px-4 py-2 border-t border-line text-[11px] text-muted text-right">
                <Tr text={`Showing 15 of ${ticketForecasts.length} ticket forecasts`} />
              </div>
            ) : null}
          </div>
        )}
      </Card>

      {/* 2. Recurrence Prediction Section */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3.5 border-b border-line">
          <div className="flex items-center gap-2">
            <Repeat className="w-4 h-4 text-ink" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="2. Grievance Recurrence Prediction" /> ({data.recurrence.window_days ?? windowDays}d)
            </h2>
          </div>
          {smoothing &&
          typeof smoothing.alpha === 'number' &&
          typeof smoothing.beta === 'number' ? (
            <span className="text-[12px] text-muted tabular-nums font-mono-code">
              P = (R + {smoothing.alpha}) / (N + {smoothing.alpha + smoothing.beta})
            </span>
          ) : null}
        </div>

        <div className="bg-line grid grid-cols-1 sm:grid-cols-3 gap-px border-b border-line text-[12px]">
          <div className="bg-surface p-4">
            <div className="text-[24px] font-semibold tabular-nums text-ink leading-none">
              {num(liveDistinction?.independent_incidents)}
            </div>
            <div className="text-muted mt-1.5"><Tr text="Live independent incidents" /></div>
          </div>
          <div className="bg-surface p-4">
            <div className="text-[24px] font-semibold tabular-nums text-ask leading-none">
              {num(liveDistinction?.duplicate_ongoing_clusters)}
            </div>
            <div className="text-muted mt-1.5">
              <Tr text="Duplicate ongoing clusters (excluded)" />
            </div>
          </div>
          <div className="bg-surface p-4">
            <div className="text-[24px] font-semibold tabular-nums text-ink leading-none">
              {num(liveDistinction?.reopened_tickets)}
            </div>
            <div className="text-muted mt-1.5"><Tr text="Reopened live grievances" /></div>
          </div>
        </div>

        {data.recurrence.ground_truth_limitation ? (
          <div className="px-4 py-2.5 border-b border-line bg-raised text-[12px] text-muted flex items-start gap-2">
            <Info className="w-4 h-4 shrink-0 mt-0.5 text-ask" strokeWidth={1.75} aria-hidden="true" />
            <span>{data.recurrence.ground_truth_limitation}</span>
          </div>
        ) : null}

        {byLocality.length === 0 ? (
          <p className="p-6 text-center text-[13px] text-muted">
            <Tr text="Insufficient historical recurrence cohorts for this scope." />
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead className="bg-raised border-b border-line text-muted font-semibold">
                <tr className="h-9">
                  <th className="px-4"><Tr text="Subcategory" /></th>
                  <th className="px-3"><Tr text="Normalized Locality" /></th>
                  <th className="px-3 text-right"><Tr text="Incidents" /></th>
                  <th className="px-3 text-right"><Tr text="Eligible / Recurred" /></th>
                  <th className="px-3 text-right"><Tr text="Recurrence Prob." /></th>
                  <th className="px-4"><Tr text="Quality" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {byLocality.slice(0, 12).map((row, idx) => (
                  <tr
                    key={`${row.category_id}-${row.normalized_locality}-${idx}`}
                    className="hover:bg-raised"
                  >
                    <td className="px-4 py-2.5 text-ink font-medium">
                      {row.subcategory || row.category || '—'}
                    </td>
                    <td className="px-3 py-2.5 text-ink">
                      {row.display_locality || row.normalized_locality || 'Unspecified'}
                      {row.taluka ? <span className="text-muted"> · {row.taluka}</span> : null}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-ink">
                      {num(row.historical_incidents)}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-muted">
                      {num(row.eligible_with_followup)} / {num(row.confirmed_recurrences)}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono-code font-semibold tabular-nums text-ink">
                      {typeof row.probability === 'number' && Number.isFinite(row.probability)
                        ? `${Math.round(row.probability * 100)}%`
                        : 'Insufficient'}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusChip
                        label={row.evidence_quality || 'INSUFFICIENT'}
                        tone={qualityTone(row.evidence_quality)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {byLocality.length > 12 ? (
              <div className="px-4 py-2 border-t border-line text-[11px] text-muted text-right">
                <Tr text={`Showing 12 of ${byLocality.length} locality cohorts`} />
              </div>
            ) : null}
          </div>
        )}
      </Card>

      {/* 3. Expected Resolution Time Section */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3.5 border-b border-line">
          <div className="flex items-center gap-2">
            <Timer className="w-4 h-4 text-allow" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="3. Expected Resolution Time (P50 / P75 / P90)" />
            </h2>
          </div>
          <span className="text-[12px] text-muted">
            <Tr text="Planning estimates only — not guaranteed deadlines" />
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 p-4 items-start">
          <div className="lg:col-span-6 overflow-x-auto min-w-0">
            {subcatProfiles.length === 0 ? (
              <div className="h-[220px] flex items-center justify-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
                <Tr text="No subcategory duration profiles available yet." />
              </div>
            ) : (
              <table className="w-full text-left border-collapse text-[12px]">
                <thead className="bg-raised border-b border-line text-muted font-semibold">
                  <tr className="h-9">
                    <th className="px-2.5"><Tr text="Subcategory" /></th>
                    <th className="px-2 text-right"><Tr text="SLA" /></th>
                    <th className="px-2 text-right">P50</th>
                    <th className="px-2 text-right">P75</th>
                    <th className="px-2 text-right">P90</th>
                    <th className="px-2.5"><Tr text="Fallback" /></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {subcatProfiles.map((p) => {
                    const fb = p?.fallback_level || 'insufficient_evidence';
                    return (
                      <tr key={p.category_id} className="hover:bg-raised">
                        <td className="px-2.5 py-2 text-ink font-medium">
                          <div>{p.subcategory || p.category || p.category_id}</div>
                          <div className="text-[10px] font-mono-code text-muted">
                            {p.category_id} · {num(p.raw_resolved)}/{num(p.raw_total)} resolved
                          </div>
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-muted">
                          {formatDays(p.sla_days)}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-ink">
                          {formatDays(p.p50_days)}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-ink">
                          {formatDays(p.p75_days)}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-ink">
                          {formatDays(p.p90_days)}
                        </td>
                        <td className="px-2.5 py-2">
                          <StatusChip
                            label={fb === 'subcategory' ? 'Direct' : fb.replace(/_compatible/g, '')}
                            tone={qualityTone(p.evidence_quality)}
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>

          <div className="lg:col-span-6 h-[240px] w-full min-w-0">
            {subcatChart.length === 0 ? (
              <div className="h-full flex items-center justify-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
                <Tr text="Insufficient resolved data for chart." />
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <BarChart data={subcatChart} margin={{ top: 8, right: 12, left: -14, bottom: 20 }}>
                  <CartesianGrid stroke={colors.border} strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: colors.muted, fontSize: 10 }}
                    angle={-15}
                    textAnchor="end"
                    interval={0}
                  />
                  <YAxis
                    tick={{ fill: colors.muted, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar dataKey="p50" name="P50 (days)" fill={colors.allow} radius={[4, 4, 0, 0]} />
                  <Bar dataKey="p90" name="P90 (days)" fill={colors.ask} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
};
