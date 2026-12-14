import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export type ThemeName = 'light' | 'dark' | 'black' | 'grey';
type ThemePreference = ThemeName | 'system';
export type ResolvedMode = 'light' | 'dark';

export interface ThemeOption {
  id: ThemeName;
  label: string;
}

export const THEME_OPTIONS: ThemeOption[] = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
  { id: 'black', label: 'Black' },
  { id: 'grey', label: 'Grey' },
];

const THEME_STORAGE_KEY = 'ag-theme';
const LARGE_STORAGE_KEY = 'ag-large-mode';
const LEGACY_THEME_STORAGE_KEY = 'v2f_theme';

function isThemeName(value: string | null): value is ThemeName {
  return value === 'light' || value === 'dark' || value === 'black' || value === 'grey';
}

function readInitialPreference(): ThemePreference {
  if (typeof window === 'undefined') return 'system';
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (isThemeName(stored)) return stored;
  const legacy = window.localStorage.getItem(LEGACY_THEME_STORAGE_KEY);
  return isThemeName(legacy) ? legacy : 'system';
}

function readInitialLargeMode(): boolean {
  if (typeof window === 'undefined') return false;
  return window.localStorage.getItem(LARGE_STORAGE_KEY) === '1';
}

function getSystemDark(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
}

interface ThemeContextValue {
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  resolvedMode: ResolvedMode;
  themes: ThemeOption[];
  largeMode: boolean;
  setLargeMode: (enabled: boolean) => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [preference, setPreference] = useState<ThemePreference>(readInitialPreference);
  const [systemDark, setSystemDark] = useState<boolean>(getSystemDark);
  const [largeMode, setLargeModeState] = useState<boolean>(readInitialLargeMode);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  const theme: ThemeName = preference === 'system'
    ? (systemDark ? 'dark' : 'light')
    : preference;
  const resolvedMode: ResolvedMode = theme === 'dark' || theme === 'black' ? 'dark' : 'light';

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.dataset.large = largeMode ? '1' : '0';
    root.style.colorScheme = resolvedMode;
    const bgTriplet = getComputedStyle(root).getPropertyValue('--bg').trim();
    if (bgTriplet) {
      root.style.backgroundColor = `rgb(${bgTriplet})`;
    }
    try {
      if (preference === 'system') {
        window.localStorage.removeItem(THEME_STORAGE_KEY);
      } else {
        window.localStorage.setItem(THEME_STORAGE_KEY, preference);
      }
      window.localStorage.setItem(LARGE_STORAGE_KEY, largeMode ? '1' : '0');
    } catch {
      // Storage may be unavailable in restricted contexts.
    }
  }, [theme, preference, resolvedMode, largeMode]);

  const setTheme = useCallback((next: ThemeName) => setPreference(next), []);
  const setLargeMode = useCallback((enabled: boolean) => setLargeModeState(enabled), []);
  const value = useMemo<ThemeContextValue>(
    () => ({ theme, setTheme, resolvedMode, themes: THEME_OPTIONS, largeMode, setLargeMode }),
    [theme, setTheme, resolvedMode, largeMode, setLargeMode],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

export function useTheme(): ThemeContextValue {
  const context = useContext(ThemeContext);
  if (!context) throw new Error('useTheme must be used inside ThemeProvider');
  return context;
}
