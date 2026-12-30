import '../../theme/workspace.css';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  ChartColumn, ChartPie,
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  Database,
  FolderSearch,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  SlidersHorizontal,
  Wifi,
  X,
} from 'lucide-react';
import { useAuthStore } from '../../store/auth';
import { useTheme, type ThemeName } from '../../theme/ThemeProvider';
import { LANGUAGE_OPTIONS, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import { AccountSecurityModal } from '../../pages/auth/AccountSecurityModal';
import { StatusChip } from '../ui/Primitives';

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

interface NavGroup {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  items: NavItem[];
}

const COMMAND_CENTRE_GROUPS: NavGroup[] = [
  {
    id: 'overview-grievances',
    label: 'Overview & Grievances',
    icon: LayoutDashboard,
    items: [
      { to: '/cmd/overview', label: 'Overview', icon: LayoutDashboard },
      { to: '/cmd/queue', label: 'Grievances', icon: Inbox },
    ],
  },
  {
    id: 'cases-evidence',
    label: 'Cases & Evidence',
    icon: FolderSearch,
    items: [{ to: '/cmd/cases', label: 'Cases & Evidence', icon: FolderSearch }],
  },
  {
    id: 'maps-intelligence',
    label: 'Maps & Intelligence',
    icon: MapPin,
    items: [{ to: '/cmd/duplicates', label: 'Map & duplicates', icon: MapPin }],
  },
  {
    id: 'departments-reports',
    label: 'Departments & Reports',
    icon: Database,
    items: [
      { to: '/cmd/assets', label: 'Departments & Assets', icon: Database },
      { to: '/cmd/reports', label: 'Reports', icon: ChartPie },
    ],
  },
  {
    id: 'ai-security',
    label: 'AI Security',
    icon: ShieldCheck,
    items: [{ to: '/cmd/security', label: 'AI Security Center', icon: ShieldCheck }],
  },
  {
    id: 'followups-connectivity',
    label: 'Follow-ups & Connectivity',
    icon: Wifi,
    items: [{ to: '/cmd/connectivity', label: 'Follow-ups & Connectivity', icon: Wifi }],
  },
  {
    id: 'settings-policy',
    label: 'Settings & Policy',
    icon: SlidersHorizontal,
    items: [{ to: '/cmd/policy', label: 'Settings & policy', icon: SlidersHorizontal }],
  },
];

const DEPARTMENT_NAV: NavItem[] = [
  { to: '/dept', label: 'Department Overview', icon: LayoutDashboard },
  { to: '/dept/work-orders', label: 'Grievance Management', icon: ClipboardCheck },
  { to: '/dept/geo', label: 'Geo Intelligence & Operations', icon: MapPin },
  { to: '/dept/analytics', label: 'Analytics, SLA & Reports', icon: ChartColumn },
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
      aria-label={translated}
      title={collapsed ? translated : undefined}
      className={({ isActive }) =>
        `group relative flex items-center h-9 px-2.5 rounded-[8px] text-[13px] font-semibold transition-colors duration-120 ${
          isActive
            ? 'bg-accent text-on-accent'
            : 'text-muted hover:bg-raised hover:text-ink'
        }`
      }
    >
      <span className="w-5 h-5 inline-flex items-center justify-center shrink-0">
        <Icon className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
      </span>
      {!collapsed ? <span className="ml-2 truncate">{translated}</span> : null}
    </NavLink>
  );
};

const SidebarGroupItem: React.FC<{
  group: NavGroup;
  collapsed: boolean;
  expanded: boolean;
  currentPath: string;
  onToggle: () => void;
  onNavigate?: () => void;
}> = ({ group, collapsed, expanded, currentPath, onToggle, onNavigate }) => {
  const navigate = useNavigate();
  const translatedLabel = useTr(group.label);
  const GroupIcon = group.icon;
  const hasActiveChild = group.items.some(
    (item) => currentPath === item.to || currentPath.startsWith(item.to + '/'),
  );

  if (collapsed) {
    return (
      <button
        type="button"
        onClick={() => {
          navigate(group.items[0].to);
          onNavigate?.();
        }}
        title={translatedLabel}
        aria-label={translatedLabel}
        className={`flex items-center justify-center h-9 w-full rounded-[8px] transition-colors duration-120 cursor-pointer ${
          hasActiveChild
            ? 'bg-accent text-on-accent'
            : 'text-muted hover:bg-raised hover:text-ink'
        }`}
      >
        <GroupIcon className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
      </button>
    );
  }

  return (
    <div className="flex flex-col gap-0.5">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={`nav-group-${group.id}`}
        onClick={onToggle}
        className={`flex items-center h-9 px-2.5 rounded-[8px] text-[13px] font-semibold transition-colors duration-120 cursor-pointer text-left ${
          hasActiveChild && !expanded
            ? 'bg-accent/12 text-ink border border-accent/35'
            : hasActiveChild
              ? 'text-ink bg-raised'
              : 'text-muted hover:bg-raised hover:text-ink'
        }`}
      >
        <span className="w-5 h-5 inline-flex items-center justify-center shrink-0">
          <GroupIcon className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
        </span>
        <span className="ml-2 flex-1 truncate">{translatedLabel}</span>
        {hasActiveChild ? (
          <span className="w-1.5 h-1.5 rounded-full bg-accent mr-1.5 shrink-0" aria-hidden="true" />
        ) : null}
        {expanded ? (
          <ChevronDown className="w-3.5 h-3.5 shrink-0 opacity-70" strokeWidth={1.75} aria-hidden="true" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 shrink-0 opacity-70" strokeWidth={1.75} aria-hidden="true" />
        )}
      </button>
      {expanded ? (
        <div
          id={`nav-group-${group.id}`}
          className="pl-3 ml-3 border-l border-line flex flex-col gap-0.5 py-0.5"
        >
          {group.items.map((item) => (
            <SidebarLinkItem
              key={item.to}
              item={item}
              collapsed={false}
              onNavigate={onNavigate}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
};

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

  const trBrand = useTr('Voice2Fix Command');
  const trSignOut = useTr('Sign out');
  const trSecurity = useTr('Account security');
  const trTheme = useTr('Theme');
  const trLargeMode = useTr('Large mode (16px)');
  const trLive = useTr('Live');
  const trConnecting = useTr('Reconnecting');
  const trOffline = useTr('Offline · Stale');

  const isDepartmentUser = user?.role === 'department';
  const navItems = useMemo(
    () => (isDepartmentUser ? DEPARTMENT_NAV : []),
    [isDepartmentUser],
  );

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
        {/* Desktop & Tablet Left Sidebar: 240px expanded / 64px collapsed (§5) */}
        <aside
          aria-label="Primary navigation"
          className={`hidden md:flex flex-col shrink-0 sticky top-14 h-[calc(100dvh-56px)] bg-surface hairline-r transition-[width] duration-200 ease-in-out ${
            collapsed ? 'w-[64px]' : 'w-[260px]'
          }`}
        >
          <nav className="flex-1 overflow-y-auto p-3 flex flex-col gap-1">
            {isDepartmentUser
              ? navItems.map((item) => (
                  <SidebarLinkItem key={item.to} item={item} collapsed={collapsed} />
                ))
              : COMMAND_CENTRE_GROUPS.map((group) => (
                  <SidebarGroupItem
                    key={group.id}
                    group={group}
                    collapsed={collapsed}
                    expanded={Boolean(openGroups[group.id])}
                    currentPath={location.pathname}
                    onToggle={() => toggleGroup(group.id)}
                  />
                ))}
          </nav>

          {user && !collapsed ? (
            <div className="p-3 hairline-t">
              <div className="rounded-[8px] p-2.5 text-[12px] bg-raised border border-line">
                <div className="font-semibold truncate text-ink">{user.name}</div>
                <div className="truncate mt-0.5 text-muted">{user.email}</div>
              </div>
            </div>
          ) : null}
        </aside>

        {/* Mobile Drawer Navigation (< 768px) */}
        {mobileMenuOpen ? (
          <div
            className="fixed inset-0 top-14 z-40 md:hidden bg-black/50"
            onClick={() => setMobileMenuOpen(false)}
          >
            <aside
              onClick={(e) => e.stopPropagation()}
              className="w-[260px] h-full bg-surface hairline-r p-3 flex flex-col justify-between overflow-y-auto"
            >
              <nav className="flex flex-col gap-1">
                {isDepartmentUser
                  ? navItems.map((item) => (
                      <SidebarLinkItem
                        key={item.to}
                        item={item}
                        collapsed={false}
                        onNavigate={() => setMobileMenuOpen(false)}
                      />
                    ))
                  : COMMAND_CENTRE_GROUPS.map((group) => (
                      <SidebarGroupItem
                        key={group.id}
                        group={group}
                        collapsed={false}
                        expanded={Boolean(openGroups[group.id])}
                        currentPath={location.pathname}
                        onToggle={() => toggleGroup(group.id)}
                        onNavigate={() => setMobileMenuOpen(false)}
                      />
                    ))}
              </nav>
              {user ? (
                <div className="pt-3 hairline-t">
                  <StatusChip
                    label={formatRoleLabel(user.role, user.department_id)}
                    tone="neutral"
                  />
                  <div className="text-[12px] mt-2 truncate text-muted">{user.email}</div>
                </div>
              ) : null}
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
