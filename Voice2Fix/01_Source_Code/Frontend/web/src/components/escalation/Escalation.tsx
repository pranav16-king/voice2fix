import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort, formatSlaCountdown } from '../../utils/formatters';
import { Button } from '../ui/Primitives';

interface EscalationEvent {
  id: string;
  event_type: string;
  reason: string;
  created_at: string;
  previous_owner?: string;
  new_owner?: string;
  previous_deadline?: string | null;
  new_deadline?: string | null;
  notification?: { in_app: string; email: string };
  simulated?: boolean;
}

interface EscalationSummary {
  label: string;
  level: number;
  level_count?: number;
  level_name: string;
  owner: string;
  deadline: string | null;
  needs_human: boolean;
  demo_enabled?: boolean;
  original: { department?: string; assignee?: string | null; sla_deadline?: string | null; submitted_at?: string | null } | null;
  events: EscalationEvent[];
  evidence: { att_id: string; url: string }[];
}

const EVENT_TITLES: Record<string, string> = {
  CITIZEN_DISPUTED: 'Citizen disputed the resolution',
  ESCALATED: 'Escalated',
  HUMAN_INTERVENTION_REQUIRED: 'Human intervention required',
  HUMAN_DECISION: 'Officer decision recorded',
};

const when = (value?: string | null) => (value ? formatIstShort(value) : '—');

/** Current owner, deadline and history of one grievance. */
export const EscalationPanel: React.FC<{ ticketId: string }> = ({ ticketId }) => {
  const { user } = useAuthStore();
  const cache = useQueryClient();
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const key = ['escalations', ticketId, user?.id];
  const path = `/grievances/${encodeURIComponent(ticketId)}/escalations`;
  const { data } = useQuery({
    queryKey: key,
    queryFn: async () => (await apiClient.get<EscalationSummary>(path)).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  if (!data?.level_name || !Array.isArray(data.events)) return null;

  const canDecide = ['admin', 'supervisor', 'sensitive_cell'].includes(user?.role ?? '');
  const countdown = data.deadline ? formatSlaCountdown(data.deadline, Date.now()) : null;

  const send = async (url: string, body?: object) => {
    setBusy(true);
    setError('');
    try {
      await apiClient.post(url, body);
      setNote('');
      await cache.invalidateQueries({ queryKey: key });
      await cache.invalidateQueries({ queryKey: ['cmd'] });
    } catch (err) {
      setError(getApiErrorMessage(err, 'The action could not be saved'));
    } finally {
      setBusy(false);
    }
  };
  const decide = (decision: 'EXTEND' | 'RESOLVE') =>
    send(`/grievances/${encodeURIComponent(ticketId)}/human-decision`, { decision, note: note.trim() });

  return (
    <section className="rounded-[12px] border border-line bg-surface p-4 flex flex-col gap-3" aria-label="Escalation">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold">
          <Tr text="Escalation" />
        </h2>
        <span
          className={`rounded-full px-2.5 py-1 text-[13px] font-semibold ${
            data.needs_human ? 'bg-block-bg text-block' : data.level > 1 ? 'bg-ask-bg text-ask' : 'bg-raised text-ink'
          }`}
        >
          <Tr text={data.label} />
        </span>
      </div>

      <dl className="grid gap-2 sm:grid-cols-4">
        {[
          ['Current officer', data.owner],
          ['Level', `${data.level} of ${data.level_count ?? 3} · ${data.level_name}`],
          ['Deadline', when(data.deadline)],
          ['Time', data.label === 'Resolved' ? '—' : (countdown?.text ?? '—')],
        ].map(([name, value]) => (
          <div key={name}>
            <dt className="text-[12px] text-muted">
              <Tr text={name} />
            </dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>

      {data.needs_human && (
        <div role="alert" className="rounded-[8px] bg-block-bg text-block p-3 flex flex-col gap-2">
          <strong className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4" aria-hidden="true" />
            <Tr text="All officer levels missed their deadline. This grievance stays open until a person decides." />
          </strong>
          {canDecide && (
            <>
              <label className="flex flex-col gap-1 text-ink">
                <Tr text="Decision note" />
                <textarea
                  className="rounded-[8px] border border-line bg-surface p-2"
                  rows={2}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" disabled={busy || note.trim().length < 5} onClick={() => decide('EXTEND')}>
                  <Tr text="Give 24 more hours" />
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy || note.trim().length < 5}
                  onClick={() => decide('RESOLVE')}
                >
                  <Tr text="Mark resolved" />
                </Button>
              </div>
            </>
          )}
        </div>
      )}

      {data.events.length > 0 ? (
        <ol className="flex flex-col gap-2 border-l border-line pl-3">
          {data.events.map((event) => (
            <li key={event.id}>
              <strong>
                <Tr text={EVENT_TITLES[event.event_type] ?? event.event_type} />
              </strong>
              <span className="text-muted">
                {' '}
                · {when(event.created_at)}
                {event.simulated ? ' · demo' : ''}
              </span>
              <div>{event.reason}</div>
              {event.new_owner && (
                <div className="text-[13px] text-muted">
                  {event.previous_owner} → {event.new_owner} · {when(event.previous_deadline)} →{' '}
                  {when(event.new_deadline)}
                  {event.notification &&
                    ` · In-app ${event.notification.in_app.toLowerCase()}, email ${event.notification.email.toLowerCase().replace('_', ' ')}`}
                </div>
              )}
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-muted">
          <Tr text="No escalations or disputes yet." />
        </p>
      )}

      {data.original && (
        <p className="text-[13px] text-muted">
          <Tr text="Originally" />: {data.original.department} · {data.original.assignee ?? '—'} ·{' '}
          <Tr text="deadline" /> {when(data.original.sla_deadline)} · <Tr text="submitted" />{' '}
          {when(data.original.submitted_at)}
        </p>
      )}

      {data.demo_enabled && !data.needs_human && data.label !== 'Resolved' && (
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => send(`/escalations/demo/${encodeURIComponent(ticketId)}/miss-deadline`)}
        >
          Demo: miss this deadline
        </Button>
      )}
      {error && (
        <p role="alert" className="text-block">
          {error}
        </p>
      )}
    </section>
  );
};

/** Dashboard banner listing cases that exhausted the escalation ladder. */
export const HumanInterventionAlert: React.FC<{ linkToCase?: boolean }> = ({ linkToCase = true }) => {
  const { user } = useAuthStore();
  const { data } = useQuery({
    queryKey: ['cmd', 'human-intervention', user?.id],
    queryFn: async () =>
      (await apiClient.get<{ items: { ticket_id: string; category: string }[] }>('/escalations/human-intervention'))
        .data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  if (!data?.items?.length) return null;
  return (
    <div role="alert" className="rounded-[12px] border border-block bg-block-bg p-3 flex flex-col gap-1">
      <strong className="flex items-center gap-2 text-block">
        <AlertTriangle className="w-4 h-4" aria-hidden="true" />
        {data.items.length} <Tr text="awaiting human intervention" />
      </strong>
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {data.items.map((item) => (
          <li key={item.ticket_id}>
            {linkToCase ? (
              <Link className="underline font-semibold" to={`/cmd/cases/${encodeURIComponent(item.ticket_id)}`}>
                {item.ticket_id}
              </Link>
            ) : (
              <strong>{item.ticket_id}</strong>
            )}{' '}
            · {item.category}
          </li>
        ))}
      </ul>
    </div>
  );
};
