import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Ban,
  BellRing,
  ExternalLink,
  MessageSquareMore,
  UserPlus,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  cancelFollowup,
  connectivityStatusTone,
  escalateFollowup,
  fetchConnectivityFollowups,
  formatTokenLabel,
  sendFollowupReminder,
  type ConnectivityFollowup,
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
  Textarea,
} from '../../../components/ui/Primitives';

const TERMINAL_STATUSES = new Set(['ANSWERED', 'CANCELLED', 'CANCELED', 'COMPLETED', 'RESOLVED', 'CLOSED']);

export const FollowupsTab: React.FC = () => {
  const queryClient = useQueryClient();
  const [cancelTarget, setCancelTarget] = useState<ConnectivityFollowup | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelError, setCancelError] = useState('');

  const trCancelTitle = useTr('Cancel Follow-up');
  const trReasonLabel = useTr('Cancellation reason');
  const trReasonPlaceholder = useTr('Explain why this citizen follow-up is being cancelled...');

  const followupsQuery = useQuery({
    queryKey: ['cmd', 'connectivity', 'followups'],
    queryFn: fetchConnectivityFollowups,
    staleTime: 10_000,
    retry: 1,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['cmd', 'connectivity'] });
  };

  const remindMutation = useMutation({
    mutationFn: (id: string) => sendFollowupReminder(id),
    onSuccess: (res) => {
      const result = res as { followup?: { status?: string; last_delivery_error?: string | null } } | null;
      if (result?.followup?.status === 'DELIVERY_FAILED') {
        const err = result.followup.last_delivery_error || 'Delivery provider rejected the message.';
        toast.error(`Reminder delivery failed: ${err}`);
      } else {
        toast.success('Follow-up reminder queued.');
      }
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to send reminder'));
    },
  });

  const escalateMutation = useMutation({
    mutationFn: (id: string) => escalateFollowup(id),
    onSuccess: () => {
      toast.success('Assigned to human follow-up queue.');
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to escalate follow-up'));
    },
  });

  const cancelMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => cancelFollowup(id, reason),
    onSuccess: () => {
      toast.success('Follow-up cancelled.');
      setCancelTarget(null);
      setCancelReason('');
      setCancelError('');
      invalidateAll();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to cancel follow-up'));
    },
  });

  const handleConfirmCancel = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = cancelReason.trim();
    if (!trimmed) {
      setCancelError('A reason is required to cancel a follow-up.');
      return;
    }
    if (!cancelTarget) return;
    setCancelError('');
    cancelMutation.mutate({ id: cancelTarget.followup_id, reason: trimmed });
  };

  const followups = followupsQuery.data?.followups ?? [];
  const total = followupsQuery.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-surface text-[12px] text-muted">
        <span>
          <Tr text="Track pending citizen clarification questions, reminders, and escalations." />
        </span>
        <span className="font-mono-code tabular-nums">
          {total.toLocaleString('en-IN')} <Tr text="follow-ups" />
        </span>
      </div>

      {followupsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(followupsQuery.error, 'Unable to load citizen follow-ups')}
          onRetry={() => void followupsQuery.refetch()}
        />
      ) : null}

      <Card padding="none" className="overflow-hidden">
        {followupsQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={5} />
          </div>
        ) : followups.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<MessageSquareMore className="w-6 h-6" strokeWidth={1.75} />}
              title="No active citizen follow-ups"
              description="Pending clarification questions and resolution feedback checks awaiting citizen responses will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="bg-raised text-muted hairline-b text-[12px] font-semibold">
                <tr>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Follow-up ID" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Reference" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Category" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Source" /></th>
                  <th className="px-3 py-2.5 min-w-[200px]"><Tr text="Question" /></th>
                  <th className="px-3 py-2.5 min-w-[140px]"><Tr text="Last Response" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Waiting" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Reminders" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Next Reminder" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Urgency" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Status" /></th>
                  <th className="px-3 py-2.5 whitespace-nowrap"><Tr text="Actions" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {followups.map((item) => {
                  const upperStatus = (item.status ?? '').toUpperCase();
                  const isTerminal = TERMINAL_STATUSES.has(upperStatus);
                  const isEscalated = upperStatus === 'ESCALATED';
                  const reminderLimitReached =
                    item.max_reminders != null && item.reminder_count >= item.max_reminders;
                  return (
                    <tr key={item.followup_id} className="hover:bg-raised transition-colors align-top">
                      <td className="px-3 py-2.5 font-mono-code font-semibold text-ink whitespace-nowrap">
                        {item.followup_id}
                      </td>
                      <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                        <div>{item.reference_id || item.ticket_id || item.draft_id || '—'}</div>
                        {item.ticket_id && item.reference_id && item.reference_id !== item.ticket_id ? (
                          <div className="text-[11px]">{item.ticket_id}</div>
                        ) : null}
                      </td>
                      <td className="px-3 py-2.5 text-ink whitespace-nowrap">
                        {item.category || '—'}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <StatusChip label={formatTokenLabel(item.source)} tone="neutral" />
                      </td>
                      <td className="px-3 py-2.5 text-ink">{item.question_text || '—'}</td>
                      <td className="px-3 py-2.5 text-muted">
                        {item.last_citizen_response || '—'}
                      </td>
                      <td className="px-3 py-2.5 font-mono-code text-[12px] text-ink whitespace-nowrap">
                        {item.waiting_duration || '—'}
                      </td>
                      <td className="px-3 py-2.5 font-mono-code tabular-nums text-ink whitespace-nowrap">
                        {item.max_reminders != null
                          ? `${item.reminder_count}/${item.max_reminders}`
                          : item.reminder_count}
                      </td>
                      <td className="px-3 py-2.5 font-mono-code text-[12px] text-muted whitespace-nowrap">
                        {formatIstShort(item.next_reminder_at)}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <StatusChip
                          label={formatTokenLabel(item.urgency)}
                          tone={connectivityStatusTone(item.urgency)}
                        />
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <StatusChip
                          label={formatTokenLabel(item.status)}
                          tone={connectivityStatusTone(item.status)}
                        />
                        {item.last_delivery_error ? (
                          <div className="text-[11px] text-block mt-1 max-w-[160px] truncate" title={item.last_delivery_error}>
                            {item.last_delivery_error}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap items-center gap-1.5 min-w-[260px]">
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={isTerminal || reminderLimitReached || remindMutation.isPending}
                            loading={
                              remindMutation.isPending &&
                              remindMutation.variables === item.followup_id
                            }
                            onClick={() => remindMutation.mutate(item.followup_id)}
                            icon={<BellRing className="w-3.5 h-3.5" strokeWidth={1.75} />}
                          >
                            <Tr text="Send Reminder" />
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={isTerminal || isEscalated || escalateMutation.isPending}
                            loading={
                              escalateMutation.isPending &&
                              escalateMutation.variables === item.followup_id
                            }
                            onClick={() => escalateMutation.mutate(item.followup_id)}
                            icon={<UserPlus className="w-3.5 h-3.5" strokeWidth={1.75} />}
                          >
                            <Tr text="Assign Human Follow-up" />
                          </Button>
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={isTerminal}
                            onClick={() => {
                              setCancelTarget(item);
                              setCancelReason('');
                              setCancelError('');
                            }}
                            icon={<Ban className="w-3.5 h-3.5" strokeWidth={1.75} />}
                          >
                            <Tr text="Cancel Follow-up" />
                          </Button>
                          {item.ticket_id ? (
                            <Link
                              to={`/cmd/cases/${encodeURIComponent(item.ticket_id)}`}
                              className="inline-flex items-center gap-1.5 h-9 px-3 rounded-[8px] border border-line bg-surface hover:bg-raised text-[13px] font-semibold text-ink whitespace-nowrap"
                            >
                              <ExternalLink className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                              <Tr text="View Grievance" />
                            </Link>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal
        open={cancelTarget !== null}
        onClose={() => setCancelTarget(null)}
        title={trCancelTitle}
        subtitle={cancelTarget?.followup_id}
      >
        <form onSubmit={handleConfirmCancel} className="flex flex-col gap-4">
          <p className="text-[13px] text-muted">
            <Tr text="Stopping automated reminders will be logged in the connectivity audit history." />
          </p>
          <Textarea
            label={trReasonLabel}
            value={cancelReason}
            onChange={(e) => {
              setCancelReason(e.target.value);
              if (cancelError) setCancelError('');
            }}
            placeholder={trReasonPlaceholder}
            error={cancelError}
            required
          />
          <div className="flex items-center justify-end gap-2 pt-2 hairline-t">
            <Button variant="secondary" size="sm" onClick={() => setCancelTarget(null)}>
              <Tr text="Keep Follow-up" />
            </Button>
            <Button
              type="submit"
              variant="danger"
              size="sm"
              loading={cancelMutation.isPending}
            >
              <Tr text="Confirm Cancel" />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
