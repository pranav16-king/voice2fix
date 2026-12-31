import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../api/client';
import { useAuthStore } from '../store/auth';
import { Tr } from '../i18n/TranslatorProvider';
import { formatIstShort } from '../utils/formatters';
import { STATUS_LABEL, TaskBoard } from '../components/tasks/TaskBoard';

interface Row {
  task_id: string;
  ticket_id: string;
  title: string;
  grievance_title: string;
  grievance_status: string;
  department: string;
  owner_label: string;
  priority: string;
  status: string;
  deadline: string;
  depends_on: string[];
  blocked_reason: string | null;
  overdue: boolean;
  transfer_pending: boolean;
}

const FILTERS = [
  ['total', 'all', 'All tasks'],
  ['ready', 'ready', 'Ready to Start'],
  ['blocked', 'blocked', 'Waiting'],
  ['in_progress', 'in_progress', 'Work in Progress'],
  ['completed', 'completed', 'Completed'],
  ['overdue', 'overdue', 'Overdue'],
] as const;

const TaskCoordinationPage: React.FC = () => {
  const { user } = useAuthStore();
  const [filter, setFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState('');
  const { data, error } = useQuery({
    queryKey: ['task-board', user?.id, filter, search],
    queryFn: async () => (await apiClient.get<{ counts: Record<string, number>; tasks: Row[] }>(
      `/tasks/board?filter=${filter}&q=${encodeURIComponent(search)}`)).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    placeholderData: (previous) => previous,
  });
  const rows = data?.tasks ?? [];

  return (
    <main className="flex flex-col gap-4 p-4">
      <header>
        <h1 className="text-[22px] font-semibold"><Tr text="Department Coordination" /></h1>
        <p className="text-sm opacity-80"><Tr text="Linked tasks across departments. A grievance stays open until every required task is verified." /></p>
      </header>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6" role="group" aria-label="Filter tasks">
        {FILTERS.map(([count, value, text]) => (
          <button key={value} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}
            className={`rounded-[12px] border p-3 text-left ${filter === value ? 'border-blue-500 bg-blue-500/10' : 'border-line bg-surface'}`}>
            <span className="block text-[22px] font-semibold">{data?.counts[count] ?? '–'}</span>
            <span className="text-sm"><Tr text={text} /></span>
          </button>
        ))}
      </div>

      <input className="rounded-md border border-line bg-surface p-2 text-ink" aria-label="Search tasks" value={search}
        placeholder="Search by task ID, grievance ID, department or officer" onChange={(e) => setSearch(e.target.value)} />

      {error && <p role="alert" className="rounded-[8px] bg-block-bg text-block p-3 text-sm">{getApiErrorMessage(error, 'Tasks could not be loaded')}</p>}
      {!data && !error && <p className="text-sm"><Tr text="Loading tasks…" /></p>}
      {data && rows.length === 0 && <p className="text-sm"><Tr text="No tasks match this view." /></p>}

      {rows.length > 0 && (
        <div className="overflow-x-auto rounded-[12px] border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr>{['Task', 'Department and officer', 'Priority', 'Status', 'Deadline', 'Action'].map((h) => <th key={h} className="p-3"><Tr text={h} /></th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.task_id} className="border-t border-line align-top">
                  <td className="p-3">
                    <strong>{r.title}</strong>
                    <span className="block opacity-70">{r.task_id}</span>
                    <span className="block opacity-70">{r.ticket_id} · {r.grievance_title} · {STATUS_LABEL[r.grievance_status] ?? r.grievance_status}</span>
                  </td>
                  <td className="p-3">{r.department}<span className="block opacity-70">{r.owner_label}</span></td>
                  <td className="p-3">{r.priority}</td>
                  <td className="p-3">
                    <strong>{STATUS_LABEL[r.status] ?? r.status}</strong>
                    {r.blocked_reason && <span className="block">{r.blocked_reason}</span>}
                    {r.status === 'READY' && <span className="block opacity-80">{r.depends_on.length ? 'All dependencies completed. This task can start now.' : 'This task can start now.'}</span>}
                    {r.transfer_pending && <span className="block">Transfer Pending</span>}
                  </td>
                  <td className="p-3">{formatIstShort(r.deadline)}{r.overdue && <strong className="block text-block">Overdue</strong>}</td>
                  <td className="p-3">
                    <button type="button" className="underline" onClick={() => setSelected(selected === r.ticket_id ? '' : r.ticket_id)}>
                      {selected === r.ticket_id ? 'Close' : 'Open'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && <TaskBoard ticketId={selected} />}
    </main>
  );
};

export default TaskCoordinationPage;
