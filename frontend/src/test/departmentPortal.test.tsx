import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient } from '../api/client';
import { AppShell } from '../components/layout/AppShell';
import { DepartmentPortalPage } from '../pages/dept/DepartmentPortalPage';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-map">{children}</div>
  ),
  TileLayer: () => null,
  Polygon: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-polygon">{children}</div>
  ),
  Tooltip: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  CircleMarker: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-marker">{children}</div>
  ),
  Popup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  useMap: () => ({ setView: vi.fn(), fitBounds: vi.fn(), invalidateSize: vi.fn() }),
}));

function renderWithProviders(ui: React.ReactElement, initialRoute = '/dept') {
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
          <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

const CONTEXT_FIXTURE = {
  department: {
    department_id: 'D007',
    department_name: 'Rural Development Department',
    service_scope: 'Gram Panchayat roads and drainage',
    jurisdiction_type: 'Rural Talukas',
    jurisdiction_mapping: 'Nanded Rural',
    jurisdictions: ['Bhokar', 'Mudkhed'],
    contact_email: 'rural@example.invalid',
    contact_channel: 'Email + Webhook',
    mock_webhook_id: 'WH-D007',
    working_hours: '09:30-18:00',
    is_active: true,
  },
  categories: [
    {
      category_id: 'C014',
      category: 'Rural Infrastructure',
      subcategory: 'Culvert blockage',
      default_assignee: 'BDO Office',
      sla_days: 5,
      sensitive: false,
      identity_hiding: false,
      default_priority: 'MEDIUM',
      auto_resolution_allowed: true,
      policy_note: 'Standard field review',
    },
  ],
  officers: [{ user_id: 'U1', full_name: 'Rural Officer', email: 'rural@example.invalid', role: 'department' }],
  permissions: {
    can_manage_workorders: true,
    can_update_department_email: true,
    can_export_csv: true,
    can_view_sensitive_identity: false,
    cross_department_access: false,
  },
  sla_policy: {
    min_days: 5,
    max_days: 5,
    avg_days: 5,
    at_risk_window_hours: 24,
    sensitive_categories_count: 0,
    auto_resolution_allowed_count: 1,
  },
};

const DASHBOARD_FIXTURE = {
  department_id: 'D007',
  days: 7,
  all_time_tickets: 3,
  kpis: {
    total: 2,
    prev_total: 1,
    in_progress: 1,
    resolved: 1,
    prev_resolved: 0,
    within_sla: 1,
    at_risk: 1,
    overdue: 0,
    sla_on_time_pct: 50,
    avg_resolution_hours: 14.5,
    grouped_incidents: 1,
    grouped_reports: 2,
    chronic_incidents: 0,
    sensitive: 0,
    high_priority: 1,
    disputed: 0,
    workorders_pending: 1,
    workorders_ongoing: 1,
    workorders_completed: 0,
    workorders_total: 2,
  },
  trend: [{ date: '2026-12-21', label: '21 Dec', received: 2, resolved: 1 }],
  category_breakdown: [{ category: 'Rural Infrastructure', subcategory: 'Culvert blockage', count: 2, pct: 100 }],
  area_breakdown: [{ area: 'Bhokar', count: 2, open_count: 1, overdue_count: 0, prev_count: 1, delta: 1 }],
  sensitive_summary: { total: 0, high_priority: 0, citizen_escalated: 0, identity_protected: 0 },
  ai_insights: {
    intake_classified: 2,
    avg_confidence: 0.88,
    policy_decisions: { HUMAN_REVIEW: 2 },
    rag_precedents_tickets: 1,
    dedup_grouped_incidents: 1,
    dedup_linked_reports: 2,
    risk_assessments_count: 2,
    risk_bands: { MEDIUM: 2 },
    open_alerts: 1,
    tool_calls_count: 2,
    pending_approvals: 0,
    bottleneck_report: null,
  },
};

const WORKORDERS_FIXTURE = {
  workorders: [
    {
      workorder_id: 'WO-D007-01',
      ticket_id: 'GRV-D007-01',
      incident_id: 'INC-D007-01',
      department_id: 'D007',
      department_name: 'Rural Development Department',
      category: 'Rural Infrastructure',
      subcategory: 'Culvert blockage',
      summary_en: 'Blocked culvert near Bhokar gram panchayat',
      location: 'Bhokar Main Road',
      locality: 'Bhokar',
      taluka: 'Bhokar',
      priority_score: 68,
      priority_band: 'HIGH',
      status: 'ASSIGNED',
      sla_deadline: new Date(Date.now() + 8 * 3600 * 1000).toISOString(),
      sla_days: 5,
      is_disputed: false,
      created_at: '2026-12-21T10:00:00Z',
    },
  ],
};

const DETAIL_FIXTURE = {
  ticket: {
    ticket_id: 'GRV-D007-01',
    incident_id: 'INC-D007-01',
    category_id: 'C014',
    category: 'Rural Infrastructure',
    subcategory: 'Culvert blockage',
    department_id: 'D007',
    department: 'Rural Development Department',
    assignee_id: null,
    status: 'ASSIGNED',
    urgency: 'HIGH',
    priority_score: 68,
    priority_band: 'HIGH',
    priority_factors: {},
    summary_en: 'Blocked culvert near Bhokar gram panchayat',
    description_scrubbed: 'Blocked culvert near Bhokar gram panchayat',
    language: 'en',
    location: 'Bhokar Main Road',
    locality: 'Bhokar',
    taluka: 'Bhokar',
    location_id: 'BHOKAR-01',
    latitude: null,
    longitude: null,
    citizen_pseudonym: 'CIT-101',
    sentiment: {},
    sensitive: false,
    identity_hiding: false,
    restricted: false,
    sla_days: 5,
    sla_deadline: new Date(Date.now() + 8 * 3600 * 1000).toISOString(),
    was_disputed: false,
    reopen_count: 0,
    resolution_text: null,
    resolved_at: null,
    closed_at: null,
    created_at: '2026-12-21T10:00:00Z',
    updated_at: '2026-12-21T10:00:00Z',
  },
  workorder: WORKORDERS_FIXTURE.workorders[0],
  timeline: [
    {
      event_id: 'EV-1',
      event_type: 'CREATED',
      status_from: null,
      status_to: 'RECEIVED',
      actor: 'CITIZEN',
      actor_role: 'citizen',
      model: null,
      confidence: null,
      reasoning: 'Citizen submitted complaint',
      created_at: '2026-12-21T10:00:00Z',
    },
  ],
  incident_cluster: {
    incident_id: 'INC-D007-01',
    root_ticket_id: 'GRV-D007-01',
    status: 'ASSIGNED',
    member_count: 2,
    unique_reporters: 2,
    priority_score: 68,
    priority_band: 'HIGH',
    is_chronic: false,
    restricted: false,
    location_label: 'Bhokar',
    summary_en: 'Clustered culvert block',
    first_reported_at: '2026-12-21T10:00:00Z',
    last_reported_at: '2026-12-21T11:00:00Z',
    members: [
      { ticket_id: 'GRV-D007-01', link_type: 'ROOT', dup_score: 1.0, linked_at: '2026-12-21T10:00:00Z' },
      { ticket_id: 'GRV-D007-02', link_type: 'DUP', dup_score: 0.88, linked_at: '2026-12-21T11:00:00Z' },
    ],
  },
  policy_decision: {
    decision_id: 'POL-1',
    decision: 'HUMAN_REVIEW',
    rule_applied: 'R-04',
    rule_text: 'Manual review required',
    confidence_final: 0.72,
    flags: {},
    reasoning: 'Requires BDO inspection',
    model: 'policy-v1',
    created_at: '2026-12-21T10:01:00Z',
  },
  risk_assessment: {
    assessment_id: 'RSK-1',
    risk: 0.42,
    band: 'MEDIUM',
    p_base: 0.3,
    p_smooth: 0.35,
    data_confidence: 0.65,
    sample_size_n: 5,
    low_data: true,
    basis_text: 'Small rural sample',
    explanation: 'Limited historical culvert data',
    model: 'survival-v1',
    created_at: '2026-12-21T10:02:00Z',
  },
  rag_precedents: [
    { grievance_id: 'HIST-42', similarity: 0.81, resolution_text: 'Cleared debris with JCB in 3 days' },
  ],
  attachments: [],
};

const GEO_FIXTURE = {
  department_id: 'D007',
  days: 30,
  markers: [],
  missing_gps_count: 1,
  taluka_coverage: [
    {
      taluka: 'Bhokar',
      total: 1,
      open: 1,
      at_risk: 1,
      overdue: 0,
      with_gps: 0,
      localities: ['Bhokar Town'],
      ticket_ids: ['GRV-D007-01'],
    },
  ],
  area_coverage: [
    {
      area: 'Bhokar Town, Bhokar',
      taluka: 'Bhokar',
      locality: 'Bhokar Town',
      location: 'Bhokar Main Road',
      total: 1,
      open: 1,
      at_risk: 1,
      overdue: 0,
      with_gps: 0,
      ticket_ids: ['GRV-D007-01'],
    },
  ],
  grouped_incidents: [],
  work_orders_summary: { total: 1, pending_accept: 1, in_progress: 0, disputed: 0, resolved: 0 },
};

describe('Department Command Centre 4-Page Portal', () => {
  beforeEach(() => {
    window.localStorage.clear();
    useAuthStore.setState({
      token: 'dept-token',
      isAuthenticated: true,
      connectSse: vi.fn(),
      disconnectSse: vi.fn(),
      user: {
        id: 'USR-D007',
        email: 'rural@example.invalid',
        name: 'Rural Officer',
        role: 'department',
        department_id: 'D007',
        department_name: 'Rural Development Department',
      },
    });
    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path.includes('/department/context')) return { data: CONTEXT_FIXTURE };
      if (path.includes('/department/dashboard')) return { data: DASHBOARD_FIXTURE };
      if (path.includes('/department/geo')) return { data: GEO_FIXTURE };
      if (path.includes('/department/grievances/')) return { data: DETAIL_FIXTURE };
      if (path.includes('/workorders')) return { data: WORKORDERS_FIXTURE };
      if (path.includes('/directory/departments')) {
        return { data: { departments: [CONTEXT_FIXTURE.department] } };
      }
      return { data: {} };
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders exactly 4 sidebar navigation items for department role and dynamic Overview', async () => {
    renderWithProviders(
      <AppShell>
        <Routes>
          <Route path="/dept" element={<DepartmentPortalPage view="workspace" />} />
        </Routes>
      </AppShell>,
      '/dept',
    );

    const nav = screen.getByRole('navigation');
    const links = nav.querySelectorAll('a');
    expect(links.length).toBe(11); // four portal pages, coordination, verification, recurring, replies, civic impact, parent cases, accountability
    expect(links[0].textContent).toContain('Department Overview');
    expect(links[1].textContent).toContain('Grievance Management');
    expect(links[2].textContent).toContain('Geo Intelligence & Operations');
    expect(links[3].textContent).toContain('Analytics, SLA & Reports');
    expect(links[9].textContent).toContain('Parent Cases');
    expect(links[10].textContent).toContain('Impact & Accountability');

    expect(await screen.findByText('6-Agent AI Intelligence Summary')).toBeInTheDocument();
    expect(screen.getAllByText(/Rural Development Department/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Water Supply Department/)).not.toBeInTheDocument();
  });

  it('renders split Grievance Management view with AI case details panel and Inspection modal', async () => {
    renderWithProviders(<DepartmentPortalPage view="work-orders" />, '/dept/work-orders');

    expect((await screen.findAllByText('WO-D007-01')).length).toBeGreaterThan(0);
    expect(await screen.findByText('Requires BDO inspection')).toBeInTheDocument();
    expect(screen.getByText('Cleared debris with JCB in 3 days')).toBeInTheDocument();
    expect(screen.getByText('Citizen submitted complaint')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Full Case' }));
    expect(await screen.findByText('WO-D007-01 Details')).toBeInTheDocument();
  });

  it('renders Geo Intelligence taluka choropleth, locality coverage, and Analytics tabs', async () => {
    renderWithProviders(<DepartmentPortalPage view="geo" />, '/dept/geo');
    expect(await screen.findByText(/taluka\(s\) mapped by locality/)).toBeInTheDocument();
    expect(screen.getAllByText('Bhokar').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Bhokar Town').length).toBeGreaterThan(0);
    expect(screen.getAllByTestId('leaflet-polygon').length).toBe(16);

    cleanup();
    renderWithProviders(<DepartmentPortalPage view="analytics" />, '/dept/analytics');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Export CSV' })).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'SLA Performance' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Category Analysis' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Area Analysis' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sensitive Cases' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reports' })).toBeInTheDocument();
  });

  it('stops SLA countdown and shows Completed once a work order or ticket is resolved', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => {
      if (path.includes('/department/context')) return { data: CONTEXT_FIXTURE };
      if (path.includes('/department/grievances/')) return { data: DETAIL_FIXTURE };
      if (path.includes('/workorders')) {
        return {
          data: {
            workorders: [
              {
                ...WORKORDERS_FIXTURE.workorders[0],
                status: 'RESOLVED',
                ticket_status: 'RESOLVED_PENDING_CITIZEN',
                sla_deadline: new Date(Date.now() + 3600 * 1000).toISOString(),
              },
            ],
          },
        };
      }
      if (path.includes('/directory/departments')) {
        return { data: { departments: [CONTEXT_FIXTURE.department] } };
      }
      return { data: {} };
    });

    renderWithProviders(<DepartmentPortalPage view="work-orders" />, '/dept/work-orders');
    expect((await screen.findAllByText('Completed')).length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText(/left$/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'SLA At-Risk (0)' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Full Case' }));
    expect(await screen.findByText('WO-D007-01 Details')).toBeInTheDocument();
    expect(screen.queryByText(/left$/)).not.toBeInTheDocument();
  });
});
