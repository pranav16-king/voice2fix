import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient } from '../api/client';
import { ReviewQueuePage } from '../pages/cmd/ReviewQueuePage';
import { DepartmentsAssetsPage } from '../pages/cmd/DepartmentsAssetsPage';
import { TaxonomyReview } from '../pages/cmd/TaxonomyReview';
import { AuditTracesPage } from '../pages/cmd/AuditTracesPage';
import { CaseDetailPage } from '../pages/cmd/CaseDetailPage';
import { PolicyConfigPage } from '../pages/cmd/PolicyConfigPage';
import { OverviewPage } from '../pages/cmd/OverviewPage';
import { PredictiveSlaPage } from '../pages/cmd/PredictiveSlaPage';
import { ActionsOutboxPage } from '../pages/cmd/ActionsOutboxPage';
import InsightsPage from '../pages/cmd/InsightsPage';
import { areaFor, district, midnight, day } from '../pages/cmd/overviewData';
import { fetchOverviewTickets } from '../api/commandCentre';
import { DuplicateGroupsMapPage } from '../pages/cmd/DuplicateGroupsMapPage';
import { LoginPage } from '../pages/auth/LoginPage';
import { resolveNandedCoords } from '../utils/nandedGeo';
import { formatIstShort, formatSlaCountdown } from '../utils/formatters';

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

describe('Voice2Fix Command Centre Phase 2', () => {
  it('only publishes the snapshot after explicit administrator approval', async () => {
    const version = 'd'.repeat(64);
    const rules = { C006: { aliases: ['कचरा उचलला नाही'] } };
    vi.spyOn(apiClient, 'get').mockImplementation(async (path) => ({
      data: path.endsWith('/status')
        ? { version: null, nonoperational_departments: ['D003'], routing_enabled: false }
        : { version, model: 'local-hash-384', rules, examples: {}, leaves: {
          C006: { category: 'Sanitation and Waste', subcategory: 'Missed waste collection',
            department: 'Sanitation Department', department_id: 'D003', sla_days: 2 },
        } },
    }));
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {version} });
    renderWithProviders(<TaxonomyReview />);
    const button = await screen.findByRole('button', { name: 'Publish reviewed version' });
    expect(button).toBeDisabled();
    expect(screen.getByText(/Sanitation Department/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(button);
    await waitFor(() => expect(post).toHaveBeenCalledWith('/v1/admin/taxonomy/publish',
      { approved: true, reviewed_version: version, rules }, expect.anything()));
  });

  beforeEach(() => {
    window.localStorage.clear();
    useAuthStore.setState({
      token: 'test-jwt-token',
      isAuthenticated: true,
      user: {
        id: 'USR-STAFF-ADMIN',
        email: 'admin@voice2fix.gov',
        name: 'Voice2Fix Administrator',
        role: 'admin',
      },
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('ReviewQueuePage renders all required brief columns, unverified AI chips, and locks restricted rows for standard officers', async () => {
    const queuePayload = {
      queue: [
        {
          ticket_id: 'GRV-20261110-0015',
          incident_id: 'INC-20261110-0004',
          category_id: 'C003',
          category: 'Water Supply',
          subcategory: 'Pipeline leakage',
          department_id: 'D002',
          department: 'Water Supply Department',
          status: 'IN_REVIEW',
          urgency: 'HIGH',
          priority_score: 76,
          priority_band: 'HIGH',
          summary_en: 'Burst water main in Ward 5 causing supply outage',
          language: 'mr',
          location: 'Ward 5, Nanded',
          sentiment: { label: 'DISTRESSED', score: 0.86 },
          confidence: { intake: 0.89, rag: 0.62, category_match: 0.91, final: 0.58 },
          decision: 'HUMAN_REVIEW',
          rule_applied: 'R-05',
          policy_reasoning: 'Confidence below 0.70 threshold; routed to officer review.',
          sensitive: false,
          identity_hiding: false,
          restricted: false,
          duplicate_count: 4,
          sla_days: 3,
          sla_deadline: new Date(Date.now() + 8 * 3600 * 1000).toISOString(),
          alert_level: 'L2',
          risk_band: 'HIGH',
          was_disputed: false,
          created_at: '2026-11-10T09:15:00Z',
        },
        {
          ticket_id: 'GRV-20261110-0017',
          incident_id: null,
          category_id: 'C025',
          category: 'Women Safety',
          subcategory: 'Workplace harassment',
          department_id: 'D017',
          department: 'District Women Support Cell',
          status: 'IN_REVIEW',
          urgency: 'HIGH',
          priority_score: 88,
          priority_band: 'CRITICAL',
          summary_en: 'Confidential harassment report inside municipal office',
          language: 'en',
          location: 'Nanded',
          sentiment: { label: 'DISTRESSED', score: 0.94 },
          confidence: { final: 0.81 },
          decision: 'HUMAN_REVIEW_RESTRICTED',
          rule_applied: 'R-01',
          policy_reasoning: 'Sensitive category requires restricted human review.',
          sensitive: true,
          identity_hiding: true,
          restricted: true,
          duplicate_count: 1,
          sla_days: 1,
          sla_deadline: new Date(Date.now() + 48 * 3600 * 1000).toISOString(),
          was_disputed: false,
          created_at: '2026-11-10T10:00:00Z',
        },
      ],
    };

    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: queuePayload });

    // First render as standard 'officer' — restricted row summary must be masked/locked
    useAuthStore.setState({
      user: {
        id: 'USR-STAFF-OFFICER',
        email: 'officer@voice2fix.gov',
        name: 'District Duty Officer',
        role: 'officer',
      },
    });

    renderWithProviders(<ReviewQueuePage />, '/cmd/queue');

    await waitFor(() => {
      expect(screen.getByText('GRV-20261110-0015')).toBeInTheDocument();
    });

    // Required brief columns
    expect(screen.getByText('Ticket ID')).toBeInTheDocument();
    expect(screen.getByText('AI Summary')).toBeInTheDocument();
    expect(screen.getByText('Sentiment')).toBeInTheDocument();
    expect(screen.getByText('Confidence')).toBeInTheDocument();
    expect(screen.getByText('Priority')).toBeInTheDocument();
    expect(screen.getByText('Policy Gate Rule')).toBeInTheDocument();
    expect(screen.getByText('Duplicate Group')).toBeInTheDocument();
    expect(screen.getByText('SLA / Alert')).toBeInTheDocument();

    // Unverified AI chip + Duplicate group 4 related reports + Confidence 58% + Policy Rule
    expect(screen.getByText('Burst water main in Ward 5 causing supply outage')).toBeInTheDocument();
    expect(screen.getByText('AI-generated, unverified')).toBeInTheDocument();
    expect(screen.getByText('4 related reports')).toBeInTheDocument();
    expect(screen.getByText('58%')).toBeInTheDocument();
    expect(screen.getByText('R-05')).toBeInTheDocument();

    // Restricted ticket is locked for 'officer'
    expect(
      screen.getByText('Restricted Case — Sensitive Cell or Admin access required'),
    ).toBeInTheDocument();
    expect(
      screen.queryByText('Confidential harassment report inside municipal office'),
    ).not.toBeInTheDocument();

    // Filter chip test: click "Low confidence" inside the filter toolbar
    fireEvent.click(
      within(screen.getByRole('group', { name: 'Queue filters' })).getByRole('button', {
        name: /Low confidence/i,
      }),
    );
    expect(screen.getByText('GRV-20261110-0015')).toBeInTheDocument();
    expect(screen.queryByText('GRV-20261110-0017')).not.toBeInTheDocument();
  });

  it('DepartmentsAssetsPage submits Add New Department form to POST /api/directory/departments', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/directory/departments')) {
        return {
          data: {
            departments: [
              {
                department_id: 'D001',
                department_name: 'Public Works Department',
                service_scope: 'Road maintenance',
                jurisdiction_type: 'District-wide',
                jurisdiction_mapping: 'All 16 sample talukas: Nanded; Ardhapur',
                contact_email: 'pwd@example.invalid',
                contact_channel: 'Email + Webhook',
                mock_webhook_id: 'MOCK-WEBHOOK-D001',
              },
            ],
          },
        };
      }
      if (url.includes('/master/categories')) {
        return { data: { categories: [] } };
      }
      if (url.includes('/assets')) {
        return {
          data: {
            assets: [],
            live_counts: { departments: 1, category_master: 30, grievance_history: 800 },
            vector_store: { mode: 'local', points_count: 800 },
          },
        };
      }
      return { data: { total: 0, mode: 'mongodb_atlas', results: [] } };
    });

    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: {
        department: {
          department_id: 'D021',
          department_name: 'Solar Energy Department',
          service_scope: 'Solar streetlights and rural microgrids',
          jurisdiction_type: 'Taluka-specific',
          jurisdiction_mapping: 'Jurisdictions: Nanded; Ardhapur',
          contact_email: 'solar.nanded@example.org',
          contact_channel: 'Email + Webhook',
          mock_webhook_id: 'MOCK-WEBHOOK-D021',
        },
      },
    });

    renderWithProviders(<DepartmentsAssetsPage />, '/cmd/assets');

    await waitFor(() => {
      expect(screen.getByText('Public Works Department')).toBeInTheDocument();
    });
    expect(getSpy).toHaveBeenCalled();

    // Open Add New Department Modal
    fireEvent.click(screen.getAllByRole('button', { name: /Add New Department/i })[0]);

    fireEvent.change(screen.getByLabelText('Department name'), {
      target: { value: 'Solar Energy Department' },
    });
    fireEvent.change(screen.getByLabelText('Contact email'), {
      target: { value: 'solar.nanded@example.org' },
    });
    fireEvent.change(screen.getByLabelText('Service scope'), {
      target: { value: 'Solar streetlights and rural microgrids' },
    });
    fireEvent.change(screen.getByLabelText('Jurisdiction mapping'), {
      target: { value: 'Nanded; Ardhapur' },
    });
    fireEvent.change(screen.getByLabelText('Department login password'), {
      target: { value: 'SolarPass@123' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Create Department/i }));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/directory/departments',
        expect.objectContaining({
          department_name: 'Solar Energy Department',
          contact_email: 'solar.nanded@example.org',
          service_scope: 'Solar streetlights and rural microgrids',
          jurisdictions: ['Nanded', 'Ardhapur'],
          initial_password: 'SolarPass@123',
        }),
      );
    });
  });

  it('AuditTracesPage displays AI_SYSTEM actor badge, confidence, model, reasoning, and Langfuse traces', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/audit')) {
        return {
          data: {
            audit: [
              {
                audit_id: 'AUD-000412',
                actor: 'AI_SYSTEM',
                actor_id: 'agent:policy',
                agent: 'policy',
                model: 'llama-3.3-70b-versatile',
                confidence: 0.94,
                timestamp: '2026-11-10T10:21:00Z',
                reasoning: 'Routine Water Supply case mapped to D002 with 3 similar resolved cases.',
                action: 'POLICY_DECISION',
                ticket_id: 'GRV-20261110-0017',
                rule_applied: 'P-ROUTE',
                trace_id: '9f2c8e4d1234567890abcdef12345678',
                entry_hash: 'abcdef1234567890abcdef',
              },
              {
                audit_id: 'AUD-000413',
                actor: 'HUMAN',
                actor_id: 'USR-STAFF-ADMIN',
                agent: null,
                model: null,
                confidence: null,
                timestamp: '2026-11-10T10:25:00Z',
                reasoning: 'Officer accepted AI routing recommendation.',
                action: 'REVIEW_ACCEPT_AI',
                ticket_id: 'GRV-20261110-0017',
                rule_applied: null,
                trace_id: '9f2c8e4d1234567890abcdef12345678',
                entry_hash: '1234567890abcdef123456',
              },
            ],
          },
        };
      }
      if (url.includes('/traces')) {
        return {
          data: {
            traces: [
              {
                trace_id: '9f2c8e4d1234567890abcdef12345678',
                ticket_id: 'GRV-20261110-0017',
                scenario: 'scenario:auto_resolved',
                langfuse_url: 'https://us.cloud.langfuse.com/trace/9f2c8e4d',
                last_action: 'POLICY_DECISION',
                spans: [
                  {
                    span_id: 'SP-1',
                    name: 'policy_agent.decision',
                    actor: 'AI_SYSTEM',
                    model: 'llama-3.3-70b-versatile',
                    confidence: 0.94,
                    rule_applied: 'P-ROUTE',
                    reasoning: 'Mapped via Category Master C003',
                    timestamp: '2026-11-10T10:21:00Z',
                  },
                ],
              },
            ],
          },
        };
      }
      return { data: [] };
    });

    renderWithProviders(<AuditTracesPage />, '/cmd/audit');

    await waitFor(() => {
      expect(screen.getByText('POLICY_DECISION')).toBeInTheDocument();
    });

    // Verify AI_SYSTEM badge + filter chip, confidence 0.94, model, reasoning, rule_applied
    expect(screen.getAllByText('AI_SYSTEM').length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('0.94').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('llama-3.3-70b-versatile')).toBeInTheDocument();
    expect(
      screen.getByText('Routine Water Supply case mapped to D002 with 3 similar resolved cases.'),
    ).toBeInTheDocument();
    expect(screen.getByText('P-ROUTE')).toBeInTheDocument();

    // Verify HUMAN actor badge and Langfuse external link + fallback span tree
    expect(screen.getByText('USR-STAFF-ADMIN')).toBeInTheDocument();
    const lfLink = screen.getByRole('link', { name: /Open in Langfuse/i });
    expect(lfLink).toHaveAttribute('href', 'https://us.cloud.langfuse.com/trace/9f2c8e4d');

    fireEvent.click(screen.getByRole('button', { name: /View Fallback Span Tree/i }));
    expect(screen.getByText('policy_agent.decision')).toBeInTheDocument();

    // Clicking AI_SYSTEM filter chip passes actor=AI_SYSTEM to GET /api/audit
    fireEvent.click(screen.getByRole('button', { name: 'AI_SYSTEM' }));
    await waitFor(() => {
      expect(apiClient.get).toHaveBeenCalledWith(
        '/audit',
        expect.objectContaining({
          params: expect.objectContaining({ actor: 'AI_SYSTEM' }),
        }),
      );
    });
  });

  it('CaseDetailPage displays RAG supporting-evidence disclaimer, Rule R-01 sensitive lock, and Reveal Identity control', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/review/GRV-SENS-001')) {
        return {
          data: {
            ticket_id: 'GRV-SENS-001',
            citizen_pseudonym: 'ANON-CELL-881',
            identity_masked: true,
            category_id: 'C025',
            category: 'Women Safety',
            subcategory: 'Harassment',
            department_id: 'D017',
            department: 'District Women Support Cell',
            status: 'IN_REVIEW',
            urgency: 'HIGH',
            priority_score: 90,
            priority_band: 'CRITICAL',
            priority_factors: { severity: 92, urgency: 90, affected_population: 85 },
            description: 'Harassment complaint inside ward office.',
            description_en: 'Harassment complaint inside ward office.',
            summary_en: 'Confidential workplace harassment report requiring human review.',
            language: 'en',
            location: 'Nanded',
            sentiment: { label: 'DISTRESSED', score: 0.91 },
            sensitive: true,
            identity_hiding: true,
            restricted: true,
            sla_days: 1,
            last_actor: 'AI_SYSTEM',
            master_row: {
              category_id: 'C025',
              category: 'Women Safety',
              subcategory: 'Harassment',
              responsible_department_id: 'D017',
              responsible_department: 'District Women Support Cell',
              default_assignee: 'Sensitive Cell Lead',
              sla_days: 1,
              sensitive: true,
              identity_hiding: true,
              auto_resolution_allowed: false,
            },
            policy_decision: {
              decision: 'HUMAN_REVIEW_RESTRICTED',
              rule_applied: 'R-01',
              confidence: { final: 0.88 },
              reasoning: 'Sensitive flag enforced; auto-closure blocked.',
            },
            rag_evidence: {
              precedents: [
                {
                  case_id: 'H-0112',
                  similarity_score: 0.84,
                  category: 'Women Safety',
                  status: 'RESOLVED',
                  resolution_text: 'Internal committee inquiry completed.',
                  resolution_days: 2,
                },
              ],
              median_days: 2,
              disclaimer:
                'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.',
            },
            timeline: [
              {
                event_id: 'EV-1',
                ticket_id: 'GRV-SENS-001',
                event_type: 'POLICY_DECISION',
                actor: 'AI_SYSTEM',
                model: 'gemini-2.5-flash',
                confidence: 0.88,
                reasoning: 'Routed to Sensitive Cell under Rule R-01.',
                rule_applied: 'R-01',
                created_at: '2026-11-10T10:00:00Z',
              },
            ],
          },
        };
      }
      return { data: { departments: [], queue: [] } };
    });

    renderWithProviders(
      <Routes>
        <Route path="/cmd/cases/:ticketId" element={<CaseDetailPage />} />
      </Routes>,
      '/cmd/cases/GRV-SENS-001',
    );

    await waitFor(() => {
      expect(screen.getByText(/Rule R-01 Active/i)).toBeInTheDocument();
    });

    expect(
      screen.getByText(
        'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Reveal Identity/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /Resolve/i })).toBeEnabled();
  });

  it('PolicyConfigPage displays locked R-01 Hard Safety Rule and saves updated thresholds', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/policy/config')) {
        return {
          data: {
            version: 1,
            auto_resolve_confidence_min: 0.85,
            human_review_confidence_below: 0.6,
            rag_min_top_similarity: 0.78,
            rag_min_supporting_cases: 2,
            rag_min_resolution_rate: 0.7,
            max_urgency_for_auto_resolve: 'MEDIUM',
            auto_resolve_enabled: true,
            reopen_sla_days: 2,
            dup_auto_link_threshold: 0.85,
            dup_suggest_threshold: 0.65,
          },
        };
      }
      return { data: { queue: [] } };
    });

    const putSpy = vi.spyOn(apiClient, 'put').mockResolvedValueOnce({
      data: {
        version: 2,
        auto_resolve_confidence_min: 0.9,
        human_review_confidence_below: 0.65,
        rag_min_top_similarity: 0.78,
        rag_min_supporting_cases: 2,
        rag_min_resolution_rate: 0.7,
        max_urgency_for_auto_resolve: 'MEDIUM',
        auto_resolve_enabled: true,
        reopen_sla_days: 2,
        dup_auto_link_threshold: 0.85,
        dup_suggest_threshold: 0.65,
      },
    });

    renderWithProviders(<PolicyConfigPage />, '/cmd/policy');

    await waitFor(() => {
      expect(screen.getByText('Sensitive Cases Never Auto-Closed')).toBeInTheDocument();
    });
    expect(screen.getByText('Locked Read-Only')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Save Policy Config/i }));

    await waitFor(() => {
      expect(putSpy).toHaveBeenCalledWith(
        '/policy/config',
        expect.objectContaining({
          auto_resolve_enabled: true,
          auto_resolve_confidence_min: 0.85,
        }),
      );
    });
  });

  it('Overview keeps the queue and activity without the workflow, SLA breakdown or footer', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/review/queue')) {
        return {
          data: {
            queue: [
              {
                ticket_id: 'GRV-001',
                created_at: new Date().toISOString(),
                taluka: 'Bhokar',
                category: 'Water Supply',
                department: 'Water Supply Department',
                status: 'IN_REVIEW',
                priority_score: 70,
                priority_band: 'HIGH',
                summary_en: 'Water main leak',
                sentiment: { label: 'NEGATIVE', score: 0.75 },
                confidence: { final: 0.82 },
                decision: 'HUMAN_REVIEW',
                rule_applied: 'R-05',
              },
            ],
          },
        };
      }
      if (url.includes('/audit')) {
        return {
          data: {
            audit: [
              {
                audit_id: 'AUD-1',
                actor: 'AI_SYSTEM',
                model: 'llama-3.3-70b-versatile',
                confidence: 0.91,
                reasoning: 'Intake processed Marathi audio draft.',
                action: 'INTAKE_EXTRACTED',
                ticket_id: 'GRV-001',
                timestamp: '2026-11-10T09:00:00Z',
              },
            ],
          },
        };
      }
      return { data: [] };
    });

    renderWithProviders(<OverviewPage />, '/cmd/overview');

    expect(await screen.findByText('Command Centre Dashboard')).toBeInTheDocument();
    expect(await screen.findByText('Water main leak')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', {name: 'Duplicates (0)'}));
    expect(screen.getByText('No grievances match this filter')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', {name: 'Human review (1)'}));
    expect(screen.getByText('Water main leak')).toBeInTheDocument();
    expect(screen.queryByText('Agent workflow')).not.toBeInTheDocument();
    expect(screen.queryByText('SLA Compliance by Department')).not.toBeInTheDocument();
    expect(screen.queryByRole('contentinfo')).not.toBeInTheDocument();
    expect(screen.getByText(/Intake processed Marathi audio draft/)).toBeInTheDocument();
  });

  it('paginates district cases, excludes restricted locations and retains unmatched localities', async () => {
    const get = vi.spyOn(apiClient, 'get')
      .mockResolvedValueOnce({data:{queue:[
        {ticket_id:'A',taluka:'Nanded',priority_score:67,locality:'Itwara'},
        {ticket_id:'B',taluka:'Nanded',restricted:true,priority_score:98},
        {ticket_id:'C',location:'Mudkhed, Nanded'},
      ],next_offset:3}})
      .mockResolvedValueOnce({data:{queue:[
        {ticket_id:'D',taluka:'Degloor',status:'CLOSED_AUTO'},
        {ticket_id:'A',taluka:'Nanded',priority_score:67,locality:'Itwara'},
      ],next_offset:null}});
    const {tickets}=await fetchOverviewTickets();
    expect(get.mock.calls[1][1]).toMatchObject({params:{offset:3}});
    expect(tickets).toHaveLength(4);
    expect(tickets[0].locality).toBe('Itwara');
    expect(areaFor(tickets[1])).toBeUndefined();
    expect(areaFor(tickets[2])).toBeUndefined();
    const open=district(tickets,Date.now());
    expect(open).toHaveLength(16);
    expect(open.find(a=>a.name==='Nanded')).toMatchObject({count:1,priority:67});
    expect(open.reduce((n,a)=>n+a.count,0)).toBe(1);
    expect(district(tickets,Date.now(),false).find(a=>a.name==='Deglur')?.count).toBe(1);
  });

  it('reports cases from the selected IST date range and groups by department', async () => {
    const start=midnight(Date.now())-29*day;
    vi.spyOn(apiClient,'get').mockImplementation(async url=>({data:url.includes('queue')?{queue:[
      {ticket_id:'A',department:'Water team',created_at:new Date(start).toISOString()},
      {ticket_id:'B',department:'Earlier team',created_at:new Date(start-1).toISOString()},
    ]}:{}}));
    renderWithProviders(<InsightsPage view="reports"/>,'/cmd/reports');
    fireEvent.click(await screen.findByRole('button',{name:'Department'}));
    expect(screen.getByRole('cell',{name:'Water team'})).toBeInTheDocument();
    expect(screen.queryByText('Earlier team')).not.toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Export CSV'})).toBeEnabled();
  });

  it('PredictiveSlaPage triggers predictive scan and renders alerts & baselines', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/predict/risk')) {
        return {
          data: {
            risks: [
              {
                assessment_id: 'RSK-1',
                ticket_id: 'GRV-0512',
                risk: 0.91,
                band: 'CRITICAL',
                data_confidence: 0.84,
                sample_size_n: 38,
                basis_text: 'Ward 8 Drainage P75=4.2d',
                explanation: 'Suction crew backlog exceeds 150% capacity.',
              },
            ],
            baselines: [
              {
                category_id: 'C008',
                category: 'Drainage and Flooding',
                sample_size_n: 38,
                sla_days: 2,
                p50_days: 2.1,
                p75_days: 4.2,
                p90_days: 6.0,
                breach_rate: 0.58,
              },
            ],
          },
        };
      }
      if (url.includes('/alerts')) {
        return {
          data: {
            alerts: [
              {
                alert_id: 'ALT-1',
                ticket_id: 'GRV-0512',
                level: 'L2',
                state: 'OPEN',
                title: 'Pre-breach warning for Drainage Choke',
                message: '91% breach risk 24h before SLA deadline.',
              },
            ],
          },
        };
      }
      return { data: [] };
    });

    const scanSpy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: { message: 'Scanned 12 open tickets', scanned_count: 12 },
    });

    renderWithProviders(<PredictiveSlaPage />, '/cmd/sla');

    await waitFor(() => {
      expect(screen.getByText('Pre-breach warning for Drainage Choke')).toBeInTheDocument();
    });
    expect(screen.getByText('Ward 8 Drainage P75=4.2d')).toBeInTheDocument();
    expect(screen.getByText('Drainage and Flooding')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Run Predictive Scan Now/i }));
    await waitFor(() => {
      expect(scanSpy).toHaveBeenCalledWith('/predict/scan', {});
    });
  });

  it('ActionsOutboxPage approves HIGH-risk action request and DuplicateGroupsMapPage renders Zero Silent Drops cluster', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/approvals')) {
        return {
          data: {
            approvals: [
              {
                approval_id: 'APR-1',
                call_id: 'CALL-1',
                tool: 'escalate_ticket_priority',
                ticket_id: 'GRV-0401',
                requested_by: 'agent:predictive',
                reasoning: 'Escalate high-voltage wire hazard to L3 executive engineer.',
                params: { level: 'L3' },
                status: 'PENDING',
              },
            ],
          },
        };
      }
      if (url.includes('/incidents')) {
        return {
          data: {
            incidents: [
              {
                incident_id: 'INC-20261110-0088',
                category: 'Electricity',
                subcategory: 'Live wire hazard',
                department_id: 'D005',
                department: 'Electricity Distribution Department',
                location_label: 'Vishnupuri, Nanded',
                member_count: 3,
                unique_reporters: 3,
                priority_score: 92,
                priority_band: 'CRITICAL',
                status: 'ASSIGNED',
                restricted: false,
                is_chronic: true,
                members: [
                  {
                    ticket_id: 'GRV-0401',
                    citizen_pseudonym: 'ANON-1',
                    language: 'en',
                    link_type: 'ROOT',
                    dup_score: 1.0,
                    status: 'ASSIGNED',
                  },
                ],
              },
            ],
          },
        };
      }
      return { data: [] };
    });

    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      data: { message: 'Approved APR-1' },
    });

    renderWithProviders(<ActionsOutboxPage />, '/cmd/actions');

    await waitFor(() => {
      expect(screen.getByText('APR-1')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Approve/i }));
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith('/approvals/APR-1/approve', { reason: '' });
    });

    cleanup();

    renderWithProviders(<DuplicateGroupsMapPage />, '/cmd/duplicates');
    await waitFor(() => {
      expect(screen.getAllByText('INC-20261110-0088').length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('Nanded District GIS Hotspot Map')).toBeInTheDocument();
    expect(screen.getByText('×3')).toBeInTheDocument();
  });

  it('resolveNandedCoords returns null for unmapped locations, OverviewPage omits fleet and quick navigation, and LoginPage supports empty-DB admin bootstrap', async () => {
    expect(resolveNandedCoords(null, null, 'Unlisted Unknown Hamlets')).toBeNull();
    expect(resolveNandedCoords(19.16, 77.31, 'Nanded')).toEqual([19.16, 77.31]);

    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.includes('/health')) {
        return {
          data: {
            status: 'ok',
          },
        };
      }
      if (url.includes('/auth/setup-status')) {
        return { data: { users_count: 0, staff_initialized: false, departments_count: 0, categories_count: 0 } };
      }
      return { data: [] };
    });

    renderWithProviders(<OverviewPage />, '/cmd/overview');
    expect(await screen.findByText('Recent agent traces')).toBeInTheDocument();
    expect(screen.queryByText('6-Agent Intelligence Fleet & System Integrity')).not.toBeInTheDocument();
    expect(screen.queryByText('Quick Navigation')).not.toBeInTheDocument();

    cleanup();
    useAuthStore.setState({ token: null, isAuthenticated: false, user: null });
    renderWithProviders(<LoginPage />, '/login');
    await waitFor(() => {
      expect(screen.getByText('Empty database detected — first-time setup required')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Create Admin/i })).toBeInTheDocument();
  });

  it('ticks live reverse SLA countdowns every second without refetching and normalizes naive UTC ISO dates', async () => {
    const fixedNow = new Date('2026-12-25T11:28:00Z').getTime();
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] });
    vi.setSystemTime(fixedNow);
    try {
      // Naive UTC ISO string (missing Z) must NOT shift by +05:30 IST.
      expect(formatIstShort('2026-12-25T11:28:00')).toMatch(/25 Dec,?\s*16:58 IST/);
      expect(formatSlaCountdown('2026-12-25T11:28:05', fixedNow).text).toBe('00m 05s left');
      expect(formatSlaCountdown('2026-12-25T11:27:55', fixedNow).text).toBe('Overdue 00m 05s');

      const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValue({
        data: {
          queue: [
            {
              ticket_id: 'GRV-LIVE-SLA-1',
              category_id: 'C003',
              category: 'Water Supply',
              subcategory: 'Pipeline leakage',
              department_id: 'D002',
              department: 'Water Supply Department',
              status: 'ASSIGNED',
              urgency: 'HIGH',
              priority_score: 66.3,
              priority_band: 'HIGH',
              summary_en: 'Water pipeline leakage near government school.',
              language: 'en',
              location: 'Ardhapur Town, Ardhapur',
              taluka: 'Ardhapur',
              locality: 'Ardhapur Town',
              affected_scope: 'Complete colony',
              sentiment: { label: 'NEUTRAL', score: 0.5 },
              confidence: { final: 0.77 },
              decision: 'AUTO_ROUTE',
              rule_applied: 'P-ROUTE',
              has_policy_decision: true,
              duplicate_count: 1,
              sla_days: 3,
              sla_deadline: '2026-12-25T11:30:05',
              created_at: '2026-12-25T11:28:00',
            },
          ],
        },
      });

      renderWithProviders(<ReviewQueuePage />, '/cmd/queue');
      expect(await screen.findByText('02m 05s left')).toBeInTheDocument();
      expect(screen.getByText('Complete colony')).toBeInTheDocument();
      const initialCalls = getSpy.mock.calls.length;

      await React.act(async () => {
        vi.advanceTimersByTime(1000);
      });
      expect(screen.getByText('02m 04s left')).toBeInTheDocument();
      await React.act(async () => {
        vi.advanceTimersByTime(2000);
      });
      expect(screen.getByText('02m 02s left')).toBeInTheDocument();
      expect(getSpy.mock.calls.length).toBe(initialCalls);
    } finally {
      vi.useRealTimers();
    }
  });
});
