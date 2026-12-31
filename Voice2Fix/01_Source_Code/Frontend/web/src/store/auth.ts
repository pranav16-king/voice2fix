import { create } from 'zustand';
import { apiClient, getApiErrorMessage, resolveApiUrl, setUnauthorizedHandler } from '../api/client';
import type {
  AuthUser,
  ChangeEmailRequest,
  ForgotPasswordResponse,
  LoginRequest,
  LoginResponse,
  ResetPasswordRequest,
  SseConnectionState,
  UserRole,
} from '../api/types';

const TOKEN_KEY = 'v2f_token';
const USER_KEY = 'v2f_user';

export function normalizeRole(raw: unknown): UserRole {
  const val = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  if (
    val === 'admin' ||
    val === 'officer' ||
    val === 'sensitive_cell' ||
    val === 'supervisor' ||
    val === 'department' ||
    val === 'citizen'
  ) {
    return val;
  }
  if (val === 'sensitive-cell' || val === 'sensitivecell') return 'sensitive_cell';
  if (val === 'dept' || val === 'department_officer') return 'department';
  return 'officer';
}

function normalizeUser(raw: Partial<AuthUser> & Record<string, unknown>): AuthUser {
  return {
    id: String(raw.id ?? raw.user_id ?? raw.sub ?? ''),
    email: String(raw.email ?? ''),
    name: String(raw.name ?? raw.full_name ?? raw.officer_name ?? raw.email ?? 'Officer'),
    role: normalizeRole(raw.role),
    department_id: typeof raw.department_id === 'string' ? raw.department_id : null,
    department_name: typeof raw.department_name === 'string' ? raw.department_name : null,
    jurisdiction: typeof raw.jurisdiction === 'string' ? raw.jurisdiction : null,
    must_reset_password: Boolean(raw.must_reset_password),
  };
}

function readStoredAuth(): { token: string | null; user: AuthUser | null } {
  try {
    const token = window.localStorage.getItem(TOKEN_KEY);
    const rawUser = window.localStorage.getItem(USER_KEY);
    if (!token || !rawUser) return { token: null, user: null };
    const parsed = JSON.parse(rawUser) as Partial<AuthUser> & Record<string, unknown>;
    return { token, user: normalizeUser(parsed) };
  } catch {
    return { token: null, user: null };
  }
}

let activeEventSource: EventSource | null = null;

interface AuthState {
  token: string | null;
  user: AuthUser | null;
  isAuthenticated: boolean;
  isHydrated: boolean;
  isLoading: boolean;
  error: string | null;
  sseState: SseConnectionState;
  lastSseEventAt: string | null;

  login: (payload: LoginRequest) => Promise<AuthUser>;
  registerCitizen: (payload: {
    full_name: string;
    email: string;
    password: string;
    mobile_number: string;
    preferred_language?: string;
  }) => Promise<AuthUser>;
  bootstrapAdmin: (payload: {
    full_name: string;
    email: string;
    password: string;
    mobile_number: string;
    preferred_language?: string;
  }) => Promise<AuthUser>;
  forgotPassword: (email: string) => Promise<ForgotPasswordResponse>;
  resetPassword: (payload: ResetPasswordRequest) => Promise<{ message: string }>;
  changeEmail: (payload: ChangeEmailRequest) => Promise<{ message: string; email?: string }>;
  refreshMe: () => Promise<AuthUser | null>;
  logout: () => void;
  clearError: () => void;
  updateDepartmentEmailLocal: (email: string) => void;
  setSseState: (state: SseConnectionState) => void;
  connectSse: () => void;
  disconnectSse: () => void;
}

const initial = typeof window !== 'undefined' ? readStoredAuth() : { token: null, user: null };

export const useAuthStore = create<AuthState>((set, get) => ({
  token: initial.token,
  user: initial.user,
  isAuthenticated: Boolean(initial.token && initial.user),
  isHydrated: true,
  isLoading: false,
  error: null,
  sseState: 'disconnected',
  lastSseEventAt: null,

  clearError: () => set({ error: null }),

  login: async (payload: LoginRequest) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<LoginResponse & Record<string, unknown>>(
        '/auth/login',
        payload,
      );
      const token = data.access_token ?? data.token;
      if (!token) {
        throw new Error('We could not complete sign-in right now. Please try again.');
      }
      window.localStorage.setItem(TOKEN_KEY, token);

      let user: AuthUser;
      if (data.user) {
        user = normalizeUser(data.user as Partial<AuthUser> & Record<string, unknown>);
      } else {
        const meRes = await apiClient.get<Partial<AuthUser> & Record<string, unknown>>('/auth/me');
        user = normalizeUser(meRes.data);
      }

      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
      set({
        token,
        user,
        isAuthenticated: true,
        isLoading: false,
        error: null,
      });
      return user;
    } catch (err) {
      const message = getApiErrorMessage(err, 'Invalid credentials');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  registerCitizen: async (payload) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<LoginResponse & Record<string, unknown>>(
        '/auth/register',
        payload,
      );
      const token = data.access_token ?? data.token;
      if (!token || !data.user) {
        throw new Error('Registration did not return an authenticated citizen account');
      }
      const user = normalizeUser(data.user as Partial<AuthUser> & Record<string, unknown>);
      if (user.role !== 'citizen') {
        throw new Error('Registration returned an unexpected account role');
      }
      window.localStorage.setItem(TOKEN_KEY, token);
      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
      set({ token, user, isAuthenticated: true, isLoading: false, error: null });
      return user;
    } catch (err) {
      const message = getApiErrorMessage(err, 'Unable to create your account');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  bootstrapAdmin: async (payload) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<LoginResponse & Record<string, unknown>>(
        '/auth/bootstrap-admin',
        payload,
      );
      const token = data.access_token ?? data.token;
      if (!token) {
        throw new Error('We could not finish account setup right now. Please try again.');
      }
      window.localStorage.setItem(TOKEN_KEY, token);
      const user = data.user
        ? normalizeUser(data.user as Partial<AuthUser> & Record<string, unknown>)
        : normalizeUser({ email: payload.email, name: payload.full_name, role: 'admin' });
      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
      set({
        token,
        user,
        isAuthenticated: true,
        isLoading: false,
        error: null,
      });
      return user;
    } catch (err) {
      const message = getApiErrorMessage(err, 'Unable to initialize administrator');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  forgotPassword: async (email: string) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<ForgotPasswordResponse>('/auth/forgot-password', {
        email,
      });
      set({ isLoading: false });
      return data;
    } catch (err) {
      const message = getApiErrorMessage(err, 'Unable to send password reset email');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  resetPassword: async (payload: ResetPasswordRequest) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<{ message?: string }>('/auth/reset-password', payload);
      set({ isLoading: false });
      return { message: data?.message ?? 'Password reset completed successfully' };
    } catch (err) {
      const message = getApiErrorMessage(err, 'Unable to reset password');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  changeEmail: async (payload: ChangeEmailRequest) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await apiClient.post<{
        message?: string;
        email?: string;
        user?: Partial<AuthUser> & Record<string, unknown>;
      }>('/auth/change-email', payload);

      const currentUser = get().user;
      const updatedEmail = data.user?.email ?? data.email ?? payload.new_email;
      if (currentUser && updatedEmail) {
        const nextUser: AuthUser = data.user
          ? normalizeUser(data.user)
          : { ...currentUser, email: String(updatedEmail) };
        window.localStorage.setItem(USER_KEY, JSON.stringify(nextUser));
        set({ user: nextUser });
      }
      set({ isLoading: false });
      return {
        message: data?.message ?? 'Email update verified and saved',
        email: String(updatedEmail),
      };
    } catch (err) {
      const message = getApiErrorMessage(err, 'Unable to update email address');
      set({ isLoading: false, error: message });
      throw new Error(message);
    }
  },

  refreshMe: async () => {
    const token = get().token;
    if (!token) return null;
    try {
      const { data } = await apiClient.get<Partial<AuthUser> & Record<string, unknown>>('/auth/me');
      const user = normalizeUser(data);
      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
      set({ user, isAuthenticated: true });
      return user;
    } catch {
      return null;
    }
  },

  updateDepartmentEmailLocal: (email: string) => {
    const currentUser = get().user;
    if (!currentUser) return;
    const nextUser = { ...currentUser, email };
    try {
      window.localStorage.setItem(USER_KEY, JSON.stringify(nextUser));
    } catch {
      // ignore storage errors
    }
    set({ user: nextUser });
  },

  logout: () => {
    get().disconnectSse();
    try {
      window.localStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(USER_KEY);
    } catch {
      // ignore storage errors
    }
    set({
      token: null,
      user: null,
      isAuthenticated: false,
      isLoading: false,
      error: null,
      sseState: 'disconnected',
      lastSseEventAt: null,
    });
  },

  setSseState: (sseState: SseConnectionState) => set({ sseState }),

  connectSse: () => {
    const { token, user } = get();
    if (!token || !user || typeof EventSource === 'undefined') return;
    if (activeEventSource) return;

    const streamPath =
      user.role === 'department'
        ? `/stream/officer?department_id=${encodeURIComponent(user.department_id ?? '')}&token=${encodeURIComponent(token)}`
        : `/stream/officer?token=${encodeURIComponent(token)}`;

    set({ sseState: 'connecting' });
    const es = new EventSource(resolveApiUrl(streamPath));
    activeEventSource = es;

    es.onopen = () => {
      set({ sseState: 'connected' });
    };

    es.onmessage = (event) => {
      set({ sseState: 'connected', lastSseEventAt: new Date().toISOString() });
      try {
        const parsed: unknown = JSON.parse(event.data);
        window.dispatchEvent(new CustomEvent('v2f:sse', { detail: parsed }));
      } catch {
        window.dispatchEvent(new CustomEvent('v2f:sse', { detail: event.data }));
      }
    };

    es.onerror = () => {
      set({ sseState: 'error' });
    };
  },

  disconnectSse: () => {
    if (activeEventSource) {
      activeEventSource.close();
      activeEventSource = null;
    }
    set({ sseState: 'disconnected' });
  },
}));

setUnauthorizedHandler(() => {
  useAuthStore.getState().logout();
});
