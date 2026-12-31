import React from 'react';
import ReactDOM from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'sonner';
import './theme/tokens.css';
import { ThemeProvider } from './theme/ThemeProvider';
import { TranslatorProvider } from './i18n/TranslatorProvider';
import { App } from './App';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      gcTime: 10 * 60_000,
      retry: (failureCount, err) => {
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 401 || status === 403 || status === 404) return false;
        return failureCount < 1;
      },
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    },
  },
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <TranslatorProvider>
          <App />
          <Toaster
            position="bottom-right"
            toastOptions={{
              style: {
                backgroundColor: 'rgb(var(--surface))',
                color: 'rgb(var(--text))',
                border: '1px solid rgb(var(--border))',
                borderRadius: '12px',
              },
            }}
          />
        </TranslatorProvider>
      </ThemeProvider>
    </QueryClientProvider>
  </React.StrictMode>,
);
