import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../api/client';
import { useAuthStore } from '../store/auth';
import { formatIstShort } from '../utils/formatters';
import { buttonClass, cardClass, ErrorNote, inputClass, label } from '../components/evidence/shared';

interface Request {
  request_id: string; ticket_id: string; evidence_id: string | null; kind: string; note: string; assignee_id: string | null;
  assignee_name: string; created_at: string; deadline: string; status: string; reminder_count: number; escalated: boolean;
  notification_status: string; late?: boolean; history: { at: string; event: string; detail: string }[];
}
const OPEN = ['AWAITING_RESPONSE', 'ACKNOWLEDGED', 'OVERDUE', 'ESCALATED'];

const NewRequestForm: React.FC = () => {
  const client = useQueryClient();
  const [ticketId, setTicketId] = useState('');
  const [departmentId, setDepartmentId] = useState('');
  const [assignee, setAssignee] = useState('');
  const [kind, setKind] = useState('FIELD_VERIFICATION');
  const [note, setNote] = useState('');
  const officers = useQuery({
    queryKey: ['officers', departmentId],
    enabled: departmentId.trim().length > 1,
    queryFn: async () => (await apiClient.get<{ officers: { user_id: string; name: string }[] }>(`/tasks/officers?department_id=${encodeURIComponent(departmentId.trim())}`)).data.officers,
  });
  const create = useMutation({
    mutationFn: async () => apiClient.post('/response-requests', { ticket_id: ticketId.trim(), assignee_id: assignee, kind, note }),
    onSuccess: () => {
      setNote('');
      void client.invalidateQueries({ queryKey: ['replies'] });
    },
  });
  return (
    <form className={`${cardClass} grid gap-2 md:grid-cols-5`} onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
      <input className={inputClass} aria-label="Grievance ID" placeholder="Grievance ID" required value={ticketId} onChange={(e) => setTicketId(e.target.value)} />
      <input className={inputClass} aria-label="Department ID" placeholder="Department ID" required value={departmentId} onChange={(e) => setDepartmentId(e.target.value)} />
      <select className={inputClass} aria-label="Officer" required value={assignee} onChange={(e) => setAssignee(e.target.value)}>
        <option value="">Choose officer</option>
        {officers.data?.map((o) => <option key={o.user_id} value={o.user_id}>{o.name}</option>)}
      </select>
      <select className={inputClass} aria-label="Request type" value={kind} onChange={(e) => setKind(e.target.value)}>
        <option value="FIELD_VERIFICATION">Field verification</option>
        <option value="SENIOR_QUERY">Senior officer query</option>
      </select>
      <input className={inputClass} aria-label="What is needed" placeholder="What is needed" required minLength={5} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="md:col-span-5">
        <button type="submit" className={buttonClass} disabled={create.isPending}>Send request</button>
        {create.error && <ErrorNote message={getApiErrorMessage(create.error, 'The request was not sent')} />}
      </div>
    </form>
  );
};

const PendingRepliesPage: React.FC = () => {
  const client = useQueryClient();
  const { user } = useAuthStore();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const { data, error } = useQuery({
    queryKey: ['replies', user?.id],
    queryFn: async () => (await apiClient.get<{ requests: Request[]; demo_clock: boolean }>('/response-requests')).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    placeholderData: (previous) => previous,
  });
  const act = useMutation({
    mutationFn: async ({ path, body }: { path: string; body?: unknown }) => apiClient.post(path, body ?? {}),
    onSuccess: () => void client.invalidateQueries({ queryKey: ['replies'] }),
  });
  const senior = ['supervisor', 'admin', 'sensitive_cell'].includes(user?.role ?? '');

  return (
    <main className="flex flex-col gap-4 p-4">
      <header>
        <h1 className="text-[22px] font-semibold">Pending Replies</h1>
        <p className="text-sm opacity-80">Who has to answer and by when. A notification being sent does not mean it was read.</p>
      </header>
      {user?.role !== 'department' && <NewRequestForm />}
      {senior && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={buttonClass} onClick={() => act.mutate({ path: '/response-requests/process' })}>Check deadlines now</button>
          {data?.demo_clock && (
            <button type="button" className={buttonClass} onClick={() => act.mutate({ path: '/response-requests/demo/advance', body: { hours: 26 } })}>
              Demo clock: run check 26 hours ahead
            </button>
          )}
        </div>
      )}
      <ErrorNote message={error ? getApiErrorMessage(error, 'Requests could not be loaded') : act.error ? getApiErrorMessage(act.error, 'The action failed') : ''} />
      {!data && !error && <p className="text-sm">Loading…</p>}
      {data && data.requests.length === 0 && <p className="text-sm">No requests yet.</p>}
      {data?.requests.map((r) => {
        const mine = OPEN.includes(r.status) && (r.assignee_id === user?.id || senior);
        return (
          <article key={r.request_id} className={cardClass}>
            <p className="text-sm"><strong>{label(r.status)}</strong> · {label(r.kind)} · {r.ticket_id}{r.evidence_id ? ` · ${r.evidence_id}` : ''}</p>
            <p className="text-sm">{r.note}</p>
            <p className="text-sm opacity-70">{r.assignee_name} · due {formatIstShort(r.deadline)} · {r.reminder_count} reminder(s){r.escalated ? ' · escalated' : ''}{r.late ? ' · answered late' : ''} · notification: {r.notification_status}</p>
            <details className="text-sm">
              <summary>Response history</summary>
              <ul>{r.history.map((h, i) => <li key={i}>{formatIstShort(h.at)} · {label(h.event)}: {h.detail}</li>)}</ul>
            </details>
            {mine && (
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className={buttonClass} onClick={() => act.mutate({ path: `/response-requests/${r.request_id}/acknowledge` })}>Acknowledge</button>
                <input className="rounded-md border border-line bg-surface p-2 text-sm" aria-label="Your reply" placeholder="Your reply" value={notes[r.request_id] ?? ''}
                  onChange={(e) => setNotes({ ...notes, [r.request_id]: e.target.value })} />
                <button type="button" className={buttonClass} disabled={(notes[r.request_id] ?? '').trim().length < 5}
                  onClick={() => act.mutate({ path: `/response-requests/${r.request_id}/respond`, body: { note: notes[r.request_id] } })}>Send reply</button>
              </div>
            )}
          </article>
        );
      })}
    </main>
  );
};

export default PendingRepliesPage;
