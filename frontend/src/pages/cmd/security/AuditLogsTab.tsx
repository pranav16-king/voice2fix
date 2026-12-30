import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  ChevronLeft,
  ChevronRight,
  ScrollText,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import {
  fetchSecurityAuditLogs,
  fetchPlatformAuditIntegrity,
  type SecurityAuditScope,
} from '../../../api/security';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstTimestamp } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  SkeletonCard,
  StatusChip,
} from '../../../components/ui/Primitives';
import { authResultTone, formatSecurityToken } from './shared';
import { useAuthStore } from '../../../store/auth';

const PAGE_LIMIT = 20;

const SCOPES: Array<{ id: SecurityAuditScope; label: string }> = [
  { id: 'production', label: 'Production' },
  { id: 'sandbox', label: 'Sandbox' },
  { id: 'all', label: 'All' },
];

export const AuditLogsTab: React.FC = () => {
  const { user } = useAuthStore();
  const [scope, setScope] = useState<SecurityAuditScope>('production');
  const [search, setSearch] = useState('');
  const [offset, setOffset] = useState(0);

  const trSearchPlaceholder = useTr('Search actor, action, tool, event ID, reasoning...');

  const logsQuery = useQuery({
    queryKey: ['cmd', 'security', 'audit', scope, search, offset],
    queryFn: () =>
      fetchSecurityAuditLogs({
        scope,
        q: search,
        offset,
        limit: PAGE_LIMIT,
      }),
    staleTime: 10_000,
    retry: 1,
  });
  const integrityCheck = useMutation({ mutationFn: fetchPlatformAuditIntegrity });

  const logs = logsQuery.data?.logs ?? [];
  const total = logsQuery.data?.total ?? 0;
  const nextOffset = logsQuery.data?.next_offset ?? null;

  return (
    <div className="flex flex-col gap-4">
      <Card padding="sm" className="flex flex-col gap-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Security audit scope"
              className="inline-flex items-center p-1 rounded-[8px] bg-raised border border-line gap-1"
            >
              {SCOPES.map((item) => {
                const active = scope === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setScope(item.id);
                      setOffset(0);
                    }}
                    className={`h-8 px-3 rounded-[6px] text-[12px] font-semibold cursor-pointer transition-colors ${
                      active
                        ? 'bg-accent text-on-accent'
                        : 'bg-transparent text-muted hover:text-ink'
                    }`}
                  >
                    <Tr text={item.label} />
                  </button>
                );
              })}
            </div>
            <span className="text-[12px] text-muted">
              <Tr text="Sandbox records remain strictly isolated from production security metrics." />
            </span>
          </div>

          <div className="flex flex-col sm:flex-row gap-2 w-full lg:w-auto">
            {user?.role === 'admin' && (
              <Button
                variant="secondary"
                size="sm"
                loading={integrityCheck.isPending}
                onClick={() => integrityCheck.mutate()}
                icon={<ShieldCheck className="w-4 h-4" />}
              >
                Verify platform audit chain
              </Button>
            )}
            <div className="w-full lg:w-[360px]">
            <Input
              aria-label="Search security audit logs"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder={trSearchPlaceholder}
              leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
              rightElement={
                search ? (
                  <button
                    type="button"
                    aria-label="Clear search"
                    onClick={() => {
                      setSearch('');
                      setOffset(0);
                    }}
                    className="text-muted hover:text-ink cursor-pointer"
                  >
                    <X className="w-4 h-4" strokeWidth={1.75} />
                  </button>
                ) : null
              }
            />
            </div>
          </div>
        </div>

        {integrityCheck.data && (
          <div role="status" className="text-[12px] text-ink rounded border border-line p-2">
            Platform action audit chain: <strong>{integrityCheck.data.status}</strong> ·{' '}
            {integrityCheck.data.checked_count.toLocaleString('en-IN')} entries checked
            {!integrityCheck.data.valid && integrityCheck.data.first_invalid_audit_id && (
              <> · first issue {integrityCheck.data.first_invalid_audit_id} ({integrityCheck.data.reason})</>
            )}
          </div>
        )}
        {integrityCheck.error && (
          <p className="text-[12px] text-block" role="alert">
            Could not verify platform audit chain. This check is restricted to administrators.
          </p>
        )}

        <div className="text-[12px] text-muted tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="audit records" /> ({scope})
        </div>
      </Card>

      {logsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(logsQuery.error, 'Unable to load security audit logs')}
          onRetry={() => void logsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {logsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={6} />
          </div>
        ) : logs.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<ScrollText className="w-6 h-6" strokeWidth={1.75} />}
              title="No security audit logs available"
              description={
                scope === 'production'
                  ? 'No production security decisions match the current filter.'
                  : scope === 'sandbox'
                    ? 'No sandbox audit records logged yet. Run a test in AI Safety Sandbox.'
                    : 'No audit records match the current search.'
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 whitespace-nowrap"><Tr text="Timestamp" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Scope" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Actor" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Role" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Action" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Tool" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Authorization Result" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Identity Masking" /></th>
                  <th className="px-3 whitespace-nowrap"><Tr text="Policy Version" /></th>
                  <th className="px-3"><Tr text="Reasoning" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {logs.map((log) => (
                  <tr key={log.log_id} className="hover:bg-raised transition-colors">
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstTimestamp(log.timestamp)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={log.scope === 'sandbox' ? 'SANDBOX' : 'PRODUCTION'}
                        tone={log.scope === 'sandbox' ? 'warning' : 'success'}
                      />
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {log.actor}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {log.authenticated_role || '—'}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] font-semibold text-ink whitespace-nowrap">
                      {log.action}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {log.tool || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatSecurityToken(log.authorization_result)}
                        tone={authResultTone(log.authorization_result)}
                      />
                    </td>
                    <td className="px-3 py-2.5 text-[12px] text-ink whitespace-nowrap">
                      {formatSecurityToken(log.identity_masking_status)}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {log.policy_version || '—'}
                    </td>
                    <td className="px-3 py-2.5 max-w-[340px]">
                      <p className="text-[12px] leading-5 text-ink break-words">
                        {log.reasoning}
                      </p>
                      {(log.event_id || log.trace_id) ? (
                        <div className="font-mono-code text-[11px] text-muted mt-0.5">
                          {log.event_id ? `event: ${log.event_id}` : ''}
                          {log.event_id && log.trace_id ? ' · ' : ''}
                          {log.trace_id ? `trace: ${log.trace_id}` : ''}
                        </div>
                      ) : null}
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
              {offset + 1}–{Math.min(offset + logs.length, total)} / {total}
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
