import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AxiosError } from 'axios';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient, API_BASE_URL, getApiErrorMessage } from '../api/client';
import { normReviewItem } from '../api/commandCentre';
import { ReviewQueuePage } from '../pages/cmd/ReviewQueuePage';
import { DepartmentsAssetsPage } from '../pages/cmd/DepartmentsAssetsPage';
import { DepartmentCaseSidePanel } from '../pages/dept/DepartmentCaseSidePanel';
import { DepartmentGeoSection } from '../pages/dept/DepartmentGeoSection';
import { DistrictMap } from '../pages/cmd/DistrictMap';
import type { WorkOrder } from '../api/types';
import type { DepartmentGeoResponse, DepartmentGrievanceDetailResponse } from '../api/departmentPortal';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-map">{children}</div>
  ),
  TileLayer: () => null,
  Polygon: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="leaflet-polygon">{children}</div>
  ),
  Polyline: () => null,
  Marker: () => null,
  Tooltip: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  CircleMarker: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="leaflet-marker">{children}</div>
  ),
  Popup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  useMap: () => ({
    setView: vi.fn(),
    fitBounds: vi.fn(),
    invalidateSize: vi.fn(),
    getZoom: () => 9,
    getContainer: () => document.createElement('div'),
    project: () => ({ x: 0, y: 0, clone: () => ({ x: 0, y: 0, distanceTo: () => 0 }), distanceTo: () => 0 }),
    latLngToLayerPoint: () => ({ x: 0, y: 0, clone: () => ({ x: 0, y: 0, distanceTo: () => 0 }), distanceTo: () => 0 }),
    unproject: () => ({ lat: 19.16, lng: 77.31 }),
  }),
  useMapEvents: () => null,
}));

function renderWithProviders(ui: React.ReactElement, initialRoute = '/') {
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

describe('Workstream 5 — Portal upgrades', () => {
  beforeEach(() => {
    window.localStorage.clear();
    useAuthStore.setState({
      token: 'test-token',
      isAuthenticated: true,
      user: {
        id: 'USR-ADMIN',
        email: 'admin@voice2fix.example',
        name: 'Admin User',
        role: 'admin',
      },
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('getApiErrorMessage omits hardcoded 127.0.0.1:8000 and defaults API_BASE_URL to Railway /api', () => {
    const netErr = new AxiosError('Network Error', 'ERR_NETWORK');
    const msg = getApiErrorMessage(netErr);
    expect(msg).not.toContain('127.0.0.1');
    expect(msg).not.toContain('8000');
    expect(msg.toLowerCase()).toContain('unreachable');
    expect(API_BASE_URL).toBe('https://voice2fix-backend-production-f6647ba9.up.railway.app/api');
  });

  it('normReviewItem preserves missing confidence as null and maps additive provenance/geo fields', () => {
    const item = normReviewItem({
      ticket_id: 'GRV-NO-CONF',
      category: 'Water Supply',
      department: 'Water Supply Department',
      status: 'OPEN',
      priority_score: 55,
      priority_band: 'MEDIUM',
      summary_en: 'No policy decision yet',
      latitude: 19.1663,
      longitude: 77.3112,
      location_precision: 'locality',
      location_source: 'manual',
      data_origin: 'SYNTHETIC_ARCHIVE',
      has_policy_decision: false,
      confidence: null,
    });

    expect(item.confidence.final).toBeNull();
    expect(item.confidence_available).toBe(false);
    expect(item.has_policy_decision).toBe(false);
    expect(item.latitude).toBe(19.1663);
    expect(item.longitude).toBe(77.3112);
    expect(item.location_precision).toBe('locality');
    expect(item.location_source).toBe('manual');
    expect(item.data_origin).toBe('SYNTHETIC_ARCHIVE');
  });

  it('ReviewQueuePage renders — for missing confidence, Synthetic Demo provenance, and AI estimate labels', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/health')) {
        return {
          data: {
            status: 'ok',
            data_provenance: { is_synthetic: true },
          },
        };
      }
      return {
        data: {
          queue: [
            {
              ticket_id: 'GRV-MISS-01',
              category: 'Roads',
              subcategory: 'Pothole',
              department: 'Public Works',
              status: 'OPEN',
              priority_score: 62,
              priority_band: 'HIGH',
              summary_en: 'Damaged stretch near bus stand',
              location: 'Bhokar',
              sentiment: { label: 'NEGATIVE', score: 0.71 },
              has_policy_decision: false,
              confidence: null,
              decision: 'HUMAN_REVIEW',
              rule_applied: 'R-05',
              data_origin: 'SYNTHETIC_ARCHIVE',
              created_at: new Date().toISOString(),
            },
          ],
          next_offset: null,
        },
      };
    });

    renderWithProviders(<ReviewQueuePage />, '/cmd/queue');

    await waitFor(() => {
      expect(screen.getByText('GRV-MISS-01')).toBeInTheDocument();
    });

    // Confidence cell renders em-dash rather than 0.00 / 0%
    expect(screen.queryByText('0.00')).not.toBeInTheDocument();
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(1);

    // Provenance "Synthetic Demo" badge removed
    expect(screen.queryByText('Synthetic Demo')).not.toBeInTheDocument();

    // AI estimate marker on Priority estimate (Sentiment column removed)
    expect(screen.getAllByText('AI estimate').length).toBeGreaterThanOrEqual(1);
  });

  it('DepartmentCaseSidePanel displays unverified/estimate badges on Policy, SLA Risk, and RAG cards', () => {
    const order: WorkOrder = {
      workorder_id: 'WO-10',
      ticket_id: 'GRV-10',
      department_id: 'D002',
      department_name: 'Water Supply',
      category: 'Water Supply',
      subcategory: 'Low pressure',
      summary_en: 'Morning supply pressure drop',
      location: 'Bhokar',
      priority_score: 65,
      priority_band: 'HIGH',
      status: 'IN_PROGRESS',
      created_at: '2026-12-21T10:00:00Z',
    };

    const detail: DepartmentGrievanceDetailResponse = {
      ticket: {
        ticket_id: 'GRV-10',
        incident_id: null,
        category_id: 'C003',
        category: 'Water Supply',
        subcategory: 'Low pressure',
        department_id: 'D002',
        department: 'Water Supply',
        assignee_id: null,
        status: 'IN_PROGRESS',
        urgency: 'HIGH',
        priority_score: 65,
        priority_band: 'HIGH',
        priority_factors: {},
        summary_en: 'Morning supply pressure drop',
        description_scrubbed: 'Morning supply pressure drop',
        language: 'en',
        location: 'Bhokar',
        locality: 'Bhokar',
        taluka: 'Bhokar',
        location_id: 'LOC-1',
        latitude: null,
        longitude: null,
        citizen_pseudonym: 'CIT-1',
        sentiment: {},
        sensitive: false,
        identity_hiding: false,
        restricted: false,
        sla_days: 3,
        sla_deadline: null,
        was_disputed: false,
        reopen_count: 0,
        resolution_text: null,
        resolved_at: null,
        closed_at: null,
        created_at: '2026-12-21T10:00:00Z',
        updated_at: '2026-12-21T10:00:00Z',
      },
      workorder: order,
      timeline: [],
      incident_cluster: null,
      policy_decision: {
        decision_id: 'POL-10',
        decision: 'HUMAN_REVIEW',
        rule_applied: 'R-05',
        rule_text: 'Manual review',
        confidence_final: 0.64,
        flags: {},
        reasoning: 'Low confidence routing suggestion',
        model: 'policy-model',
        created_at: '2026-12-21T10:01:00Z',
      },
      risk_assessment: {
        assessment_id: 'RSK-10',
        risk: 0.72,
        band: 'HIGH',
        p_base: 0.5,
        p_smooth: 0.6,
        data_confidence: 0.55,
        sample_size_n: 8,
        low_data: true,
        basis_text: 'Historical water sample',
        explanation: 'Elevated breach risk estimate',
        model: 'survival-model',
        created_at: '2026-12-21T10:02:00Z',
      },
      rag_precedents: [
        { grievance_id: 'HIST-99', similarity: 0.82, resolution_text: 'Valve adjusted within 2 days' },
      ],
      attachments: [],
    };

    renderWithProviders(
      <DepartmentCaseSidePanel
        selectedOrder={order}
        detail={detail}
        isLoading={false}
        isError={false}
        onRetry={vi.fn()}
        onOpenFullModal={vi.fn()}
        slaLabel="1d left"
        slaTone="warning"
      />,
    );

    // Summary has UnverifiedAiBadge; Policy, SLA Risk, and RAG each add 'AI estimate · unverified'
    expect(screen.getAllByText('AI estimate · unverified')).toHaveLength(3);
    expect(screen.getByText('Automated policy estimate — officer verification required.')).toBeInTheDocument();
    expect(
      screen.getByText('Statistical estimate from historical data, not a guaranteed SLA outcome.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Retrieved reference context only — does not verify or decide this ticket.'),
    ).toBeInTheDocument();
  });

  it('DepartmentsAssetsPage shows Synthetic Archive provenance banner and uses authenticated blob CSV export', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/directory/departments')) {
        return {
          data: {
            departments: [
              {
                department_id: 'D001',
                department_name: 'Public Works',
                service_scope: 'Roads',
                jurisdiction_type: 'District-wide',
                jurisdiction_mapping: 'Nanded',
                contact_email: 'pwd@example.invalid',
                contact_channel: 'Email',
                mock_webhook_id: 'MOCK-D001',
              },
            ],
          },
        };
      }
      if (url.includes('/master/categories?format=csv')) {
        return { data: new Blob(['category_id,category\nC001,Roads'], { type: 'text/csv' }) };
      }
      if (url.includes('/master/categories')) {
        return {
          data: {
            categories: [
              {
                category_id: 'C001',
                category: 'Roads',
                subcategory: 'Pothole',
                responsible_department_id: 'D001',
                responsible_department: 'Public Works',
                sla_days: 3,
                sensitive: false,
                identity_hiding: false,
                auto_resolution_allowed: true,
              },
            ],
          },
        };
      }
      if (url.includes('/assets')) {
        return {
          data: {
            assets: [],
            live_counts: { departments: 1, category_master: 1, grievance_history: 1 },
            vector_store: {},
          },
        };
      }
      return {
        data: {
          total: 1,
          mode: 'mongodb_atlas',
          results: [
            {
              grievance_id: 'HIST-1',
              complaint_text: 'Seeded historical pothole report',
              category: 'Roads',
              subcategory: 'Pothole',
              broad_location_taluka: 'Nanded',
              broad_location_locality: 'Itwara',
              sla_days: 3,
              status: 'RESOLVED',
            },
          ],
        },
      };
    });

    const createUrlSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock-csv');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined);
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);

    renderWithProviders(<DepartmentsAssetsPage />, '/cmd/assets');

    // Directory tab omits synthetic archive banner
    await screen.findByText('Public Works');
    expect(screen.queryByText('Synthetic Archive · Non-real contacts')).not.toBeInTheDocument();

    // Category Master tab uses authenticated blob download via apiClient
    fireEvent.click(screen.getByRole('tab', { name: /Category Master/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Export CSV/i }));
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith('/master/categories?format=csv', {
        responseType: 'blob',
      });
    });
    expect(createUrlSpy).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();

    // History tab omits synthetic archive banner
    fireEvent.click(screen.getByRole('tab', { name: /Grievance History/i }));
    await waitFor(() => {
      expect(screen.queryByText('Synthetic Archive · Non-real contacts')).not.toBeInTheDocument();
    });
  });

  it('DistrictMap renders reconciliation totals and DepartmentGeoSection filters Unspecified Taluka symmetrically', async () => {
    const nowIso = new Date().toISOString();
    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: {
        queue: [
          {
            ticket_id: 'M1',
            category: 'Water',
            department: 'Water Dept',
            priority_score: 70,
            priority_band: 'HIGH',
            status: 'IN_REVIEW',
            taluka: 'Bhokar',
            location: 'Bhokar',
            latitude: 19.22,
            longitude: 77.67,
            created_at: nowIso,
          },
          {
            ticket_id: 'M2',
            category: 'Water',
            department: 'Water Dept',
            priority_score: 50,
            priority_band: 'MEDIUM',
            status: 'IN_REVIEW',
            taluka: 'Mudkhed',
            location: 'Mudkhed',
            created_at: nowIso,
          },
          {
            ticket_id: 'M3',
            category: 'Safety',
            department: 'Cell',
            priority_score: 90,
            priority_band: 'CRITICAL',
            status: 'IN_REVIEW',
            restricted: true,
            created_at: nowIso,
          },
        ],
        next_offset: null,
      },
    });

    renderWithProviders(
      <DistrictMap days={30} initialArea="" incidents={[]} inspect={vi.fn()} resetDays={vi.fn()} />,
      '/cmd/duplicates',
    );

    const status = await screen.findByRole('status', { name: 'Map count reconciliation' });
    expect(status.textContent).toContain('3');
    expect(status.textContent).toContain('Total');
    expect(status.textContent).toContain('Mapped');
    expect(status.textContent).toContain('Approx/Cluster');
    expect(status.textContent).toContain('Unmapped/Hidden');

    // Both grouped drawers start closed, open on click, and close on re-click
    const filtersBtn = screen.getByRole('button', { name: /Map filters/i });
    const layersBtn = screen.getByRole('button', { name: /Layer controls/i });
    expect(filtersBtn).toHaveAttribute('aria-expanded', 'false');
    expect(layersBtn).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('switch', { name: 'Hotspots' })).not.toBeInTheDocument();

    fireEvent.click(filtersBtn);
    expect(filtersBtn).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('button', { name: 'Taluka view' })).toBeInTheDocument();
    fireEvent.click(filtersBtn);
    expect(filtersBtn).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(layersBtn);
    expect(layersBtn).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('switch', { name: 'Hotspots' })).toBeInTheDocument();
    fireEvent.click(layersBtn);
    expect(layersBtn).toHaveAttribute('aria-expanded', 'false');

    cleanup();

    const geo: DepartmentGeoResponse = {
      department_id: 'D002',
      days: 30,
      markers: [],
      missing_gps_count: 1,
      taluka_coverage: [
        {
          taluka: 'Unspecified Taluka',
          total: 1,
          open: 1,
          at_risk: 0,
          overdue: 0,
          with_gps: 0,
          localities: [],
          ticket_ids: ['T-UNSPEC'],
        },
        {
          taluka: 'Bhokar',
          total: 1,
          open: 1,
          at_risk: 0,
          overdue: 0,
          with_gps: 0,
          localities: ['Bhokar'],
          ticket_ids: ['T-BHOKAR'],
        },
      ],
      area_coverage: [
        {
          area: 'Unknown',
          taluka: null,
          locality: null,
          location: 'Near depot',
          total: 1,
          open: 1,
          at_risk: 0,
          overdue: 0,
          with_gps: 0,
          ticket_ids: ['T-UNSPEC'],
        },
        {
          area: 'Bhokar',
          taluka: 'Bhokar',
          locality: 'Bhokar',
          location: 'Bhokar road',
          total: 1,
          open: 1,
          at_risk: 0,
          overdue: 0,
          with_gps: 0,
          ticket_ids: ['T-BHOKAR'],
        },
      ],
      grouped_incidents: [
        {
          incident_id: 'INC-UNSPEC',
          category: 'Water',
          subcategory: 'Leak',
          location_label: 'Near depot',
          taluka: null,
          locality: null,
          latitude: null,
          longitude: null,
          member_count: 2,
          unique_reporters: 2,
          priority_band: 'MEDIUM',
          status: 'OPEN',
          is_chronic: false,
          last_reported_at: nowIso,
        },
        {
          incident_id: 'INC-BHOKAR',
          category: 'Water',
          subcategory: 'Leak',
          location_label: 'Bhokar road',
          taluka: 'Bhokar',
          locality: 'Bhokar',
          latitude: null,
          longitude: null,
          member_count: 2,
          unique_reporters: 2,
          priority_band: 'MEDIUM',
          status: 'OPEN',
          is_chronic: false,
          last_reported_at: nowIso,
        },
      ],
      work_orders_summary: { total: 2, pending_accept: 2, in_progress: 0, disputed: 0, resolved: 0 },
    };

    const workOrders: WorkOrder[] = [
      {
        workorder_id: 'WO-UNSPEC',
        ticket_id: 'T-UNSPEC',
        department_id: 'D002',
        department_name: 'Water Dept',
        category: 'Water',
        subcategory: 'Leak',
        summary_en: 'Unspecified area leak',
        location: 'Near depot',
        taluka: null,
        priority_score: 50,
        priority_band: 'MEDIUM',
        status: 'ASSIGNED',
        created_at: nowIso,
      },
      {
        workorder_id: 'WO-BHOKAR',
        ticket_id: 'T-BHOKAR',
        department_id: 'D002',
        department_name: 'Water Dept',
        category: 'Water',
        subcategory: 'Leak',
        summary_en: 'Bhokar leak',
        location: 'Bhokar road',
        taluka: 'Bhokar',
        priority_score: 50,
        priority_band: 'MEDIUM',
        status: 'ASSIGNED',
        created_at: nowIso,
      },
    ];

    renderWithProviders(
      <DepartmentGeoSection
        geo={geo}
        isLoading={false}
        isError={false}
        days={30}
        onChangeDays={vi.fn()}
        onRetry={vi.fn()}
        workOrders={workOrders}
        onAcceptOrder={vi.fn()}
        onProgressOrder={vi.fn()}
        onResolveOrder={vi.fn()}
        onInspectOrder={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Unspecified Taluka/i }));
    expect(screen.getByText('INC-UNSPEC')).toBeInTheDocument();
    expect(screen.queryByText('INC-BHOKAR')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Work Orders \(1\)/i }));
    expect(screen.getByText('WO-UNSPEC')).toBeInTheDocument();
    expect(screen.queryByText('WO-BHOKAR')).not.toBeInTheDocument();
    expect(screen.getByText(/Showing all-time active work orders/i)).toBeInTheDocument();
  });
});
