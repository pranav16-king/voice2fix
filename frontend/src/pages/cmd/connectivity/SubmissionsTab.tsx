import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';
import {
  connectivityStatusTone,
  fetchConnectivitySubmissions,
  formatTokenLabel,
  type RetryHistoryEntry,
  type SubmissionFilterStatus,
} from '../../../api/connectivity';
import { getApiErrorMessage } from '../../../api/client';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import { Card, SkeletonCard, StatusChip } from '../../../components/ui/Primitives';

const STATUS_FILTERS: Array<{ value: SubmissionFilterStatus; label: string }> = [
  { value: '', label: 'All' },
  { value: 'PENDING', label: 'PENDING' },
  { value: 'FAILED', label: 'FAILED' },
  { value: 'RETRYING', label: 'RETRYING' },
  { value: 'SYNCED', label: 'SYNCED' },
  { value: 'ALREADY_SUBMITTED', label: 'ALREADY_SUBMITTED' },
  { value: 'CONFLICT', label: 'CONFLICT' },
];

function renderRetryEntry(entry: RetryHistoryEntry | string, idx: number): React.ReactNode {
  if (typeof entry === 'string') {
    return (
      <li key={idx} className="text-[12px] font-mono-code text-ink">
        {entry}
      </li>
    );
  }
  const ts = entry.timestamp || entry.at;
  const label = entry.status || entry.outcome || 'Attempt';
  const detail = entry.error || entry.detail;
  return (
    <li
      key={idx}
      className="flex flex-wrap items-center gap-2 text-[12px] py-1 border-b border-line last:border-b-0"
    >
      <span className="font-mono-code font-semibold text-muted tabular-nums">
        #{entry.attempt ?? idx + 1}
      </span>
      <span className="font-mono-code text-muted whitespace-nowrap">
        {formatIstShort(ts)}
      </span>
      <StatusChip label={formatTokenLabel(label)} tone={connectivityStatusTone(label)} />
      {detail ? <span className="text-ink break-words">{detail}</span> : null}
    </li>
  );
}

export const SubmissionsTab: React.FC = () => {
  const [statusFilter, setStatusFilter] = useState<SubmissionFilterStatus>('');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const submissionsQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'submissions', statusFilter],
    queryFn: () => fetchConnectivitySubmissions(statusFilter),
    staleTime: 10_000,
    retry: 1,
  });

  const submissions = submissionsQuery.data?.submissions ?? [];
  const total = submissionsQuery.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <Card padding="sm" className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter submissions by status">
          {STATUS_FILTERS.map((opt) => {
            const active = statusFilter === opt.value;
            return (
              <button
                key={opt.value || 'ALL'}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setStatusFilter(opt.value);
                  setExpandedId(null);
                }}
                className={`h-8 px-2.5 rounded-[6px] text-[12px] font-semibold font-mono-code border transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'bg-accent text-on-accent border-transparent'
                    : 'bg-surface text-muted border-line hover:bg-raised hover:text-ink'
                }`}
              >
                {opt.value ? opt.label : <Tr text={opt.label} />}
              </button>
            );
          })}
        </div>
        <span className="text-[12px] text-muted font-mono-code tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="submissions" />
        </span>
      </Card>

      {submissionsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(submissionsQuery.error, 'Unable to load submission recovery queue')}
          onRetry={() => void submissionsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {submissionsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={5} />
          </div>
        ) : submissions.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<RefreshCw className="w-6 h-6" strokeWidth={1.75} />}
              title="No submission recovery records found"
              description={
                statusFilter
                  ? 'Try switching to All statuses to view other tracked submissions.'
                  : 'Queued, retried, and deduplicated grievance submissions will appear here.'
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 py-2.5 w-10" aria-label="Expand retry history" />
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Submission ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Draft ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Source" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Idempotency Key" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Attempts" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Last Attempt" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Status" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Ticket ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Duplicate Prevented" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {submissions.map((sub) => {
                  const isOpen = expandedId === sub.submission_id;
                  const history = sub.retry_history ?? [];
                  return (
                    <React.Fragment key={sub.submission_id}>
                      <tr className="hover:bg-raised transition-colors">
                        <td className="px-3 py-2.5">
                          <button
                            type="button"
                            aria-expanded={isOpen}
                            aria-label={`Toggle retry history for ${sub.submission_id}`}
                            onClick={() =>
                              setExpandedId(isOpen ? null : sub.submission_id)
                            }
                            className="w-7 h-7 rounded-[6px] inline-flex items-center justify-center hover:bg-surface text-muted cursor-pointer"
                          >
                            {isOpen ? (
                              <ChevronDown className="w-4 h-4" strokeWidth={1.75} />
                            ) : (
                              <ChevronRight className="w-4 h-4" strokeWidth={1.75} />
                            )}
                          </button>
                        </td>
                        <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                          {sub.submission_id}
                        </td>
                        <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                          {sub.draft_id || '—'}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <StatusChip label={formatTokenLabel(sub.source)} tone="neutral" />
                        </td>
                        <td
                          className="px-3 py-2.5 font-mono-code text-[12px] text-muted max-w-[180px] truncate"
                          title={sub.idempotency_key ?? undefined}
                        >
                          {sub.idempotency_key || '—'}
                        </td>
                        <td className="px-3 py-2.5 font-mono-code tabular-nums text-ink whitespace-nowrap">
                          {sub.attempt_count}
                        </td>
                        <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                          {formatIstShort(sub.last_attempt_at)}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <StatusChip
                            label={sub.status}
                            tone={connectivityStatusTone(sub.status)}
                          />
                        </td>
                        <td className="px-3 py-2.5 font-mono-code text-[12px] whitespace-nowrap">
                          {sub.ticket_id ? (
                            <Link
                              to={`/cmd/cases/${encodeURIComponent(sub.ticket_id)}`}
                              className="text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                            >
                              {sub.ticket_id}
                            </Link>
                          ) : (
                            <span className="text-muted">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <StatusChip
                            label={sub.duplicate_prevented ? 'Yes' : 'No'}
                            tone={sub.duplicate_prevented ? 'success' : 'neutral'}
                          />
                        </td>
                      </tr>
                      {isOpen ? (
                        <tr className="bg-raised">
                          <td colSpan={10} className="px-6 py-3">
                            <div className="text-[12px] font-semibold text-ink mb-2">
                              <Tr text="Retry History" />
                            </div>
                            {history.length === 0 ? (
                              <p className="text-[12px] text-muted">
                                <Tr text="No retry attempts recorded for this submission." />
                              </p>
                            ) : (
                              <ul className="list-none m-0 p-0 flex flex-col gap-1">
                                {history.map((entry, idx) => renderRetryEntry(entry, idx))}
                              </ul>
                            )}
                          </td>
                        </tr>
                      ) : null}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
