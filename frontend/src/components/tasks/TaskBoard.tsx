import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { Button } from '../ui/Primitives';

export interface Task {
  task_id: string;
  title: string;
  department_id: string;
  department: string;
  owner_label: string;
  deadline: string;
  status: string;
  depends_on: string[];
  blocked_reason: string | null;
  transfers: { from_department: string; to_department: string; from_owner: string; to_owner: string; reason: string; initiated_by: string; at: string }[];
  transfer_options: { department_id: string; department: string }[];
  loop: { why: string; sequence: string[]; detected_at: string } | null;
}

interface Board {
  summary: string;
  overall_status: string;
  tasks: Task[];
}

interface Suggestion {
  key: string;
  title: string;
  department: string;
  depends_on: string[];
}

export const STATUS_LABEL: Record<string, string> = {
  BLOCKED: 'Waiting',
  READY: 'Ready to start',
  IN_PROGRESS: 'In progress',
  COMPLETED: 'Completed',
  ON_HOLD: 'On hold',
  CANCELLED: 'Removed',
  HANDOFF_LOOP_DETECTED: 'Hand-off loop',
  OPEN: 'Open',
  AWAITING_DEPARTMENT: 'Awaiting departments',
  PARTIALLY_COMPLETED: 'Partly completed',
  AWAITING_SENIOR_REVIEW: 'Awaiting senior review',
  RESOLVED: 'Resolved',
};

const TONE: Record<string, string> = {
  COMPLETED: 'border-emerald-500/60 bg-emerald-500/10',
  READY: 'border-blue-500/60 bg-blue-500/10',
  IN_PROGRESS: 'border-blue-500/60 bg-blue-500/10',
  HANDOFF_LOOP_DETECTED: 'border-red-500/70 bg-red-500/10',
};

const Chip: React.FC<{ task: Task }> = ({ task }) => (
  <span className={`rounded-md border px-2 py-1 ${TONE[task.status] ?? 'border-line'}`}>
    {task.department} <strong>[{STATUS_LABEL[task.status] ?? task.status}]</strong>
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
          {chain(end).map((t, i) => (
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

/** All departmental tasks of one grievance, with the actions this officer may try. */
export const TaskBoard: React.FC<{ ticketId: string }> = ({ ticketId }) => {
  const { user } = useAuthStore();
  const cache = useQueryClient();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [move, setMove] = useState<{ task: string; to: string; reason: string }>({ task: '', to: '', reason: '' });
  const base = `/grievances/${encodeURIComponent(ticketId)}/tasks`;
  const key = ['tasks', ticketId, user?.id];
  const { data } = useQuery({
    queryKey: key,
    queryFn: async () => (await apiClient.get<Board>(base)).data,
    refetchInterval: 30_000,
    retry: false,
  });
  const empty = Array.isArray(data?.tasks) && data.tasks.length === 0;
  const { data: proposal } = useQuery({
    queryKey: ['task-suggestions', ticketId, user?.id],
    queryFn: async () => (await apiClient.get<{ suggestions: (Suggestion & Record<string, unknown>)[] }>(`${base}/suggestions`)).data,
    enabled: empty,
    retry: false,
  });
  if (!data || !Array.isArray(data.tasks)) return null;
  const suggestions = proposal?.suggestions ?? [];
  if (empty && suggestions.length < 2) return null;

  const role = user?.role ?? '';
  const senior = role === 'admin' || role === 'supervisor';
  const send = async (url: string, body: object) => {
    setBusy(true);
    setError('');
    try {
      await apiClient.post(url, body);
      setMove({ task: '', to: '', reason: '' });
    } catch (err) {
      setError(getApiErrorMessage(err, 'The action could not be saved'));
    } finally {
      setBusy(false);
      await cache.invalidateQueries({ queryKey: key });
      await cache.invalidateQueries({ queryKey: ['my-tasks'] });
    }
  };

  return (
    <section className="rounded-[12px] border border-line bg-surface p-4 flex flex-col gap-3" aria-label="Departmental tasks">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold"><Tr text="Departmental tasks" /> · {ticketId}</h2>
        {!empty && <span className="rounded-full border border-line px-2.5 py-1 text-[13px] font-semibold">{STATUS_LABEL[data.overall_status] ?? data.overall_status}</span>}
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
            const open = !['COMPLETED', 'CANCELLED', 'HANDOFF_LOOP_DETECTED'].includes(t.status);
            const url = `/tasks/${t.task_id}`;
            return (
              <article key={t.task_id} className="rounded-[8px] border border-line p-3 flex flex-col gap-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{t.title}</strong>
                  <Chip task={t} />
                </div>
                <p>{t.owner_label} · <Tr text="Deadline" />: {formatIstShort(t.deadline)}</p>
                {t.blocked_reason && <p className="font-medium">{t.blocked_reason}</p>}
                {t.loop && (
                  <div role="alert" className="rounded-[8px] bg-block-bg text-block p-3 flex flex-col gap-2">
                    <strong><Tr text="Hand-off loop detected. Transfers are stopped." /></strong>
                    <span>{t.loop.why}</span>
                    {senior && [{ department_id: t.department_id, department: t.department }, ...t.transfer_options].map((d) => (
                      <Button key={d.department_id} size="sm" disabled={busy || move.reason.trim().length < 5}
                        onClick={() => send(`${url}/intervention`, { department_id: d.department_id, note: move.reason })}>
                        Assign to {d.department}
                      </Button>
                    ))}
                    {senior && <input className="rounded-md border border-line bg-surface p-2 text-ink" aria-label="Decision reason"
                      placeholder="Why should this department take it?" value={move.reason}
                      onChange={(e) => setMove({ task: t.task_id, to: '', reason: e.target.value })} />}
                  </div>
                )}
                {mine && open && (
                  <div className="flex flex-wrap gap-2">
                    {t.status === 'READY' && <Button size="sm" disabled={busy} onClick={() => send(`${url}/status`, { status: 'IN_PROGRESS' })}>Start work</Button>}
                    {['READY', 'IN_PROGRESS'].includes(t.status) && <Button size="sm" disabled={busy} onClick={() => send(`${url}/status`, { status: 'COMPLETED' })}>Mark completed</Button>}
                    {['READY', 'IN_PROGRESS'].includes(t.status) && <Button size="sm" variant="secondary" disabled={busy} onClick={() => send(`${url}/status`, { status: 'ON_HOLD' })}>Pause</Button>}
                    {t.status === 'ON_HOLD' && <Button size="sm" disabled={busy} onClick={() => send(`${url}/status`, { status: 'READY' })}>Resume</Button>}
                    <Button size="sm" variant="secondary" onClick={() => setMove({ task: move.task === t.task_id ? '' : t.task_id, to: '', reason: '' })}>Transfer</Button>
                  </div>
                )}
                {mine && open && move.task === t.task_id && (
                  <div className="flex flex-wrap gap-2">
                    <select className="rounded-md border border-line bg-surface p-2" aria-label="New department" value={move.to}
                      onChange={(e) => setMove({ ...move, to: e.target.value })}>
                      <option value="">Choose department</option>
                      {t.transfer_options.map((d) => <option key={d.department_id} value={d.department_id}>{d.department}</option>)}
                    </select>
                    <input className="flex-1 rounded-md border border-line bg-surface p-2" aria-label="Transfer reason" placeholder="Reason for transfer"
                      value={move.reason} onChange={(e) => setMove({ ...move, reason: e.target.value })} />
                    <Button size="sm" disabled={busy || !move.to || move.reason.trim().length < 5}
                      onClick={() => send(`${url}/transfer`, { department_id: move.to, reason: move.reason })}>Confirm transfer</Button>
                  </div>
                )}
                {t.transfers.length > 0 && (
                  <details>
                    <summary><Tr text="Transfer history" /> ({t.transfers.length})</summary>
                    <ol className="list-decimal pl-5">
                      {t.transfers.map((h) => (
                        <li key={h.at}>{h.from_department} ({h.from_owner}) → {h.to_department} ({h.to_owner}). {h.reason} · {h.initiated_by}, {formatIstShort(h.at)}</li>
                      ))}
                    </ol>
                  </details>
                )}
              </article>
            );
          })}
        </>
      )}
    </section>
  );
};
