import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { ScrollText } from 'lucide-react';
import {
  connectivityStatusTone,
  fetchConnectivityAudit,
  formatTokenLabel,
} from '../../../api/connectivity';
import { getApiErrorMessage } from '../../../api/client';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import { Card, SkeletonCard, StatusChip } from '../../../components/ui/Primitives';

export const AuditHistoryTab: React.FC = () => {
  const auditQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'audit'],
    queryFn: fetchConnectivityAudit,
    staleTime: 10_000,
    retry: 1,
  });

  const logs = auditQuery.data?.logs ?? [];
  const total = auditQuery.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-surface text-[12px] text-muted">
        <span>
          <Tr text="Chronological audit trail of draft syncs, deduplication checks, reminders, escalations, and recoveries." />
        </span>
        <span className="font-mono-code tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="events" />
        </span>
      </div>

      {auditQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(auditQuery.error, 'Unable to load connectivity audit history')}
          onRetry={() => void auditQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {auditQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={6} />
          </div>
        ) : logs.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<ScrollText className="w-6 h-6" strokeWidth={1.75} />}
              title="No connectivity audit logs recorded yet"
              description="Sync attempts, reminder deliveries, idempotency hits, and officer escalations will be logged here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Timestamp" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Event Type" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Source" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Actor" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Reference ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Outcome" /></th>
                  <th className="px-3 py-2.5 min-w-[220px]"><Tr text="Detail" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {logs.map((log) => (
                  <tr key={log.log_id} className="hover:bg-raised transition-colors align-top">
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstShort(log.timestamp)}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] font-semibold text-ink whitespace-nowrap">
                      {formatTokenLabel(log.event_type)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {log.source ? (
                        <StatusChip label={formatTokenLabel(log.source)} tone="neutral" />
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {log.actor || '—'}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {log.reference_id || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {log.outcome ? (
                        <StatusChip
                          label={formatTokenLabel(log.outcome)}
                          tone={connectivityStatusTone(log.outcome)}
                        />
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-ink break-words">
                      {log.detail || '—'}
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
