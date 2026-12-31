import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { Button } from '../ui/Primitives';

export interface Transfer {
  transfer_id?: string;
  status?: string;
  from_department: string;
  to_department: string;
  to_department_id: string;
  from_owner: string;
  to_owner: string;
  reason: string;
  description?: string;
  initiated_by: string;
  at: string;
  answer_note?: string;
}

export interface Task {
  task_id: string;
  title: string;
  description?: string;
  department_id: string;
  department: string;
  owner_label: string;
  priority?: string;
  deadline: string;
  status: string;
  overdue?: boolean;
  depends_on: string[];
  blocked_reason: string | null;
  requires_evidence?: boolean;
  completion?: { note: string; evidence_url: string | null; submitted_by_name: string } | null;
  progress?: { at: string; note: string }[];
  pending_transfer?: string | null;
  transfers: Transfer[];
  transfer_options: { department_id: string; department: string }[];
  loop: { why: string; sequence: string[]; detected_at: string } | null;
}

export interface Escalation {
  escalation_id: string;
  task_id: string;
  ticket_id: string;
  departments: string[];
  transfer_count: number;
  pattern: string;
  why: string;
  last_transfer_reason: string;
  current_department: string;
  accountable_officer: string;
  created_at: string;
  status: string;
  interventions: { action: string; by: string; remarks: string; at: string }[];
}

interface Board {
  summary: string;
  overall_status: string;
  tasks: Task[];
  escalations?: Escalation[];
}

interface Suggestion {
  key: string;
  title: string;
  department: string;
  depends_on: string[];
}

export const STATUS_LABEL: Record<string, string> = {
  DRAFT: 'Draft',
  BLOCKED: 'Waiting for Another Department',
  READY: 'Ready to Start',
  ASSIGNED: 'Assigned',
  IN_PROGRESS: 'Work in Progress',
  UNDER_REVIEW: 'Under Review',
  COMPLETED: 'Completed',
  REJECTED: 'Sent Back',
  ON_HOLD: 'On Hold',
  CANCELLED: 'Removed',
  HANDOFF_LOOP_DETECTED: 'Senior Review Required',
  OPEN: 'Open',
  AWAITING_DEPARTMENT: 'Awaiting departments',
  PARTIALLY_COMPLETED: 'Partly completed',
  AWAITING_SENIOR_REVIEW: 'Senior Review Required',
  AWAITING_PARENT_APPROVAL: 'Awaiting Parent Approval',
  RESOLVED: 'Resolved',
  PENDING: 'Transfer Pending',
  ACCEPTED: 'Accepted',
  PENDING_REVIEW: 'Pending Review',
  UNDER_INVESTIGATION: 'Under Investigation',
  REASSIGNMENT_APPROVED: 'Reassignment Approved',
  TRANSFER_REJECTED: 'Transfer Rejected',
};
const label = (status: string) => STATUS_LABEL[status] ?? status;

const TONE: Record<string, string> = {
  COMPLETED: 'border-emerald-500/60 bg-emerald-500/10',
  READY: 'border-blue-500/60 bg-blue-500/10',
  ASSIGNED: 'border-blue-500/60 bg-blue-500/10',
  IN_PROGRESS: 'border-blue-500/60 bg-blue-500/10',
  UNDER_REVIEW: 'border-amber-500/70 bg-amber-500/10',
  HANDOFF_LOOP_DETECTED: 'border-red-500/70 bg-red-500/10',
};
const INPUT = 'rounded-md border border-line bg-surface p-2 text-ink';

const Chip: React.FC<{ task: Task }> = ({ task }) => (
  <span className={`rounded-md border px-2 py-1 ${TONE[task.status] ?? 'border-line'}`}>
    {task.department} <strong>[{label(task.status)}]</strong>
  </span>
);

/** Which tasks wait for which, one line per chain end. */
export const DependencyView: React.FC<{ tasks: Task[] }> = ({ tasks }) => {
  const byId = new Map(tasks.map((t) => [t.task_id, t]));
  const needed = new Set(tasks.flatMap((t) => t.depends_on));
  const chain = (task: Task): Task[] => {
    const before = task.depends_on.map((id) => byId.get(id)).filter((t): t is Task => !!t);
    return [...before.flatMap(chain), task];
  };
  return (
    <ul className="flex flex-col gap-2 text-sm" aria-label="Task dependencies">
      {tasks.filter((t) => !needed.has(t.task_id)).map((end) => (
        <li key={end.task_id} className="flex flex-wrap items-center gap-2">
          {[...new Map(chain(end).map((t) => [t.task_id, t])).values()].map((t, i) => (
            <React.Fragment key={t.task_id}>
              {i > 0 && <ArrowRight className="h-4 w-4" aria-label="then" />}
              <Chip task={t} />
            </React.Fragment>
          ))}
          {end.depends_on.length === 0 && <span className="opacity-70"><Tr text="independent task" /></span>}
        </li>
      ))}
    </ul>
  );
};

type Mode = '' | 'transfer' | 'progress' | 'complete' | 'answer' | 'verify';
const BLANK = { task: '', mode: '' as Mode, to: '', officer: '', note: '', extra: '', confirm: false };

/** All departmental tasks of one grievance, with the actions this officer may try. */
export const TaskBoard: React.FC<{ ticketId: string }> = ({ ticketId }) => {
  const { user } = useAuthStore();
  const cache = useQueryClient();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(BLANK);
  const [decision, setDecision] = useState({ id: '', remarks: '', to: '' });
  const [dependencyTask, setDependencyTask] = useState('');
  const [dependencyDraft, setDependencyDraft] = useState<string[]>([]);
  const [dependencyReason, setDependencyReason] = useState('');
  const base = `/grievances/${encodeURIComponent(ticketId)}/tasks`;
  const key = ['tasks', ticketId, user?.id];
  const { data } = useQuery({
    queryKey: key,
    queryFn: async () => (await apiClient.get<Board>(base)).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  const empty = Array.isArray(data?.tasks) && data.tasks.length === 0;
  const { data: proposal } = useQuery({
    queryKey: ['task-suggestions', ticketId, user?.id],
    queryFn: async () => (await apiClient.get<{ suggestions: (Suggestion & Record<string, unknown>)[] }>(`${base}/suggestions`)).data,
    enabled: empty,
    retry: false,
  });
  const { data: team } = useQuery({
    queryKey: ['task-officers', form.to],
    queryFn: async () => (await apiClient.get<{ officers: { user_id: string; name: string }[] }>(
      `/tasks/officers?department_id=${encodeURIComponent(form.to)}`)).data,
    enabled: !!form.to,
    retry: false,
  });
  if (!data || !Array.isArray(data.tasks)) return null;
  const suggestions = proposal?.suggestions ?? [];
  if (empty && suggestions.length < 2) return null;

  const role = user?.role ?? '';
  const senior = role === 'admin' || role === 'supervisor';
  const staff = role !== 'department' && role !== 'citizen';
  const send = async (url: string, body: object) => {
    setBusy(true);
    setError('');
    try {
      await apiClient.post(url, body);
      setForm(BLANK);
      setDecision({ id: '', remarks: '', to: '' });
    } catch (err) {
      setError(getApiErrorMessage(err, 'The action could not be saved'));
    } finally {
      setBusy(false);
      await cache.invalidateQueries({ queryKey: key });
      await cache.invalidateQueries({ queryKey: ['my-tasks'] });
      await cache.invalidateQueries({ queryKey: ['task-board'] });
    }
  };
  const saveDependencies = async (taskId: string) => {
    setBusy(true);
    setError('');
    try {
      await apiClient.put(`/tasks/${encodeURIComponent(taskId)}/dependencies`, {
        depends_on: dependencyDraft,
        reason: dependencyReason.trim(),
      });
      setDependencyTask('');
      setDependencyReason('');
    } catch (err) {
      setError(getApiErrorMessage(err, 'Task dependencies could not be updated'));
    } finally {
      setBusy(false);
      await cache.invalidateQueries({ queryKey: key });
      await cache.invalidateQueries({ queryKey: ['task-board'] });
    }
  };
  const open = (task: string, mode: Mode) => setForm(form.task === task && form.mode === mode ? BLANK : { ...BLANK, task, mode });
  const set = (change: Partial<typeof BLANK>) => setForm({ ...form, confirm: false, ...change });

  return (
    <section className="rounded-[12px] border border-line bg-surface p-4 flex flex-col gap-3" aria-label="Departmental tasks">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold"><Tr text="Departmental tasks" /> · {ticketId}</h2>
        {!empty && <span className="rounded-full border border-line px-2.5 py-1 text-[13px] font-semibold">{label(data.overall_status)}</span>}
      </div>
      <p className="text-sm opacity-80">{data.summary}</p>
      {error && <p role="alert" className="rounded-[8px] bg-block-bg text-block p-3 text-sm">{error}</p>}

      {empty ? (
        <div className="flex flex-col gap-2 text-sm">
          <p><Tr text="This complaint appears to need more than one department:" /></p>
          <ul className="list-disc pl-5">
            {suggestions.map((s) => (
              <li key={s.key}>{s.title}: {s.department}{s.depends_on.length > 0 && <em> (<Tr text="waits for another task" />)</em>}</li>
            ))}
          </ul>
          <Button size="sm" disabled={busy} onClick={() => send(base, { tasks: suggestions })}>Create linked tasks</Button>
        </div>
      ) : (
        <>
          <DependencyView tasks={data.tasks} />
          {data.tasks.map((t) => {
            const mine = role !== 'department' || t.department_id === user?.department_id;
            const locked = t.status === 'HANDOFF_LOOP_DETECTED';
            const working = ['READY', 'ASSIGNED', 'IN_PROGRESS', 'REJECTED'].includes(t.status);
            const closed = ['COMPLETED', 'CANCELLED', 'UNDER_REVIEW'].includes(t.status);
            const pending = t.transfers.find((x) => x.transfer_id === t.pending_transfer && x.status === 'PENDING');
            const receiver = !!pending && (senior || pending.to_department_id === user?.department_id);
            const url = `/tasks/${t.task_id}`;
            const active = form.task === t.task_id ? form.mode : '';
            const target = t.transfer_options.find((d) => d.department_id === form.to);
            return (
              <article key={t.task_id} className="rounded-[8px] border border-line p-3 flex flex-col gap-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{t.title}</strong>
                  <Chip task={t} />
                </div>
                <p className="opacity-70">{t.task_id}{t.priority ? ` · ${t.priority}` : ''}</p>
                <p>{t.owner_label} · <Tr text="Deadline" />: {formatIstShort(t.deadline)}
                  {t.overdue && <strong className="text-block"> · <Tr text="Overdue" /></strong>}</p>
                {t.blocked_reason && <p className="font-medium">{t.blocked_reason}</p>}
                {t.status === 'READY' && (
                  <p className="opacity-80">{t.depends_on.length ? 'All dependencies completed. This task can start now.' : 'This task can start now.'}</p>
                )}
                {t.loop && <p role="alert" className="rounded-[8px] bg-block-bg text-block p-3"><strong>Hand-off loop detected. Transfers are stopped.</strong> {t.loop.why}</p>}
                {pending && <p className="font-medium">Transfer Pending: {pending.from_department} → {pending.to_department}. {pending.reason} The current department stays responsible until it is accepted.</p>}
                {t.status === 'UNDER_REVIEW' && t.completion && (
                  <p>Submitted by {t.completion.submitted_by_name}: {t.completion.note}
                    {t.completion.evidence_url && <> · <a className="underline" href={t.completion.evidence_url} target="_blank" rel="noreferrer">Evidence</a></>}</p>
                )}

                <div className="flex flex-wrap gap-2">
                  {staff && !closed && !locked && (
                    <Button size="sm" variant="secondary" onClick={() => {
                      setDependencyTask(dependencyTask === t.task_id ? '' : t.task_id);
                      setDependencyDraft([...t.depends_on]);
                      setDependencyReason('');
                    }}>Edit dependencies</Button>
                  )}
                  {staff && t.status === 'DRAFT' && <Button size="sm" disabled={busy} onClick={() => send(`${url}/activate`, {})}>Publish task</Button>}
                  {staff && t.status === 'UNDER_REVIEW' && (
                    <>
                      <Button size="sm" disabled={busy} onClick={() => send(`${url}/verify`, { approve: true })}>Verify completion</Button>
                      <Button size="sm" variant="secondary" onClick={() => open(t.task_id, 'verify')}>Send back</Button>
                    </>
                  )}
                  {mine && !locked && !closed && (
                    <>
                      {['READY', 'ASSIGNED', 'REJECTED'].includes(t.status) && <Button size="sm" disabled={busy} onClick={() => send(`${url}/status`, { status: 'IN_PROGRESS' })}>Start work</Button>}
                      {working && <Button size="sm" variant="secondary" onClick={() => open(t.task_id, 'progress')}>Add progress</Button>}
                      {working && <Button size="sm" onClick={() => open(t.task_id, 'complete')}>Submit completion</Button>}
                      {working && <Button size="sm" variant="secondary" disabled={busy} onClick={() => send(`${url}/status`, { status: 'ON_HOLD' })}>Pause</Button>}
                      {t.status === 'ON_HOLD' && <Button size="sm" disabled={busy} onClick={() => send(`${url}/status`, { status: 'READY' })}>Resume</Button>}
                      {!pending && t.status !== 'DRAFT' && <Button size="sm" variant="secondary" onClick={() => open(t.task_id, 'transfer')}>Transfer task</Button>}
                    </>
                  )}
                  {receiver && (
                    <>
                      <Button size="sm" disabled={busy} onClick={() => send(`/transfers/${pending.transfer_id}/accept`, {})}>Accept transfer</Button>
                      <Button size="sm" variant="secondary" onClick={() => open(t.task_id, 'answer')}>Reject transfer</Button>
                    </>
                  )}
                </div>

                {dependencyTask === t.task_id && (
                  <div className="flex flex-col gap-2 rounded-md border border-line bg-raised/40 p-3">
                    <strong>Edit prerequisites</strong>
                    <p className="m-0 text-xs opacity-75">Choose the tasks that must be verified before this task can start. The server rejects cycles and unknown task IDs.</p>
                    <div className="grid gap-1 sm:grid-cols-2">
                      {data.tasks.filter((candidate) => candidate.task_id !== t.task_id).map((candidate) => (
                        <label key={candidate.task_id} className="flex items-center gap-2 text-sm">
                          <input type="checkbox" checked={dependencyDraft.includes(candidate.task_id)}
                            onChange={(event) => setDependencyDraft((current) => event.target.checked
                              ? [...current, candidate.task_id]
                              : current.filter((id) => id !== candidate.task_id))} />
                          <span>{candidate.title} · {candidate.department}</span>
                        </label>
                      ))}
                    </div>
                    {t.depends_on.some((id) => !dependencyDraft.includes(id)) && (
                      <input className={INPUT} aria-label="Reason for removing dependency" minLength={5}
                        placeholder="Reason for removing a prerequisite (supervisor/admin required)"
                        value={dependencyReason} onChange={(event) => setDependencyReason(event.target.value)} />
                    )}
                    <div className="flex gap-2">
                      <Button size="sm" disabled={busy || (t.depends_on.some((id) => !dependencyDraft.includes(id)) && dependencyReason.trim().length < 5)}
                        onClick={() => void saveDependencies(t.task_id)}>Save dependencies</Button>
                      <Button size="sm" variant="secondary" onClick={() => { setDependencyTask(''); setDependencyReason(''); }}>Cancel</Button>
                    </div>
                  </div>
                )}

                {(active === 'progress' || active === 'complete') && (
                  <div className="flex flex-wrap gap-2">
                    <input className={`${INPUT} flex-1`} aria-label="Work done" placeholder="What has been done?" value={form.note} onChange={(e) => set({ note: e.target.value })} />
                    <input className={INPUT} aria-label="Evidence link" placeholder={t.requires_evidence ? 'Evidence link (required)' : 'Evidence link (optional)'} value={form.extra} onChange={(e) => set({ extra: e.target.value })} />
                    <Button size="sm" disabled={busy || form.note.trim().length < (active === 'progress' ? 10 : 5)}
                      onClick={() => send(`${url}/${active}`, { note: form.note, evidence_url: form.extra })}>Save</Button>
                  </div>
                )}
                {(active === 'verify' || active === 'answer') && (
                  <div className="flex flex-wrap gap-2">
                    <input className={`${INPUT} flex-1`} aria-label="Reason" placeholder="Reason" value={form.note} onChange={(e) => set({ note: e.target.value })} />
                    <Button size="sm" disabled={busy || form.note.trim().length < 5}
                      onClick={() => active === 'verify' ? send(`${url}/verify`, { approve: false, note: form.note })
                        : send(`/transfers/${pending?.transfer_id}/reject`, { note: form.note })}>Confirm</Button>
                  </div>
                )}
                {active === 'transfer' && (
                  <div className="flex flex-col gap-2">
                    <select className={INPUT} aria-label="New department" value={form.to} onChange={(e) => set({ to: e.target.value, officer: '' })}>
                      <option value="">Choose department</option>
                      {t.transfer_options.map((d) => <option key={d.department_id} value={d.department_id}>{d.department}</option>)}
                    </select>
                    <select className={INPUT} aria-label="Responsible officer" value={form.officer} onChange={(e) => set({ officer: e.target.value })}>
                      <option value="">Department duty officer</option>
                      {team?.officers?.map((o) => <option key={o.user_id} value={o.user_id}>{o.name}</option>)}
                    </select>
                    <input className={INPUT} aria-label="Transfer reason" placeholder="Reason for transfer (required)" value={form.note} onChange={(e) => set({ note: e.target.value })} />
                    <textarea className={INPUT} aria-label="Transfer details" placeholder="Details for the receiving department" value={form.extra} onChange={(e) => set({ extra: e.target.value })} />
                    {form.confirm ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span>Send {t.task_id} from {t.department} to {target?.department}? Deadline and dependencies stay the same.</span>
                        <Button size="sm" disabled={busy} onClick={() => send(`${url}/transfer`, {
                          department_id: form.to, reason: form.note, description: form.extra, owner_user_id: form.officer || null,
                        })}>Confirm transfer</Button>
                      </div>
                    ) : (
                      <Button size="sm" disabled={!form.to || form.note.trim().length < 5} onClick={() => setForm({ ...form, confirm: true })}>Review transfer</Button>
                    )}
                  </div>
                )}
                {t.transfers.length > 0 && (
                  <details>
                    <summary><Tr text="Transfer history" /> ({t.transfers.length})</summary>
                    <ol className="list-decimal pl-5">
                      {t.transfers.map((h) => (
                        <li key={h.transfer_id ?? h.at}>{h.from_department} ({h.from_owner}) → {h.to_department} ({h.to_owner}). {label(h.status ?? 'ACCEPTED')}. {h.reason}{h.answer_note ? ` — ${h.answer_note}` : ''} · {h.initiated_by}, {formatIstShort(h.at)}</li>
                      ))}
                    </ol>
                  </details>
                )}
              </article>
            );
          })}

          {(data.escalations ?? []).map((e) => {
            const task = data.tasks.find((t) => t.task_id === e.task_id);
            const waiting = ['PENDING_REVIEW', 'UNDER_INVESTIGATION'].includes(e.status);
            const mine = decision.id === e.escalation_id ? decision : { id: e.escalation_id, remarks: '', to: '' };
            const act = (action: string, body: object) => send(`/task-escalations/${e.escalation_id}/${action}`, body);
            return (
              <article key={e.escalation_id} className={`rounded-[8px] border p-3 flex flex-col gap-1 text-sm ${waiting ? 'border-red-500/70' : 'border-line'}`} aria-label={`Escalation ${e.escalation_id}`}>
                <strong>{e.escalation_id} · {e.task_id} · {label(e.status)}</strong>
                <p>Pattern: {e.pattern} ({e.transfer_count} transfers)</p>
                <p>{e.why}</p>
                <p>Last transfer reason: {e.last_transfer_reason}</p>
                <p>Responsible when escalated: {e.current_department}, {e.accountable_officer} · {formatIstShort(e.created_at)}</p>
                {e.interventions.map((i) => <p key={i.at} className="opacity-80">{i.by}: {i.action}{i.remarks ? ` — ${i.remarks}` : ''}</p>)}
                {senior && waiting && task && (
                  <div className="flex flex-wrap gap-2">
                    {e.status === 'PENDING_REVIEW' && <Button size="sm" variant="secondary" disabled={busy} onClick={() => act('review', {})}>Start review</Button>}
                    <select className={INPUT} aria-label="Assign to" value={mine.to} onChange={(ev) => setDecision({ ...mine, to: ev.target.value })}>
                      <option value="">Assign to…</option>
                      {[{ department_id: task.department_id, department: task.department }, ...task.transfer_options].map((d) => <option key={d.department_id} value={d.department_id}>{d.department}</option>)}
                    </select>
                    <input className={`${INPUT} flex-1`} aria-label="Intervention remarks" placeholder="Intervention remarks" value={mine.remarks} onChange={(ev) => setDecision({ ...mine, remarks: ev.target.value })} />
                    <Button size="sm" disabled={busy || !mine.to || mine.remarks.trim().length < 5} onClick={() => act('approve', { department_id: mine.to, remarks: mine.remarks })}>Approve reassignment</Button>
                    <Button size="sm" variant="secondary" disabled={busy || mine.remarks.trim().length < 5} onClick={() => act('reject', { remarks: mine.remarks })}>Reject transfer</Button>
                  </div>
                )}
                {senior && ['REASSIGNMENT_APPROVED', 'TRANSFER_REJECTED'].includes(e.status) && (
                  <Button size="sm" variant="secondary" disabled={busy} onClick={() => act('resolve', { remarks: 'Escalation closed after decision' })}>Mark resolved</Button>
                )}
              </article>
            );
          })}
        </>
      )}
    </section>
  );
};
