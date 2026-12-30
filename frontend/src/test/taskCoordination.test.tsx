import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import TaskCoordinationPage from '../pages/TaskCoordinationPage';
import { apiClient } from '../api/client';

vi.mock('../i18n/TranslatorProvider', () => ({ Tr: ({ text }: { text: string }) => <>{text}</> }));
vi.mock('../store/auth', () => ({ useAuthStore: () => ({ user: { id: 'u1', role: 'officer' } }) }));

afterEach(cleanup);

describe('TaskCoordinationPage', () => {
  it('shows counts, explains a waiting task and asks the server to filter and search', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: {
        counts: { total: 3, ready: 2, blocked: 1, in_progress: 0, completed: 0, overdue: 0 },
        tasks: [{ task_id: 'GRV-1-T3', ticket_id: 'GRV-1', title: 'Repair road', grievance_title: 'Burst pipe', grievance_status: 'OPEN',
          department: 'Roads', owner_label: 'Road team', priority: 'HIGH', status: 'BLOCKED', deadline: '2027-01-01T00:00:00Z',
          depends_on: ['GRV-1-T1'], blocked_reason: 'Waiting for Water to complete GRV-1-T1.', overdue: false, transfer_pending: false }],
      },
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <TaskCoordinationPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Waiting for Water to complete GRV-1-T1.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Overdue/ }));
    await waitFor(() => expect(get).toHaveBeenCalledWith('/tasks/board?filter=overdue&q='));
    fireEvent.change(screen.getByLabelText('Search tasks'), { target: { value: 'Road team' } });
    await waitFor(() => expect(get).toHaveBeenCalledWith('/tasks/board?filter=overdue&q=Road%20team'));
  });
});
