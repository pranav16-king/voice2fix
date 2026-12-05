import { useColorScheme } from 'react-native';
import tokens from './tokens.json';

export type ThemePref = 'system' | 'light' | 'dark';
export type ThemeMode = 'light' | 'dark';
export type LangCode = 'en' | 'hi' | 'mr';
export type FontScaleOption = 1 | 1.3 | 2;
export type ColorTokens = typeof tokens.light;

export const space = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  gutter: 20,
  xl: 24,
  xxl: 32,
  xxxl: 48,
};

export const radius = {
  input: 12,
  button: 12,
  badge: 12,
  card: 16,
  bubble: 18,
  sheet: 24,
  composer: 28,
  pill: 999,
};

export const size = {
  touch: 48,
  appBar: 56,
  bottomNav: 64,
  composer: 56,
  mic: 56,
  micRecording: 72,
  icon: 24,
  chipIcon: 20,
  smallIcon: 16,
  avatar: 40,
  thumb: 72,
  badge: 24,
};

export function useTheme(pref: ThemePref = 'system') {
  const system = useColorScheme();
  const mode: ThemeMode = pref === 'system' ? (system === 'dark' ? 'dark' : 'light') : pref;
  return { mode, c: tokens[mode] };
}

export function getTypeStyle(
  role: 'display' | 'titleL' | 'titleM' | 'body' | 'bodyS' | 'label' | 'button' | 'caption',
  lang: LangCode,
  scale: FontScaleOption = 1,
) {
  const isDevanagari = lang === 'hi' || lang === 'mr';
  const devaBump = isDevanagari ? 2 : 0;

  const base = {
    display: { fontSize: 28, lineHeight: 36 + devaBump, fontWeight: '700' as const },
    titleL: { fontSize: 22, lineHeight: 28 + devaBump, fontWeight: '700' as const },
    titleM: { fontSize: 18, lineHeight: 24 + devaBump, fontWeight: '600' as const },
    body: { fontSize: 16, lineHeight: 24 + devaBump, fontWeight: '400' as const },
    bodyS: { fontSize: 14, lineHeight: 20 + devaBump, fontWeight: '400' as const },
    label: { fontSize: 14, lineHeight: 20 + devaBump, fontWeight: '600' as const },
    button: { fontSize: 16, lineHeight: 24 + devaBump, fontWeight: '600' as const },
    caption: { fontSize: 12, lineHeight: 16 + devaBump, fontWeight: '400' as const },
  }[role];

  return {
    fontSize: Math.round(base.fontSize * scale),
    lineHeight: Math.round(base.lineHeight * scale),
    fontWeight: base.fontWeight,
    fontFamily: isDevanagari
      ? '"Noto Sans Devanagari", "Nirmala UI", "Inter", system-ui, sans-serif'
      : '"Inter", "Noto Sans Devanagari", system-ui, sans-serif',
  };
}
