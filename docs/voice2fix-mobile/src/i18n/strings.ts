import en from './en.json';
import hi from './hi.json';
import mr from './mr.json';
import type { LangCode } from '../theme/theme';

export type AppStrings = typeof en;

const DICTS: Record<LangCode, AppStrings> = {
  en,
  hi,
  mr,
};

export function getStrings(lang: LangCode): AppStrings {
  return DICTS[lang] ?? en;
}

export function formatStr(template: string, vars: Record<string, string | number>): string {
  let out = template;
  for (const [k, v] of Object.entries(vars)) {
    out = out.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v));
  }
  return out;
}
