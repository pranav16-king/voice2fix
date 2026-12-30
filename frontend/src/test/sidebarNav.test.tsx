import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { AppShell } from '../components/layout/AppShell';

function renderShell(route = '/cmd/queue') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <TranslatorProvider>
          <MemoryRouter initialEntries={[route]}>
            <AppShell>
              <div>Workspace Content</div>
            </AppShell>
          </MemoryRouter>
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe('Simple flat AppShell sidebar', () => {
  beforeEach(() => {
    window.localStorage.clear();
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1440 });
    window.matchMedia = vi.fn().mockImplementation(() => ({
      matches: false,
      media: '',
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
    useAuthStore.setState({
      token: 'test-token',
      isAuthenticated: true,
      user: {
        id: 'USR-ADMIN-1',
        email: 'admin@voice2fix.gov',
        name: 'Pranav Khaire',
        role: 'admin',
      },
      connectSse: vi.fn(),
      disconnectSse: vi.fn(),
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows all 15 command centre links directly without category accordions', () => {
    renderShell('/cmd/queue');
    const nav = screen.getByRole('navigation');
    expect(within(nav).queryAllByRole('button')).toHaveLength(0);
    const links = within(nav).getAllByRole('link');
    expect(links).toHaveLength(15);
    expect(within(nav).getByRole('link', { name: 'Overview' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Grievances' })).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: 'Department Coordination' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Cases & Evidence' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Field Verification' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Recurring Issues' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Pending Replies' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Map & duplicates' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Departments & Assets' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Civic Impact' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Impact & Accountability' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Reports' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'AI Security Center' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Follow-ups & Connectivity' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Settings & policy' })).toBeInTheDocument();
  });

  it('shows Impact & Accountability link in the department sidebar', () => {
    useAuthStore.setState({
      token: 'test-token',
      isAuthenticated: true,
      user: {
        id: 'USR-DEPT-1',
        email: 'dept@voice2fix.gov',
        name: 'Ward Engineer',
        role: 'department',
        department_id: 'WATER',
      },
    });
    renderShell('/dept/accountability');
    const nav = screen.getByRole('navigation');
    const link = within(nav).getByRole('link', { name: 'Impact & Accountability' });
    expect(link).toBeInTheDocument();
    expect(link).toHaveAttribute('aria-current', 'page');
  });

  it('shows tooltip on hover when collapsed to icon rail', () => {
    renderShell('/cmd/reports');
    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));

    const reportsLink = screen.getByRole('link', { name: 'Reports' });
    fireEvent.mouseEnter(reportsLink);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Reports');

    fireEvent.mouseLeave(reportsLink);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });
});
