import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { STATUS_LABEL, TaskBoard } from './TaskBoard';

interface MyTask {
  task_id: string;
  ticket_id: string;
  title: string;
  status: string;
  deadline: string;
  waiting_for: string[];
}

/** Linked tasks for the officer's department, including grievances owned by another department. */
export const MyTasks: React.FC = () => {
  const { user } = useAuthStore();
  const [open, setOpen] = useState('');
  const { data } = useQuery({
    queryKey: ['my-tasks', user?.id],
    queryFn: async () => (await apiClient.get<{ tasks: MyTask[] }>('/tasks/mine')).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  if (!Array.isArray(data?.tasks) || data.tasks.length === 0) return null;
  return (
    <section className="rounded-[12px] border border-line bg-surface p-4 flex flex-col gap-2" aria-label="My linked tasks">
      <h2 className="text-[16px] font-semibold"><Tr text="My linked tasks" /></h2>
      {data.tasks.map((t) => (
        <button key={t.task_id} type="button" className="rounded-[8px] border border-line p-3 text-left text-sm"
          onClick={() => setOpen(open === t.ticket_id ? '' : t.ticket_id)}>
          <strong>{t.title}</strong> · {t.ticket_id} · {STATUS_LABEL[t.status] ?? t.status}
          {t.waiting_for.length > 0 && <span> (waiting for {t.waiting_for.join(', ')})</span>}
          <span className="opacity-70"> · {formatIstShort(t.deadline)}</span>
        </button>
      ))}
      {open && <TaskBoard ticketId={open} />}
    </section>
  );
};
