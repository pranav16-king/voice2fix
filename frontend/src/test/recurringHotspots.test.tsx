import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { RecurringHotspotsPanel } from '../components/cmd/RecurringHotspotsPanel';

vi.mock('../api/hotspots', () => ({
  fetchRecurringHotspots: vi.fn().mockResolvedValue({
    lookback_days: 365,
    reference_end_date: '2026-12-30',
    data_provenance: 'SYNTHETIC_ARCHIVE + LIVE_DATABASE',
    burst_window_days: 7,
    distinct_gap_days: 30,
    summary: {
      recurring_hotspots: 1,
      post_repair_hotspots: 1,
      cross_category_signals: 1,
      single_incident_bursts_excluded: 1,
      pending_inspections: 0,
      approved_inspections: 0,
    },
    hotspots: [
      {
        hotspot_id: 'HSP-BHOKAR-1234',
        locality: 'Bhokar Town',
        normalized_locality: 'bhokar town',
        taluka: 'Bhokar',
        pattern_type: 'CROSS_CATEGORY_SIGNAL',
        is_recurring: true,
        is_cross_category: true,
        root_cause_code: 'UNDERGROUND_PIPE_LEAK',
        root_cause_title: 'Possible underground water or sewer pipe damage',
        root_cause_hypothesis: 'Repeated water leaks alongside road repairs may indicate pipe damage.',
        confidence_level: 'MEDIUM',
        verified: false,
        independent_incidents: 3,
        total_reports: 3,
        post_repair_returns: 2,
        span_days: 140,
        explanation: '3 separate episodes across 140 days.',
        uncertainty_factors: ['No verified physical pipe ID stored.'],
        department_ids: ['D021', 'D022'],
        departments: ['Road Inspection Cell', 'Water Operations Cell'],
        data_provenance: 'SYNTHETIC_ARCHIVE',
        proposed_inspection: {
          title: 'Joint Water Main & Road Sub-Base Preventive Inspection',
          departments: ['Road Inspection Cell', 'Water Operations Cell'],
          department_ids: ['D021', 'D022'],
          checklist: ['Pressure-test water supply mains'],
          requires_officer_review: true,
          auto_dispatched: false,
        },
        cited_cases: [
          {
            episode_number: 1,
            primary_case_id: 'H-BK-1',
            incident_id: null,
            linked_case_ids: ['H-BK-1'],
            report_count: 1,
            source: 'SYNTHETIC_ARCHIVE',
            category_id: 'C003',
            category: 'Water Supply',
            subcategory: 'Pipeline leakage',
            department_id: 'D022',
            department: 'Water Operations Cell',
            locality: 'Bhokar Town',
            taluka: 'Bhokar',
            submitted_date: '2026-06-01',
            last_reported_date: '2026-06-01',
            resolved_date: '2026-06-05',
            status: 'RESOLVED',
            reopened: false,
            post_repair_return: false,
            gap_days_from_previous: null,
          },
        ],
        existing_inspection: null,
      },
    ],
    single_incident_bursts: [
      {
        hotspot_id: 'HSP-VAZIRABAD-9999',
        locality: 'Vazirabad',
        normalized_locality: 'vazirabad',
        taluka: 'Nanded',
        pattern_type: 'SINGLE_INCIDENT_BURST',
        is_recurring: false,
        independent_incidents: 1,
        total_reports: 3,
        span_days: 2,
        explanation: 'All 3 reports belong to one ongoing leak.',
        cited_cases: [],
      },
    ],
    inspections: [],
  }),
  compareBurstVsRecurring: vi.fn().mockResolvedValue({
    data_provenance: 'SYNTHETIC_ARCHIVE + LIVE_DATABASE',
    burst_window_days: 7,
    distinct_gap_days: 30,
    single_incident_burst: {
      hotspot_id: 'HSP-VAZIRABAD-9999',
      locality: 'Vazirabad',
      normalized_locality: 'vazirabad',
      taluka: 'Nanded',
      pattern_type: 'SINGLE_INCIDENT_BURST',
      is_recurring: false,
      independent_incidents: 1,
      total_reports: 3,
      span_days: 2,
      explanation: 'All 3 reports belong to one ongoing leak.',
      cited_cases: [],
    },
    recurring_hotspot: {
      hotspot_id: 'HSP-BHOKAR-1234',
      locality: 'Bhokar Town',
      normalized_locality: 'bhokar town',
      taluka: 'Bhokar',
      pattern_type: 'CROSS_CATEGORY_SIGNAL',
      is_recurring: true,
      is_cross_category: true,
      root_cause_code: 'UNDERGROUND_PIPE_LEAK',
      root_cause_title: 'Possible underground water or sewer pipe damage',
      root_cause_hypothesis: 'Repeated water leaks alongside road repairs may indicate pipe damage.',
      confidence_level: 'MEDIUM',
      verified: false,
      independent_incidents: 3,
      total_reports: 3,
      post_repair_returns: 2,
      span_days: 140,
      explanation: '3 separate episodes across 140 days.',
      uncertainty_factors: ['No verified physical pipe ID stored.'],
      department_ids: ['D021', 'D022'],
      departments: ['Road Inspection Cell', 'Water Operations Cell'],
      data_provenance: 'SYNTHETIC_ARCHIVE',
      proposed_inspection: {
        title: 'Joint Water Main & Road Sub-Base Preventive Inspection',
        departments: ['Road Inspection Cell', 'Water Operations Cell'],
        department_ids: ['D021', 'D022'],
        checklist: ['Pressure-test water supply mains'],
        requires_officer_review: true,
        auto_dispatched: false,
      },
      cited_cases: [],
      existing_inspection: null,
    },
    why_only_recurring_counts: ['Only the second pattern triggers a preventive inspection proposal.'],
  }),
  reviewHotspotInspection: vi.fn().mockResolvedValue({
    inspection_id: 'INS-1',
    hotspot_id: 'HSP-BHOKAR-1234',
    status: 'APPROVED',
  }),
}));

vi.mock('../i18n/TranslatorProvider', () => ({
  Tr: ({ text }: { text: string }) => <>{text}</>,
  useTr: (text: string) => text,
}));

afterEach(() => {
  cleanup();
});

describe('RecurringHotspotsPanel (Extension 06)', () => {
  it('renders comparison card, expands cited evidence & uncertainty, and approves inspection', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <RecurringHotspotsPanel />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByText('NOT recurring')).toBeTruthy());
    expect(screen.getByText('Recurring problem')).toBeTruthy();
    expect(screen.getByText('Only the second pattern triggers a preventive inspection proposal.')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Inspect evidence' }));
    expect(screen.getByText('H-BK-1')).toBeTruthy();
    expect(screen.getByText('No verified physical pipe ID stored.')).toBeTruthy();
    expect(screen.getByText('Pressure-test water supply mains')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Approve inspection' }));
    expect(screen.getByText('Approve preventive inspection')).toBeTruthy();
  });
});
