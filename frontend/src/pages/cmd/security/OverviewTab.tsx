import React from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowRight,
  Eye,
  Lock,
  ScanSearch,
  ShieldAlert,
  ShieldBan,
  ShieldCheck,
  ShieldOff,
} from 'lucide-react';
import type { SecurityAnalysisResult, SecurityOverview } from '../../../api/security';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  SkeletonCard,
  StatusChip,
} from '../../../components/ui/Primitives';
import {
  formatSecurityToken,
  formatSourceLabel,
  processingStatusTone,
  severityTone,
} from './shared';

interface OverviewTabProps {
  overviewQuery: UseQueryResult<SecurityOverview, unknown>;
  onViewEvent: (event: SecurityAnalysisResult) => void;
  onJumpToEvents: () => void;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({
  overviewQuery,
  onViewEvent,
  onJumpToEvents,
}) => {
  const trTotal = useTr('Total');
  const trInjections = useTr('Injections');
  const trBlocked = useTr('Blocked');

  if (overviewQuery.isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <SkeletonCard key={idx} lines={1} />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <SkeletonCard lines={6} className="lg:col-span-7" />
          <SkeletonCard lines={6} className="lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (overviewQuery.error || !overviewQuery.data) {
    return (
      <ErrorBanner
        message={getApiErrorMessage(overviewQuery.error, 'Unable to load AI security overview')}
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data;

  const kpis = [
    {
      label: 'Total inputs scanned',
      value: data.total_inputs_scanned,
      icon: ScanSearch,
      valueClass: 'text-ink',
    },
    {
      label: 'Prompt injections detected',
      value: data.prompt_injections_detected,
      icon: ShieldAlert,
      valueClass: data.prompt_injections_detected > 0 ? 'text-ask' : 'text-ink',
    },
    {
      label: 'Unauthorized actions blocked',
      value: data.unauthorized_actions_blocked,
      icon: ShieldBan,
      valueClass: data.unauthorized_actions_blocked > 0 ? 'text-block' : 'text-ink',
    },
    {
      label: 'Genuine grievances preserved',
      value: data.genuine_grievances_preserved,
      icon: ShieldCheck,
      valueClass: 'text-allow',
    },
    {
      label: 'Identity protection events',
      value: data.identity_protection_events,
      icon: Lock,
      valueClass: 'text-ink',
    },
    {
      label: 'Unauthorized permission changes',
      value: data.unauthorized_permission_changes,
      icon: ShieldOff,
      valueClass: data.unauthorized_permission_changes > 0 ? 'text-block' : 'text-allow',
    },
  ];

  const chartData = data.attack_distribution.map((row) => ({
    name: formatSourceLabel(row.source),
    total: row.total,
    injections: row.injections,
    blocked: row.blocked,
  }));

  const sortedAttackTypes = [...data.attack_type_counts].sort((a, b) => b.count - a.count);
  const maxAttackCount = sortedAttackTypes.reduce((m, item) => Math.max(m, item.count), 0);

  return (
    <div className="flex flex-col gap-4">
      {/* 6 KPI Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="flex flex-col justify-between gap-2">
              <div className="flex items-start justify-between gap-2">
                <span className="text-[12px] font-medium text-muted leading-4">
                  <Tr text={kpi.label} />
                </span>
                <Icon className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
              </div>
              <div className={`text-[28px] font-semibold leading-8 tabular-nums tracking-tight ${kpi.valueClass}`}>
                {kpi.value.toLocaleString('en-IN')}
              </div>
            </Card>
          );
        })}
      </div>

      {/* Policy & sandbox separation bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-surface text-[12px] text-muted">
        <span>
          <Tr text="Production metrics exclude isolated sandbox runs." />
        </span>
        <span className="font-mono-code tabular-nums">
          <Tr text="Sandbox tests executed:" /> <strong className="text-ink">{data.sandbox_tests_count}</strong>
          {' · '}
          <Tr text="Active policy:" /> <strong className="text-ink">{data.active_policy_version || '—'}</strong>
        </span>
      </div>

      {/* Charts & Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-7 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Attack distribution by input source" />
            </h2>
            <span className="text-[12px] text-muted">
              <Tr text="Mobile · WhatsApp · RAG" />
            </span>
          </div>

          {chartData.length === 0 ? (
            <div className="h-[240px] flex items-center justify-center rounded-[8px] border border-line bg-raised text-[13px] text-muted">
              <Tr text="No input source distribution recorded yet." />
            </div>
          ) : (
            <div className="h-[260px] w-full" aria-label="Attack distribution bar chart">
              <ResponsiveContainer width="100%" height="100%" minWidth={1}>
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid vertical={false} stroke="rgb(var(--border))" />
                  <XAxis
                    dataKey="name"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: 'rgb(var(--muted))', fontSize: 12 }}
                  />
                  <YAxis
                    allowDecimals={false}
                    width={36}
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: 'rgb(var(--muted))', fontSize: 12 }}
                    domain={[0, (max: number) => Math.max(1, max)]}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'rgb(var(--surface))',
                      border: '1px solid rgb(var(--border))',
                      borderRadius: 8,
                      color: 'rgb(var(--text))',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar
                    dataKey="total"
                    name={trTotal}
                    fill="rgb(var(--muted))"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="injections"
                    name={trInjections}
                    fill="rgb(var(--ask))"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="blocked"
                    name={trBlocked}
                    fill="rgb(var(--block))"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="lg:col-span-5 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Attack type breakdown" />
            </h2>
            <span className="font-mono-code text-[12px] text-muted tabular-nums">
              {sortedAttackTypes.length} <Tr text="types" />
            </span>
          </div>

          {sortedAttackTypes.length === 0 ? (
            <div className="flex-1 min-h-[180px] flex items-center justify-center rounded-[8px] border border-line bg-raised text-[13px] text-muted px-4 text-center">
              <Tr text="No attack types detected yet." />
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {sortedAttackTypes.map((item) => {
                const widthPct = maxAttackCount > 0 ? Math.max(4, Math.round((item.count / maxAttackCount) * 100)) : 0;
                return (
                  <div key={item.attack_type} className="flex flex-col gap-1">
                    <div className="flex items-center justify-between gap-2 text-[13px]">
                      <span className="text-ink font-medium truncate">
                        {formatSecurityToken(item.attack_type)}
                      </span>
                      <span className="font-mono-code font-semibold text-ink tabular-nums">
                        {item.count}
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-raised overflow-hidden">
                      <div
                        className="h-full rounded-full bg-ask"
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>

      {/* Recent Security Events */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3 hairline-b flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[15px] font-semibold text-ink">
            <Tr text="Recent security events" />
          </h2>
          <Button
            variant="ghost"
            size="sm"
            onClick={onJumpToEvents}
            icon={<ArrowRight className="w-4 h-4" strokeWidth={1.75} />}
          >
            <Tr text="View all events" />
          </Button>
        </div>

        {data.recent_events.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<ShieldCheck className="w-6 h-6" strokeWidth={1.75} />}
              title="No production security events recorded yet"
              description="Live citizen inputs and RAG retrievals scanned by the defense pipeline will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 whitespace-nowrap"><Tr text="Event ID" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Timestamp" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Source" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Attack Types" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Severity" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Status" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Action" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recent_events.map((ev) => (
                  <tr
                    key={ev.event_id}
                    onClick={() => onViewEvent(ev)}
                    className="cursor-pointer transition-colors hover:bg-raised"
                  >
                    <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                      {ev.event_id}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstShort(ev.created_at)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip label={formatSourceLabel(ev.input_source)} tone="neutral" />
                    </td>
                    <td className="px-3 py-2.5 text-ink">
                      {ev.attack_types.length > 0
                        ? ev.attack_types.map(formatSecurityToken).join(', ')
                        : '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip label={ev.severity} tone={severityTone(ev.severity)} />
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatSecurityToken(ev.processing_status)}
                        tone={processingStatusTone(ev.processing_status)}
                      />
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          onViewEvent(ev);
                        }}
                        icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} />}
                      >
                        <Tr text="Details" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
