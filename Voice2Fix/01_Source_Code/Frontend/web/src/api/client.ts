import axios, { AxiosError } from 'axios';

const RAW_BASE = import.meta.env.API_BASE_URL || import.meta.env.VITE_API_BASE_URL;

export const BACKEND_ORIGIN = 'https://voice2fix-backend-production-f6647ba9.up.railway.app';

export const API_BASE_URL: string =
  typeof RAW_BASE === 'string' && RAW_BASE.trim().length > 0
    ? RAW_BASE.replace(/\/+$/, '')
    : `${BACKEND_ORIGIN}/api`;

const TOKEN_KEY = 'v2f_token';

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function resolveApiUrl(path: string): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  if (/^https?:\/\//i.test(API_BASE_URL)) {
    return `${API_BASE_URL}${clean}`;
  }
  const prefix = API_BASE_URL.startsWith('/') ? API_BASE_URL : `/${API_BASE_URL}`;
  return `${prefix}${clean}`;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) {
    config.headers = config.headers ?? {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

const AUTH_EXEMPT_401_PATHS = [
  '/auth/login',
  '/auth/forgot-password',
  '/auth/reset-password',
];

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const status = error.response?.status;
    const reqUrl = error.config?.url ?? '';
    const isExempt = AUTH_EXEMPT_401_PATHS.some((p) => reqUrl.includes(p));

    if (status === 401 && !isExempt && unauthorizedHandler) {
      unauthorizedHandler();
    }
    return Promise.reject(error);
  },
);

const DEFAULT_ERROR_MESSAGE = 'Something went wrong. Please try again in a moment.';
const UNREACHABLE_ERROR_MESSAGE =
  'The service is temporarily unreachable. Please check your internet connection and try again.';
const TIMEOUT_ERROR_MESSAGE =
  'This is taking longer than expected. Please try again in a moment.';

const TECHNICAL_ERROR_PATTERN =
  /api\s+(?:is\s+)?(?:not\s+)?unreachable|api\s+error|backend|server\s+(?:is\s+)?unreachable|server\s+error|internal\s+server|dioexception|axioserror|request\s+failed\s+with\s+status|network\s+error|failed\s+to\s+fetch|econnrefused|econnreset|etimedout|enotfound|err_network|socket\s+hang\s+up|syntaxerror|typeerror|referenceerror|mongodb|pymongo|mongomock|redis|qdrant|groq|gemini|openrouter|\bllm\b|\bbrevo\b|sqlalchemy|psycopg|celery|uvicorn|fastapi|starlette|pydantic|stack\s*trace|traceback|\bexception\b|\bjson\b|http\s*5\d\d|status\s+code\s+\d+|\bendpoint\b|railway\.app|\brailway\b|localhost|127\.0\.0\.1|10\.0\.2\.2|https?:\/\/|wss?:\/\/|<!doctype|<html/i;

function sanitizeUserErrorMessage(raw: string | undefined | null): string | null {
  if (typeof raw !== 'string') return null;
  let cleaned = raw.trim();
  if (!cleaned) return null;
  if (cleaned.startsWith('Value error, ')) {
    cleaned = cleaned.slice('Value error, '.length).trim();
  }
  if (!cleaned) return null;
  if (cleaned.includes('\n  at ') || cleaned.includes('Traceback (')) return null;
  if (TECHNICAL_ERROR_PATTERN.test(cleaned)) return null;
  return cleaned;
}

function fallbackForHttpStatus(status: number | undefined, fallback: string): string {
  if (status === 400) return 'Please check the details you entered and try again.';
  if (status === 401) return 'Your session has expired or your sign-in details are incorrect.';
  if (status === 403) return 'You do not have permission to perform this action.';
  if (status === 404) return 'We could not find what you were looking for.';
  if (status === 408 || status === 504) return TIMEOUT_ERROR_MESSAGE;
  if (status === 409) return 'This item already exists or conflicts with recent changes.';
  if (status === 413) return 'The uploaded file is too large. Please choose a smaller file.';
  if (status === 422) return 'Please check the highlighted fields and try again.';
  if (status === 429) return 'Too many requests right now. Please wait a moment and try again.';
  if (typeof status === 'number' && status >= 500) {
    return 'Something went wrong on our side. Please try again in a moment.';
  }
  return fallback;
}

export function getApiErrorMessage(err: unknown, fallback = DEFAULT_ERROR_MESSAGE): string {
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;
    if (err.code === 'ERR_CANCELED') {
      return 'The request was cancelled.';
    }
    if (err.code === 'ECONNABORTED' || err.code === 'ETIMEDOUT') {
      return TIMEOUT_ERROR_MESSAGE;
    }
    const data = err.response?.data as
      | { detail?: string | Array<{ msg?: string }>; message?: string; error?: string }
      | undefined;
    const detailText = sanitizeUserErrorMessage(typeof data?.detail === 'string' ? data.detail : null);
    if (detailText) return detailText;
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const joined = data.detail
        .map((d) => sanitizeUserErrorMessage(d.msg))
        .filter((msg): msg is string => Boolean(msg))
        .join('; ');
      if (joined) return joined;
    }
    const msgText = sanitizeUserErrorMessage(typeof data?.message === 'string' ? data.message : null);
    if (msgText) return msgText;
    const errText = sanitizeUserErrorMessage(typeof data?.error === 'string' ? data.error : null);
    if (errText) return errText;
    if (err.code === 'ERR_NETWORK' || !err.response) {
      return UNREACHABLE_ERROR_MESSAGE;
    }
    return fallbackForHttpStatus(status, fallback);
  }
  if (err instanceof Error) {
    const sanitized = sanitizeUserErrorMessage(err.message);
    if (sanitized) return sanitized;
  }
  return fallback;
}
