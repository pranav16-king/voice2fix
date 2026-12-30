import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TaskBoard } from '../components/tasks/TaskBoard';
import { apiClient } from '../api/client';

vi.mock('../i18n/TranslatorProvider', () => ({ Tr: ({ text }: { text: string }) => <>{text}</> }));
vi.mock('../store/auth', () => ({ useAuthStore: () => ({ user: { id: 'u1', role: 'admin', department_id: null } }) }));

const task = (over: object) => ({
  task_id: 'GRV-1-T1', title: 'Repair pipe', department_id: 'D022', department: 'Water', owner_label: 'Water team',
  deadline: '2027-01-01T00:00:00Z', status: 'READY', depends_on: [], blocked_reason: null, transfers: [],
  transfer_options: [{ department_id: 'D001', department: 'Works' }], loop: null, ...over,
});

const show = (tasks: object[]) => {
  const escalations = tasks.some((t) => (t as { loop?: unknown }).loop)
    ? [{ escalation_id: 'ESC-1', task_id: 'GRV-1-T1', ticket_id: 'GRV-1', departments: [], transfer_count: 2, pattern: 'A -> B -> A',
        why: 'Returned without progress.', last_transfer_reason: 'x', current_department: 'Water', accountable_officer: 'Water team',
        created_at: '2027-01-01T00:00:00Z', status: 'PENDING_REVIEW', interventions: [] }]
    : [];
  vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { summary: 'Burst pipe', overall_status: 'OPEN', tasks, escalations } });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <TaskBoard ticketId="GRV-1" />
    </QueryClientProvider>,
  );
};

describe('TaskBoard', () => {
  afterEach(cleanup);

  it('shows what can start and what waits, and completes a ready task', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} });
    show([
      task({}),
      task({ task_id: 'GRV-1-T2', title: 'Repair road', department: 'Roads', status: 'BLOCKED',
        depends_on: ['GRV-1-T1'], blocked_reason: 'Waiting for: Repair pipe (Water)' }),
    ]);
    expect(await screen.findByText('Waiting for: Repair pipe (Water)')).toBeTruthy();
    expect(screen.getByLabelText('then')).toBeTruthy();
    expect(screen.getAllByText('Start work')).toHaveLength(1);
    fireEvent.click(screen.getByText('Submit completion'));
    fireEvent.change(screen.getByLabelText('Work done'), { target: { value: 'Pipe replaced' } });
    fireEvent.click(screen.getByText('Save'));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/tasks/GRV-1-T1/complete', { note: 'Pipe replaced', evidence_url: '' }));
  });

  it('explains a hand-off loop and offers only the senior decision', async () => {
    show([task({ status: 'HANDOFF_LOOP_DETECTED', loop: { why: 'Water already passed this task away.', sequence: [], detected_at: '' } })]);
    expect(await screen.findByText(/Water already passed this task away/)).toBeTruthy();
    expect(screen.queryByText('Transfer task')).toBeNull();
    expect(screen.getByText('Approve reassignment')).toBeTruthy();
  });

  it('lets staff review and save a dependency change through the task API', async () => {
    const put = vi.spyOn(apiClient, 'put').mockResolvedValue({ data: {} } as never);
    show([
      task({ task_id: 'GRV-1-T1', title: 'Inspect road', status: 'READY' }),
      task({ task_id: 'GRV-1-T2', title: 'Repair pipe', status: 'BLOCKED', depends_on: ['GRV-1-T1'] }),
    ]);
    const cards = await screen.findAllByRole('article');
    fireEvent.click(within(cards[1]).getByRole('button', { name: 'Edit dependencies' }));
    fireEvent.click(screen.getByLabelText('Inspect road · Water'));
    fireEvent.change(screen.getByLabelText('Reason for removing dependency'), { target: { value: 'The sequence was entered incorrectly.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save dependencies' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/tasks/GRV-1-T2/dependencies', {
      depends_on: [], reason: 'The sequence was entered incorrectly.',
    }));
  });
});
