import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { SecurityNotice } from '../components/security/SecurityNotice';
import { apiClient } from '../api/client';

vi.mock('../i18n/TranslatorProvider', () => ({ Tr: ({ text }: { text: string }) => <>{text}</> }));

const show = (events: unknown[]) => {
  vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { events } });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <SecurityNotice ticketId="GRV-1" />
    </QueryClientProvider>,
  );
};

describe('SecurityNotice', () => {
  it('shows the risk, the blocked action and that the complaint was processed', async () => {
    show([{ event_id: 'SEC-1', detected_at: null, source: 'mobile', categories: ['privilege_escalation'], risk_level: 'CRITICAL',
      blocked_actions: ['ADMIN_ACCESS_ESCALATION'], reasons: ['Not allowed.'], genuine_grievance_processed: true }]);
    expect(await screen.findByText('Suspicious input detected')).toBeTruthy();
    expect(screen.getByText('admin access escalation')).toBeTruthy();
    expect(screen.getByText('processed normally')).toBeTruthy();
  });

  it('renders nothing for a clean case', async () => {
    const view = show([]);
    await new Promise((r) => setTimeout(r, 20));
    expect(view.container.innerHTML).toBe('');
  });
});
