import React, { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import type { UserRole } from './api/types';
import { useAuthStore } from './store/auth';
import { AppShell } from './components/layout/AppShell';
import { SkeletonCard } from './components/ui/Primitives';
import { LoginPage } from './pages/auth/LoginPage';

const DepartmentPortalPage = lazy(() =>
  import('./pages/dept/DepartmentPortalPage').then((m) => ({ default: m.DepartmentPortalPage })),
);
const DepartmentAccountabilityPage = lazy(() =>
  import('./pages/dept/DepartmentAccountabilityPage').then((m) => ({
    default: m.DepartmentAccountabilityPage,
  })),
);

const InsightsPage = lazy(() => import('./pages/cmd/InsightsPage'));
const TaskCoordinationPage = lazy(() => import('./pages/TaskCoordinationPage'));
const FieldVerificationPage = lazy(() => import('./pages/FieldVerificationPage'));
const RecurringIssuesPage = lazy(() => import('./pages/RecurringIssuesPage'));
const CivicImpactDashboard = lazy(() => import('./pages/dept/CivicImpactDashboard'));
const ParentCasesPage = lazy(() => import('./pages/ParentCasesPage'));
const PendingRepliesPage = lazy(() => import('./pages/PendingRepliesPage'));
const OverviewPage = lazy(() =>
  import('./pages/cmd/OverviewPage').then((m) => ({ default: m.OverviewPage })),
);
const ReviewQueuePage = lazy(() =>
  import('./pages/cmd/ReviewQueuePage').then((m) => ({ default: m.ReviewQueuePage })),
);
const CaseDetailPage = lazy(() =>
  import('./pages/cmd/CaseDetailPage').then((m) => ({ default: m.CaseDetailPage })),
);
const DuplicateGroupsMapPage = lazy(() =>
  import('./pages/cmd/DuplicateGroupsMapPage').then((m) => ({ default: m.DuplicateGroupsMapPage })),
);
const DepartmentsAssetsPage = lazy(() =>
  import('./pages/cmd/DepartmentsAssetsPage').then((m) => ({ default: m.DepartmentsAssetsPage })),
);
const PolicyConfigPage = lazy(() =>
  import('./pages/cmd/PolicyConfigPage').then((m) => ({ default: m.PolicyConfigPage })),
);
const AiSecurityCenterPage = lazy(() =>
  import('./pages/cmd/AiSecurityCenterPage').then((m) => ({ default: m.AiSecurityCenterPage })),
);
const FollowupsConnectivityPage = lazy(() =>
  import('./pages/cmd/FollowupsConnectivityPage').then((m) => ({ default: m.FollowupsConnectivityPage })),
);
const AccountabilityPage = lazy(() =>
  import('./pages/cmd/AccountabilityPage').then((m) => ({ default: m.AccountabilityPage })),
);

const COMMAND_CENTRE_ROLES: UserRole[] = [
  'admin',
  'officer',
  'sensitive_cell',
  'supervisor',
];

const RouteFallback: React.FC = () => (
  <div className="grid grid-cols-1 gap-4">
    <SkeletonCard lines={3} />
    <SkeletonCard lines={4} />
  </div>
);

const ProtectedShell: React.FC<{ allowedRoles: UserRole[] }> = ({ allowedRoles }) => {
  const { isAuthenticated, user, token, refreshMe } = useAuthStore();

  useEffect(() => {
    if (token && isAuthenticated) {
      void refreshMe();
    }
  }, [token, isAuthenticated, refreshMe]);

  if (!isAuthenticated || !user || user.role === 'citizen') {
    return <Navigate to="/login" replace />;
  }

  if (!allowedRoles.includes(user.role)) {
    const fallback = user.role === 'department' ? '/dept' : '/cmd/overview';
    return <Navigate to={fallback} replace />;
  }

  return (
    <AppShell>
      <Suspense fallback={<RouteFallback />}>
        <Outlet />
      </Suspense>
    </AppShell>
  );
};

const RootRedirect: React.FC = () => {
  const { isAuthenticated, user } = useAuthStore();
  if (!isAuthenticated || !user || user.role === 'citizen') {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={user.role === 'department' ? '/dept' : '/cmd/overview'} replace />;
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/reset-password" element={<LoginPage />} />
        <Route path="/citizen" element={<Navigate to="/login" replace />} />
        <Route path="/citizen/*" element={<Navigate to="/login" replace />} />

        {/* Department Officer Portal Routes */}
        <Route element={<ProtectedShell allowedRoles={['department']} />}>
          <Route path="/dept" element={<DepartmentPortalPage view="workspace" />} />
          <Route path="/dept/work-orders" element={<DepartmentPortalPage view="work-orders" />} />
          <Route path="/dept/coordination" element={<TaskCoordinationPage />} />
          <Route path="/dept/verification" element={<FieldVerificationPage />} />
          <Route path="/dept/recurring" element={<RecurringIssuesPage />} />
          <Route path="/dept/replies" element={<PendingRepliesPage />} />
          <Route path="/dept/parent-cases" element={<ParentCasesPage />} />
          <Route path="/dept/civic-impact" element={<CivicImpactDashboard />} />
          <Route path="/dept/geo" element={<DepartmentPortalPage view="geo" />} />
          <Route path="/dept/analytics" element={<DepartmentPortalPage view="analytics" />} />
          <Route path="/dept/accountability" element={<DepartmentAccountabilityPage />} />
          <Route path="/dept/account" element={<DepartmentPortalPage view="account" />} />
        </Route>

        {/* Command Centre Routes */}
        <Route element={<ProtectedShell allowedRoles={COMMAND_CENTRE_ROLES} />}>
          <Route path="/cmd" element={<Navigate to="/cmd/overview" replace />} />
          <Route path="/cmd/overview" element={<OverviewPage />} />
          <Route path="/cmd/reports" element={<InsightsPage view="reports" />} />
          <Route path="/cmd/coordination" element={<TaskCoordinationPage />} />
          <Route path="/cmd/verification" element={<FieldVerificationPage />} />
          <Route path="/cmd/recurring" element={<RecurringIssuesPage />} />
          <Route path="/cmd/replies" element={<PendingRepliesPage />} />
          <Route path="/cmd/parent-cases" element={<ParentCasesPage />} />
          <Route path="/cmd/civic-impact" element={<CivicImpactDashboard />} />
          <Route path="/cmd/queue" element={<ReviewQueuePage />} />
          <Route path="/cmd/cases" element={<CaseDetailPage />} />
          <Route path="/cmd/cases/:ticketId/*" element={<CaseDetailPage />} />
          <Route path="/cmd/duplicates" element={<DuplicateGroupsMapPage />} />
          <Route path="/cmd/assets" element={<DepartmentsAssetsPage />} />
          <Route path="/cmd/accountability" element={<AccountabilityPage />} />
          <Route path="/cmd/security" element={<AiSecurityCenterPage />} />
          <Route path="/cmd/connectivity" element={<FollowupsConnectivityPage />} />
          <Route path="/cmd/policy" element={<PolicyConfigPage />} />
        </Route>

        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </BrowserRouter>
  );
};

export default App;
