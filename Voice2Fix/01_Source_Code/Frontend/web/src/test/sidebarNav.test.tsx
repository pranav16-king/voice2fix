import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { useAuthStore } from '../store/auth';
import { AppShell } from '../components/layout/AppShell';

function renderShell(route = '/cmd/queue', role: 'admin' | 'department' = 'admin') {
  useAuthStore.setState({
    token: 'test-token',
    isAuthenticated: true,
    user: {
      id: role === 'department' ? 'USR-DEPT-1' : 'USR-ADMIN-1',
      email: role === 'department' ? 'water@voice2fix.gov' : 'admin@voice2fix.gov',
      name: role === 'department' ? 'Water Desk' : 'Pranav Khaire',
      role,
      department_id: role === 'department' ? 'D002' : null,
    },
    connectSse: vi.fn(),
    disconnectSse: vi.fn(),
  });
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

describe('Flat AppShell sidebar', () => {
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
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders all 16 Command Centre links flat with no collapsible category groups', () => {
    renderShell('/cmd/queue', 'admin');
    const nav = screen.getByRole('navigation');
    expect(within(nav).queryAllByRole('button').length).toBe(0);
    expect(within(nav).getAllByRole('link').length).toBe(16);
    expect(within(nav).getByRole('link', { name: 'Overview' })).toBeInTheDocument();
    expect(within(nav).getByRole('link', { name: 'Grievances' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(within(nav).getByRole('link', { name: 'Settings & policy' })).toBeInTheDocument();
  });

  it('renders all 11 Department Portal links flat with no collapsible category groups', () => {
    renderShell('/dept/work-orders', 'department');
    const nav = screen.getByRole('navigation');
    expect(within(nav).queryAllByRole('button').length).toBe(0);
    expect(within(nav).getAllByRole('link').length).toBe(11);
    expect(within(nav).getByRole('link', { name: 'Grievance Management' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('shows a tooltip on hover when collapsed to icon rail', () => {
    renderShell('/cmd/reports', 'admin');
    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));

    const reportsLink = screen.getByRole('link', { name: 'Reports' });
    fireEvent.mouseEnter(reportsLink);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Reports');

    fireEvent.mouseLeave(reportsLink);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });
});
