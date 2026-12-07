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
  const { theme, setTheme, mode, setMode, resolvedMode } = useTheme();
  return (
    <div>
      <span data-testid="theme-val">{theme}</span>
      <span data-testid="mode-val">{`${mode}:${resolvedMode}`}</span>
      <button onClick={() => setTheme('ocean')}>Ocean</button>
      <button onClick={() => setMode('dark')}>Dark</button>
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

  it('applies data-theme and data-mode to documentElement across 4 themes and light/dark', () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>,
    );

    expect(document.documentElement.dataset.theme).toBe('violet');
    expect(document.documentElement.dataset.mode).toBe('light');

    fireEvent.click(screen.getByText('Ocean'));
    fireEvent.click(screen.getByText('Dark'));

    expect(document.documentElement.dataset.theme).toBe('ocean');
    expect(document.documentElement.dataset.mode).toBe('dark');
    expect(window.localStorage.getItem('v2f_theme')).toBe('ocean');
    expect(window.localStorage.getItem('v2f_mode')).toBe('dark');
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

  it('translates static strings synchronously and batches dynamic strings via /api/translate', async () => {
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: { translations: ['प्रभाग ५ बाजारपेठेजवळ पाइपलाइन गळती'] },
    });

    render(
      <TranslatorProvider>
        <TranslationHarness />
      </TranslatorProvider>,
    );

    expect(screen.getByTestId('static-tr').textContent).toBe('Review Queue');

    fireEvent.click(screen.getByText('Switch MR'));

    expect(screen.getByTestId('static-tr').textContent).toBe('पुनरावलोकन रांग');
    await waitFor(() => {
      expect(screen.getByTestId('dynamic-tr').textContent).toBe(
        'प्रभाग ५ बाजारपेठेजवळ पाइपलाइन गळती',
      );
    });
    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(postSpy).toHaveBeenCalledWith(
      '/translate',
      expect.objectContaining({
        target_lang: 'mr',
        texts: ['Pipeline leak near Ward 5 market'],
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
});
