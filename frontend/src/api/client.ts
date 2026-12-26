import axios, { AxiosError } from 'axios';

const RAW_BASE = import.meta.env.VITE_API_BASE_URL;

// Default to same-origin '/api' in both dev (Vite proxy) and production so builds
// never embed localhost URLs or trigger mixed-content errors on remote hosts.
export const API_BASE_URL: string =
  typeof RAW_BASE === 'string' && RAW_BASE.trim().length > 0
    ? RAW_BASE.replace(/\/+$/, '')
    : '/api';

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

export function getApiErrorMessage(err: unknown, fallback = 'Request failed'): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | { detail?: string | Array<{ msg?: string }>; message?: string; error?: string }
      | undefined;
    if (typeof data?.detail === 'string' && data.detail.trim()) return data.detail;
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const joined = data.detail.map((d) => d.msg).filter(Boolean).join('; ');
      if (joined) return joined;
    }
    if (typeof data?.message === 'string' && data.message.trim()) return data.message;
    if (typeof data?.error === 'string' && data.error.trim()) return data.error;
    if (err.code === 'ERR_NETWORK' || !err.response) {
      return 'Backend API is unreachable. Check your network connection and server status.';
    }
    if (err.message) return err.message;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}
