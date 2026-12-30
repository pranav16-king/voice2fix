import React, { useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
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
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  Layers,
  Mail,
  ShieldAlert,
  Users,
  Wrench,
} from 'lucide-react';
import type {
  DepartmentContextResponse,
  DepartmentDashboardResponse,
} from '../../api/departmentPortal';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { Button, Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';

interface Props {
  context?: DepartmentContextResponse;
  dashboard?: DepartmentDashboardResponse;
  isLoading: boolean;
  isError: boolean;
  errorText?: string;
  days: number;
  onChangeDays: (days: number) => void;
  onRetry: () => void;
}

const DAY_OPTIONS = [7, 14, 30, 90] as const;

function num(val: number | null | undefined): number {
  return typeof val === 'number' && Number.isFinite(val) ? val : 0;
}

function formatDelta(current: number, prev: number): string {
  const c = num(current);
  const p = num(prev);
  if (p === 0) {
    return c > 0 ? `+${c} vs prev` : '0 vs prev';
  }
  const pct = Math.round(((c - p) / p) * 100);
  return `${pct >= 0 ? '+' : ''}${pct}% vs prev`;
}

export const DepartmentOverviewSection: React.FC<Props> = ({
  context,
  dashboard,
  isLoading,
  isError,
  errorText,
  days,
  onChangeDays,
  onRetry,
}) => {
  const colors = useThemeColors();

  // Categorical palette resolved strictly from active theme tokens
  const chartPalette = useMemo(
    () => [colors.accent, colors.allow, colors.ask, colors.block, colors.text, colors.muted],
    [colors],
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

  const trendData = useMemo(
    () => (Array.isArray(dashboard?.trend) ? dashboard.trend : []),
    [dashboard?.trend],
  );

  const categoryPieData = useMemo(() => {
    const rows = Array.isArray(dashboard?.category_breakdown)
      ? dashboard.category_breakdown
      : [];
    if (rows.length === 0) return [];
    const safeRows = rows.map((r) => ({
      name: r?.subcategory || r?.category || 'Uncategorized',
      value: num(r?.count),
      pct: num(r?.pct),
    }));
    if (safeRows.length <= 5) {
      return safeRows;
    }
    const top5 = safeRows.slice(0, 5);
    const otherCount = safeRows.slice(5).reduce((sum, r) => sum + r.value, 0);
    const total = safeRows.reduce((sum, r) => sum + r.value, 0) || 1;
    return [
      ...top5,
      {
        name: 'Others',
        value: otherCount,
        pct: Math.round((otherCount / total) * 1000) / 10,
      },
    ];
  }, [dashboard?.category_breakdown]);

  const k = dashboard?.kpis;
  const withinSla = num(k?.within_sla);
  const atRisk = num(k?.at_risk);
  const overdue = num(k?.overdue);
  const slaTotal = withinSla + atRisk + overdue;

  const slaRingData = useMemo(() => {
    if (!k || slaTotal === 0) {
      return [{ name: 'No tickets', value: 1, color: colors.border }];
    }
    return [
      { name: 'Within SLA', value: withinSla, color: colors.allow },
      { name: 'At Risk', value: atRisk, color: colors.ask },
      { name: 'Overdue', value: overdue, color: colors.block },
    ].filter((s) => s.value > 0);
  }, [k, slaTotal, withinSla, atRisk, overdue, colors]);

  if (isLoading && !dashboard) {
    return (
      <div className="flex flex-col gap-6">
        <SkeletonCard lines={1} />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <SkeletonCard lines={5} className="lg:col-span-7" />
          <SkeletonCard lines={5} className="lg:col-span-5" />
        </div>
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
                <Tr text="Unable to load department overview metrics" />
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
  const dept = context?.department;
  const slaPolicy = context?.sla_policy;
  const categoriesCount = Array.isArray(context?.categories) ? context.categories.length : 0;
  const officersCount = Array.isArray(context?.officers) ? context.officers.length : 0;
  const totalCount = num(k?.total);
  const allTimeTickets =
    typeof dashboard?.all_time_tickets === 'number' && Number.isFinite(dashboard.all_time_tickets)
      ? dashboard.all_time_tickets
      : null;

  return (
    <div className="flex flex-col gap-6">
      {/* Slim Metadata & Underline Date Range Strip */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-3 border-b border-line pb-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12px] text-muted pb-1">
          {dept?.jurisdiction_type ? (
            <span className="text-ink font-semibold">
              <Tr text={dept.jurisdiction_type} />
            </span>
          ) : null}
          {dept?.working_hours ? (
            <span>
              <Tr text="Hours" />:{' '}
              <span className="text-ink font-medium">{dept.working_hours}</span>
            </span>
          ) : null}
          <span>
            <Tr text="Subcategories" />:{' '}
            <span className="text-ink font-semibold tabular-nums">{categoriesCount}</span>
          </span>
          <span className="inline-flex items-center gap-1">
            <Users className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span className="text-ink font-semibold tabular-nums">{officersCount}</span>{' '}
            <Tr text="officers" />
          </span>
          {slaPolicy?.min_days != null && slaPolicy?.max_days != null ? (
            <span>
              <Tr text="SLA policy" />:{' '}
              <span className="text-ink font-semibold tabular-nums">
                {slaPolicy.min_days === slaPolicy.max_days
                  ? `${slaPolicy.min_days}d`
                  : `${slaPolicy.min_days}–${slaPolicy.max_days}d`}
              </span>
            </span>
          ) : null}
        </div>

        <div className="flex items-center gap-4 flex-wrap">
          <div
            className="inline-flex items-center gap-4"
            role="group"
            aria-label="Date range"
          >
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

          <Link
            to="/dept/account"
            className="h-8 px-3 rounded-[8px] border border-line bg-surface hover:bg-raised inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink transition-colors whitespace-nowrap"
          >
            <Mail className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
            <Tr text="Account & Email" />
          </Link>
        </div>
      </div>

      {/* Flat Hairline-Divided KPI Strip */}
      <section
        aria-label="Key department metrics"
        className="rounded-[12px] border border-line bg-line overflow-hidden grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-px"
      >
        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted">
            <Tr text="Total Grievances" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-3">
            {totalCount}
          </div>
          <div className="text-[11px] text-muted mt-2 tabular-nums">
            {formatDelta(totalCount, num(k?.prev_total))}
            {allTimeTickets != null && allTimeTickets > totalCount
              ? ` · ${allTimeTickets} all-time`
              : ''}
          </div>
        </div>

        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted">
            <Tr text="In Progress" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-3">
            {num(k?.in_progress)}
          </div>
          <div className="text-[11px] text-muted mt-2">
            <Tr text="Active execution" />
          </div>
        </div>

        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted">
            <Tr text="Resolved" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-allow mt-3">
            {num(k?.resolved)}
          </div>
          <div className="text-[11px] text-muted mt-2 tabular-nums">
            {formatDelta(num(k?.resolved), num(k?.prev_resolved))}
          </div>
        </div>

        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted">
            <Tr text="SLA At Risk" />
          </div>
          <div
            className={`text-[28px] font-semibold leading-none tabular-nums mt-3 ${
              atRisk > 0 ? 'text-ask' : 'text-ink'
            }`}
          >
            {atRisk}
          </div>
          <div className="text-[11px] text-muted mt-2">
            <Tr text="Due within 24h" />
          </div>
        </div>

        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted">
            <Tr text="Overdue" />
          </div>
          <div
            className={`text-[28px] font-semibold leading-none tabular-nums mt-3 ${
              overdue > 0 ? 'text-block' : 'text-ink'
            }`}
          >
            {overdue}
          </div>
          <div className="text-[11px] text-muted mt-2">
            <Tr text="Past SLA target" />
          </div>
        </div>

        <div className="bg-surface p-4 flex flex-col justify-between min-h-[104px]">
          <div className="text-[12px] font-medium text-muted inline-flex items-center gap-1">
            <Layers className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
            <Tr text="Grouped Incidents" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-3">
            {num(k?.grouped_incidents)}
          </div>
          <div className="text-[11px] text-muted mt-2 tabular-nums">
            {num(k?.grouped_reports)} <Tr text="linked reports" />
          </div>
        </div>
      </section>

      {/* Main Charts Row */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7 flex flex-col gap-4 min-w-0">
          <div className="flex items-start justify-between gap-3 flex-wrap">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">
                <Tr text="Grievance Trend" />
              </h2>
              <p className="text-[12px] text-muted mt-0.5">
                {days > 30 ? (
                  <Tr text="Daily received vs resolved (last 30 days)" />
                ) : (
                  <Tr text="Daily received vs resolved tickets in selected window" />
                )}
              </p>
            </div>
            <div className="flex items-center gap-4 text-[12px] text-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors.ask }} />
                <Tr text="Received" />
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors.allow }} />
                <Tr text="Resolved" />
              </span>
            </div>
          </div>

          {trendData.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
              <Tr text="No trend data recorded for this date window." />
            </div>
          ) : (
            <div className="h-[240px] w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <AreaChart
                  data={trendData}
                  margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
                >
                  <CartesianGrid stroke={colors.border} strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: colors.muted, fontSize: 11 }}
                    axisLine={{ stroke: colors.border }}
                    tickLine={false}
                    minTickGap={16}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: colors.muted, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Area
                    type="monotone"
                    dataKey="received"
                    name="Received"
                    stroke={colors.ask}
                    fill={colors.ask}
                    fillOpacity={0.12}
                    strokeWidth={2}
                  />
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

        <Card className="lg:col-span-5 flex flex-col gap-4 min-w-0">
          <div>
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Category Overview (Top Subcategories)" />
            </h2>
            <p className="text-[12px] text-muted mt-0.5">
              <Tr text="Distribution across authorized department subcategories" />
            </p>
          </div>

          {categoryPieData.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center text-[13px] text-muted border border-dashed border-line rounded-[8px]">
              <Tr text="No grievances recorded in this date window." />
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <div className="sm:col-span-6 h-[220px] min-w-0">
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <PieChart>
                    <Pie
                      data={categoryPieData}
                      dataKey="value"
                      nameKey="name"
                      innerRadius={56}
                      outerRadius={84}
                      paddingAngle={2}
                    >
                      {categoryPieData.map((entry, idx) => (
                        <Cell
                          key={`${entry.name}-${idx}`}
                          fill={chartPalette[idx % chartPalette.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={tooltipStyle} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="sm:col-span-6 flex flex-col divide-y divide-line">
                {categoryPieData.map((entry, idx) => (
                  <div
                    key={`${entry.name}-${idx}`}
                    className="flex items-center justify-between gap-2 py-2 text-[12px]"
                  >
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: chartPalette[idx % chartPalette.length] }}
                      />
                      <span className="truncate text-ink">{entry.name}</span>
                    </span>
                    <span className="font-mono-code font-semibold tabular-nums text-muted shrink-0">
                      {entry.pct}% ({entry.value})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </section>

      {/* Operational Health Row */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="flex flex-col gap-4 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="SLA Status" />
            </h2>
            <Clock className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          </div>
          <div className="flex items-center gap-4">
            <div className="w-[104px] h-[104px] shrink-0 relative min-w-0">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <PieChart>
                  <Pie
                    data={slaRingData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={34}
                    outerRadius={48}
                    stroke="none"
                  >
                    {slaRingData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  {slaTotal > 0 ? <Tooltip contentStyle={tooltipStyle} /> : null}
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-[16px] font-semibold tabular-nums text-ink leading-none">
                  {slaTotal > 0 ? `${Math.round(num(k?.sla_on_time_pct))}%` : '—'}
                </span>
                <span className="text-[10px] text-muted mt-0.5"><Tr text="On time" /></span>
              </div>
            </div>
            <div className="flex flex-col divide-y divide-line text-[12px] flex-1">
              <div className="flex items-center justify-between py-1.5">
                <span className="inline-flex items-center gap-1.5 text-allow font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Within SLA" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{withinSla}</span>
              </div>
              <div className="flex items-center justify-between py-1.5">
                <span className="inline-flex items-center gap-1.5 text-ask font-medium">
                  <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="At Risk" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{atRisk}</span>
              </div>
              <div className="flex items-center justify-between py-1.5">
                <span className="inline-flex items-center gap-1.5 text-block font-medium">
                  <Clock className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <Tr text="Overdue" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{overdue}</span>
              </div>
            </div>
          </div>
        </Card>

        <Card className="flex flex-col justify-between gap-4 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Sensitive & High Priority" />
            </h2>
            <ShieldAlert className="w-4 h-4 text-block" strokeWidth={1.75} aria-hidden="true" />
          </div>
          <div className="grid grid-cols-2 divide-x divide-line rounded-[8px] border border-line bg-surface">
            <div className="p-3">
              <div className="text-[24px] font-semibold tabular-nums text-block leading-none">
                {num(k?.sensitive)}
              </div>
              <div className="text-[11px] font-medium text-muted mt-1.5">
                <Tr text="Sensitive Cases" />
              </div>
            </div>
            <div className="p-3">
              <div className="text-[24px] font-semibold tabular-nums text-ask leading-none">
                {num(k?.high_priority)}
              </div>
              <div className="text-[11px] font-medium text-muted mt-1.5">
                <Tr text="High / Critical" />
              </div>
            </div>
          </div>
          <div className="flex items-center justify-between text-[12px] text-muted pt-3 border-t border-line">
            <span>
              <Tr text="Identity protected" />:{' '}
              <strong className="text-ink tabular-nums">
                {num(dashboard?.sensitive_summary?.identity_protected)}
              </strong>
            </span>
            <span>
              <Tr text="Disputed" />:{' '}
              <strong className="text-ink tabular-nums">{num(k?.disputed)}</strong>
            </span>
          </div>
        </Card>

        <Card className="flex flex-col justify-between gap-4 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Active Field Work" />
            </h2>
            <Wrench className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          </div>
          <div className="grid grid-cols-3 divide-x divide-line rounded-[8px] border border-line bg-surface text-center">
            <div className="p-3">
              <div className="text-[22px] font-semibold tabular-nums text-ask leading-none">
                {num(k?.workorders_pending)}
              </div>
              <div className="text-[11px] text-muted mt-1.5"><Tr text="Pending" /></div>
            </div>
            <div className="p-3">
              <div className="text-[22px] font-semibold tabular-nums text-ink leading-none">
                {num(k?.workorders_ongoing)}
              </div>
              <div className="text-[11px] text-muted mt-1.5"><Tr text="Ongoing" /></div>
            </div>
            <div className="p-3">
              <div className="text-[22px] font-semibold tabular-nums text-allow leading-none">
                {num(k?.workorders_completed)}
              </div>
              <div className="text-[11px] text-muted mt-1.5"><Tr text="Done" /></div>
            </div>
          </div>
          <Link
            to="/dept/geo"
            className="inline-flex items-center justify-between text-[12px] font-semibold text-ink hover:opacity-80 pt-3 border-t border-line"
          >
            <Tr text="Open Geo Intelligence & Operations" />
            <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
          </Link>
        </Card>
      </section>

      {/* Flat Hairline-Divided 6-Agent AI Intelligence Summary */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 py-3 border-b border-line">
          <div className="flex flex-wrap items-center gap-2">
            <Bot className="w-4 h-4 text-ink shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="6-Agent AI Intelligence Summary" />
            </h2>
            <StatusChip label="AI-assisted · review required" tone="neutral" />
          </div>
          <Link
            to="/dept/analytics"
            className="text-[12px] font-semibold text-ink inline-flex items-center gap-1 hover:opacity-80 whitespace-nowrap"
          >
            <Tr text="View analytics & reports" />
            <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
          </Link>
        </div>

        <div className="bg-line grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-px">
          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="1. Intake" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {num(ai?.intake_classified)}
            </div>
            <div className="text-[11px] text-muted mt-1"><Tr text="classified" /></div>
          </div>

          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="2. RAG Precedents" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {num(ai?.rag_precedents_tickets)}
            </div>
            <div className="text-[11px] text-muted mt-1"><Tr text="cases linked" /></div>
          </div>

          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="3. Policy Gate" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {typeof ai?.avg_confidence === 'number' && Number.isFinite(ai.avg_confidence)
                ? `${Math.round(ai.avg_confidence * 100)}%`
                : '—'}
            </div>
            <div className="text-[11px] text-muted mt-1"><Tr text="avg confidence" /></div>
          </div>

          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="4. Dedup" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {num(ai?.dedup_grouped_incidents)}
            </div>
            <div className="text-[11px] text-muted mt-1 tabular-nums">
              {num(ai?.dedup_linked_reports)} <Tr text="merged" />
            </div>
          </div>

          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="5. SLA Risk" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {num(ai?.risk_assessments_count)}
            </div>
            <div className="text-[11px] text-muted mt-1 tabular-nums">
              {num(ai?.open_alerts)} <Tr text="open alerts" />
            </div>
          </div>

          <div className="bg-surface p-3.5">
            <div className="text-[11px] font-medium text-muted"><Tr text="6. Action Tools" /></div>
            <div className="text-[20px] font-semibold tabular-nums text-ink mt-1.5 leading-none">
              {num(ai?.tool_calls_count)}
            </div>
            <div className="text-[11px] text-muted mt-1 tabular-nums">
              {num(ai?.pending_approvals)} <Tr text="pending approval" />
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
};
