import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRight,
  Radio,
  RefreshCw,
  X,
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
  fetchAlerts,
  fetchAuditLogs,
  fetchBackendHealth,
  fetchIncidents,
  fetchPredictiveRisk,
  fetchReviewQueue,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { useThemeColors } from '../../theme/useThemeColors';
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

export const OverviewPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { sseState, user } = useAuthStore();
  const themeColors = useThemeColors();
  const [liveEvents, setLiveEvents] = useState<LiveFeedEvent[]>([]);
  const [drawerEvent, setDrawerEvent] = useState<LiveFeedEvent | null>(null);

  const trTitle = useTr('Overview');
  const trSub = useTr('Civic grievance triage, SLA compliance, and live operational telemetry');
  const trRefresh = useTr('Refresh');
  const trKpiReview = useTr('Pending Human Review');
  const trKpiSla = useTr('SLA At-Risk / Breached');
  const trKpiDup = useTr('Active Duplicate Clusters');
  const trKpiDisp = useTr('Disputed / Reopened');
  const trKpiQueue = useTr('Total Queue');
  const trKpiRestricted = useTr('Restricted Access');
  const trChartTitle = useTr('SLA Compliance by Department');
  const trFeedTitle = useTr('Live Activity Feed');
  const trOnTrack = useTr('On-track');
  const trAtRisk = useTr('At-risk / Disputed');
  const trNoChartData = useTr('No active department tickets available to chart');
  const trNoEvents = useTr('Listening for live SSE events and audit telemetry');
  const trLive = useTr('Live');
  const trConnecting = useTr('Reconnecting');
  const trOffline = useTr('Offline');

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

  useEffect(() => {
    if (!drawerEvent) return;
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerEvent(null);
    };
    window.addEventListener('keydown', onEsc);
    return () => window.removeEventListener('keydown', onEsc);
  }, [drawerEvent]);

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
    <div className="flex flex-col gap-4">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            <StatusChip
              label={sseState === 'connected' ? trLive : sseState === 'connecting' ? trConnecting : trOffline}
              tone={sseState === 'connected' ? 'success' : sseState === 'connecting' ? 'warning' : 'danger'}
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

      {healthQuery.data?.data_provenance?.is_synthetic ||
      healthQuery.data?.data_provenance?.provenance_verified === false ? (
        <div
          className="flex items-start gap-3 rounded-[12px] border border-ask/30 bg-ask-bg text-ink p-4"
          role="status"
        >
          <AlertTriangle className="w-5 h-5 mt-0.5 shrink-0 text-ask" strokeWidth={1.75} aria-hidden="true" />
          <div className="text-[13px] leading-5">
            {healthQuery.data?.data_provenance?.is_synthetic
              ? 'Synthetic HackFusion evaluation data is loaded. These records, routing details, SLAs, and contacts are illustrative and are not official civic information.'
              : 'The active dataset source has not been verified. Treat its records and derived analyses as unverified until an operator reviews the provenance.'}
          </div>
        </div>
      ) : null}

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load command centre overview')}
          onRetry={handleRefresh}
        />
      ) : null}

      {/* Row 1: 6-Card KPI Strip (88px min-height, 6 cols on 1280+) */}
      {isInitialLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonCard key={i} lines={2} />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
          <Card className="min-h-[88px] flex flex-col justify-between p-4">
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiReview}</div>
            <div className={`text-[28px] font-bold leading-8 tabular-nums ${metrics.pendingReview > 0 ? 'text-ask' : 'text-ink'}`}>
              {metrics.pendingReview}
            </div>
            <div className="text-[11px] text-muted tabular-nums">
              {metrics.totalQueue} <Tr text="in active queue" />
            </div>
          </Card>

          <Card className={`min-h-[88px] flex flex-col justify-between p-4 ${metrics.slaAtRisk > 0 ? 'bg-block-bg border-block/30' : ''}`}>
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiSla}</div>
            <div className={`text-[28px] font-bold leading-8 tabular-nums ${metrics.slaAtRisk > 0 ? 'text-block' : 'text-ink'}`}>
              {metrics.slaAtRisk}
            </div>
            <div className="text-[11px] text-muted tabular-nums">
              {metrics.openAlerts} <Tr text="open alerts" />
            </div>
          </Card>

          <Card className="min-h-[88px] flex flex-col justify-between p-4">
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiDup}</div>
            <div className="text-[28px] font-bold leading-8 tabular-nums text-ink">
              {metrics.clusterCount}
            </div>
            <div className="text-[11px] text-muted tabular-nums">
              {metrics.linkedCitizens} <Tr text="linked tickets" />
            </div>
          </Card>

          <Card className="min-h-[88px] flex flex-col justify-between p-4">
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiDisp}</div>
            <div className={`text-[28px] font-bold leading-8 tabular-nums ${metrics.disputedCount > 0 ? 'text-ask' : 'text-ink'}`}>
              {metrics.disputedCount}
            </div>
            <div className="text-[11px] text-muted">
              <Tr text="Human review required" />
            </div>
          </Card>

          <Card className="min-h-[88px] flex flex-col justify-between p-4">
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiQueue}</div>
            <div className="text-[28px] font-bold leading-8 tabular-nums text-ink">
              {metrics.totalQueue}
            </div>
            <div className="text-[11px] text-muted">
              <Tr text="Policy-gated workflow" />
            </div>
          </Card>

          <Card className="min-h-[88px] flex flex-col justify-between p-4">
            <div className="text-[12px] font-semibold text-muted truncate">{trKpiRestricted}</div>
            <div className={`text-[28px] font-bold leading-8 tabular-nums ${metrics.restrictedCount > 0 ? 'text-block' : 'text-allow'}`}>
              {isPrivileged ? metrics.restrictedCount : '—'}
            </div>
            <div className="text-[11px] text-muted truncate">
              {isPrivileged ? (
                <Tr text={metrics.restrictedCount === 1 ? 'Sensitive case active' : 'Sensitive cases active'} />
              ) : (
                <Tr text="Access-gated" />
              )}
            </div>
          </Card>
        </div>
      )}

      {/* Row 2: 12-Col Chart (8) + Live Activity Feed (4) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <Card className="xl:col-span-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">{trChartTitle}</h2>
              <p className="text-[12px] mt-0.5 text-muted">
                <Tr text="Active ticket volume split by SLA risk status across departments" />
              </p>
            </div>
            <Link
              to="/cmd/sla"
              className="text-[13px] font-semibold inline-flex items-center gap-1 text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
            >
              <Tr text="Predictive SLA" />
              <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
            </Link>
          </div>

          {departmentChartData.length === 0 ? (
            <div className="h-[280px] rounded-[8px] flex items-center justify-center text-[13px] bg-raised text-muted border border-line">
              {trNoChartData}
            </div>
          ) : (
            <div className="w-full h-[300px] min-w-0">
              <ResponsiveContainer width="100%" height={300} minWidth={0} minHeight={280}>
                <BarChart data={departmentChartData} margin={{ top: 8, right: 12, left: -12, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={themeColors.border} vertical={false} />
                  <XAxis
                    dataKey="department"
                    tick={{ fill: themeColors.muted, fontSize: 11 }}
                    axisLine={{ stroke: themeColors.border }}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: themeColors.muted, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    labelFormatter={(_label, payload) => {
                      const row = payload?.[0]?.payload as { fullDepartment?: string } | undefined;
                      return row?.fullDepartment ?? String(_label);
                    }}
                    contentStyle={{
                      backgroundColor: themeColors.surface,
                      border: `1px solid ${themeColors.border}`,
                      borderRadius: '8px',
                      color: themeColors.text,
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px', color: themeColors.muted }} />
                  <Bar dataKey="onTrack" name={trOnTrack} stackId="a" fill={themeColors.allow} radius={[0, 0, 0, 0]} />
                  <Bar dataKey="atRisk" name={trAtRisk} stackId="a" fill={themeColors.block} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        {/* Live SSE Activity Feed (click row -> 480px Right Drawer) */}
        <Card className="xl:col-span-4">
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="text-[15px] font-semibold text-ink">{trFeedTitle}</h2>
            <Link
              to="/cmd/audit"
              className="text-[12px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
            >
              <Tr text="Audit & Traces" />
            </Link>
          </div>

          {combinedFeed.length === 0 ? (
            <div className="rounded-[8px] p-4 text-[13px] bg-raised text-muted border border-line">
              {trNoEvents}
            </div>
          ) : (
            <ul className="flex flex-col gap-1.5" aria-live="polite">
              {combinedFeed.map((ev) => {
                const lower = ev.eventType.toLowerCase();
                const rowTint =
                  lower.includes('escalat') || lower.includes('breach') || lower.includes('disput')
                    ? 'bg-block-bg border-block/20'
                    : lower.includes('review') || lower.includes('pending')
                      ? 'bg-ask-bg border-ask/20'
                      : 'bg-surface border-line hover:bg-raised';
                return (
                  <li key={ev.id}>
                    <button
                      type="button"
                      onClick={() => setDrawerEvent(ev)}
                      className={`w-full text-left rounded-[8px] border p-2.5 flex flex-col gap-1.5 transition-colors duration-120 cursor-pointer ${rowTint}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <ActorBadge actor={ev.actor} />
                        <span className="font-mono-code text-[11px] tabular-nums text-muted">
                          {formatIstShort(ev.timestamp)}
                        </span>
                      </div>
                      <div className="text-[13px] leading-5 line-clamp-2 text-ink">
                        {ev.summary}
                      </div>
                      {ev.ticketId ? (
                        <span className="font-mono-code text-[11px] font-semibold text-ink underline decoration-accent underline-offset-2">
                          {ev.ticketId}
                        </span>
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>

      {/* 480px Right Detail Drawer (agentgauntlet-design §5) */}
      {drawerEvent ? (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-black/40"
          role="dialog"
          aria-modal="true"
          aria-label="Event log detail"
          onClick={() => setDrawerEvent(null)}
        >
          <aside
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[480px] h-full bg-surface hairline-r border-l border-line flex flex-col justify-between overflow-y-auto p-5"
          >
            <div className="flex flex-col gap-4">
              <div className="flex items-start justify-between gap-3 pb-3 hairline-b">
                <div>
                  <div className="text-[12px] font-semibold text-muted">Telemetry Event Detail</div>
                  <h3 className="text-[16px] font-semibold text-ink mt-0.5 font-mono-code">
                    {drawerEvent.eventType}
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerEvent(null)}
                  aria-label="Close detail drawer"
                  className="w-9 h-9 rounded-[8px] inline-flex items-center justify-center hover:bg-raised text-muted cursor-pointer"
                >
                  <X className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <ActorBadge actor={drawerEvent.actor} />
                <span className="font-mono-code text-[12px] text-muted">
                  {formatIstShort(drawerEvent.timestamp)}
                </span>
              </div>

              <div className="rounded-[12px] border border-line bg-raised p-4 text-[13px] leading-6 text-ink whitespace-pre-wrap">
                {drawerEvent.summary}
              </div>

              {drawerEvent.ticketId ? (
                <div className="flex items-center justify-between gap-2 rounded-[12px] border border-line bg-surface p-3">
                  <div>
                    <div className="text-[11px] font-semibold text-muted">Linked Case ID</div>
                    <div className="font-mono-code text-[14px] font-semibold text-ink">
                      {drawerEvent.ticketId}
                    </div>
                  </div>
                  <Link
                    to={`/cmd/cases/${encodeURIComponent(drawerEvent.ticketId)}`}
                    className="h-9 px-3 rounded-[8px] bg-accent text-on-accent text-[13px] font-semibold inline-flex items-center gap-1.5"
                  >
                    <span>Open Case</span>
                    <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                  </Link>
                </div>
              ) : null}
            </div>

            <div className="pt-4 hairline-t flex justify-end">
              <Button variant="secondary" size="sm" onClick={() => setDrawerEvent(null)}>
                Close
              </Button>
            </div>
          </aside>
        </div>
      ) : null}
    </div>
  );
};
