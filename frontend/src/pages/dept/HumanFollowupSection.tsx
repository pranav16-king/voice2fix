import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ClipboardEdit, PhoneCall, UserCheck } from 'lucide-react';
import { toast } from 'sonner';
import {
  connectivityStatusTone,
  fetchDepartmentFollowups,
  formatTokenLabel,
  resolveConnectivityEscalation,
  type ConnectivityEscalation,
} from '../../api/connectivity';
import { getApiErrorMessage } from '../../api/client';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import {
  Button,
  Card,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
} from '../../components/ui/Primitives';

const OUTCOME_OPTIONS = [
  { value: 'CONTACTED', label: 'Contacted citizen' },
  { value: 'RESOLVED', label: 'Resolved' },
  { value: 'UNREACHABLE', label: 'Citizen unreachable' },
  { value: 'REOPENED', label: 'Reopened for action' },
  { value: 'NO_FURTHER_ACTION', label: 'No further action' },
];

export interface HumanFollowupSectionProps {
  onSelectTicket?: (ticketId: string) => void;
}

export const HumanFollowupSection: React.FC<HumanFollowupSectionProps> = ({
  onSelectTicket,
}) => {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ConnectivityEscalation | null>(null);
  const [outcome, setOutcome] = useState('CONTACTED');
  const [notes, setNotes] = useState('');
  const [notesError, setNotesError] = useState('');

  const trModalTitle = useTr('Record Follow-up Notes & Outcome');
  const trOutcomeLabel = useTr('Outcome');
  const trNotesLabel = useTr('Officer notes');
  const trNotesPlaceholder = useTr('Record citizen contact result and any required field action...');

  const followupsQuery = useQuery({
    queryKey: ['dept', 'followups'],
    queryFn: () => fetchDepartmentFollowups(),
    staleTime: 15_000,
    retry: 1,
  });

  const resolveMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { notes: string; outcome: string } }) =>
      resolveConnectivityEscalation(id, payload),
    onSuccess: () => {
      toast.success('Follow-up outcome saved.');
      setSelected(null);
      setNotes('');
      setNotesError('');
      void queryClient.invalidateQueries({ queryKey: ['dept', 'followups'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'connectivity'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to save follow-up outcome'));
    },
  });

  const openModal = (item: ConnectivityEscalation) => {
    setSelected(item);
    setOutcome(item.outcome || 'CONTACTED');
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

  const escalations = followupsQuery.data?.escalations ?? [];
  const total =
    followupsQuery.data?.total_escalations ??
    followupsQuery.data?.total ??
    escalations.length;

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 hairline-b">
        <div className="flex items-center gap-2">
          <PhoneCall className="w-4 h-4 text-ink shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <div>
            <h2 className="text-[15px] font-semibold text-ink">
              <Tr text="Human Follow-up Queue" />
            </h2>
            <p className="text-[12px] text-muted">
              <Tr text="Escalated citizen follow-ups assigned to your department." />
            </p>
          </div>
        </div>
        <StatusChip label={`${total} assigned`} tone={total > 0 ? 'warning' : 'neutral'} />
      </div>

      {followupsQuery.isLoading ? (
        <SkeletonCard lines={4} />
      ) : followupsQuery.error ? (
        <div
          role="alert"
          className="rounded-[8px] border border-block bg-block-bg p-3 flex flex-wrap items-center justify-between gap-2 text-[13px] text-block"
        >
          <span className="inline-flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{getApiErrorMessage(followupsQuery.error, 'Unable to load department follow-ups')}</span>
          </span>
          <Button variant="secondary" size="sm" onClick={() => void followupsQuery.refetch()}>
            <Tr text="Retry" />
          </Button>
        </div>
      ) : escalations.length === 0 ? (
        <div className="py-8 px-4 flex flex-col items-center text-center gap-2 rounded-[10px] border border-line bg-raised">
          <UserCheck className="w-6 h-6 text-muted" strokeWidth={1.75} aria-hidden="true" />
          <p className="text-[14px] font-semibold text-ink">
            <Tr text="No human follow-ups assigned" />
          </p>
          <p className="text-[12px] text-muted max-w-[400px]">
            <Tr text="When a citizen grievance requires direct officer outreach after stalled reminders or delivery failures, it will appear here." />
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
              <tr>
                <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Escalation ID" /></th>
                <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Ticket ID" /></th>
                <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Priority" /></th>
                <th className="px-3 py-2.5 min-w-[180px]"><Tr text="Reason" /></th>
                <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Citizen Response" /></th>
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
                      onSelectTicket ? (
                        <button
                          type="button"
                          onClick={() => onSelectTicket(esc.ticket_id!)}
                          className="text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80 cursor-pointer"
                        >
                          {esc.ticket_id}
                        </button>
                      ) : (
                        <span className="text-ink">{esc.ticket_id}</span>
                      )
                    ) : (
                      <span className="text-muted">—</span>
                    )}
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
                    {esc.notes ? (
                      <div className="text-[11px] text-muted mt-1">{esc.notes}</div>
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
                      <Tr text={esc.status.toUpperCase() === 'RESOLVED' ? 'Update Notes' : 'Record Outcome'} />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={trModalTitle}
        subtitle={selected?.escalation_id}
      >
        {selected ? (
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="rounded-[8px] border border-line bg-raised p-3 text-[12px] text-muted">
              <strong className="text-ink"><Tr text="Reason" />:</strong> {selected.reason || '—'}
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
    </Card>
  );
};
