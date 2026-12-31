import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient } from '../api/client';
import type { OrchestrationBundle } from '../api/orchestrator';
import { MultiDeptOrchestrator } from '../components/orchestrator/MultiDeptOrchestrator';

const multiDeptBundle: OrchestrationBundle = {
  ticket_id: 'GRV-20261230-0001',
  grievance_type: 'MULTI_DEPARTMENT',
  orchestration_status: 'PENDING_RESOLUTION',
  lead_department_id: 'D002',
  lead_department: 'Water Supply Department',
  policy_version: 'V2',
  is_sensitive: false,
  review_required: false,
  progress_pct: 33,
  departments_count: 3,
  work_orders_count: 3,
  execution_model: 'HYBRID',
  issues: [
    {
      issue_id: 'GRV-20261230-0001:ISS-001',
      issue_code: 'ISS-001',
      issue_key: 'water_leakage',
      category: 'WATER_LEAKAGE',
      category_id: 'C003',
      description: 'Burst water pipeline near SGGS College',
      status: 'OPEN',
      is_sensitive: false,
    },
    {
      issue_id: 'GRV-20261230-0001:ISS-002',
      issue_code: 'ISS-002',
      issue_key: 'road_damage',
      category: 'ROAD_DAMAGE',
      category_id: 'C001',
      description: 'Potholes damaging road',
      status: 'OPEN',
      is_sensitive: false,
    },
    {
      issue_id: 'GRV-20261230-0001:ISS-003',
      issue_code: 'ISS-003',
      issue_key: 'streetlight_damage',
      category: 'STREETLIGHT_DAMAGE',
      category_id: 'C009',
      description: 'Damaged streetlights near pole 24',
      status: 'OPEN',
      is_sensitive: false,
    },
  ],
  work_orders: [
    {
      work_order_id: 'WO-1',
      issue_id: 'GRV-20261230-0001:ISS-001',
      issue_code: 'ISS-001',
      task_type: 'PIPELINE_REPAIR',
      department_id: 'D002',
      department: 'Water Supply Department',
      assignee_id: null,
      status: 'READY',
      sla_hours: 72,
      elapsed_hours: 20,
      remaining_hours: 52,
      pct_elapsed: 27.8,
      due_at: '2026-12-31T10:00:00Z',
      escalation_level: 'NONE',
      is_mandatory: true,
      routing_approved: true,
      policy_version: 'V2',
      blocked_by: [],
    },
    {
      work_order_id: 'WO-2',
      issue_id: 'GRV-20261230-0001:ISS-002',
      issue_code: 'ISS-002',
      task_type: 'ROAD_REPAIR',
      department_id: 'D001',
      department: 'Public Works Department',
      assignee_id: null,
      status: 'BLOCKED',
      sla_hours: 120,
      elapsed_hours: 100,
      remaining_hours: 20,
      pct_elapsed: 83.3,
      due_at: '2027-01-01T10:00:00Z',
      escalation_level: 'L1_75',
      is_mandatory: true,
      routing_approved: true,
      policy_version: 'V2',
      blocked_by: [
        {
          work_order_id: 'WO-1',
          department: 'Water Supply Department',
          task_type: 'PIPELINE_REPAIR',
        },
      ],
    },
    {
      work_order_id: 'WO-3',
      issue_id: 'GRV-20261230-0001:ISS-003',
      issue_code: 'ISS-003',
      task_type: 'STREETLIGHT_REPAIR',
      department_id: 'D003',
      department: 'Electrical Department',
      assignee_id: null,
      status: 'PENDING_VERIFICATION',
      sla_hours: 48,
      elapsed_hours: 10,
      remaining_hours: 38,
      pct_elapsed: 20.8,
      due_at: '2026-12-31T18:00:00Z',
      escalation_level: 'NONE',
      is_mandatory: true,
      routing_approved: true,
      policy_version: 'V2',
      blocked_by: [],
    },
  ],
  dependencies: [
    {
      dependency_id: 'DEP-1',
      predecessor_id: 'WO-1',
      successor_id: 'WO-2',
      dependency_type: 'CAUSALLY_RELATED',
      is_mandatory: true,
      release_condition: 'VERIFIED',
    },
  ],
  evidence: [
    {
      evidence_id: 'EV-1',
      work_order_id: 'WO-3',
      evidence_type: 'PHOTO',
      file_url: 'https://example.com/light.jpg',
      notes: 'Lamp fixed',
      verification_status: 'PENDING',
      created_at: '2026-12-30T10:00:00Z',
    },
  ],
  history: [
    {
      event_id: 'EVT-1',
      type: 'ORCHESTRATION_CREATED',
      message: 'Orchestrated 3 work orders across 3 departments under policy V2.',
      actor_role: 'ai_system',
      actor_id: 'agent:orchestrator',
      at: '2026-12-30T08:00:00Z',
    },
    {
      event_id: 'EVT-2',
      type: 'WORK_ORDER_EVIDENCE_UPLOADED',
      message: 'Uploaded PHOTO evidence for WO-3.',
      actor_role: 'department',
      actor_id: 'USR-DEPT-E',
      at: '2026-12-30T10:00:00Z',
    },
  ],
  sla_summary: {
    thresholds: [75, 90, 100],
    pause_sla_when_blocked: false,
    breached_count: 0,
    at_risk_count: 1,
  },
  missing_information: {
    required_fields: [],
    missing_fields: [],
    questions: [],
  },
  can_close: false,
  closure_blockers: ['WO-1 (Water Supply Department: READY)'],
};

function mountOrchestrator(user: NonNullable<ReturnType<typeof useAuthStore.getState>['user']>) {
  useAuthStore.setState({ user, token: 'test-token', isAuthenticated: true });
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <TranslatorProvider>
          <MultiDeptOrchestrator ticketId="GRV-20261230-0001" />
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useAuthStore.setState({ user: null, token: null, isAuthenticated: false });
});

describe('MultiDeptOrchestrator', () => {
  it('renders header KPIs for multi-department grievance', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: multiDeptBundle });
    mountOrchestrator({ id: 'USR-ADM', name: 'Admin', email: 'admin@test.invalid', role: 'admin' });

    expect(await screen.findByText('MULTI_DEPARTMENT')).toBeInTheDocument();
    expect(screen.getByText('Departments')).toBeInTheDocument();
    expect(screen.getAllByText('Work orders').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Progress')).toBeInTheDocument();
    expect(screen.getByText('33%')).toBeInTheDocument();
    expect(screen.getByText('Lead department')).toBeInTheDocument();
    expect(screen.getAllByText('Water Supply Department').length).toBeGreaterThan(0);
    expect(screen.getByText('Active policy')).toBeInTheDocument();
    expect(screen.getByText('V2')).toBeInTheDocument();
  });

  it('displays work order statuses, SLA progress, blocker info, and role-gated verify/evidence controls', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: multiDeptBundle });
    const { unmount } = mountOrchestrator({
      id: 'USR-ADM',
      name: 'Admin',
      email: 'admin@test.invalid',
      role: 'admin',
    });

    expect(await screen.findByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('Blocked')).toBeInTheDocument();
    expect(screen.getByText('L1_75')).toBeInTheDocument();
    expect(screen.getByText(/Waiting: Water Supply Department \(Pipeline repair\)/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Verify' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Add Evidence' }).length).toBe(3);

    unmount();

    // Non-owner department officer (Roads D001) cannot see Verify or Add Evidence for other depts
    mountOrchestrator({
      id: 'USR-DEPT-R',
      name: 'Roads Officer',
      email: 'roads@test.invalid',
      role: 'department',
      department_id: 'D001',
    });
    expect(await screen.findByText('Public Works Department')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Verify' })).toBeNull();
    expect(screen.getAllByRole('button', { name: 'Add Evidence' })).toHaveLength(1);
  });

  it('renders DAG edges and Workflow Simulator calling /simulate and resetting cleanly', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: multiDeptBundle });
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({
      data: {
        progress_pct: 67,
        parent_status: 'PARTIALLY_RESOLVED',
        tasks: [
          {
            work_order_id: 'WO-1',
            title: 'Water Supply Department — Pipeline Repair',
            department: 'Water Supply Department',
            task_type: 'PIPELINE_REPAIR',
            simulated_status: 'VERIFIED',
            waiting_for: [],
          },
          {
            work_order_id: 'WO-2',
            title: 'Public Works Department — Road Repair',
            department: 'Public Works Department',
            task_type: 'ROAD_REPAIR',
            simulated_status: 'READY',
            waiting_for: [],
          },
          {
            work_order_id: 'WO-3',
            title: 'Electrical Department — Streetlight Repair',
            department: 'Electrical Department',
            task_type: 'STREETLIGHT_REPAIR',
            simulated_status: 'PENDING_VERIFICATION',
            waiting_for: [],
          },
        ],
      },
    });

    mountOrchestrator({ id: 'USR-ADM', name: 'Admin', email: 'admin@test.invalid', role: 'admin' });
    fireEvent.click(await screen.findByRole('tab', { name: /Dependencies/i }));

    expect(await screen.findByText('CAUSALLY_RELATED · mandatory')).toBeInTheDocument();
    expect(screen.getByText('VERIFIED')).toBeInTheDocument();

    const simBtn = screen.getByRole('button', { name: 'Simulate verified completion' });
    fireEvent.click(simBtn);

    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/grievances/GRV-20261230-0001/simulate', {
        completed_work_order_ids: ['WO-1'],
      }),
    );
    expect(await screen.findByText('67%')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }));
    await waitFor(() => expect(screen.queryByText('67%')).toBeNull());
  });

  it('shows Preview Policy Impact and Apply Live Policy for admin, read-only for non-admin', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path === '/policies/orchestration') {
        return {
          data: {
            policy_version: 'V2',
            policy: { policy_version: 'V2', rules: [] },
          },
        };
      }
      return { data: multiDeptBundle };
    });
    const post = vi.spyOn(apiClient, 'post').mockImplementation(async (path) => {
      if (path === '/policies/preview') {
        return {
          data: {
            valid: true,
            affected_work_orders_count: 1,
            unchanged_work_orders_count: 2,
            summary: '1 work order(s) would be updated, 2 unchanged.',
          },
        };
      }
      return {
        data: {
          policy_version: 'V3',
          migrated_count: 1,
          message: 'Policy V3 applied',
        },
      };
    });

    const { unmount } = mountOrchestrator({
      id: 'USR-ADM',
      name: 'Admin',
      email: 'admin@test.invalid',
      role: 'admin',
    });
    fireEvent.click(await screen.findByRole('tab', { name: /Policy/i }));

    const previewBtn = await screen.findByRole('button', { name: 'Preview Policy Impact' });
    const applyBtn = screen.getByRole('button', { name: 'Apply Live Policy' });
    fireEvent.click(previewBtn);
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/policies/preview', {
        policy: { policy_version: 'V2', rules: [] },
      }),
    );
    expect(await screen.findByText('1 work order(s) would be updated, 2 unchanged.')).toBeInTheDocument();

    fireEvent.click(applyBtn);
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/policies/apply', {
        policy: { policy_version: 'V2', rules: [] },
      }),
    );
    expect(await screen.findByText(/Policy V3 applied/)).toBeInTheDocument();

    unmount();

    // Non-admin sees read-only view with no Preview or Apply buttons
    mountOrchestrator({
      id: 'USR-OFF',
      name: 'Officer',
      email: 'officer@test.invalid',
      role: 'officer',
    });
    fireEvent.click(await screen.findByRole('tab', { name: /Policy/i }));
    expect(await screen.findByText(/Read-only view/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Preview Policy Impact' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Apply Live Policy' })).toBeNull();

    cleanup();

    // Supervisor can preview impact but cannot apply live policy (admin-only endpoint)
    mountOrchestrator({
      id: 'USR-SUP',
      name: 'Supervisor',
      email: 'sup@test.invalid',
      role: 'supervisor',
    });
    fireEvent.click(await screen.findByRole('tab', { name: /Policy/i }));
    expect(await screen.findByRole('button', { name: 'Preview Policy Impact' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Apply Live Policy' })).toBeNull();
  });

  it('renders chronological audit events in History tab', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: multiDeptBundle });
    mountOrchestrator({ id: 'USR-ADM', name: 'Admin', email: 'admin@test.invalid', role: 'admin' });

    fireEvent.click(await screen.findByRole('tab', { name: /History/i }));
    expect(
      await screen.findByText('Orchestrated 3 work orders across 3 departments under policy V2.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Uploaded PHOTO evidence for WO-3.')).toBeInTheDocument();
  });

  it('renders null for empty non-multi-dept { traces: [] } response', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { traces: [] } });
    const { container } = mountOrchestrator({
      id: 'USR-ADM',
      name: 'Admin',
      email: 'admin@test.invalid',
      role: 'admin',
    });

    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    expect(container.innerHTML).toBe('');
  });

  it('uses department and officer dropdowns in Assign and clears legacy label cleanly', async () => {
    const legacyBundle: OrchestrationBundle = {
      ...multiDeptBundle,
      work_orders: [
        {
          ...multiDeptBundle.work_orders[0],
          assignee_id: 'District Women Support Cell - Duty Officer (Demo)',
          department_id: 'D017',
          department: 'District Women Support Cell',
        },
      ],
    };
    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path === '/directory/departments') {
        return {
          data: {
            departments: [
              { department_id: 'D017', department_name: 'District Women Support Cell' },
              { department_id: 'D002', department_name: 'Water Supply Department' },
            ],
          },
        };
      }
      if (path.startsWith('/tasks/officers?department_id=D017')) {
        return {
          data: {
            officers: [
              {
                user_id: 'USR-OFF-17',
                name: 'Anita Patil',
                availability: 'AVAILABLE',
                active_task_count: 1,
                max_active_tasks: 8,
                eligible: true,
              },
            ],
          },
        };
      }
      return { data: legacyBundle };
    });
    const patch = vi.spyOn(apiClient, 'patch').mockResolvedValue({ data: legacyBundle });

    mountOrchestrator({ id: 'USR-ADM', name: 'Admin', email: 'admin@test.invalid', role: 'admin' });
    fireEvent.click(await screen.findByRole('button', { name: 'Assign' }));

    const deptSelect = await screen.findByLabelText('Department');
    const officerSelect = await screen.findByLabelText('Assignee officer');
    expect(deptSelect.tagName).toBe('SELECT');
    expect(officerSelect.tagName).toBe('SELECT');
    expect(await screen.findByRole('option', { name: /Anita Patil/ })).toBeInTheDocument();
    expect(screen.getByText(/not linked to an individual officer account/i)).toBeInTheDocument();

    fireEvent.change(officerSelect, { target: { value: 'USR-OFF-17' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Assignment' }));

    await waitFor(() =>
      expect(patch).toHaveBeenCalledWith('/work-orders/WO-1/assign', {
        department_id: 'D017',
        assignee_id: 'USR-OFF-17',
      }),
    );
  });

  it('displays collected Mobile/WhatsApp photos, AI analysis, and Analyze images trigger', async () => {
    const bundleWithPhotos: OrchestrationBundle = {
      ...multiDeptBundle,
      attachments: [
        {
          att_id: 'ATT-WA-1',
          filename: 'wa_pipe.jpg',
          content_type: 'image/jpeg',
          file_uri: 'https://res.cloudinary.com/demo/image/upload/wa_pipe.jpg',
          source: 'WhatsApp',
          role_kind: 'before',
          vision_note: {
            model: 'gemini-3.5-flash-lite',
            observation: 'Broken water pipe flooding asphalt road.',
            suggested_category: 'WATER_LEAKAGE',
          },
        },
      ],
      work_orders: [
        {
          ...multiDeptBundle.work_orders[0],
          ai_verification: {
            mode: 'before_after_comparison',
            before_matches_complaint: 'yes',
            same_location: 'yes',
            improvement: 'yes',
            appears_resolved: 'yes',
            observations: 'Pipeline leak appears sealed and road dry.',
          },
        },
      ],
    };
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: bundleWithPhotos });
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({
      data: {
        ticket_id: 'GRV-20261230-0001',
        before_analyzed: true,
        before_analyzed_count: 1,
        after_analyzed: true,
        vision_offline: false,
      },
    });

    mountOrchestrator({ id: 'USR-ADM', name: 'Admin', email: 'admin@test.invalid', role: 'admin' });
    expect(await screen.findByText(/Collected photos & AI evidence/)).toBeInTheDocument();
    expect(screen.getAllByText('WhatsApp').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Broken water pipe flooding asphalt road.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /1\s*Evidence/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /1\s*Evidence/i }));
    expect(await screen.findByText('Pipeline leak appears sealed and road dry.')).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: 'Analyze images' })[0]);
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(
        '/evidence/gallery/GRV-20261230-0001/analyze',
        undefined,
        { timeout: 60_000 },
      ),
    );
  });
});
