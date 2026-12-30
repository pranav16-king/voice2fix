import '../../theme/workspace.css';
import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  KeyRound,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';
import { useAuthStore } from '../../store/auth';
import { useTheme, type ThemeName } from '../../theme/ThemeProvider';
import { LANGUAGE_OPTIONS, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import { AccountSecurityModal } from '../../pages/auth/AccountSecurityModal';
import { StatusChip } from '../ui/Primitives';
import {
  COMMAND_CENTRE_GROUPS,
  formatRoleLabel,
  SidebarNav,
} from './SidebarNav';

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, sseState, connectSse, disconnectSse } = useAuthStore();
  const { theme, setTheme, themes, largeMode, setLargeMode } = useTheme();
  const { lang, setLang, isTranslating } = useTranslator();

  const [collapsed, setCollapsed] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth < 1280 : false,
  );
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const [securityModalOpen, setSecurityModalOpen] = useState(false);
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});
  const themeMenuRef = useRef<HTMLDivElement | null>(null);
  const toggleGroup = (id: string) =>
    setOpenGroups((prev) => ({ ...prev, [id]: !prev[id] }));
  const setAllGroups = (expanded: boolean) => {
    if (!expanded) {
      setOpenGroups({});
      return;
    }
    setOpenGroups(
      Object.fromEntries(COMMAND_CENTRE_GROUPS.map((g) => [g.id, true])),
    );
  };

  const trBrand = useTr('Voice2Fix Command');
  const trSignOut = useTr('Sign out');
  const trSecurity = useTr('Account security');
  const trTheme = useTr('Theme');
  const trLargeMode = useTr('Large mode (16px)');
  const trLive = useTr('Live');
  const trConnecting = useTr('Reconnecting');
  const trOffline = useTr('Offline · Stale');

  const isDepartmentUser = user?.role === 'department';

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
    if (!mobileMenuOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileMenuOpen]);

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
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setThemeMenuOpen(false);
    };
    window.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [themeMenuOpen]);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const sseMeta =
    sseState === 'connected'
      ? { dotClass: 'bg-allow', pillClass: 'bg-allow-bg text-allow border-allow/25', label: trLive }
      : sseState === 'connecting'
        ? { dotClass: 'bg-ask', pillClass: 'bg-ask-bg text-ask border-ask/25', label: trConnecting }
        : { dotClass: 'bg-block', pillClass: 'bg-block-bg text-block border-block/25', label: trOffline };

  const activeThemeObj = themes.find((t) => t.id === theme) ?? themes[0];

  return (
    <div className="min-h-[100dvh] flex flex-col bg-bg text-ink" data-workspace={location.pathname.startsWith('/cmd') || undefined}>
      {/* 56px Sticky Top Bar (agentgauntlet-design §5) */}
      <header className="sticky top-0 z-30 h-14 px-4 lg:px-6 flex items-center justify-between gap-3 bg-surface hairline-b">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label={mobileMenuOpen ? 'Close navigation' : 'Open navigation'}
            className="md:hidden w-9 h-9 rounded-[8px] inline-flex items-center justify-center transition-colors duration-120 hover:bg-raised text-ink cursor-pointer"
          >
            {mobileMenuOpen ? (
              <X className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <Menu className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            )}
          </button>

          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden md:inline-flex w-9 h-9 rounded-[8px] items-center justify-center transition-colors duration-120 hover:bg-raised text-muted cursor-pointer"
          >
            {collapsed ? (
              <PanelLeftOpen className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <PanelLeftClose className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            )}
          </button>

          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src="/logo.svg"
              alt="Voice2Fix logo"
              className="w-7 h-7 rounded-[6px] object-contain shrink-0"
            />
            <span className="hidden sm:block text-[15px] font-semibold leading-5 truncate text-ink">
              {trBrand}
            </span>
          </div>

          {user ? (
            <div className="hidden sm:flex items-center gap-2 ml-2">
              <StatusChip
                label={formatRoleLabel(user.role, user.department_id)}
                tone="neutral"
              />
              <span
                className={`hidden xl:inline-flex items-center gap-1.5 text-[12px] font-semibold px-2 h-6 rounded-[6px] border ${sseMeta.pillClass}`}
                title={`Event stream: ${sseMeta.label}`}
              >
                <span className={`w-2 h-2 rounded-full shrink-0 ${sseMeta.dotClass}`} />
                <span>{sseMeta.label}</span>
              </span>
            </div>
          ) : null}
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-2 shrink-0">
          {/* Language Switcher EN | मराठी | हिंदी */}
          <div
            className="inline-flex items-center p-0.5 rounded-[8px] h-9 bg-raised border border-line"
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
                  className={`px-2 md:px-2.5 h-7 rounded-[6px] text-[12px] font-semibold transition-colors duration-120 cursor-pointer ${
                    active ? 'bg-accent text-on-accent' : 'bg-transparent text-muted hover:text-ink'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
            {isTranslating ? (
              <span className="sr-only" aria-live="polite">
                Translating interface text
              </span>
            ) : null}
          </div>

          {/* 4-Theme Swatch Switcher + Large Mode (agentgauntlet-design §3) */}
          <div className="relative" ref={themeMenuRef}>
            <button
              type="button"
              onClick={() => setThemeMenuOpen((v) => !v)}
              aria-expanded={themeMenuOpen}
              aria-label="Select colour theme"
              className="h-9 px-2.5 rounded-[8px] inline-flex items-center gap-2 text-[13px] font-semibold bg-surface border border-line text-ink transition-colors duration-120 hover:bg-raised cursor-pointer"
            >
              <span className="inline-flex items-center gap-0.5 shrink-0" aria-hidden="true">
                <span className="w-2.5 h-2.5 rounded-full bg-surface border border-line" />
                <span className="w-2.5 h-2.5 rounded-full bg-ink" />
                <span className="w-2.5 h-2.5 rounded-full bg-accent border border-line" />
              </span>
              <span className="hidden lg:inline">{activeThemeObj.label}</span>
              <ChevronDown className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
            </button>

            {themeMenuOpen ? (
              <div
                role="menu"
                aria-label="Appearance options"
                className="absolute right-0 mt-2 w-60 rounded-[12px] p-3 z-40 flex flex-col gap-3 bg-surface border border-line"
              >
                <div>
                  <div className="text-[12px] font-semibold mb-2 text-muted">
                    {trTheme}
                  </div>
                  <div className="flex flex-col gap-1">
                    {themes.map((opt) => {
                      const active = opt.id === theme;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          role="menuitemradio"
                          aria-checked={active}
                          onClick={() => {
                            setTheme(opt.id as ThemeName);
                            setThemeMenuOpen(false);
                          }}
                          className={`h-9 px-2.5 rounded-[8px] flex items-center justify-between gap-2 text-[13px] font-semibold border cursor-pointer ${
                            active
                              ? 'bg-accent text-on-accent border-transparent'
                              : 'bg-raised text-ink border-line hover:bg-surface'
                          }`}
                        >
                          <span className="inline-flex items-center gap-2">
                            <span
                              data-theme={opt.id}
                              className="inline-flex items-center gap-0.5 px-1 py-0.5 rounded-[4px] bg-bg border border-line"
                              aria-hidden="true"
                            >
                              <span className="w-2.5 h-2.5 rounded-full bg-surface border border-line" />
                              <span className="w-2.5 h-2.5 rounded-full bg-ink" />
                              <span className="w-2.5 h-2.5 rounded-full bg-accent" />
                            </span>
                            <span>{opt.label}</span>
                          </span>
                          {active ? (
                            <Check className="w-3.5 h-3.5 shrink-0" strokeWidth={2.2} aria-hidden="true" />
                          ) : null}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="pt-2 hairline-t flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-ink">{trLargeMode}</span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={largeMode}
                    onClick={() => setLargeMode(!largeMode)}
                    className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold border cursor-pointer ${
                      largeMode
                        ? 'bg-accent text-on-accent border-transparent'
                        : 'bg-raised text-muted border-line'
                    }`}
                  >
                    {largeMode ? 'ON' : 'OFF'}
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={() => setSecurityModalOpen(true)}
            aria-label={trSecurity}
            title={trSecurity}
            className="h-9 px-2.5 rounded-[8px] inline-flex items-center gap-2 text-[13px] font-semibold bg-surface border border-line text-ink transition-colors duration-120 hover:bg-raised cursor-pointer"
          >
            <KeyRound className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span className="hidden xl:inline">{trSecurity}</span>
          </button>

          <button
            type="button"
            onClick={handleLogout}
            aria-label={trSignOut}
            title={trSignOut}
            className="h-9 px-2.5 rounded-[8px] inline-flex items-center gap-2 text-[13px] font-semibold bg-surface border border-line text-ink transition-colors duration-120 hover:bg-raised cursor-pointer"
          >
            <LogOut className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span className="hidden lg:inline">{trSignOut}</span>
          </button>
        </div>
      </header>

      {/* Main Workspace Container */}
      <div className="flex flex-1 min-h-0">
        {/* Desktop & Tablet Left Sidebar: 268px expanded / 68px collapsed */}
        <aside
          aria-label="Primary navigation"
          className={`hidden md:flex flex-col shrink-0 sticky top-14 h-[calc(100dvh-56px)] bg-surface hairline-r transition-[width] duration-200 ease-in-out ${
            collapsed ? 'w-[68px]' : 'w-[268px]'
          }`}
        >
          <SidebarNav
            isDepartmentUser={isDepartmentUser}
            collapsed={collapsed}
            currentPath={location.pathname}
            openGroups={openGroups}
            onToggleGroup={toggleGroup}
            onSetAllGroups={setAllGroups}
            user={user}
          />
        </aside>

        {/* Mobile Drawer Navigation (< 768px) */}
        {mobileMenuOpen ? (
          <div
            className="fixed inset-0 top-14 z-40 md:hidden bg-black/50 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
          >
            <aside
              aria-label="Mobile navigation"
              onClick={(e) => e.stopPropagation()}
              className="w-[276px] max-w-[85vw] h-full bg-surface hairline-r flex flex-col min-h-0"
            >
              <SidebarNav
                isDepartmentUser={isDepartmentUser}
                collapsed={false}
                currentPath={location.pathname}
                openGroups={openGroups}
                onToggleGroup={toggleGroup}
                onSetAllGroups={setAllGroups}
                onNavigate={() => setMobileMenuOpen(false)}
                user={user}
              />
            </aside>
          </div>
        ) : null}

        {/* Content Area capped at 1920px with 24px padding (§5) */}
        <main className="flex-1 min-w-0 bg-bg">
          {sseState === 'disconnected' && user ? (
            <div
              role="status"
              className="mx-4 md:mx-6 mt-4 rounded-[8px] border border-ask/30 bg-ask-bg text-ask px-3 py-2 text-[12px] font-semibold flex items-center gap-2"
            >
              <AlertTriangle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>Live telemetry disconnected — displayed panels may be stale until reconnected.</span>
            </div>
          ) : null}
          <div className="max-w-[1920px] mx-auto p-6">{children}</div>
        </main>
      </div>

      <AccountSecurityModal
        open={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
      />
    </div>
  );
};
