import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export type ThemeName = 'violet' | 'ocean' | 'forest' | 'sunset';
export type ThemeModePreference = 'light' | 'dark' | 'system';
export type ResolvedMode = 'light' | 'dark';

export interface ThemeOption {
  id: ThemeName;
  label: string;
  swatch: string;
}

export const THEME_OPTIONS: ThemeOption[] = [
  { id: 'violet', label: 'Violet', swatch: '#5B21B6' },
  { id: 'ocean', label: 'Ocean', swatch: '#0369A1' },
  { id: 'forest', label: 'Forest', swatch: '#166534' },
  { id: 'sunset', label: 'Sunset', swatch: '#C2410C' },
];

const THEME_STORAGE_KEY = 'v2f_theme';
const MODE_STORAGE_KEY = 'v2f_mode';

const BG_MAP: Record<ThemeName, Record<ResolvedMode, string>> = {
  violet: { light: '#FBF6E9', dark: '#120E1C' },
  ocean: { light: '#F2F8FC', dark: '#0B1520' },
  forest: { light: '#F5F8F1', dark: '#0D1710' },
  sunset: { light: '#FFF7ED', dark: '#1A110B' },
};

function readInitialTheme(): ThemeName {
  if (typeof window === 'undefined') return 'violet';
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (stored === 'violet' || stored === 'ocean' || stored === 'forest' || stored === 'sunset') {
    return stored;
  }
  return 'violet';
}

function readInitialMode(): ThemeModePreference {
  if (typeof window === 'undefined') return 'system';
  const stored = window.localStorage.getItem(MODE_STORAGE_KEY);
  if (stored === 'light' || stored === 'dark' || stored === 'system') {
    return stored;
  }
  return 'system';
}

function getSystemDark(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
}

interface ThemeContextValue {
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  mode: ThemeModePreference;
  setMode: (mode: ThemeModePreference) => void;
  resolvedMode: ResolvedMode;
  themes: ThemeOption[];
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemeName>(readInitialTheme);
  const [mode, setModeState] = useState<ThemeModePreference>(readInitialMode);
  const [systemDark, setSystemDark] = useState<boolean>(getSystemDark);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    mql.addEventListener('change', onChange);
    return () => mql.removeEventListener('change', onChange);
  }, []);

  const resolvedMode: ResolvedMode = useMemo(() => {
    if (mode === 'system') return systemDark ? 'dark' : 'light';
    return mode;
  }, [mode, systemDark]);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.dataset.mode = resolvedMode;
    root.style.colorScheme = resolvedMode;
    root.style.backgroundColor = BG_MAP[theme][resolvedMode];
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
      window.localStorage.setItem(MODE_STORAGE_KEY, mode);
    } catch {
      // Storage may be unavailable in restricted contexts
    }
  }, [theme, mode, resolvedMode]);

  const setTheme = useCallback((next: ThemeName) => {
    setThemeState(next);
  }, []);

  const setMode = useCallback((next: ThemeModePreference) => {
    setModeState(next);
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      setTheme,
      mode,
      setMode,
      resolvedMode,
      themes: THEME_OPTIONS,
    }),
    [theme, setTheme, mode, setMode, resolvedMode],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used inside ThemeProvider');
  }
  return ctx;
}
