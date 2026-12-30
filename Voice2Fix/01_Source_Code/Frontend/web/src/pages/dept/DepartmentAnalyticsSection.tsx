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

function num(val: number | null | undefined): number {
  return typeof val === 'number' && Number.isFinite(val) ? val : 0;
}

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

  // Only fetch predictions when the Predictions tab is active
  const predictionsQuery = useQuery({
    queryKey: ['department', 'predictions', effectiveDeptId, predictionWindow],
    queryFn: () => fetchDepartmentPredictions(predictionWindow, effectiveDeptId || undefined),
    enabled: Boolean(effectiveDeptId) && tab === 'predictions',
    staleTime: 30_000,
    retry: 1,
  });

  const k = dashboard?.kpis;
  const withinSla = num(k?.within_sla);
  const atRisk = num(k?.at_risk);
  const overdue = num(k?.overdue);
  const totalSlaBase = withinSla + atRisk + overdue;

  const slaRingData = useMemo(() => {
    if (!k || totalSlaBase === 0) {
      return [{ name: 'No tickets', value: 1, color: colors.border }];
    }
    return [
      { name: 'On-Time', value: withinSla, color: colors.allow },
      { name: 'At Risk', value: atRisk, color: colors.ask },
      { name: 'Overdue', value: overdue, color: colors.block },
    ].filter((s) => s.value > 0);
  }, [k, totalSlaBase, withinSla, atRisk, overdue, colors]);

  const trendData = useMemo(
    () => (Array.isArray(dashboard?.trend) ? dashboard.trend : []),
    [dashboard?.trend],
  );

  const categoryChartData = useMemo(() => {
    const rows = Array.isArray(dashboard?.category_breakdown)
      ? dashboard.category_breakdown
      : [];
    return rows.slice(0, 10).map((c) => ({
      name: c?.subcategory || c?.category || 'Uncategorized',
      count: num(c?.count),
      pct: num(c?.pct),
    }));
  }, [dashboard?.category_breakdown]);

  const allAreas = useMemo(
    () => (Array.isArray(dashboard?.area_breakdown) ? dashboard.area_breakdown : []),
    [dashboard?.area_breakdown],
  );
  const topAreas = useMemo(() => allAreas.slice(0, 5), [allAreas]);

  const canExport = context?.permissions ? context.permissions.can_export_csv : true;

  const handleExport = async () => {
    if (!canExport) {
      toast.error('Your role does not have permission to export CSV reports.');
      return;
    }
    setExporting(true);
    try {
      await downloadDepartmentCsv(days, effectiveDeptId || undefined);
      toast.success(`Exported ${days}-day department report CSV`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Unable to export CSV report'));
    } finally {
      setExporting(false);
    }
  };

  if (isLoading && !dashboard) {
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
                <Tr text="Unable to load analytics & SLA report" />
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

  const ai = dashboard?.ai_insights;
  const sens = dashboard?.sensitive_summary;
  const bottleneckInsights = Array.isArray(ai?.bottleneck_report?.insights)
    ? ai.bottleneck_report.insights
    : [];
  const categoriesList = Array.isArray(context?.categories) ? context.categories : [];
  const pct = (n: number) => (totalSlaBase > 0 ? Math.round((n / totalSlaBase) * 100) : 0);
  const displayedAreas = tab === 'areas' ? allAreas : topAreas;

  return (
    <div className="flex flex-col gap-6">
      {/* Clean Underline Tabs + Date Range + Export */}
      <div className="flex flex-col xl:flex-row xl:items-end justify-between gap-3 border-b border-line pb-2">
        <div className="flex items-center gap-5 flex-wrap">
          {ANALYTICS_TABS.map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                aria-pressed={active}
                className={`pb-2 -mb-[9px] text-[13px] font-semibold border-b-2 transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'border-accent text-ink'
                    : 'border-transparent text-muted hover:text-ink'
                }`}
              >
                <Tr text={t.label} />
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-4 flex-wrap">
          <div className="inline-flex items-center gap-3" role="group" aria-label="Date range">
            {DAY_OPTIONS.map((opt) => {
              const active = days === opt;
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => onChangeDays(opt)}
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
          <Button
            size="sm"
            variant="secondary"
            loading={exporting}
            disabled={!canExport}
            onClick={() => void handleExport()}
            icon={<Download className="w-3.5 h-3.5" strokeWidth={1.75} />}
          >
            <Tr text="Export CSV" />
          </Button>
        </div>
      </div>

      {/* Predictions Tab (3-Output Statistical Intelligence) */}
      {tab === 'predictions' ? (
        <PredictiveIntelligencePanel
          data={predictionsQuery.data}
          isLoading={predictionsQuery.isLoading}
          isError={predictionsQuery.isError}
          errorText={
            predictionsQuery.isError ? getApiErrorMessage(predictionsQuery.error) : undefined
          }
          windowDays={predictionWindow}
          onChangeWindow={setPredictionWindow}
          onRetry={() => void predictionsQuery.refetch()}
        />
      ) : null}

      {/* Top Summary Trio (shown on Overview, SLA, Sensitive) */}
      {tab === 'overview' || tab === 'sla' || tab === 'sensitive' ? (
        <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <Card className="flex flex-col gap-4 min-w-0">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="SLA Performance" />
            </h2>
            <div className="flex items-center gap-4">
              <div className="w-[112px] h-[112px] relative shrink-0 min-w-0">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <PieChart>
                    <Pie
                      data={slaRingData}
                      dataKey="value"
                      nameKey="name"
                      innerRadius={38}
                      outerRadius={52}
                      stroke="none"
                    >
                      {slaRingData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    {totalSlaBase > 0 ? <Tooltip contentStyle={tooltipStyle} /> : null}
                  </PieChart>
                </ResponsiveContainer>
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <span className="text-[18px] font-semibold tabular-nums text-ink leading-none">
                    {totalSlaBase > 0 ? `${Math.round(num(k?.sla_on_time_pct))}%` : '—'}
                  </span>
                  <span className="text-[10px] text-muted mt-0.5"><Tr text="On-Time" /></span>
                </div>
              </div>
              <div className="flex-1 flex flex-col divide-y divide-line text-[12px]">
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-allow font-medium"><Tr text="On-Time" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {withinSla} ({pct(withinSla)}%)
                  </span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-ask font-medium"><Tr text="At Risk" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {atRisk} ({pct(atRisk)}%)
                  </span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-block font-medium"><Tr text="Overdue" /></span>
                  <span className="tabular-nums font-semibold text-ink">
                    {overdue} ({pct(overdue)}%)
                  </span>
                </div>
              </div>
            </div>
          </Card>

          <Card className="flex flex-col justify-between gap-3 min-w-0">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Resolution Time (Avg)" />
            </h2>
            <div className="flex items-baseline gap-2 flex-wrap">
              <span className="text-[28px] font-semibold tabular-nums text-ink leading-none">
                {typeof k?.avg_resolution_hours === 'number' &&
                Number.isFinite(k.avg_resolution_hours)
                  ? `${k.avg_resolution_hours} hrs`
                  : '—'}
              </span>
              {k?.avg_resolution_hours == null ? (
                <span className="text-[12px] text-muted"><Tr text="No resolved tickets yet" /></span>
              ) : null}
            </div>
            {trendData.length === 0 ? (
              <div className="h-[88px] flex items-center justify-center text-[12px] text-muted border border-dashed border-line rounded-[8px]">
                <Tr text="No resolution trend in this window" />
              </div>
            ) : (
              <div className="h-[88px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <AreaChart data={trendData}>
                    <Tooltip contentStyle={tooltipStyle} />
                    <Area
                      type="monotone"
                      dataKey="resolved"
                      name="Resolved"
                      stroke={colors.allow}
                      fill={colors.allow}
                      fillOpacity={0.14}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card className="flex flex-col justify-between gap-4 min-w-0">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Sensitive Cases" />
              </h2>
              <ShieldAlert className="w-4 h-4 text-block" strokeWidth={1.75} aria-hidden="true" />
            </div>
            <div className="flex items-center gap-4">
              <div className="rounded-[8px] border border-line bg-surface px-4 py-3 text-center shrink-0">
                <div className="text-[26px] font-semibold tabular-nums text-block leading-none">
                  {num(sens?.total)}
                </div>
                <div className="text-[11px] text-muted mt-1"><Tr text="Total" /></div>
              </div>
              <div className="flex-1 flex flex-col divide-y divide-line text-[12px]">
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-muted"><Tr text="High Priority" /></span>
                  <span className="font-semibold tabular-nums text-ink">
                    {num(sens?.high_priority)}
                  </span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-muted"><Tr text="Citizen Escalated" /></span>
                  <span className="font-semibold tabular-nums text-ink">
                    {num(sens?.citizen_escalated)}
                  </span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-muted"><Tr text="Identity Protected" /></span>
                  <span className="font-semibold tabular-nums text-ink">
                    {num(sens?.identity_protected)}
                  </span>
                </div>
              </div>
            </div>
          </Card>
        </section>
      ) : null}

      {/* Report Export Summary on Reports Tab */}
      {tab === 'reports' ? (
        <Card className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Department Grievance Export" />
            </h2>
            <p className="text-[13px] text-muted tabular-nums">
              {days}d window: <strong className="text-ink">{num(k?.total)}</strong> grievances ·{' '}
              <strong className="text-ink">{num(dashboard?.all_time_tickets)}</strong> all-time
              {!canExport ? ' · Export permission restricted for your role.' : ''}
            </p>
          </div>
          <Button
            size="sm"
            variant="primary"
            loading={exporting}
            disabled={!canExport}
            onClick={() => void handleExport()}
            icon={<Download className="w-4 h-4" strokeWidth={1.75} />}
          >
            <Tr text={`Download ${days}d CSV`} />
          </Button>
        </Card>
      ) : null}

      {/* Category & Area Analysis */}
      {tab === 'overview' || tab === 'categories' || tab === 'areas' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {tab === 'overview' || tab === 'categories' ? (
            <Card
              className={`${tab === 'categories' ? 'lg:col-span-12' : 'lg:col-span-7'} flex flex-col gap-4 min-w-0`}
            >
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h2 className="text-[15px] font-semibold text-ink">
                  <Tr text="Category & Subcategory Analysis" />
                </h2>
                <span className="text-[12px] text-muted tabular-nums">
                  {categoryChartData.length} <Tr text="subcategories" />
                </span>
              </div>
              {categoryChartData.length === 0 ? (
                <div className="py-10 text-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
                  <Tr text="No grievances in selected window." />
                </div>
              ) : (
                <div className="h-[260px] w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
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
                      <Tooltip contentStyle={tooltipStyle} />
                      <Bar
                        dataKey="count"
                        name="Grievances"
                        fill={colors.allow}
                        radius={[0, 6, 6, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          ) : null}

          {tab === 'overview' || tab === 'areas' ? (
            <Card
              className={`${tab === 'areas' ? 'lg:col-span-12' : 'lg:col-span-5'} flex flex-col gap-4 min-w-0`}
            >
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h2 className="text-[15px] font-semibold text-ink">
                  {tab === 'areas' ? (
                    <Tr text="Area-wise Grievance Hotspots" />
                  ) : (
                    <Tr text="Area-wise Grievance Hotspots (Top 5)" />
                  )}
                </h2>
                {tab === 'areas' ? (
                  <span className="text-[12px] text-muted tabular-nums">
                    {allAreas.length} <Tr text="area(s)" />
                  </span>
                ) : null}
              </div>
              {displayedAreas.length === 0 ? (
                <div className="py-10 text-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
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
                      {displayedAreas.map((row, idx) => {
                        const delta = num(row?.delta);
                        return (
                          <tr key={`${row?.area ?? 'area'}-${idx}`} className="h-10">
                            <td className="pr-2 tabular-nums text-muted">{idx + 1}</td>
                            <td className="px-2 font-medium text-ink truncate max-w-[220px]">
                              {row?.area || 'Unspecified Area'}
                            </td>
                            <td className="px-2 text-right font-semibold tabular-nums text-ink">
                              {num(row?.count)}
                            </td>
                            <td className="pl-2 text-right tabular-nums">
                              {delta > 0 ? (
                                <span className="inline-flex items-center gap-0.5 text-block text-[12px] font-semibold">
                                  <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />+
                                  {delta}
                                </span>
                              ) : delta < 0 ? (
                                <span className="inline-flex items-center gap-0.5 text-allow text-[12px] font-semibold">
                                  <ArrowDownRight className="w-3.5 h-3.5" aria-hidden="true" />
                                  {delta}
                                </span>
                              ) : (
                                <span className="text-[12px] text-muted">0</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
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
          <Card className="lg:col-span-6 flex flex-col gap-4 min-w-0">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-ink" strokeWidth={1.75} aria-hidden="true" />
                <h2 className="text-[14px] font-semibold text-ink">
                  <Tr text="Bottleneck & Predictive SLA Insights" />
                </h2>
              </div>
              {ai?.bottleneck_report?.model ? (
                <StatusChip label={ai.bottleneck_report.model} tone="neutral" />
              ) : null}
            </div>

            {bottleneckInsights.length > 0 ? (
              <div className="divide-y divide-line border-y border-line">
                {bottleneckInsights.map((ins, i) => (
                  <div key={i} className="py-3 text-[12px]">
                    <div className="font-semibold text-ink">
                      {ins?.title || ins?.category || `Insight ${i + 1}`}
                    </div>
                    <p className="text-muted mt-0.5">
                      {ins?.summary || ins?.message || 'Review SLA backlog trends.'}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-[13px] text-muted">
                <Tr text="No department-specific bottleneck insights have been generated yet." />
              </p>
            )}

            <div className="grid grid-cols-3 divide-x divide-line pt-3 border-t border-line text-[12px]">
              <div className="pr-3">
                <div className="text-muted"><Tr text="Risk assessed" /></div>
                <div className="font-semibold tabular-nums text-ink mt-0.5">
                  {num(ai?.risk_assessments_count)}
                </div>
              </div>
              <div className="px-3">
                <div className="text-muted"><Tr text="Open alerts" /></div>
                <div className="font-semibold tabular-nums text-ink mt-0.5">
                  {num(ai?.open_alerts)}
                </div>
              </div>
              <div className="pl-3">
                <div className="text-muted"><Tr text="Avg confidence" /></div>
                <div className="font-semibold tabular-nums text-ink mt-0.5">
                  {typeof ai?.avg_confidence === 'number' && Number.isFinite(ai.avg_confidence)
                    ? `${Math.round(ai.avg_confidence * 100)}%`
                    : '—'}
                </div>
              </div>
            </div>
          </Card>

          <Card className="lg:col-span-6 flex flex-col gap-4 min-w-0">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Authorized Subcategories & SLA Policy" />
              </h2>
              <span className="text-[12px] text-muted tabular-nums">
                {categoriesList.length} <Tr text="rules" />
              </span>
            </div>
            {categoriesList.length === 0 ? (
              <p className="text-[13px] text-muted">
                <Tr text="No categories mapped to this department." />
              </p>
            ) : (
              <div className="overflow-x-auto max-h-[240px] overflow-y-auto">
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
                    {categoriesList.map((cat) => (
                      <tr key={cat.category_id} className="h-9">
                        <td className="px-2 font-medium text-ink">{cat.subcategory}</td>
                        <td className="px-2 text-right tabular-nums text-ink">
                          {cat.sla_days != null ? `${cat.sla_days}d` : '—'}
                        </td>
                        <td className="px-2">
                          <StatusChip label={cat.default_priority || 'MEDIUM'} />
                        </td>
                        <td className="px-2 text-muted">
                          {cat.sensitive ? (
                            <Tr text="Sensitive" />
                          ) : cat.auto_resolution_allowed ? (
                            <Tr text="Standard" />
                          ) : (
                            <Tr text="Review" />
                          )}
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
