import type { ComponentType } from 'react';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type RouteLoader = () => Promise<{ default: ComponentType<any> }>;

const loaders = {
  deptPortal: () =>
    import('../pages/dept/DepartmentPortalPage').then((m) => ({
      default: m.DepartmentPortalPage,
    })),
  deptAccountability: () =>
    import('../pages/dept/DepartmentAccountabilityPage').then((m) => ({
      default: m.DepartmentAccountabilityPage,
    })),
  insights: () => import('../pages/cmd/InsightsPage'),
  taskCoordination: () => import('../pages/TaskCoordinationPage'),
  fieldVerification: () => import('../pages/FieldVerificationPage'),
  recurringIssues: () => import('../pages/RecurringIssuesPage'),
  civicImpact: () => import('../pages/dept/CivicImpactDashboard'),
  parentCases: () => import('../pages/ParentCasesPage'),
  pendingReplies: () => import('../pages/PendingRepliesPage'),
  overview: () =>
    import('../pages/cmd/OverviewPage').then((m) => ({ default: m.OverviewPage })),
  reviewQueue: () =>
    import('../pages/cmd/ReviewQueuePage').then((m) => ({ default: m.ReviewQueuePage })),
  caseDetail: () =>
    import('../pages/cmd/CaseDetailPage').then((m) => ({ default: m.CaseDetailPage })),
  duplicatesMap: () =>
    import('../pages/cmd/DuplicateGroupsMapPage').then((m) => ({
      default: m.DuplicateGroupsMapPage,
    })),
  departmentsAssets: () =>
    import('../pages/cmd/DepartmentsAssetsPage').then((m) => ({
      default: m.DepartmentsAssetsPage,
    })),
  policyConfig: () =>
    import('../pages/cmd/PolicyConfigPage').then((m) => ({ default: m.PolicyConfigPage })),
  aiSecurity: () =>
    import('../pages/cmd/AiSecurityCenterPage').then((m) => ({ default: m.AiSecurityCenterPage })),
  followupsConnectivity: () =>
    import('../pages/cmd/FollowupsConnectivityPage').then((m) => ({
      default: m.FollowupsConnectivityPage,
    })),
  accountability: () =>
    import('../pages/cmd/AccountabilityPage').then((m) => ({ default: m.AccountabilityPage })),
} satisfies Record<string, RouteLoader>;

export type RouteModuleKey = keyof typeof loaders;
export const routeLoaders = loaders;

const PATH_TO_MODULE: Record<string, RouteModuleKey> = {
  '/dept': 'deptPortal',
  '/dept/work-orders': 'deptPortal',
  '/dept/geo': 'deptPortal',
  '/dept/analytics': 'deptPortal',
  '/dept/account': 'deptPortal',
  '/dept/coordination': 'taskCoordination',
  '/dept/verification': 'fieldVerification',
  '/dept/recurring': 'recurringIssues',
  '/dept/replies': 'pendingReplies',
  '/dept/parent-cases': 'parentCases',
  '/dept/civic-impact': 'civicImpact',
  '/dept/accountability': 'deptAccountability',
  '/cmd': 'overview',
  '/cmd/overview': 'overview',
  '/cmd/queue': 'reviewQueue',
  '/cmd/cases': 'caseDetail',
  '/cmd/duplicates': 'duplicatesMap',
  '/cmd/coordination': 'taskCoordination',
  '/cmd/parent-cases': 'parentCases',
  '/cmd/verification': 'fieldVerification',
  '/cmd/recurring': 'recurringIssues',
  '/cmd/replies': 'pendingReplies',
  '/cmd/civic-impact': 'civicImpact',
  '/cmd/assets': 'departmentsAssets',
  '/cmd/reports': 'insights',
  '/cmd/accountability': 'accountability',
  '/cmd/security': 'aiSecurity',
  '/cmd/connectivity': 'followupsConnectivity',
  '/cmd/policy': 'policyConfig',
};

const prefetched = new Set<RouteModuleKey>();

function resolveModuleKey(path: string): RouteModuleKey | null {
  const clean = path.split(/[?#]/, 1)[0].replace(/\/+$/, '') || '/';
  if (clean in PATH_TO_MODULE) return PATH_TO_MODULE[clean];
  if (clean.startsWith('/cmd/cases/')) return 'caseDetail';
  return null;
}

/** Prefetch a route chunk at most once so navigation renders without waiting on download. */
export function prefetchRoute(path: string): void {
  const key = resolveModuleKey(path);
  if (!key || prefetched.has(key)) return;
  prefetched.add(key);
  loaders[key]().catch(() => {
    // Allow retry later if a transient network error interrupted prefetch.
    prefetched.delete(key);
  });
}

function shouldSkipIdlePrefetch(): boolean {
  if (typeof navigator === 'undefined') return true;
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } })
    .connection;
  if (!conn) return false;
  return Boolean(conn.saveData || conn.effectiveType === '2g' || conn.effectiveType === 'slow-2g');
}

const DEPT_WARM_KEYS: RouteModuleKey[] = [
  'deptPortal',
  'taskCoordination',
  'fieldVerification',
  'recurringIssues',
  'pendingReplies',
  'parentCases',
  'civicImpact',
  'deptAccountability',
];

const CMD_WARM_KEYS: RouteModuleKey[] = [
  'overview',
  'reviewQueue',
  'caseDetail',
  'duplicatesMap',
  'taskCoordination',
  'parentCases',
  'fieldVerification',
  'recurringIssues',
  'pendingReplies',
  'civicImpact',
  'departmentsAssets',
  'insights',
  'accountability',
  'aiSecurity',
  'followupsConnectivity',
  'policyConfig',
];

/** Warm role routes sequentially during browser idle slices so switching feels instant. */
export function prefetchRoleRoutes(isDepartmentUser: boolean): () => void {
  if (typeof window === 'undefined' || shouldSkipIdlePrefetch()) {
    return () => {};
  }
  const queue = (isDepartmentUser ? DEPT_WARM_KEYS : CMD_WARM_KEYS).slice();
  let cancelled = false;
  let timerId: number | null = null;
  let idleId: number | null = null;

  const scheduleNext = () => {
    if (cancelled) return;
    while (queue.length > 0 && prefetched.has(queue[0])) queue.shift();
    const next = queue.shift();
    if (!next) return;
    const run = () => {
      if (cancelled) return;
      if (!prefetched.has(next)) {
        prefetched.add(next);
        loaders[next]()
          .catch(() => prefetched.delete(next))
          .finally(() => {
            timerId = window.setTimeout(scheduleNext, 120);
          });
      } else {
        timerId = window.setTimeout(scheduleNext, 60);
      }
    };
    const ric = (window as Window & {
      requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number;
      cancelIdleCallback?: (id: number) => void;
    }).requestIdleCallback;
    if (typeof ric === 'function') {
      idleId = ric(run, { timeout: 1500 });
    } else {
      timerId = window.setTimeout(run, 180);
    }
  };

  timerId = window.setTimeout(scheduleNext, 900);

  return () => {
    cancelled = true;
    if (timerId !== null) window.clearTimeout(timerId);
    const cic = (window as Window & { cancelIdleCallback?: (id: number) => void })
      .cancelIdleCallback;
    if (idleId !== null && typeof cic === 'function') cic(idleId);
  };
}
