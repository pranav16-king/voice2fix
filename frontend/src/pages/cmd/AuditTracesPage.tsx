import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  FileText,
  GitBranch,
  Lock,
  RefreshCw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { fetchAuditLogs, fetchTraces } from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { ActorType, TraceDirectoryItem } from '../../api/types';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstTimestamp } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import {
  ActorBadge,
  Button,
  Card,
  Input,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
} from '../../components/ui/Primitives';

const ACTOR_FILTERS: Array<'ALL' | ActorType> = [
  'ALL',
  'AI_SYSTEM',
  'HUMAN',
  'CITIZEN',
  'DEPARTMENT',
  'SYSTEM',
];

export const AuditTracesPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [actorFilter, setActorFilter] = useState<'ALL' | ActorType>('ALL');
  const [ticketFilter, setTicketFilter] = useState('');
  const [agentFilter, setAgentFilter] = useState('');
  const [inspectTrace, setInspectTrace] = useState<TraceDirectoryItem | null>(null);

  const trTitle = useTr('Audit & Traces');
  const trSub = useTr('Append-only hash-chained actor audit log and Langfuse observability spans');
  const trAuditTitle = useTr('Immutable Audit Log');
  const trTracesTitle = useTr('Langfuse Traces Directory');
  const trOpenLangfuse = useTr('Open in Langfuse');
  const trFallbackTree = useTr('View Fallback Span Tree');

  const auditQuery = useQuery({
    queryKey: ['cmd', 'audit', actorFilter, ticketFilter, agentFilter],
    queryFn: () =>
      fetchAuditLogs({
        actor: actorFilter === 'ALL' ? undefined : actorFilter,
        ticket: ticketFilter.trim() || undefined,
        agent: agentFilter || undefined,
        limit: 100,
      }),
    staleTime: 15_000,
    retry: 1,
  });

  const tracesQuery = useQuery({
    queryKey: ['cmd', 'traces', ticketFilter],
    queryFn: () => fetchTraces({ ticket_id: ticketFilter.trim() || undefined }),
    staleTime: 20_000,
    retry: 1,
  });

  const logs = auditQuery.data ?? [];
  const traces = tracesQuery.data ?? [];

  const distinctAgents = useMemo(() => {
    const s = new Set<string>();
    logs.forEach((l) => {
      if (l.agent) s.add(l.agent);
    });
    return Array.from(s).sort();
  }, [logs]);

  const fallbackSpansForModal = useMemo(() => {
    if (!inspectTrace) return [];
    const rawList =
      inspectTrace.spans.length > 0
        ? inspectTrace.spans
        : logs
            .filter(
              (l) =>
                (inspectTrace.trace_id && l.trace_id === inspectTrace.trace_id) ||
                (inspectTrace.ticket_id && l.ticket_id === inspectTrace.ticket_id),
            )
            .map((l) => ({
              span_id: l.audit_id,
              name: `${l.agent ? `${l.agent}.` : ''}${l.action}`,
              actor: l.actor,
              agent: l.agent,
              model: l.model,
              confidence: l.confidence,
              rule_applied: l.rule_applied,
              reasoning: l.reasoning,
              timestamp: l.timestamp,
            }));
    const seen = new Set<string>();
    return rawList.filter((sp) => {
      const k = `${sp.name}|${sp.timestamp}|${sp.reasoning ?? ''}`;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }, [inspectTrace, logs]);

  const anyError = auditQuery.error || tracesQuery.error;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
            icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
          >
            <Tr text="Refresh" />
          </Button>
        }
      />

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load audit log or trace directory')}
          onRetry={() => {
            void auditQuery.refetch();
            void tracesQuery.refetch();
          }}
        />
      ) : null}

      {/* Filter Bar */}
      <Card padding="sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter audit by actor">
            {ACTOR_FILTERS.map((actor) => {
              const active = actorFilter === actor;
              return (
                <button
                  key={actor}
                  type="button"
                  onClick={() => setActorFilter(actor)}
                  aria-pressed={active}
                  style={{
                    backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                    color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                    border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                  }}
                  className="h-8 px-3 rounded-[8px] text-[12px] font-semibold cursor-pointer"
                >
                  {actor === 'ALL' ? <Tr text="All" /> : actor}
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full lg:w-[480px]">
            <Input
              value={ticketFilter}
              onChange={(e) => setTicketFilter(e.target.value)}
              placeholder="Ticket ID (GRV-...)"
              aria-label="Filter by Ticket ID"
              leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
            />
            <Select
              aria-label="Filter by agent"
              value={agentFilter}
              onChange={(e) => setAgentFilter(e.target.value)}
            >
              <option value="">All agents</option>
              {distinctAgents.map((ag) => (
                <option key={ag} value={ag}>
                  {ag}
                </option>
              ))}
            </Select>
          </div>
        </div>
      </Card>

      {/* Immutable Audit Log Table */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3 hairline-b flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trAuditTitle}
            </h2>
          </div>
          <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
            {logs.length} entries · Append-only SHA-256 chain
          </span>
        </div>

        {auditQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={5} />
          </div>
        ) : logs.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FileText className="w-6 h-6" strokeWidth={1.75} />}
              title="No audit entries match current filters"
              description="Every AI_SYSTEM, HUMAN, CITIZEN, and SYSTEM mutation writes an immutable entry."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr
                  style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                  className="h-11 hairline-b text-[12px] font-semibold"
                >
                  <th className="px-3 whitespace-nowrap"><Tr text="Actor & Model" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Confidence" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Action & Rule" /></th>
                  <th className="px-3"><Tr text="Reasoning" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Ticket / Trace" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Timestamp (IST)" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {logs.map((entry) => (
                  <tr key={entry.audit_id} className="hover:bg-[var(--surface-alt)]">
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <div className="flex flex-col gap-1 items-start">
                        <ActorBadge
                          actor={entry.actor}
                          detail={entry.actor !== 'AI_SYSTEM' ? entry.actor_id ?? undefined : undefined}
                          model={entry.model ?? undefined}
                          confidence={entry.confidence ?? undefined}
                        />
                        {entry.model ? (
                          <span className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                            {entry.model}
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[12px] font-semibold tabular-nums" style={{ color: 'var(--text)' }}>
                      {entry.confidence !== null && entry.confidence !== undefined
                        ? formatConfidence(entry.confidence)
                        : '—'}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="font-mono-code text-[12px] font-semibold" style={{ color: 'var(--text)' }}>
                        {entry.action}
                      </div>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        {entry.agent ? (
                          <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                            agent:{entry.agent}
                          </span>
                        ) : null}
                        {entry.rule_applied ? (
                          <span
                            className="font-mono-code text-[11px] px-1.5 py-0.5 rounded-[6px]"
                            style={{ backgroundColor: 'var(--primary-soft)', color: 'var(--primary-text)' }}
                          >
                            {entry.rule_applied}
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 max-w-[360px]">
                      <p className="text-[13px] leading-5" style={{ color: 'var(--text)' }}>
                        {entry.reasoning}
                      </p>
                      {entry.entry_hash ? (
                        <span className="font-mono-code text-[10px]" style={{ color: 'var(--text-muted)' }}>
                          hash: {entry.entry_hash.slice(0, 14)}...
                        </span>
                      ) : null}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="flex flex-col gap-1">
                        {entry.ticket_id ? (
                          <Link
                            to={`/cmd/cases/${encodeURIComponent(entry.ticket_id)}`}
                            className="font-mono-code text-[12px] font-semibold underline"
                            style={{ color: 'var(--primary-text)' }}
                          >
                            {entry.ticket_id}
                          </Link>
                        ) : (
                          <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                            —
                          </span>
                        )}
                        {entry.trace_id ? (
                          <span className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                            trace: {entry.trace_id.slice(0, 12)}...
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIstTimestamp(entry.timestamp)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Langfuse Traces Directory */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2">
            <GitBranch className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trTracesTitle}
            </h2>
          </div>
          <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
            PII-redacted public traces + built-in fallback span tree
          </span>
        </div>

        {tracesQuery.isLoading ? (
          <SkeletonCard lines={3} />
        ) : traces.length === 0 ? (
          <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
            No Langfuse trace records available yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {traces.map((tr) => (
              <div
                key={tr.trace_id}
                className="rounded-[12px] p-4 flex flex-col justify-between gap-3"
                style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
              >
                <div className="flex flex-col gap-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono-code text-[13px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                      {tr.ticket_id ?? tr.trace_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {tr.scenario ? <StatusChip label={tr.scenario} tone="primary" /> : null}
                      {tr.restricted ? (
                        <StatusChip
                          label="Redacted"
                          tone="warning"
                          icon={<Lock className="w-3 h-3" strokeWidth={1.75} />}
                        />
                      ) : null}
                    </div>
                  </div>
                  <div className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    trace_id: {tr.trace_id}
                  </div>
                  {tr.last_action ? (
                    <div className="text-[12px]" style={{ color: 'var(--text)' }}>
                      Last step: {tr.last_action}
                    </div>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-2 hairline-t">
                  {tr.langfuse_url ? (
                    <a
                      href={tr.langfuse_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button
                        size="sm"
                        icon={<ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.75} />}
                      >
                        {trOpenLangfuse}
                      </Button>
                    </a>
                  ) : null}
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setInspectTrace(tr)}
                    icon={<GitBranch className="w-3.5 h-3.5" strokeWidth={1.75} />}
                  >
                    {trFallbackTree}
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Built-in Fallback Span Tree Modal */}
      <Modal
        open={Boolean(inspectTrace)}
        onClose={() => setInspectTrace(null)}
        title="Trace Span Tree (Fallback Inspector)"
        subtitle={inspectTrace ? `${inspectTrace.ticket_id ?? ''} · ${inspectTrace.trace_id}` : undefined}
        size="lg"
      >
        {inspectTrace ? (
          <div className="flex flex-col gap-3">
            {fallbackSpansForModal.length === 0 ? (
              <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                No span entries recorded for this trace ID yet.
              </p>
            ) : (
              <ul className="flex flex-col gap-2.5">
                {fallbackSpansForModal.map((sp, idx) => (
                  <li
                    key={sp.span_id ?? idx}
                    className="rounded-[12px] p-3 flex flex-col gap-1.5"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-code text-[12px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                          {sp.name}
                        </span>
                        {sp.actor ? (
                          <ActorBadge
                            actor={sp.actor}
                            model={sp.model ?? undefined}
                            confidence={sp.confidence ?? undefined}
                          />
                        ) : null}
                        {sp.rule_applied ? (
                          <StatusChip label={sp.rule_applied} tone="primary" />
                        ) : null}
                      </div>
                      <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        {formatIstTimestamp(sp.timestamp)}
                      </span>
                    </div>
                    {sp.reasoning ? (
                      <p className="text-[12px] leading-5" style={{ color: 'var(--text)' }}>
                        {sp.reasoning}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : null}
      </Modal>
    </div>
  );
};
