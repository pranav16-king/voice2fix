import React, { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Bot,
  Download,
  ShieldAlert,
} from 'lucide-react';
import { toast } from 'sonner';
import { useQuery } from '@tanstack/react-query';
import {
  downloadDepartmentCsv,
  fetchDepartmentPredictions,
  type DepartmentContextResponse,
  type DepartmentDashboardResponse,
} from '../../api/departmentPortal';
import { getApiErrorMessage } from '../../api/client';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { Button, Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';
import { PredictiveIntelligencePanel } from './PredictiveIntelligencePanel';

type AnalyticsTab =
  | 'overview'
  | 'predictions'
  | 'sla'
  | 'categories'
  | 'areas'
  | 'sensitive'
  | 'reports';

interface Props {
  context?: DepartmentContextResponse;
  dashboard?: DepartmentDashboardResponse;
  isLoading: boolean;
  isError: boolean;
  errorText?: string;
  days: number;
  effectiveDeptId: string;
  onChangeDays: (days: number) => void;
  onRetry: () => void;
}

const DAY_OPTIONS = [7, 14, 30, 90] as const;

const ANALYTICS_TABS: Array<{ id: AnalyticsTab; label: string }> = [
  { id: 'overview', label: 'Overview' },
  { id: 'predictions', label: 'Predictions' },
  { id: 'sla', label: 'SLA Performance' },
  { id: 'categories', label: 'Category Analysis' },
  { id: 'areas', label: 'Area Analysis' },
  { id: 'sensitive', label: 'Sensitive Cases' },
  { id: 'reports', label: 'Reports' },
];

export const DepartmentAnalyticsSection: React.FC<Props> = ({
  context,
  dashboard,
  isLoading,
  isError,
  errorText,
  days,
  effectiveDeptId,
  onChangeDays,
  onRetry,
}) => {
  const colors = useThemeColors();
  const [tab, setTab] = useState<AnalyticsTab>('overview');
  const [exporting, setExporting] = useState(false);
  const [predictionWindow, setPredictionWindow] = useState<7 | 30 | 90>(30);

  const predictionsQuery = useQuery({
    queryKey: ['department', 'predictions', effectiveDeptId, predictionWindow],
    queryFn: () => fetchDepartmentPredictions(predictionWindow, effectiveDeptId || undefined),
    enabled: Boolean(effectiveDeptId) && (tab === 'predictions' || tab === 'sla'),
    staleTime: 30_000,
    retry: 1,
  });

  const slaRingData = useMemo(() => {
    const k = dashboard?.kpis;
    if (!k) return [];
    const total = k.within_sla + k.at_risk + k.overdue;
    if (total === 0) return [{ name: 'No tickets', value: 1, color: colors.border }];
    return [
      { name: 'On-Time', value: k.within_sla, color: colors.allow },
      { name: 'At Risk', value: k.at_risk, color: colors.ask },
      { name: 'Overdue', value: k.overdue, color: colors.block },
    ].filter((s) => s.value > 0);
  }, [dashboard?.kpis, colors]);

  const categoryChartData = useMemo(
    () =>
      (dashboard?.category_breakdown ?? []).slice(0, 10).map((c) => ({
        name: c.subcategory || c.category,
        count: c.count,
        pct: c.pct,
      })),
    [dashboard?.category_breakdown],
  );

  const topAreas = useMemo(() => (dashboard?.area_breakdown ?? []).slice(0, 5), [dashboard?.area_breakdown]);

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadDepartmentCsv(days, effectiveDeptId || undefined);
      toast.success(`Exported ${days}-day department report CSV`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Unable to export CSV report');
    } finally {
      setExporting(false);
    }
  };

  if (isLoading && !dashboard) {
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
                <Tr text="Unable to load analytics & SLA report" />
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

  const k = dashboard?.kpis;
  const ai = dashboard?.ai_insights;
  const sens = dashboard?.sensitive_summary;
  const totalSlaBase = (k?.within_sla ?? 0) + (k?.at_risk ?? 0) + (k?.overdue ?? 0);
  const pct = (n: number) => (totalSlaBase > 0 ? Math.round((n / totalSlaBase) * 100) : 0);

  return (
    <div className="flex flex-col gap-6">
      {/* Tabs + Date Range + Export */}
      <Card padding="sm">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 flex-wrap">
            {ANALYTICS_TABS.map((t) => {
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  aria-pressed={active}
                  className={`h-8 px-3 rounded-[8px] text-[12px] font-semibold border transition-colors cursor-pointer ${
                    active
                      ? 'bg-accent text-on-accent border-accent'
                      : 'bg-raised text-muted border-line hover:text-ink'
                  }`}
                >
                  <Tr text={t.label} />
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <div className="inline-flex items-center p-0.5 rounded-[8px] bg-raised border border-line">
              {DAY_OPTIONS.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => onChangeDays(opt)}
                  aria-pressed={days === opt}
                  className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer ${
                    days === opt ? 'bg-accent text-on-accent' : 'text-muted hover:text-ink'
                  }`}
                >
                  {opt}d
                </button>
              ))}
            </div>
            <Button
              size="sm"
              variant="secondary"
              loading={exporting}
              onClick={handleExport}
              icon={<Download className="w-3.5 h-3.5" strokeWidth={1.75} />}
            >
              <Tr text="Export CSV" />
            </Button>
          </div>
        </div>
      </Card>

      {/* Predictions Tab (3-Output Statistical Intelligence) */}
      {tab === 'predictions' ? (
        <PredictiveIntelligencePanel
          data={predictionsQuery.data}
          isLoading={predictionsQuery.isLoading}
          isError={predictionsQuery.isError}
          errorText={predictionsQuery.isError ? getApiErrorMessage(predictionsQuery.error) : undefined}
          windowDays={predictionWindow}
          onChangeWindow={setPredictionWindow}
          onRetry={() => void predictionsQuery.refetch()}
        />
      ) : null}

      {/* Top Summary Trio (shown on Overview, SLA, Sensitive) */}
      {tab === 'overview' || tab === 'sla' || tab === 'sensitive' ? (
        <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <Card className="flex flex-col gap-3">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="SLA Performance" />
            </h2>
            <div className="flex items-center gap-4">
              <div className="w-[116px] h-[116px] relative shrink-0">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={slaRingData}
                      dataKey="value"
                      innerRadius={38}
                      outerRadius={54}
                      stroke="none"
                    >
                      {slaRingData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                  </PieChart>
                </ResponsiveContainer>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-[18px] font-semibold tabular-nums text-ink leading-none">
                    {Math.round(k?.sla_on_time_pct ?? 0)}%
                  </span>
                  <span className="text-[10px] text-muted mt-0.5"><Tr text="On-Time" /></span>
                </div>
              </div>
              <div className="flex-1 flex flex-col gap-2 text-[12px]">
                <div className="flex items-center justify-between">
                  <span className="text-allow font-medium"><Tr text="On-Time" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {k?.within_sla ?? 0} ({pct(k?.within_sla ?? 0)}%)
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-ask font-medium"><Tr text="At Risk" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {k?.at_risk ?? 0} ({pct(k?.at_risk ?? 0)}%)
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-block font-medium"><Tr text="Overdue" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {k?.overdue ?? 0} ({pct(k?.overdue ?? 0)}%)
                  </span>
                </div>
              </div>
            </div>
          </Card>

          <Card className="flex flex-col justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Resolution Time (Avg)" />
            </h2>
            <div className="flex items-baseline gap-2">
              <span className="text-[30px] font-semibold tabular-nums text-ink leading-none">
                {k?.avg_resolution_hours != null ? `${k.avg_resolution_hours} hrs` : '—'}
              </span>
              {k?.avg_resolution_hours == null ? (
                <span className="text-[12px] text-muted"><Tr text="No resolved tickets yet" /></span>
              ) : null}
            </div>
            <div className="h-[88px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={dashboard?.trend ?? []}>
                  <Area
                    type="monotone"
                    dataKey="resolved"
                    stroke={colors.allow}
                    fill={colors.allow}
                    fillOpacity={0.16}
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Sensitive Cases" />
              </h2>
              <ShieldAlert className="w-4 h-4 text-block" strokeWidth={1.75} />
            </div>
            <div className="flex items-center gap-4">
              <div className="rounded-[12px] bg-block-bg border border-block/20 px-4 py-3 text-center">
                <div className="text-[26px] font-semibold tabular-nums text-block leading-none">
                  {sens?.total ?? 0}
                </div>
                <div className="text-[11px] text-ink mt-1"><Tr text="Total" /></div>
              </div>
              <div className="flex-1 flex flex-col gap-1.5 text-[12px]">
                <div className="flex items-center justify-between">
                  <span className="text-muted"><Tr text="High Priority" /></span>
                  <span className="font-semibold tabular-nums text-ink">{sens?.high_priority ?? 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted"><Tr text="Citizen Escalated" /></span>
                  <span className="font-semibold tabular-nums text-ink">{sens?.citizen_escalated ?? 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted"><Tr text="Identity Protected" /></span>
                  <span className="font-semibold tabular-nums text-ink">{sens?.identity_protected ?? 0}</span>
                </div>
              </div>
            </div>
          </Card>
        </section>
      ) : null}

      {/* Category & Area Analysis */}
      {tab === 'overview' || tab === 'categories' || tab === 'areas' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {tab === 'overview' || tab === 'categories' ? (
            <Card className={`${tab === 'categories' ? 'lg:col-span-12' : 'lg:col-span-7'} flex flex-col gap-3`}>
              <div className="flex items-center justify-between">
                <h2 className="text-[15px] font-semibold text-ink">
                  <Tr text="Category & Subcategory Analysis" />
                </h2>
                <span className="text-[12px] text-muted tabular-nums">
                  {categoryChartData.length} <Tr text="subcategories" />
                </span>
              </div>
              {categoryChartData.length === 0 ? (
                <div className="py-10 text-center text-[13px] text-muted">
                  <Tr text="No grievances in selected window." />
                </div>
              ) : (
                <div className="h-[260px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={categoryChartData}
                      layout="vertical"
                      margin={{ top: 4, right: 20, left: 20, bottom: 4 }}
                    >
                      <CartesianGrid stroke={colors.border} strokeDasharray="3 3" horizontal={false} />
                      <XAxis
                        type="number"
                        allowDecimals={false}
                        tick={{ fill: colors.muted, fontSize: 11 }}
                        axisLine={{ stroke: colors.border }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={140}
                        tick={{ fill: colors.text, fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: colors.surface,
                          borderColor: colors.border,
                          borderRadius: 8,
                          color: colors.text,
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="count" name="Grievances" fill={colors.allow} radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          ) : null}

          {tab === 'overview' || tab === 'areas' ? (
            <Card className={`${tab === 'areas' ? 'lg:col-span-12' : 'lg:col-span-5'} flex flex-col gap-3`}>
              <h2 className="text-[15px] font-semibold text-ink">
                <Tr text="Area-wise Grievance Hotspots (Top 5)" />
              </h2>
              {topAreas.length === 0 ? (
                <div className="py-10 text-center text-[13px] text-muted">
                  <Tr text="No area data in selected window." />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[13px]">
                    <thead className="border-b border-line text-[11px] font-semibold text-muted">
                      <tr className="h-8">
                        <th className="pr-2">#</th>
                        <th className="px-2"><Tr text="Location / Area" /></th>
                        <th className="px-2 text-right"><Tr text="Count" /></th>
                        <th className="pl-2 text-right"><Tr text="Trend" /></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {(tab === 'areas' ? (dashboard?.area_breakdown ?? []) : topAreas).map((row, idx) => (
                        <tr key={row.area} className="h-10">
                          <td className="pr-2 tabular-nums text-muted">{idx + 1}</td>
                          <td className="px-2 font-medium text-ink truncate max-w-[180px]">{row.area}</td>
                          <td className="px-2 text-right font-semibold tabular-nums text-ink">{row.count}</td>
                          <td className="pl-2 text-right tabular-nums">
                            {row.delta > 0 ? (
                              <span className="inline-flex items-center gap-0.5 text-block text-[12px] font-semibold">
                                <ArrowUpRight className="w-3.5 h-3.5" />+{row.delta}
                              </span>
                            ) : row.delta < 0 ? (
                              <span className="inline-flex items-center gap-0.5 text-allow text-[12px] font-semibold">
                                <ArrowDownRight className="w-3.5 h-3.5" />{row.delta}
                              </span>
                            ) : (
                              <span className="text-[12px] text-muted">0</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          ) : null}
        </section>
      ) : null}

      {/* SLA Risk Bands & Bottleneck AI Insights */}
      {tab === 'sla' || tab === 'reports' || tab === 'overview' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Card className="lg:col-span-6 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-ink" strokeWidth={1.75} />
                <h2 className="text-[14px] font-semibold text-ink">
                  <Tr text="Bottleneck & Predictive SLA Insights" />
                </h2>
              </div>
              {ai?.bottleneck_report ? (
                <StatusChip label={ai.bottleneck_report.model} tone="neutral" />
              ) : null}
            </div>

            {ai?.bottleneck_report && ai.bottleneck_report.insights.length > 0 ? (
              <div className="flex flex-col gap-2">
                {ai.bottleneck_report.insights.map((ins, i) => (
                  <div key={i} className="rounded-[8px] bg-raised border border-line p-3 text-[12px]">
                    <div className="font-semibold text-ink">{ins.title || ins.category || `Insight ${i + 1}`}</div>
                    <p className="text-muted mt-0.5">{ins.summary || ins.message || 'Review SLA backlog trends.'}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-[13px] text-muted">
                <Tr text="No department-specific bottleneck insights have been generated yet." />
              </p>
            )}

            <div className="grid grid-cols-3 gap-2 pt-2 border-t border-line text-[12px]">
              <div>
                <div className="text-muted"><Tr text="Risk assessed" /></div>
                <div className="font-semibold tabular-nums text-ink">{ai?.risk_assessments_count ?? 0}</div>
              </div>
              <div>
                <div className="text-muted"><Tr text="Open alerts" /></div>
                <div className="font-semibold tabular-nums text-ink">{ai?.open_alerts ?? 0}</div>
              </div>
              <div>
                <div className="text-muted"><Tr text="Avg confidence" /></div>
                <div className="font-semibold tabular-nums text-ink">
                  {ai?.avg_confidence != null ? `${Math.round(ai.avg_confidence * 100)}%` : '—'}
                </div>
              </div>
            </div>
          </Card>

          <Card className="lg:col-span-6 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Authorized Subcategories & SLA Policy" />
              </h2>
              <span className="text-[12px] text-muted tabular-nums">
                {context?.categories.length ?? 0} <Tr text="rules" />
              </span>
            </div>
            {(context?.categories ?? []).length === 0 ? (
              <p className="text-[13px] text-muted">
                <Tr text="No categories mapped to this department." />
              </p>
            ) : (
              <div className="overflow-x-auto max-h-[220px] overflow-y-auto">
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead className="sticky top-0 bg-raised border-b border-line text-muted font-semibold">
                    <tr className="h-8">
                      <th className="px-2"><Tr text="Subcategory" /></th>
                      <th className="px-2 text-right"><Tr text="SLA" /></th>
                      <th className="px-2"><Tr text="Priority" /></th>
                      <th className="px-2"><Tr text="Policy" /></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {(context?.categories ?? []).map((cat) => (
                      <tr key={cat.category_id} className="h-9">
                        <td className="px-2 font-medium text-ink">{cat.subcategory}</td>
                        <td className="px-2 text-right tabular-nums text-ink">{cat.sla_days}d</td>
                        <td className="px-2"><StatusChip label={cat.default_priority} /></td>
                        <td className="px-2 text-muted">
                          {cat.sensitive ? <Tr text="Sensitive" /> : cat.auto_resolution_allowed ? <Tr text="Standard" /> : <Tr text="Review" />}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </section>
      ) : null}
    </div>
  );
};
