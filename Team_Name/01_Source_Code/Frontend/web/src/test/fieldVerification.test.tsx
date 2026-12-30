import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import FieldVerificationPage from '../pages/FieldVerificationPage';
import { apiClient } from '../api/client';

const row = {
  evidence_id: 'EVD-1', ticket_id: 'GRV-DEMO-002', version: 1, department: 'Electricity', officer_name: 'Power',
  category: 'Streetlight', created_at: '2026-12-30T10:00:00Z', review_status: 'PENDING_REVIEW', overall: 'SUSPICIOUS',
  priority: 'HIGH', duplicate_warning: true, location_status: 'GPS_NOT_AVAILABLE', timestamp_status: 'MISSING',
};
const detail = {
  grievance: { ticket_id: 'GRV-DEMO-002', description: 'Broken streetlight', category: 'Streetlight', location: 'Hospital', department: 'Electricity', status: 'ASSIGNED' },
  complaint_photos: [], blocked_reason: null,
  submissions: [{
    ...row, description: 'Fixed', completion_date: '2026-12-30', remarks: '', recommended_action: 'Inspect', caveat: 'Not proof.',
    can_review: true, photos: [], matches: [], ai: { available: false },
    findings: [{ category: 'SUSPICIOUS', check: 'reuse:after', message: 'Exact image match.' }],
    location: { status: 'GPS_NOT_AVAILABLE', distance_m: null, tolerance_m: 300 },
    timestamps: { status: 'MISSING', uploaded_at: '2026-12-30T10:00:00Z', claimed_completion: '2026-12-30', photos: [] },
    history: [],
  }],
};

describe('Field verification', () => {
  it('lists a suspicious case and sends the reviewer decision', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => ({
      data: url.startsWith('/evidence') ? { counts: { suspicious: 1 }, cases: [row] } : detail,
    }) as never);
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} } as never);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <FieldVerificationPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Duplicate warning')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Review' }));
    expect(await screen.findByText('Exact image match.')).toBeTruthy();
    expect(screen.getByText(/no vision model answered/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Reviewer remarks/), { target: { value: 'Send a fresh photo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Request more evidence' }));
    await vi.waitFor(() => expect(post).toHaveBeenCalledWith('/evidence/EVD-1/review', { action: 'request_more', remarks: 'Send a fresh photo' }));
  });
});
