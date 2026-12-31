import React, { Suspense, lazy, useEffect, useMemo, useState } from 'react';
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
  Lock,
  Mail,
  MapPin,
  Play,
  RefreshCw,
  Search,
  Trash2,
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
  CompactSortSelect,
  sortGrievanceItems,
  type GrievanceSortKey,
} from '../../components/ui/CompactSortSelect';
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
import { DepartmentOverviewSection } from './DepartmentOverviewSection';
import { HumanInterventionAlert } from '../../components/escalation/Escalation';
import { MyTasks } from '../../components/tasks/MyTasks';
import {
  AuthenticatedMediaImage,
  DepartmentCaseSidePanel,
} from './DepartmentCaseSidePanel';

const HumanFollowupSection = lazy(() =>
  import('./HumanFollowupSection').then((m) => ({ default: m.HumanFollowupSection })),
);
const DepartmentGeoSection = lazy(() =>
  import('./DepartmentGeoSection').then((m) => ({ default: m.DepartmentGeoSection })),
);
const DepartmentAnalyticsSection = lazy(() =>
  import('./DepartmentAnalyticsSection').then((m) => ({ default: m.DepartmentAnalyticsSection })),
);

export interface DepartmentPortalPageProps {
  view?: 'workspace' | 'work-orders' | 'geo' | 'analytics' | 'account';
}

type QueueFilter =
  | 'ALL'
  | 'PENDING_ACCEPT'
  | 'IN_PROGRESS'
  | 'AT_RISK'
  | 'DISPUTED'
  | 'RESOLVED';

const DONE_STATUSES = new Set([
  'RESOLVED',
  'RESOLVED_PENDING_CITIZEN',
  'AUTO_RESOLVED',
  'COMPLETED',
  'CLOSED',
  'CLOSED_AUTO',
]);

const PENDING_ACCEPT_STATUSES = new Set([
  'OPEN',
  'PENDING',
  'ASSIGNED',
  'IN_REVIEW',
  'CREATED',
  'RECEIVED',
]);

const ALLOWED_PHOTO_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function isResolvedStatus(wo: WorkOrder): boolean {
  const s = (wo.status || '').toUpperCase();
  if (s === 'DISPUTED' || s === 'REOPENED') return false;
  const ts = (wo.ticket_status || '').toUpperCase();
  return DONE_STATUSES.has(s) || DONE_STATUSES.has(ts);
}

function isPendingAccept(wo: WorkOrder): boolean {
  if (isResolvedStatus(wo)) return false;
  return PENDING_ACCEPT_STATUSES.has((wo.status || '').toUpperCase());
}

function isInProgressStatus(wo: WorkOrder): boolean {
  if (isResolvedStatus(wo)) return false;
  return (wo.status || '').toUpperCase() === 'IN_PROGRESS';
}

function canProgressStatus(wo: WorkOrder): boolean {
  if (isResolvedStatus(wo)) return false;
  const s = (wo.status || '').toUpperCase();
  return s === 'ACCEPTED' || s === 'DISPUTED' || s === 'REOPENED';
}

function isProtectedOrder(wo: WorkOrder): boolean {
  return Boolean(wo.restricted || wo.sensitive || wo.identity_hiding);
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

function getRowAccentBorder(
  wo: WorkOrder,
  sla: ReturnType<typeof getWorkOrderSla>,
  isSelected: boolean,
  resolved: boolean,
): string {
  if (isSelected) return 'border-l-[3px] border-l-accent bg-accent-bg/45';
  if (wo.is_disputed || (sla.isOverdue && !resolved)) {
    return 'border-l-[3px] border-l-block hover:bg-raised/65';
  }
  if (sla.atRisk && !resolved) return 'border-l-[3px] border-l-ask hover:bg-raised/65';
  if (resolved) return 'border-l-[3px] border-l-allow hover:bg-raised/65';
  const band = (wo.priority_band || '').toUpperCase();
  if (band === 'CRITICAL') return 'border-l-[3px] border-l-block hover:bg-raised/65';
  if (band === 'HIGH') return 'border-l-[3px] border-l-ask hover:bg-raised/65';
  return 'border-l-[3px] border-l-transparent hover:bg-raised/65';
}

const WorkOrderSummaryText: React.FC<{ wo: WorkOrder }> = ({ wo }) => {
  const translatedSummary = useTr(wo.summary_en || 'No summary available');
  const translatedCat = useTr(wo.category || 'General');
  const translatedSubcat = useTr(wo.subcategory || '');

  return (
    <div className="flex flex-col gap-1 min-w-0">
      <div className="text-[12px] font-semibold text-muted">
        {translatedCat}
        {translatedSubcat ? ` · ${translatedSubcat}` : ''}
      </div>
      <p className="text-[13px] leading-5 line-clamp-2 text-ink">{translatedSummary}</p>
      <div className="flex items-center gap-1.5 flex-wrap">
        {wo.ai_summary_unverified !== false ? <UnverifiedAiBadge /> : null}
        {isProtectedOrder(wo) ? (
          <StatusChip
            label="Protected"
            tone="warning"
            icon={<Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
        ) : null}
      </div>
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
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [sortBy, setSortBy] = useState<GrievanceSortKey>('latest');
  const [deptEmailInput, setDeptEmailInput] = useState(user?.email ?? '');
  const [deptEmailDirty, setDeptEmailDirty] = useState(false);
  const [deptEmailError, setDeptEmailError] = useState<string | null>(null);
  const [deptEmailSuccess, setDeptEmailSuccess] = useState<string | null>(null);
  const [sendingReset, setSendingReset] = useState(false);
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
  const trResolvePh = useTr(
    'Describe the field work completed, materials used, or verification status',
  );
  const trDeptEmailLabel = useTr('Department contact email');

  // Refresh SLA countdowns every 30s only on the work-orders view while visible.
  useEffect(() => {
    if (view !== 'work-orders') return;
    setNowMs(Date.now());
    const id = window.setInterval(() => {
      if (!document.hidden) setNowMs(Date.now());
    }, 30_000);
    return () => window.clearInterval(id);
  }, [view]);

  const departmentsQuery = useQuery({
    queryKey: ['directory', 'departments'],
    queryFn: fetchDepartments,
    enabled: view === 'account' || !user?.department_id || !user?.department_name,
    staleTime: 5 * 60_000,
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
        (d) => (d.contact_email || '').toLowerCase() === user.email.toLowerCase(),
      );
      if (byEmail) return byEmail;
    }
    return null;
  }, [departmentsQuery.data, user?.department_id, user?.email]);

  const effectiveDeptId = user?.department_id ?? currentDepartment?.department_id ?? '';
  const effectiveDeptName =
    user?.department_name ?? currentDepartment?.department_name ?? 'Department Operations';
  const savedDeptEmail = currentDepartment?.contact_email || user?.email || '';

  // Sync department email input only when the user isn't actively editing it
  useEffect(() => {
    if (!deptEmailDirty && savedDeptEmail) {
      setDeptEmailInput(savedDeptEmail);
    }
  }, [savedDeptEmail, deptEmailDirty]);

  // Reset dirty state if the department itself changes
  useEffect(() => {
    setDeptEmailDirty(false);
    setDeptEmailError(null);
    setDeptEmailSuccess(null);
  }, [effectiveDeptId]);

  // Single lifecycle cleanup for preview blob URLs (prevents leaks and double-revokes)
  useEffect(() => {
    return () => {
      if (afterPhotoPreview) URL.revokeObjectURL(afterPhotoPreview);
    };
  }, [afterPhotoPreview]);

  const contextQuery = useQuery({
    queryKey: ['department', 'context', effectiveDeptId],
    queryFn: () => fetchDepartmentContext(effectiveDeptId || undefined),
    enabled: Boolean(effectiveDeptId),
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const dashboardQuery = useQuery({
    queryKey: ['department', 'dashboard', effectiveDeptId, dashboardDays],
    queryFn: () => fetchDepartmentDashboard(dashboardDays, effectiveDeptId || undefined),
    enabled: (view === 'workspace' || view === 'analytics') && Boolean(effectiveDeptId),
    staleTime: 60_000,
    placeholderData: (previous) => previous,
    retry: 1,
  });

  const geoQuery = useQuery({
    queryKey: ['department', 'geo', effectiveDeptId, geoDays],
    queryFn: () => fetchDepartmentGeo(geoDays, effectiveDeptId || undefined),
    enabled: view === 'geo' && Boolean(effectiveDeptId),
    staleTime: 60_000,
    placeholderData: (previous) => previous,
    retry: 1,
  });

  const workOrdersQuery = useQuery({
    queryKey: ['department', 'workorders', effectiveDeptId],
    queryFn: () => fetchDepartmentWorkOrders(effectiveDeptId || undefined),
    enabled: (view === 'work-orders' || view === 'geo') && Boolean(effectiveDeptId),
    staleTime: 60_000,
    placeholderData: (previous) => previous,
    retry: 1,
  });

  // Live SSE auto-refresh listener across all department queries (debounced to prevent bursts)
  useEffect(() => {
    let timer: number | null = null;
    const onSse = () => {
      if (timer !== null) return;
      timer = window.setTimeout(() => {
        timer = null;
        void queryClient.invalidateQueries({ queryKey: ['department', 'workorders'] });
        void queryClient.invalidateQueries({ queryKey: ['department', 'dashboard'] });
        void queryClient.invalidateQueries({ queryKey: ['department', 'geo'] });
        void queryClient.invalidateQueries({ queryKey: ['department', 'detail'] });
      }, 1500);
    };
    window.addEventListener('v2f:sse', onSse);
    return () => {
      window.removeEventListener('v2f:sse', onSse);
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [queryClient]);

  // Batch translate dynamic summaries & locations when language switches
  useEffect(() => {
    const rows = workOrdersQuery.data ?? [];
    if (lang === 'en' || rows.length === 0) return;
    const strings = Array.from(
      new Set(
        rows
          .flatMap((r) => [
            r.summary_en,
            r.category,
            r.subcategory,
            r.location,
            r.dispute_reason ?? '',
          ])
          .filter((s): s is string => typeof s === 'string' && s.trim().length > 0),
      ),
    );
    if (strings.length > 0) {
      void translateTexts(strings, lang);
    }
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
            item.workorder_id === updated.workorder_id ||
            (Boolean(updated.ticket_id) && item.ticket_id === updated.ticket_id)
              ? { ...item, ...updated }
              : item,
          ),
      );
      toast.success(`Work order ${updated.workorder_id} updated to ${updated.status}`);
      void queryClient.invalidateQueries({ queryKey: ['department', 'workorders'] });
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
            item.workorder_id === updated.workorder_id ||
            (Boolean(updated.ticket_id) && item.ticket_id === updated.ticket_id)
              ? { ...item, ...updated }
              : item,
          ),
      );
      toast.success(`Work order ${updated.workorder_id} marked resolved`);
      void queryClient.invalidateQueries({ queryKey: ['department', 'workorders'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'dashboard'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'geo'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'detail'] });
      setResolveOrder(null);
      setAfterPhotoFile(null);
      setAfterPhotoPreview(null);
      setPhotoError(null);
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
        throw new Error('Department ID is unavailable for this account.');
      }
      return updateDepartmentEmail(effectiveDeptId, newEmail);
    },
    onSuccess: (res) => {
      updateDepartmentEmailLocal(res.contact_email);
      setDeptEmailInput(res.contact_email);
      setDeptEmailDirty(false);
      setDeptEmailError(null);
      setDeptEmailSuccess(res.message);
      void queryClient.invalidateQueries({ queryKey: ['directory', 'departments'] });
      void queryClient.invalidateQueries({ queryKey: ['department', 'context'] });
      toast.success(res.message);
    },
    onError: (err) => {
      const msg = getApiErrorMessage(err, 'Unable to update department email');
      setDeptEmailSuccess(null);
      setDeptEmailError(msg);
      toast.error(msg);
    },
  });

  const handlePhotoSelect = (file: File | null) => {
    setPhotoError(null);
    if (!file) {
      setAfterPhotoFile(null);
      setAfterPhotoPreview(null);
      return;
    }
    const mime = (file.type || '').toLowerCase();
    if (mime && !ALLOWED_PHOTO_TYPES.has(mime)) {
      setAfterPhotoFile(null);
      setAfterPhotoPreview(null);
      setPhotoError('Unsupported image format. Please choose a JPEG, PNG, or WebP photo.');
      return;
    }
    setAfterPhotoFile(file);
    setAfterPhotoPreview(URL.createObjectURL(file));
  };

  const openResolveModal = (wo: WorkOrder) => {
    resolveMutation.reset();
    setResolveOrder(wo);
    setResolutionNote('');
    setPhotoError(null);
    setAfterPhotoFile(null);
    setAfterPhotoPreview(null);
  };

  const closeResolveModal = () => {
    resolveMutation.reset();
    setResolveOrder(null);
    setResolutionNote('');
    setPhotoError(null);
    setAfterPhotoFile(null);
    setAfterPhotoPreview(null);
  };

  const workOrders = workOrdersQuery.data ?? [];

  // Keep open inspection modal synced with latest work order fields while retaining newly returned fields
  const liveInspectOrder = useMemo(() => {
    if (!inspectOrder) return null;
    const fresh = workOrders.find((w) => w.workorder_id === inspectOrder.workorder_id);
    if (!fresh) return inspectOrder;
    return {
      ...inspectOrder,
      ...fresh,
      after_photo_url: fresh.after_photo_url || inspectOrder.after_photo_url,
      ai_photo_check: fresh.ai_photo_check ?? inspectOrder.ai_photo_check,
    };
  }, [inspectOrder, workOrders]);

  const filterCounts = useMemo(() => {
    let pendingAccept = 0;
    let inProgress = 0;
    let atRisk = 0;
    let disputed = 0;
    let resolved = 0;

    for (const wo of workOrders) {
      if (isPendingAccept(wo)) pendingAccept += 1;
      if (isInProgressStatus(wo)) inProgress += 1;
      if (getWorkOrderSla(wo, nowMs).atRisk) atRisk += 1;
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
    if (categoryFilter !== 'ALL') {
      set.add(categoryFilter);
    }
    return Array.from(set).sort();
  }, [contextQuery.data?.categories, workOrders, categoryFilter]);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = workOrders.filter((wo) => {
      if (filter === 'PENDING_ACCEPT' && !isPendingAccept(wo)) return false;
      if (filter === 'IN_PROGRESS' && !isInProgressStatus(wo)) return false;
      if (filter === 'DISPUTED' && !wo.is_disputed) return false;
      if (filter === 'RESOLVED' && !isResolvedStatus(wo)) return false;
      if (filter === 'AT_RISK' && !getWorkOrderSla(wo, nowMs).atRisk) return false;
      if (categoryFilter !== 'ALL' && wo.subcategory !== categoryFilter) return false;
      if (q) {
        const hay = [
          wo.workorder_id ?? '',
          wo.ticket_id ?? '',
          wo.category ?? '',
          wo.subcategory ?? '',
          wo.summary_en ?? '',
          wo.location ?? '',
          wo.locality ?? '',
          wo.taluka ?? '',
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    return sortGrievanceItems(list, sortBy, {
      date: (wo) => wo.ticket_created_at || wo.created_at,
      priority: (wo) => wo.priority_score,
      sla: (wo) => wo.sla_deadline,
    });
  }, [workOrders, filter, categoryFilter, search, nowMs, sortBy]);

  const activeSelectedOrder = useMemo(() => {
    if (view !== 'work-orders') return null;
    if (selectedTicketId) {
      const found = filteredOrders.find((wo) => wo.ticket_id === selectedTicketId);
      if (found) return found;
    }
    return filteredOrders[0] ?? null;
  }, [view, selectedTicketId, filteredOrders]);

  const activeSelectedSla = useMemo(
    () => (activeSelectedOrder ? getWorkOrderSla(activeSelectedOrder, nowMs) : null),
    [activeSelectedOrder, nowMs],
  );

  const detailQuery = useQuery({
    queryKey: ['department', 'detail', activeSelectedOrder?.ticket_id],
    queryFn: () => fetchDepartmentGrievanceDetail(activeSelectedOrder!.ticket_id),
    enabled: view === 'work-orders' && Boolean(activeSelectedOrder?.ticket_id),
    staleTime: 15_000,
    retry: 1,
  });

  const handleSelectTicketFromFollowup = (ticketId: string) => {
    setSelectedTicketId(ticketId);
    const inFiltered = filteredOrders.some((wo) => wo.ticket_id === ticketId);
    if (!inFiltered) {
      const inAll = workOrders.some((wo) => wo.ticket_id === ticketId);
      if (inAll) {
        setFilter('ALL');
        setCategoryFilter('ALL');
        setSearch('');
      }
    }
  };

  const handleSubmitDeptEmail = (e: React.FormEvent) => {
    e.preventDefault();
    setDeptEmailSuccess(null);
    const trimmed = deptEmailInput.trim();
    if (!effectiveDeptId) {
      setDeptEmailError('No department ID is linked to this account.');
      return;
    }
    if (!EMAIL_PATTERN.test(trimmed)) {
      setDeptEmailError('Enter a valid email address.');
      return;
    }
    if (trimmed.toLowerCase() === savedDeptEmail.trim().toLowerCase()) {
      setDeptEmailError('This email address is already saved for the department.');
      return;
    }
    setDeptEmailError(null);
    emailUpdateMutation.mutate(trimmed);
  };

  const handleQuickPasswordReset = async () => {
    const targetEmail = (user?.email || currentDepartment?.contact_email || '').trim();
    if (!targetEmail) {
      toast.error('No authenticated account email available');
      return;
    }
    setSendingReset(true);
    try {
      const res = await forgotPassword(targetEmail);
      toast.success(res.message || `Password reset email sent to ${targetEmail}`);
      setSecurityModalOpen(true);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to dispatch password reset email'));
    } finally {
      setSendingReset(false);
    }
  };

  const missingDepartmentLink = !effectiveDeptId && !departmentsQuery.isLoading;
  const contextBannerError = missingDepartmentLink
    ? departmentsQuery.isError
      ? getApiErrorMessage(departmentsQuery.error, 'Unable to resolve department directory.')
      : 'This account is not linked to a department ID. Contact your administrator to link your department profile.'
    : contextQuery.isError
      ? getApiErrorMessage(contextQuery.error, 'Unable to load department context and permissions.')
      : null;

  const canUpdateDeptEmail =
    contextQuery.data?.permissions?.can_update_department_email !== false;

  const trimmedEmailInput = deptEmailInput.trim();
  const isEmailUnchanged =
    Boolean(savedDeptEmail) &&
    trimmedEmailInput.toLowerCase() === savedDeptEmail.trim().toLowerCase();

  const inspectExtraAttachments = useMemo(() => {
    if (!liveInspectOrder) return [];
    const seen = new Set<string>(
      [liveInspectOrder.before_photo_url, liveInspectOrder.after_photo_url].filter(
        (u): u is string => Boolean(u),
      ),
    );
    return (liveInspectOrder.attachments ?? []).filter((att) => {
      if (!att || !att.url || seen.has(att.url)) return false;
      seen.add(att.url);
      return true;
    });
  }, [liveInspectOrder]);

  const inspectSla = liveInspectOrder ? getWorkOrderSla(liveInspectOrder, nowMs) : null;

  return (
    <div className="flex flex-col gap-5">
      {/* Clean Hairline Page Header */}
      <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-line min-h-[56px]">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-[22px] lg:text-[24px] font-semibold leading-8 text-ink tracking-[-0.015em]">
              {trTitle}
            </h1>
            {effectiveDeptId ? <StatusChip label={effectiveDeptId} tone="neutral" /> : null}
          </div>
          <p className="text-[13px] mt-0.5 text-muted truncate">
            <Tr text={effectiveDeptName} />
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap shrink-0">
          {view !== 'account' ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void departmentsQuery.refetch();
                if (effectiveDeptId) {
                  void workOrdersQuery.refetch();
                  void contextQuery.refetch();
                }
                if ((view === 'workspace' || view === 'analytics') && effectiveDeptId) {
                  void dashboardQuery.refetch();
                }
                if (view === 'geo' && effectiveDeptId) {
                  void geoQuery.refetch();
                }
                if (view === 'work-orders' && activeSelectedOrder) {
                  void detailQuery.refetch();
                }
              }}
              loading={
                departmentsQuery.isFetching ||
                contextQuery.isFetching ||
                workOrdersQuery.isFetching ||
                dashboardQuery.isFetching ||
                geoQuery.isFetching ||
                detailQuery.isFetching
              }
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
            >
              <Tr text="Refresh" />
            </Button>
          ) : null}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSecurityModalOpen(true)}
            icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
          >
            <Tr text="Account security" />
          </Button>
        </div>
      </header>

      {/* Honest Department Context / Directory Error Banner */}
      {contextBannerError ? (
        <div
          role="alert"
          className="rounded-[10px] border border-block/30 bg-block-bg px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5 min-w-0">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-block" strokeWidth={1.75} aria-hidden="true" />
            <div className="min-w-0">
              <div className="text-[13px] font-semibold text-ink">
                <Tr
                  text={
                    missingDepartmentLink
                      ? 'Department context unavailable'
                      : 'Unable to load department context'
                  }
                />
              </div>
              <p className="text-[12px] text-muted mt-0.5 break-words">{contextBannerError}</p>
            </div>
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              void departmentsQuery.refetch();
              if (effectiveDeptId) void contextQuery.refetch();
            }}
            icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
          >
            <Tr text="Retry" />
          </Button>
        </div>
      ) : null}

      <HumanInterventionAlert linkToCase={false} />
      <MyTasks />

      {/* Page 1: Department Overview */}
      {view === 'workspace' ? (
        <DepartmentOverviewSection
          context={contextQuery.data}
          dashboard={dashboardQuery.data}
          isLoading={dashboardQuery.isLoading || (!effectiveDeptId && departmentsQuery.isLoading)}
          isError={dashboardQuery.isError}
          errorText={dashboardQuery.isError ? getApiErrorMessage(dashboardQuery.error) : undefined}
          days={dashboardDays}
          onChangeDays={setDashboardDays}
          onRetry={() => void dashboardQuery.refetch()}
        />
      ) : null}

      {/* Page 3: Geo Intelligence & Operations */}
      {view === 'geo' ? (
        <Suspense fallback={<SkeletonCard lines={4} />}>
          <DepartmentGeoSection
            geo={geoQuery.data}
            isLoading={geoQuery.isLoading || (!effectiveDeptId && departmentsQuery.isLoading)}
            isError={geoQuery.isError}
            errorText={geoQuery.isError ? getApiErrorMessage(geoQuery.error) : undefined}
            days={geoDays}
            onChangeDays={setGeoDays}
            onRetry={() => void geoQuery.refetch()}
            workOrders={workOrders}
            pendingWorkorderId={
              statusMutation.isPending ? statusMutation.variables?.workorderId : null
            }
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
            onResolveOrder={openResolveModal}
            onInspectOrder={(wo) => setInspectOrder(wo)}
          />
        </Suspense>
      ) : null}

      {/* Page 4: Analytics, SLA & Reports */}
      {view === 'analytics' ? (
        <Suspense fallback={<SkeletonCard lines={4} />}>
          <DepartmentAnalyticsSection
            context={contextQuery.data}
            dashboard={dashboardQuery.data}
            isLoading={dashboardQuery.isLoading || (!effectiveDeptId && departmentsQuery.isLoading)}
            isError={dashboardQuery.isError}
            errorText={dashboardQuery.isError ? getApiErrorMessage(dashboardQuery.error) : undefined}
            days={dashboardDays}
            effectiveDeptId={effectiveDeptId}
            onChangeDays={setDashboardDays}
            onRetry={() => void dashboardQuery.refetch()}
          />
        </Suspense>
      ) : null}

      {/* Page 2: Grievance Management & Case View (split layout on desktop) */}
      {view === 'work-orders' ? (
        <>
          {/* Clean Hairline Filter & Search Strip */}
          <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3 pb-3 border-b border-line">
            <div className="flex items-center gap-1.5 flex-wrap" role="group" aria-label="Filter work orders by status">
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
                    className={`h-8 px-3 rounded-[6px] text-[12px] font-semibold border tabular-nums transition-colors duration-120 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      active
                        ? 'bg-accent text-on-accent border-accent'
                        : 'bg-surface text-muted border-line hover:text-ink hover:bg-raised'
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

              <CompactSortSelect
                compact
                value={sortBy}
                onChange={setSortBy}
                ariaLabel="Sort work orders"
              />

              <div className="w-full sm:w-56">
                <Input
                  placeholder={trSearchPlaceholder}
                  aria-label={trSearchPlaceholder}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
                />
              </div>
            </div>
          </div>

          {/* Split Desktop Grid: Queue Table (left) + Contextual Case Details & AI Panel (right) */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            <div className="xl:col-span-8 flex flex-col gap-4 min-w-0">
              {workOrdersQuery.isLoading || (!effectiveDeptId && departmentsQuery.isLoading) ? (
                <div className="grid grid-cols-1 gap-4">
                  <SkeletonCard lines={3} />
                  <SkeletonCard lines={3} />
                </div>
              ) : workOrdersQuery.isError ? (
                <Card>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="flex items-start gap-2.5">
                      <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5 text-block" strokeWidth={1.75} aria-hidden="true" />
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
                      onClick={() => void workOrdersQuery.refetch()}
                      icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
                    >
                      <Tr text="Retry" />
                    </Button>
                  </div>
                </Card>
              ) : !effectiveDeptId ? (
                <Card>
                  <div className="py-8 text-center flex flex-col items-center gap-2">
                    <ClipboardCheck className="w-7 h-7 text-muted" strokeWidth={1.75} aria-hidden="true" />
                    <p className="text-[14px] font-semibold text-ink">
                      <Tr text="Department queue unavailable" />
                    </p>
                    <p className="text-[13px] text-muted max-w-[360px]">
                      <Tr text="No department ID is linked to this account." />
                    </p>
                  </div>
                </Card>
              ) : filteredOrders.length === 0 ? (
                <Card>
                  <div className="py-8 text-center flex flex-col items-center gap-2.5">
                    <ClipboardCheck className="w-7 h-7 text-muted" strokeWidth={1.75} aria-hidden="true" />
                    <p className="text-[14px] font-semibold text-ink">
                      <Tr text="No work orders match the current filter" />
                    </p>
                    <p className="text-[13px] text-muted">
                      <Tr text="Switch filters or refresh to check for newly assigned civic work orders" />
                    </p>
                    {(filter !== 'ALL' || categoryFilter !== 'ALL' || search.trim() !== '') &&
                    workOrders.length > 0 ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setFilter('ALL');
                          setCategoryFilter('ALL');
                          setSearch('');
                        }}
                      >
                        <Tr text="Clear filters" />
                      </Button>
                    ) : null}
                  </div>
                </Card>
              ) : (
                <>
                  {/* Desktop & Tablet Table (>= 768px) — compact 4-column layout with zero horizontal clipping */}
                  <Card padding="none" className="hidden md:block overflow-hidden">
                    <div className="w-full overflow-x-auto">
                      <table className="w-full table-fixed text-left border-collapse">
                        <thead className="sticky top-0 z-10 bg-raised">
                          <tr className="h-9 bg-raised border-b border-line text-[11.5px] font-semibold text-muted">
                            <th className="px-3.5 w-[44%]"><Tr text="Grievance & Location" /></th>
                            <th className="px-3 w-[23%]"><Tr text="Priority & SLA" /></th>
                            <th className="px-3 w-[15%]"><Tr text="Status" /></th>
                            <th className="px-3 text-right w-[18%]"><Tr text="Actions" /></th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                          {filteredOrders.map((wo) => {
                            const sla = getWorkOrderSla(wo, nowMs);
                            const pendingAccept = isPendingAccept(wo);
                            const resolved = isResolvedStatus(wo);
                            const canProgress = canProgressStatus(wo);
                            const isSelected = activeSelectedOrder?.ticket_id === wo.ticket_id;
                            const isMutatingThis =
                              statusMutation.isPending &&
                              statusMutation.variables?.workorderId === wo.workorder_id;
                            const showSeparateWoId =
                              Boolean(wo.workorder_id) && wo.workorder_id !== wo.ticket_id;
                            const locationLabel =
                              wo.location ||
                              [wo.locality, wo.taluka].filter(Boolean).join(', ') ||
                              'Location not provided';

                            return (
                              <tr
                                key={wo.workorder_id}
                                onClick={() => setSelectedTicketId(wo.ticket_id)}
                                className={`transition-colors duration-120 cursor-pointer ${getRowAccentBorder(
                                  wo,
                                  sla,
                                  isSelected,
                                  resolved,
                                )}`}
                              >
                                <td className="px-3.5 py-3 align-top min-w-0">
                                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 mb-1">
                                    <span className="font-mono-code text-[12.5px] font-semibold text-ink break-all">
                                      {wo.ticket_id}
                                    </span>
                                    {showSeparateWoId ? (
                                      <span className="font-mono-code text-[11px] text-muted break-all">
                                        {wo.workorder_id}
                                      </span>
                                    ) : null}
                                  </div>
                                  <WorkOrderSummaryText wo={wo} />
                                  <div className="inline-flex items-start gap-1 text-[11.5px] mt-1.5 text-muted max-w-full">
                                    <MapPin
                                      className="w-3 h-3 shrink-0 mt-0.5"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                    <span className="break-words min-w-0">{locationLabel}</span>
                                  </div>
                                </td>

                                <td className="px-3 py-3 align-top">
                                  <div className="flex flex-col items-start gap-1.5">
                                    <div className="flex items-center gap-1.5 flex-wrap">
                                      <span className="font-mono-code text-[13px] font-semibold tabular-nums text-ink">
                                        {wo.priority_score}
                                      </span>
                                      <StatusChip label={wo.priority_band} />
                                    </div>
                                    <StatusChip
                                      label={sla.text}
                                      tone={sla.tone}
                                      icon={<Clock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
                                    />
                                  </div>
                                </td>

                                <td className="px-3 py-3 align-top">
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
                                  className="px-3 py-3 align-top text-right"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <div className="flex flex-col items-stretch gap-1.5">
                                    {pendingAccept ? (
                                      <Button
                                        size="sm"
                                        variant="primary"
                                        className="w-full justify-center"
                                        title="Accept Work Order"
                                        loading={isMutatingThis}
                                        disabled={isMutatingThis}
                                        onClick={() =>
                                          statusMutation.mutate({
                                            workorderId: wo.workorder_id,
                                            status: 'ACCEPTED',
                                            reason: 'Accepted by department officer',
                                          })
                                        }
                                        icon={<CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                                      >
                                        <Tr text="Accept" />
                                      </Button>
                                    ) : null}

                                    {canProgress ? (
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        className="w-full justify-center"
                                        title="Mark In Progress"
                                        loading={isMutatingThis}
                                        disabled={isMutatingThis}
                                        onClick={() =>
                                          statusMutation.mutate({
                                            workorderId: wo.workorder_id,
                                            status: 'IN_PROGRESS',
                                            reason: 'Field crew dispatched',
                                          })
                                        }
                                        icon={<Play className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                                      >
                                        <Tr text="In Progress" />
                                      </Button>
                                    ) : null}

                                    {!resolved ? (
                                      <Button
                                        size="sm"
                                        variant="secondary"
                                        className="w-full justify-center"
                                        title="Upload After-Photo & Resolve"
                                        onClick={() => openResolveModal(wo)}
                                        icon={<Camera className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
                                      >
                                        <Tr text="Resolve" />
                                      </Button>
                                    ) : null}

                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      className="w-full justify-center"
                                      onClick={() => setInspectOrder(wo)}
                                      icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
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
                      const canProgress = canProgressStatus(wo);
                      const isSelected = activeSelectedOrder?.ticket_id === wo.ticket_id;
                      const isMutatingThis =
                        statusMutation.isPending &&
                        statusMutation.variables?.workorderId === wo.workorder_id;
                      const locationLabel =
                        wo.location ||
                        [wo.locality, wo.taluka].filter(Boolean).join(', ') ||
                        'Location not provided';

                      return (
                        <Card
                          key={wo.workorder_id}
                          onClick={() => setSelectedTicketId(wo.ticket_id)}
                          className={`cursor-pointer transition-colors duration-120 ${getRowAccentBorder(
                            wo,
                            sla,
                            isSelected,
                            resolved,
                          )}`}
                        >
                          <div className="flex flex-col gap-3">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <div className="font-mono-code text-[13px] font-semibold text-ink truncate">
                                  {wo.workorder_id}
                                </div>
                                <div className="font-mono-code text-[12px] text-muted truncate">
                                  {wo.ticket_id}
                                </div>
                              </div>
                              <StatusChip label={wo.status} />
                            </div>

                            <WorkOrderSummaryText wo={wo} />

                            <div className="inline-flex items-center gap-1 text-[12px] text-muted">
                              <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                              <span className="break-words">{locationLabel}</span>
                            </div>

                            <div className="flex flex-wrap items-center gap-2 text-[12px]">
                              <StatusChip label={`${wo.priority_score} ${wo.priority_band}`} />
                              <StatusChip label={sla.text} tone={sla.tone} />
                              {wo.is_disputed ? <StatusChip label="Disputed" tone="danger" /> : null}
                            </div>

                            <div
                              className="flex flex-col gap-2 pt-2 border-t border-line"
                              onClick={(e) => e.stopPropagation()}
                            >
                              {pendingAccept ? (
                                <Button
                                  variant="primary"
                                  loading={isMutatingThis}
                                  disabled={isMutatingThis}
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
                                  loading={isMutatingThis}
                                  disabled={isMutatingThis}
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
                                  onClick={() => openResolveModal(wo)}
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
            <div className="xl:col-span-4 min-w-0">
              <DepartmentCaseSidePanel
                selectedOrder={activeSelectedOrder}
                detail={detailQuery.data}
                isLoading={detailQuery.isLoading}
                isError={detailQuery.isError}
                errorText={detailQuery.isError ? getApiErrorMessage(detailQuery.error) : undefined}
                onRetry={() => void detailQuery.refetch()}
                onOpenFullModal={(wo) => setInspectOrder(wo)}
                slaLabel={activeSelectedSla?.text ?? ''}
                slaTone={activeSelectedSla?.tone ?? 'neutral'}
              />
            </div>
          </div>

          <Suspense fallback={<SkeletonCard lines={2} />}>
            <HumanFollowupSection
              departmentId={effectiveDeptId}
              onSelectTicket={handleSelectTicketFromFollowup}
            />
          </Suspense>
        </>
      ) : null}

      {/* Inline Department Email Update & Password Reset Section (on Workspace & Account views) */}
      {view === 'workspace' || view === 'account' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <Card className="lg:col-span-7">
            <div className="flex flex-col gap-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink">
                    <Tr text="Department directory & contact email" />
                  </h2>
                  <p className="text-[13px] mt-0.5 text-muted">
                    <Tr text="Update the operational email address used for work-order dispatches and verification" />
                  </p>
                </div>
                <Building2 className="w-5 h-5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
              </div>

              {currentDepartment ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 py-3 border-y border-line text-[13px]">
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Department" />
                    </div>
                    <div className="font-semibold mt-0.5 text-ink">
                      {currentDepartment.department_id} · {currentDepartment.department_name}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Webhook target" />
                    </div>
                    <div className="font-mono-code text-[12px] mt-0.5 text-ink">
                      {currentDepartment.mock_webhook_id || <Tr text="Configured" />}
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Jurisdiction" />
                    </div>
                    <div className="mt-0.5 text-ink">
                      {currentDepartment.jurisdiction_mapping || currentDepartment.jurisdiction_type}
                    </div>
                  </div>
                </div>
              ) : null}

              {!canUpdateDeptEmail ? (
                <div
                  role="status"
                  className="rounded-[8px] border border-ask/30 bg-ask-bg px-3 py-2 text-[12px] text-ask"
                >
                  <Tr text="Only authorized administrators can update the department directory email." />
                </div>
              ) : null}

              <form onSubmit={handleSubmitDeptEmail} noValidate className="flex flex-col gap-3">
                <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                  <div className="flex-1 min-w-0">
                    <Input
                      label={trDeptEmailLabel}
                      type="email"
                      value={deptEmailInput}
                      disabled={!canUpdateDeptEmail || !effectiveDeptId}
                      onChange={(e) => {
                        setDeptEmailDirty(true);
                        setDeptEmailInput(e.target.value);
                        if (deptEmailError) setDeptEmailError(null);
                        if (deptEmailSuccess) setDeptEmailSuccess(null);
                      }}
                      placeholder="dept.officer@example.org"
                      leftIcon={<Mail className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
                      error={deptEmailError ?? undefined}
                      required
                    />
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={
                      !canUpdateDeptEmail ||
                      !effectiveDeptId ||
                      !trimmedEmailInput ||
                      isEmailUnchanged
                    }
                    loading={emailUpdateMutation.isPending}
                    icon={<Mail className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
                  >
                    <Tr text="Update department email" />
                  </Button>
                </div>

                {deptEmailSuccess ? (
                  <div
                    role="status"
                    className="flex items-start gap-2 rounded-[8px] border border-allow/25 bg-allow-bg px-3 py-2 text-[12px] text-allow"
                  >
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                    <span>{deptEmailSuccess}</span>
                  </div>
                ) : null}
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
                  <KeyRound className="w-5 h-5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
                </div>
                <p className="text-[13px] mt-1 text-muted">
                  <Tr text="Trigger a password reset email via Brevo to your authenticated account email or manage security credentials." />
                </p>
                {user?.email ? (
                  <p className="text-[12px] font-mono-code text-ink mt-2 truncate">
                    {user.email}
                  </p>
                ) : null}
              </div>

              <div className="flex flex-col gap-2.5">
                <Button
                  variant="secondary"
                  loading={sendingReset}
                  disabled={!user?.email && !currentDepartment?.contact_email}
                  onClick={handleQuickPasswordReset}
                  icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
                >
                  <Tr text="Send Brevo password reset email" />
                </Button>
                <Button variant="ghost" onClick={() => setSecurityModalOpen(true)}>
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
        onClose={closeResolveModal}
        title={trResolveTitle}
        subtitle={
          resolveOrder ? `${resolveOrder.workorder_id} · ${resolveOrder.ticket_id}` : undefined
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
            {resolveMutation.isError ? (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-[8px] border border-block/30 bg-block-bg px-3 py-2.5 text-[13px] text-block"
              >
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                <span>{getApiErrorMessage(resolveMutation.error, 'Unable to resolve work order')}</span>
              </div>
            ) : null}

            <div
              className={
                resolveOrder.before_photo_url
                  ? 'grid grid-cols-1 sm:grid-cols-2 gap-4'
                  : 'grid grid-cols-1 gap-4'
              }
            >
              {resolveOrder.before_photo_url ? (
                <div className="flex flex-col gap-1.5">
                  <span className="text-[12px] font-semibold text-muted">
                    <Tr text="Before photo" />
                  </span>
                  <AuthenticatedMediaImage
                    src={resolveOrder.before_photo_url}
                    alt="Before repair"
                    className="w-full aspect-[4/3]"
                  />
                </div>
              ) : null}

              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-muted">
                    <Tr text="After photo (visual verification)" />
                  </span>
                  {afterPhotoFile ? (
                    <button
                      type="button"
                      onClick={() => handlePhotoSelect(null)}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-block hover:opacity-80 cursor-pointer"
                    >
                      <Trash2 className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
                      <Tr text="Remove" />
                    </button>
                  ) : null}
                </div>
                <label className="w-full min-h-[180px] rounded-[10px] flex flex-col items-center justify-center gap-2 p-4 text-center cursor-pointer border border-dashed border-line bg-raised hover:bg-surface transition-colors duration-120">
                  {afterPhotoPreview ? (
                    <img
                      src={afterPhotoPreview}
                      alt="After repair preview"
                      className="w-full max-h-[260px] object-cover rounded-[8px]"
                    />
                  ) : (
                    <>
                      <Upload className="w-5 h-5 text-muted" strokeWidth={1.75} aria-hidden="true" />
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
                    onChange={(e) => {
                      handlePhotoSelect(e.target.files?.[0] ?? null);
                      e.target.value = '';
                    }}
                  />
                </label>
                {photoError ? (
                  <p role="alert" className="text-[12px] text-block">
                    {photoError}
                  </p>
                ) : null}
              </div>
            </div>

            <Textarea
              label={trResolveNotes}
              placeholder={trResolvePh}
              value={resolutionNote}
              onChange={(e) => setResolutionNote(e.target.value)}
              required
            />

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
              <Button variant="secondary" onClick={closeResolveModal}>
                <Tr text="Cancel" />
              </Button>
              <Button
                type="submit"
                variant="primary"
                loading={resolveMutation.isPending}
                icon={<CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />}
              >
                <Tr text="Submit resolution" />
              </Button>
            </div>
          </form>
        ) : null}
      </Modal>

      {/* Work Order Inspection Modal */}
      <Modal
        open={Boolean(liveInspectOrder)}
        onClose={() => setInspectOrder(null)}
        title={liveInspectOrder ? `${liveInspectOrder.workorder_id} Details` : 'Work Order Details'}
        subtitle={liveInspectOrder ? `Ticket ${liveInspectOrder.ticket_id}` : undefined}
        size="lg"
      >
        {liveInspectOrder && inspectSla ? (
          <div className="flex flex-col divide-y divide-line">
            <div className="pb-4 flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatusChip label={liveInspectOrder.status} />
                <StatusChip
                  label={`${liveInspectOrder.priority_score} ${liveInspectOrder.priority_band}`}
                />
                <StatusChip label={inspectSla.text} tone={inspectSla.tone} />
                {liveInspectOrder.is_disputed ? (
                  <StatusChip label="Disputed" tone="danger" />
                ) : null}
                {isProtectedOrder(liveInspectOrder) ? (
                  <StatusChip
                    label="Protected"
                    tone="warning"
                    icon={<Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
                  />
                ) : null}
              </div>

              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="text-[12px] font-semibold text-muted">
                  {liveInspectOrder.category}
                  {liveInspectOrder.subcategory ? ` · ${liveInspectOrder.subcategory}` : ''}
                </span>
                <UnverifiedAiBadge />
              </div>
              <p className="text-[14px] leading-6 text-ink">{liveInspectOrder.summary_en}</p>
              {liveInspectOrder.summary_original ? (
                <p className="text-[13px] text-muted">
                  <Tr text="Original" /> ({liveInspectOrder.original_lang ?? 'source'}):{' '}
                  {liveInspectOrder.summary_original}
                </p>
              ) : null}
            </div>

            {/* Location & Locality Details */}
            <div className="py-4 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
                  <MapPin className="w-3.5 h-3.5 text-muted" aria-hidden="true" />
                  <Tr text="Location & locality" />
                </span>
              </div>
              {liveInspectOrder.location ||
              liveInspectOrder.locality ||
              liveInspectOrder.taluka ||
              (liveInspectOrder.latitude != null && liveInspectOrder.longitude != null) ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[13px]">
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Location" />
                    </div>
                    <div className="text-ink mt-0.5">
                      {liveInspectOrder.location || 'Not provided'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Locality" />
                    </div>
                    <div className="text-ink mt-0.5">
                      {liveInspectOrder.locality || 'Not provided'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Taluka" />
                    </div>
                    <div className="text-ink mt-0.5">
                      {liveInspectOrder.taluka || 'Not provided'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="GPS coordinates" />
                    </div>
                    <div className="text-ink mt-0.5 font-mono-code text-[12px]">
                      {liveInspectOrder.latitude != null && liveInspectOrder.longitude != null ? (
                        <a
                          href={`https://www.openstreetmap.org/?mlat=${liveInspectOrder.latitude}&mlon=${liveInspectOrder.longitude}#map=16/${liveInspectOrder.latitude}/${liveInspectOrder.longitude}`}
                          target="_blank"
                          rel="noreferrer"
                          className="underline decoration-dotted hover:opacity-80"
                        >
                          {liveInspectOrder.latitude.toFixed(5)},{' '}
                          {liveInspectOrder.longitude.toFixed(5)}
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
              {liveInspectOrder.location_id && liveInspectOrder.location_id !== 'UNKNOWN' ? (
                <div className="text-[11px] font-mono-code text-muted">
                  <Tr text="Location ID" />: {liveInspectOrder.location_id}
                </div>
              ) : null}
            </div>

            {/* Query & Case Details */}
            <div className="py-4 flex flex-col gap-3">
              <div className="text-[12px] font-semibold text-ink">
                <Tr text="Query & case details" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[13px]">
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="Department" />
                  </div>
                  <div className="text-ink mt-0.5">
                    {liveInspectOrder.department_id} · {liveInspectOrder.department_name}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="Assignee" />
                  </div>
                  <div className="text-ink mt-0.5">
                    {liveInspectOrder.assignee_name || liveInspectOrder.assignee_id || 'Unassigned'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="Urgency" />
                  </div>
                  <div className="text-ink mt-0.5">
                    {liveInspectOrder.urgency || liveInspectOrder.priority_band}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="Reporter" />
                  </div>
                  <div className="text-ink mt-0.5 font-mono-code text-[12px]">
                    {liveInspectOrder.citizen_pseudonym || 'Anonymous'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="SLA deadline" />
                  </div>
                  <div className="text-ink mt-0.5 tabular-nums">
                    {isResolvedStatus(liveInspectOrder)
                      ? liveInspectOrder.sla_deadline
                        ? `Completed (target: ${formatIstTimestamp(liveInspectOrder.sla_deadline)})`
                        : 'Completed'
                      : liveInspectOrder.sla_deadline
                        ? `${formatIstTimestamp(liveInspectOrder.sla_deadline)} (${liveInspectOrder.sla_days ?? '—'}d)`
                        : liveInspectOrder.sla_days != null
                          ? `${liveInspectOrder.sla_days}d`
                          : 'No deadline'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-muted">
                    <Tr text="Submitted" />
                  </div>
                  <div className="text-ink mt-0.5 tabular-nums">
                    {formatIstTimestamp(
                      liveInspectOrder.ticket_created_at || liveInspectOrder.created_at || null,
                    )}
                  </div>
                </div>
                {liveInspectOrder.incident_id ? (
                  <div>
                    <div className="text-[11px] font-medium text-muted">
                      <Tr text="Incident ID" />
                    </div>
                    <div className="text-ink mt-0.5 font-mono-code text-[12px]">
                      {liveInspectOrder.incident_id}
                    </div>
                  </div>
                ) : null}
              </div>
              {liveInspectOrder.priority_rationale ? (
                <p className="text-[12px] text-muted">
                  <Tr text="Priority rationale" />: {liveInspectOrder.priority_rationale}
                </p>
              ) : null}
              {liveInspectOrder.resolution_note ? (
                <p className="text-[12px] text-muted">
                  <Tr text="Routing & work order note" />: {liveInspectOrder.resolution_note}
                </p>
              ) : null}
            </div>

            {liveInspectOrder.is_disputed && liveInspectOrder.dispute_reason ? (
              <div className="py-4">
                <div className="rounded-[8px] p-3 text-[13px] bg-block-bg text-block border border-block/25">
                  <div className="font-semibold">
                    <Tr text="Citizen dispute reason" />
                  </div>
                  <p className="mt-1">{liveInspectOrder.dispute_reason}</p>
                </div>
              </div>
            ) : null}

            {liveInspectOrder.before_photo_url ||
            liveInspectOrder.after_photo_url ||
            inspectExtraAttachments.length > 0 ? (
              <div className="py-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
                {liveInspectOrder.before_photo_url ? (
                  <div className="flex flex-col gap-1.5">
                    <div className="text-[12px] font-semibold text-muted">
                      <Tr text="Before photo" />
                    </div>
                    <AuthenticatedMediaImage
                      src={liveInspectOrder.before_photo_url}
                      alt="Before repair"
                      className="w-full aspect-[4/3]"
                    />
                  </div>
                ) : null}
                {liveInspectOrder.after_photo_url ? (
                  <div className="flex flex-col gap-1.5">
                    <div className="text-[12px] font-semibold text-muted">
                      <Tr text="After photo" />
                    </div>
                    <AuthenticatedMediaImage
                      src={liveInspectOrder.after_photo_url}
                      alt="After repair"
                      className="w-full aspect-[4/3]"
                    />
                  </div>
                ) : null}
                {inspectExtraAttachments.map((att) => (
                  <div key={att.att_id || att.url} className="flex flex-col gap-1.5">
                    <div className="text-[12px] font-semibold text-muted truncate">
                      {att.filename || 'Attachment'}
                    </div>
                    <AuthenticatedMediaImage
                      src={att.thumbnail_url || att.url}
                      alt={att.filename || 'Attachment'}
                      className="w-full aspect-[4/3]"
                    />
                  </div>
                ))}
              </div>
            ) : null}

            {liveInspectOrder.ai_photo_check ? (
              <div className="py-4 flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-[13px] font-semibold text-ink">
                    <Tr text="AI check (unverified)" />
                  </span>
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatusChip
                      label={`Appears resolved: ${liveInspectOrder.ai_photo_check.appears_resolved || 'unclear'}`}
                      tone={
                        liveInspectOrder.ai_photo_check.appears_resolved === 'yes'
                          ? 'success'
                          : liveInspectOrder.ai_photo_check.appears_resolved === 'no'
                            ? 'danger'
                            : 'warning'
                      }
                    />
                    <UnverifiedAiBadge />
                  </div>
                </div>
                <p className="text-[13px] text-ink">
                  {liveInspectOrder.ai_photo_check.observations || 'No observations recorded.'}
                </p>
                <div className="font-mono-code text-[12px] text-muted tabular-nums">
                  <Tr text="Confidence" />:{' '}
                  {typeof liveInspectOrder.ai_photo_check.confidence === 'number' &&
                  Number.isFinite(liveInspectOrder.ai_photo_check.confidence)
                    ? liveInspectOrder.ai_photo_check.confidence.toFixed(2)
                    : '—'}
                </div>
              </div>
            ) : null}

            <div className="flex justify-end pt-4">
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
