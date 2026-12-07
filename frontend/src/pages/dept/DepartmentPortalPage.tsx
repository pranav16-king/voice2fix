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
import { AccountSecurityModal } from '../auth/AccountSecurityModal';

export interface DepartmentPortalPageProps {
  view?: 'workspace' | 'work-orders' | 'account';
}

type QueueFilter = 'ALL' | 'PENDING_ACCEPT' | 'IN_PROGRESS' | 'AT_RISK' | 'DISPUTED' | 'RESOLVED';

function formatSlaCountdown(
  slaDeadline: string | null | undefined,
  nowMs: number,
): { text: string; tone: 'danger' | 'warning' | 'info' | 'neutral'; atRisk: boolean } {
  if (!slaDeadline) {
    return { text: 'No deadline', tone: 'neutral', atRisk: false };
  }
  const target = new Date(slaDeadline).getTime();
  if (Number.isNaN(target)) {
    return { text: 'Unknown', tone: 'neutral', atRisk: false };
  }
  const diffMs = target - nowMs;
  const absMins = Math.floor(Math.abs(diffMs) / 60_000);
  const days = Math.floor(absMins / (60 * 24));
  const hours = Math.floor((absMins % (60 * 24)) / 60);
  const mins = absMins % 60;

  const formatted =
    days > 0 ? `${days}d ${hours}h` : hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;

  if (diffMs < 0) {
    return { text: `Overdue ${formatted}`, tone: 'danger', atRisk: true };
  }
  if (diffMs <= 24 * 60 * 60 * 1000) {
    return { text: `${formatted} left`, tone: 'warning', atRisk: true };
  }
  return { text: `${formatted} left`, tone: 'info', atRisk: false };
}

function isPendingAccept(wo: WorkOrder): boolean {
  const s = wo.status.toUpperCase();
  return s === 'OPEN' || s === 'PENDING' || s === 'ASSIGNED';
}

function isResolvedStatus(wo: WorkOrder): boolean {
  const s = wo.status.toUpperCase();
  return s === 'RESOLVED' || s === 'COMPLETED';
}

const WorkOrderSummaryText: React.FC<{ wo: WorkOrder }> = ({ wo }) => {
  const translatedSummary = useTr(wo.summary_en);
  const translatedCat = useTr(wo.category);
  const translatedSubcat = useTr(wo.subcategory);

  return (
    <div className="flex flex-col gap-1 min-w-0">
      <div className="text-[12px] font-semibold" style={{ color: 'var(--primary-text)' }}>
        {translatedCat}
        {translatedSubcat ? ` · ${translatedSubcat}` : ''}
      </div>
      <p className="text-[13px] leading-5 line-clamp-2" style={{ color: 'var(--text)' }}>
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
  const [search, setSearch] = useState('');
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
        ? 'Work Orders'
        : 'Department Workspace',
  );
  const trAssignedKpi = useTr('Assigned Work Orders');
  const trInProgressKpi = useTr('In Progress');
  const trSlaRiskKpi = useTr('SLA At-Risk');
  const trDisputedKpi = useTr('Disputed / Reopened');
  const trSearchPlaceholder = useTr('Search ticket, summary, location');
  const trResolveTitle = useTr('Upload After-Photo & Resolve');
  const trResolveNotes = useTr('Resolution notes');
  const trResolvePh = useTr('Describe the field work completed, materials used, or verification status');
  const trDeptEmailLabel = useTr('Department contact email');

  // Tick SLA countdown every 60 seconds
  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60_000);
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

  const workOrdersQuery = useQuery({
    queryKey: ['department', 'workorders', effectiveDeptId],
    queryFn: () => fetchDepartmentWorkOrders(effectiveDeptId || undefined),
    enabled: view !== 'account',
    staleTime: 15_000,
    retry: 1,
  });

  // Live SSE auto-refresh listener
  useEffect(() => {
    const onSse = () => {
      void queryClient.invalidateQueries({ queryKey: ['department', 'workorders'] });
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
      setResolveOrder(null);
      setAfterPhotoFile(null);
      setAfterPhotoPreview(null);
      setResolutionNote('');
      if (updated.ai_photo_check) {
        setInspectOrder(updated);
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

  const kpis = useMemo(() => {
    let activeCount = 0;
    let inProgressCount = 0;
    let atRiskCount = 0;
    let disputedCount = 0;

    for (const wo of workOrders) {
      if (!isResolvedStatus(wo)) activeCount += 1;
      if (wo.status.toUpperCase() === 'IN_PROGRESS') inProgressCount += 1;
      const sla = formatSlaCountdown(wo.sla_deadline, nowMs);
      if (!isResolvedStatus(wo) && sla.atRisk) atRiskCount += 1;
      if (wo.is_disputed) disputedCount += 1;
    }
    return { activeCount, inProgressCount, atRiskCount, disputedCount };
  }, [workOrders, nowMs]);

  const filteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return workOrders.filter((wo) => {
      if (filter === 'PENDING_ACCEPT' && !isPendingAccept(wo)) return false;
      if (filter === 'IN_PROGRESS' && wo.status.toUpperCase() !== 'IN_PROGRESS') return false;
      if (filter === 'DISPUTED' && !wo.is_disputed) return false;
      if (filter === 'RESOLVED' && !isResolvedStatus(wo)) return false;
      if (filter === 'AT_RISK') {
        const sla = formatSlaCountdown(wo.sla_deadline, nowMs);
        if (isResolvedStatus(wo) || !sla.atRisk) return false;
      }
      if (q) {
        const hay = [
          wo.workorder_id,
          wo.ticket_id,
          wo.category,
          wo.subcategory,
          wo.summary_en,
          wo.location,
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [workOrders, filter, search, nowMs]);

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
            <h1 className="text-[22px] lg:text-[24px] font-bold leading-8" style={{ color: 'var(--text)' }}>
              {trTitle}
            </h1>
            {effectiveDeptId ? (
              <StatusChip label={effectiveDeptId} tone="primary" />
            ) : null}
          </div>
          <p className="text-[14px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            <Tr text={effectiveDeptName} />
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {view !== 'account' ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => workOrdersQuery.refetch()}
              loading={workOrdersQuery.isFetching}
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

      {/* KPI Row + Work Orders Table */}
      {view !== 'account' ? (
        <>
          {/* 4 Compact Equal-Height KPI Cards (tabular-nums, no sparklines) */}
          <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 lg:gap-6">
            <Card>
              <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                {trAssignedKpi}
              </div>
              <div
                className="text-[28px] font-semibold leading-none mt-2 tabular-nums"
                style={{ color: 'var(--text)' }}
              >
                {kpis.activeCount}
              </div>
              <div className="text-[12px] mt-2 tabular-nums" style={{ color: 'var(--text-muted)' }}>
                {workOrders.length} <Tr text="total assigned" />
              </div>
            </Card>

            <Card>
              <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                {trInProgressKpi}
              </div>
              <div
                className="text-[28px] font-semibold leading-none mt-2 tabular-nums"
                style={{ color: 'var(--primary-text)' }}
              >
                {kpis.inProgressCount}
              </div>
              <div className="text-[12px] mt-2" style={{ color: 'var(--text-muted)' }}>
                <Tr text="Field execution active" />
              </div>
            </Card>

            <Card>
              <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                {trSlaRiskKpi}
              </div>
              <div
                className="text-[28px] font-semibold leading-none mt-2 tabular-nums"
                style={{ color: kpis.atRiskCount > 0 ? 'var(--warning)' : 'var(--text)' }}
              >
                {kpis.atRiskCount}
              </div>
              <div className="text-[12px] mt-2" style={{ color: 'var(--text-muted)' }}>
                <Tr text="Due within 24h or overdue" />
              </div>
            </Card>

            <Card>
              <div className="text-[13px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                {trDisputedKpi}
              </div>
              <div
                className="text-[28px] font-semibold leading-none mt-2 tabular-nums"
                style={{ color: kpis.disputedCount > 0 ? 'var(--danger)' : 'var(--text)' }}
              >
                {kpis.disputedCount}
              </div>
              <div className="text-[12px] mt-2" style={{ color: 'var(--text-muted)' }}>
                <Tr text="Citizen disputes requiring review" />
              </div>
            </Card>
          </section>

          {/* Filter & Search Toolbar */}
          <Card padding="sm">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
              <div className="flex items-center gap-1.5 flex-wrap">
                {(
                  [
                    { id: 'ALL', label: 'All' },
                    { id: 'PENDING_ACCEPT', label: 'Pending Accept' },
                    { id: 'IN_PROGRESS', label: 'In Progress' },
                    { id: 'AT_RISK', label: 'SLA At-Risk' },
                    { id: 'DISPUTED', label: 'Disputed' },
                    { id: 'RESOLVED', label: 'Resolved' },
                  ] as Array<{ id: QueueFilter; label: string }>
                ).map((item) => {
                  const active = filter === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setFilter(item.id)}
                      aria-pressed={active}
                      style={{
                        backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                        color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                        border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                      }}
                      className="h-8 px-3 rounded-[8px] text-[12px] font-semibold transition-colors duration-120 cursor-pointer"
                    >
                      <Tr text={item.label} />
                    </button>
                  );
                })}
              </div>

              <div className="w-full lg:w-72">
                <Input
                  placeholder={trSearchPlaceholder}
                  aria-label={trSearchPlaceholder}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
                />
              </div>
            </div>
          </Card>

          {/* Work Orders Data Surface */}
          {workOrdersQuery.isLoading ? (
            <div className="grid grid-cols-1 gap-4">
              <SkeletonCard lines={3} />
              <SkeletonCard lines={3} />
            </div>
          ) : workOrdersQuery.isError ? (
            <Card>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle
                    className="w-5 h-5 shrink-0 mt-0.5"
                    strokeWidth={1.75}
                    style={{ color: 'var(--danger)' }}
                  />
                  <div>
                    <div className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                      <Tr text="Unable to load department work orders" />
                    </div>
                    <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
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
                <ClipboardCheck
                  className="w-8 h-8"
                  strokeWidth={1.75}
                  style={{ color: 'var(--text-muted)' }}
                />
                <p className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                  <Tr text="No work orders match the current filter" />
                </p>
                <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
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
                    <thead>
                      <tr
                        className="h-11 hairline-b text-[12px] font-semibold"
                        style={{
                          backgroundColor: 'var(--surface-alt)',
                          color: 'var(--text-muted)',
                        }}
                      >
                        <th className="px-3 whitespace-nowrap"><Tr text="Work Order / Ticket" /></th>
                        <th className="px-3"><Tr text="Category & Summary" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="Priority" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="SLA Countdown" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="Status" /></th>
                        <th className="px-3 text-right whitespace-nowrap"><Tr text="Actions" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredOrders.map((wo) => {
                        const sla = formatSlaCountdown(wo.sla_deadline, nowMs);
                        const pendingAccept = isPendingAccept(wo);
                        const resolved = isResolvedStatus(wo);
                        const canProgress =
                          wo.status.toUpperCase() === 'ACCEPTED' ||
                          wo.status.toUpperCase() === 'DISPUTED' ||
                          wo.status.toUpperCase() === 'REOPENED';

                        return (
                          <tr
                            key={wo.workorder_id}
                            className="hairline-b last:border-b-0 transition-colors duration-120 hover:bg-[var(--surface-alt)]/50"
                          >
                            <td className="px-3 py-3 align-top whitespace-nowrap">
                              <div
                                className="font-mono-code text-[13px] font-semibold"
                                style={{ color: 'var(--text)' }}
                              >
                                {wo.workorder_id}
                              </div>
                              <div
                                className="font-mono-code text-[12px] mt-0.5"
                                style={{ color: 'var(--text-muted)' }}
                              >
                                {wo.ticket_id}
                              </div>
                            </td>

                            <td className="px-3 py-3 align-top max-w-[300px]">
                              <WorkOrderSummaryText wo={wo} />
                              <div
                                className="inline-flex items-center gap-1 text-[12px] mt-1.5"
                                style={{ color: 'var(--text-muted)' }}
                              >
                                <MapPin
                                  className="w-3.5 h-3.5 shrink-0"
                                  strokeWidth={1.75}
                                />
                                <span>{wo.location}</span>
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
                                tone={resolved ? 'success' : sla.tone}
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

                            <td className="px-3 py-3 align-top whitespace-nowrap text-right">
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

              {/* Mobile Stacked Cards (< 768px, §4.2) */}
              <div className="flex flex-col gap-3 md:hidden">
                {filteredOrders.map((wo) => {
                  const sla = formatSlaCountdown(wo.sla_deadline, nowMs);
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
                            <div className="font-mono-code text-[13px] font-semibold">
                              {wo.workorder_id}
                            </div>
                            <div
                              className="font-mono-code text-[12px]"
                              style={{ color: 'var(--text-muted)' }}
                            >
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
                            tone={resolved ? 'success' : sla.tone}
                          />
                          {wo.is_disputed ? <StatusChip label="Disputed" tone="danger" /> : null}
                        </div>

                        <div className="flex flex-col gap-2 pt-2 hairline-t">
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
        </>
      ) : null}

      {/* Inline Department Email Update & Password Reset Section (on Workspace & Account views) */}
      {view === 'workspace' || view === 'account' ? (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Card className="lg:col-span-7">
            <div className="flex flex-col gap-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-[18px] font-semibold" style={{ color: 'var(--text)' }}>
                    <Tr text="Department directory & contact email" />
                  </h2>
                  <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                    <Tr text="Update the operational email address used for work-order dispatches and Brevo verification" />
                  </p>
                </div>
                <Building2
                  className="w-5 h-5 shrink-0"
                  strokeWidth={1.75}
                  style={{ color: 'var(--primary-text)' }}
                />
              </div>

              {currentDepartment ? (
                <div
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-[12px] p-3.5 text-[13px]"
                  style={{
                    backgroundColor: 'var(--surface-alt)',
                    border: '1px solid var(--border)',
                  }}
                >
                  <div>
                    <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                      <Tr text="Department" />
                    </div>
                    <div className="font-semibold mt-0.5">
                      {currentDepartment.department_id} · {currentDepartment.department_name}
                    </div>
                  </div>
                  <div>
                    <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                      <Tr text="Webhook target" />
                    </div>
                    <div className="font-mono-code text-[12px] mt-0.5">
                      {currentDepartment.mock_webhook_id || <Tr text="Configured" />}
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                      <Tr text="Jurisdiction" />
                    </div>
                    <div className="mt-0.5">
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
                  <h2 className="text-[18px] font-semibold" style={{ color: 'var(--text)' }}>
                    <Tr text="Password & Brevo verification" />
                  </h2>
                  <KeyRound
                    className="w-5 h-5 shrink-0"
                    strokeWidth={1.75}
                    style={{ color: 'var(--primary-text)' }}
                  />
                </div>
                <p className="text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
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
                  <span className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                    <Tr text="Before photo" />
                  </span>
                  <img
                    src={resolveOrder.before_photo_url}
                    alt="Before repair"
                    loading="lazy"
                    className="w-full aspect-[4/3] object-cover rounded-[12px] hairline"
                  />
                </div>
              ) : null}

              <div className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                  <Tr text="After photo (visual verification)" />
                </span>
                <label
                  className="w-full min-h-[180px] rounded-[12px] flex flex-col items-center justify-center gap-2 p-5 text-center cursor-pointer transition-colors duration-120 hover:bg-[var(--surface-alt)]"
                  style={{
                    border: '1px dashed var(--border)',
                    backgroundColor: 'var(--surface-alt)',
                  }}
                >
                  {afterPhotoPreview ? (
                    <img
                      src={afterPhotoPreview}
                      alt="After repair preview"
                      className="w-full max-h-[260px] object-cover rounded-[8px]"
                    />
                  ) : (
                    <>
                      <Upload className="w-6 h-6" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
                      <span className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                        <Tr text="Select after photo (JPEG / PNG / WebP)" />
                      </span>
                      <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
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
                label={formatSlaCountdown(inspectOrder.sla_deadline, nowMs).text}
                tone={formatSlaCountdown(inspectOrder.sla_deadline, nowMs).tone}
              />
              {inspectOrder.is_disputed ? <StatusChip label="Disputed" tone="danger" /> : null}
            </div>

            <div
              className="rounded-[12px] p-4 flex flex-col gap-2"
              style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
            >
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                  {inspectOrder.category}
                  {inspectOrder.subcategory ? ` · ${inspectOrder.subcategory}` : ''}
                </span>
                <UnverifiedAiBadge />
              </div>
              <p className="text-[14px] leading-6">{inspectOrder.summary_en}</p>
              {inspectOrder.summary_original ? (
                <p className="text-[13px] pt-2 hairline-t" style={{ color: 'var(--text-muted)' }}>
                  Original ({inspectOrder.original_lang ?? 'source'}): {inspectOrder.summary_original}
                </p>
              ) : null}
            </div>

            {inspectOrder.is_disputed && inspectOrder.dispute_reason ? (
              <div
                className="rounded-[12px] p-3.5 text-[13px]"
                style={{ backgroundColor: 'var(--danger-bg)', color: 'var(--danger)' }}
              >
                <div className="font-semibold">Citizen dispute reason</div>
                <p className="mt-1">{inspectOrder.dispute_reason}</p>
              </div>
            ) : null}

            {inspectOrder.before_photo_url || inspectOrder.after_photo_url ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {inspectOrder.before_photo_url ? (
                  <div>
                    <div className="text-[12px] font-semibold mb-1.5" style={{ color: 'var(--text-muted)' }}>
                      Before photo
                    </div>
                    <img
                      src={inspectOrder.before_photo_url}
                      alt="Before"
                      loading="lazy"
                      className="w-full aspect-[4/3] object-cover rounded-[12px] hairline"
                    />
                  </div>
                ) : null}
                {inspectOrder.after_photo_url ? (
                  <div>
                    <div className="text-[12px] font-semibold mb-1.5" style={{ color: 'var(--text-muted)' }}>
                      After photo
                    </div>
                    <img
                      src={inspectOrder.after_photo_url}
                      alt="After"
                      loading="lazy"
                      className="w-full aspect-[4/3] object-cover rounded-[12px] hairline"
                    />
                  </div>
                ) : null}
              </div>
            ) : null}

            {inspectOrder.ai_photo_check ? (
              <div
                className="rounded-[12px] p-3.5 flex flex-col gap-2"
                style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-[13px] font-semibold"><Tr text="AI check (unverified)" /></span>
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
                <p className="text-[13px]" style={{ color: 'var(--text)' }}>
                  {inspectOrder.ai_photo_check.observations}
                </p>
                <div className="font-mono-code text-[12px]" style={{ color: 'var(--text-muted)' }}>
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
