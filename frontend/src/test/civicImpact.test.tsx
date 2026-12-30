import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CivicImpactDashboard from '../pages/dept/CivicImpactDashboard';
import { apiClient } from '../api/client';

const incident = {
  incident_id: 'INC-1', category: 'Water Supply', subcategory: '', locality: 'Shivaji Nagar', taluka: 'Nanded',
  department: 'Water', department_id: 'D1', status: 'ASSIGNED', complaint_count: 3, restricted: false,
  sla_deadline: null, score: 71.5, band: 'HIGH', state: 'PROVISIONAL', evidence_completeness: 80, confidence: 'MEDIUM',
  missing_factors: ['Population impact'], calculation: 'Normalised over the known factors only.',
  alerts: [{ code: 'UNASSIGNED', reason: 'High civic impact and no department is assigned.' }],
  attention_reason: 'High civic impact and no department is assigned.', next_step: 'Forward it.',
};
const factor = {
  label: 'Severity', status: 'KNOWN', score: 70, weight: 0.3, contribution: 26.3, confidence: 0.8,
  evidence: ['Intake severity assessment'], sources: ['category_master'], observed_at: null, missing_reason: '',
};
const detail = {
  ...incident,
  factors: {
    severity: factor,
    population: {
      ...factor, label: 'Population impact', status: 'UNKNOWN', score: null, contribution: null, evidence: [],
      sources: [], missing_reason: 'No household figure is recorded.',
    },
  },
  complaints: [{ ticket_id: 'GRV-1', status: 'ASSIGNED', priority: 'HIGH', reported_at: null }],
  possible_associations: [], resolution_history: [], actions: [],
};
const responses: Record<string, unknown> = {
  '/civic/overview': {
    total: 7, critical: 0, high: 1, medium: 6, low: 0, requires_attention: 1, incomplete_evidence: 2,
    disclaimer: 'A decision aid.', uses_synthetic_history: true,
  },
  '/civic/incidents': { total: 1, incidents: [incident] },
  '/civic/alerts': { alerts: [incident] },
  '/civic/hotspots': { areas: [] },
  '/civic/incidents/INC-1': detail,
};

describe('Civic Impact dashboard', () => {
  it('shows real results, explains missing data and records an officer action', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => ({ data: responses[url] }) as never);
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} } as never);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <CivicImpactDashboard />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Incidents analysed')).toBeTruthy();
    expect(screen.getByText(/SYNTHETIC demonstration data/)).toBeTruthy();
    fireEvent.click(await screen.findByRole('button', { name: 'Open INC-1' }));
    expect(await screen.findByText('No household figure is recorded.')).toBeTruthy();
    expect(screen.getByText('Unknown')).toBeTruthy();
    const inspect = screen.getByRole('button', { name: 'Recommend inspection' }) as HTMLButtonElement;
    expect(inspect.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Reason/), { target: { value: 'Check the pipeline' } });
    fireEvent.click(inspect);
    await vi.waitFor(() => expect(post).toHaveBeenCalledWith(
      '/civic/incidents/INC-1/actions', { action: 'RECOMMEND_INSPECTION', reason: 'Check the pipeline' },
    ));
  });
});
