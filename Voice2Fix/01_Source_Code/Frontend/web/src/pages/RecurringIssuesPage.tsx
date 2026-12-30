import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../api/client';
import { useAuthStore } from '../store/auth';
import { formatIstShort } from '../utils/formatters';
import { buttonClass, cardClass, ErrorNote, Filters, inputClass, label } from '../components/evidence/shared';

interface Issue {
  issue_id: string; kind: string; location: string; category: string; department: string; grievance_count: number;
  first_reported: string; last_reported: string; last_resolved: string | null; repeat_failures: number;
  repair_attempts: number; status: string; high_recurrence: boolean; observation: string; recommendation: string;
  cause: string; assignee_id: string | null; ticket_ids: string[];
  durability_window_days?: number; reinspection_recommended?: boolean;
  repair_history?: { work_order_id: string; ticket_id: string; status: string; task_type: string; completed_at: string }[];
  reinspection_requests?: { work_order_id: string; ticket_id: string; prior_ticket_id?: string | null; prior_work_order_id?: string | null; status: string }[];
  timeline: { at: string; ticket_id: string; event: string }[];
}

const FILTERS = [
  ['all', 'All'], ['high', 'High recurrence'], ['failures', 'Repeat failures'],
  ['unresolved', 'Unresolved'], ['reopened', 'Reopened grievances'],
] as const;
const CAUSES = ['UNKNOWN', 'REPAIR_FAILED', 'NEW_DAMAGE', 'REPAIR_INCOMPLETE', 'WRONGLY_LINKED'];

const IssueCard: React.FC<{ issue: Issue; canEdit: boolean }> = ({ issue, canEdit }) => {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [remarks, setRemarks] = useState('');
  const [cause, setCause] = useState(issue.cause);
  const adjust = useMutation({
    mutationFn: async (body: Record<string, string>) => apiClient.post(`/recurring-issues/${issue.issue_id}`, { ...body, remarks }),
    onSuccess: () => {
      setRemarks('');
      void client.invalidateQueries({ queryKey: ['recurring'] });
    },
  });
  return (
    <article className={cardClass}>
      <h2 className="text-base font-semibold">
        {issue.kind === 'REPEAT_FAILURE' ? 'Repeat failure detected' : 'Similar reports'} · {issue.location}
      </h2>
      <p className="text-sm opacity-70">{issue.issue_id} · {issue.category} · {issue.department} · officer {issue.assignee_id ?? 'not named'}</p>
      <p className="text-sm">{issue.grievance_count} grievances, {issue.repair_attempts} earlier repair attempt(s), {issue.repeat_failures} repeat failure(s) · {label(issue.status)}{issue.high_recurrence ? ' · High recurrence' : ''}</p>
      <p className="text-sm opacity-70">First {formatIstShort(issue.first_reported)} · latest {formatIstShort(issue.last_reported)} · last repair {issue.last_resolved ? formatIstShort(issue.last_resolved) : 'none'}</p>
      <p className="mt-2 text-sm">{issue.observation}</p>
      <p className="text-sm"><strong>Recommended:</strong> {issue.recommendation}</p>
      <p className="text-sm">Assessed cause: {label(issue.cause)}</p>
      <p className="text-sm">Repair durability watch: {issue.durability_window_days ?? 30} days · {issue.reinspection_recommended ? 'repeat report occurred within the watch window' : 'no repeat report inside the watch window'}</p>
      {issue.repair_history?.map((repair) => (
        <p key={repair.work_order_id} className="text-sm opacity-70">Completed {repair.task_type.replaceAll('_', ' ').toLowerCase()} · {repair.work_order_id} · {formatIstShort(repair.completed_at)}</p>
      ))}
      {issue.reinspection_requests?.map((request) => (
        <p key={request.work_order_id} className="text-sm">Reinspection {request.work_order_id} · {label(request.status)}{request.prior_work_order_id ? ` · linked to work order ${request.prior_work_order_id}` : request.prior_ticket_id ? ` · linked to grievance ${request.prior_ticket_id}` : ''}</p>
      ))}
      <button type="button" className="mt-2 text-sm underline" onClick={() => setOpen(!open)}>{open ? 'Hide timeline' : 'Show timeline'}</button>
      {open && (
        <ol className="mt-2 flex flex-col gap-1 text-sm">
          {issue.timeline.map((e, i) => <li key={i}>{formatIstShort(e.at)} · <strong>{e.ticket_id}</strong> · {e.event}</li>)}
        </ol>
      )}
      {open && canEdit && (
        <div className="mt-3 flex flex-col gap-2">
          <input className={inputClass} aria-label="Remarks" placeholder="Remarks (required)" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <select className="rounded-md border border-line bg-surface p-2 text-sm" aria-label="Cause" value={cause} onChange={(e) => setCause(e.target.value)}>
              {CAUSES.map((c) => <option key={c} value={c}>{label(c)}</option>)}
            </select>
            <button type="button" className={buttonClass} onClick={() => adjust.mutate({ action: 'assess', cause })}>Record cause</button>
            {issue.ticket_ids.map((id) => (
              <button key={id} type="button" className={buttonClass} onClick={() => adjust.mutate({ action: 'unlink', ticket_id: id })}>Unlink {id}</button>
            ))}
            {issue.reinspection_recommended && issue.ticket_ids.length > 0 && (
              <button type="button" className={buttonClass} disabled={!remarks.trim() || adjust.isPending} onClick={() => adjust.mutate({ action: 'reinspect', ticket_id: issue.ticket_ids[issue.ticket_ids.length - 1] })}>Request linked reinspection</button>
            )}
          </div>
          {adjust.error && <ErrorNote message={getApiErrorMessage(adjust.error, 'The change was not saved')} />}
        </div>
      )}
    </article>
  );
};

const RecurringIssuesPage: React.FC = () => {
  const { user } = useAuthStore();
  const [filter, setFilter] = useState('all');
  const { data, error } = useQuery({
    queryKey: ['recurring', filter],
    queryFn: async () => (await apiClient.get<{ counts: Record<string, number>; by_department: Record<string, number>; issues: Issue[] }>(`/recurring-issues?filter=${filter}`)).data,
    placeholderData: (previous) => previous,
  });
  return (
    <main className="flex flex-col gap-4 p-4">
      <header>
        <h1 className="text-[22px] font-semibold">Recurring Issues</h1>
        <p className="text-sm opacity-80">Problems that come back. Each grievance stays separate and is only linked here.</p>
      </header>
      <Filters options={FILTERS} value={filter} counts={data?.counts} onChange={setFilter} />
      {data && Object.keys(data.by_department).length > 0 && (
        <p className="text-sm">By department: {Object.entries(data.by_department).map(([name, n]) => `${name} ${n}`).join(' · ')}</p>
      )}
      <ErrorNote message={error ? getApiErrorMessage(error, 'Recurring issues could not be loaded') : ''} />
      {!data && !error && <p className="text-sm">Loading…</p>}
      {data && data.issues.length === 0 && <p className="text-sm">No recurring problems in this view.</p>}
      {data?.issues.map((issue) => <IssueCard key={issue.issue_id} issue={issue} canEdit={user?.role !== 'department'} />)}
    </main>
  );
};

export default RecurringIssuesPage;
