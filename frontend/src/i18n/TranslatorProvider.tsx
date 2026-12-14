import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { apiClient } from '../api/client';
import type { TranslateResponse } from '../api/types';

export type Lang = 'en' | 'mr' | 'hi';

export interface LanguageOption {
  code: Lang;
  label: string;
  nativeLabel: string;
}

export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { code: 'en', label: 'EN', nativeLabel: 'English' },
  { code: 'mr', label: 'मराठी', nativeLabel: 'मराठी' },
  { code: 'hi', label: 'हिंदी', nativeLabel: 'हिंदी' },
];

const LANG_STORAGE_KEY = 'v2f_lang';
const TR_CACHE_PREFIX = 'v2f_tr_cache_';
const MAX_CHARS = 4800;
const DEVANAGARI_REGEX = /[\u0900-\u097F]/;

declare global {
  interface Window {
    __v2fRunDomTranslation?: (explicitLang?: string) => Promise<void>;
  }
}

function readInitialLang(): Lang {
  if (typeof window === 'undefined') return 'en';
  const stored = window.localStorage.getItem(LANG_STORAGE_KEY);
  if (stored === 'en' || stored === 'mr' || stored === 'hi') return stored;
  return 'en';
}

function splitCharChunks(texts: string[], maxChars = MAX_CHARS): string[][] {
  const chunks: string[][] = [];
  let current: string[] = [];
  let length = 0;

  for (const raw of texts) {
    const t = raw.trim();
    if (!t) continue;
    const bounded = t.length > maxChars ? t.slice(0, maxChars) : t;
    if (current.length > 0 && length + bounded.length > maxChars) {
      chunks.push(current);
      current = [bounded];
      length = bounded.length;
    } else {
      current.push(bounded);
      length += bounded.length;
    }
  }
  if (current.length > 0) chunks.push(current);
  return chunks;
}

function isNonTranslatableToken(text: string): boolean {
  return (
    /^(GRV|DRF|INC|WO|AUD|CALL|APR|SPN|ALR|RSK|POL|EVT|NTF|NL|INB|BOT|REC|USR|WT)-/i.test(text) ||
    /^[CDR]-?\d{1,4}$/.test(text) ||
    /^P-(AUTO|ROUTE)$/i.test(text) ||
    /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text) ||
    /^https?:\/\//i.test(text) ||
    /^[\d\s.,:%/+×-]+(d|h|m)?$/i.test(text)
  );
}

interface TranslatorContextValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (text: string) => string;
  translateTexts: (texts: string[], targetLang?: Lang) => Promise<Record<string, string>>;
  enqueueTranslation: (text: string) => void;
  getCachedTranslation: (text: string, targetLang?: Lang) => string;
  isTranslating: boolean;
  cacheVersion: number;
}

const TranslatorContext = createContext<TranslatorContextValue | null>(null);

export const TranslatorProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLangState] = useState<Lang>(readInitialLang);
  const [isTranslating, setIsTranslating] = useState(false);
  const [cacheVersion, setCacheVersion] = useState(0);

  const cacheRef = useRef<Map<string, string>>(new Map());
  const failedUntilRef = useRef<Map<string, number>>(new Map());
  const inFlightRef = useRef<Set<string>>(new Set());
  const queueRef = useRef<Map<Lang, Set<string>>>(new Map());
  const flushTimerRef = useRef<number | null>(null);

  // Hydrate persisted translations from localStorage on mount
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(`${TR_CACHE_PREFIX}${lang}`);
      if (raw) {
        const parsed = JSON.parse(raw) as Record<string, string>;
        let loaded = false;
        for (const [k, v] of Object.entries(parsed)) {
          if (typeof v === 'string' && v.trim()) {
            cacheRef.current.set(`${lang}::${k}`, v);
            loaded = true;
          }
        }
        if (loaded) setCacheVersion((c) => c + 1);
      }
    } catch {
      // Ignore corrupt cache storage
    }
  }, [lang]);

  // Sync active language cleanly with backend /get-language on initial boot
  useEffect(() => {
    let active = true;
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (!saved) {
      apiClient
        .get<{ lang?: string }>('/get-language')
        .then(({ data }) => {
          if (!active) return;
          const serverLang = String(data?.lang || '').trim().toLowerCase();
          if (serverLang === 'en' || serverLang === 'mr' || serverLang === 'hi') {
            setLangState(serverLang);
          }
        })
        .catch(() => {
          // Safe silent fallback when offline/unauthenticated test
        });
    }
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    root.lang = lang;
    root.dataset.lang = lang;
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch {
      // ignore storage failure
    }
    if (typeof window.__v2fRunDomTranslation === 'function') {
      const id = window.setTimeout(() => {
        void window.__v2fRunDomTranslation?.(lang);
      }, 60);
      return () => window.clearTimeout(id);
    }
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    apiClient.post('/set-language', { lang: next }).catch(() => {
      // Ignore offline language preference persistence errors
    });
  }, []);

  const persistLangCache = useCallback((targetLang: Lang) => {
    try {
      const prefix = `${targetLang}::`;
      const dump: Record<string, string> = {};
      cacheRef.current.forEach((val, key) => {
        if (key.startsWith(prefix)) {
          dump[key.slice(prefix.length)] = val;
        }
      });
      window.localStorage.setItem(`${TR_CACHE_PREFIX}${targetLang}`, JSON.stringify(dump));
    } catch {
      // ignore quota errors
    }
  }, []);

  const translateTexts = useCallback(
    async (texts: string[], targetLang: Lang = lang): Promise<Record<string, string>> => {
      const unique = Array.from(new Set(texts.map((x) => x.trim()).filter(Boolean)));
      const result: Record<string, string> = {};
      const missing: string[] = [];
      const now = Date.now();

      for (const item of unique) {
        if (isNonTranslatableToken(item)) {
          result[item] = item;
          continue;
        }
        if (targetLang === 'en' && !DEVANAGARI_REGEX.test(item)) {
          result[item] = item;
          continue;
        }
        const cacheKey = `${targetLang}::${item}`;
        const cached = cacheRef.current.get(cacheKey);
        if (cached !== undefined) {
          result[item] = cached;
          continue;
        }
        const retryAt = failedUntilRef.current.get(cacheKey) ?? 0;
        if (now < retryAt) {
          result[item] = item;
          continue;
        }
        missing.push(item);
      }

      if (missing.length === 0) return result;

      const chunks = splitCharChunks(missing, MAX_CHARS);
      setIsTranslating(true);
      try {
        for (const chunk of chunks) {
          chunk.forEach((txt) => inFlightRef.current.add(`${targetLang}::${txt}`));
          try {
            const { data } = await apiClient.post<TranslateResponse & { translated?: string[] }>(
              '/translate',
              {
                texts: chunk,
                lang: targetLang,
                target_lang: targetLang,
                source_lang: 'auto',
              },
            );

            let mapped: Record<string, string> = {};
            const arr = Array.isArray(data?.translated)
              ? data.translated
              : Array.isArray(data?.translations)
                ? data.translations
                : Array.isArray(data?.translated_texts)
                  ? data.translated_texts
                  : null;

            if (arr) {
              chunk.forEach((src, idx) => {
                const tr = arr[idx];
                mapped[src] = typeof tr === 'string' && tr.trim() ? tr : src;
              });
            } else if (data?.translations && typeof data.translations === 'object') {
              mapped = data.translations as Record<string, string>;
            } else if (Array.isArray(data?.items)) {
              const itemsArr = data.items;
              chunk.forEach((src, idx) => {
                const row = itemsArr[idx];
                const tr = row?.translated ?? row?.text;
                mapped[src] = typeof tr === 'string' && tr.trim() ? tr : src;
              });
            }

            chunk.forEach((src) => {
              const cacheKey = `${targetLang}::${src}`;
              const val = mapped[src] && mapped[src].trim() ? mapped[src] : src;
              cacheRef.current.set(cacheKey, val);
              result[src] = val;
            });
          } catch {
            const retryTime = Date.now() + 20_000;
            chunk.forEach((src) => {
              failedUntilRef.current.set(`${targetLang}::${src}`, retryTime);
              result[src] = src;
            });
          } finally {
            chunk.forEach((txt) => inFlightRef.current.delete(`${targetLang}::${txt}`));
          }
        }
        persistLangCache(targetLang);
        setCacheVersion((v) => v + 1);
      } finally {
        setIsTranslating(false);
      }

      return result;
    },
    [lang, persistLangCache],
  );

  const flushQueue = useCallback(() => {
    flushTimerRef.current = null;
    const entries = Array.from(queueRef.current.entries());
    queueRef.current.clear();

    for (const [targetLang, setItems] of entries) {
      const list = Array.from(setItems);
      if (list.length > 0) {
        void translateTexts(list, targetLang);
      }
    }
  }, [translateTexts]);

  const enqueueTranslation = useCallback(
    (text: string) => {
      const clean = text.trim();
      if (!clean || isNonTranslatableToken(clean)) return;
      if (lang === 'en' && !DEVANAGARI_REGEX.test(clean)) return;

      const cacheKey = `${lang}::${clean}`;
      if (cacheRef.current.has(cacheKey) || inFlightRef.current.has(cacheKey)) return;
      const retryAt = failedUntilRef.current.get(cacheKey) ?? 0;
      if (Date.now() < retryAt) return;

      let langSet = queueRef.current.get(lang);
      if (!langSet) {
        langSet = new Set<string>();
        queueRef.current.set(lang, langSet);
      }
      langSet.add(clean);

      if (flushTimerRef.current === null) {
        flushTimerRef.current = window.setTimeout(flushQueue, 25);
      }
    },
    [lang, flushQueue],
  );

  useEffect(() => {
    return () => {
      if (flushTimerRef.current !== null) {
        window.clearTimeout(flushTimerRef.current);
      }
    };
  }, []);

  const getCachedTranslation = useCallback(
    (text: string, targetLang: Lang = lang): string => {
      if (!text) return text;
      const clean = text.trim();
      if (!clean || isNonTranslatableToken(clean)) return text;
      if (targetLang === 'en' && !DEVANAGARI_REGEX.test(clean)) return text;
      const cached = cacheRef.current.get(`${targetLang}::${clean}`);
      return cached ?? text;
    },
    [lang],
  );

  const t = useCallback(
    (text: string): string => getCachedTranslation(text, lang),
    [getCachedTranslation, lang, cacheVersion],
  );

  const value = useMemo<TranslatorContextValue>(
    () => ({
      lang,
      setLang,
      t,
      translateTexts,
      enqueueTranslation,
      getCachedTranslation,
      isTranslating,
      cacheVersion,
    }),
    [
      lang,
      setLang,
      t,
      translateTexts,
      enqueueTranslation,
      getCachedTranslation,
      isTranslating,
      cacheVersion,
    ],
  );

  return <TranslatorContext.Provider value={value}>{children}</TranslatorContext.Provider>;
};

export function useTranslator(): TranslatorContextValue {
  const ctx = useContext(TranslatorContext);
  if (!ctx) {
    throw new Error('useTranslator must be used inside TranslatorProvider');
  }
  return ctx;
}

/**
 * Dynamic translation hook: resolves cached translations immediately and batches
 * uncached strings through POST /translate (GoogleTranslator MAX_CHARS=4800) when lang switches.
 */
export function useTr(text: string): string {
  const { lang, getCachedTranslation, enqueueTranslation, cacheVersion } = useTranslator();

  useEffect(() => {
    if (text) {
      enqueueTranslation(text);
    }
  }, [text, lang, enqueueTranslation]);

  return useMemo(
    () => getCachedTranslation(text, lang),
    [text, lang, getCachedTranslation, cacheVersion],
  );
}

export const Tr: React.FC<{ text: string }> = ({ text }) => {
  const translated = useTr(text);
  return <>{translated}</>;
};
