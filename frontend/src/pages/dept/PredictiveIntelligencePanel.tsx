import React from 'react';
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

function qualityTone(q: string): 'success' | 'warning' | 'danger' | 'neutral' {
  if (q === 'HIGH') return 'success';
  if (q === 'MEDIUM') return 'warning';
  if (q === 'LOW') return 'warning';
  return 'danger';
}

function slaStateTone(st: string): 'success' | 'warning' | 'danger' | 'neutral' | 'info' {
  if (st === 'ALREADY_BREACHED' || st === 'PREDICTED_HIGH_RISK' || st === 'RESOLVED_AFTER_SLA') return 'danger';
  if (st === 'PREDICTED_AT_RISK') return 'warning';
  if (st === 'WITHIN_SLA' || st === 'RESOLVED_WITHIN_SLA') return 'success';
  return 'neutral';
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

  if (isLoading && !data) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
      </div>
    );
  }

  if (isError) {
    return (
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-block shrink-0 mt-0.5" strokeWidth={1.75} />
            <div>
              <div className="text-[14px] font-semibold text-ink">
                <Tr text="Unable to load predictive intelligence" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">{errorText}</p>
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <Tr text="Retry" />
          </Button>
        </div>
      </Card>
    );
  }

  if (!data || !data.sla_state_counts || !data.recurrence) return null;

  const sc = data.sla_state_counts;
  const subcatChart = data.subcategory_profiles
    .filter((p) => p.breach_rate != null)
    .slice(0, 8)
    .map((p) => ({
      name: p.subcategory.length > 22 ? `${p.subcategory.slice(0, 21)}…` : p.subcategory,
      breachPct: Math.round((p.breach_rate ?? 0) * 100),
      p50: p.p50_days ?? 0,
      p90: p.p90_days ?? 0,
    }));

  return (
    <div className="flex flex-col gap-6">
      {/* Method, Provenance & Window Bar */}
      <Card padding="sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 text-[12px]">
          <div className="flex flex-wrap items-center gap-2 text-muted">
            <ShieldCheck className="w-4 h-4 text-allow shrink-0" strokeWidth={1.75} />
            <span className="font-semibold text-ink">
              <Tr text="Deterministic Kaplan-Meier + Beta-Binomial + Qdrant RAG" />
            </span>
            <StatusChip label="No custom ML training" tone="success" />
            <StatusChip label={data.data_provenance} tone="neutral" />
            <span className="font-mono-code">
              {new Date(data.calculated_at).toLocaleString()}
            </span>
          </div>

          <div className="inline-flex items-center p-0.5 rounded-[8px] bg-raised border border-line self-start md:self-auto">
            <span className="px-2 text-[11px] font-medium text-muted">
              <Tr text="Recurrence window" />
            </span>
            {WINDOW_OPTS.map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => onChangeWindow(opt)}
                aria-pressed={windowDays === opt}
                className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer ${
                  windowDays === opt ? 'bg-accent text-on-accent' : 'text-muted hover:text-ink'
                }`}
              >
                {opt}d
              </button>
            ))}
          </div>
        </div>
      </Card>

      {/* 1. SLA Breach Prediction Section */}
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-ask" strokeWidth={1.75} />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="1. SLA Breach Prediction" />
            </h2>
          </div>
          <span className="text-[12px] text-muted">
            P(T &gt; D | T &gt; a) = S(D) / S(a)
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 text-center">
          {[
            ['Within SLA', sc.WITHIN_SLA ?? 0, 'text-allow'],
            ['At Risk', sc.PREDICTED_AT_RISK ?? 0, 'text-ask'],
            ['High Risk', sc.PREDICTED_HIGH_RISK ?? 0, 'text-block'],
            ['Breached', sc.ALREADY_BREACHED ?? 0, 'text-block'],
            ['Res. On-Time', sc.RESOLVED_WITHIN_SLA ?? 0, 'text-allow'],
            ['Res. Late', sc.RESOLVED_AFTER_SLA ?? 0, 'text-ask'],
            ['Insufficient', sc.INSUFFICIENT_EVIDENCE ?? 0, 'text-muted'],
          ].map(([label, val, cls]) => (
            <div key={String(label)} className="rounded-[8px] bg-raised border border-line p-2.5">
              <div className={`text-[20px] font-semibold tabular-nums leading-none ${cls}`}>
                {val}
              </div>
              <div className="text-[11px] text-muted mt-1">{label}</div>
            </div>
          ))}
        </div>

        {data.ticket_forecasts.length === 0 ? (
          <p className="text-[13px] text-muted">
            <Tr text="No live tickets currently assigned to this scope." />
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead className="bg-raised border-b border-line text-muted font-semibold">
                <tr className="h-9">
                  <th className="px-3"><Tr text="Ticket" /></th>
                  <th className="px-3"><Tr text="Subcategory" /></th>
                  <th className="px-3"><Tr text="SLA State" /></th>
                  <th className="px-3 text-right"><Tr text="Breach Risk" /></th>
                  <th className="px-3 text-right"><Tr text="Remaining" /></th>
                  <th className="px-3"><Tr text="Fallback & Evidence" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.ticket_forecasts.slice(0, 15).map((tf) => (
                  <tr key={tf.ticket_id} className="hover:bg-raised/60">
                    <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                      {tf.ticket_id}
                    </td>
                    <td className="px-3 py-2.5 text-ink">{tf.subcategory}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={tf.sla.sla_state.replace(/_/g, ' ')}
                        tone={slaStateTone(tf.sla.sla_state)}
                      />
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono-code font-semibold tabular-nums text-ink">
                      {tf.sla.predicted_breach_risk != null
                        ? `${Math.round(tf.sla.predicted_breach_risk * 100)}%`
                        : '—'}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-muted whitespace-nowrap">
                      {tf.sla.sla_state.startsWith('RESOLVED')
                        ? 'Closed'
                        : tf.sla.remaining_hours < 0
                          ? `${Math.abs(tf.sla.remaining_hours).toFixed(0)}h overdue`
                          : `${tf.sla.remaining_hours.toFixed(0)}h left`}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <StatusChip
                          label={tf.sla.evidence_quality}
                          tone={qualityTone(tf.sla.evidence_quality)}
                        />
                        <span className="text-[11px] text-muted">
                          {tf.sla.fallback_level} (n={tf.sla.effective_sample_size})
                        </span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* 2. Recurrence Prediction Section */}
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Repeat className="w-4 h-4 text-ink" strokeWidth={1.75} />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="2. Grievance Recurrence Prediction" /> ({data.recurrence.window_days}d)
            </h2>
          </div>
          <span className="text-[12px] text-muted tabular-nums">
            P = (R + {data.recurrence.smoothing.alpha}) / (N + {data.recurrence.smoothing.alpha + data.recurrence.smoothing.beta})
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[12px]">
          <div className="rounded-[8px] bg-raised border border-line p-3">
            <div className="text-[20px] font-semibold tabular-nums text-ink">
              {data.recurrence.live_distinction.independent_incidents}
            </div>
            <div className="text-muted mt-0.5"><Tr text="Live independent incidents" /></div>
          </div>
          <div className="rounded-[8px] bg-ask-bg/60 border border-ask/20 p-3">
            <div className="text-[20px] font-semibold tabular-nums text-ask">
              {data.recurrence.live_distinction.duplicate_ongoing_clusters}
            </div>
            <div className="text-ink mt-0.5"><Tr text="Duplicate ongoing clusters (excluded)" /></div>
          </div>
          <div className="rounded-[8px] bg-raised border border-line p-3">
            <div className="text-[20px] font-semibold tabular-nums text-ink">
              {data.recurrence.live_distinction.reopened_tickets}
            </div>
            <div className="text-muted mt-0.5"><Tr text="Reopened live grievances" /></div>
          </div>
        </div>

        <div className="rounded-[8px] bg-raised border border-line px-3 py-2 text-[12px] text-muted flex items-start gap-2">
          <Info className="w-4 h-4 shrink-0 mt-0.5 text-ask" strokeWidth={1.75} />
          <span>{data.recurrence.ground_truth_limitation}</span>
        </div>

        {data.recurrence.by_locality.length === 0 ? (
          <p className="text-[13px] text-muted">
            <Tr text="Insufficient historical recurrence cohorts for this scope." />
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12px]">
              <thead className="bg-raised border-b border-line text-muted font-semibold">
                <tr className="h-9">
                  <th className="px-3"><Tr text="Subcategory" /></th>
                  <th className="px-3"><Tr text="Normalized Locality" /></th>
                  <th className="px-3 text-right"><Tr text="Incidents" /></th>
                  <th className="px-3 text-right"><Tr text="Eligible / Recurred" /></th>
                  <th className="px-3 text-right"><Tr text="Recurrence Prob." /></th>
                  <th className="px-3"><Tr text="Quality" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recurrence.by_locality.slice(0, 12).map((row) => (
                  <tr
                    key={`${row.category_id}-${row.normalized_locality}`}
                    className="hover:bg-raised/60"
                  >
                    <td className="px-3 py-2 text-ink font-medium">{row.subcategory}</td>
                    <td className="px-3 py-2 text-ink">
                      {row.display_locality}
                      {row.taluka ? <span className="text-muted"> · {row.taluka}</span> : null}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-ink">{row.historical_incidents}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-muted">
                      {row.eligible_with_followup} / {row.confirmed_recurrences}
                    </td>
                    <td className="px-3 py-2 text-right font-mono-code font-semibold tabular-nums text-ink">
                      {row.probability != null ? `${Math.round(row.probability * 100)}%` : 'Insufficient'}
                    </td>
                    <td className="px-3 py-2">
                      <StatusChip label={row.evidence_quality} tone={qualityTone(row.evidence_quality)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* 3. Expected Resolution Time Section */}
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Timer className="w-4 h-4 text-allow" strokeWidth={1.75} />
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="3. Expected Resolution Time (P50 / P75 / P90)" />
            </h2>
          </div>
          <span className="text-[12px] text-muted">
            <Tr text="Planning estimates only — not guaranteed deadlines" />
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div className="lg:col-span-6 overflow-x-auto">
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
                {data.subcategory_profiles.map((p) => (
                  <tr key={p.category_id} className="hover:bg-raised/60">
                    <td className="px-2.5 py-2 text-ink font-medium">
                      <div>{p.subcategory}</div>
                      <div className="text-[10px] font-mono-code text-muted">
                        {p.category_id} · {p.raw_resolved}/{p.raw_total} resolved
                      </div>
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums text-muted">{p.sla_days}d</td>
                    <td className="px-2 py-2 text-right tabular-nums text-ink">{p.p50_days ?? '—'}d</td>
                    <td className="px-2 py-2 text-right tabular-nums text-ink">{p.p75_days ?? '—'}d</td>
                    <td className="px-2 py-2 text-right tabular-nums text-ink">{p.p90_days ?? '—'}d</td>
                    <td className="px-2.5 py-2">
                      <StatusChip
                        label={p.fallback_level === 'subcategory' ? 'Direct' : p.fallback_level.replace(/_compatible/g, '')}
                        tone={qualityTone(p.evidence_quality)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="lg:col-span-6 h-[240px]">
            {subcatChart.length === 0 ? (
              <div className="h-full flex items-center justify-center text-[13px] text-muted">
                <Tr text="Insufficient resolved data for chart." />
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={subcatChart} margin={{ top: 8, right: 12, left: -14, bottom: 20 }}>
                  <CartesianGrid stroke={colors.border} strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: colors.muted, fontSize: 10 }}
                    angle={-15}
                    textAnchor="end"
                    interval={0}
                  />
                  <YAxis tick={{ fill: colors.muted, fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: colors.surface,
                      borderColor: colors.border,
                      borderRadius: 8,
                      color: colors.text,
                      fontSize: 12,
                    }}
                  />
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
