import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardEdit, UserCheck } from 'lucide-react';
import { toast } from 'sonner';
import {
  connectivityStatusTone,
  fetchConnectivityEscalations,
  formatTokenLabel,
  resolveConnectivityEscalation,
  type ConnectivityEscalation,
} from '../../../api/connectivity';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstShort } from '../../../utils/formatters';
import { EmptyState, ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
} from '../../../components/ui/Primitives';

const OUTCOME_OPTIONS = [
  { value: 'CONTACTED', label: 'Contacted citizen' },
  { value: 'RESOLVED', label: 'Resolved' },
  { value: 'UNREACHABLE', label: 'Citizen unreachable' },
  { value: 'REOPENED', label: 'Reopened for action' },
  { value: 'NO_FURTHER_ACTION', label: 'No further action' },
];

export const EscalationsTab: React.FC = () => {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ConnectivityEscalation | null>(null);
  const [outcome, setOutcome] = useState('RESOLVED');
  const [notes, setNotes] = useState('');
  const [notesError, setNotesError] = useState('');

  const trModalTitle = useTr('Record Human Follow-up Outcome');
  const trOutcomeLabel = useTr('Outcome');
  const trNotesLabel = useTr('Officer follow-up notes');
  const trNotesPlaceholder = useTr('Summarize outreach attempt, citizen response, and next steps...');

  const escalationsQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'escalations'],
    queryFn: fetchConnectivityEscalations,
    staleTime: 10_000,
    retry: 1,
  });

  const resolveMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { notes: string; outcome: string } }) =>
      resolveConnectivityEscalation(id, payload),
    onSuccess: () => {
      toast.success('Escalation follow-up recorded.');
      setSelected(null);
      setNotes('');
      setNotesError('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'connectivity'] });
      void queryClient.invalidateQueries({ queryKey: ['dept', 'followups'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to record escalation outcome'));
    },
  });

  const openModal = (item: ConnectivityEscalation) => {
    setSelected(item);
    setOutcome(item.outcome || 'RESOLVED');
    setNotes(item.notes || '');
    setNotesError('');
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedNotes = notes.trim();
    if (!trimmedNotes) {
      setNotesError('Follow-up notes are required.');
      return;
    }
    if (!selected) return;
    setNotesError('');
    resolveMutation.mutate({
      id: selected.escalation_id,
      payload: { notes: trimmedNotes, outcome },
    });
  };

  const escalations = escalationsQuery.data?.escalations ?? [];
  const total = escalationsQuery.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-surface text-[12px] text-muted">
        <span>
          <Tr text="Human outreach queue for escalated follow-ups, repeated failures, or urgent citizen cases." />
        </span>
        <span className="font-mono-code tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="escalations" />
        </span>
      </div>

      {escalationsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(escalationsQuery.error, 'Unable to load human escalations')}
          onRetry={() => void escalationsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {escalationsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={5} />
          </div>
        ) : escalations.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<UserCheck className="w-6 h-6" strokeWidth={1.75} />}
              title="No human escalations in queue"
              description="Follow-ups escalated for officer outreach will appear here for resolution tracking."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Escalation ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Ticket ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Draft ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Department" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Priority" /></th>
                  <th className="px-3 py-2.5 min-w-[180px]"><Tr text="Reason" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Citizen Response" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Assigned Officer" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Created" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Status" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Action" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {escalations.map((esc) => (
                  <tr key={esc.escalation_id} className="hover:bg-raised transition-colors align-top">
                    <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                      {esc.escalation_id}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] whitespace-nowrap">
                      {esc.ticket_id ? (
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(esc.ticket_id)}`}
                          className="text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                        >
                          {esc.ticket_id}
                        </Link>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {esc.draft_id || '—'}
                    </td>
                    <td className="px-3 py-2.5 text-ink whitespace-nowrap">
                      {esc.department || '—'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatTokenLabel(esc.priority)}
                        tone={connectivityStatusTone(esc.priority)}
                      />
                    </td>
                    <td className="px-3 py-2.5 text-ink">
                      <div>{esc.reason || '—'}</div>
                      {esc.submission_status_note === 'UNSUBMITTED_DRAFT_ONLY' ? (
                        <div className="mt-1">
                          <StatusChip label="Unsubmitted draft only" tone="warning" />
                        </div>
                      ) : null}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {esc.citizen_response_status ? (
                        <StatusChip
                          label={formatTokenLabel(esc.citizen_response_status)}
                          tone={connectivityStatusTone(esc.citizen_response_status)}
                        />
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {esc.assigned_officer_id || '—'}
                    </td>
                    <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                      {formatIstShort(esc.created_at)}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <StatusChip
                        label={formatTokenLabel(esc.status)}
                        tone={connectivityStatusTone(esc.status)}
                      />
                      {esc.outcome ? (
                        <div className="text-[11px] text-muted mt-1">
                          {formatTokenLabel(esc.outcome)}
                        </div>
                      ) : null}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => openModal(esc)}
                        icon={<ClipboardEdit className="w-3.5 h-3.5" strokeWidth={1.75} />}
                      >
                        <Tr text={esc.status.toUpperCase() === 'RESOLVED' ? 'View Notes' : 'Record Outcome'} />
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
        subtitle={selected?.escalation_id}
      >
        {selected ? (
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="rounded-[8px] border border-line bg-raised p-3 text-[12px] text-muted flex flex-col gap-1">
              <div>
                <strong className="text-ink"><Tr text="Reason" />:</strong> {selected.reason || '—'}
              </div>
              <div>
                <strong className="text-ink"><Tr text="Department" />:</strong> {selected.department || '—'}
              </div>
            </div>

            <Select
              label={trOutcomeLabel}
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
            >
              {OUTCOME_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </Select>

            <Textarea
              label={trNotesLabel}
              value={notes}
              onChange={(e) => {
                setNotes(e.target.value);
                if (notesError) setNotesError('');
              }}
              placeholder={trNotesPlaceholder}
              error={notesError}
              required
            />

            <div className="flex items-center justify-end gap-2 pt-2 hairline-t">
              <Button variant="secondary" size="sm" onClick={() => setSelected(null)}>
                <Tr text="Close" />
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                loading={resolveMutation.isPending}
              >
                <Tr text="Save Outcome" />
              </Button>
            </div>
          </form>
        ) : null}
      </Modal>
    </div>
  );
};
