import React, { useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Building2,
  ChevronDown,
  ClipboardCheck,
  Database,
  FileText,
  FolderSearch,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Mail,
  MapPin,
  Menu,
  Monitor,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Send,
  SlidersHorizontal,
  Sun,
  X,
} from 'lucide-react';
import { useAuthStore } from '../../store/auth';
import { useTheme, type ThemeModePreference, type ThemeName } from '../../theme/ThemeProvider';
import { LANGUAGE_OPTIONS, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import { AccountSecurityModal } from '../../pages/auth/AccountSecurityModal';
import { StatusChip } from '../ui/Primitives';

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const COMMAND_CENTRE_NAV: NavItem[] = [
  { to: '/cmd/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/cmd/queue', label: 'Review Queue', icon: Inbox },
  { to: '/cmd/cases', label: 'Cases & Evidence', icon: FolderSearch },
  { to: '/cmd/duplicates', label: 'Duplicate Groups & Map', icon: MapPin },
  { to: '/cmd/sla', label: 'Predictive SLA', icon: Activity },
  { to: '/cmd/actions', label: 'Actions & Outbox', icon: Send },
  { to: '/cmd/assets', label: 'Departments & Assets', icon: Database },
  { to: '/cmd/audit', label: 'Audit & Traces', icon: FileText },
  { to: '/cmd/policy', label: 'Policy Config', icon: SlidersHorizontal },
];

const DEPARTMENT_NAV: NavItem[] = [
  { to: '/dept', label: 'Department Workspace', icon: Building2 },
  { to: '/dept/work-orders', label: 'Work Orders', icon: ClipboardCheck },
  { to: '/dept/account', label: 'Account & Email', icon: Mail },
];

function formatRoleLabel(role: string, departmentId?: string | null): string {
  switch (role) {
    case 'admin':
      return 'Admin';
    case 'sensitive_cell':
      return 'Sensitive Cell';
    case 'supervisor':
      return 'Supervisor';
    case 'department':
      return departmentId ? `Department Officer · ${departmentId}` : 'Department Officer';
    case 'citizen':
      return 'Citizen';
    default:
      return 'Officer';
  }
}

const SidebarLinkItem: React.FC<{
  item: NavItem;
  collapsed: boolean;
  onNavigate?: () => void;
}> = ({ item, collapsed, onNavigate }) => {
  const translated = useTr(item.label);
  const Icon = item.icon;

  return (
    <NavLink
      to={item.to}
      end={item.to === '/dept'}
      onClick={onNavigate}
      title={collapsed ? translated : undefined}
      className="group relative flex items-center h-11 px-3 rounded-[12px] text-[14px] font-semibold transition-colors duration-120"
      style={({ isActive }) => ({
        backgroundColor: isActive ? 'var(--primary-soft)' : 'transparent',
        color: isActive ? 'var(--primary-text)' : 'var(--text-muted)',
      })}
    >
      {({ isActive }) => (
        <>
          {isActive ? (
            <span
              aria-hidden="true"
              className="absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-r-full"
              style={{ backgroundColor: 'var(--primary)' }}
            />
          ) : null}
          <span className="w-5 h-5 inline-flex items-center justify-center shrink-0">
            <Icon className="w-5 h-5" strokeWidth={1.75} />
          </span>
          {!collapsed ? <span className="ml-3 truncate">{translated}</span> : null}
        </>
      )}
    </NavLink>
  );
};

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, sseState, connectSse, disconnectSse } = useAuthStore();
  const { theme, setTheme, mode, setMode, themes } = useTheme();
  const { lang, setLang, isTranslating } = useTranslator();

  const [collapsed, setCollapsed] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth < 1280 : false,
  );
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const [securityModalOpen, setSecurityModalOpen] = useState(false);
  const themeMenuRef = useRef<HTMLDivElement | null>(null);

  const trBrand = useTr('Voice2Fix Command');
  const trSignOut = useTr('Sign out');
  const trSecurity = useTr('Account security');
  const trTheme = useTr('Theme');
  const trAppearance = useTr('Appearance');
  const trLight = useTr('Light');
  const trDark = useTr('Dark');
  const trSystem = useTr('System');
  const trLive = useTr('Live');
  const trConnecting = useTr('Connecting');
  const trOffline = useTr('Offline');

  const navItems = useMemo(
    () => (user?.role === 'department' ? DEPARTMENT_NAV : COMMAND_CENTRE_NAV),
    [user?.role],
  );

  // Auto-collapse sidebar below 1280px per voice2fix-web-design §5.2
  useEffect(() => {
    const mql = window.matchMedia('(max-width: 1279px)');
    const sync = (matches: boolean) => setCollapsed(matches);
    sync(mql.matches);
    const handler = (e: MediaQueryListEvent) => sync(e.matches);
    mql.addEventListener('change', handler);
    return () => mql.removeEventListener('change', handler);
  }, []);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    connectSse();
    return () => {
      disconnectSse();
    };
  }, [connectSse, disconnectSse]);

  useEffect(() => {
    if (!themeMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (themeMenuRef.current && !themeMenuRef.current.contains(e.target as Node)) {
        setThemeMenuOpen(false);
      }
    };
    window.addEventListener('mousedown', onPointerDown);
    return () => window.removeEventListener('mousedown', onPointerDown);
  }, [themeMenuOpen]);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const sseMeta =
    sseState === 'connected'
      ? { color: 'var(--success)', label: trLive }
      : sseState === 'connecting'
        ? { color: 'var(--warning)', label: trConnecting }
        : { color: 'var(--text-disabled)', label: trOffline };

  const activeThemeObj = themes.find((t) => t.id === theme) ?? themes[0];

  return (
    <div className="min-h-[100dvh] flex flex-col" style={{ backgroundColor: 'var(--bg)' }}>
      {/* 64px Sticky Top Bar (§5.2) */}
      <header
        className="sticky top-0 z-30 h-16 px-4 lg:px-6 flex items-center justify-between gap-3 hairline-b"
        style={{ backgroundColor: 'var(--surface)' }}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          {/* Mobile menu toggle */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label={mobileMenuOpen ? 'Close navigation' : 'Open navigation'}
            className="md:hidden w-10 h-10 rounded-[12px] inline-flex items-center justify-center transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
            style={{ color: 'var(--text)' }}
          >
            {mobileMenuOpen ? (
              <X className="w-5 h-5" strokeWidth={1.75} />
            ) : (
              <Menu className="w-5 h-5" strokeWidth={1.75} />
            )}
          </button>

          {/* Desktop sidebar collapse toggle */}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden md:inline-flex w-10 h-10 rounded-[12px] items-center justify-center transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            {collapsed ? (
              <PanelLeftOpen className="w-5 h-5" strokeWidth={1.75} />
            ) : (
              <PanelLeftClose className="w-5 h-5" strokeWidth={1.75} />
            )}
          </button>

          {/* 32px Logo + Wordmark */}
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src="/logo.png"
              alt="Voice2Fix logo"
              className="w-8 h-8 rounded-[8px] object-contain shrink-0"
            />
            <span
              className="hidden sm:block text-[16px] font-semibold leading-5 truncate"
              style={{ color: 'var(--text)' }}
            >
              {trBrand}
            </span>
          </div>

          {user ? (
            <div className="hidden sm:flex items-center gap-2 ml-2">
              <StatusChip
                label={formatRoleLabel(user.role, user.department_id)}
                tone="primary"
              />
              <span
                className="hidden xl:inline-flex items-center gap-1.5 text-[12px] font-medium px-2 h-6 rounded-[6px]"
                style={{
                  backgroundColor: 'var(--surface-alt)',
                  color: 'var(--text-muted)',
                }}
                title={`Event stream: ${sseMeta.label}`}
              >
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: sseMeta.color }}
                />
                <span>{sseMeta.label}</span>
              </span>
            </div>
          ) : null}
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-2 shrink-0">
          {/* Language Switcher EN | मराठी | हिंदी */}
          <div
            className="inline-flex items-center p-0.5 rounded-[10px] h-9"
            style={{
              backgroundColor: 'var(--surface-alt)',
              border: '1px solid var(--border)',
            }}
            role="group"
            aria-label="Language switcher"
          >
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
            {isTranslating ? (
              <span
                className="sr-only"
                aria-live="polite"
              >
                Translating interface text
              </span>
            ) : null}
          </div>

          {/* Theme Palette + Mode Selector */}
          <div className="relative" ref={themeMenuRef}>
            <button
              type="button"
              onClick={() => setThemeMenuOpen((v) => !v)}
              aria-expanded={themeMenuOpen}
              aria-label="Select colour theme"
              style={{
                backgroundColor: 'var(--surface)',
                border: '1px solid var(--border)',
                color: 'var(--text)',
              }}
              className="h-9 px-2.5 rounded-[10px] inline-flex items-center gap-2 text-[13px] font-semibold transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
            >
              <span
                className="w-3 h-3 rounded-full shrink-0"
                style={{ backgroundColor: activeThemeObj.swatch }}
              />
              <span className="hidden lg:inline">{activeThemeObj.label}</span>
              <ChevronDown className="w-3.5 h-3.5 opacity-70" strokeWidth={1.75} />
            </button>

            {themeMenuOpen ? (
              <div
                style={{
                  backgroundColor: 'var(--surface)',
                  border: '1px solid var(--border)',
                  boxShadow: 'var(--shadow-e2)',
                }}
                className="absolute right-0 mt-2 w-56 rounded-[12px] p-3 z-40 flex flex-col gap-3"
              >
                <div>
                  <div
                    className="text-[12px] font-semibold mb-2"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    {trTheme}
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {themes.map((opt) => {
                      const active = opt.id === theme;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => {
                            setTheme(opt.id as ThemeName);
                            setThemeMenuOpen(false);
                          }}
                          style={{
                            backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                            color: active ? 'var(--primary-text)' : 'var(--text)',
                            border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                          }}
                          className="h-8 px-2.5 rounded-[8px] flex items-center gap-2 text-[12px] font-semibold cursor-pointer"
                        >
                          <span
                            className="w-2.5 h-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: opt.swatch }}
                          />
                          <span>{opt.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="hairline-t pt-2.5">
                  <div
                    className="text-[12px] font-semibold mb-2"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    {trAppearance}
                  </div>
                  <div className="grid grid-cols-3 gap-1">
                    {(
                      [
                        { id: 'light', label: trLight, Icon: Sun },
                        { id: 'dark', label: trDark, Icon: Moon },
                        { id: 'system', label: trSystem, Icon: Monitor },
                      ] as Array<{ id: ThemeModePreference; label: string; Icon: typeof Sun }>
                    ).map(({ id, label, Icon }) => {
                      const active = mode === id;
                      return (
                        <button
                          key={id}
                          type="button"
                          onClick={() => {
                            setMode(id);
                            setThemeMenuOpen(false);
                          }}
                          aria-pressed={active}
                          style={{
                            backgroundColor: active ? 'var(--primary-soft)' : 'transparent',
                            color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                            border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                          }}
                          className="h-8 rounded-[8px] inline-flex items-center justify-center gap-1 text-[11px] font-semibold cursor-pointer"
                        >
                          <Icon className="w-3.5 h-3.5" strokeWidth={1.75} />
                          <span>{label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : null}
          </div>

          {/* Account Security (Change Email / Reset Password) */}
          <button
            type="button"
            onClick={() => setSecurityModalOpen(true)}
            aria-label={trSecurity}
            title={trSecurity}
            style={{
              backgroundColor: 'var(--surface)',
              border: '1px solid var(--border)',
              color: 'var(--text)',
            }}
            className="h-9 px-2.5 rounded-[10px] inline-flex items-center gap-2 text-[13px] font-semibold transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
          >
            <KeyRound className="w-4 h-4" strokeWidth={1.75} />
            <span className="hidden xl:inline">{trSecurity}</span>
          </button>

          {/* Logout */}
          <button
            type="button"
            onClick={handleLogout}
            aria-label={trSignOut}
            title={trSignOut}
            style={{
              backgroundColor: 'var(--surface)',
              border: '1px solid var(--border)',
              color: 'var(--text)',
            }}
            className="h-9 px-2.5 rounded-[10px] inline-flex items-center gap-2 text-[13px] font-semibold transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
          >
            <LogOut className="w-4 h-4" strokeWidth={1.75} />
            <span className="hidden lg:inline">{trSignOut}</span>
          </button>
        </div>
      </header>

      {/* Main Workspace Container */}
      <div className="flex flex-1 min-h-0">
        {/* Desktop & Tablet Left Sidebar: 248px expanded / 72px collapsed */}
        <aside
          aria-label="Primary navigation"
          style={{
            backgroundColor: 'var(--surface)',
          }}
          className={`hidden md:flex flex-col shrink-0 sticky top-16 h-[calc(100dvh-64px)] hairline-r transition-[width] duration-200 ease-in-out ${
            collapsed ? 'w-[72px]' : 'w-[248px]'
          }`}
        >
          <nav className="flex-1 overflow-y-auto p-3 flex flex-col gap-1">
            {navItems.map((item) => (
              <SidebarLinkItem key={item.to} item={item} collapsed={collapsed} />
            ))}
          </nav>

          {user && !collapsed ? (
            <div className="p-3 hairline-t">
              <div
                className="rounded-[12px] p-3 text-[12px]"
                style={{ backgroundColor: 'var(--surface-alt)' }}
              >
                <div className="font-semibold truncate" style={{ color: 'var(--text)' }}>
                  {user.name}
                </div>
                <div className="truncate mt-0.5" style={{ color: 'var(--text-muted)' }}>
                  {user.email}
                </div>
              </div>
            </div>
          ) : null}
        </aside>

        {/* Mobile Drawer Navigation (< 768px) */}
        {mobileMenuOpen ? (
          <div
            className="fixed inset-0 top-16 z-40 md:hidden bg-black/40"
            onClick={() => setMobileMenuOpen(false)}
          >
            <aside
              onClick={(e) => e.stopPropagation()}
              style={{ backgroundColor: 'var(--surface)' }}
              className="w-[248px] h-full hairline-r p-3 flex flex-col justify-between overflow-y-auto"
            >
              <nav className="flex flex-col gap-1">
                {navItems.map((item) => (
                  <SidebarLinkItem
                    key={item.to}
                    item={item}
                    collapsed={false}
                    onNavigate={() => setMobileMenuOpen(false)}
                  />
                ))}
              </nav>
              {user ? (
                <div className="pt-3 hairline-t">
                  <StatusChip
                    label={formatRoleLabel(user.role, user.department_id)}
                    tone="primary"
                  />
                  <div className="text-[12px] mt-2 truncate" style={{ color: 'var(--text-muted)' }}>
                    {user.email}
                  </div>
                </div>
              ) : null}
            </aside>
          </div>
        ) : null}

        {/* Fluid Content Area capped at 1600px (§4.1 & §5.2) */}
        <main className="flex-1 min-w-0">
          <div className="max-w-[1600px] mx-auto p-4 md:p-6 2xl:p-8">{children}</div>
        </main>
      </div>

      <AccountSecurityModal
        open={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
      />
    </div>
  );
};
