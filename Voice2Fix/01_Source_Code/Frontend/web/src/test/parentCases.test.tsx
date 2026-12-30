import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ParentCasesPage from '../pages/ParentCasesPage';
import { apiClient } from '../api/client';

const summary = {
  ticket_id: 'GRV-1', complaint: 'Drain blocked and road damaged', parent_department_id: 'D023',
  parent_department_name: 'Sewer Maintenance Cell', parent_officer_name: 'Drain', selection_reason: 'Owns the cause.',
  parent_case_status: 'AWAITING_PARENT_APPROVAL', coordination_status: 'READY_FOR_APPROVAL', overall_priority: 'HIGH',
  overall_sla_deadline: null, parent_sla_breached: false, critical_task_overdue: false,
  assigned_execution_departments: ['Road Inspection Cell', 'Sewer Maintenance Cell'], total_tasks: 2,
  completed_tasks: 2, blocked_tasks: 0, overdue_tasks: 0, completion_percent: 100,
};
const detail = {
  ...summary, can_approve: true, closure: null, events: [],
  tasks: [{
    task_id: 'GRV-1-T1', title: 'Blocked drainage', department: 'Sewer Maintenance Cell', owner_label: 'Drain',
    status: 'COMPLETED', priority: 'HIGH', deadline: '2026-12-30T10:00:00Z', depends_on: [], blocked_reason: null,
    overdue: false, completion: { note: 'Cleared', evidence_url: null, submitted_by_name: 'Drain' }, verified_by: 'Officer',
  }],
};

describe('Parent cases', () => {
  it('shows one card per complaint and approves consolidated closure', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => ({
      data: url === '/parent-cases' ? { cases: [summary] } : detail,
    }) as never);
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} } as never);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ParentCasesPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Ready for your approval')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Open GRV-1' }));
    const approve = await screen.findByRole('button', { name: 'Approve consolidated closure' }) as HTMLButtonElement;
    expect(approve.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Note/), { target: { value: 'All work confirmed' } });
    fireEvent.click(approve);
    await vi.waitFor(() => expect(post).toHaveBeenCalledWith(
      '/parent-cases/GRV-1/approve-closure', { note: 'All work confirmed' },
    ));
  });
});
