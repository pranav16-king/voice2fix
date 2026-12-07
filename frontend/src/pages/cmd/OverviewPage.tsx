import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  ArrowRight,
  Bot,
  Database,
  FileText,
  Inbox,
  MapPin,
  Radio,
  RefreshCw,
  Send,
  SlidersHorizontal,
} from 'lucide-react';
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
import { toast } from 'sonner';
import {
  SUBAGENT_CATALOG,
  fetchAlerts,
  fetchAuditLogs,
  fetchBackendHealth,
  fetchIncidents,
  fetchPredictiveRisk,
  fetchReviewQueue,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import { ActorBadge, Button, Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';
import type { ActorType } from '../../api/types';

interface LiveFeedEvent {
  id: string;
  eventType: string;
  ticketId?: string;
  summary: string;
  actor: ActorType;
  timestamp: string;
}

const QUICK_LINKS = [
  { to: '/cmd/queue', label: 'Review Queue', desc: 'Triage human review and low-confidence cases', Icon: Inbox },
  { to: '/cmd/duplicates', label: 'Duplicate Groups & Map', desc: 'Incident clusters and Nanded GIS hotspots', Icon: MapPin },
  { to: '/cmd/sla', label: 'Predictive SLA', desc: 'Breach forecasts, alerts, and bottlenecks', Icon: Activity },
  { to: '/cmd/actions', label: 'Actions & Outbox', desc: 'Tool gateway, approvals, and webhooks', Icon: Send },
  { to: '/cmd/assets', label: 'Departments & Assets', desc: 'Add departments, master rules, and history', Icon: Database },
  { to: '/cmd/audit', label: 'Audit & Traces', desc: 'Immutable actor log and Langfuse spans', Icon: FileText },
  { to: '/cmd/policy', label: 'Policy Config', desc: 'Thresholds, kill switch, and rule simulator', Icon: SlidersHorizontal },
] as const;

export const OverviewPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { sseState, user } = useAuthStore();
  const [liveEvents, setLiveEvents] = useState<LiveFeedEvent[]>([]);

  const trTitle = useTr('Overview');
  const trSub = useTr('Civic grievance triage, SLA compliance, and live operational telemetry');
  const trRefresh = useTr('Refresh');
  const trKpiReview = useTr('Pending Human Review');
  const trKpiSla = useTr('SLA At-Risk / Breached');
  const trKpiDup = useTr('Active Duplicate Clusters');
  const trKpiDisp = useTr('Disputed / Reopened');
  const trChartTitle = useTr('SLA Compliance by Department');
  const trFeedTitle = useTr('Live Activity Feed');
  const trQuickTitle = useTr('Quick Navigation');
  const trOnTrack = useTr('On-track');
  const trAtRisk = useTr('At-risk / Disputed');
  const trNoChartData = useTr('No active department tickets available to chart');
  const trNoEvents = useTr('Listening for live SSE events and audit telemetry');
  const trLive = useTr('Live');
  const trConnecting = useTr('Connecting');
  const trOffline = useTr('Offline');
  const trFleetTitle = useTr('6-Agent Intelligence Fleet & Runtime Health');

  const isPrivileged = user?.role === 'sensitive_cell' || user?.role === 'admin';

  const queueQuery = useQuery({
    queryKey: ['cmd', 'review-queue'],
    queryFn: () => fetchReviewQueue(),
    staleTime: 20_000,
    retry: 1,
  });

  const alertsQuery = useQuery({
    queryKey: ['cmd', 'alerts'],
    queryFn: () => fetchAlerts(),
    staleTime: 20_000,
    retry: 1,
  });

  const incidentsQuery = useQuery({
    queryKey: ['cmd', 'incidents'],
    queryFn: () => fetchIncidents(),
    staleTime: 25_000,
    retry: 1,
  });

  const riskQuery = useQuery({
    queryKey: ['cmd', 'predictive-risk'],
    queryFn: () => fetchPredictiveRisk(),
    staleTime: 25_000,
    retry: 1,
  });

  const auditQuery = useQuery({
    queryKey: ['cmd', 'audit', 'recent'],
    queryFn: () => fetchAuditLogs({ limit: 12 }),
    staleTime: 20_000,
    retry: 1,
  });

  const healthQuery = useQuery({
    queryKey: ['cmd', 'backend-health'],
    queryFn: () => fetchBackendHealth(),
    staleTime: 30_000,
    retry: 0,
  });

  // Subscribe to SSE stream events for live feed + Sonner alert toasts
  useEffect(() => {
    const onSse = (evt: Event) => {
      const detail = (evt as CustomEvent).detail as Record<string, unknown> | string | undefined;
      if (!detail) return;
      const obj = typeof detail === 'object' && detail !== null ? detail : { message: String(detail) };
      const eventType = String(obj.event_type ?? obj.type ?? obj.action ?? 'grievance.event');
      const ticketId = obj.ticket_id ? String(obj.ticket_id) : undefined;
      const summary = String(
        obj.message ?? obj.summary ?? obj.reasoning ?? `${eventType}${ticketId ? ` · ${ticketId}` : ''}`,
      );
      const actorRaw = String(obj.actor ?? 'SYSTEM').toUpperCase();
      const actor: ActorType =
        actorRaw === 'AI_SYSTEM' || actorRaw === 'HUMAN' || actorRaw === 'CITIZEN' || actorRaw === 'DEPARTMENT'
          ? actorRaw
          : 'SYSTEM';

      const nextEvent: LiveFeedEvent = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        eventType,
        ticketId,
        summary,
        actor,
        timestamp: String(obj.timestamp ?? new Date().toISOString()),
      };

      setLiveEvents((prev) => [nextEvent, ...prev].slice(0, 20));

      const lowerType = eventType.toLowerCase();
      if (lowerType.includes('escalat') || lowerType.includes('breach') || lowerType.includes('disput')) {
        toast.warning(summary);
      } else if (lowerType.includes('created') || lowerType.includes('ticket') || lowerType.includes('grievance')) {
        toast.info(summary);
      }

      void queryClient.invalidateQueries({ queryKey: ['cmd'] });
    };

    window.addEventListener('v2f:sse', onSse);
    return () => window.removeEventListener('v2f:sse', onSse);
  }, [queryClient]);

  const queueItems = queueQuery.data ?? [];
  const alerts = alertsQuery.data ?? [];
  const incidents = incidentsQuery.data ?? [];
  const risks = riskQuery.data?.risks ?? [];

  const metrics = useMemo(() => {
    const pendingReview = queueItems.filter(
      (q) => q.decision.includes('HUMAN_REVIEW') || q.status === 'IN_REVIEW' || q.status === 'OPEN',
    ).length;
    const restrictedCount = queueItems.filter((q) => q.restricted).length;
    const openAlerts = alerts.filter((a) => a.state === 'OPEN' || a.state === 'ESCALATED').length;
    const highRiskCount = risks.filter((r) => r.band === 'HIGH' || r.band === 'CRITICAL').length;
    const disputedCount = queueItems.filter(
      (q) => q.was_disputed || q.status === 'DISPUTED' || q.status === 'REOPENED',
    ).length;
    const multiClusters = incidents.filter((i) => i.member_count > 1);
    const linkedCitizens = incidents.reduce((sum, i) => sum + (i.member_count || 1), 0);

    return {
      totalQueue: queueItems.length,
      pendingReview,
      restrictedCount,
      slaAtRisk: Math.max(highRiskCount, openAlerts),
      openAlerts,
      clusterCount: multiClusters.length > 0 ? multiClusters.length : incidents.length,
      linkedCitizens,
      disputedCount,
    };
  }, [queueItems, alerts, incidents, risks]);

  // Single primary Recharts chart: SLA Compliance & Volume by Department
  const departmentChartData = useMemo(() => {
    const byDept = new Map<
      string,
      { department: string; fullDepartment: string; onTrack: number; atRisk: number }
    >();
    const riskSet = new Set(
      risks.filter((r) => r.band === 'HIGH' || r.band === 'CRITICAL' || r.band === 'WATCH').map((r) => r.ticket_id),
    );

    for (const item of queueItems) {
      const cleaned = item.department.replace(/\s+Department$/i, '').trim() || 'General';
      const words = cleaned.split(/\s+/);
      const shortLabel =
        cleaned.length <= 20
          ? cleaned
          : words.length >= 2
            ? `${words[0]} ${words[1]}`
            : cleaned.slice(0, 18);
      const entry = byDept.get(cleaned) ?? {
        department: shortLabel,
        fullDepartment: item.department,
        onTrack: 0,
        atRisk: 0,
      };
      const isRisky =
        riskSet.has(item.ticket_id) ||
        item.risk_band === 'HIGH' ||
        item.risk_band === 'CRITICAL' ||
        item.was_disputed ||
        item.status === 'DISPUTED' ||
        item.status === 'REOPENED' ||
        Boolean(item.alert_level);

      if (isRisky) {
        entry.atRisk += 1;
      } else {
        entry.onTrack += 1;
      }
      byDept.set(cleaned, entry);
    }

    return Array.from(byDept.values())
      .sort((a, b) => b.onTrack + b.atRisk - (a.onTrack + a.atRisk))
      .slice(0, 8);
  }, [queueItems, risks]);

  const combinedFeed = useMemo<LiveFeedEvent[]>(() => {
    if (liveEvents.length > 0) return liveEvents.slice(0, 8);
    return (auditQuery.data ?? []).slice(0, 8).map((a) => ({
      id: a.audit_id,
      eventType: a.action,
      ticketId: a.ticket_id ?? undefined,
      summary: a.reasoning,
      actor: a.actor,
      timestamp: a.timestamp,
    }));
  }, [liveEvents, auditQuery.data]);

  const anyError = queueQuery.error || alertsQuery.error || incidentsQuery.error;
  const isInitialLoading = queueQuery.isLoading && alertsQuery.isLoading;

  const handleRefresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['cmd'] });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            <StatusChip
              label={sseState === 'connected' ? trLive : sseState === 'connecting' ? trConnecting : trOffline}
              tone={sseState === 'connected' ? 'success' : sseState === 'connecting' ? 'warning' : 'neutral'}
              icon={<Radio className="w-3.5 h-3.5" strokeWidth={1.75} />}
            />
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRefresh}
              loading={queueQuery.isFetching}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trRefresh}
            </Button>
          </>
        }
      />

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load command centre overview')}
          onRetry={handleRefresh}
        />
      ) : null}

      {/* 4 Compact KPI Numbers — strict /unslop: label, tabular-nums value, comparison line only */}
      {isInitialLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <Card>
            <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
              {trKpiReview}
            </div>
            <div
              className="text-[28px] lg:text-[32px] font-bold leading-10 mt-1 tabular-nums"
              style={{ color: 'var(--text)' }}
            >
              {metrics.pendingReview}
            </div>
            <div className="text-[12px] mt-1 tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {metrics.totalQueue} <Tr text="total active in queue" />
            </div>
          </Card>

          <Card>
            <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
              {trKpiSla}
            </div>
            <div
              className="text-[28px] lg:text-[32px] font-bold leading-10 mt-1 tabular-nums"
              style={{ color: metrics.slaAtRisk > 0 ? 'var(--danger)' : 'var(--text)' }}
            >
              {metrics.slaAtRisk}
            </div>
            <div className="text-[12px] mt-1 tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {metrics.openAlerts} <Tr text="open escalation alerts" />
            </div>
          </Card>

          <Card>
            <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
              {trKpiDup}
            </div>
            <div
              className="text-[28px] lg:text-[32px] font-bold leading-10 mt-1 tabular-nums"
              style={{ color: 'var(--text)' }}
            >
              {metrics.clusterCount}
            </div>
            <div className="text-[12px] mt-1 tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {metrics.linkedCitizens} <Tr text="linked citizen tickets" />
            </div>
          </Card>

          <Card>
            <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
              {trKpiDisp}
            </div>
            <div
              className="text-[28px] lg:text-[32px] font-bold leading-10 mt-1 tabular-nums"
              style={{ color: metrics.disputedCount > 0 ? 'var(--warning)' : 'var(--text)' }}
            >
              {metrics.disputedCount}
            </div>
            <div className="text-[12px] mt-1 tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {isPrivileged ? (
                <>
                  {metrics.restrictedCount}{' '}
                  <Tr text={metrics.restrictedCount === 1 ? 'restricted case' : 'restricted cases'} />
                </>
              ) : (
                <Tr text="Sensitive rows access-gated" />
              )}
            </div>
          </Card>
        </div>
      )}

      {/* Primary Chart (8 cols) + Live Activity Feed (4 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <Card className="xl:col-span-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trChartTitle}
              </h2>
              <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                <Tr text="Active ticket volume split by SLA risk status across departments" />
              </p>
            </div>
            <Link
              to="/cmd/sla"
              className="text-[13px] font-semibold inline-flex items-center gap-1"
              style={{ color: 'var(--primary-text)' }}
            >
              <Tr text="Predictive SLA" />
              <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
            </Link>
          </div>

          {departmentChartData.length === 0 ? (
            <div
              className="h-[280px] rounded-[12px] flex items-center justify-center text-[13px]"
              style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
            >
              {trNoChartData}
            </div>
          ) : (
            <div className="w-full h-[300px] min-w-0">
              <ResponsiveContainer width="100%" height={300} minWidth={0} minHeight={280}>
                <BarChart data={departmentChartData} margin={{ top: 8, right: 12, left: -12, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis
                    dataKey="department"
                    tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                    axisLine={{ stroke: 'var(--border)' }}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    labelFormatter={(_label, payload) => {
                      const row = payload?.[0]?.payload as { fullDepartment?: string } | undefined;
                      return row?.fullDepartment ?? String(_label);
                    }}
                    contentStyle={{
                      backgroundColor: 'var(--surface)',
                      border: '1px solid var(--border)',
                      borderRadius: '10px',
                      color: 'var(--text)',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px', color: 'var(--text-muted)' }} />
                  <Bar dataKey="onTrack" name={trOnTrack} stackId="a" fill="var(--chart-1)" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="atRisk" name={trAtRisk} stackId="a" fill="var(--chart-5)" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        {/* Live SSE Activity Feed */}
        <Card className="xl:col-span-4">
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trFeedTitle}
            </h2>
            <Link
              to="/cmd/audit"
              className="text-[12px] font-semibold"
              style={{ color: 'var(--primary-text)' }}
            >
              <Tr text="Audit & Traces" />
            </Link>
          </div>

          {combinedFeed.length === 0 ? (
            <div
              className="rounded-[12px] p-4 text-[13px]"
              style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
            >
              {trNoEvents}
            </div>
          ) : (
            <ul className="flex flex-col divide-y divide-[var(--border)]">
              {combinedFeed.map((ev) => (
                <li key={ev.id} className="py-3 first:pt-0 last:pb-0 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <ActorBadge actor={ev.actor} />
                    <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIstShort(ev.timestamp)}
                    </span>
                  </div>
                  <div className="text-[13px] leading-5 line-clamp-2" style={{ color: 'var(--text)' }}>
                    {ev.summary}
                  </div>
                  {ev.ticketId ? (
                    <Link
                      to={`/cmd/cases/${encodeURIComponent(ev.ticketId)}`}
                      className="font-mono-code text-[11px] font-semibold self-start"
                      style={{ color: 'var(--primary-text)' }}
                    >
                      {ev.ticketId}
                    </Link>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* 6-Agent Intelligence Fleet & Runtime Health */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 shrink-0" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trFleetTitle}
            </h2>
          </div>

          {healthQuery.data ? (
            <div className="flex flex-wrap items-center gap-2 text-[12px]">
              <StatusChip
                label={healthQuery.data.llm?.mode === 'live' ? 'LLM Live' : 'Deterministic Fallback'}
                tone={healthQuery.data.llm?.mode === 'live' ? 'success' : 'warning'}
              />
              {healthQuery.data.vector_store?.points_count !== undefined ? (
                <StatusChip
                  label={`Qdrant: ${healthQuery.data.vector_store.points_count}`}
                  tone="info"
                />
              ) : null}
              {healthQuery.data.langfuse ? (
                <StatusChip
                  label={healthQuery.data.langfuse.online ? 'Langfuse Online' : 'Langfuse Offline'}
                  tone={healthQuery.data.langfuse.online ? 'primary' : 'neutral'}
                />
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {SUBAGENT_CATALOG.map((agent) => {
            const routing = healthQuery.data?.llm?.agent_key_routing?.[agent.key];
            const usageCount = healthQuery.data?.llm?.agent_usage_stats?.[agent.key] ?? 0;
            const modelName =
              healthQuery.data?.llm?.groq_llm_model ?? 'openai/gpt-oss-120b';
            return (
              <div
                key={agent.key}
                className="rounded-[12px] p-3.5 flex flex-col justify-between gap-2"
                style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
              >
                <div className="flex flex-col gap-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                      <Tr text={agent.name} />
                    </span>
                    <span
                      className="font-mono-code text-[11px] font-semibold px-1.5 py-0.5 rounded-[6px] shrink-0"
                      style={{
                        backgroundColor: routing?.primary_configured ? 'var(--success-bg)' : 'var(--surface)',
                        color: routing?.primary_configured ? 'var(--success)' : 'var(--text-muted)',
                      }}
                    >
                      {routing?.primary_configured ? 'KEY READY' : agent.key.toUpperCase()}
                    </span>
                  </div>
                  <div className="text-[12px] font-medium" style={{ color: 'var(--primary-text)' }}>
                    <Tr text={agent.role} />
                  </div>
                  <p className="text-[12px] leading-4 mt-0.5" style={{ color: 'var(--text-muted)' }}>
                    <Tr text={agent.description} />
                  </p>
                </div>

                <div
                  className="pt-2 hairline-t flex flex-wrap items-center justify-between gap-2 font-mono-code text-[11px] tabular-nums"
                  style={{ color: 'var(--text-muted)' }}
                >
                  <span className="truncate">{modelName}</span>
                  <span>
                    {routing
                      ? `${routing.groq_failover_keys}+${routing.openrouter_backups} failover · ${usageCount} calls`
                      : `${usageCount} calls`}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Quick Navigation Grid */}
      <div className="flex flex-col gap-3">
        <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
          {trQuickTitle}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {QUICK_LINKS.map((item) => (
            <QuickNavCard key={item.to} {...item} />
          ))}
        </div>
      </div>
    </div>
  );
};

const QuickNavCard: React.FC<(typeof QUICK_LINKS)[number]> = ({ to, label, desc, Icon }) => {
  const trLabel = useTr(label);
  const trDesc = useTr(desc);

  return (
    <Link
      to={to}
      style={{
        backgroundColor: 'var(--surface)',
        border: '1px solid var(--border)',
      }}
      className="rounded-[12px] p-4 flex items-start gap-3 transition-colors duration-120 hover:bg-[var(--surface-alt)]"
    >
      <div
        className="w-9 h-9 rounded-[10px] inline-flex items-center justify-center shrink-0"
        style={{ backgroundColor: 'var(--primary-soft)', color: 'var(--primary-text)' }}
      >
        <Icon className="w-4 h-4" strokeWidth={1.75} />
      </div>
      <div className="min-w-0">
        <div className="text-[14px] font-semibold truncate" style={{ color: 'var(--text)' }}>
          {trLabel}
        </div>
        <div className="text-[12px] leading-4 mt-0.5 line-clamp-2" style={{ color: 'var(--text-muted)' }}>
          {trDesc}
        </div>
      </div>
    </Link>
  );
};
