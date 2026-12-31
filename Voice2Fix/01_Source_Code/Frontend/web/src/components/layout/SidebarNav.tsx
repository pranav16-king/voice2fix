import React, { memo, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Camera,
  ChartColumn,
  ChartPie,
  ClipboardCheck,
  Clock,
  Database,
  FolderSearch,
  Gauge,
  GitMerge,
  Inbox,
  LayoutDashboard,
  MapPin,
  Network,
  Repeat,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
  Wifi,
} from 'lucide-react';
import { useTr } from '../../i18n/TranslatorProvider';
import { prefetchRoute } from '../../routes/routeModules';

export interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

export const COMMAND_CENTRE_NAV: NavItem[] = [
  { to: '/cmd/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/cmd/queue', label: 'Grievances', icon: Inbox },
  { to: '/cmd/cases', label: 'Cases & Evidence', icon: FolderSearch },
  { to: '/cmd/duplicates', label: 'Map & duplicates', icon: MapPin },
  { to: '/cmd/coordination', label: 'Department Coordination', icon: Network },
  { to: '/cmd/parent-cases', label: 'Parent Cases', icon: GitMerge },
  { to: '/cmd/verification', label: 'Field Verification', icon: Camera },
  { to: '/cmd/recurring', label: 'Recurring Issues', icon: Repeat },
  { to: '/cmd/replies', label: 'Pending Replies', icon: Clock },
  { to: '/cmd/civic-impact', label: 'Civic Impact', icon: Gauge },
  { to: '/cmd/assets', label: 'Departments & Assets', icon: Database },
  { to: '/cmd/reports', label: 'Reports', icon: ChartPie },
  { to: '/cmd/accountability', label: 'Impact & Accountability', icon: Scale },
  { to: '/cmd/security', label: 'AI Security Center', icon: ShieldCheck },
  { to: '/cmd/connectivity', label: 'Follow-ups & Connectivity', icon: Wifi },
  { to: '/cmd/policy', label: 'Settings & policy', icon: SlidersHorizontal },
];

export const DEPARTMENT_NAV: NavItem[] = [
  { to: '/dept', label: 'Department Overview', icon: LayoutDashboard },
  { to: '/dept/work-orders', label: 'Grievance Management', icon: ClipboardCheck },
  { to: '/dept/geo', label: 'Geo Intelligence & Operations', icon: MapPin },
  { to: '/dept/analytics', label: 'Analytics, SLA & Reports', icon: ChartColumn },
  { to: '/dept/coordination', label: 'Department Coordination', icon: Network },
  { to: '/dept/verification', label: 'Field Verification', icon: Camera },
  { to: '/dept/recurring', label: 'Recurring Issues', icon: Repeat },
  { to: '/dept/replies', label: 'Pending Replies', icon: Clock },
  { to: '/dept/civic-impact', label: 'Civic Impact', icon: Gauge },
  { to: '/dept/parent-cases', label: 'Parent Cases', icon: GitMerge },
  { to: '/dept/accountability', label: 'Impact & Accountability', icon: Scale },
];

export function formatRoleLabel(role: string, departmentId?: string | null): string {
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

function getInitials(name?: string | null, email?: string | null): string {
  const source = (name || email || 'U').trim();
  const parts = source.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

const TooltipLabel: React.FC<{ text: string }> = ({ text }) => {
  const translated = useTr(text);
  return <>{translated}</>;
};

const SidebarFlatLink: React.FC<{
  item: NavItem;
  collapsed: boolean;
  onNavigate?: () => void;
  onHoverCollapsed?: (item: NavItem, el: HTMLElement | null) => void;
  onLeaveCollapsed?: () => void;
}> = memo(({ item, collapsed, onNavigate, onHoverCollapsed, onLeaveCollapsed }) => {
  const translated = useTr(item.label);
  const Icon = item.icon;

  return (
    <NavLink
      to={item.to}
      end={item.to === '/dept'}
      onClick={onNavigate}
      onPointerDown={() => prefetchRoute(item.to)}
      onMouseEnter={(e) => {
        prefetchRoute(item.to);
        if (collapsed) onHoverCollapsed?.(item, e.currentTarget);
      }}
      onMouseLeave={() => {
        if (collapsed) onLeaveCollapsed?.();
      }}
      onFocus={(e) => {
        prefetchRoute(item.to);
        if (collapsed) onHoverCollapsed?.(item, e.currentTarget);
      }}
      onBlur={() => {
        if (collapsed) onLeaveCollapsed?.();
      }}
      aria-label={translated}
      title={translated}
      className={({ isActive }) =>
        `sidebar-flat-link relative flex items-center rounded-[10px] text-[13px] transition-colors duration-150 ${
          collapsed ? 'justify-center h-10 w-10 mx-auto' : 'min-h-[40px] px-2.5 py-1.5 gap-2.5'
        } ${
          isActive
            ? 'bg-accent text-on-accent font-semibold'
            : 'text-muted hover:bg-raised hover:text-ink font-medium'
        }`
      }
    >
      {({ isActive }) => (
        <>
          <span
            className={`w-7 h-7 rounded-[7px] inline-flex items-center justify-center shrink-0 transition-colors duration-150 ${
              isActive
                ? 'bg-black/10 text-on-accent'
                : 'bg-raised border border-line/70 text-ink/80'
            }`}
          >
            <Icon className="w-[15px] h-[15px]" strokeWidth={1.85} aria-hidden="true" />
          </span>
          {!collapsed ? <span className="flex-1 truncate leading-snug">{translated}</span> : null}
        </>
      )}
    </NavLink>
  );
});

interface SidebarNavProps {
  isDepartmentUser: boolean;
  collapsed: boolean;
  currentPath: string;
  onNavigate?: () => void;
  user?: {
    name?: string | null;
    email?: string | null;
    role: string;
    department_id?: string | null;
  } | null;
}

export const SidebarNav: React.FC<SidebarNavProps> = memo(({
  isDepartmentUser,
  collapsed,
  currentPath,
  onNavigate,
  user,
}) => {
  const trNav = useTr('Navigation');
  const navRef = useRef<HTMLElement | null>(null);
  const [tooltip, setTooltip] = useState<{ item: NavItem; anchor: HTMLElement } | null>(null);
  const [tooltipPos, setTooltipPos] = useState<{ top: number; left: number }>({
    top: 72,
    left: 76,
  });

  const items = isDepartmentUser ? DEPARTMENT_NAV : COMMAND_CENTRE_NAV;
  const initials = getInitials(user?.name, user?.email);

  const clearTooltip = useCallback(() => setTooltip(null), []);
  const handleHoverCollapsed = useCallback((it: NavItem, el: HTMLElement | null) => {
    if (el) setTooltip({ item: it, anchor: el });
  }, []);

  useLayoutEffect(() => {
    if (!tooltip) return;
    const rect = tooltip.anchor.getBoundingClientRect();
    const maxTop = Math.max(64, window.innerHeight - 56);
    setTooltipPos({
      top: Math.min(Math.max(64, rect.top + 4), maxTop),
      left: rect.right + 12,
    });
  }, [tooltip]);

  useEffect(() => {
    clearTooltip();
  }, [collapsed, currentPath, clearTooltip]);

  useEffect(() => {
    if (!tooltip) return;
    const navEl = navRef.current;
    const onScroll = () => clearTooltip();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') clearTooltip();
    };
    window.addEventListener('keydown', onKeyDown);
    navEl?.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      navEl?.removeEventListener('scroll', onScroll);
    };
  }, [tooltip, clearTooltip]);

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {!collapsed ? (
        <div className="px-3.5 h-10 flex items-center hairline-b shrink-0">
          <span className="text-[11px] font-semibold tracking-[0.06em] uppercase text-muted truncate">
            {trNav}
          </span>
        </div>
      ) : (
        <div className="px-2 h-3 shrink-0" aria-hidden="true" />
      )}

      <nav
        ref={navRef}
        className={`sidebar-scroll flex-1 overflow-y-auto overflow-x-hidden flex flex-col ${
          collapsed ? 'px-2 py-2 gap-1.5' : 'px-2.5 py-2.5 gap-1'
        }`}
      >
        {items.map((item) => (
          <SidebarFlatLink
            key={item.to}
            item={item}
            collapsed={collapsed}
            onNavigate={onNavigate}
            onHoverCollapsed={handleHoverCollapsed}
            onLeaveCollapsed={clearTooltip}
          />
        ))}
      </nav>

      {collapsed && tooltip ? (
        <div
          role="tooltip"
          style={{ top: tooltipPos.top, left: tooltipPos.left }}
          className="sidebar-flyout fixed z-50 px-3 py-1.5 rounded-[8px] bg-surface border border-line text-[12.5px] font-semibold text-ink pointer-events-none whitespace-nowrap"
        >
          <TooltipLabel text={tooltip.item.label} />
        </div>
      ) : null}

      {user ? (
        <div className={`hairline-t shrink-0 ${collapsed ? 'p-2.5 flex justify-center' : 'p-3'}`}>
          {collapsed ? (
            <div
              title={`${user.name || user.email || 'User'}${user.email ? ` · ${user.email}` : ''}`}
              className="w-9 h-9 rounded-full bg-accent-bg border border-line flex items-center justify-center text-[12px] font-semibold text-ink select-none"
            >
              {initials}
            </div>
          ) : (
            <div className="rounded-[10px] p-2.5 bg-raised/80 border border-line flex items-center gap-2.5">
              <div
                aria-hidden="true"
                className="w-8 h-8 rounded-full bg-accent-bg border border-line flex items-center justify-center text-[12px] font-semibold text-ink shrink-0"
              >
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-[12.5px] font-semibold truncate text-ink leading-tight">
                  {user.name}
                </div>
                <div className="text-[11.5px] truncate mt-0.5 text-muted leading-tight">
                  {user.email}
                </div>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
});
