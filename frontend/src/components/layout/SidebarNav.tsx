import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Camera,
  Gauge,
  GitMerge,
  Scale,
  ChartColumn,
  ChartPie,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  ClipboardCheck,
  Clock,
  Database,
  FolderSearch,
  Inbox,
  LayoutDashboard,
  MapPin,
  Network,
  Repeat,
  ShieldCheck,
  SlidersHorizontal,
  Wifi,
} from 'lucide-react';
import { useTr } from '../../i18n/TranslatorProvider';

export interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

export interface NavGroup {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  items: NavItem[];
}

export const COMMAND_CENTRE_GROUPS: NavGroup[] = [
  {
    id: 'overview-grievances',
    label: 'Overview & Grievances',
    icon: LayoutDashboard,
    items: [
      { to: '/cmd/overview', label: 'Overview', icon: LayoutDashboard },
      { to: '/cmd/queue', label: 'Grievances', icon: Inbox },
      { to: '/cmd/coordination', label: 'Department Coordination', icon: Network },
      { to: '/cmd/parent-cases', label: 'Parent Cases', icon: GitMerge },
      { to: '/cmd/civic-impact', label: 'Civic Impact', icon: Gauge },
    ],
  },
  {
    id: 'cases-evidence',
    label: 'Cases & Evidence',
    icon: FolderSearch,
    items: [
      { to: '/cmd/cases', label: 'Cases & Evidence', icon: FolderSearch },
      { to: '/cmd/verification', label: 'Field Verification', icon: Camera },
      { to: '/cmd/recurring', label: 'Recurring Issues', icon: Repeat },
      { to: '/cmd/replies', label: 'Pending Replies', icon: Clock },
    ],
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
      { to: '/cmd/accountability', label: 'Impact & Accountability', icon: Scale },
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

function isRouteActive(currentPath: string, to: string): boolean {
  if (to === '/dept') return currentPath === '/dept';
  return currentPath === to || currentPath.startsWith(`${to}/`);
}

interface FlyoutPosition {
  top: number;
  left: number;
}

const FlyoutLabel: React.FC<{ text: string }> = ({ text }) => {
  const translated = useTr(text);
  return <>{translated}</>;
};

const SidebarFlatLink: React.FC<{
  item: NavItem;
  collapsed: boolean;
  onNavigate?: () => void;
  onHoverCollapsed?: (item: NavItem, el: HTMLElement | null) => void;
  onLeaveCollapsed?: () => void;
}> = ({ item, collapsed, onNavigate, onHoverCollapsed, onLeaveCollapsed }) => {
  const translated = useTr(item.label);
  const Icon = item.icon;

  return (
    <NavLink
      to={item.to}
      end={item.to === '/dept'}
      onClick={onNavigate}
      onMouseEnter={(e) => {
        if (collapsed) onHoverCollapsed?.(item, e.currentTarget);
      }}
      onMouseLeave={() => {
        if (collapsed) onLeaveCollapsed?.();
      }}
      onFocus={(e) => {
        if (collapsed) onHoverCollapsed?.(item, e.currentTarget);
      }}
      onBlur={() => {
        if (collapsed) onLeaveCollapsed?.();
      }}
      aria-label={translated}
      title={collapsed ? translated : translated}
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
};

const SidebarTreeLink: React.FC<{
  item: NavItem;
  visible: boolean;
  onNavigate?: () => void;
}> = ({ item, visible, onNavigate }) => {
  const translated = useTr(item.label);
  const Icon = item.icon;

  return (
    <NavLink
      to={item.to}
      end={item.to === '/dept'}
      onClick={onNavigate}
      tabIndex={visible ? 0 : -1}
      aria-label={translated}
      title={translated}
      className={({ isActive }) =>
        `sidebar-tree-link relative flex items-center gap-2 min-h-[34px] px-2.5 py-1.5 rounded-[8px] text-[12.5px] transition-colors duration-150 ${
          isActive
            ? 'bg-accent text-on-accent font-semibold is-active'
            : 'text-muted hover:bg-raised hover:text-ink font-medium'
        }`
      }
    >
      {({ isActive }) => (
        <>
          <span className="w-4 h-4 inline-flex items-center justify-center shrink-0">
            <Icon
              className={`w-[14px] h-[14px] ${isActive ? 'opacity-100' : 'opacity-80'}`}
              strokeWidth={1.85}
              aria-hidden="true"
            />
          </span>
          <span className="flex-1 truncate leading-snug">{translated}</span>
        </>
      )}
    </NavLink>
  );
};

const SidebarGroupSection: React.FC<{
  group: NavGroup;
  collapsed: boolean;
  expanded: boolean;
  currentPath: string;
  flyoutActive: boolean;
  onToggle: () => void;
  onNavigate?: () => void;
  onOpenFlyout: (group: NavGroup, el: HTMLElement) => void;
  onScheduleCloseFlyout: () => void;
}> = ({
  group,
  collapsed,
  expanded,
  currentPath,
  flyoutActive,
  onToggle,
  onNavigate,
  onOpenFlyout,
  onScheduleCloseFlyout,
}) => {
  const translatedLabel = useTr(group.label);
  const GroupIcon = group.icon;
  const hasActiveChild = group.items.some((item) => isRouteActive(currentPath, item.to));
  const hasMultiple = group.items.length > 1;

  if (collapsed) {
    return (
      <button
        type="button"
        aria-label={translatedLabel}
        aria-haspopup="menu"
        aria-expanded={flyoutActive}
        title={translatedLabel}
        onClick={(e) => onOpenFlyout(group, e.currentTarget)}
        onMouseEnter={(e) => onOpenFlyout(group, e.currentTarget)}
        onMouseLeave={onScheduleCloseFlyout}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            onOpenFlyout(group, e.currentTarget);
          }
        }}
        className={`relative flex items-center justify-center h-10 w-10 mx-auto rounded-[10px] transition-colors duration-150 cursor-pointer ${
          hasActiveChild
            ? 'bg-accent text-on-accent'
            : flyoutActive
              ? 'bg-raised text-ink border border-line'
              : 'text-muted hover:bg-raised hover:text-ink'
        }`}
      >
        <GroupIcon className="w-[17px] h-[17px]" strokeWidth={1.85} aria-hidden="true" />
        {hasMultiple ? (
          <span
            aria-hidden="true"
            className={`absolute top-1.5 right-1.5 w-1.5 h-1.5 rounded-full ${
              hasActiveChild ? 'bg-on-accent/80' : 'bg-muted/70'
            }`}
          />
        ) : null}
      </button>
    );
  }

  return (
    <div className="flex flex-col">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={`nav-group-${group.id}`}
        onClick={onToggle}
        className={`sidebar-group-btn relative flex items-center gap-2.5 min-h-[40px] px-2.5 py-1.5 rounded-[10px] text-[13px] transition-colors duration-150 cursor-pointer text-left ${
          hasActiveChild && !expanded
            ? 'bg-accent-bg text-ink font-semibold border border-accent/35'
            : hasActiveChild
              ? 'bg-raised/80 text-ink font-semibold border border-transparent'
              : expanded
                ? 'bg-raised/55 text-ink font-semibold border border-transparent'
                : 'text-muted hover:bg-raised hover:text-ink font-medium border border-transparent'
        }`}
      >
        {hasActiveChild ? (
          <span
            aria-hidden="true"
            className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-accent"
          />
        ) : null}
        <span
          className={`w-7 h-7 rounded-[7px] inline-flex items-center justify-center shrink-0 border transition-colors duration-150 ${
            hasActiveChild
              ? 'bg-accent text-on-accent border-transparent'
              : expanded
                ? 'bg-surface border-line text-ink'
                : 'bg-raised border-line/70 text-ink/80'
          }`}
        >
          <GroupIcon className="w-[15px] h-[15px]" strokeWidth={1.85} aria-hidden="true" />
        </span>
        <span className="flex-1 truncate leading-snug">{translatedLabel}</span>
        {hasMultiple ? (
          <span
            className={`text-[11px] font-semibold tabular-nums px-1.5 h-[18px] inline-flex items-center justify-center rounded-full shrink-0 border ${
              hasActiveChild
                ? 'bg-surface/90 border-accent/30 text-ink'
                : 'bg-raised border-line text-muted'
            }`}
          >
            {group.items.length}
          </span>
        ) : null}
        <ChevronRight
          className={`w-3.5 h-3.5 shrink-0 opacity-70 transition-transform duration-180 ${
            expanded ? 'rotate-90 opacity-100 text-ink' : ''
          }`}
          strokeWidth={1.9}
          aria-hidden="true"
        />
      </button>

      <div
        id={`nav-group-${group.id}`}
        data-open={expanded ? 'true' : 'false'}
        aria-hidden={!expanded}
        className={`sidebar-accordion ${expanded ? '' : 'pointer-events-none invisible'}`}
      >
        <div className="overflow-hidden min-h-0">
          <div className="sidebar-tree ml-[22px] pl-3 border-l border-line flex flex-col gap-0.5 py-1.5">
            {group.items.map((item) => (
              <SidebarTreeLink
                key={item.to}
                item={item}
                visible={expanded}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

interface SidebarNavProps {
  isDepartmentUser: boolean;
  collapsed: boolean;
  currentPath: string;
  openGroups: Record<string, boolean>;
  onToggleGroup: (id: string) => void;
  onSetAllGroups: (expanded: boolean) => void;
  onNavigate?: () => void;
  user?: { name?: string | null; email?: string | null; role: string; department_id?: string | null } | null;
}

export const SidebarNav: React.FC<SidebarNavProps> = ({
  isDepartmentUser,
  collapsed,
  currentPath,
  openGroups,
  onToggleGroup,
  onSetAllGroups,
  onNavigate,
  user,
}) => {
  const trNav = useTr('Navigation');
  const trExpandAll = useTr('Expand all categories');
  const trCollapseAll = useTr('Collapse all categories');

  const navRef = useRef<HTMLElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);
  const [flyoutGroup, setFlyoutGroup] = useState<{
    group: NavGroup;
    anchor: HTMLElement;
  } | null>(null);
  const [flatTooltip, setFlatTooltip] = useState<{
    item: NavItem;
    anchor: HTMLElement;
  } | null>(null);
  const [flyoutPos, setFlyoutPos] = useState<FlyoutPosition>({ top: 72, left: 76 });
  const flyoutRef = useRef<HTMLDivElement | null>(null);

  const allExpanded = COMMAND_CENTRE_GROUPS.every((g) => Boolean(openGroups[g.id]));
  const initials = getInitials(user?.name, user?.email);

  const cancelCloseTimer = useCallback(() => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }, []);

  const closeOverlays = useCallback(() => {
    cancelCloseTimer();
    setFlyoutGroup(null);
    setFlatTooltip(null);
  }, [cancelCloseTimer]);

  const scheduleCloseFlyout = useCallback(() => {
    cancelCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setFlyoutGroup(null);
    }, 130);
  }, [cancelCloseTimer]);

  const openFlyout = useCallback(
    (group: NavGroup, anchor: HTMLElement) => {
      cancelCloseTimer();
      setFlatTooltip(null);
      setFlyoutGroup({ group, anchor });
    },
    [cancelCloseTimer],
  );

  useLayoutEffect(() => {
    const activeAnchor = flyoutGroup?.anchor ?? flatTooltip?.anchor;
    if (!activeAnchor) return;
    const rect = activeAnchor.getBoundingClientRect();
    const estHeight = flyoutGroup ? 54 + flyoutGroup.group.items.length * 40 : 40;
    const maxTop = Math.max(64, window.innerHeight - estHeight - 16);
    setFlyoutPos({
      top: Math.min(Math.max(64, rect.top - 4), maxTop),
      left: rect.right + 12,
    });
  }, [flyoutGroup, flatTooltip]);

  useEffect(() => {
    closeOverlays();
  }, [collapsed, currentPath, closeOverlays]);

  useEffect(() => {
    if (!flyoutGroup) return;
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        flyoutRef.current?.contains(target) ||
        flyoutGroup.anchor.contains(target)
      ) {
        return;
      }
      closeOverlays();
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeOverlays();
    };
    const navEl = navRef.current;
    const onScroll = () => closeOverlays();
    window.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    navEl?.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
      navEl?.removeEventListener('scroll', onScroll);
    };
  }, [flyoutGroup, closeOverlays]);

  useEffect(() => () => cancelCloseTimer(), [cancelCloseTimer]);

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {/* Compact section header with one-click Expand/Collapse all for Command Centre */}
      {!collapsed ? (
        <div className="px-3.5 h-10 flex items-center justify-between gap-2 hairline-b shrink-0">
          <span className="text-[11px] font-semibold tracking-[0.06em] uppercase text-muted truncate">
            {trNav}
          </span>
          {!isDepartmentUser ? (
            <button
              type="button"
              onClick={() => onSetAllGroups(!allExpanded)}
              aria-label={allExpanded ? trCollapseAll : trExpandAll}
              title={allExpanded ? trCollapseAll : trExpandAll}
              className="w-7 h-7 rounded-[7px] inline-flex items-center justify-center text-muted hover:bg-raised hover:text-ink border border-transparent hover:border-line transition-colors duration-150 cursor-pointer shrink-0"
            >
              {allExpanded ? (
                <ChevronsDownUp className="w-3.5 h-3.5" strokeWidth={1.9} aria-hidden="true" />
              ) : (
                <ChevronsUpDown className="w-3.5 h-3.5" strokeWidth={1.9} aria-hidden="true" />
              )}
            </button>
          ) : null}
        </div>
      ) : (
        <div className="px-2 h-3 shrink-0" aria-hidden="true" />
      )}

      {/* Scrollable Navigation List */}
      <nav
        ref={navRef}
        className={`sidebar-scroll flex-1 overflow-y-auto overflow-x-hidden flex flex-col ${
          collapsed ? 'px-2 py-2 gap-1.5' : 'px-2.5 py-2.5 gap-1'
        }`}
      >
        {isDepartmentUser
          ? DEPARTMENT_NAV.map((item) => (
              <SidebarFlatLink
                key={item.to}
                item={item}
                collapsed={collapsed}
                onNavigate={onNavigate}
                onHoverCollapsed={(it, el) => {
                  if (el) {
                    setFlyoutGroup(null);
                    setFlatTooltip({ item: it, anchor: el });
                  }
                }}
                onLeaveCollapsed={() => setFlatTooltip(null)}
              />
            ))
          : COMMAND_CENTRE_GROUPS.map((group) => (
              <SidebarGroupSection
                key={group.id}
                group={group}
                collapsed={collapsed}
                expanded={Boolean(openGroups[group.id])}
                currentPath={currentPath}
                flyoutActive={flyoutGroup?.group.id === group.id}
                onToggle={() => onToggleGroup(group.id)}
                onNavigate={onNavigate}
                onOpenFlyout={openFlyout}
                onScheduleCloseFlyout={scheduleCloseFlyout}
              />
            ))}
      </nav>

      {/* Fixed-position Flyout Menu for Collapsed Command Centre Rail */}
      {collapsed && flyoutGroup ? (
        <div
          ref={flyoutRef}
          role="menu"
          aria-label={flyoutGroup.group.label}
          style={{ top: flyoutPos.top, left: flyoutPos.left }}
          onMouseEnter={cancelCloseTimer}
          onMouseLeave={scheduleCloseFlyout}
          className="sidebar-flyout fixed z-50 min-w-[228px] max-w-[280px] rounded-[12px] bg-surface border border-line p-2"
        >
          <div className="px-2.5 py-1.5 mb-1 flex items-center justify-between gap-2 hairline-b">
            <span className="text-[12px] font-semibold text-ink">
              <FlyoutLabel text={flyoutGroup.group.label} />
            </span>
            {flyoutGroup.group.items.length > 1 ? (
              <span className="text-[11px] font-semibold tabular-nums text-muted">
                {flyoutGroup.group.items.length}
              </span>
            ) : null}
          </div>
          <div className="flex flex-col gap-0.5">
            {flyoutGroup.group.items.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/dept'}
                  role="menuitem"
                  onClick={() => {
                    closeOverlays();
                    onNavigate?.();
                  }}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 min-h-[36px] px-2.5 py-1.5 rounded-[8px] text-[13px] transition-colors duration-150 ${
                      isActive
                        ? 'bg-accent text-on-accent font-semibold'
                        : 'text-ink/85 hover:bg-raised hover:text-ink font-medium'
                    }`
                  }
                >
                  <Icon className="w-4 h-4 shrink-0" strokeWidth={1.85} aria-hidden="true" />
                  <span className="leading-snug">
                    <FlyoutLabel text={item.label} />
                  </span>
                </NavLink>
              );
            })}
          </div>
        </div>
      ) : null}

      {/* Fixed-position Label Tooltip for Collapsed Department Links */}
      {collapsed && flatTooltip ? (
        <div
          role="tooltip"
          style={{ top: flyoutPos.top + 4, left: flyoutPos.left }}
          className="sidebar-flyout fixed z-50 px-3 py-1.5 rounded-[8px] bg-surface border border-line text-[12.5px] font-semibold text-ink pointer-events-none whitespace-nowrap"
        >
          <FlyoutLabel text={flatTooltip.item.label} />
        </div>
      ) : null}

      {/* Modern User Footer Card */}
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
};
