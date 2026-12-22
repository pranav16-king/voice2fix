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
import { Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';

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

function formatDelta(current: number, prev: number): string {
  if (prev === 0) {
    return current > 0 ? `+${current} vs prev` : '0 vs prev';
  }
  const pct = Math.round(((current - prev) / prev) * 100);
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

  // Strict non-blue, non-purple categorical palette derived from active theme tokens
  const chartPalette = useMemo(
    () => [colors.accent, colors.allow, colors.ask, colors.block, colors.text, colors.muted],
    [colors],
  );

  const categoryPieData = useMemo(() => {
    const rows = dashboard?.category_breakdown ?? [];
    if (rows.length <= 5) {
      return rows.map((r) => ({
        name: r.subcategory || r.category,
        value: r.count,
        pct: r.pct,
      }));
    }
    const top5 = rows.slice(0, 5);
    const otherCount = rows.slice(5).reduce((sum, r) => sum + r.count, 0);
    const total = rows.reduce((sum, r) => sum + r.count, 0) || 1;
    return [
      ...top5.map((r) => ({ name: r.subcategory || r.category, value: r.count, pct: r.pct })),
      { name: 'Others', value: otherCount, pct: Math.round((otherCount / total) * 1000) / 10 },
    ];
  }, [dashboard?.category_breakdown]);

  const slaRingData = useMemo(() => {
    const k = dashboard?.kpis;
    if (!k) return [];
    const total = k.within_sla + k.at_risk + k.overdue;
    if (total === 0) return [{ name: 'No tickets', value: 1, color: colors.border }];
    return [
      { name: 'Within SLA', value: k.within_sla, color: colors.allow },
      { name: 'At Risk', value: k.at_risk, color: colors.ask },
      { name: 'Overdue', value: k.overdue, color: colors.block },
    ].filter((s) => s.value > 0);
  }, [dashboard?.kpis, colors]);

  if (isLoading && !dashboard) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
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
                <Tr text="Unable to load department overview metrics" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">{errorText}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="h-9 px-3 rounded-[8px] border border-line bg-surface hover:bg-raised text-[13px] font-semibold text-ink cursor-pointer"
          >
            <Tr text="Retry" />
          </button>
        </div>
      </Card>
    );
  }

  const k = dashboard?.kpis;
  const ai = dashboard?.ai_insights;
  const dept = context?.department;
  const slaPolicy = context?.sla_policy;

  return (
    <div className="flex flex-col gap-6">
      {/* Dynamic Department Metadata & Date Range Bar */}
      <Card padding="sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[12px] text-muted">
            {dept ? (
              <>
                <span className="inline-flex items-center gap-1.5 text-ink font-semibold">
                  <Tr text={dept.jurisdiction_type || 'District-wide'} />
                </span>
                <span>
                  <Tr text="Hours" />: <span className="text-ink font-medium">{dept.working_hours || '09:30-18:00'}</span>
                </span>
              </>
            ) : null}
            <span>
              <Tr text="Subcategories" />:{' '}
              <span className="text-ink font-semibold tabular-nums">{context?.categories.length ?? 0}</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <Users className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span className="text-ink font-semibold tabular-nums">{context?.officers.length ?? 0}</span>{' '}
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

          <div className="flex items-center gap-2 flex-wrap">
            <div
              className="inline-flex items-center p-0.5 rounded-[8px] bg-raised border border-line"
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
                    className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold transition-colors cursor-pointer ${
                      active
                        ? 'bg-accent text-on-accent'
                        : 'text-muted hover:text-ink'
                    }`}
                  >
                    {opt}d
                  </button>
                );
              })}
            </div>

            <Link
              to="/dept/account"
              className="h-8 px-3 rounded-[8px] border border-line bg-surface hover:bg-raised inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink transition-colors"
            >
              <Mail className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
              <Tr text="Account & Email" />
            </Link>
          </div>
        </div>
      </Card>

      {/* 6 KPI Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted">
            <Tr text="Total Grievances" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-2">
            {k?.total ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2 tabular-nums">
            {formatDelta(k?.total ?? 0, k?.prev_total ?? 0)}
            {dashboard && dashboard.all_time_tickets > (k?.total ?? 0)
              ? ` · ${dashboard.all_time_tickets} all-time`
              : ''}
          </div>
        </Card>

        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted">
            <Tr text="In Progress" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-2">
            {k?.in_progress ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2">
            <Tr text="Active execution" />
          </div>
        </Card>

        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted">
            <Tr text="Resolved" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-allow mt-2">
            {k?.resolved ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2 tabular-nums">
            {formatDelta(k?.resolved ?? 0, k?.prev_resolved ?? 0)}
          </div>
        </Card>

        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted">
            <Tr text="SLA At Risk" />
          </div>
          <div
            className={`text-[28px] font-semibold leading-none tabular-nums mt-2 ${
              (k?.at_risk ?? 0) > 0 ? 'text-ask' : 'text-ink'
            }`}
          >
            {k?.at_risk ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2">
            <Tr text="Due within 24h" />
          </div>
        </Card>

        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted">
            <Tr text="Overdue" />
          </div>
          <div
            className={`text-[28px] font-semibold leading-none tabular-nums mt-2 ${
              (k?.overdue ?? 0) > 0 ? 'text-block' : 'text-ink'
            }`}
          >
            {k?.overdue ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2">
            <Tr text="Past SLA target" />
          </div>
        </Card>

        <Card className="min-h-[96px] flex flex-col justify-between">
          <div className="text-[12px] font-semibold text-muted inline-flex items-center gap-1">
            <Layers className="w-3.5 h-3.5" strokeWidth={1.75} />
            <Tr text="Grouped Incidents" />
          </div>
          <div className="text-[28px] font-semibold leading-none tabular-nums text-ink mt-2">
            {k?.grouped_incidents ?? 0}
          </div>
          <div className="text-[12px] text-muted mt-2 tabular-nums">
            {k?.grouped_reports ?? 0} <Tr text="linked reports" />
          </div>
        </Card>
      </section>

      {/* Main Charts Row */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">
                <Tr text="Grievance Trend" />
              </h2>
              <p className="text-[12px] text-muted">
                <Tr text="Daily received vs resolved tickets in selected window" />
              </p>
            </div>
            <div className="flex items-center gap-3 text-[12px] text-muted">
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

          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={dashboard?.trend ?? []}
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
                <Tooltip
                  contentStyle={{
                    backgroundColor: colors.surface,
                    borderColor: colors.border,
                    borderRadius: 8,
                    color: colors.text,
                    fontSize: 12,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="received"
                  name="Received"
                  stroke={colors.ask}
                  fill={colors.ask}
                  fillOpacity={0.14}
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="resolved"
                  name="Resolved"
                  stroke={colors.allow}
                  fill={colors.allow}
                  fillOpacity={0.16}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="lg:col-span-5 flex flex-col gap-3">
          <div>
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Category Overview (Top Subcategories)" />
            </h2>
            <p className="text-[12px] text-muted">
              <Tr text="Distribution across authorized department subcategories" />
            </p>
          </div>

          {categoryPieData.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center text-[13px] text-muted">
              <Tr text="No grievances recorded in this date window." />
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <div className="sm:col-span-6 h-[220px]">
                <ResponsiveContainer width="100%" height="100%">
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
                          key={entry.name}
                          fill={chartPalette[idx % chartPalette.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: colors.surface,
                        borderColor: colors.border,
                        borderRadius: 8,
                        color: colors.text,
                        fontSize: 12,
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="sm:col-span-6 flex flex-col gap-2">
                {categoryPieData.map((entry, idx) => (
                  <div key={entry.name} className="flex items-center justify-between gap-2 text-[12px]">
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
        <Card className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="SLA Status" />
            </h2>
            <Clock className="w-4 h-4 text-muted" strokeWidth={1.75} />
          </div>
          <div className="flex items-center gap-4">
            <div className="w-[104px] h-[104px] shrink-0 relative">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={slaRingData}
                    dataKey="value"
                    innerRadius={34}
                    outerRadius={48}
                    stroke="none"
                  >
                    {slaRingData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-[16px] font-semibold tabular-nums text-ink leading-none">
                  {Math.round(k?.sla_on_time_pct ?? 0)}%
                </span>
                <span className="text-[10px] text-muted mt-0.5"><Tr text="On time" /></span>
              </div>
            </div>
            <div className="flex flex-col gap-2 text-[12px] flex-1">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-allow font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <Tr text="Within SLA" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{k?.within_sla ?? 0}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-ask font-medium">
                  <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <Tr text="At Risk" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{k?.at_risk ?? 0}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-block font-medium">
                  <Clock className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <Tr text="Overdue" />
                </span>
                <span className="font-semibold tabular-nums text-ink">{k?.overdue ?? 0}</span>
              </div>
            </div>
          </div>
        </Card>

        <Card className="flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Sensitive & High Priority" />
            </h2>
            <ShieldAlert className="w-4 h-4 text-block" strokeWidth={1.75} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-[8px] bg-block-bg/60 border border-block/20 p-3">
              <div className="text-[22px] font-semibold tabular-nums text-block leading-none">
                {k?.sensitive ?? 0}
              </div>
              <div className="text-[11px] font-medium text-ink mt-1.5">
                <Tr text="Sensitive Cases" />
              </div>
            </div>
            <div className="rounded-[8px] bg-ask-bg/60 border border-ask/20 p-3">
              <div className="text-[22px] font-semibold tabular-nums text-ask leading-none">
                {k?.high_priority ?? 0}
              </div>
              <div className="text-[11px] font-medium text-ink mt-1.5">
                <Tr text="High / Critical" />
              </div>
            </div>
          </div>
          <div className="flex items-center justify-between text-[12px] text-muted pt-1 border-t border-line">
            <span>
              <Tr text="Identity protected" />:{' '}
              <strong className="text-ink tabular-nums">{dashboard?.sensitive_summary.identity_protected ?? 0}</strong>
            </span>
            <span>
              <Tr text="Disputed" />:{' '}
              <strong className="text-ink tabular-nums">{k?.disputed ?? 0}</strong>
            </span>
          </div>
        </Card>

        <Card className="flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Active Field Work" />
            </h2>
            <Wrench className="w-4 h-4 text-muted" strokeWidth={1.75} />
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-[8px] bg-raised border border-line p-2.5">
              <div className="text-[20px] font-semibold tabular-nums text-ask leading-none">
                {k?.workorders_pending ?? 0}
              </div>
              <div className="text-[11px] text-muted mt-1"><Tr text="Pending" /></div>
            </div>
            <div className="rounded-[8px] bg-raised border border-line p-2.5">
              <div className="text-[20px] font-semibold tabular-nums text-ink leading-none">
                {k?.workorders_ongoing ?? 0}
              </div>
              <div className="text-[11px] text-muted mt-1"><Tr text="Ongoing" /></div>
            </div>
            <div className="rounded-[8px] bg-allow-bg/60 border border-allow/20 p-2.5">
              <div className="text-[20px] font-semibold tabular-nums text-allow leading-none">
                {k?.workorders_completed ?? 0}
              </div>
              <div className="text-[11px] text-ink mt-1"><Tr text="Done" /></div>
            </div>
          </div>
          <Link
            to="/dept/geo"
            className="inline-flex items-center justify-between text-[12px] font-semibold text-ink hover:opacity-80 pt-1 border-t border-line"
          >
            <Tr text="Open Geo Intelligence & Operations" />
            <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} />
          </Link>
        </Card>
      </section>

      {/* Compact 6-Agent AI Summary Strip */}
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-line">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-ink" strokeWidth={1.75} />
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="6-Agent AI Intelligence Summary" />
            </h2>
            <StatusChip label="AI-assisted · review required" tone="neutral" />
          </div>
          <Link
            to="/dept/analytics"
            className="text-[12px] font-semibold text-ink inline-flex items-center gap-1 hover:opacity-80"
          >
            <Tr text="View analytics & reports" />
            <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} />
          </Link>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 pt-3">
          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="1. Intake" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.intake_classified ?? 0}
            </div>
            <div className="text-[11px] text-muted mt-0.5"><Tr text="classified" /></div>
          </div>

          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="2. RAG Precedents" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.rag_precedents_tickets ?? 0}
            </div>
            <div className="text-[11px] text-muted mt-0.5"><Tr text="cases linked" /></div>
          </div>

          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="3. Policy Gate" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.avg_confidence != null ? `${Math.round(ai.avg_confidence * 100)}%` : '—'}
            </div>
            <div className="text-[11px] text-muted mt-0.5"><Tr text="avg confidence" /></div>
          </div>

          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="4. Dedup" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.dedup_grouped_incidents ?? 0}
            </div>
            <div className="text-[11px] text-muted mt-0.5">
              {ai?.dedup_linked_reports ?? 0} <Tr text="merged" />
            </div>
          </div>

          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="5. SLA Risk" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.risk_assessments_count ?? 0}
            </div>
            <div className="text-[11px] text-muted mt-0.5">
              {ai?.open_alerts ?? 0} <Tr text="open alerts" />
            </div>
          </div>

          <div className="rounded-[8px] bg-raised border border-line p-2.5">
            <div className="text-[11px] font-semibold text-muted"><Tr text="6. Action Tools" /></div>
            <div className="text-[18px] font-semibold tabular-nums text-ink mt-1">
              {ai?.tool_calls_count ?? 0}
            </div>
            <div className="text-[11px] text-muted mt-0.5">
              {ai?.pending_approvals ?? 0} <Tr text="pending approval" />
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
};
