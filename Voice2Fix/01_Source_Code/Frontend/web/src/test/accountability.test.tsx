import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient } from '../api/client';
import { AccountabilityPage } from '../pages/cmd/AccountabilityPage';
import { DepartmentAccountabilityPage } from '../pages/dept/DepartmentAccountabilityPage';
import { GrievanceAccountabilityCard } from '../components/accountability/GrievanceAccountabilityCard';

function wrap(node: React.ReactElement, route = '/cmd/accountability') {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <TranslatorProvider>
          <MemoryRouter initialEntries={[route]}>{node}</MemoryRouter>
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe('Civic Impact & Department Accountability', () => {
  beforeEach(() => {
    window.localStorage.clear();
    // Minimal ResizeObserver stub so Recharts ResponsiveContainer mounts cleanly in jsdom.
    class ResizeObserverMock {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
    vi.stubGlobal('ResizeObserver', ResizeObserverMock);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    useAuthStore.setState({ user: null, token: null, isAuthenticated: false });
  });

  it('renders honest empty state for admin with Configuration Required and no fake numbers', async () => {
    useAuthStore.setState({
      token: 'tok',
      isAuthenticated: true,
      user: { id: 'U1', name: 'Admin', email: 'admin@voice2fix.gov', role: 'admin' },
    });

    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path === '/accountability/summary') {
        return {
          data: {
            configuration_required: true,
            average_score_bp: null,
            total_deduction_bp: null,
            total_recovery_bp: null,
            net_change_bp: null,
            departments_evaluated: null,
            departments_total: null,
            overdue_grievances: null,
            affected_population_confirmed: null,
            affected_population_estimated: null,
            financial_impact_confirmed_paise: null,
            financial_impact_estimated_paise: null,
          },
        };
      }
      if (path === '/accountability/rankings') {
        return {
          data: {
            period: null,
            configuration_required: true,
            scoring_policy_version: null,
            rankings: [
              {
                department_id: 'WATER',
                department_name: 'Water Supply',
                department_code: 'WTR',
                current_score_bp: null,
                evaluated: false,
              },
            ],
          },
        };
      }
      if (path === '/accountability/data-sources') {
        return { data: { data_sources: [] } };
      }
      if (path === '/accountability/departments/WATER') {
        return {
          data: {
            department_id: 'WATER',
            department_name: 'Water Supply',
            department_code: 'WTR',
            current_score_bp: null,
            configuration_required: true,
          },
        };
      }
      if (path === '/accountability/departments/WATER/transactions') {
        return { data: { transactions: [], total: 0 } };
      }
      return { data: {} };
    });

    wrap(<AccountabilityPage />);

    expect(await screen.findByText('Configuration Required')).toBeInTheDocument();
    expect(screen.getByText('— / 100.00')).toBeInTheDocument();
    expect(screen.getByText('Awaiting verified performance records')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Department Profile' }));

    expect((await screen.findAllByText('No verified transactions available')).length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText(
        'Point changes will appear after actual performance events are recorded. Every score change requires a policy rule and supporting evidence.',
      ),
    ).toBeInTheDocument();
  });

  it('renders populated admin ledger with exact two-decimal scores and opens transaction detail drawer', async () => {
    useAuthStore.setState({
      token: 'tok',
      isAuthenticated: true,
      user: { id: 'U1', name: 'Admin', email: 'admin@voice2fix.gov', role: 'admin' },
    });

    const tx = {
      tx_id: 'TX-1001',
      department_id: 'WATER',
      department_name: 'Water Supply',
      event_type: 'SLA_OVERDUE_PENALTY',
      reason: 'Attributable delay past SLA deadline',
      ticket_id: 'GRV-9001',
      work_order_id: 'WO-42',
      previous_score_bp: 10000,
      delta_bp: -1,
      updated_score_bp: 9999,
      policy_version: 'v1.0.0',
      verification_status: 'VERIFIED',
      created_at: '2026-12-30T10:00:00Z',
    };

    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path === '/accountability/summary') {
        return {
          data: {
            configuration_required: false,
            scoring_policy_version: 'v1.0.0',
            average_score_bp: 9999,
            total_deduction_bp: -1,
            total_recovery_bp: 0,
            net_change_bp: -1,
            departments_evaluated: 1,
            departments_total: 1,
          },
        };
      }
      if (path === '/accountability/rankings') {
        return {
          data: {
            period: null,
            configuration_required: false,
            scoring_policy_version: 'v1.0.0',
            rankings: [
              {
                rank: 1,
                department_id: 'WATER',
                department_name: 'Water Supply',
                department_code: 'WTR',
                current_score_bp: 9999,
                net_change_bp: -1,
                total_deduction_bp: -1,
                total_recovery_bp: 0,
                score_status: 'ELIGIBLE',
                evaluated: true,
              },
            ],
          },
        };
      }
      if (path === '/accountability/data-sources') {
        return { data: { data_sources: [] } };
      }
      if (path === '/accountability/departments/WATER') {
        return {
          data: {
            department_id: 'WATER',
            department_name: 'Water Supply',
            department_code: 'WTR',
            rank: 1,
            current_score_bp: 9999,
            total_deduction_bp: -1,
            total_recovery_bp: 0,
            net_change_bp: -1,
            resolved_within_sla: 9,
            sla_breaches: 1,
          },
        };
      }
      if (path === '/accountability/departments/WATER/transactions') {
        return { data: { transactions: [tx], total: 1 } };
      }
      if (path === '/accountability/transactions/TX-1001') {
        return {
          data: {
            ...tx,
            calculation: {
              attributable_delay_hours: 1,
              deduction_rate_bp_per_hour: 1,
              severity_multiplier: 1,
              responsibility_factor: 1,
              workload_factor: 1,
              formula: 'delay_hours * rate * severity * responsibility * workload',
              unrounded_result_points: -0.01,
              rounding_method: 'HALF_UP',
              requested_delta_bp: -1,
              effective_delta_bp: -1,
              final_delta_bp: -1,
            },
            policy_ref: { version: 'v1.0.0', rule_id: 'R-SLA-01', rule_name: 'Overdue hourly rate' },
            evidence: [{ evidence_id: 'EV-1', label: 'Work order audit log' }],
            audit_history: [],
          },
        };
      }
      return { data: {} };
    });

    wrap(<AccountabilityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Rankings' }));
    expect(await screen.findByText('99.99 / 100.00')).toBeInTheDocument();

    // Clicking ranking row switches directly to Department Profile for that department
    fireEvent.click(screen.getByText('Water Supply'));

    const txCell = await screen.findByText('TX-1001');
    const row = txCell.closest('tr')!;
    expect(within(row).getByText('99.99 / 100.00')).toBeInTheDocument();
    const deltaEl = within(row).getByText('-0.01');
    expect(deltaEl).toHaveClass('text-block');

    fireEvent.click(row);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Point Transaction Details')).toBeInTheDocument();
    expect(
      within(dialog).getByText('delay_hours * rate * severity * responsibility * workload'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText('HALF_UP')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Compensating Reversal' })).toBeInTheDocument();
  });

  it('scopes department officer view strictly to own department_id with review modal and no edit controls', async () => {
    useAuthStore.setState({
      token: 'tok',
      isAuthenticated: true,
      user: {
        id: 'U-DEPT',
        name: 'Ward Officer',
        email: 'water@voice2fix.gov',
        role: 'department',
        department_id: 'WATER',
        department_name: 'Water Supply',
      },
    });

    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path === '/accountability/departments/WATER') {
        return {
          data: {
            department_id: 'WATER',
            department_name: 'Water Supply',
            department_code: 'WTR',
            current_score_bp: 9999,
            total_deduction_bp: -1,
            total_recovery_bp: 0,
            net_change_bp: -1,
            resolved_within_sla: 4,
            sla_breaches: 1,
          },
        };
      }
      if (path === '/accountability/departments/WATER/transactions') {
        return {
          data: {
            transactions: [
              {
                tx_id: 'TX-2001',
                department_id: 'WATER',
                event_type: 'SLA_OVERDUE_PENALTY',
                reason: 'Delay on pipe repair',
                delta_bp: -1,
                previous_score_bp: 10000,
                updated_score_bp: 9999,
                policy_version: 'v1.0.0',
                verification_status: 'VERIFIED',
              },
            ],
            total: 1,
          },
        };
      }
      if (path === '/accountability/reviews') {
        return { data: { reviews: [] } };
      }
      return { data: {} };
    });

    wrap(<DepartmentAccountabilityPage />, '/dept/accountability');

    expect(await screen.findByText('Department Performance')).toBeInTheDocument();
    expect((await screen.findAllByText('99.99 / 100.00')).length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole('button', { name: 'Manual Adjustment' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Compensating Reversal' })).toBeNull();

    // Ensure officer queries strictly target their own department_id
    const calledPaths = getSpy.mock.calls.map(([p]) => p);
    expect(calledPaths).toContain('/accountability/departments/WATER');
    expect(calledPaths).toContain('/accountability/departments/WATER/transactions');
    expect(calledPaths.every((p) => !p.includes('/rankings'))).toBe(true);

    // Open Request Review modal
    fireEvent.click(screen.getByRole('button', { name: 'Request Review' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Challenge / Request Review')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Submit Review Request' })).toBeInTheDocument();
  });

  it('handles empty { traces: [] } cleanly and expands with real data on GrievanceAccountabilityCard', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValueOnce({ data: { traces: [] } });
    wrap(<GrievanceAccountabilityCard ticketId="CASE-EMPTY" userRole="admin" />);

    const headerBtn = await screen.findByRole('button', { name: /Impact & Accountability/i });
    await waitFor(() => expect(getSpy).toHaveBeenCalledWith('/accountability/grievances/CASE-EMPTY', expect.anything()));
    expect(screen.getByText('Population unavailable')).toBeInTheDocument();
    fireEvent.click(headerBtn);
    expect(
      await screen.findByText('No accountability record is available for this grievance yet.'),
    ).toBeInTheDocument();

    cleanup();

    vi.spyOn(apiClient, 'get').mockResolvedValueOnce({
      data: {
        ticket_id: 'CASE-REAL',
        population: { affected_population_confirmed: 120, verification_status: 'VERIFIED' },
        financial_impact: { confirmed_paise: 500000, status: 'VERIFIED' },
        sla: { is_overdue: true, overdue_hours: 4.5, responsible_department: 'Water Supply' },
        total_deduction_bp: -1,
        total_recovery_bp: 0,
        net_change_bp: -1,
        current_deductions: [],
        transactions: [],
      },
    });

    wrap(<GrievanceAccountabilityCard ticketId="CASE-REAL" userRole="admin" />);
    const btn = await screen.findByRole('button', { name: /Impact & Accountability/i });
    expect(await screen.findByText('Confirmed: 120')).toBeInTheDocument();
    fireEvent.click(btn);
    expect(await screen.findByText('Population assessment')).toBeInTheDocument();
    expect(screen.getByText('Water Supply')).toBeInTheDocument();
  });
});
