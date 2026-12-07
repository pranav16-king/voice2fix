import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Lock,
  Mail,
  Monitor,
  Moon,
  RefreshCw,
  Send,
  ShieldCheck,
  Sun,
} from 'lucide-react';
import { toast } from 'sonner';
import { fetchDepartments } from '../../api/department';
import { apiClient, getApiErrorMessage } from '../../api/client';
import type { PortalTab } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { useTheme, type ThemeModePreference, type ThemeName } from '../../theme/ThemeProvider';
import { LANGUAGE_OPTIONS, Tr, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import { Button, Input, Select, SkeletonCard } from '../../components/ui/Primitives';

const loginSchema = z.object({
  email: z.string().trim().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const forgotSchema = z.object({
  email: z.string().trim().email('Enter a valid account email'),
});

const resetSchema = z
  .object({
    email: z.string().trim().email('Enter a valid email address'),
    token: z.string().trim().min(4, 'Enter the reset token from your Brevo email'),
    new_password: z.string().min(8, 'Password must be at least 8 characters'),
    confirm_password: z.string().min(8, 'Confirm your new password'),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

const bootstrapSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter administrator full name'),
  email: z.string().trim().email('Enter a valid email address'),
  mobile_number: z.string().trim().min(10, 'Enter at least 10 digits'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
});

type ForgotFormValues = z.infer<typeof forgotSchema>;
type ResetFormValues = z.infer<typeof resetSchema>;
type BootstrapFormValues = z.infer<typeof bootstrapSchema>;

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const { isAuthenticated, user, login, bootstrapAdmin, forgotPassword, resetPassword } = useAuthStore();
  const { theme, setTheme, mode, setMode, themes } = useTheme();
  const { lang, setLang } = useTranslator();

  const initialResetToken = searchParams.get('token') ?? searchParams.get('reset_token') ?? '';
  const initialResetEmail = searchParams.get('email') ?? '';
  const isResetRoute = location.pathname === '/reset-password' || Boolean(initialResetToken);

  const [portalTab, setPortalTab] = useState<PortalTab>('command_centre');
  const [authView, setAuthView] = useState<'login' | 'forgot' | 'reset' | 'bootstrap'>(
    isResetRoute ? 'reset' : 'login',
  );
  const [showPassword, setShowPassword] = useState(false);
  const [deptSearch, setDeptSearch] = useState('');
  const [selectedDeptId, setSelectedDeptId] = useState<string>('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [resetInfoMsg, setResetInfoMsg] = useState<string | null>(null);

  const trTitle = useTr('Sign in to Voice2Fix');
  const trHeroTitle = useTr('Smarter Grievance Management');
  const trHeroSub = useTr(
    'Policy-gated triage, SLA oversight, and department work-order fulfillment',
  );
  const trCardSub = useTr('Choose your portal and authenticate with your assigned email');
  const trCmdTab = useTr('Command Centre Login');
  const trDeptTab = useTr('Department Officer Login');
  const trSelectDept = useTr('Select department');
  const trEmail = useTr('Email address');
  const trPassword = useTr('Password');
  const trSignIn = useTr('Sign in');
  const trForgot = useTr('Forgot password?');
  const trBackToLogin = useTr('Back to sign in');
  const trShowPw = useTr('Show password');
  const trHidePw = useTr('Hide password');
  const trEnterPw = useTr('Enter password');
  const trFilterDept = useTr('Filter department directory');
  const trFilterDeptPlaceholder = useTr('Search code or department name');
  const trChooseDept = useTr('Choose a department to prefill email');
  const trRbacFooter = useTr('Voice2Fix · RBAC Enforced');

  const setupStatusQuery = useQuery({
    queryKey: ['auth', 'setup-status'],
    queryFn: async () => {
      const { data } = await apiClient.get<{
        users_count: number;
        staff_initialized: boolean;
        departments_count: number;
        categories_count: number;
      }>('/auth/setup-status');
      return data;
    },
    staleTime: 30_000,
    retry: 0,
  });

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate(user.role === 'department' ? '/dept' : '/cmd/overview', { replace: true });
    }
  }, [isAuthenticated, user, navigate]);

  const departmentsQuery = useQuery({
    queryKey: ['directory', 'departments'],
    queryFn: fetchDepartments,
    enabled: portalTab === 'department',
    staleTime: 60_000,
    retry: 1,
  });

  const filteredDepartments = useMemo(() => {
    const list = departmentsQuery.data ?? [];
    const q = deptSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (d) =>
        d.department_id.toLowerCase().includes(q) ||
        d.department_name.toLowerCase().includes(q) ||
        d.contact_email.toLowerCase().includes(q),
    );
  }, [departmentsQuery.data, deptSearch]);

  const loginForm = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const forgotForm = useForm<ForgotFormValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { email: initialResetEmail },
  });

  const resetForm = useForm<ResetFormValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: {
      email: initialResetEmail,
      token: initialResetToken,
      new_password: '',
      confirm_password: '',
    },
  });

  const bootstrapForm = useForm<BootstrapFormValues>({
    resolver: zodResolver(bootstrapSchema),
    defaultValues: {
      full_name: '',
      email: '',
      mobile_number: '',
      password: '',
    },
  });

  const onSubmitBootstrap = async (values: BootstrapFormValues) => {
    setAuthError(null);
    try {
      const created = await bootstrapAdmin({
        ...values,
        preferred_language: lang,
      });
      toast.success(`Initialized administrator ${created.name}`);
      navigate('/cmd/overview', { replace: true });
    } catch (err) {
      setAuthError(getApiErrorMessage(err, 'Unable to initialize administrator'));
    }
  };

  const handleSelectDepartment = (deptId: string) => {
    setSelectedDeptId(deptId);
    const dept = (departmentsQuery.data ?? []).find((d) => d.department_id === deptId);
    if (dept?.contact_email) {
      loginForm.setValue('email', dept.contact_email, { shouldValidate: true });
    }
  };

  const onSubmitLogin = async (values: LoginFormValues) => {
    setAuthError(null);
    try {
      const signedIn = await login({
        email: values.email,
        password: values.password,
        role_portal: portalTab,
        department_id: portalTab === 'department' && selectedDeptId ? selectedDeptId : undefined,
      });
      toast.success(`Signed in as ${signedIn.name}`);
      navigate(signedIn.role === 'department' ? '/dept' : '/cmd/overview', { replace: true });
    } catch (err) {
      setAuthError(getApiErrorMessage(err, 'Invalid credentials'));
    }
  };

  const onSubmitForgot = async (values: ForgotFormValues) => {
    setAuthError(null);
    setResetInfoMsg(null);
    try {
      const res = await forgotPassword(values.email);
      resetForm.setValue('email', values.email);
      if (res.dev_reset_token) {
        resetForm.setValue('token', res.dev_reset_token);
      }
      setResetInfoMsg(
        res.message || `Password reset verification sent via Brevo to ${values.email}`,
      );
      setAuthView('reset');
      toast.success('Password reset email dispatched');
    } catch (err) {
      setAuthError(getApiErrorMessage(err, 'Unable to request password reset'));
    }
  };

  const onSubmitReset = async (values: ResetFormValues) => {
    setAuthError(null);
    try {
      const res = await resetPassword({
        email: values.email,
        token: values.token,
        new_password: values.new_password,
      });
      toast.success(res.message);
      loginForm.setValue('email', values.email);
      setResetInfoMsg(res.message);
      setAuthView('login');
    } catch (err) {
      setAuthError(getApiErrorMessage(err, 'Unable to reset password'));
    }
  };

  return (
    <div
      className="min-h-[100dvh] w-full grid grid-cols-1 lg:grid-cols-12"
      style={{ backgroundColor: 'var(--surface)', color: 'var(--text)' }}
    >
      {/* Left Full-Height Branded Panel (Primary Tonal Surface) */}
      <section
        aria-label="Voice2Fix platform summary"
        className="lg:col-span-5 relative overflow-hidden p-8 sm:p-12 lg:p-14 flex flex-col justify-between gap-10 lg:min-h-[100dvh]"
        style={{
          backgroundColor: 'var(--primary-hover)',
          color: 'var(--on-primary)',
        }}
      >
        {/* Subtle single-hue tonal architectural arcs */}
        <svg
          aria-hidden="true"
          viewBox="0 0 500 800"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 w-full h-full opacity-25"
        >
          <circle cx="430" cy="90" r="240" fill="var(--primary)" />
          <circle cx="40" cy="720" r="220" fill="var(--primary)" />
        </svg>

        {/* Top Brand + Hero Copy */}
        <div className="relative z-10 flex flex-col gap-10">
          <div className="flex items-center gap-3.5">
            <div className="w-11 h-11 rounded-[12px] bg-white/15 border border-white/25 inline-flex items-center justify-center p-1.5 shrink-0">
              <img
                src="/logo.png"
                alt="Voice2Fix logo"
                className="w-full h-full rounded-[8px] object-contain"
              />
            </div>
            <div className="min-w-0">
              <span className="text-[22px] font-bold tracking-[-0.01em] text-white block leading-6">
                <Tr text="Voice2Fix" />
              </span>
              <span className="text-[12px] text-white/75 block mt-0.5">
                <Tr text="Civic Grievance Operations" />
              </span>
            </div>
          </div>

          <div className="flex flex-col gap-4 max-w-[440px]">
            <h1 className="text-[32px] sm:text-[38px] lg:text-[42px] font-bold leading-[1.12] tracking-[-0.02em] text-white">
              {trHeroTitle}
            </h1>
            <p className="text-[15px] lg:text-[16px] leading-6 text-white/85">
              {trHeroSub}
            </p>
          </div>
        </div>

        {/* Bottom Capability Highlights */}
        <div className="relative z-10 flex flex-col gap-5 max-w-[440px]">
          <div className="flex items-start gap-4">
            <div className="w-11 h-11 rounded-full bg-white/15 border border-white/20 inline-flex items-center justify-center shrink-0">
              <ShieldCheck className="w-5 h-5 text-white" strokeWidth={1.75} aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <div className="text-[15px] font-semibold leading-5 text-white">
                <Tr text="Command Centre" />
              </div>
              <p className="text-[13px] leading-5 mt-1 text-white/80">
                <Tr text="Review policy gates, duplicate clusters, and SLA risks" />
              </p>
            </div>
          </div>

          <div className="flex items-start gap-4">
            <div className="w-11 h-11 rounded-full bg-white/15 border border-white/20 inline-flex items-center justify-center shrink-0">
              <BarChart3 className="w-5 h-5 text-white" strokeWidth={1.75} aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <div className="text-[15px] font-semibold leading-5 text-white">
                <Tr text="Department Officers" />
              </div>
              <p className="text-[13px] leading-5 mt-1 text-white/80">
                <Tr text="Accept assigned work orders, update field progress, and upload photos" />
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Right Full-Height Authentication Form Panel */}
      <main
        aria-label="Sign in form"
        className="lg:col-span-7 flex flex-col justify-between lg:min-h-[100dvh]"
        style={{ backgroundColor: 'var(--surface)' }}
      >
        {/* Top-Right Quiet Utility Strip inside Right Panel */}
        <header className="w-full px-6 pt-5 sm:px-10 sm:pt-6 flex items-center justify-end gap-2">
          {/* Language Switcher */}
          <div
            className="inline-flex items-center p-0.5 rounded-[10px] h-9"
            style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
            role="group"
            aria-label="Language selector"
          >
            <Globe
              className="w-3.5 h-3.5 mx-1.5 hidden sm:inline shrink-0"
              strokeWidth={1.75}
              style={{ color: 'var(--text-muted)' }}
              aria-hidden="true"
            />
            {LANGUAGE_OPTIONS.map((opt) => {
              const active = lang === opt.code;
              return (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLang(opt.code)}
                  aria-pressed={active}
                  style={{
                    backgroundColor: active ? 'var(--surface)' : 'transparent',
                    color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                  }}
                  className="px-2 md:px-2.5 h-7 rounded-[8px] text-[12px] font-semibold transition-colors duration-120 cursor-pointer"
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Theme Swatches */}
          <div
            className="hidden sm:inline-flex items-center gap-1 px-2 h-9 rounded-[10px]"
            style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
            role="group"
            aria-label="Theme selector"
          >
            {themes.map((t) => {
              const active = theme === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTheme(t.id as ThemeName)}
                  title={t.label}
                  aria-label={`${t.label} theme`}
                  aria-pressed={active}
                  className="w-6 h-6 rounded-full inline-flex items-center justify-center cursor-pointer"
                  style={{
                    border: active ? '2px solid var(--text)' : '1px solid var(--border)',
                  }}
                >
                  <span
                    className="w-3.5 h-3.5 rounded-full"
                    style={{ backgroundColor: t.swatch }}
                  />
                </button>
              );
            })}
          </div>

          {/* Light / Dark / System Mode Toggle */}
          <div
            className="inline-flex items-center p-0.5 rounded-[10px] h-9"
            style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
            role="group"
            aria-label="Color mode"
          >
            {(
              [
                { id: 'light', label: 'Light mode', Icon: Sun },
                { id: 'dark', label: 'Dark mode', Icon: Moon },
                { id: 'system', label: 'System mode', Icon: Monitor },
              ] as Array<{ id: ThemeModePreference; label: string; Icon: typeof Sun }>
            ).map(({ id, label, Icon }) => {
              const active = mode === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setMode(id)}
                  aria-label={label}
                  aria-pressed={active}
                  style={{
                    backgroundColor: active ? 'var(--surface)' : 'transparent',
                    color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                  }}
                  className="w-8 h-7 rounded-[8px] inline-flex items-center justify-center transition-colors duration-120 cursor-pointer"
                >
                  <Icon className="w-3.5 h-3.5" strokeWidth={1.75} />
                </button>
              );
            })}
          </div>
        </header>

        {/* Centered Auth Form Column */}
        <div className="flex-1 flex items-center justify-center px-6 py-8 sm:px-12 lg:px-16">
          {authView === 'login' ? (
            <div className="flex flex-col gap-6 max-w-[480px] w-full">
              <div>
                <h2 className="text-[26px] sm:text-[28px] font-bold leading-9" style={{ color: 'var(--text)' }}>
                  {trTitle}
                </h2>
                <p className="text-[14px] leading-5 mt-1.5" style={{ color: 'var(--text-muted)' }}>
                  {trCardSub}
                </p>
              </div>

              {setupStatusQuery.data && !setupStatusQuery.data.staff_initialized ? (
                <div
                  className="rounded-[12px] p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  style={{ backgroundColor: 'var(--primary-soft)', border: '1px solid var(--primary)' }}
                >
                  <div className="text-[13px]">
                    <div className="font-semibold" style={{ color: 'var(--primary-text)' }}>
                      <Tr text="Empty database detected — first-time setup required" />
                    </div>
                    <div style={{ color: 'var(--text-muted)' }}>
                      <Tr text="Create your initial Command Centre Administrator account." />
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => {
                      setAuthError(null);
                      setAuthView('bootstrap');
                    }}
                  >
                    <Tr text="Create Admin" />
                  </Button>
                </div>
              ) : null}

              {/* Dual-Role Portal Switcher */}
              <div
                className="grid grid-cols-1 sm:grid-cols-2 gap-3"
                role="tablist"
                aria-label="Login portal role"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={portalTab === 'command_centre'}
                  onClick={() => {
                    setPortalTab('command_centre');
                    setAuthError(null);
                  }}
                  style={{
                    backgroundColor:
                      portalTab === 'command_centre' ? 'var(--primary)' : 'var(--surface)',
                    color:
                      portalTab === 'command_centre' ? 'var(--on-primary)' : 'var(--text)',
                    border: `1px solid ${
                      portalTab === 'command_centre' ? 'var(--primary)' : 'var(--border)'
                    }`,
                  }}
                  className="h-11 px-4 rounded-[12px] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition-colors duration-120 cursor-pointer"
                >
                  <ShieldCheck className="w-4 h-4 shrink-0" strokeWidth={1.75} />
                  <span className="truncate">{trCmdTab}</span>
                </button>

                <button
                  type="button"
                  role="tab"
                  aria-selected={portalTab === 'department'}
                  onClick={() => {
                    setPortalTab('department');
                    setAuthError(null);
                  }}
                  style={{
                    backgroundColor:
                      portalTab === 'department' ? 'var(--primary)' : 'var(--surface)',
                    color: portalTab === 'department' ? 'var(--on-primary)' : 'var(--text)',
                    border: `1px solid ${
                      portalTab === 'department' ? 'var(--primary)' : 'var(--border)'
                    }`,
                  }}
                  className="h-11 px-4 rounded-[12px] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition-colors duration-120 cursor-pointer"
                >
                  <Building2 className="w-4 h-4 shrink-0" strokeWidth={1.75} />
                  <span className="truncate">{trDeptTab}</span>
                </button>
              </div>

              {/* Dynamic Department Directory Selector */}
              {portalTab === 'department' ? (
                <div
                  className="rounded-[12px] p-4 flex flex-col gap-3"
                  style={{
                    backgroundColor: 'var(--surface-alt)',
                    border: '1px solid var(--border)',
                  }}
                >
                  {departmentsQuery.isLoading ? (
                    <SkeletonCard lines={2} />
                  ) : departmentsQuery.isError ? (
                    <div className="flex flex-col gap-2 text-[13px]">
                      <div className="flex items-start gap-2" style={{ color: 'var(--warning)' }}>
                        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                        <span>
                          {getApiErrorMessage(
                            departmentsQuery.error,
                            'Could not load department directory',
                          )}
                        </span>
                      </div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                          You can still enter your department email manually below
                        </span>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => departmentsQuery.refetch()}
                          icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />}
                        >
                          Retry
                        </Button>
                      </div>
                    </div>
                  ) : (departmentsQuery.data ?? []).length === 0 ? (
                    <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                      <Tr text="No departments provisioned yet. Sign in as Admin to add departments or import CSV datasets." />
                    </p>
                  ) : (
                    <>
                      <Input
                        label={trFilterDept}
                        placeholder={trFilterDeptPlaceholder}
                        value={deptSearch}
                        onChange={(e) => setDeptSearch(e.target.value)}
                      />
                      <Select
                        label={`${trSelectDept} (${filteredDepartments.length})`}
                        value={selectedDeptId}
                        onChange={(e) => handleSelectDepartment(e.target.value)}
                      >
                        <option value="">{trChooseDept}</option>
                        {filteredDepartments.map((dept) => (
                          <option key={dept.department_id} value={dept.department_id}>
                            {dept.department_id} — {dept.department_name} ({dept.contact_email})
                          </option>
                        ))}
                      </Select>
                    </>
                  )}
                </div>
              ) : null}

              {resetInfoMsg ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--success-bg)', color: 'var(--success)' }}
                >
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{resetInfoMsg}</span>
                </div>
              ) : null}

              {authError ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--danger-bg)', color: 'var(--danger)' }}
                  role="alert"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{authError}</span>
                </div>
              ) : null}

              <form
                onSubmit={loginForm.handleSubmit(onSubmitLogin)}
                className="flex flex-col gap-5"
              >
                <Input
                  label={trEmail}
                  type="email"
                  autoComplete="email"
                  placeholder={
                    portalTab === 'department' ? 'dept.officer@example.org' : 'admin@voice2fix.gov'
                  }
                  leftIcon={<Mail className="w-4 h-4" strokeWidth={1.75} />}
                  error={loginForm.formState.errors.email?.message}
                  {...loginForm.register('email')}
                />

                <Input
                  label={trPassword}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder={trEnterPw}
                  leftIcon={<Lock className="w-4 h-4" strokeWidth={1.75} />}
                  rightElement={
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? trHidePw : trShowPw}
                      className="w-7 h-7 rounded-[6px] inline-flex items-center justify-center transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
                      style={{ color: 'var(--text-muted)' }}
                    >
                      {showPassword ? (
                        <EyeOff className="w-4 h-4" strokeWidth={1.75} />
                      ) : (
                        <Eye className="w-4 h-4" strokeWidth={1.75} />
                      )}
                    </button>
                  }
                  error={loginForm.formState.errors.password?.message}
                  {...loginForm.register('password')}
                />

                <div className="flex items-center justify-between gap-3 pt-1">
                  <button
                    type="button"
                    onClick={() => {
                      setAuthError(null);
                      setResetInfoMsg(null);
                      const currentEmail = loginForm.getValues('email');
                      if (currentEmail) forgotForm.setValue('email', currentEmail);
                      setAuthView('forgot');
                    }}
                    className="text-[13px] font-semibold hover:underline cursor-pointer"
                    style={{ color: 'var(--primary-text)' }}
                  >
                    {trForgot}
                  </button>

                  <Button
                    type="submit"
                    variant="primary"
                    loading={loginForm.formState.isSubmitting}
                  >
                    <span>{trSignIn}</span>
                    <ArrowRight className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                  </Button>
                </div>
              </form>
            </div>
          ) : authView === 'forgot' ? (
            <div className="flex flex-col gap-5 max-w-[480px] w-full">
              <div>
                <button
                  type="button"
                  onClick={() => {
                    setAuthError(null);
                    setAuthView('login');
                  }}
                  className="inline-flex items-center gap-1.5 text-[13px] font-semibold mb-3 cursor-pointer"
                  style={{ color: 'var(--primary-text)' }}
                >
                  <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                  <span>{trBackToLogin}</span>
                </button>
                <h2 className="text-[22px] font-bold" style={{ color: 'var(--text)' }}>
                  <Tr text="Reset password via Brevo email" />
                </h2>
                <p className="text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
                  <Tr text="Enter your Command Centre or Department account email to receive a reset token" />
                </p>
              </div>

              {authError ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--danger-bg)', color: 'var(--danger)' }}
                  role="alert"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{authError}</span>
                </div>
              ) : null}

              <form
                onSubmit={forgotForm.handleSubmit(onSubmitForgot)}
                className="flex flex-col gap-4"
              >
                <Input
                  label={trEmail}
                  type="email"
                  placeholder="admin@voice2fix.gov"
                  leftIcon={<Mail className="w-4 h-4" strokeWidth={1.75} />}
                  error={forgotForm.formState.errors.email?.message}
                  {...forgotForm.register('email')}
                />
                <div className="flex items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setAuthView('reset')}
                    className="text-[13px] font-semibold hover:underline cursor-pointer"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    <Tr text="Already have a reset token" />
                  </button>
                  <Button
                    type="submit"
                    variant="primary"
                    loading={forgotForm.formState.isSubmitting}
                    icon={<Send className="w-4 h-4" strokeWidth={1.75} />}
                  >
                    <Tr text="Send reset link" />
                  </Button>
                </div>
              </form>
            </div>
          ) : authView === 'bootstrap' ? (
            <div className="flex flex-col gap-5 max-w-[480px] w-full">
              <div>
                <button
                  type="button"
                  onClick={() => {
                    setAuthError(null);
                    setAuthView('login');
                  }}
                  className="inline-flex items-center gap-1.5 text-[13px] font-semibold mb-3 cursor-pointer"
                  style={{ color: 'var(--primary-text)' }}
                >
                  <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                  <span>{trBackToLogin}</span>
                </button>
                <h2 className="text-[22px] font-bold" style={{ color: 'var(--text)' }}>
                  <Tr text="Initialize System Administrator" />
                </h2>
                <p className="text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
                  <Tr text="Create the first admin account to configure departments, categories, and operational policies." />
                </p>
              </div>

              {authError ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--danger-bg)', color: 'var(--danger)' }}
                  role="alert"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{authError}</span>
                </div>
              ) : null}

              <form
                onSubmit={bootstrapForm.handleSubmit(onSubmitBootstrap)}
                className="flex flex-col gap-4"
              >
                <Input
                  label="Full name"
                  placeholder="Administrator name"
                  error={bootstrapForm.formState.errors.full_name?.message}
                  {...bootstrapForm.register('full_name')}
                />
                <Input
                  label={trEmail}
                  type="email"
                  placeholder="admin@organization.gov"
                  error={bootstrapForm.formState.errors.email?.message}
                  {...bootstrapForm.register('email')}
                />
                <Input
                  label="Mobile number"
                  placeholder="9876543210"
                  error={bootstrapForm.formState.errors.mobile_number?.message}
                  {...bootstrapForm.register('mobile_number')}
                />
                <Input
                  label={trPassword}
                  type="password"
                  placeholder="Minimum 8 characters"
                  error={bootstrapForm.formState.errors.password?.message}
                  {...bootstrapForm.register('password')}
                />
                <div className="flex items-center justify-end gap-2 pt-1">
                  <Button
                    type="submit"
                    variant="primary"
                    loading={bootstrapForm.formState.isSubmitting}
                    icon={<ShieldCheck className="w-4 h-4" strokeWidth={1.75} />}
                  >
                    <Tr text="Create Administrator & Sign in" />
                  </Button>
                </div>
              </form>
            </div>
          ) : (
            <div className="flex flex-col gap-5 max-w-[480px] w-full">
              <div>
                <button
                  type="button"
                  onClick={() => {
                    setAuthError(null);
                    setAuthView('login');
                  }}
                  className="inline-flex items-center gap-1.5 text-[13px] font-semibold mb-3 cursor-pointer"
                  style={{ color: 'var(--primary-text)' }}
                >
                  <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
                  <span>{trBackToLogin}</span>
                </button>
                <h2 className="text-[22px] font-bold" style={{ color: 'var(--text)' }}>
                  <Tr text="Confirm password reset" />
                </h2>
                <p className="text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
                  <Tr text="Enter the reset token from your Brevo email and choose a new password" />
                </p>
              </div>

              {resetInfoMsg ? (
                <div
                  className="rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--info-bg)', color: 'var(--info)' }}
                >
                  {resetInfoMsg}
                </div>
              ) : null}

              {authError ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--danger-bg)', color: 'var(--danger)' }}
                  role="alert"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{authError}</span>
                </div>
              ) : null}

              <form
                onSubmit={resetForm.handleSubmit(onSubmitReset)}
                className="flex flex-col gap-4"
              >
                <Input
                  label={trEmail}
                  type="email"
                  placeholder="admin@voice2fix.gov"
                  error={resetForm.formState.errors.email?.message}
                  {...resetForm.register('email')}
                />
                <Input
                  label="Reset token / verification code"
                  placeholder="Paste token from Brevo email"
                  error={resetForm.formState.errors.token?.message}
                  {...resetForm.register('token')}
                />
                <Input
                  label="New password"
                  type="password"
                  placeholder="Minimum 8 characters"
                  error={resetForm.formState.errors.new_password?.message}
                  {...resetForm.register('new_password')}
                />
                <Input
                  label="Confirm new password"
                  type="password"
                  placeholder="Re-enter new password"
                  error={resetForm.formState.errors.confirm_password?.message}
                  {...resetForm.register('confirm_password')}
                />
                <div className="flex items-center justify-end gap-2 pt-1">
                  <Button
                    type="submit"
                    variant="primary"
                    loading={resetForm.formState.isSubmitting}
                    icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} />}
                  >
                    <Tr text="Confirm password reset" />
                  </Button>
                </div>
              </form>
            </div>
          )}
        </div>

        {/* Quiet bottom footer spacing */}
        <div className="px-6 pb-5 sm:px-10 text-[12px] flex items-center justify-end" style={{ color: 'var(--text-muted)' }}>
          <span>{trRbacFooter}</span>
        </div>
      </main>
    </div>
  );
};
