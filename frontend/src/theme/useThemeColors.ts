import { useEffect, useState } from 'react';
import { useTheme, type ThemeName } from './ThemeProvider';

export interface ResolvedThemeColors {
  bg: string;
  surface: string;
  raised: string;
  border: string;
  text: string;
  muted: string;
  accent: string;
  onAccent: string;
  allow: string;
  block: string;
  ask: string;
}

const FALLBACK_BY_THEME: Record<ThemeName, ResolvedThemeColors> = {
  light: {
    bg: 'rgb(246, 245, 241)',
    surface: 'rgb(255, 255, 255)',
    raised: 'rgb(240, 238, 231)',
    border: 'rgb(228, 225, 216)',
    text: 'rgb(28, 27, 24)',
    muted: 'rgb(107, 103, 92)',
    accent: 'rgb(242, 183, 5)',
    onAccent: 'rgb(28, 27, 24)',
    allow: 'rgb(30, 123, 58)',
    block: 'rgb(180, 35, 24)',
    ask: 'rgb(194, 65, 12)',
  },
  dark: {
    bg: 'rgb(18, 20, 19)',
    surface: 'rgb(26, 29, 28)',
    raised: 'rgb(34, 38, 37)',
    border: 'rgb(47, 52, 50)',
    text: 'rgb(232, 236, 233)',
    muted: 'rgb(155, 163, 158)',
    accent: 'rgb(227, 179, 65)',
    onAccent: 'rgb(20, 18, 10)',
    allow: 'rgb(74, 222, 128)',
    block: 'rgb(248, 113, 113)',
    ask: 'rgb(251, 146, 60)',
  },
  black: {
    bg: 'rgb(0, 0, 0)',
    surface: 'rgb(11, 11, 11)',
    raised: 'rgb(22, 22, 22)',
    border: 'rgb(42, 42, 42)',
    text: 'rgb(245, 245, 245)',
    muted: 'rgb(154, 154, 154)',
    accent: 'rgb(255, 255, 255)',
    onAccent: 'rgb(0, 0, 0)',
    allow: 'rgb(74, 222, 128)',
    block: 'rgb(255, 107, 107)',
    ask: 'rgb(255, 169, 77)',
  },
  grey: {
    bg: 'rgb(217, 220, 221)',
    surface: 'rgb(236, 238, 238)',
    raised: 'rgb(246, 247, 247)',
    border: 'rgb(191, 195, 197)',
    text: 'rgb(31, 35, 37)',
    muted: 'rgb(79, 87, 91)',
    accent: 'rgb(47, 52, 55)',
    onAccent: 'rgb(255, 255, 255)',
    allow: 'rgb(27, 110, 55)',
    block: 'rgb(164, 38, 27)',
    ask: 'rgb(168, 71, 10)',
  },
};

function readChannel(styles: CSSStyleDeclaration, prop: string, fallback: string): string {
  const raw = styles.getPropertyValue(prop).trim();
  if (!raw) return fallback;
  const parts = raw.split(/\s+/);
  return parts.length >= 3 ? `rgb(${parts[0]}, ${parts[1]}, ${parts[2]})` : fallback;
}

function readResolvedColors(theme: ThemeName): ResolvedThemeColors {
  const fallback = FALLBACK_BY_THEME[theme];
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return fallback;
  }
  const styles = getComputedStyle(document.documentElement);
  return {
    bg: readChannel(styles, '--bg', fallback.bg),
    surface: readChannel(styles, '--surface', fallback.surface),
    raised: readChannel(styles, '--raised', fallback.raised),
    border: readChannel(styles, '--border', fallback.border),
    text: readChannel(styles, '--text', fallback.text),
    muted: readChannel(styles, '--muted', fallback.muted),
    accent: readChannel(styles, '--accent', fallback.accent),
    onAccent: readChannel(styles, '--on-accent', fallback.onAccent),
    allow: readChannel(styles, '--allow', fallback.allow),
    block: readChannel(styles, '--block', fallback.block),
    ask: readChannel(styles, '--ask', fallback.ask),
  };
}

/** Resolves CSS RGB-channel variables to real rgb(...) strings for Recharts & Canvas/SVG props. */
export function useThemeColors(): ResolvedThemeColors {
  const { theme } = useTheme();
  const [colors, setColors] = useState<ResolvedThemeColors>(() => readResolvedColors(theme));

  useEffect(() => {
    setColors(readResolvedColors(theme));
  }, [theme]);

  return colors;
}
