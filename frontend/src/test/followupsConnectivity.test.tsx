import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { FollowupsConnectivityPage } from '../pages/cmd/FollowupsConnectivityPage';
import { HumanFollowupSection } from '../pages/dept/HumanFollowupSection';
import * as connectivityApi from '../api/connectivity';

vi.mock('../api/connectivity', async () => {
  const actual = await vi.importActual<typeof import('../api/connectivity')>('../api/connectivity');
  return {
    ...actual,
    fetchConnectivityOverview: vi.fn(),
    fetchConnectivityDrafts: vi.fn(),
    fetchConnectivitySubmissions: vi.fn(),
    fetchConnectivityFollowups: vi.fn(),
    sendFollowupReminder: vi.fn(),
    escalateFollowup: vi.fn(),
    cancelFollowup: vi.fn(),
    fetchConnectivityEscalations: vi.fn(),
    resolveConnectivityEscalation: vi.fn(),
    fetchConnectivityAudit: vi.fn(),
    retryConnectivityOutbox: vi.fn(),
    fetchDepartmentFollowups: vi.fn(),
  };
});

const mockedOverview = vi.mocked(connectivityApi.fetchConnectivityOverview);
const mockedDrafts = vi.mocked(connectivityApi.fetchConnectivityDrafts);
const mockedSubmissions = vi.mocked(connectivityApi.fetchConnectivitySubmissions);
const mockedFollowups = vi.mocked(connectivityApi.fetchConnectivityFollowups);
const mockedRemind = vi.mocked(connectivityApi.sendFollowupReminder);
const mockedEscalate = vi.mocked(connectivityApi.escalateFollowup);
const mockedCancel = vi.mocked(connectivityApi.cancelFollowup);
const mockedEscalations = vi.mocked(connectivityApi.fetchConnectivityEscalations);
const mockedResolve = vi.mocked(connectivityApi.resolveConnectivityEscalation);
const mockedAudit = vi.mocked(connectivityApi.fetchConnectivityAudit);
const mockedDeptFollowups = vi.mocked(connectivityApi.fetchDepartmentFollowups);

const POPULATED_OVERVIEW: connectivityApi.ConnectivityOverview = {
  saved_drafts: 14,
  pending_submissions: 3,
  recovered_submissions: 11,
  duplicates_prevented: 7,
  awaiting_response: 9,
  reminders_scheduled: 5,
  reminders_sent: 21,
  failed_deliveries: 2,
  urgent_escalations: 4,
  resolution_feedback_pending: 6,
};

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <TranslatorProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe('FollowupsConnectivityPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    cleanup();
  });

  it('renders all 10 real KPI cards and offline drafts visibility note', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);

    renderWithProviders(<FollowupsConnectivityPage />);

    expect(await screen.findByText('Follow-ups & Connectivity')).toBeInTheDocument();
    expect(await screen.findByText('14')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByText('11')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
    expect(screen.getByText('9')).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('21')).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('4')).toBeInTheDocument();
    expect(screen.getByText('6')).toBeInTheDocument();
    expect(
      screen.getByText(/Device-only offline drafts stored on a citizen's phone are not visible/i),
    ).toBeInTheDocument();
  });

  it('renders honest zero counts when API reports no activity', async () => {
    mockedOverview.mockResolvedValue({
      saved_drafts: 0,
      pending_submissions: 0,
      recovered_submissions: 0,
      duplicates_prevented: 0,
      awaiting_response: 0,
      reminders_scheduled: 0,
      reminders_sent: 0,
      failed_deliveries: 0,
      urgent_escalations: 0,
      resolution_feedback_pending: 0,
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    expect(await screen.findByText('Saved Drafts')).toBeInTheDocument();
    expect(screen.getAllByText('0').length).toBe(10);
  });

  it('renders Draft Management and opens read-only details modal', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);
    mockedDrafts.mockResolvedValue({
      total: 1,
      drafts: [
        {
          draft_id: 'DRF-1001',
          citizen_masked: '98****3210',
          source: 'whatsapp',
          category: 'Water Supply',
          missing_fields: ['ward_number', 'photo'],
          last_activity: '2026-12-29T10:15:00Z',
          status: 'INCOMPLETE',
          reminder_status: 'SCHEDULED',
          description: 'No drinking water in lane 4 since Tuesday.',
        },
      ],
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Draft Management/i }));

    expect(await screen.findByText('DRF-1001')).toBeInTheDocument();
    expect(screen.getByText('98****3210')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /View Details/i }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Draft Details (Read-only)')).toBeInTheDocument();
    expect(
      within(dialog).getByText('No drinking water in lane 4 since Tuesday.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/Only the citizen may complete and submit/i)).toBeInTheDocument();
  });

  it('filters Submission Recovery by status and expands retry history', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);
    mockedSubmissions.mockResolvedValue({
      total: 1,
      submissions: [
        {
          submission_id: 'SUB-2001',
          draft_id: 'DRF-1001',
          source: 'mobile',
          idempotency_key: 'idem-abc-123',
          attempt_count: 2,
          last_attempt_at: '2026-12-29T10:20:00Z',
          status: 'RETRYING',
          ticket_id: 'GRV-20261229-0010',
          duplicate_prevented: true,
          retry_history: [
            {
              attempt: 1,
              timestamp: '2026-12-29T10:18:00Z',
              status: 'FAILED',
              error: 'Upstream timeout',
            },
          ],
        },
      ],
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Submission Recovery/i }));

    expect(await screen.findByText('SUB-2001')).toBeInTheDocument();
    expect(screen.getByText('GRV-20261229-0010')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Toggle retry history for SUB-2001/i }));
    expect(await screen.findByText('Upstream timeout')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'FAILED' }));
    await waitFor(() => {
      expect(mockedSubmissions).toHaveBeenLastCalledWith('FAILED');
    });

    fireEvent.click(screen.getByRole('button', { name: 'CONFLICT' }));
    await waitFor(() => {
      expect(mockedSubmissions).toHaveBeenLastCalledWith('CONFLICT');
    });
  });

  it('executes Follow-up actions including Cancel modal with required reason and View Grievance link', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);
    mockedRemind.mockResolvedValue({ ok: true });
    mockedEscalate.mockResolvedValue({ ok: true });
    mockedCancel.mockResolvedValue({ ok: true });
    mockedFollowups.mockResolvedValue({
      total: 1,
      followups: [
        {
          followup_id: 'FLW-3001',
          reference_id: 'REF-3001',
          draft_id: 'DRF-1001',
          ticket_id: 'GRV-20261229-0077',
          category: 'Roads',
          source: 'whatsapp',
          question_text: 'Please share the nearest landmark for the pothole.',
          last_citizen_response: null,
          waiting_duration: '6h 20m',
          reminder_count: 1,
          next_reminder_at: '2026-12-29T16:00:00Z',
          urgency: 'HIGH',
          status: 'AWAITING_RESPONSE',
        },
      ],
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Citizen Follow-ups/i }));

    expect(await screen.findByText('FLW-3001')).toBeInTheDocument();
    const viewLink = screen.getByRole('link', { name: /View Grievance/i });
    expect(viewLink).toHaveAttribute('href', '/cmd/cases/GRV-20261229-0077');

    fireEvent.click(screen.getByRole('button', { name: /Send Reminder/i }));
    await waitFor(() => expect(mockedRemind).toHaveBeenCalledWith('FLW-3001'));

    fireEvent.click(screen.getByRole('button', { name: /Assign Human Follow-up/i }));
    await waitFor(() => expect(mockedEscalate).toHaveBeenCalledWith('FLW-3001'));

    fireEvent.click(screen.getByRole('button', { name: /Cancel Follow-up/i }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: /Confirm Cancel/i }));
    expect(mockedCancel).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText(/Cancellation reason/i), {
      target: { value: 'Citizen called helpline directly' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: /Confirm Cancel/i }));
    await waitFor(() =>
      expect(mockedCancel).toHaveBeenCalledWith('FLW-3001', 'Citizen called helpline directly'),
    );
  });

  it('records outcome in Human Escalations and renders Audit History', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);
    mockedResolve.mockResolvedValue({ ok: true });
    mockedEscalations.mockResolvedValue({
      total: 1,
      escalations: [
        {
          escalation_id: 'ESC-4001',
          ticket_id: 'GRV-20261229-0088',
          draft_id: null,
          department: 'Water Supply',
          priority: 'URGENT',
          reason: 'Two failed reminder deliveries',
          citizen_response_status: 'NO_RESPONSE',
          assigned_officer_id: 'OFF-12',
          created_at: '2026-12-29T09:00:00Z',
          status: 'OPEN',
          notes: null,
          outcome: null,
        },
      ],
    });
    mockedAudit.mockResolvedValue({
      total: 1,
      logs: [
        {
          log_id: 'AUD-5001',
          timestamp: '2026-12-29T10:30:00Z',
          event_type: 'DUPLICATE_PREVENTED',
          source: 'mobile',
          actor: 'system:idempotency',
          reference_id: 'SUB-2001',
          outcome: 'SUCCESS',
          detail: 'Matched existing idempotency key idem-abc-123.',
        },
      ],
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Human Escalations/i }));
    expect(await screen.findByText('ESC-4001')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Record Outcome/i }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText(/Officer follow-up notes/i), {
      target: { value: 'Spoke to citizen and confirmed repair crew arrival.' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: /Save Outcome/i }));
    await waitFor(() =>
      expect(mockedResolve).toHaveBeenCalledWith('ESC-4001', {
        notes: 'Spoke to citizen and confirmed repair crew arrival.',
        outcome: 'RESOLVED',
      }),
    );

    fireEvent.click(screen.getByRole('tab', { name: /Audit History/i }));
    expect(
      await screen.findByText('Matched existing idempotency key idem-abc-123.'),
    ).toBeInTheDocument();
  });

  it('disables follow-up actions for ANSWERED rows and respects max_reminders cap', async () => {
    mockedOverview.mockResolvedValue(POPULATED_OVERVIEW);
    mockedFollowups.mockResolvedValue({
      total: 2,
      followups: [
        {
          followup_id: 'FLW-ANS',
          reference_id: 'GRV-1',
          draft_id: null,
          ticket_id: 'GRV-1',
          category: 'Water',
          source: 'mobile',
          question_text: 'Is pressure restored?',
          last_citizen_response: 'Yes, restored.',
          waiting_duration: null,
          reminder_count: 1,
          max_reminders: 2,
          next_reminder_at: null,
          urgency: 'MEDIUM',
          status: 'ANSWERED',
        },
        {
          followup_id: 'FLW-MAX',
          reference_id: 'DRF-9',
          draft_id: 'DRF-9',
          ticket_id: null,
          category: 'Roads',
          source: 'whatsapp',
          question_text: 'Share landmark',
          last_citizen_response: null,
          waiting_duration: '48h 0m',
          reminder_count: 2,
          max_reminders: 2,
          next_reminder_at: null,
          last_delivery_error: 'whatsapp_timeout',
          urgency: 'HIGH',
          status: 'DELIVERY_FAILED',
        },
      ],
    });

    renderWithProviders(<FollowupsConnectivityPage />);
    fireEvent.click(await screen.findByRole('tab', { name: /Citizen Follow-ups/i }));

    const ansRow = (await screen.findByText('FLW-ANS')).closest('tr')!;
    expect(within(ansRow).getByRole('button', { name: /Send Reminder/i })).toBeDisabled();
    expect(within(ansRow).getByRole('button', { name: /Assign Human Follow-up/i })).toBeDisabled();
    expect(within(ansRow).getByRole('button', { name: /Cancel Follow-up/i })).toBeDisabled();

    const maxRow = screen.getByText('FLW-MAX').closest('tr')!;
    expect(within(maxRow).getByText('2/2')).toBeInTheDocument();
    expect(within(maxRow).getByText('whatsapp_timeout')).toBeInTheDocument();
    expect(within(maxRow).getByRole('button', { name: /Send Reminder/i })).toBeDisabled();
    expect(within(maxRow).getByRole('button', { name: /Assign Human Follow-up/i })).toBeEnabled();
  });
});

describe('HumanFollowupSection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    cleanup();
  });

  it('shows honest empty state when no follow-ups are assigned', async () => {
    mockedDeptFollowups.mockResolvedValue({ escalations: [], total: 0 });
    renderWithProviders(<HumanFollowupSection />);

    expect(await screen.findByText('No human follow-ups assigned')).toBeInTheDocument();
    expect(screen.getByText('0 assigned')).toBeInTheDocument();
  });

  it('lists assigned escalations and saves notes/outcome via resolve API', async () => {
    mockedDeptFollowups.mockResolvedValue({
      total: 1,
      escalations: [
        {
          escalation_id: 'ESC-9001',
          ticket_id: 'GRV-20261229-0101',
          draft_id: null,
          department: 'Sanitation',
          priority: 'HIGH',
          reason: 'Citizen did not respond to feedback prompt',
          citizen_response_status: 'PENDING',
          assigned_officer_id: 'OFF-07',
          created_at: '2026-12-29T11:00:00Z',
          status: 'OPEN',
          notes: null,
          outcome: null,
        },
      ],
    });
    mockedResolve.mockResolvedValue({ ok: true });

    const onSelectTicket = vi.fn();
    renderWithProviders(<HumanFollowupSection onSelectTicket={onSelectTicket} />);

    expect(await screen.findByText('ESC-9001')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'GRV-20261229-0101' }));
    expect(onSelectTicket).toHaveBeenCalledWith('GRV-20261229-0101');

    fireEvent.click(screen.getByRole('button', { name: /Record Outcome/i }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText(/Outcome/i), {
      target: { value: 'CONTACTED' },
    });
    fireEvent.change(within(dialog).getByLabelText(/Officer notes/i), {
      target: { value: 'Citizen confirmed issue still pending inspection.' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: /Save Outcome/i }));

    await waitFor(() =>
      expect(mockedResolve).toHaveBeenCalledWith('ESC-9001', {
        notes: 'Citizen confirmed issue still pending inspection.',
        outcome: 'CONTACTED',
      }),
    );
  });

  it('reads total_escalations from real /api/dept/followups shape and flags unsubmitted drafts', async () => {
    mockedDeptFollowups.mockResolvedValue({
      department_id: 'D002',
      followups: [],
      total_followups: 0,
      total_escalations: 3,
      open_escalations: 1,
      escalations: [
        {
          escalation_id: 'ESC-DRAFT-1',
          ticket_id: null,
          draft_id: 'DRF-55',
          submission_status_note: 'UNSUBMITTED_DRAFT_ONLY',
          department: 'Water Supply',
          priority: 'HIGH',
          reason: 'Unsubmitted draft awaits citizen reply',
          citizen_response_status: 'UNANSWERED_AFTER_REMINDERS',
          assigned_officer_id: null,
          created_at: '2026-12-29T11:00:00Z',
          status: 'OPEN',
          notes: null,
          outcome: null,
        },
      ],
    });

    renderWithProviders(<HumanFollowupSection />);

    expect(await screen.findByText('ESC-DRAFT-1')).toBeInTheDocument();
    expect(screen.getByText('3 assigned')).toBeInTheDocument();
    expect(screen.getByText('Unsubmitted draft only')).toBeInTheDocument();
  });
});
