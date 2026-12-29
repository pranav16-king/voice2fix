import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Eye, FileText, ShieldCheck } from 'lucide-react';
import {
  connectivityStatusTone,
  fetchConnectivityDrafts,
  formatTokenLabel,
  type ConnectivityDraft,
} from '../../../api/connectivity';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Modal,
  SkeletonCard,
  StatusChip,
} from '../../../components/ui/Primitives';

export const DraftsTab: React.FC = () => {
  const [selected, setSelected] = useState<ConnectivityDraft | null>(null);
  const trModalTitle = useTr('Draft Details (Read-only)');

  const draftsQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'drafts'],
    queryFn: fetchConnectivityDrafts,
    staleTime: 10_000,
    retry: 1,
  });

  const drafts = draftsQuery.data?.drafts ?? [];
  const total = draftsQuery.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-surface text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <Tr text="Read-only view of server-synced drafts. Staff cannot submit or alter grievances on a citizen's behalf." />
        </span>
        <span className="font-mono-code tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="drafts" />
        </span>
      </div>

      {draftsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(draftsQuery.error, 'Unable to load saved drafts')}
          onRetry={() => void draftsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {draftsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={5} />
          </div>
        ) : drafts.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FileText className="w-6 h-6" strokeWidth={1.75} />}
              title="No server-synced drafts found"
              description="Incomplete drafts synced from citizen apps or WhatsApp will appear here. Device-only offline drafts remain private on the phone until synced."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Draft ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Citizen" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Source" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Category" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Missing Fields" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Last Activity" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Status" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Reminder" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Action" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {drafts.map((draft) => (
                  <tr key={draft.draft_id} className="hover:bg-raised transition-colors">
                    <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                      {draft.draft_id}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                      {draft.citizen_masked || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip label={formatTokenLabel(draft.source)} tone="neutral" />
                    </td>
                    <td className="px-3 py-2.5 text-ink whitespace-nowrap">
                      {draft.category || '—'}
                    </td>
                    <td className="px-3 py-2.5 text-ink min-w-[140px]">
                      {draft.missing_fields.length > 0
                        ? draft.missing_fields.map(formatTokenLabel).join(', ')
                        : '—'}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstShort(draft.last_activity)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatTokenLabel(draft.status)}
                        tone={connectivityStatusTone(draft.status)}
                      />
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {draft.reminder_status ? (
                        <StatusChip
                          label={formatTokenLabel(draft.reminder_status)}
                          tone={connectivityStatusTone(draft.reminder_status)}
                        />
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setSelected(draft)}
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
      </Card>

      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={trModalTitle}
        subtitle={selected?.draft_id}
      >
        {selected ? (
          <div className="flex flex-col gap-4 text-[13px]">
            <div className="rounded-[8px] border border-line bg-raised px-3 py-2 text-[12px] text-muted">
              <Tr text="This draft is read-only. Only the citizen may complete and submit it from their own session." />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Citizen (masked)" /></div>
                <div className="font-mono-code text-ink mt-1">{selected.citizen_masked || '—'}</div>
              </div>
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Source" /></div>
                <div className="text-ink mt-1">{formatTokenLabel(selected.source)}</div>
              </div>
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Category" /></div>
                <div className="text-ink mt-1">{selected.category || '—'}</div>
              </div>
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Last Activity" /></div>
                <div className="font-mono-code text-ink mt-1">{formatIstShort(selected.last_activity)}</div>
              </div>
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Status" /></div>
                <div className="mt-1">
                  <StatusChip
                    label={formatTokenLabel(selected.status)}
                    tone={connectivityStatusTone(selected.status)}
                  />
                </div>
              </div>
              <div className="rounded-[8px] border border-line bg-raised p-2.5">
                <div className="text-[11px] font-semibold text-muted"><Tr text="Reminder Status" /></div>
                <div className="mt-1">
                  {selected.reminder_status ? (
                    <StatusChip
                      label={formatTokenLabel(selected.reminder_status)}
                      tone={connectivityStatusTone(selected.reminder_status)}
                    />
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="text-[12px] font-semibold text-muted"><Tr text="Missing Fields" /></div>
              {selected.missing_fields.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {selected.missing_fields.map((field) => (
                    <span
                      key={field}
                      className="px-2 py-0.5 rounded-[6px] border border-ask/25 bg-ask-bg text-ask text-[12px] font-medium"
                    >
                      {formatTokenLabel(field)}
                    </span>
                  ))}
                </div>
              ) : (
                <span className="text-muted">—</span>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="text-[12px] font-semibold text-muted"><Tr text="Draft Description" /></div>
              <div className="rounded-[8px] border border-line bg-raised p-3 text-ink whitespace-pre-wrap leading-5">
                {selected.description || '—'}
              </div>
            </div>

            <div className="flex justify-end pt-2 hairline-t">
              <Button variant="secondary" size="sm" onClick={() => setSelected(null)}>
                <Tr text="Close" />
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
};
