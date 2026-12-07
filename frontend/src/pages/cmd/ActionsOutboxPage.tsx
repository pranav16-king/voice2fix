import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle2,
  Lock,
  Mail,
  MessageSquare,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  Terminal,
  Webhook,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  createWebhookTarget,
  decideApproval,
  fetchApprovals,
  fetchChannelMessages,
  fetchDirectoryDepartments,
  fetchOutbox,
  fetchToolCalls,
  fetchWebhookTargets,
  replayOutboxEvent,
  testWebhookTarget,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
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

type ActionsTab = 'tool_calls' | 'approvals' | 'outbox' | 'targets' | 'channels';

export const ActionsOutboxPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<ActionsTab>('approvals');
  const [channelFilter, setChannelFilter] = useState<string>('ALL');
  const [addTargetOpen, setAddTargetOpen] = useState(false);

  const [targetName, setTargetName] = useState('');
  const [targetDeptId, setTargetDeptId] = useState('');
  const [targetUrl, setTargetUrl] = useState('');
  const [targetEvents, setTargetEvents] = useState(
    'workorder.created,ticket.resolved,alert.escalated,ticket.reopened',
  );

  const trTitle = useTr('Actions & Outbox');
  const trSub = useTr('Tool Gateway ledger, HIGH-risk human approvals, HMAC outbox, and channel console');
  const trTabTools = useTr('Tool Calls Ledger');
  const trTabApprovals = useTr('Approval Requests');
  const trTabOutbox = useTr('Webhook Outbox');
  const trTabTargets = useTr('Webhook Targets');
  const trTabChannels = useTr('Channel Console');
  const trApprove = useTr('Approve');
  const trReject = useTr('Reject');
  const trReplay = useTr('Replay');
  const trAddTarget = useTr('Add Webhook Target');
  const trNoTargetsTitle = useTr('No webhook targets configured');
  const trNoTargetsDesc = useTr('Register n8n, Zapier, or department webhook endpoints.');

  const toolCallsQuery = useQuery({
    queryKey: ['cmd', 'tool-calls'],
    queryFn: () => fetchToolCalls(),
    staleTime: 15_000,
    retry: 1,
  });

  const approvalsQuery = useQuery({
    queryKey: ['cmd', 'approvals'],
    queryFn: () => fetchApprovals(),
    staleTime: 15_000,
    retry: 1,
  });

  const outboxQuery = useQuery({
    queryKey: ['cmd', 'outbox'],
    queryFn: () => fetchOutbox(),
    staleTime: 15_000,
    retry: 1,
  });

  const targetsQuery = useQuery({
    queryKey: ['cmd', 'webhook-targets'],
    queryFn: () => fetchWebhookTargets(),
    staleTime: 30_000,
    retry: 1,
  });

  const channelsQuery = useQuery({
    queryKey: ['cmd', 'channel-messages'],
    queryFn: () => fetchChannelMessages(),
    staleTime: 15_000,
    retry: 1,
  });

  const deptsQuery = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    queryFn: () => fetchDirectoryDepartments(true),
    staleTime: 60_000,
    retry: 1,
  });

  const approvalMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'approve' | 'reject' }) =>
      decideApproval(id, decision),
    onSuccess: (res) => {
      toast.success(res.message);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'approvals'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'tool-calls'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'outbox'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Approval decision failed')),
  });

  const replayMutation = useMutation({
    mutationFn: (eventId: string) => replayOutboxEvent(eventId),
    onSuccess: (res) => {
      toast.success(res.message);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'outbox'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to replay outbox event')),
  });

  const addTargetMutation = useMutation({
    mutationFn: () =>
      createWebhookTarget({
        name: targetName.trim(),
        department_id: targetDeptId || undefined,
        url: targetUrl.trim(),
        events: targetEvents
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        mode: targetUrl.includes('/mock/') ? 'MOCK' : 'LIVE',
      }),
    onSuccess: (created) => {
      toast.success(`Webhook target ${created.name} added`);
      setAddTargetOpen(false);
      setTargetName('');
      setTargetUrl('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'webhook-targets'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Failed to create webhook target')),
  });

  const testTargetMutation = useMutation({
    mutationFn: (id: string) => testWebhookTarget(id),
    onSuccess: (res) => toast.success(res.message),
    onError: (err) => toast.error(getApiErrorMessage(err, 'Webhook test failed')),
  });

  const toolCalls = toolCallsQuery.data ?? [];
  const approvals = approvalsQuery.data ?? [];
  const outbox = outboxQuery.data ?? [];
  const targets = targetsQuery.data ?? [];
  const messages = channelsQuery.data ?? [];

  const pendingApprovalsCount = approvals.filter((a) => a.status === 'PENDING').length;
  const dlqCount = outbox.filter((o) => o.status === 'DLQ' || o.status === 'FAILED').length;

  const filteredMessages =
    channelFilter === 'ALL'
      ? messages
      : messages.filter((m) => m.channel === channelFilter);

  const anyError =
    toolCallsQuery.error ||
    approvalsQuery.error ||
    outboxQuery.error ||
    targetsQuery.error ||
    channelsQuery.error;

  const tabs: Array<{ id: ActionsTab; label: string; count: number; highlight?: boolean }> = [
    { id: 'approvals', label: trTabApprovals, count: pendingApprovalsCount || approvals.length, highlight: pendingApprovalsCount > 0 },
    { id: 'tool_calls', label: trTabTools, count: toolCalls.length },
    { id: 'outbox', label: trTabOutbox, count: outbox.length, highlight: dlqCount > 0 },
    { id: 'targets', label: trTabTargets, count: targets.length },
    { id: 'channels', label: trTabChannels, count: messages.length },
  ];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setAddTargetOpen(true)}
              icon={<Plus className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trAddTarget}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              Refresh
            </Button>
          </>
        }
      />

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load actions & outbox data')}
          onRetry={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
        />
      ) : null}

      {/* Tab Navigation */}
      <div className="flex flex-wrap items-center gap-2" role="tablist">
        {tabs.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.id)}
              style={{
                backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface)',
                color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
              }}
              className="h-9 px-3.5 rounded-[10px] inline-flex items-center gap-2 text-[13px] font-semibold cursor-pointer"
            >
              <span>{tab.label}</span>
              <span
                className="font-mono-code text-[11px] px-1.5 py-0.5 rounded-[6px] tabular-nums"
                style={{
                  backgroundColor: tab.highlight ? 'var(--warning-bg)' : 'var(--surface-alt)',
                  color: tab.highlight ? 'var(--warning)' : 'var(--text)',
                }}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {/* 1. HIGH-Risk Approvals Tab */}
      {activeTab === 'approvals' && (
        <Card>
          <div className="flex items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trTabApprovals}
              </h2>
            </div>
            <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              HIGH-risk actions require explicit human sign-off before execution
            </span>
          </div>

          {approvalsQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : approvals.length === 0 ? (
            <EmptyState
              icon={<ShieldCheck className="w-6 h-6" strokeWidth={1.75} />}
              title="No approval requests queued"
              description="High-risk tool actions (such as bulk alerts or escalations) appear here for human confirmation."
            />
          ) : (
            <div className="flex flex-col gap-3">
              {approvals.map((app) => (
                <div
                  key={app.approval_id}
                  className="rounded-[12px] p-4 flex flex-col gap-3"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono-code text-[13px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                        {app.approval_id}
                      </span>
                      <StatusChip label={app.status} />
                      <span className="font-mono-code text-[12px]" style={{ color: 'var(--text)' }}>
                        {app.tool}
                      </span>
                      {app.ticket_id ? (
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(app.ticket_id)}`}
                          className="font-mono-code text-[12px] underline"
                          style={{ color: 'var(--primary-text)' }}
                        >
                          {app.ticket_id}
                        </Link>
                      ) : null}
                    </div>
                    <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIstShort(app.created_at)}
                    </span>
                  </div>

                  <p className="text-[13px]" style={{ color: 'var(--text)' }}>
                    {app.reasoning}
                  </p>

                  <pre
                    className="rounded-[8px] p-2.5 text-[11px] font-mono-code overflow-x-auto"
                    style={{ backgroundColor: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text-muted)' }}
                  >
                    {JSON.stringify(app.params, null, 2)}
                  </pre>

                  {app.status === 'PENDING' ? (
                    <div className="flex items-center gap-2">
                      <Button
                        size="sm"
                        loading={approvalMutation.isPending}
                        onClick={() =>
                          approvalMutation.mutate({ id: app.approval_id, decision: 'approve' })
                        }
                        icon={<CheckCircle2 className="w-4 h-4" strokeWidth={1.75} />}
                      >
                        {trApprove}
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        loading={approvalMutation.isPending}
                        onClick={() =>
                          approvalMutation.mutate({ id: app.approval_id, decision: 'reject' })
                        }
                        icon={<XCircle className="w-4 h-4" strokeWidth={1.75} />}
                      >
                        {trReject}
                      </Button>
                    </div>
                  ) : app.decided_by ? (
                    <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                      Decided by {app.decided_by}
                      {app.decision_reason ? ` · ${app.decision_reason}` : ''}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* 2. Tool Calls Ledger Tab */}
      {activeTab === 'tool_calls' && (
        <Card padding="none" className="overflow-hidden">
          <div className="px-4 py-3 hairline-b flex items-center gap-2">
            <Terminal className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trTabTools}
            </h2>
          </div>
          {toolCallsQuery.isLoading ? (
            <div className="p-4">
              <SkeletonCard lines={4} />
            </div>
          ) : toolCalls.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={<Terminal className="w-6 h-6" strokeWidth={1.75} />}
                title="No tool calls recorded yet"
                description="All agent and officer tool invocations pass through the Tool Gateway with idempotency keys."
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
                    <th className="px-4"><Tr text="Call ID / Tool" /></th>
                    <th className="px-4"><Tr text="Actor" /></th>
                    <th className="px-4"><Tr text="Risk Tier" /></th>
                    <th className="px-4"><Tr text="Ticket" /></th>
                    <th className="px-4"><Tr text="Status" /></th>
                    <th className="px-4"><Tr text="Timestamp" /></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {toolCalls.map((tc) => (
                    <tr key={tc.call_id}>
                      <td className="px-4 py-3">
                        <div className="font-mono-code text-[12px] font-semibold" style={{ color: 'var(--text)' }}>
                          {tc.tool}
                        </div>
                        <div className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                          {tc.call_id}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <ActorBadge actor={tc.actor} detail={tc.actor_id ?? undefined} />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <StatusChip
                          label={tc.risk_tier}
                          tone={tc.risk_tier === 'HIGH' ? 'danger' : tc.risk_tier === 'MEDIUM' ? 'warning' : 'neutral'}
                        />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {tc.ticket_id ? (
                          <Link
                            to={`/cmd/cases/${encodeURIComponent(tc.ticket_id)}`}
                            className="font-mono-code text-[12px] underline"
                            style={{ color: 'var(--primary-text)' }}
                          >
                            {tc.ticket_id}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <StatusChip label={tc.status} />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        {formatIstShort(tc.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* 3. Signed Webhook Outbox & DLQ Replay Tab */}
      {activeTab === 'outbox' && (
        <Card padding="none" className="overflow-hidden">
          <div className="px-4 py-3 hairline-b flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Send className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trTabOutbox}
              </h2>
            </div>
            <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              HMAC-SHA256 signed payloads · idempotent replay
            </span>
          </div>

          {outboxQuery.isLoading ? (
            <div className="p-4">
              <SkeletonCard lines={4} />
            </div>
          ) : outbox.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={<Send className="w-6 h-6" strokeWidth={1.75} />}
                title="Outbox is clear"
                description="Dispatched workorder.created, ticket.resolved, and alert.escalated events appear here."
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
                    <th className="px-4"><Tr text="Event" /></th>
                    <th className="px-4"><Tr text="Target" /></th>
                    <th className="px-4"><Tr text="Status / Attempts" /></th>
                    <th className="px-4">HTTP</th>
                    <th className="px-4"><Tr text="Actions" /></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {outbox.map((ev) => (
                    <tr key={ev.event_id}>
                      <td className="px-4 py-3">
                        <div className="font-mono-code text-[12px] font-semibold" style={{ color: 'var(--text)' }}>
                          {ev.event_type}
                        </div>
                        <div className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                          {ev.event_id}
                        </div>
                      </td>
                      <td className="px-4 py-3 max-w-[260px]">
                        <div className="text-[12px] truncate" style={{ color: 'var(--text)' }}>
                          {ev.target_url || ev.channel}
                        </div>
                        <div className="font-mono-code text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
                          Key: {ev.idempotency_key}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <StatusChip
                            label={ev.status}
                            tone={ev.status === 'SENT' ? 'success' : ev.status === 'DLQ' || ev.status === 'FAILED' ? 'danger' : 'warning'}
                          />
                          <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                            ×{ev.attempts}
                          </span>
                        </div>
                        {ev.last_error ? (
                          <div className="text-[11px] mt-1 max-w-[220px] truncate" style={{ color: 'var(--danger)' }}>
                            {ev.last_error}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 font-mono-code text-[12px] tabular-nums">
                        {ev.http_status ?? '—'}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Button
                          variant="secondary"
                          size="sm"
                          loading={replayMutation.isPending}
                          onClick={() => replayMutation.mutate(ev.event_id)}
                          icon={<RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />}
                        >
                          {trReplay}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* 4. Webhook Targets Tab */}
      {activeTab === 'targets' && (
        <Card>
          <div className="flex items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <Webhook className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trTabTargets}
              </h2>
            </div>
            <Button
              size="sm"
              onClick={() => setAddTargetOpen(true)}
              icon={<Plus className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trAddTarget}
            </Button>
          </div>

          {targets.length === 0 ? (
            <EmptyState
              icon={<Webhook className="w-6 h-6" strokeWidth={1.75} />}
              title={trNoTargetsTitle}
              description={trNoTargetsDesc}
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {targets.map((t) => (
                <div
                  key={t.target_id}
                  className="rounded-[12px] p-4 flex flex-col justify-between gap-3"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                        {t.name}
                      </span>
                      <StatusChip label={t.active ? t.mode : 'INACTIVE'} tone={t.active ? 'success' : 'neutral'} />
                    </div>
                    <div className="font-mono-code text-[12px] break-all" style={{ color: 'var(--primary-text)' }}>
                      {t.url}
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {t.events.map((ev) => (
                        <span
                          key={ev}
                          className="font-mono-code text-[11px] px-2 py-0.5 rounded-[6px]"
                          style={{ backgroundColor: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text-muted)' }}
                        >
                          {ev}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-2 hairline-t">
                    <span className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      {t.target_id} {t.department_id ? `· ${t.department_id}` : ''}
                    </span>
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={testTargetMutation.isPending}
                      onClick={() => testTargetMutation.mutate(t.target_id)}
                    >
                      Test Ping
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* 5. Simulated Channel Console Tab */}
      {activeTab === 'channels' && (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              <Mail className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trTabChannels}
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {['ALL', 'EMAIL', 'WHATSAPP', 'SMS', 'PUSH'].map((ch) => {
                const active = channelFilter === ch;
                return (
                  <button
                    key={ch}
                    type="button"
                    onClick={() => setChannelFilter(ch)}
                    style={{
                      backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                      color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                      border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                    }}
                    className="h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer"
                  >
                    {ch}
                  </button>
                );
              })}
            </div>
          </div>

          {filteredMessages.length === 0 ? (
            <EmptyState
              icon={<MessageSquare className="w-6 h-6" strokeWidth={1.75} />}
              title="No outbound channel messages yet"
              description="Dispatched Brevo emails, WhatsApp updates, SMS alerts, and push notifications appear here."
            />
          ) : (
            <ul className="flex flex-col gap-3">
              {filteredMessages.map((msg) => (
                <li
                  key={msg.message_id}
                  className="rounded-[12px] p-3.5 flex flex-col gap-1.5"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusChip label={msg.channel} tone="primary" />
                      <StatusChip label={msg.status} />
                      {msg.restricted_redacted ? (
                        <StatusChip
                          label="Redacted"
                          tone="warning"
                          icon={<Lock className="w-3 h-3" strokeWidth={1.75} />}
                        />
                      ) : null}
                      <span className="font-mono-code text-[12px]" style={{ color: 'var(--text)' }}>
                        {msg.recipient}
                      </span>
                    </div>
                    <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIstShort(msg.created_at)}
                    </span>
                  </div>
                  {msg.subject ? (
                    <div className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                      {msg.subject}
                    </div>
                  ) : null}
                  <p className="text-[13px] leading-5 whitespace-pre-wrap" style={{ color: 'var(--text-muted)' }}>
                    {msg.body}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {/* Add Webhook Target Modal */}
      <Modal open={addTargetOpen} onClose={() => setAddTargetOpen(false)} title={trAddTarget}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addTargetMutation.mutate();
          }}
          className="flex flex-col gap-4"
        >
          <Input
            label="Target name"
            value={targetName}
            onChange={(e) => setTargetName(e.target.value)}
            required
            placeholder="n8n Escalation Workflow"
          />
          <Select
            label="Department (optional)"
            value={targetDeptId}
            onChange={(e) => setTargetDeptId(e.target.value)}
          >
            <option value="">All Departments (Global)</option>
            {(deptsQuery.data ?? []).map((d) => (
              <option key={d.department_id} value={d.department_id}>
                {d.department_id} · {d.department_name}
              </option>
            ))}
          </Select>
          <Input
            label="Webhook URL"
            type="url"
            value={targetUrl}
            onChange={(e) => setTargetUrl(e.target.value)}
            required
            placeholder="https://hooks.internal.local/dept-dispatch"
          />
          <Input
            label="Subscribed events (comma-separated)"
            value={targetEvents}
            onChange={(e) => setTargetEvents(e.target.value)}
            required
          />
          <div className="flex items-center justify-end gap-2 pt-1">
            <Button variant="ghost" onClick={() => setAddTargetOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={addTargetMutation.isPending}>
              Create Target
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
