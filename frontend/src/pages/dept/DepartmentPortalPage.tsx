import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Building2,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Eye,
  KeyRound,
  Mail,
  MapPin,
  Play,
  RefreshCw,
  Search,
  Upload,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  fetchDepartments,
  fetchDepartmentWorkOrders,
  resolveWorkOrderWithPhoto,
  updateDepartmentEmail,
  updateWorkOrderStatus,
} from '../../api/department';
import {
  fetchDepartmentContext,
  fetchDepartmentDashboard,
  fetchDepartmentGeo,
  fetchDepartmentGrievanceDetail,
} from '../../api/departmentPortal';
import { getApiErrorMessage } from '../../api/client';
import type { WorkOrder } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import {
  Button,
  Card,
  Input,
  Modal,
  SkeletonCard,
  StatusChip,
  Textarea,
  UnverifiedAiBadge,
} from '../../components/ui/Primitives';
import { formatIstTimestamp, formatSlaCountdown } from '../../utils/formatters';
import { AccountSecurityModal } from '../auth/AccountSecurityModal';
import { HumanFollowupSection } from './HumanFollowupSection';
import { DepartmentOverviewSection } from './DepartmentOverviewSection';
import { HumanInterventionAlert } from '../../components/escalation/Escalation';
import { MyTasks } from '../../components/tasks/MyTasks';
import { DepartmentGeoSection } from './DepartmentGeoSection';
import { DepartmentAnalyticsSection } from './DepartmentAnalyticsSection';
import { DepartmentCaseSidePanel } from './DepartmentCaseSidePanel';

export interface DepartmentPortalPageProps {
  view?: 'workspace' | 'work-orders' | 'geo' | 'analytics' | 'account';
}

type QueueFilter = 'ALL' | 'PENDING_ACCEPT' | 'IN_PROGRESS' | 'AT_RISK' | 'DISPUTED' | 'RESOLVED';

function isPendingAccept(wo: WorkOrder): boolean {
  const s = wo.status.toUpperCase();
  return s === 'OPEN' || s === 'PENDING' || s === 'ASSIGNED' || s === 'IN_REVIEW' || s === 'CREATED' || s === 'RECEIVED';
}

const DONE_STATUSES = new Set([
  'RESOLVED',
  'RESOLVED_PENDING_CITIZEN',
  'COMPLETED',
  'CLOSED',
  'CLOSED_AUTO',
]);

function isResolvedStatus(wo: WorkOrder): boolean {
  const s = (wo.status || '').toUpperCase();
  const ts = (wo.ticket_status || '').toUpperCase();
  return DONE_STATUSES.has(s) || DONE_STATUSES.has(ts);
}

function getWorkOrderSla(
  wo: WorkOrder,
  nowMs: number,
): {
  text: string;
  tone: 'danger' | 'warning' | 'info' | 'neutral' | 'success';
  isOverdue: boolean;
  atRisk: boolean;
} {
  if (isResolvedStatus(wo)) {
    return { text: 'Completed', tone: 'success', isOverdue: false, atRisk: false };
  }
  return formatSlaCountdown(wo.sla_deadline, nowMs);
}

const WorkOrderSummaryText: React.FC<{ wo: WorkOrder }> = ({ wo }) => {
  const translatedSummary = useTr(wo.summary_en);
  const translatedCat = useTr(wo.category);
  const translatedSubcat = useTr(wo.subcategory);

  return (
    <div className="flex flex-col gap-1 min-w-0">
      <div className="text-[12px] font-semibold text-muted">
        {translatedCat}
        {translatedSubcat ? ` · ${translatedSubcat}` : ''}
      </div>
      <p className="text-[13px] leading-5 line-clamp-2 text-ink">
        {translatedSummary}
      </p>
      {wo.ai_summary_unverified !== false ? <UnverifiedAiBadge className="self-start" /> : null}
    </div>
  );
};

export const DepartmentPortalPage: React.FC<DepartmentPortalPageProps> = ({
  view = 'workspace',
}) => {
  const queryClient = useQueryClient();
  const { user, forgotPassword, updateDepartmentEmailLocal } = useAuthStore();
  const { lang, translateTexts } = useTranslator();

  const [nowMs, setNowMs] = useState(() => Date.now());
  const [filter, setFilter] = useState<QueueFilter>('ALL');
  const [categoryFilter, setCategoryFilter] = useState<string>('ALL');
  const [search, setSearch] = useState('');
  const [dashboardDays, setDashboardDays] = useState<number>(7);
  const [geoDays, setGeoDays] = useState<number>(30);
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [inspectOrder, setInspectOrder] = useState<WorkOrder | null>(null);
  const [resolveOrder, setResolveOrder] = useState<WorkOrder | null>(null);
  const [afterPhotoFile, setAfterPhotoFile] = useState<File | null>(null);
  const [afterPhotoPreview, setAfterPhotoPreview] = useState<string | null>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [deptEmailInput, setDeptEmailInput] = useState(user?.email ?? '');
  const [securityModalOpen, setSecurityModalOpen] = useState(false);

  const trTitle = useTr(
    view === 'account'
      ? 'Department Account & Email'
      : view === 'work-orders'
        ? 'Grievance Management'
        : view === 'geo'
          ? 'Geo Intelligence & Operations'
          : view === 'analytics'
            ? 'Analytics, SLA & Reports'
            : 'Department Overview',
  );
  const trSearchPlaceholder = useTr('Search ticket, summary, location');
  const trResolveTitle = useTr('Upload After-Photo & Resolve');
  const trResolveNotes = useTr('Resolution notes');
  const trResolvePh = useTr('Describe the field work completed, materials used, or verification status');
  const trDeptEmailLabel = useTr('Department contact email');

  // Tick SLA countdown every 1 second for live reverse countdowns without reload
  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const departmentsQuery = useQuery({
    queryKey: ['directory', 'departments'],
    queryFn: fetchDepartments,
    staleTime: 60_000,
    retry: 1,
  });

  const currentDepartment = useMemo(() => {
    const list = departmentsQuery.data ?? [];
    if (user?.department_id) {
      const byId = list.find((d) => d.department_id === user.department_id);
      if (byId) return byId;
    }
    if (user?.email) {
      const byEmail = list.find(
        (d) => d.contact_email.toLowerCase() === user.email.toLowerCase(),
      );
      if (byEmail) return byEmail;
    }
    return null;
  }, [departmentsQuery.data, user?.department_id, user?.email]);

  const effectiveDeptId = user?.department_id ?? currentDepartment?.department_id ?? '';
  const effectiveDeptName =
    user?.department_name ?? currentDepartment?.department_name ?? 'Department Operations';

  useEffect(() => {
    const nextEmail = currentDepartment?.contact_email || user?.email || '';
    if (nextEmail) setDeptEmailInput(nextEmail);
  }, [currentDepartment?.contact_email, user?.email]);

  const contextQuery = useQuery({
    queryKey: ['department', 'context', effectiveDeptId],
    queryFn: () => fetchDepartmentContext(effectiveDeptId || undefined),
    enabled: Boolean(effectiveDeptId || user?.department_id),
    staleTime: 60_000,
    retry: 1,
  });

  const dashboardQuery = useQuery({
    queryKey: ['department', 'dashboard', effectiveDeptId, dashboardDays],
    queryFn: () => fetchDepartmentDashboard(dashboardDays, effectiveDeptId || undefined),
    enabled: (view === 'workspace' || view === 'analytics') && Boolean(effectiveDeptId || user?.department_id),
    staleTime: 20_000,
    retry: 1,
  });

  const geoQuery = useQuery({
    queryKey: ['department', 'geo', effectiveDeptId, geoDays],
    queryFn: () => fetchDepartmentGeo(geoDays, effectiveDeptId || undefined),
    enabled: view === 'geo' && Boolean(effectiveDeptId || user?.department_id),
    staleTime: 20_000,
    retry: 1,
  });

  const workOrdersQuery = useQuery({
    queryKey: ['department', 'workorders', effectiveDeptId],
    queryFn: () => fetchDepartmentWorkOrders(effectiveDeptId || undefined),
    enabled: view !== 'account',
    staleTime: 15_000,
    retry: 1,
  });

  // Live SSE auto-refresh listener across all department queries
  useEffect(() => {
    const onSse = () => {
      void queryClient.invalidateQueries({ queryKey: ['department', 'workorders'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'geo'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'detail'] });
    };
    window.addEventListener('v2f:sse', onSse);
    return () => window.removeEventListener('v2f:sse', onSse);
  }, [queryClient]);

  // Batch translate dynamic summaries & locations when language switches
  useEffect(() => {
    const rows = workOrdersQuery.data ?? [];
    if (lang === 'en' || rows.length === 0) return;
    const strings = rows.flatMap((r) => [
      r.summary_en,
      r.category,
      r.subcategory,
      r.location,
      r.dispute_reason ?? '',
    ]);
    void translateTexts(strings, lang);
  }, [workOrdersQuery.data, lang, translateTexts]);

  const statusMutation = useMutation({
    mutationFn: ({
      workorderId,
      status,
      reason,
    }: {
      workorderId: string;
      status: 'ACCEPTED' | 'IN_PROGRESS';
      reason: string;
    }) => updateWorkOrderStatus(workorderId, status, reason),
    onSuccess: (updated) => {
      queryClient.setQueryData<WorkOrder[]>(
        ['department', 'workorders', effectiveDeptId],
        (prev) =>
          (prev ?? []).map((item) =>
            item.workorder_id === updated.workorder_id ? { ...item, ...updated } : item,
          ),
      );
      toast.success(`Work order ${updated.workorder_id} updated to ${updated.status}`);
      void queryClient.invalidateQueries({ queryKey: ['department', 'dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'geo'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'detail'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to update work order status'));
    },
  });

  const resolveMutation = useMutation({
    mutationFn: ({
      workorderId,
      file,
      notes,
    }: {
      workorderId: string;
      file?: File | null;
      notes: string;
    }) => resolveWorkOrderWithPhoto(workorderId, { file, notes }),
    onSuccess: (updated) => {
      queryClient.setQueryData<WorkOrder[]>(
        ['department', 'workorders', effectiveDeptId],
        (prev) =>
          (prev ?? []).map((item) =>
            item.workorder_id === updated.workorder_id ? { ...item, ...updated } : item,
          ),
      );
      toast.success(`Work order ${updated.workorder_id} marked resolved`);
      void queryClient.invalidateQueries({ queryKey: ['department', 'dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'geo'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'detail'] });
      setResolveOrder(null);
      setAfterPhotoFile(null);
      setAfterPhotoPreview(null);
      setResolutionNote('');
      if (updated.ai_photo_check) {
        setInspectOrder(updated);
      } else {
        setInspectOrder((prev) =>
          prev?.workorder_id === updated.workorder_id ? { ...prev, ...updated } : prev,
        );
      }
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to resolve work order'));
    },
  });

  const emailUpdateMutation = useMutation({
    mutationFn: (newEmail: string) => {
      if (!effectiveDeptId) {
        throw new Error('Department ID unavailable for this account');
      }
      return updateDepartmentEmail(effectiveDeptId, newEmail);
    },
    onSuccess: (res) => {
      updateDepartmentEmailLocal(res.contact_email);
      void queryClient.invalidateQueries({ queryKey: ['directory', 'departments'] });
      toast.success(res.message);
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to update department email'));
    },
  });

  const handlePhotoSelect = (file: File | null) => {
    setAfterPhotoFile(file);
    if (afterPhotoPreview) {
      URL.revokeObjectURL(afterPhotoPreview);
      setAfterPhotoPreview(null);
    }
    if (file) {
      setAfterPhotoPreview(URL.createObjectURL(file));
    }
  };

  useEffect(() => {
    return () => {
      if (afterPhotoPreview) URL.revokeObjectURL(afterPhotoPreview);
    };
  }, [afterPhotoPreview]);

  const workOrders = workOrdersQuery.data ?? [];

  const filterCounts = useMemo(() => {
    let pendingAccept = 0;
    let inProgress = 0;
    let atRisk = 0;
    let disputed = 0;
    let resolved = 0;

    for (const wo of workOrders) {
      if (isPendingAccept(wo)) pendingAccept += 1;
      if (wo.status.toUpperCase() === 'IN_PROGRESS') inProgress += 1;
      const sla = getWorkOrderSla(wo, nowMs);
      if (sla.atRisk) atRisk += 1;
      if (wo.is_disputed) disputed += 1;
      if (isResolvedStatus(wo)) resolved += 1;
    }
    return {
      ALL: workOrders.length,
      PENDING_ACCEPT: pendingAccept,
      IN_PROGRESS: inProgress,
      AT_RISK: atRisk,
      DISPUTED: disputed,
      RESOLVED: resolved,
    };
  }, [workOrders, nowMs]);

  const subcategoryOptions = useMemo(() => {
    const set = new Set<string>();
    for (const c of contextQuery.data?.categories ?? []) {
      if (c.subcategory) set.add(c.subcategory);
    }
    for (const wo of workOrders) {
      if (wo.subcategory) set.add(wo.subcategory);
    }
    return Array.from(set).sort();
  }, [contextQuery.data?.categories, workOrders]);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return workOrders.filter((wo) => {
      if (filter === 'PENDING_ACCEPT' && !isPendingAccept(wo)) return false;
      if (filter === 'IN_PROGRESS' && wo.status.toUpperCase() !== 'IN_PROGRESS') return false;
      if (filter === 'DISPUTED' && !wo.is_disputed) return false;
      if (filter === 'RESOLVED' && !isResolvedStatus(wo)) return false;
      if (filter === 'AT_RISK') {
        const sla = getWorkOrderSla(wo, nowMs);
        if (!sla.atRisk) return false;
      }
      if (categoryFilter !== 'ALL' && wo.subcategory !== categoryFilter) return false;
      if (q) {
        const hay = [
          wo.workorder_id,
          wo.ticket_id,
          wo.category,
          wo.subcategory,
          wo.summary_en,
          wo.location,
          wo.locality ?? '',
          wo.taluka ?? '',
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [workOrders, filter, categoryFilter, search, nowMs]);

  const activeSelectedOrder = useMemo(() => {
    if (view !== 'work-orders') return null;
    if (selectedTicketId) {
      const found = filteredOrders.find((wo) => wo.ticket_id === selectedTicketId);
      if (found) return found;
    }
    return filteredOrders[0] ?? null;
  }, [view, selectedTicketId, filteredOrders]);

  const detailQuery = useQuery({
    queryKey: ['department', 'detail', activeSelectedOrder?.ticket_id],
    queryFn: () => fetchDepartmentGrievanceDetail(activeSelectedOrder!.ticket_id),
    enabled: view === 'work-orders' && Boolean(activeSelectedOrder?.ticket_id),
    staleTime: 15_000,
    retry: 1,
  });

  const handleQuickPasswordReset = async () => {
    const targetEmail = deptEmailInput || user?.email;
    if (!targetEmail) {
      toast.error('No account email available');
      return;
    }
    try {
      const res = await forgotPassword(targetEmail);
      toast.success(res.message || `Password reset email sent via Brevo to ${targetEmail}`);
      setSecurityModalOpen(true);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to dispatch password reset email'));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Page Header (56-72px) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 min-h-[56px]">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-[22px] lg:text-[24px] font-semibold leading-8 text-ink">
              {trTitle}
            </h1>
            {effectiveDeptId ? (
              <StatusChip label={effectiveDeptId} tone="neutral" />
            ) : null}
          </div>
          <p className="text-[14px] mt-0.5 text-muted">
            <Tr text={effectiveDeptName} />
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {view !== 'account' ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void workOrdersQuery.refetch();
                void contextQuery.refetch();
                if (view === 'workspace' || view === 'analytics') void dashboardQuery.refetch();
                if (view === 'geo') void geoQuery.refetch();
                if (view === 'work-orders' && activeSelectedOrder) void detailQuery.refetch();
              }}
              loading={
                workOrdersQuery.isFetching ||
                dashboardQuery.isFetching ||
                geoQuery.isFetching
              }
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              <Tr text="Refresh" />
            </Button>
          ) : null}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSecurityModalOpen(true)}
            icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} />}
          >
            <Tr text="Account security" />
          </Button>
        </div>
      </div>

      <HumanInterventionAlert linkToCase={false} />
      <MyTasks />

      {/* Page 1: Department Overview */}
      {view === 'workspace' ? (
        <DepartmentOverviewSection
          context={contextQuery.data}
          dashboard={dashboardQuery.data}
          isLoading={dashboardQuery.isLoading}
          isError={dashboardQuery.isError}
          errorText={dashboardQuery.isError ? getApiErrorMessage(dashboardQuery.error) : undefined}
          days={dashboardDays}
          onChangeDays={setDashboardDays}
          onRetry={() => void dashboardQuery.refetch()}
        />
      ) : null}

      {/* Page 3: Geo Intelligence & Operations */}
      {view === 'geo' ? (
        <DepartmentGeoSection
          geo={geoQuery.data}
          isLoading={geoQuery.isLoading}
          isError={geoQuery.isError}
          errorText={geoQuery.isError ? getApiErrorMessage(geoQuery.error) : undefined}
          days={geoDays}
          onChangeDays={setGeoDays}
          onRetry={() => void geoQuery.refetch()}
          workOrders={workOrders}
          pendingWorkorderId={statusMutation.isPending ? statusMutation.variables?.workorderId : null}
          onAcceptOrder={(wo) =>
            statusMutation.mutate({
              workorderId: wo.workorder_id,
              status: 'ACCEPTED',
              reason: 'Accepted by department officer',
            })
          }
          onProgressOrder={(wo) =>
            statusMutation.mutate({
              workorderId: wo.workorder_id,
              status: 'IN_PROGRESS',
              reason: 'Field crew dispatched',
            })
          }
          onResolveOrder={(wo) => {
            setResolveOrder(wo);
            setResolutionNote('');
            handlePhotoSelect(null);
          }}
          onInspectOrder={(wo) => setInspectOrder(wo)}
        />
      ) : null}

      {/* Page 4: Analytics, SLA & Reports */}
      {view === 'analytics' ? (
        <DepartmentAnalyticsSection
          context={contextQuery.data}
          dashboard={dashboardQuery.data}
          isLoading={dashboardQuery.isLoading}
          isError={dashboardQuery.isError}
          errorText={dashboardQuery.isError ? getApiErrorMessage(dashboardQuery.error) : undefined}
          days={dashboardDays}
          effectiveDeptId={effectiveDeptId}
          onChangeDays={setDashboardDays}
          onRetry={() => void dashboardQuery.refetch()}
        />
      ) : null}

      {/* Page 2: Grievance Management & Case View (split layout on desktop) */}
      {view === 'work-orders' ? (
        <>
          {/* Filter & Search Toolbar */}
          <Card padding="sm">
            <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
              <div className="flex items-center gap-1.5 flex-wrap">
                {(
                  [
                    { id: 'ALL', label: `All (${filterCounts.ALL})` },
                    { id: 'PENDING_ACCEPT', label: `Pending Accept (${filterCounts.PENDING_ACCEPT})` },
                    { id: 'IN_PROGRESS', label: `In Progress (${filterCounts.IN_PROGRESS})` },
                    { id: 'AT_RISK', label: `SLA At-Risk (${filterCounts.AT_RISK})` },
                    { id: 'DISPUTED', label: `Disputed (${filterCounts.DISPUTED})` },
                    { id: 'RESOLVED', label: `Resolved (${filterCounts.RESOLVED})` },
                  ] as Array<{ id: QueueFilter; label: string }>
                ).map((item) => {
                  const active = filter === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setFilter(item.id)}
                      aria-pressed={active}
                      className={`h-8 px-3 rounded-[8px] text-[12px] font-semibold border transition-colors duration-120 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        active
                          ? 'bg-accent text-on-accent border-accent'
                          : 'bg-raised text-muted border-line hover:text-ink'
                      }`}
                    >
                      <Tr text={item.label} />
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                {subcategoryOptions.length > 0 ? (
                  <select
                    aria-label="Filter by subcategory"
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                    className="h-9 px-2.5 rounded-[8px] text-[12px] font-medium bg-surface border border-line text-ink focus:outline-none focus:ring-2 focus:ring-accent"
                  >
                    <option value="ALL">All subcategories</option>
                    {subcategoryOptions.map((sub) => (
                      <option key={sub} value={sub}>
                        {sub}
                      </option>
                    ))}
                  </select>
                ) : null}

                <div className="w-full sm:w-64">
                  <Input
                    placeholder={trSearchPlaceholder}
                    aria-label={trSearchPlaceholder}
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
                  />
                </div>
              </div>
            </div>
          </Card>

          {/* Split Desktop Grid: Queue Table (left) + Contextual Case Details & AI Panel (right) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-8 flex flex-col gap-4">
              {workOrdersQuery.isLoading ? (
                <div className="grid grid-cols-1 gap-4">
                  <SkeletonCard lines={3} />
                  <SkeletonCard lines={3} />
                </div>
              ) : workOrdersQuery.isError ? (
                <Card>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="flex items-start gap-2.5">
                      <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5 text-block" strokeWidth={1.75} />
                      <div>
                        <div className="text-[14px] font-semibold text-ink">
                          <Tr text="Unable to load department work orders" />
                        </div>
                        <p className="text-[13px] mt-0.5 text-muted">
                          {getApiErrorMessage(workOrdersQuery.error)}
                        </p>
                      </div>
                    </div>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => workOrdersQuery.refetch()}
                      icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
                    >
                      <Tr text="Retry" />
                    </Button>
                  </div>
                </Card>
              ) : filteredOrders.length === 0 ? (
                <Card>
                  <div className="py-8 text-center flex flex-col items-center gap-2">
                    <ClipboardCheck className="w-8 h-8 text-muted" strokeWidth={1.75} />
                    <p className="text-[14px] font-semibold text-ink">
                      <Tr text="No work orders match the current filter" />
                    </p>
                    <p className="text-[13px] text-muted">
                      <Tr text="Switch filters or refresh to check for newly assigned civic work orders" />
                    </p>
                  </div>
                </Card>
              ) : (
                <>
                  {/* Desktop & Tablet Table (>= 768px) */}
                  <Card padding="none" className="hidden md:block overflow-hidden">
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead className="sticky top-0 z-10 bg-raised">
                          <tr className="h-9 bg-raised border-b border-line text-[12px] font-semibold text-muted">
                            <th className="px-3 whitespace-nowrap"><Tr text="Work Order / Ticket" /></th>
                            <th className="px-3"><Tr text="Category & Summary" /></th>
                            <th className="px-3 whitespace-nowrap"><Tr text="Priority" /></th>
                            <th className="px-3 whitespace-nowrap"><Tr text="SLA Countdown" /></th>
                            <th className="px-3 whitespace-nowrap"><Tr text="Status" /></th>
                            <th className="px-3 text-right whitespace-nowrap"><Tr text="Actions" /></th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                          {filteredOrders.map((wo) => {
                            const sla = getWorkOrderSla(wo, nowMs);
                            const pendingAccept = isPendingAccept(wo);
                            const resolved = isResolvedStatus(wo);
                            const canProgress =
                              wo.status.toUpperCase() === 'ACCEPTED' ||
                              wo.status.toUpperCase() === 'DISPUTED' ||
                              wo.status.toUpperCase() === 'REOPENED';
                            const isSelected = activeSelectedOrder?.ticket_id === wo.ticket_id;
                            const rowTint = isSelected
                              ? 'bg-accent/12'
                              : wo.is_disputed
                                ? 'bg-block-bg/40 hover:bg-block-bg/65'
                                : sla.atRisk && !resolved
                                  ? 'bg-ask-bg/40 hover:bg-ask-bg/65'
                                  : 'hover:bg-raised/70';

                            return (
                              <tr
                                key={wo.workorder_id}
                                onClick={() => setSelectedTicketId(wo.ticket_id)}
                                className={`transition-colors duration-120 cursor-pointer ${rowTint}`}
                              >
                                <td className="px-3 py-3 align-top whitespace-nowrap">
                                  <div className="font-mono-code text-[13px] font-semibold text-ink">
                                    {wo.workorder_id}
                                  </div>
                                  <div className="font-mono-code text-[12px] mt-0.5 text-muted">
                                    {wo.ticket_id}
                                  </div>
                                </td>

                                <td className="px-3 py-3 align-top max-w-[260px]">
                                  <WorkOrderSummaryText wo={wo} />
                                  <div className="inline-flex items-center gap-1 text-[12px] mt-1.5 text-muted">
                                    <MapPin
                                      className="w-3.5 h-3.5 shrink-0"
                                      strokeWidth={1.75}
                                    />
                                    <span>
                                      {wo.location ||
                                        [wo.locality, wo.taluka].filter(Boolean).join(', ') ||
                                        'Location not provided'}
                                    </span>
                                  </div>
                                </td>

                                <td className="px-3 py-3 align-top whitespace-nowrap">
                                  <div className="flex items-center gap-1.5">
                                    <span className="font-mono-code text-[13px] font-semibold tabular-nums">
                                      {wo.priority_score}
                                    </span>
                                    <StatusChip label={wo.priority_band} />
                                  </div>
                                </td>

                                <td className="px-3 py-3 align-top whitespace-nowrap">
                                  <StatusChip
                                    label={sla.text}
                                    tone={sla.tone}
                                    icon={<Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />}
                                  />
                                </td>

                                <td className="px-3 py-3 align-top whitespace-nowrap">
                                  <div className="flex flex-col items-start gap-1">
                                    <StatusChip label={wo.status} />
                                    {wo.is_disputed ? (
                                      <StatusChip
                                        label={`Disputed${wo.dispute_count ? ` (${wo.dispute_count})` : ''}`}
                                        tone="danger"
                                      />
                                    ) : null}
                                  </div>
                                </td>

                                <td
                                  className="px-3 py-3 align-top whitespace-nowrap text-right"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <div className="inline-flex items-center justify-end gap-1.5">
                                    {pendingAccept ? (
                                      <Button
                                        size="sm"
                                        variant="primary"
                                        title="Accept Work Order"
                                        loading={
                                          statusMutation.isPending &&
                                          statusMutation.variables?.workorderId === wo.workorder_id
                                        }
                                        onClick={() =>
                                          statusMutation.mutate({
                                            workorderId: wo.workorder_id,
                                            status: 'ACCEPTED',
                                            reason: 'Accepted by department officer',
                                          })
                                        }
                                        icon={<CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />}
                                      >
                                        <Tr text="Accept" />
                                      </Button>
                                    ) : null}

                                    {canProgress ? (
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        title="Mark In Progress"
                                        loading={
                                          statusMutation.isPending &&
                                          statusMutation.variables?.workorderId === wo.workorder_id
                                        }
                                        onClick={() =>
                                          statusMutation.mutate({
                                            workorderId: wo.workorder_id,
                                            status: 'IN_PROGRESS',
                                            reason: 'Field crew dispatched',
                                          })
                                        }
                                        icon={<Play className="w-3.5 h-3.5" strokeWidth={1.75} />}
                                      >
                                        <Tr text="In Progress" />
                                      </Button>
                                    ) : null}

                                    {!resolved ? (
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        title="Upload After-Photo & Resolve"
                                        onClick={() => {
                                          setResolveOrder(wo);
                                          setResolutionNote('');
                                          handlePhotoSelect(null);
                                        }}
                                        icon={<Camera className="w-3.5 h-3.5" strokeWidth={1.75} />}
                                      >
                                        <Tr text="Resolve" />
                                      </Button>
                                    ) : null}

                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      onClick={() => setInspectOrder(wo)}
                                      icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} />}
                                    >
                                      <Tr text="Inspect" />
                                    </Button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  {/* Mobile Stacked Cards (< 768px) */}
                  <div className="flex flex-col gap-3 md:hidden">
                    {filteredOrders.map((wo) => {
                      const sla = getWorkOrderSla(wo, nowMs);
                      const pendingAccept = isPendingAccept(wo);
                      const resolved = isResolvedStatus(wo);
                      const canProgress =
                        wo.status.toUpperCase() === 'ACCEPTED' ||
                        wo.status.toUpperCase() === 'DISPUTED' ||
                        wo.status.toUpperCase() === 'REOPENED';

                      return (
                        <Card key={wo.workorder_id}>
                          <div className="flex flex-col gap-3">
                            <div className="flex items-start justify-between gap-2">
                              <div>
                                <div className="font-mono-code text-[13px] font-semibold text-ink">
                                  {wo.workorder_id}
                                </div>
                                <div className="font-mono-code text-[12px] text-muted">
                                  {wo.ticket_id}
                                </div>
                              </div>
                              <StatusChip label={wo.status} />
                            </div>

                            <WorkOrderSummaryText wo={wo} />

                            <div className="flex flex-wrap items-center gap-2 text-[12px]">
                              <StatusChip label={`${wo.priority_score} ${wo.priority_band}`} />
                              <StatusChip
                                label={sla.text}
                                tone={sla.tone}
                              />
                              {wo.is_disputed ? <StatusChip label="Disputed" tone="danger" /> : null}
                            </div>

                            <div className="flex flex-col gap-2 pt-2 border-t border-line">
                              {pendingAccept ? (
                                <Button
                                  variant="primary"
                                  onClick={() =>
                                    statusMutation.mutate({
                                      workorderId: wo.workorder_id,
                                      status: 'ACCEPTED',
                                      reason: 'Accepted by department officer',
                                    })
                                  }
                                >
                                  <Tr text="Accept Work Order" />
                                </Button>
                              ) : null}
                              {canProgress ? (
                                <Button
                                  variant="secondary"
                                  onClick={() =>
                                    statusMutation.mutate({
                                      workorderId: wo.workorder_id,
                                      status: 'IN_PROGRESS',
                                      reason: 'Field crew dispatched',
                                    })
                                  }
                                >
                                  <Tr text="Mark In Progress" />
                                </Button>
                              ) : null}
                              {!resolved ? (
                                <Button
                                  variant="secondary"
                                  onClick={() => {
                                    setResolveOrder(wo);
                                    setResolutionNote('');
                                    handlePhotoSelect(null);
                                  }}
                                >
                                  <Tr text="Upload After-Photo & Resolve" />
                                </Button>
                              ) : null}
                              <Button variant="ghost" onClick={() => setInspectOrder(wo)}>
                                <Tr text="Inspect" />
                              </Button>
                            </div>
                          </div>
                        </Card>
                      );
                    })}
                  </div>
                </>
              )}
            </div>

            {/* Right Column: Contextual Case Details & AI Intelligence */}
            <div className="lg:col-span-4">
              <DepartmentCaseSidePanel
                selectedOrder={activeSelectedOrder}
                detail={detailQuery.data}
                isLoading={detailQuery.isLoading}
                isError={detailQuery.isError}
                errorText={detailQuery.isError ? getApiErrorMessage(detailQuery.error) : undefined}
                onRetry={() => void detailQuery.refetch()}
                onOpenFullModal={(wo) => setInspectOrder(wo)}
                slaLabel={
                  activeSelectedOrder
                    ? getWorkOrderSla(activeSelectedOrder, nowMs).text
                    : ''
                }
                slaTone={
                  activeSelectedOrder
                    ? getWorkOrderSla(activeSelectedOrder, nowMs).tone
                    : 'neutral'
                }
              />
            </div>
          </div>
          <HumanFollowupSection onSelectTicket={(ticketId) => setSelectedTicketId(ticketId)} />
        </>
      ) : null}

      {/* Inline Department Email Update & Password Reset Section (on Workspace & Account views) */}
      {view === 'workspace' || view === 'account' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Card className="lg:col-span-7">
            <div className="flex flex-col gap-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink">
                    <Tr text="Department directory & contact email" />
                  </h2>
                  <p className="text-[13px] mt-0.5 text-muted">
                    <Tr text="Update the operational email address used for work-order dispatches and Brevo verification" />
                  </p>
                </div>
                <Building2 className="w-5 h-5 shrink-0 text-ink" strokeWidth={1.75} />
              </div>

              {currentDepartment ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-[12px] p-3.5 text-[13px] bg-raised border border-line">
                  <div>
                    <div className="text-[12px] text-muted">
                      <Tr text="Department" />
                    </div>
                    <div className="font-semibold mt-0.5 text-ink">
                      {currentDepartment.department_id} · {currentDepartment.department_name}
                    </div>
                  </div>
                  <div>
                    <div className="text-[12px] text-muted">
                      <Tr text="Webhook target" />
                    </div>
                    <div className="font-mono-code text-[12px] mt-0.5 text-ink">
                      {currentDepartment.mock_webhook_id || <Tr text="Configured" />}
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <div className="text-[12px] text-muted">
                      <Tr text="Jurisdiction" />
                    </div>
                    <div className="mt-0.5 text-ink">
                      {currentDepartment.jurisdiction_mapping || currentDepartment.jurisdiction_type}
                    </div>
                  </div>
                </div>
              ) : null}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!deptEmailInput.trim()) return;
                  emailUpdateMutation.mutate(deptEmailInput.trim());
                }}
                className="flex flex-col sm:flex-row sm:items-end gap-3"
              >
                <div className="flex-1">
                  <Input
                    label={trDeptEmailLabel}
                    type="email"
                    value={deptEmailInput}
                    onChange={(e) => setDeptEmailInput(e.target.value)}
                    placeholder="dept.officer@example.org"
                    leftIcon={<Mail className="w-4 h-4" strokeWidth={1.75} />}
                    required
                  />
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  loading={emailUpdateMutation.isPending}
                  icon={<Mail className="w-4 h-4" strokeWidth={1.75} />}
                >
                  <Tr text="Update department email" />
                </Button>
              </form>
            </div>
          </Card>

          <Card className="lg:col-span-5">
            <div className="flex flex-col justify-between h-full gap-4">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <h2 className="text-[15px] font-semibold text-ink">
                    <Tr text="Password & Brevo verification" />
                  </h2>
                  <KeyRound className="w-5 h-5 shrink-0 text-ink" strokeWidth={1.75} />
                </div>
                <p className="text-[13px] mt-1 text-muted">
                  <Tr text="Trigger a password reset email via Brevo or update your personal sign-in email and security credentials." />
                </p>
              </div>

              <div className="flex flex-col gap-2.5">
                <Button
                  variant="secondary"
                  onClick={handleQuickPasswordReset}
                  icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} />}
                >
                  <Tr text="Send Brevo password reset email" />
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => setSecurityModalOpen(true)}
                >
                  <Tr text="Open account security dialog" />
                </Button>
              </div>
            </div>
          </Card>
        </section>
      ) : null}

      {/* Upload After-Photo & Resolve Modal */}
      <Modal
        open={Boolean(resolveOrder)}
        onClose={() => setResolveOrder(null)}
        title={trResolveTitle}
        subtitle={
          resolveOrder
            ? `${resolveOrder.workorder_id} · ${resolveOrder.ticket_id}`
            : undefined
        }
        size="lg"
      >
        {resolveOrder ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              resolveMutation.mutate({
                workorderId: resolveOrder.workorder_id,
                file: afterPhotoFile,
                notes: resolutionNote.trim() || 'Work completed and verified on site',
              });
            }}
            className="flex flex-col gap-4"
          >
            <div className={resolveOrder.before_photo_url ? 'grid grid-cols-1 sm:grid-cols-2 gap-4' : 'grid grid-cols-1 gap-4'}>
              {resolveOrder.before_photo_url ? (
                <div className="flex flex-col gap-1.5">
                  <span className="text-[12px] font-semibold text-muted">
                    <Tr text="Before photo" />
                  </span>
                  <img
                    src={resolveOrder.before_photo_url}
                    alt="Before repair"
                    loading="lazy"
                    className="w-full aspect-[4/3] object-cover rounded-[12px] border border-line"
                  />
                </div>
              ) : null}

              <div className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold text-muted">
                  <Tr text="After photo (visual verification)" />
                </span>
                <label className="w-full min-h-[180px] rounded-[12px] flex flex-col items-center justify-center gap-2 p-5 text-center cursor-pointer border border-dashed border-line bg-raised hover:bg-surface transition-colors duration-120">
                  {afterPhotoPreview ? (
                    <img
                      src={afterPhotoPreview}
                      alt="After repair preview"
                      className="w-full max-h-[260px] object-cover rounded-[8px]"
                    />
                  ) : (
                    <>
                      <Upload className="w-6 h-6 text-ink" strokeWidth={1.75} />
                      <span className="text-[13px] font-semibold text-ink">
                        <Tr text="Select after photo (JPEG / PNG / WebP)" />
                      </span>
                      <span className="text-[12px] text-muted">
                        <Tr text="Optional if field photo unavailable" />
                      </span>
                    </>
                  )}
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="sr-only"
                    onChange={(e) => handlePhotoSelect(e.target.files?.[0] ?? null)}
                  />
                </label>
              </div>
            </div>

            <Textarea
              label={trResolveNotes}
              placeholder={trResolvePh}
              value={resolutionNote}
              onChange={(e) => setResolutionNote(e.target.value)}
              required
            />

            <div className="flex items-center justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setResolveOrder(null)}>
                <Tr text="Cancel" />
              </Button>
              <Button
                type="submit"
                variant="primary"
                loading={resolveMutation.isPending}
                icon={<CheckCircle2 className="w-4 h-4" strokeWidth={1.75} />}
              >
                <Tr text="Submit resolution" />
              </Button>
            </div>
          </form>
        ) : null}
      </Modal>

      {/* Work Order Inspection Modal */}
      <Modal
        open={Boolean(inspectOrder)}
        onClose={() => setInspectOrder(null)}
        title={inspectOrder ? `${inspectOrder.workorder_id} Details` : 'Work Order Details'}
        subtitle={inspectOrder ? `Ticket ${inspectOrder.ticket_id}` : undefined}
        size="lg"
      >
        {inspectOrder ? (
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip label={inspectOrder.status} />
              <StatusChip label={`${inspectOrder.priority_score} ${inspectOrder.priority_band}`} />
              <StatusChip
                label={getWorkOrderSla(inspectOrder, nowMs).text}
                tone={getWorkOrderSla(inspectOrder, nowMs).tone}
              />
              {inspectOrder.is_disputed ? <StatusChip label="Disputed" tone="danger" /> : null}
            </div>

            <div className="rounded-[12px] p-4 flex flex-col gap-2 bg-raised border border-line">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="text-[12px] font-semibold text-muted">
                  {inspectOrder.category}
                  {inspectOrder.subcategory ? ` · ${inspectOrder.subcategory}` : ''}
                </span>
                <UnverifiedAiBadge />
              </div>
              <p className="text-[14px] leading-6 text-ink">{inspectOrder.summary_en}</p>
              {inspectOrder.summary_original ? (
                <p className="text-[13px] pt-2 border-t border-line text-muted">
                  <Tr text="Original" /> ({inspectOrder.original_lang ?? 'source'}): {inspectOrder.summary_original}
                </p>
              ) : null}
            </div>

            {/* Location & Locality Details */}
            <div className="rounded-[12px] p-4 flex flex-col gap-3 bg-raised border border-line">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
                  <MapPin className="w-3.5 h-3.5 text-muted" />
                  <Tr text="Location & locality" />
                </span>
                {inspectOrder.identity_hiding || inspectOrder.restricted ? (
                  <StatusChip label="Protected" tone="warning" />
                ) : null}
              </div>
              {inspectOrder.location ||
              inspectOrder.locality ||
              inspectOrder.taluka ||
              (inspectOrder.latitude != null && inspectOrder.longitude != null) ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[13px]">
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="Location" /></div>
                    <div className="text-ink mt-0.5">{inspectOrder.location || 'Not provided'}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="Locality" /></div>
                    <div className="text-ink mt-0.5">{inspectOrder.locality || 'Not provided'}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="Taluka" /></div>
                    <div className="text-ink mt-0.5">{inspectOrder.taluka || 'Not provided'}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="GPS coordinates" /></div>
                    <div className="text-ink mt-0.5 font-mono-code text-[12px]">
                      {inspectOrder.latitude != null && inspectOrder.longitude != null ? (
                        <a
                          href={`https://www.openstreetmap.org/?mlat=${inspectOrder.latitude}&mlon=${inspectOrder.longitude}#map=16/${inspectOrder.latitude}/${inspectOrder.longitude}`}
                          target="_blank"
                          rel="noreferrer"
                          className="underline decoration-dotted hover:opacity-80"
                        >
                          {inspectOrder.latitude.toFixed(5)}, {inspectOrder.longitude.toFixed(5)}
                        </a>
                      ) : (
                        'Not provided'
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-[13px] text-muted">
                  <Tr text="No location or locality details were provided by the citizen." />
                </p>
              )}
              {inspectOrder.location_id && inspectOrder.location_id !== 'UNKNOWN' ? (
                <div className="text-[11px] font-mono-code text-muted pt-2 border-t border-line">
                  <Tr text="Location ID" />: {inspectOrder.location_id}
                </div>
              ) : null}
            </div>

            {/* Query & Case Details */}
            <div className="rounded-[12px] p-4 flex flex-col gap-3 bg-raised border border-line">
              <div className="text-[12px] font-semibold text-ink">
                <Tr text="Query & case details" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[13px]">
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="Department" /></div>
                  <div className="text-ink mt-0.5">
                    {inspectOrder.department_id} · {inspectOrder.department_name}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="Assignee" /></div>
                  <div className="text-ink mt-0.5">
                    {inspectOrder.assignee_name || inspectOrder.assignee_id || 'Unassigned'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="Urgency" /></div>
                  <div className="text-ink mt-0.5">{inspectOrder.urgency || inspectOrder.priority_band}</div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="Reporter" /></div>
                  <div className="text-ink mt-0.5 font-mono-code text-[12px]">
                    {inspectOrder.citizen_pseudonym || 'Anonymous'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="SLA deadline" /></div>
                  <div className="text-ink mt-0.5 tabular-nums">
                    {isResolvedStatus(inspectOrder)
                      ? (inspectOrder.sla_deadline
                          ? `Completed (target: ${formatIstTimestamp(inspectOrder.sla_deadline)})`
                          : 'Completed')
                      : inspectOrder.sla_deadline
                        ? `${formatIstTimestamp(inspectOrder.sla_deadline)} (${inspectOrder.sla_days ?? 5}d)`
                        : `${inspectOrder.sla_days ?? 5}d`}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted"><Tr text="Submitted" /></div>
                  <div className="text-ink mt-0.5 tabular-nums">
                    {formatIstTimestamp(inspectOrder.ticket_created_at || inspectOrder.created_at)}
                  </div>
                </div>
                {inspectOrder.incident_id ? (
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="Incident ID" /></div>
                    <div className="text-ink mt-0.5 font-mono-code text-[12px]">{inspectOrder.incident_id}</div>
                  </div>
                ) : null}
                {inspectOrder.sentiment_label ? (
                  <div>
                    <div className="text-[11px] font-medium text-muted"><Tr text="Sentiment" /></div>
                    <div className="text-ink mt-0.5">{inspectOrder.sentiment_label}</div>
                  </div>
                ) : null}
              </div>
              {inspectOrder.priority_rationale ? (
                <p className="text-[12px] pt-2 border-t border-line text-muted">
                  <Tr text="Priority rationale" />: {inspectOrder.priority_rationale}
                </p>
              ) : null}
              {inspectOrder.resolution_note ? (
                <p className="text-[12px] pt-2 border-t border-line text-muted">
                  <Tr text="Routing & work order note" />: {inspectOrder.resolution_note}
                </p>
              ) : null}
            </div>

            {inspectOrder.is_disputed && inspectOrder.dispute_reason ? (
              <div className="rounded-[12px] p-3.5 text-[13px] bg-block-bg text-block border border-block/25">
                <div className="font-semibold">Citizen dispute reason</div>
                <p className="mt-1">{inspectOrder.dispute_reason}</p>
              </div>
            ) : null}

            {inspectOrder.before_photo_url ||
            inspectOrder.after_photo_url ||
            (inspectOrder.attachments && inspectOrder.attachments.length > 0) ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {inspectOrder.before_photo_url ? (
                  <div>
                    <div className="text-[12px] font-semibold mb-1.5 text-muted">
                      Before photo
                    </div>
                    <img
                      src={inspectOrder.before_photo_url}
                      alt="Before"
                      loading="lazy"
                      className="w-full aspect-[4/3] object-cover rounded-[12px] border border-line"
                    />
                  </div>
                ) : null}
                {inspectOrder.after_photo_url ? (
                  <div>
                    <div className="text-[12px] font-semibold mb-1.5 text-muted">
                      After photo
                    </div>
                    <img
                      src={inspectOrder.after_photo_url}
                      alt="After"
                      loading="lazy"
                      className="w-full aspect-[4/3] object-cover rounded-[12px] border border-line"
                    />
                  </div>
                ) : null}
                {(inspectOrder.attachments ?? [])
                  .filter((att) => att.url && att.url !== inspectOrder.before_photo_url)
                  .map((att) => (
                    <div key={att.att_id}>
                      <div className="text-[12px] font-semibold mb-1.5 text-muted truncate">
                        {att.filename}
                      </div>
                      <img
                        src={att.thumbnail_url || att.url}
                        alt={att.filename}
                        loading="lazy"
                        className="w-full aspect-[4/3] object-cover rounded-[12px] border border-line"
                      />
                    </div>
                  ))}
              </div>
            ) : null}

            {inspectOrder.ai_photo_check ? (
              <div className="rounded-[12px] p-3.5 flex flex-col gap-2 bg-raised border border-line">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-[13px] font-semibold text-ink"><Tr text="AI check (unverified)" /></span>
                  <div className="flex items-center gap-2">
                    <StatusChip
                      label={`Appears resolved: ${inspectOrder.ai_photo_check.appears_resolved}`}
                      tone={
                        inspectOrder.ai_photo_check.appears_resolved === 'yes'
                          ? 'success'
                          : inspectOrder.ai_photo_check.appears_resolved === 'no'
                            ? 'danger'
                            : 'warning'
                      }
                    />
                    <UnverifiedAiBadge />
                  </div>
                </div>
                <p className="text-[13px] text-ink">
                  {inspectOrder.ai_photo_check.observations}
                </p>
                <div className="font-mono-code text-[12px] text-muted">
                  <Tr text="Confidence" />: {inspectOrder.ai_photo_check.confidence.toFixed(2)}
                </div>
              </div>
            ) : null}

            <div className="flex justify-end pt-2">
              <Button variant="secondary" onClick={() => setInspectOrder(null)}>
                <Tr text="Close" />
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>

      <AccountSecurityModal
        open={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
      />
    </div>
  );
};
