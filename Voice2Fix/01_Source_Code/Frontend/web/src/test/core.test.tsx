import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider, useTheme } from '../theme/ThemeProvider';
import { TranslatorProvider, useTr, useTranslator } from '../i18n/TranslatorProvider';
import { RnSurface, RnText } from '../components/ui/RnSurface';
import { apiClient } from '../api/client';
import App from '../App';

const ThemeHarness: React.FC = () => {
  const { theme, setTheme, resolvedMode } = useTheme();
  return (
    <div>
      <span data-testid="theme-val">{theme}</span>
      <span data-testid="mode-val">{resolvedMode}</span>
      <button onClick={() => setTheme('grey')}>Grey</button>
      <button onClick={() => setTheme('black')}>Black</button>
    </div>
  );
};

const TranslationHarness: React.FC = () => {
  const { lang, setLang } = useTranslator();
  const staticLabel = useTr('Review Queue');
  const dynamicSummary = useTr('Pipeline leak near Ward 5 market');
  return (
    <div>
      <span data-testid="lang-val">{lang}</span>
      <span data-testid="static-tr">{staticLabel}</span>
      <span data-testid="dynamic-tr">{dynamicSummary}</span>
      <button onClick={() => setLang('mr')}>Switch MR</button>
    </div>
  );
};

describe('Voice2Fix Web Core Phase 1', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('applies the selected neutral theme to documentElement', () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>,
    );

    expect(document.documentElement.dataset.theme).toBe('light');

    fireEvent.click(screen.getByText('Grey'));
    fireEvent.click(screen.getByText('Black'));

    expect(document.documentElement.dataset.theme).toBe('black');
    expect(document.documentElement.dataset.mode).toBeUndefined();
    expect(window.localStorage.getItem('ag-theme')).toBe('black');
  });

  it('renders React Native Web primitives cleanly', () => {
    render(
      <RnSurface testID="rn-box">
        <RnText>Department operations</RnText>
      </RnSurface>,
    );

    expect(screen.getByTestId('rn-box')).toBeInTheDocument();
    expect(screen.getByText('Department operations')).toBeInTheDocument();
  });

  it('translates UI and dynamic strings dynamically via chunked /api/translate without static tables', async () => {
    const postSpy = vi.spyOn(apiClient, 'post').mockImplementation(async (url) => {
      if (url === '/translate') {
        return {
          data: {
            translated: ['पुनरावलोकन रांग', 'प्रभाग ५ बाजारपेठेजवळ पाइपलाइन गळती'],
            translations: ['पुनरावलोकन रांग', 'प्रभाग ५ बाजारपेठेजवळ पाइपलाइन गळती'],
          },
        };
      }
      return { data: {} };
    });

    render(
      <TranslatorProvider>
        <TranslationHarness />
      </TranslatorProvider>,
    );

    expect(screen.getByTestId('static-tr').textContent).toBe('Review Queue');

    fireEvent.click(screen.getByText('Switch MR'));

    await waitFor(() => {
      expect(screen.getByTestId('static-tr').textContent).toBe('पुनरावलोकन रांग');
      expect(screen.getByTestId('dynamic-tr').textContent).toBe(
        'प्रभाग ५ बाजारपेठेजवळ पाइपलाइन गळती',
      );
    });
    expect(postSpy).toHaveBeenCalledWith(
      '/translate',
      expect.objectContaining({
        lang: 'mr',
        target_lang: 'mr',
        texts: ['Review Queue', 'Pipeline leak near Ward 5 market'],
      }),
    );
  });

  it('renders dual-role LoginPage when unauthenticated', () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ThemeProvider>
          <TranslatorProvider>
            <App />
          </TranslatorProvider>
        </ThemeProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByText('Command Centre Login')).toBeInTheDocument();
    expect(screen.getByText('Department Officer Login')).toBeInTheDocument();
    expect(screen.getByText('Sign in to Voice2Fix')).toBeInTheDocument();
    expect(screen.getByText('Smarter Grievance Management')).toBeInTheDocument();
    expect(screen.getByAltText('Voice2Fix logo')).toBeInTheDocument();

    const pwInput = screen.getByLabelText('Password') as HTMLInputElement;
    expect(pwInput.type).toBe('password');
    fireEvent.click(screen.getByRole('button', { name: 'Show password' }));
    expect(pwInput.type).toBe('text');
  });

  it('auto-fills Department Officer Login email cleanly on department selection', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation(async (url) => {
      if (url.includes('/auth/setup-status')) {
        return {
          data: { users_count: 2, staff_initialized: true, departments_count: 3, categories_count: 1 },
        };
      }
      if (url.includes('/directory/departments')) {
        return {
          data: {
            departments: [
              {
                department_id: 'D001',
                department_name: 'Public Works Department',
                contact_email: 'pwd.desk@nanded.gov.in',
              },
              {
                department_id: 'D002',
                department_name: 'Water Supply Department',
                contact_email: 'water.desk@nanded.gov.in',
              },
              {
                department_id: 'D003',
                department_name: 'Sanitation Department',
                contact_email: '',
              },
            ],
          },
        };
      }
      return { data: {} };
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ThemeProvider>
          <TranslatorProvider>
            <App />
          </TranslatorProvider>
        </ThemeProvider>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Department Officer Login' }));
    const select = (await screen.findByLabelText(/Select department/)) as HTMLSelectElement;
    const emailInput = screen.getByLabelText('Email address') as HTMLInputElement;

    expect(getSpy).toHaveBeenCalledWith('/directory/departments', { params: { for_login: true } });

    // 1. Selecting a department auto-fills its email
    fireEvent.change(select, { target: { value: 'D001' } });
    expect(emailInput.value).toBe('pwd.desk@nanded.gov.in');

    // 2. Switching departments updates the email cleanly
    fireEvent.change(select, { target: { value: 'D002' } });
    expect(emailInput.value).toBe('water.desk@nanded.gov.in');

    // 3. Switching to a department with no email clears auto-filled email without inventing one
    fireEvent.change(select, { target: { value: 'D003' } });
    expect(emailInput.value).toBe('');

    // 4. Clearing selection clears previously auto-filled email
    fireEvent.change(select, { target: { value: 'D001' } });
    expect(emailInput.value).toBe('pwd.desk@nanded.gov.in');
    fireEvent.change(select, { target: { value: '' } });
    expect(emailInput.value).toBe('');

    // 5. Clearing selection does not wipe a manually typed email
    fireEvent.change(select, { target: { value: 'D001' } });
    expect(emailInput.value).toBe('pwd.desk@nanded.gov.in');
    fireEvent.change(emailInput, { target: { value: 'manual.officer@nanded.gov.in' } });
    fireEvent.change(select, { target: { value: '' } });
    expect(emailInput.value).toBe('manual.officer@nanded.gov.in');

    // 6. Selecting a department with no email preserves a manually typed email
    fireEvent.change(select, { target: { value: 'D003' } });
    expect(emailInput.value).toBe('manual.officer@nanded.gov.in');
  });
});
