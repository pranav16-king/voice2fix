import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../api/client';
import { buttonClass, cardClass, ErrorNote, inputClass, label } from '../components/evidence/shared';
import { useAuthStore } from '../store/auth';
import { formatIstShort } from '../utils/formatters';

interface Summary {
  ticket_id: string; complaint: string; parent_department_id: string; parent_department_name: string;
  parent_officer_id: string | null; parent_officer_name: string | null; selection_reason: string; parent_case_status: string; coordination_status: string;
  overall_priority: string; overall_sla_deadline: string | null; parent_sla_breached: boolean;
  critical_task_overdue: boolean; assigned_execution_departments: string[]; total_tasks: number;
  completed_tasks: number; blocked_tasks: number; overdue_tasks: number; completion_percent: number;
}
interface Task {
  task_id: string; title: string; department: string; owner_label: string; status: string; priority: string;
  deadline: string; depends_on: string[]; blocked_reason: string | null; overdue: boolean;
  escalation?: { level: number; owner_label: string; needs_human: boolean } | null;
  completion: { note: string; evidence_url: string | null; submitted_by_name: string } | null;
  verified_by: string | null;
}
interface Detail extends Summary {
  tasks: Task[]; can_approve: boolean; closure: { by: string; note: string; at: string } | null;
  events: { event_id: string; message: string; at: string }[];
}

const COORDINATION: Record<string, string> = {
  ATTENTION: 'Needs attention', READY_FOR_APPROVAL: 'Ready for your approval',
  WAITING_ON_DEPENDENCY: 'Waiting on a prerequisite', ON_TRACK: 'On track', CLOSED: 'Closed',
};

const Progress: React.FC<{ percent: number }> = ({ percent }) => (
  <div className="h-2 rounded-full border border-line" role="progressbar" aria-valuenow={percent} aria-valuemin={0}
    aria-valuemax={100} aria-label="Completion">
    <div className="h-full rounded-full bg-blue-500" style={{ width: `${percent}%` }} />
  </div>
);

const TaskCard: React.FC<{
  task: Task; tasks: Task[]; note: string; busy: boolean; onAct: (action: string, taskId: string) => void;
}> = ({ task, tasks, note, busy, onAct }) => {
  const finished = task.status === 'COMPLETED' || task.status === 'CANCELLED';
  const ready = note.trim().length >= 5 && !busy;
  return (
    <li className="rounded-md border border-line p-3">
      <div className="flex flex-wrap justify-between gap-2">
        <strong>{task.title}</strong>
        <span className={`text-sm font-medium ${task.overdue ? 'text-block' : ''}`}>
          {label(task.status)}{task.overdue ? ' · Overdue' : ''}
          {task.escalation?.needs_human
            ? ' · Needs a person to decide'
            : task.escalation && task.escalation.level > 1 ? ` · Escalated to ${task.escalation.owner_label}` : ''}
        </span>
      </div>
      <p className="text-sm opacity-80">
        {task.department} · {task.owner_label} · priority {label(task.priority)} · due {formatIstShort(task.deadline)}
      </p>
      {task.depends_on.length > 0 && (
        <p className="text-sm">
          Needs first: {task.depends_on.map((id) => tasks.find((t) => t.task_id === id)?.title ?? id).join(', ')}
        </p>
      )}
      {task.blocked_reason && <p className="text-sm opacity-80">{task.blocked_reason}</p>}
      {task.completion && (
        <p className="text-sm">
          Reported by {task.completion.submitted_by_name}: {task.completion.note}
          {task.completion.evidence_url ? ` · evidence ${task.completion.evidence_url}` : ''}
          {' · '}{task.verified_by ? `verified by ${task.verified_by}` : 'not yet verified'}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {!finished && (
          <button type="button" className={buttonClass} disabled={!ready} onClick={() => onAct('request-update', task.task_id)}>
            Request update
          </button>
        )}
        {task.overdue && (
          <button type="button" className={buttonClass} disabled={!ready} onClick={() => onAct('escalate-task', task.task_id)}>
            Escalate delay
          </button>
        )}
        {task.status === 'COMPLETED' && (
          <button type="button" className={buttonClass} disabled={!ready} onClick={() => onAct('reopen-task', task.task_id)}>
            Reopen task
          </button>
        )}
      </div>
    </li>
  );
};

const CaseDetail: React.FC<{ id: string; onClose: () => void }> = ({ id, onClose }) => {
  const client = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const [note, setNote] = useState('');
  const [department, setDepartment] = useState('');
  const [ownerUserId, setOwnerUserId] = useState('');
  const detail = useQuery({
    queryKey: ['parent-cases', id],
    queryFn: async () => (await apiClient.get<Detail>(`/parent-cases/${id}`)).data,
  });
  const officers = useQuery({
    queryKey: ['parent-case-officers', department],
    enabled: department.trim().length >= 2,
    queryFn: async () => (await apiClient.get<{ officers: { user_id: string; name: string }[] }>(
      `/tasks/officers?department_id=${encodeURIComponent(department.trim())}`)).data.officers,
    retry: false,
  });
  useEffect(() => {
    if (!detail.data) return;
    setDepartment(detail.data.parent_department_id);
    setOwnerUserId(detail.data.parent_officer_id ?? '');
  }, [detail.data?.ticket_id, detail.data?.parent_department_id, detail.data?.parent_officer_id]);
  const done = () => {
    setNote('');
    void client.invalidateQueries({ queryKey: ['parent-cases'] });
  };
  const act = useMutation({
    mutationFn: async ({ action, taskId }: { action: string; taskId?: string }) =>
      apiClient.post(`/parent-cases/${id}/${action}`, taskId ? { note, task_id: taskId } : { note }),
    onSuccess: done,
  });
  const change = useMutation({
    mutationFn: async () => apiClient.put(`/parent-cases/${id}/department`, {
      department_id: department.trim(), owner_user_id: ownerUserId || null, reason: note.trim(),
    }),
    onSuccess: done,
  });
  const item = detail.data;
  const failed = act.error ?? change.error ?? detail.error;
  return (
    <section className={cardClass} aria-label="Parent case detail">
      <div className="flex items-start justify-between gap-2">
        <h2 className="text-base font-semibold">{id}</h2>
        <button type="button" className={buttonClass} onClick={onClose}>Close</button>
      </div>
      <ErrorNote message={failed ? getApiErrorMessage(failed) : ''} />
      {item && (
        <div className="mt-2 flex flex-col gap-3">
          <p className="text-sm">{item.complaint}</p>
          <p className="text-sm">
            <strong>Accountable owner:</strong> {item.parent_department_name} · {item.parent_officer_name ?? 'department duty officer'}
          </p>
          <p className="text-sm opacity-70">{item.selection_reason}</p>
          <p className="text-sm">
            {item.completed_tasks} of {item.total_tasks} tasks complete · overall deadline{' '}
            {item.overall_sla_deadline ? formatIstShort(item.overall_sla_deadline) : 'not set'}
          </p>
          <Progress percent={item.completion_percent} />
          {item.parent_sla_breached && <ErrorNote message="The overall resolution deadline has passed." />}
          {item.critical_task_overdue && <ErrorNote message="A high priority task is overdue." />}
          <label className="text-sm">
            Note (required for any action)
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <ul className="flex flex-col gap-2">
            {item.tasks.map((task) => (
              <TaskCard key={task.task_id} task={task} tasks={item.tasks} note={note} busy={act.isPending}
                onAct={(action, taskId) => act.mutate({ action, taskId })} />
            ))}
          </ul>
          {item.closure && (
            <p className="text-sm">Closure approved by {item.closure.by}: {item.closure.note}</p>
          )}
          {item.can_approve && (
            <button type="button" className={buttonClass} disabled={note.trim().length < 5 || act.isPending}
              onClick={() => act.mutate({ action: 'approve-closure' })}>
              Approve consolidated closure
            </button>
          )}
          {(role === 'supervisor' || role === 'admin') && (
            <div className="flex flex-col gap-2 rounded-md border border-line p-3">
              <strong className="text-sm">Update accountable owner</strong>
              <div className="flex flex-wrap items-end gap-2">
              <label className="text-sm">
                Parent department ID
                <input className={inputClass} value={department} onChange={(e) => setDepartment(e.target.value)} />
              </label>
              <label className="text-sm">
                Responsible officer
                <select className={inputClass} value={ownerUserId} onChange={(e) => setOwnerUserId(e.target.value)}>
                  <option value="">Use department routing recommendation</option>
                  {(officers.data ?? []).map((officer) => <option key={officer.user_id} value={officer.user_id}>{officer.name}</option>)}
                </select>
              </label>
              <button type="button" className={buttonClass} disabled={!department.trim() || note.trim().length < 5 || change.isPending}
                onClick={() => change.mutate()}>
                Save accountable owner
              </button>
              </div>
              {officers.isError && <ErrorNote message={getApiErrorMessage(officers.error, 'Department officers could not be loaded')} />}
              <p className="m-0 text-xs opacity-70">Officer choices are validated against the selected department’s active routing profile by the server.</p>
            </div>
          )}
          <details className="text-sm">
            <summary>History</summary>
            {item.events.map((e) => <p key={e.event_id}>{formatIstShort(e.at)} · {e.message}</p>)}
          </details>
        </div>
      )}
    </section>
  );
};

const ParentCasesPage: React.FC = () => {
  const [selected, setSelected] = useState('');
  const list = useQuery({
    queryKey: ['parent-cases'],
    queryFn: async () => (await apiClient.get<{ cases: Summary[] }>('/parent-cases')).data,
  });
  const cases = list.data?.cases ?? [];
  return (
    <div className="flex flex-col gap-4 p-4">
      <header>
        <h1 className="text-xl font-semibold">Parent Cases</h1>
        <p className="text-sm opacity-70">One card per complaint. The parent department coordinates every task under it.</p>
      </header>
      <ErrorNote message={list.isError ? getApiErrorMessage(list.error) : ''} />
      {list.isLoading && <p className="text-sm opacity-70">Loading cases…</p>}
      {list.data && cases.length === 0 && <p className="text-sm opacity-70">No multi-department cases yet.</p>}
      <div className={`grid gap-4 ${selected ? 'xl:grid-cols-2' : ''}`}>
        <ul className="flex flex-col gap-3">
          {cases.map((item) => (
            <li key={item.ticket_id} className={cardClass}>
              <div className="flex flex-wrap justify-between gap-2">
                <strong>{item.ticket_id}</strong>
                <span className={`text-sm font-medium ${item.coordination_status === 'ATTENTION' ? 'text-block' : ''}`}>
                  {COORDINATION[item.coordination_status] ?? label(item.coordination_status)}
                </span>
              </div>
              <p className="text-sm">{item.complaint.slice(0, 140)}</p>
              <p className="text-sm opacity-80">
                Parent: {item.parent_department_name} · priority {label(item.overall_priority)}
              </p>
              <p className="text-sm opacity-70">
                With {item.assigned_execution_departments.join(', ')} · {item.completed_tasks}/{item.total_tasks} done
                {item.blocked_tasks > 0 && ` · ${item.blocked_tasks} waiting`}
                {item.overdue_tasks > 0 && ` · ${item.overdue_tasks} overdue`}
              </p>
              <div className="my-2"><Progress percent={item.completion_percent} /></div>
              <button type="button" className={buttonClass} onClick={() => setSelected(item.ticket_id)}
                aria-label={`Open ${item.ticket_id}`}>
                Open case
              </button>
            </li>
          ))}
        </ul>
        {selected && <CaseDetail key={selected} id={selected} onClose={() => setSelected('')} />}
      </div>
    </div>
  );
};

export default ParentCasesPage;
