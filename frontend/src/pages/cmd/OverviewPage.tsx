import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  ArrowDownRight,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Clock3,
  FileText,
  Megaphone,
  Radio,
  RefreshCw,
  Target,
  Users,
  X,
} from 'lucide-react';
import { Categories, District, Queue, Trend } from './OverviewPanels';
import {
  atRisk,
  automatic,
  day,
  midnight,
  overdue,
  reviewing,
  timestamp,
} from './overviewData';
import type { ReviewQueueItem as Ticket } from '../../api/types';
import './overview.css';
import { toast } from 'sonner';
import {
  fetchAlerts,
  fetchAuditLogs,
  fetchBackendHealth,
  fetchIncidents,
  fetchOverviewTickets,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { ErrorBanner } from '../../components/cmd/CommandPrimitives';
import { ActorBadge, Button, SkeletonCard } from '../../components/ui/Primitives';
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
  const { user } = useAuthStore();

  const [liveEvents, setLiveEvents] = useState<LiveFeedEvent[]>([]);
  const [drawerEvent, setDrawerEvent] = useState<LiveFeedEvent | null>(null);

  const [days, setDays] = useState(7);
  const [now, setNow] = useState(Date.now);
  const trRefresh = useTr('Refresh');
  const trRange = useTr('Date range');
  const trDays = [useTr('Last 7 days'), useTr('Last 14 days'), useTr('Last 30 days')];
  const isPrivileged = ['admin', 'sensitive_cell', 'supervisor'].includes(user?.role ?? '');
  const start = midnight(now) - (days - 1) * day;
  const previous = start - days * day;
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30000);
    return () => window.clearInterval(timer);
  }, []);
  const queueQuery = useQuery({
    queryKey: ['cmd', 'overview', user?.id, user?.role, previous],
    queryFn: () => fetchOverviewTickets(new Date(previous).toISOString()),
    staleTime: 20000,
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

  const auditQuery = useQuery({
    queryKey: ['cmd', 'audit', 'recent', user?.id, user?.role],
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
        actorRaw === 'AI_SYSTEM' ||
        actorRaw === 'HUMAN' ||
        actorRaw === 'CITIZEN' ||
        actorRaw === 'DEPARTMENT'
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
      } else if (
        lowerType.includes('created') ||
        lowerType.includes('ticket') ||
        lowerType.includes('grievance')
      ) {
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

  const tickets = queueQuery.data?.tickets ?? [];
  const rows = tickets.filter(
    (t) => timestamp(t.created_at) >= start && timestamp(t.created_at) < midnight(now) + day,
  );
  const prior = tickets.filter((t) => timestamp(t.created_at) >= previous && timestamp(t.created_at) < start);
  const ids = new Set(rows.map((t) => t.ticket_id));
  const clusters = new Set(rows.map((t) => t.incident_id).filter(Boolean));
  const incidents = (incidentsQuery.data ?? []).filter((i) => clusters.has(i.incident_id));
  const openAlerts = (alertsQuery.data ?? []).filter(
    (a) =>
      ['OPEN', 'ESCALATED'].includes(a.state) &&
      ((a.ticket_id && ids.has(a.ticket_id)) || (a.incident_id && clusters.has(a.incident_id))),
  );
  const late = (t: Ticket) => overdue(t, now);
  const risk = (t: Ticket) => !late(t) && atRisk(t);
  const metrics = [
    { label: 'Total grievances', icon: FileText, tone: 'brand', include: () => true },
    { label: 'Auto-resolved', icon: CheckCircle2, tone: 'green', include: automatic },
    { label: 'In human review', icon: Users, tone: 'info', include: reviewing },
    { label: 'At risk (SLA)', icon: Clock3, tone: 'gold', include: risk },
    { label: 'Overdue', icon: AlertTriangle, tone: 'red', include: late },
  ];
  const alerts = [
    {
      icon: AlertTriangle,
      tone: 'red',
      count: rows.filter(late).length,
      text: 'Overdue cases',
      href: '/cmd/queue',
    },
    {
      icon: Clock3,
      tone: 'gold',
      count: openAlerts.length,
      text: 'Open escalation alerts',
      href: '/cmd/queue',
    },
    {
      icon: Target,
      tone: 'info',
      count: incidents.filter((i) => i.is_chronic).length,
      text: 'Recurring hotspots',
      href: '/cmd/duplicates',
    },
  ];
  const combinedFeed = useMemo<LiveFeedEvent[]>(() => {
    const recent = (auditQuery.data ?? []).map((a) => ({
      id: a.audit_id,
      eventType: a.action,
      ticketId: a.ticket_id ?? undefined,
      summary: a.reasoning,
      actor: a.actor,
      timestamp: a.timestamp,
    }));
    return [...liveEvents, ...recent]
      .sort((a, b) => timestamp(b.timestamp) - timestamp(a.timestamp))
      .slice(0, 4);
  }, [liveEvents, auditQuery.data]);

  const anyError = queueQuery.error || alertsQuery.error || incidentsQuery.error || auditQuery.error;
  const handleRefresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['cmd'] });
  };

  return (
    <div className="cc">
      <div className="cc-top">
        <div className="cc-title">
          <div className="cc-mark">
            <Target />
          </div>
          <div>
            <h1>
              <Tr text="Command Centre Dashboard" />
            </h1>
            <p>
              <Tr text="Grievance activity, service deadlines and agent decisions" />
            </p>
          </div>
        </div>
        <div className="cc-tools">
          <time>
            <CalendarDays />
            {new Intl.DateTimeFormat('en-IN', {
              timeZone: 'Asia/Kolkata',
              weekday: 'short',
              day: 'numeric',
              month: 'short',
              year: 'numeric',
              hour: 'numeric',
              minute: '2-digit',
            }).format(now)}{' '}
            IST
          </time>
          <select aria-label={trRange} value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[7, 14, 30].map((d, i) => (
              <option key={d} value={d}>
                {trDays[i]}
              </option>
            ))}
          </select>
          <button
            type="button"
            title={trRefresh}
            aria-label={trRefresh}
            disabled={queueQuery.isFetching}
            onClick={handleRefresh}
          >
            <RefreshCw className={queueQuery.isFetching ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>
      {(healthQuery.data?.data_provenance?.is_synthetic ||
        healthQuery.data?.data_provenance?.provenance_verified === false) && (
        <div role="status" className="cc-notice">
          <AlertTriangle />
          <Tr
            text={
              healthQuery.data?.data_provenance?.is_synthetic
                ? 'Synthetic HackFusion evaluation data. Records, routing, SLAs and contacts are illustrative, not official civic information.'
                : 'Unverified data source. Verify the records before taking action.'
            }
          />
        </div>
      )}
      {anyError && (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load the dashboard')}
          onRetry={handleRefresh}
        />
      )}
      {queueQuery.data?.limited && (
        <div className="cc-notice">
          <Tr text="This server returned a limited queue. Counts and comparisons may be incomplete." />
        </div>
      )}
      {queueQuery.isLoading ? (
        <SkeletonCard lines={8} />
      ) : (
        queueQuery.data && (
          <>
            <div className="cc-stats">
              {metrics.map(({ label, icon: Icon, tone, include }) => {
                const count = rows.filter(include).length;
                const before = prior.filter(include).length;
                const diff = before ? Math.round((100 * (count - before)) / before) : null;
                return (
                  <div
                    key={tone}
                    className="cc-stat"
                    style={{ '--tint': 'var(--cc-' + tone + ')' } as React.CSSProperties}
                  >
                    <span className="cc-stat-icon">
                      <Icon />
                    </span>
                    <div>
                      <h3>
                        <Tr text={label} />
                      </h3>
                      <div className="cc-count">
                        <strong>{count.toLocaleString('en-IN')}</strong>
                        <span
                          title={before + ' in the previous ' + days + ' days'}
                          className={!diff ? '' : diff > 0 ? 'rise' : 'fall'}
                        >
                          {!!diff && (diff > 0 ? <ArrowUpRight /> : <ArrowDownRight />)}
                          {diff === null ? '—' : Math.abs(diff) + '%'}
                        </span>
                      </div>
                      <small>
                        <Tr text="Previous" /> {days}d · {before}
                      </small>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="cc-grid">
              <Trend rows={rows} days={days} start={start} />
              <Categories rows={rows} />
              <District rows={rows} now={now} days={days} />
              <Queue key={days} rows={rows} now={now} privileged={isPrivileged} />
              <div className="cc-side">
                <section className="cc-panel">
                  <div className="cc-head">
                    <h2>
                      <Megaphone />
                      <Tr text="SLA & escalation alerts" />
                    </h2>
                    <Link to="/cmd/queue">
                      <Tr text="View all" />
                      <ArrowUpRight />
                    </Link>
                  </div>
                  {alerts.map(({ icon: Icon, tone, count, text, href }, i) => (
                    <Link
                      to={href}
                      className="cc-alert"
                      key={tone}
                      style={{ '--tint': 'var(--cc-' + tone + ')' } as React.CSSProperties}
                    >
                      <Icon />
                      <b>
                        {(i === 1 && !alertsQuery.data) || (i === 2 && !incidentsQuery.data) ? '—' : count}
                      </b>
                      <Tr text={text} />
                      <ChevronRight />
                    </Link>
                  ))}
                </section>
                <section className="cc-panel">
                  <div className="cc-head">
                    <h2>
                      <Activity />
                      <Tr text="Recent agent traces" />
                    </h2>
                    <Link to="/cmd/audit">
                      <Tr text="Audit" />
                      <ArrowUpRight />
                    </Link>
                  </div>
                  <div aria-live="polite">
                    {combinedFeed.length === 0 && (
                      <p className="cc-quiet">
                        <Tr text="No recent activity" />
                      </p>
                    )}
                    {combinedFeed.map((ev) => (
                      <button
                        className="cc-event"
                        type="button"
                        key={ev.id}
                        onClick={() => setDrawerEvent(ev)}
                      >
                        <Radio />
                        <span>
                          {ev.ticketId && <b>{ev.ticketId} · </b>}
                          {ev.summary || ev.eventType}
                        </span>
                        <time>{formatIstShort(ev.timestamp)}</time>
                      </button>
                    ))}
                  </div>
                </section>
              </div>
            </div>
          </>
        )
      )}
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
