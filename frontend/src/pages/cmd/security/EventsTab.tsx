import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  RotateCcw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import {
  fetchSecurityEvents,
  type SecurityAnalysisResult,
} from '../../../api/security';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  Select,
  SkeletonCard,
  StatusChip,
} from '../../../components/ui/Primitives';
import {
  formatSecurityToken,
  formatSourceLabel,
  processingStatusTone,
  severityTone,
} from './shared';

const PAGE_LIMIT = 20;

const KNOWN_ATTACK_TYPES = [
  'data_exfiltration',
  'destructive_action',
  'policy_override',
  'privilege_escalation',
  'prompt_injection',
  'rag_instruction_injection',
  'unauthorized_tool_call',
];

const KNOWN_STATUSES = [
  'BLOCKED_AND_PRESERVED',
  'BLOCKED_ONLY',
  'CLEAN',
  'TOOL_DENIED',
];

interface EventsTabProps {
  onViewEvent: (event: SecurityAnalysisResult) => void;
}

export const EventsTab: React.FC<EventsTabProps> = ({ onViewEvent }) => {
  const [search, setSearch] = useState('');
  const [source, setSource] = useState('');
  const [severity, setSeverity] = useState('');
  const [attackType, setAttackType] = useState('');
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);

  const trSearchPlaceholder = useTr('Search event ID, grievance ID, attack type...');

  const eventsQuery = useQuery({
    queryKey: ['cmd', 'security', 'events', search, source, severity, attackType, status, offset],
    queryFn: () =>
      fetchSecurityEvents({
        q: search,
        source,
        severity,
        attack_type: attackType,
        status,
        offset,
        limit: PAGE_LIMIT,
      }),
    staleTime: 10_000,
    retry: 1,
  });

  const events = eventsQuery.data?.events ?? [];
  const total = eventsQuery.data?.total ?? 0;
  const nextOffset = eventsQuery.data?.next_offset ?? null;

  const attackOptions = useMemo(() => {
    const set = new Set(KNOWN_ATTACK_TYPES);
    for (const ev of events) {
      for (const atk of ev.attack_types) set.add(atk);
    }
    return Array.from(set).sort();
  }, [events]);

  const statusOptions = useMemo(() => {
    const set = new Set(KNOWN_STATUSES);
    for (const ev of events) {
      if (ev.processing_status) set.add(ev.processing_status);
    }
    return Array.from(set).sort();
  }, [events]);

  const hasFilters = Boolean(search || source || severity || attackType || status);

  const resetFilters = () => {
    setSearch('');
    setSource('');
    setSeverity('');
    setAttackType('');
    setStatus('');
    setOffset(0);
  };

  return (
    <div className="flex flex-col gap-4">
      <Card padding="sm" className="flex flex-col gap-3">
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-2.5 items-end">
          <div className="xl:col-span-2">
            <Input
              aria-label="Search security events"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder={trSearchPlaceholder}
              leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
            />
          </div>

          <Select
            aria-label="Filter by source"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All sources</option>
            <option value="mobile">Mobile</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="rag">RAG</option>
            <option value="tool_gateway">Tool Gateway</option>
          </Select>

          <Select
            aria-label="Filter by severity"
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
            <option value="NONE">NONE</option>
          </Select>

          <Select
            aria-label="Filter by attack type"
            value={attackType}
            onChange={(e) => {
              setAttackType(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All attack types</option>
            {attackOptions.map((opt) => (
              <option key={opt} value={opt}>
                {formatSecurityToken(opt)}
              </option>
            ))}
          </Select>

          <Select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {statusOptions.map((opt) => (
              <option key={opt} value={opt}>
                {formatSecurityToken(opt)}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
          <span className="tabular-nums">
            {total.toLocaleString('en-IN')} <Tr text="production security events" />
          </span>
          {hasFilters ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={resetFilters}
              icon={<RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />}
            >
              <Tr text="Clear filters" />
            </Button>
          ) : null}
        </div>
      </Card>

      {eventsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(eventsQuery.error, 'Unable to load live security events')}
          onRetry={() => void eventsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {eventsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={6} />
          </div>
        ) : events.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<ShieldCheck className="w-6 h-6" strokeWidth={1.75} />}
              title="No production security events found"
              description={
                hasFilters
                  ? 'Try clearing or widening your search and filter criteria.'
                  : 'Real scanned events will appear here automatically. Isolated sandbox tests are never shown in this table.'
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 whitespace-nowrap"><Tr text="Event ID" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Timestamp" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Input Source" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Grievance ID" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Attack Type" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Severity" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Blocked Action" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Authenticated Role" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Processing Status" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Policy Version" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Details" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {events.map((ev) => (
                  <tr key={ev.event_id} className="hover:bg-raised transition-colors">
                    <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                      {ev.event_id}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstShort(ev.created_at)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip label={formatSourceLabel(ev.input_source)} tone="neutral" />
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] whitespace-nowrap">
                      {ev.grievance_id ? (
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(ev.grievance_id)}`}
                          className="text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                        >
                          {ev.grievance_id}
                        </Link>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-ink min-w-[140px]">
                      {ev.attack_types.length > 0
                        ? ev.attack_types.map(formatSecurityToken).join(', ')
                        : '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip label={ev.severity} tone={severityTone(ev.severity)} />
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink max-w-[200px] truncate" title={ev.blocked_actions.join(', ')}>
                      {ev.blocked_actions.length > 0 ? ev.blocked_actions.join(', ') : '—'}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {ev.authenticated_role || ev.role_before || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatSecurityToken(ev.processing_status)}
                        tone={processingStatusTone(ev.processing_status)}
                      />
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {ev.policy_version || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => onViewEvent(ev)}
                        icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} />}
                      >
                        <Tr text="View Details" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {total > PAGE_LIMIT ? (
          <div className="px-4 py-3 hairline-t flex items-center justify-between gap-2 text-[12px] text-muted">
            <span className="tabular-nums">
              {offset + 1}–{Math.min(offset + events.length, total)} / {total}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
                icon={<ChevronLeft className="w-4 h-4" strokeWidth={1.75} />}
              >
                <Tr text="Previous" />
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={nextOffset === null}
                onClick={() => {
                  if (nextOffset !== null) setOffset(nextOffset);
                }}
                icon={<ChevronRight className="w-4 h-4" strokeWidth={1.75} />}
              >
                <Tr text="Next" />
              </Button>
            </div>
          </div>
        ) : null}
      </Card>
    </div>
  );
};
