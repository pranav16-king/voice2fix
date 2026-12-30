import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { apiClient } from '../api/client';
import { CaseDetailPage } from '../pages/cmd/CaseDetailPage';

const ticket = {
  ticket_id: 'CASE-1',
  sensitive: true,
  identity_hiding: true,
  restricted: true,
  status: 'IN_REVIEW',
  category: 'Safety',
  priority_score: 73,
  priority_band: 'HIGH',
  description: 'Protected submission',
  policy_decision: {
    decision_id: 'P1',
    decision: 'HUMAN_REVIEW_RESTRICTED',
    rule_applied: 'R-01',
    confidence: { final: 0.79 },
  },
  timeline: [],
  attachments: [],
  rag_evidence: { precedents: [] },
};
function mount(section: string, role: 'admin' | 'officer' = 'admin') {
  useAuthStore.setState({ user: { id: 'staff', name: 'Staff', email: 'test@example.invalid', role } });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <TranslatorProvider>
          <MemoryRouter initialEntries={['/cmd/cases/CASE-1' + section]}>
            <Routes>
              <Route path="/cmd/cases/:ticketId/*" element={<CaseDetailPage />} />
            </Routes>
          </MemoryRouter>
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useAuthStore.setState({ user: null });
});

describe('Case workspace', () => {
  it('shares the case across sections and previews AI only on request', async () => {
    const get = vi
      .spyOn(apiClient, 'get')
      .mockImplementation(async (path) => ({ data: path === '/review/CASE-1' ? ticket : { traces: [] } }));
    const post = vi
      .spyOn(apiClient, 'post')
      .mockResolvedValue({
        data: { ticket_id: ticket.ticket_id, decision: 'HUMAN_REVIEW', reasoning: 'Preview explanation' },
      });
    mount('');
    const nav = within(await screen.findByRole('navigation', { name: 'Case sections' }));
    expect(nav.getAllByRole('link')).toHaveLength(7);
    expect(nav.getByRole('link', { name: 'Mapping & Duplicates' })).toBeInTheDocument();
    fireEvent.click(nav.getByText('AI Analysis'));
    const run = await screen.findByRole('button', { name: 'Run AI Analysis' });
    expect(post).not.toHaveBeenCalled();
    expect(get.mock.calls.some(([path]) => path.startsWith('/predict'))).toBe(false);
    fireEvent.click(run);
    expect(await screen.findByText('Preview explanation')).toBeInTheDocument();
    expect(post).toHaveBeenCalledWith('/policy/evaluate/CASE-1', { config_override: {} }, expect.anything());
    for (const [tab, title] of [
      ['Past Cases (RAG)', 'No matching historical cases'],
      ['Evidence', 'Image verification'],
      ['Timeline', 'Case timeline'],
      ['Actions & Notes', 'Action history'],
      ['Overview', 'Citizen issue'],
    ]) {
      fireEvent.click(nav.getByText(tab));
      expect(await screen.findByText(title)).toBeInTheDocument();
      expect(screen.getByText(/Rule R-01 Active/)).toBeInTheDocument();
    }
    expect(get.mock.calls.filter(([path]) => path === '/review/CASE-1')).toHaveLength(1);
    expect(post).toHaveBeenCalledTimes(1);
    expect(screen.getByText('79%')).toBeInTheDocument();
  });

  it('does not render confidential content or request traces for a regular officer', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: ticket });
    mount('/ai-analysis', 'officer');
    await screen.findByText(/Restricted case/);
    expect(screen.queryByText('Protected submission')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Reveal Identity' })).toBeNull();
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('requires a reason for audited identity access and clears revealed details when dismissed', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: ticket });
    const post = vi
      .spyOn(apiClient, 'post')
      .mockResolvedValue({ data: { revealed_identity: { full_name: 'Protected reporter' } } });
    mount('/actions-notes');
    fireEvent.click(await screen.findByRole('button', { name: 'Reveal Identity' }));
    const dialog = within(screen.getByRole('dialog'));
    const submit = dialog.getByRole('button', { name: 'Confirm Reveal Identity' });
    expect(submit).toBeDisabled();
    fireEvent.change(dialog.getByRole('textbox'), { target: { value: 'Case follow-up' } });
    fireEvent.click(submit);
    expect(await screen.findByText('Protected reporter')).toBeInTheDocument();
    expect(post).toHaveBeenCalledWith('/review/CASE-1/reveal-identity', { reason: 'Case follow-up' });
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByText('Protected reporter')).toBeNull());
  });

  it('does not render the removed Agent execution section or request /traces on AI Analysis', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: ticket });
    mount('/ai-analysis');
    await screen.findByRole('button', { name: 'Run AI Analysis' });
    expect(screen.queryByText('Agent execution')).toBeNull();
    expect(get.mock.calls.some(([path]) => path === '/traces')).toBe(false);
  });

  it('renders Open in Langfuse only when a real trace URL is returned', async () => {
    const langfuseUrl = 'https://langfuse.example.invalid/project/test/traces/trace-1';
    const get = vi
      .spyOn(apiClient, 'get')
      .mockResolvedValueOnce({ data: { ...ticket, trace_id: 'trace-1', langfuse_url: langfuseUrl } });
    mount('');
    const link = await screen.findByRole('link', { name: 'Open in Langfuse' });
    expect(link).toHaveAttribute('href', langfuseUrl);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');

    cleanup();
    const fallbackUrl = 'https://langfuse.example.invalid/project/test/traces/trace-2';
    get.mockResolvedValueOnce({ data: { ...ticket, trace_id: 'trace-2', trace_url: fallbackUrl } });
    mount('');
    const fallbackLink = await screen.findByRole('link', { name: 'Open in Langfuse' });
    expect(fallbackLink).toHaveAttribute('href', fallbackUrl);
    expect(fallbackLink).toHaveAttribute('target', '_blank');
    expect(fallbackLink).toHaveAttribute('rel', 'noopener noreferrer');

    cleanup();
    get.mockResolvedValueOnce({
      data: { ...ticket, trace_id: 'trace-3', langfuse_url: null, trace_url: null },
    });
    mount('');
    await screen.findByRole('button', { name: 'Refresh' });
    expect(screen.queryByRole('link', { name: 'Open in Langfuse' })).toBeNull();
  });
});
