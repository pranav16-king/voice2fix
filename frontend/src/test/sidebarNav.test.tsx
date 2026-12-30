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

describe('Modern collapsible AppShell sidebar', () => {
  beforeEach(() => {
    window.localStorage.clear();
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1440 });
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('max-width: 1279px') ? false : false,
      media: query,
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

  it('starts all 7 categories collapsed, expands individually and via Expand all / Collapse all', () => {
    renderShell('/cmd/queue');
    const nav = screen.getByRole('navigation');
    const groupButtons = within(nav).getAllByRole('button');
    expect(groupButtons.length).toBe(7);
    groupButtons.forEach((btn) => {
      expect(btn).toHaveAttribute('aria-expanded', 'false');
    });

    // Click Overview & Grievances to expand its nested options
    const overviewGroup = within(nav).getByRole('button', { name: /Overview & Grievances/i });
    fireEvent.click(overviewGroup);
    expect(overviewGroup).toHaveAttribute('aria-expanded', 'true');
    const overviewRegion = document.getElementById('nav-group-overview-grievances')!;
    expect(overviewRegion).toHaveAttribute('data-open', 'true');
    expect(within(overviewRegion).getByRole('link', { name: 'Overview' })).toBeInTheDocument();
    expect(within(overviewRegion).getByRole('link', { name: 'Grievances' })).toHaveAttribute(
      'aria-current',
      'page',
    );

    // Re-click collapses it
    fireEvent.click(overviewGroup);
    expect(overviewGroup).toHaveAttribute('aria-expanded', 'false');
    expect(overviewRegion).toHaveAttribute('data-open', 'false');

    // Expand all shows all 7 categories and all 9 existing links
    fireEvent.click(screen.getByRole('button', { name: 'Expand all categories' }));
    groupButtons.forEach((btn) => {
      expect(btn).toHaveAttribute('aria-expanded', 'true');
    });
    expect(within(nav).getAllByRole('link').length).toBe(14);

    // Collapse all closes every category again
    fireEvent.click(screen.getByRole('button', { name: 'Collapse all categories' }));
    groupButtons.forEach((btn) => {
      expect(btn).toHaveAttribute('aria-expanded', 'false');
    });
  });

  it('shows a flyout with all options inside a category when collapsed to icon rail', () => {
    renderShell('/cmd/reports');
    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));

    const deptGroupBtn = screen.getByRole('button', { name: 'Departments & Reports' });
    fireEvent.click(deptGroupBtn);

    const menu = screen.getByRole('menu', { name: 'Departments & Reports' });
    expect(within(menu).getByRole('menuitem', { name: 'Departments & Assets' })).toBeInTheDocument();
    expect(within(menu).getByRole('menuitem', { name: 'Reports' })).toHaveAttribute(
      'aria-current',
      'page',
    );

    // Escape closes the flyout
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('menu', { name: 'Departments & Reports' })).not.toBeInTheDocument();
  });
});
