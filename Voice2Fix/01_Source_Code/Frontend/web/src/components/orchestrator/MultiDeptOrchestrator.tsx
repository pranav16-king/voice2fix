import React, { useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FilePlus2,
  GitBranch,
  History,
  Layers,
  Lock,
  Network,
  Paperclip,
  Play,
  Plus,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import { getApiErrorMessage } from '../../api/client';
import { fetchDepartments } from '../../api/department';
import {
  addGrievanceIssue,
  analyzeTicketImages,
  applyOrchestrationPolicy,
  fetchDepartmentOfficers,
  getPolicyHistory,
  rollbackOrchestrationPolicy,
  approveRouting,
  closeGrievance,
  getOrchestration,
  getOrchestrationPolicy,
  previewOrchestrationPolicy,
  reopenWorkOrder,
  simulateOrchestration,
  updateWorkOrderStatus,
  uploadWorkOrderEvidence,
  verifyWorkOrder,
  assignWorkOrder,
  type CollectedAttachment,
  type PolicyApplyResult,
  type PolicyPreviewResult,
  type SimulationResult,
  type WorkOrder,
  type WorkOrderDependency,
  type WorkOrderEvidence,
} from '../../api/orchestrator';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { ErrorBanner } from '../cmd/CommandPrimitives';
import { AuthImage } from '../evidence/shared';
import { AfterComparisonBlock, BeforeAnalysisBlock } from '../evidence/VisionAnalysisBlocks';
import { PolicyFieldBuilder } from './PolicyFieldBuilder';
import { Button, Card, SkeletonCard, StatusChip, type StatusTone } from '../ui/Primitives';

type TabKey = 'work-orders' | 'dependencies' | 'policy' | 'history';

type WorkOrderActionMode =
  | null
  | 'evidence'
  | 'reject'
  | 'reopen'
  | 'waive'
  | 'assign';

export interface MultiDeptOrchestratorProps {
  ticketId: string;
  onChanged?: () => void;
}

const EVIDENCE_TYPES = [
  'PHOTO',
  'BEFORE_PHOTO',
  'AFTER_PHOTO',
  'DOCUMENT',
  'IMAGE',
  'VIDEO',
  'REPORT',
  'INSPECTION',
] as const;

const CLOSED_ORCH_STATUSES = new Set(['CLOSED', 'RESOLVED', 'CANCELLED']);
const STARTABLE_WO_STATUSES = new Set(['READY', 'OPEN', 'REOPENED', 'ASSIGNED']);
const SUBMITTABLE_WO_STATUSES = new Set(['IN_PROGRESS', 'READY', 'REOPENED']);
const VERIFIABLE_WO_STATUSES = new Set(['PENDING_VERIFICATION']);
const REOPENABLE_WO_STATUSES = new Set(['VERIFIED', 'COMPLETED', 'CLOSED', 'REJECTED']);
const WAIVABLE_WO_STATUSES = new Set([
  'BLOCKED',
  'READY',
  'ASSIGNED',
  'IN_PROGRESS',
  'PENDING_VERIFICATION',
  'REOPENED',
]);
const SIMULATABLE_STATUSES = new Set(['READY', 'OPEN', 'IN_PROGRESS', 'REOPENED', 'ASSIGNED']);

function humanize(raw?: string | null): string {
  if (!raw) return '—';
  const cleaned = raw.replace(/_/g, ' ').trim().toLowerCase();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : '—';
}

function safeHttpUrl(raw?: string | null): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (trimmed.startsWith('/api/media/') && !trimmed.includes('..')) {
    return trimmed;
  }
  try {
    const u = new URL(trimmed);
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.toString() : null;
  } catch {
    return null;
  }
}

function mapStatusTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (['VERIFIED', 'COMPLETED', 'CLOSED', 'RESOLVED', 'READY_TO_CLOSE', 'APPROVED'].includes(s)) {
    return 'success';
  }
  if (['BREACHED', 'REJECTED', 'FAILED', 'CANCELLED', 'HANDOFF_LOOP_DETECTED'].includes(s)) {
    return 'danger';
  }
  if (
    [
      'PENDING_VERIFICATION',
      'AWAITING_VERIFICATION',
      'AWAITING_APPROVAL',
      'REVIEW_REQUIRED',
      'REOPENED',
      'AT_RISK',
      'PENDING',
      'PARTIALLY_COMPLETED',
    ].includes(s)
  ) {
    return 'warning';
  }
  if (['IN_PROGRESS', 'READY', 'ASSIGNED', 'OPEN', 'SUBMITTED'].includes(s)) {
    return 'info';
  }
  return 'neutral';
}

function slaVisuals(wo: WorkOrder): { barClass: string; textClass: string; label: string } {
  const esc = (wo.escalation_level ?? '').toUpperCase();
  const pct = Math.max(0, Number.isFinite(wo.pct_elapsed) ? wo.pct_elapsed : 0);
  const rem = Number.isFinite(wo.remaining_hours) ? wo.remaining_hours : 0;
  const elapsed = Number.isFinite(wo.elapsed_hours) ? wo.elapsed_hours : 0;
  const total = Number.isFinite(wo.sla_hours) ? wo.sla_hours : 0;
  const remLabel =
    rem < 0 ? `${Math.abs(rem).toFixed(1)}h overdue` : `${rem.toFixed(1)}h remaining`;
  const label = `${remLabel} · ${elapsed.toFixed(1)}h / ${total.toFixed(1)}h`;

  if (esc === 'BREACHED' || rem < 0 || pct >= 100) {
    return { barClass: 'bg-block', textClass: 'text-block', label };
  }
  if (esc === 'L2_90' || esc === 'L1_75' || pct >= 75) {
    return { barClass: 'bg-ask', textClass: 'text-ask', label };
  }
  return { barClass: 'bg-allow', textClass: 'text-muted', label };
}

function computeDagLayers(
  workOrders: WorkOrder[],
  dependencies: WorkOrderDependency[],
): WorkOrder[][] {
  if (workOrders.length === 0) return [];
  const byId = new Map(workOrders.map((wo) => [wo.work_order_id, wo]));
  const inDegree = new Map<string, number>();
  const adj = new Map<string, string[]>();
  const depth = new Map<string, number>();

  for (const wo of workOrders) {
    inDegree.set(wo.work_order_id, 0);
    adj.set(wo.work_order_id, []);
    depth.set(wo.work_order_id, 0);
  }

  for (const dep of dependencies) {
    if (!byId.has(dep.predecessor_id) || !byId.has(dep.successor_id)) continue;
    if (dep.predecessor_id === dep.successor_id) continue;
    adj.get(dep.predecessor_id)!.push(dep.successor_id);
    inDegree.set(dep.successor_id, (inDegree.get(dep.successor_id) ?? 0) + 1);
  }

  const queue: string[] = [];
  for (const [id, deg] of inDegree.entries()) {
    if (deg === 0) queue.push(id);
  }

  const visited = new Set<string>();
  while (queue.length > 0) {
    const cur = queue.shift()!;
    visited.add(cur);
    const curDepth = depth.get(cur) ?? 0;
    for (const next of adj.get(cur) ?? []) {
      const nextDepth = Math.max(depth.get(next) ?? 0, curDepth + 1);
      depth.set(next, nextDepth);
      const rem = (inDegree.get(next) ?? 1) - 1;
      inDegree.set(next, rem);
      if (rem === 0) queue.push(next);
    }
  }

  // Place any nodes participating in a cycle at the end so nothing is dropped.
  let maxDepth = 0;
  for (const d of depth.values()) {
    if (d > maxDepth) maxDepth = d;
  }
  for (const wo of workOrders) {
    if (!visited.has(wo.work_order_id)) {
      depth.set(wo.work_order_id, maxDepth + 1);
    }
  }

  const layers = new Map<number, WorkOrder[]>();
  for (const wo of workOrders) {
    const d = depth.get(wo.work_order_id) ?? 0;
    const list = layers.get(d) ?? [];
    list.push(wo);
    layers.set(d, list);
  }

  return Array.from(layers.entries())
    .sort(([a], [b]) => a - b)
    .map(([, list]) => list);
}

export const MultiDeptOrchestrator: React.FC<MultiDeptOrchestratorProps> = ({
  ticketId,
  onChanged,
}) => {
  const { user } = useAuthStore();
  const cache = useQueryClient();

  const [tab, setTab] = useState<TabKey>('work-orders');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [actionMessage, setActionMessage] = useState('');

  // Header action states
  const [showApproveForm, setShowApproveForm] = useState(false);
  const [approveNote, setApproveNote] = useState('');
  const [showCloseForm, setShowCloseForm] = useState(false);
  const [closeResolution, setCloseResolution] = useState('');
  const [closeNote, setCloseNote] = useState('');

  // Add issue form state
  const [showAddIssue, setShowAddIssue] = useState(false);
  const [issueCategory, setIssueCategory] = useState('');
  const [issueDescription, setIssueDescription] = useState('');
  const [issueSlaHours, setIssueSlaHours] = useState('48');
  const [issueMandatory, setIssueMandatory] = useState(true);
  const [issueSensitive, setIssueSensitive] = useState(false);
  const [issueDependsOn, setIssueDependsOn] = useState<string[]>([]);

  // Per-WO action state
  const [expandedEvidenceId, setExpandedEvidenceId] = useState<string | null>(null);
  const [activeWoAction, setActiveWoAction] = useState<{
    woId: string;
    mode: WorkOrderActionMode;
  }>({ woId: '', mode: null });
  const [evidenceType, setEvidenceType] = useState<string>('PHOTO');
  const [evidenceUrl, setEvidenceUrl] = useState('');
  const [evidenceNotes, setEvidenceNotes] = useState('');
  const [reasonText, setReasonText] = useState('');
  const [assignUserId, setAssignUserId] = useState('');
  const [assignDeptId, setAssignDeptId] = useState('');
  const [assignNote, setAssignNote] = useState('');

  // Simulation state (never called automatically on mount)
  const [simulatedDoneIds, setSimulatedDoneIds] = useState<string[]>([]);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [simBusy, setSimBusy] = useState(false);
  const [simError, setSimError] = useState('');

  // Policy tab state
  const [policyDraft, setPolicyDraft] = useState('');
  const [policyDraftDirty, setPolicyDraftDirty] = useState(false);
  const [policyNote, setPolicyNote] = useState('');
  const [policyError, setPolicyError] = useState('');
  const [policyPreview, setPolicyPreview] = useState<PolicyPreviewResult | null>(null);
  const [policyApplyResult, setPolicyApplyResult] = useState<PolicyApplyResult | null>(null);
  const [policyBusy, setPolicyBusy] = useState(false);

  const orchKey = ['orchestration', ticketId, user?.id, user?.role] as const;
  const query = useQuery({
    queryKey: orchKey,
    queryFn: ({ signal }) => getOrchestration(ticketId, signal),
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: false,
  });

  const policyQuery = useQuery({
    queryKey: ['orchestration-policy', user?.id, user?.role],
    queryFn: ({ signal }) => getOrchestrationPolicy(signal),
    enabled: tab === 'policy',
    retry: false,
  });

  const historyQuery = useQuery({
    queryKey: ['orchestration-policy-history', user?.id, user?.role],
    queryFn: ({ signal }) => getPolicyHistory(signal),
    enabled: tab === 'policy',
    retry: false,
  });

  const isAssignOpen = activeWoAction.mode === 'assign';
  const departmentsQuery = useQuery({
    queryKey: ['orchestrator-departments'],
    queryFn: () => fetchDepartments(),
    enabled: isAssignOpen,
    staleTime: 60_000,
    retry: false,
  });

  const officersQuery = useQuery({
    queryKey: ['orchestrator-officers', assignDeptId],
    queryFn: ({ signal }) => fetchDepartmentOfficers(assignDeptId, signal),
    enabled: isAssignOpen && Boolean(assignDeptId),
    staleTime: 30_000,
    retry: false,
  });

  const [analyzingImages, setAnalyzingImages] = useState(false);

  const policyObject = useMemo(() => {
    const raw = policyQuery.data;
    if (!raw) return null;
    if (raw.policy && typeof raw.policy === 'object' && !Array.isArray(raw.policy)) {
      return raw.policy;
    }
    return raw as Record<string, unknown>;
  }, [policyQuery.data]);

  useEffect(() => {
    if (policyObject && !policyDraftDirty) {
      setPolicyDraft(JSON.stringify(policyObject, null, 2));
    }
  }, [policyObject, policyDraftDirty]);

  const data = query.data;
  const hasWorkOrders = Array.isArray(data?.work_orders) && data.work_orders.length > 0;
  const isMulti = data?.grievance_type === 'MULTI_DEPARTMENT';

  const evidenceByWo = useMemo(() => {
    const map = new Map<string, WorkOrderEvidence[]>();
    for (const ev of data?.evidence ?? []) {
      const list = map.get(ev.work_order_id) ?? [];
      list.push(ev);
      map.set(ev.work_order_id, list);
    }
    return map;
  }, [data?.evidence]);

  const collectedAttachments = useMemo(
    () => (Array.isArray(data?.attachments) ? data.attachments : []),
    [data?.attachments],
  );

  const attachmentsByWo = useMemo(() => {
    const map = new Map<string, CollectedAttachment[]>();
    const wos = Array.isArray(data?.work_orders) ? data.work_orders : [];
    const woIds = new Set(wos.map((w) => w.work_order_id));
    const fallbackWoId =
      wos.find((w) => w.department_id === data?.lead_department_id)?.work_order_id ??
      wos[0]?.work_order_id ??
      '';
    for (const att of collectedAttachments) {
      const targetId = att.work_order_id && woIds.has(att.work_order_id) ? att.work_order_id : fallbackWoId;
      if (!targetId) continue;
      const list = map.get(targetId) ?? [];
      list.push(att);
      map.set(targetId, list);
    }
    return map;
  }, [collectedAttachments, data?.lead_department_id, data?.work_orders]);

  const woById = useMemo(
    () => new Map((data?.work_orders ?? []).map((wo) => [wo.work_order_id, wo])),
    [data?.work_orders],
  );

  const dagLayers = useMemo(
    () => computeDagLayers(data?.work_orders ?? [], data?.dependencies ?? []),
    [data?.work_orders, data?.dependencies],
  );

  if (query.error) {
    return (
      <Card>
        <ErrorBanner
          message={getApiErrorMessage(query.error, 'Unable to load multi-department orchestration details')}
          onRetry={() => void query.refetch()}
        />
      </Card>
    );
  }
  if (!data || (!hasWorkOrders && !isMulti)) return null;

  const role = user?.role ?? '';
  const isAdmin = role === 'admin';
  const isSenior = isAdmin || role === 'supervisor';
  const isVerifier = isSenior || role === 'sensitive_cell';
  const isAlreadyClosed = CLOSED_ORCH_STATUSES.has((data.orchestration_status ?? '').toUpperCase());

  const workOrders = Array.isArray(data.work_orders) ? data.work_orders : [];
  const dependencies = Array.isArray(data.dependencies) ? data.dependencies : [];
  const history = Array.isArray(data.history) ? data.history : [];
  const closureBlockers = Array.isArray(data.closure_blockers) ? data.closure_blockers : [];
  const missingFields = Array.isArray(data.missing_information?.missing_fields)
    ? data.missing_information.missing_fields
    : [];
  const missingQuestions = Array.isArray(data.missing_information?.questions)
    ? data.missing_information.questions
    : [];

  const progressClamped = Math.min(100, Math.max(0, Math.round(data.progress_pct ?? 0)));

  const resetWoAction = () => {
    setActiveWoAction({ woId: '', mode: null });
    setEvidenceType('PHOTO');
    setEvidenceUrl('');
    setEvidenceNotes('');
    setReasonText('');
    setAssignUserId('');
    setAssignDeptId('');
    setAssignNote('');
  };

  const refreshAll = async () => {
    await cache.invalidateQueries({ queryKey: orchKey });
    await cache.invalidateQueries({ queryKey: ['tasks', ticketId] });
    onChanged?.();
  };

  const handleAnalyzeImages = async () => {
    setAnalyzingImages(true);
    setActionError('');
    try {
      const res = await analyzeTicketImages(ticketId);
      if (res.vision_offline) {
        toast.warning('Photo analysis service is temporarily unavailable; saved basic image details.');
      } else {
        const parts = [
          res.before_analyzed ? `${res.before_analyzed_count ?? 1} citizen photo(s)` : '',
          res.after_analyzed ? 'work comparison' : '',
        ].filter(Boolean);
        toast.success(`AI analysis updated (${parts.join(' + ') || 'images checked'}).`);
      }
      await refreshAll();
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Could not analyze attached images.');
      setActionError(msg);
      toast.error(msg);
    } finally {
      setAnalyzingImages(false);
    }
  };

  const runAction = async (fn: () => Promise<unknown>, successMsg: string, onSuccess?: () => void) => {
    setBusy(true);
    setActionError('');
    setActionMessage('');
    try {
      await fn();
      setActionMessage(successMsg);
      onSuccess?.();
      await refreshAll();
    } catch (err) {
      setActionError(getApiErrorMessage(err, 'The orchestration action could not be completed'));
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateComplete = async (workOrderId: string) => {
    const nextIds = Array.from(new Set([...simulatedDoneIds, workOrderId]));
    setSimBusy(true);
    setSimError('');
    try {
      const result = await simulateOrchestration(ticketId, nextIds);
      setSimulatedDoneIds(nextIds);
      setSimulation(result);
    } catch (err) {
      setSimError(getApiErrorMessage(err, 'Simulation failed'));
    } finally {
      setSimBusy(false);
    }
  };

  const handleResetSimulation = () => {
    setSimulatedDoneIds([]);
    setSimulation(null);
    setSimError('');
  };

  const parsePolicyDraft = (): Record<string, unknown> | null => {
    try {
      const parsed: unknown = JSON.parse(policyDraft);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setPolicyError('Policy JSON must be an object.');
        return null;
      }
      setPolicyError('');
      return parsed as Record<string, unknown>;
    } catch {
      setPolicyError(
        'The policy format is invalid. Please check your commas, quotes, and brackets.',
      );
      return null;
    }
  };

  const nextPolicyVersion = () => {
    const current = String(policyObject?.policy_version ?? '');
    const number = Number(/^v(\d+)/i.exec(current)?.[1]);
    return Number.isFinite(number) ? `V${number + 1}` : null;
  };

  const handleRollbackPolicy = async () => {
    if (!window.confirm('Restore the previous policy as a new version?')) return;
    setPolicyBusy(true);
    try {
      setPolicyApplyResult(await rollbackOrchestrationPolicy(policyNote.trim() || undefined));
      setPolicyPreview(null);
      setPolicyError('');
      setPolicyDraftDirty(false);
      await cache.invalidateQueries({ queryKey: ['orchestration-policy'] });
      await cache.invalidateQueries({ queryKey: ['orchestration-policy-history'] });
      await refreshAll();
    } catch (err) {
      setPolicyError(getApiErrorMessage(err, 'Policy rollback failed'));
    } finally {
      setPolicyBusy(false);
    }
  };

  const handlePreviewPolicy = async () => {
    const parsed = parsePolicyDraft();
    if (!parsed) return;
    setPolicyBusy(true);
    setPolicyApplyResult(null);
    try {
      const res = await previewOrchestrationPolicy(parsed);
      setPolicyPreview(res);
    } catch (err) {
      setPolicyError(getApiErrorMessage(err, 'Policy preview failed'));
      setPolicyPreview(null);
    } finally {
      setPolicyBusy(false);
    }
  };

  const handleApplyPolicy = async () => {
    const parsed = parsePolicyDraft();
    if (!parsed) return;
    setPolicyBusy(true);
    try {
      const res = await applyOrchestrationPolicy(parsed, policyNote.trim() || undefined);
      setPolicyApplyResult(res);
      setPolicyPreview(null);
      setPolicyNote('');
      setPolicyDraftDirty(false);
      await cache.invalidateQueries({ queryKey: ['orchestration-policy'] });
      await cache.invalidateQueries({ queryKey: ['orchestration-policy-history'] });
      await refreshAll();
    } catch (err) {
      setPolicyError(getApiErrorMessage(err, 'Policy apply failed'));
    } finally {
      setPolicyBusy(false);
    }
  };

  const simulatedTasks =
    simulation?.tasks ??
    workOrders.map((wo) => ({
      work_order_id: wo.work_order_id,
      title: `${wo.department} · ${humanize(wo.task_type)}`,
      department: wo.department,
      task_type: wo.task_type,
      simulated_status: wo.status,
      waiting_for: (wo.blocked_by ?? []).map(
        (b) => `${b.department} (${humanize(b.task_type)})`,
      ),
    }));

  const simProgress = Math.min(
    100,
    Math.max(0, Math.round(simulation?.progress_pct ?? data.progress_pct ?? 0)),
  );
  const simParentStatus = simulation?.parent_status ?? data.orchestration_status;

  const tabs: Array<{ key: TabKey; label: string; count?: number; icon: React.ReactNode }> = [
    {
      key: 'work-orders',
      label: 'Work orders',
      count: workOrders.length,
      icon: <Layers className="w-3.5 h-3.5" aria-hidden="true" />,
    },
    {
      key: 'dependencies',
      label: 'Dependencies',
      count: dependencies.length,
      icon: <GitBranch className="w-3.5 h-3.5" aria-hidden="true" />,
    },
    {
      key: 'policy',
      label: 'Policy',
      icon: <SlidersHorizontal className="w-3.5 h-3.5" aria-hidden="true" />,
    },
    {
      key: 'history',
      label: 'History',
      count: history.length,
      icon: <History className="w-3.5 h-3.5" aria-hidden="true" />,
    },
  ];

  const activePolicyVersion =
    policyQuery.data?.policy_version ?? policyQuery.data?.version ?? data.policy_version ?? '—';

  const affectedCount =
    policyPreview?.affected_work_orders_count ?? policyPreview?.affected_count;
  const unchangedCount =
    policyPreview?.unchanged_work_orders_count ?? policyPreview?.unchanged_count;

  return (
    <section
      className="rounded-[12px] border border-line bg-surface p-4 flex flex-col gap-3"
      aria-label="Multi-department orchestration"
    >
      {/* Header Strip */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="inline-flex items-center gap-2 text-[15px] font-semibold text-ink">
              <Network className="w-4 h-4 text-muted shrink-0" aria-hidden="true" />
              <Tr text="Multi-department orchestration" />
            </h2>
            <span className="inline-flex items-center h-6 px-2 rounded-[6px] border border-line bg-raised text-[11px] font-semibold text-ink font-mono-code">
              {data.grievance_type}
            </span>
            {data.execution_model && data.execution_model !== data.grievance_type && (
              <span className="inline-flex items-center h-6 px-2 rounded-[6px] border border-line bg-raised text-[11px] font-semibold text-muted font-mono-code">
                {data.execution_model}
              </span>
            )}
            <StatusChip
              label={humanize(data.orchestration_status)}
              tone={mapStatusTone(data.orchestration_status)}
            />
            {data.is_sensitive && (
              <StatusChip
                label="Sensitive"
                tone="danger"
                icon={<Lock className="w-3.5 h-3.5" aria-hidden="true" />}
              />
            )}
          </div>
          {data.sla_summary && (
            <p className="text-[12px] text-muted tabular-nums">
              <Tr text="SLA thresholds" />:{' '}
              {Array.isArray(data.sla_summary.thresholds) && data.sla_summary.thresholds.length > 0
                ? data.sla_summary.thresholds.map((t) => `${t}%`).join(' / ')
                : '—'}
              {' · '}
              <Tr text="Pause when blocked" />:{' '}
              {data.sla_summary.pause_sla_when_blocked ? 'Yes' : 'No'}
              {data.sla_summary.breached_count > 0 && (
                <>
                  {' · '}
                  <span className="text-block font-semibold">
                    {data.sla_summary.breached_count} <Tr text="breached" />
                  </span>
                </>
              )}
              {data.sla_summary.at_risk_count > 0 && (
                <>
                  {' · '}
                  <span className="text-ask font-semibold">
                    {data.sla_summary.at_risk_count} <Tr text="at risk" />
                  </span>
                </>
              )}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data.review_required && isSenior && (
            <Button
              size="sm"
              variant="primary"
              disabled={busy}
              icon={<ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />}
              onClick={() => {
                setShowApproveForm((v) => !v);
                setShowCloseForm(false);
              }}
            >
              <Tr text="Approve Routing" />
            </Button>
          )}
          {isVerifier && !isAlreadyClosed && (
            <Button
              size="sm"
              variant={data.can_close ? 'primary' : 'secondary'}
              disabled={busy || !data.can_close}
              title={
                !data.can_close && closureBlockers.length > 0
                  ? closureBlockers.join(' • ')
                  : undefined
              }
              icon={<CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />}
              onClick={() => {
                setShowCloseForm((v) => !v);
                setShowApproveForm(false);
              }}
            >
              <Tr text="Close Grievance" />
            </Button>
          )}
        </div>
      </div>

      {/* Inline Approve Routing confirmation */}
      {showApproveForm && data.review_required && isSenior && (
        <div className="rounded-[8px] border border-line bg-raised/60 p-3 flex flex-col gap-2">
          <p className="text-[12.5px] font-semibold text-ink">
            <Tr text="Confirm multi-department routing approval" />
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              aria-label="Approval note"
              placeholder="Optional routing approval note"
              value={approveNote}
              onChange={(e) => setApproveNote(e.target.value)}
              className="flex-1 min-w-[200px] h-9 px-3 rounded-[8px] border border-line bg-surface text-[13px] text-ink placeholder:text-muted"
            />
            <Button
              size="sm"
              loading={busy}
              onClick={() =>
                void runAction(
                  () => approveRouting(ticketId, approveNote.trim()),
                  'Routing approved.',
                  () => {
                    setApproveNote('');
                    setShowApproveForm(false);
                  },
                )
              }
            >
              <Tr text="Confirm Approval" />
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setShowApproveForm(false)}>
              <Tr text="Cancel" />
            </Button>
          </div>
        </div>
      )}

      {/* Inline Close Grievance confirmation */}
      {showCloseForm && isVerifier && data.can_close && !isAlreadyClosed && (
        <div className="rounded-[8px] border border-line bg-raised/60 p-3 flex flex-col gap-2">
          <p className="text-[12.5px] font-semibold text-ink">
            <Tr text="Close coordinated grievance" />
          </p>
          <textarea
            aria-label="Resolution summary"
            rows={2}
            placeholder="Resolution summary for citizen and audit log"
            value={closeResolution}
            onChange={(e) => setCloseResolution(e.target.value)}
            className="w-full rounded-[8px] border border-line bg-surface p-2.5 text-[13px] text-ink placeholder:text-muted"
          />
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              aria-label="Closure note"
              placeholder="Internal closure note (optional)"
              value={closeNote}
              onChange={(e) => setCloseNote(e.target.value)}
              className="flex-1 min-w-[200px] h-9 px-3 rounded-[8px] border border-line bg-surface text-[13px] text-ink placeholder:text-muted"
            />
            <Button
              size="sm"
              loading={busy}
              onClick={() =>
                void runAction(
                  () =>
                    closeGrievance(ticketId, {
                      ...(closeResolution.trim() ? { resolution_text: closeResolution.trim() } : {}),
                      ...(closeNote.trim() ? { note: closeNote.trim() } : {}),
                    }),
                  'Grievance closed.',
                  () => {
                    setCloseResolution('');
                    setCloseNote('');
                    setShowCloseForm(false);
                  },
                )
              }
            >
              <Tr text="Confirm Close" />
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setShowCloseForm(false)}>
              <Tr text="Cancel" />
            </Button>
          </div>
        </div>
      )}

      {/* Resolution readiness uses only server-verified work-order state. */}
      {!isAlreadyClosed && (
        <section className="rounded-[8px] border border-line bg-raised/40 p-3" aria-label="Resolution readiness checklist">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="m-0 text-sm font-semibold">Resolution readiness</h3>
            <StatusChip label={data.can_close ? 'Ready to close' : 'Requirements pending'} tone={data.can_close ? 'success' : 'warning'} />
          </div>
          <p className="mb-2 mt-1 text-xs text-muted">Each item reflects the live verification state. Staff cannot manually check off an incomplete requirement.</p>
          {workOrders.filter((workOrder) => workOrder.is_mandatory && workOrder.status !== 'CANCELLED').length > 0 ? (
            <ul className="m-0 flex flex-col gap-1.5 p-0 text-sm">
              {workOrders.filter((workOrder) => workOrder.is_mandatory && workOrder.status !== 'CANCELLED').map((workOrder) => {
                const verified = workOrder.status === 'VERIFIED';
                return (
                  <li key={workOrder.work_order_id} className="flex items-start gap-2">
                    {verified
                      ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-allow" aria-label="Verified" />
                      : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-ask" aria-label="Pending verification" />}
                    <span>{workOrder.work_order_id} · {workOrder.department} · {humanize(workOrder.status)}{workOrder.verified_at ? ` · ${formatIstShort(workOrder.verified_at)}` : ''}</span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="m-0 text-sm text-muted">No mandatory department work orders are recorded for this grievance.</p>
          )}
          {closureBlockers.length > 0 && <p className="mb-0 mt-2 text-xs text-muted">Open blockers: {closureBlockers.join(' · ')}</p>}
        </section>
      )}

      {/* KPI Strip */}
      <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 rounded-[10px] border border-line overflow-hidden bg-surface">
        <div className="p-3 border-b sm:border-b lg:border-b-0 border-r border-line">
          <dt className="text-[11px] font-medium text-muted">
            <Tr text="Departments" />
          </dt>
          <dd className="mt-1 text-[16px] font-semibold text-ink tabular-nums">
            {data.departments_count ?? 0}
          </dd>
        </div>
        <div className="p-3 border-b sm:border-b lg:border-b-0 lg:border-r sm:border-r border-line">
          <dt className="text-[11px] font-medium text-muted">
            <Tr text="Work orders" />
          </dt>
          <dd className="mt-1 text-[16px] font-semibold text-ink tabular-nums">
            {data.work_orders_count ?? workOrders.length}
          </dd>
        </div>
        <div className="p-3 border-b sm:border-b lg:border-b-0 border-r lg:border-r sm:border-r-0 border-line">
          <dt className="text-[11px] font-medium text-muted">
            <Tr text="Progress" />
          </dt>
          <dd className="mt-1 flex flex-col gap-1.5">
            <span className="text-[16px] font-semibold text-ink tabular-nums">
              {progressClamped}%
            </span>
            <div className="h-1.5 w-full rounded-full bg-raised overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-200 ${
                  progressClamped >= 100 ? 'bg-allow' : 'bg-accent'
                }`}
                style={{ width: `${progressClamped}%` }}
              />
            </div>
          </dd>
        </div>
        <div className="p-3 border-r border-line">
          <dt className="text-[11px] font-medium text-muted">
            <Tr text="Lead department" />
          </dt>
          <dd className="mt-1 text-[13px] font-semibold text-ink truncate" title={data.lead_department ?? undefined}>
            {data.lead_department || '—'}
          </dd>
        </div>
        <div className="p-3 col-span-2 sm:col-span-2 lg:col-span-1">
          <dt className="text-[11px] font-medium text-muted">
            <Tr text="Active policy" />
          </dt>
          <dd className="mt-1 text-[13px] font-semibold text-ink font-mono-code truncate">
            {data.policy_version || '—'}
          </dd>
        </div>
      </dl>

      {/* Missing Citizen Information Banner */}
      {missingFields.length > 0 && (
        <div
          role="status"
          className="rounded-[8px] border border-ask/25 bg-ask-bg text-ask p-3 flex flex-col gap-1.5 text-[12.5px]"
        >
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <Tr text="Missing citizen information" />
          </div>
          <div className="flex flex-wrap gap-1.5">
            {missingFields.map((field) => (
              <span
                key={field}
                className="rounded-[6px] border border-ask/30 bg-surface/60 px-2 py-0.5 text-[11.5px] font-semibold text-ask"
              >
                {humanize(field)}
              </span>
            ))}
          </div>
          {missingQuestions.length > 0 && (
            <ul className="list-disc pl-5 text-ink/90 flex flex-col gap-0.5">
              {missingQuestions.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Action feedback banners */}
      {actionError && (
        <div
          role="alert"
          className="rounded-[8px] border border-block/30 bg-block-bg text-block px-3 py-2 text-[12.5px] flex items-center gap-2"
        >
          <XCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{actionError}</span>
        </div>
      )}
      {actionMessage && (
        <div
          role="status"
          className="rounded-[8px] border border-allow/30 bg-allow-bg text-allow px-3 py-2 text-[12.5px] flex items-center gap-2"
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{actionMessage}</span>
        </div>
      )}

      {/* Section Tabs */}
      <div
        role="tablist"
        aria-label="Orchestration sections"
        className="flex items-center gap-1 overflow-x-auto border-b border-line"
      >
        {tabs.map((item) => {
          const active = tab === item.key;
          return (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(item.key)}
              className={`inline-flex items-center gap-1.5 whitespace-nowrap px-3 py-2 text-[12.5px] font-semibold border-b-2 transition-colors duration-120 rounded-t-[8px] ${
                active
                  ? 'border-accent text-ink bg-raised/50'
                  : 'border-transparent text-muted hover:text-ink hover:bg-raised/40'
              }`}
            >
              {item.icon}
              <Tr text={item.label} />
              {item.count !== undefined && (
                <span className="ml-0.5 rounded-[6px] bg-raised px-1.5 py-0.5 text-[11px] text-muted tabular-nums">
                  {item.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* TAB 1: WORK ORDERS */}
      {tab === 'work-orders' && (
        <div className="flex flex-col gap-3">
          {isSenior && !isAlreadyClosed && (
            <div className="flex justify-end">
              <Button
                size="sm"
                variant="secondary"
                icon={<Plus className="w-3.5 h-3.5" aria-hidden="true" />}
                onClick={() => setShowAddIssue((v) => !v)}
              >
                <Tr text="Add issue" />
              </Button>
            </div>
          )}

          {showAddIssue && isSenior && (
            <div className="rounded-[8px] border border-line bg-raised/50 p-3 flex flex-col gap-2.5 text-[12.5px]">
              <h3 className="font-semibold text-ink">
                <Tr text="Add linked issue and work order" />
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  type="text"
                  aria-label="Issue category"
                  placeholder="Category (e.g. Drainage, Streetlight)"
                  value={issueCategory}
                  onChange={(e) => setIssueCategory(e.target.value)}
                  className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                />
                <input
                  type="number"
                  min={1}
                  aria-label="SLA hours"
                  placeholder="SLA hours"
                  value={issueSlaHours}
                  onChange={(e) => setIssueSlaHours(e.target.value)}
                  className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted tabular-nums"
                />
              </div>
              <textarea
                rows={2}
                aria-label="Issue description"
                placeholder="Describe the distinct issue requiring departmental action"
                value={issueDescription}
                onChange={(e) => setIssueDescription(e.target.value)}
                className="w-full rounded-[8px] border border-line bg-surface p-2.5 text-ink placeholder:text-muted"
              />
              <div className="flex flex-wrap items-center gap-4">
                <label className="inline-flex items-center gap-1.5 text-ink">
                  <input
                    type="checkbox"
                    checked={issueMandatory}
                    onChange={(e) => setIssueMandatory(e.target.checked)}
                  />
                  <Tr text="Mandatory" />
                </label>
                <label className="inline-flex items-center gap-1.5 text-ink">
                  <input
                    type="checkbox"
                    checked={issueSensitive}
                    onChange={(e) => setIssueSensitive(e.target.checked)}
                  />
                  <Tr text="Sensitive" />
                </label>
              </div>
              {workOrders.length > 0 && (
                <div className="flex flex-col gap-1">
                  <span className="text-[11.5px] font-medium text-muted">
                    <Tr text="Depends on existing work orders (optional)" />
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {workOrders.map((wo) => {
                      const checked = issueDependsOn.includes(wo.work_order_id);
                      return (
                        <label
                          key={wo.work_order_id}
                          className="inline-flex items-center gap-1.5 rounded-[6px] border border-line bg-surface px-2 py-1 text-[11.5px]"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => {
                              setIssueDependsOn((prev) =>
                                e.target.checked
                                  ? [...prev, wo.work_order_id]
                                  : prev.filter((id) => id !== wo.work_order_id),
                              );
                            }}
                          />
                          <span>
                            {wo.department} · {humanize(wo.task_type)}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={
                    busy || issueCategory.trim().length < 2 || issueDescription.trim().length < 5
                  }
                  onClick={() => {
                    const parsedSla = Number(issueSlaHours);
                    void runAction(
                      () =>
                        addGrievanceIssue(ticketId, {
                          category: issueCategory.trim(),
                          description: issueDescription.trim(),
                          is_mandatory: issueMandatory,
                          is_sensitive: issueSensitive,
                          ...(Number.isFinite(parsedSla) && parsedSla > 0
                            ? { sla_hours: parsedSla }
                            : {}),
                          ...(issueDependsOn.length > 0
                            ? { depends_on_work_order_ids: issueDependsOn }
                            : {}),
                        }),
                      'Issue added.',
                      () => {
                        setIssueCategory('');
                        setIssueDescription('');
                        setIssueSlaHours('48');
                        setIssueMandatory(true);
                        setIssueSensitive(false);
                        setIssueDependsOn([]);
                        setShowAddIssue(false);
                      },
                    );
                  }}
                >
                  <Tr text="Create issue" />
                </Button>
                <Button size="sm" variant="secondary" onClick={() => setShowAddIssue(false)}>
                  <Tr text="Cancel" />
                </Button>
              </div>
            </div>
          )}

          {workOrders.length === 0 ? (
            <div className="rounded-[8px] border border-dashed border-line bg-raised/30 p-6 text-center text-[13px] text-muted">
              <Tr text="No work orders have been generated for this grievance yet." />
            </div>
          ) : (
            <div className="flex flex-col gap-2.5">
              {workOrders.map((wo) => {
                const statusUpper = (wo.status ?? '').toUpperCase();
                const sla = slaVisuals(wo);
                const pctBar = Math.min(100, Math.max(0, wo.pct_elapsed ?? 0));
                const blockers = Array.isArray(wo.blocked_by) ? wo.blocked_by : [];
                const isBlocked = blockers.length > 0 || statusUpper === 'BLOCKED';
                const evList = evidenceByWo.get(wo.work_order_id) ?? [];
                const linkedAtts = attachmentsByWo.get(wo.work_order_id) ?? [];
                const totalEvCount = evList.length + linkedAtts.length;
                const isDeptOwner =
                  role === 'department' &&
                  Boolean(user?.department_id) &&
                  user?.department_id === wo.department_id;
                const canOperate = isSenior || isDeptOwner || role === 'officer';
                const actionOpen = activeWoAction.woId === wo.work_order_id;
                const showEv = expandedEvidenceId === wo.work_order_id;

                return (
                  <article
                    key={wo.work_order_id}
                    className="rounded-[10px] border border-line bg-surface p-3 flex flex-col gap-2.5"
                  >
                    <div className="grid grid-cols-1 lg:grid-cols-[1.5fr_0.9fr_1.2fr_auto] gap-3 items-start">
                      {/* Dept / Task / Issue */}
                      <div className="min-w-0 flex flex-col gap-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[13.5px] font-semibold text-ink">
                            {wo.department}
                          </span>
                          <span className="text-muted">·</span>
                          <span className="text-[13px] text-ink">
                            {humanize(wo.task_type)}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted">
                          <span className="font-mono-code text-ink/80">{wo.issue_code}</span>
                          <span>·</span>
                          <span>{wo.assignee_id ? `Assignee: ${wo.assignee_id}` : 'Unassigned'}</span>
                          {wo.is_mandatory && (
                            <span className="rounded-[6px] border border-line bg-raised px-1.5 py-0.5 text-[11px] font-semibold text-ink">
                              <Tr text="Mandatory" />
                            </span>
                          )}
                          {!wo.routing_approved && (
                            <span className="rounded-[6px] border border-ask/30 bg-ask-bg px-1.5 py-0.5 text-[11px] font-semibold text-ask">
                              <Tr text="Pending approval" />
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Status & Upstream Blocker */}
                      <div className="flex flex-col items-start gap-1.5">
                        <StatusChip label={humanize(wo.status)} tone={mapStatusTone(wo.status)} />
                        {blockers.map((b) => (
                          <span
                            key={b.work_order_id}
                            className="inline-flex items-center gap-1 rounded-[6px] border border-ask/25 bg-ask-bg px-2 py-0.5 text-[11px] font-semibold text-ask"
                          >
                            <Clock className="w-3 h-3 shrink-0" aria-hidden="true" />
                            Waiting: {b.department} ({humanize(b.task_type)})
                          </span>
                        ))}
                        {wo.waived_reason && (
                          <span className="text-[11px] text-muted">
                            <Tr text="Waived" />: {wo.waived_reason}
                          </span>
                        )}
                      </div>

                      {/* SLA Progress */}
                      <div className="flex flex-col gap-1 min-w-[160px]">
                        <div className={`flex items-center justify-between gap-2 text-[11.5px] tabular-nums ${sla.textClass}`}>
                          <span className="font-medium">{sla.label}</span>
                          {wo.escalation_level && wo.escalation_level !== 'NONE' && (
                            <span className="font-mono-code font-semibold">
                              {wo.escalation_level}
                            </span>
                          )}
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-raised overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all duration-200 ${sla.barClass}`}
                            style={{ width: `${pctBar}%` }}
                          />
                        </div>
                        {wo.due_at && (
                          <span className="text-[11px] text-muted tabular-nums">
                            <Tr text="Due" />: {formatIstShort(wo.due_at)}
                          </span>
                        )}
                      </div>

                      {/* Evidence Count Toggle */}
                      <div className="flex items-center justify-start lg:justify-end">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedEvidenceId((prev) =>
                              prev === wo.work_order_id ? null : wo.work_order_id,
                            )
                          }
                          className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-[8px] border border-line bg-raised/50 text-[12px] font-semibold text-ink hover:bg-raised transition-colors tabular-nums"
                        >
                          <Paperclip className="w-3.5 h-3.5 text-muted" aria-hidden="true" />
                          <span>{totalEvCount}</span>
                          <span className="text-muted font-medium">
                            <Tr text="Evidence" />
                          </span>
                        </button>
                      </div>
                    </div>

                    {/* Inline Action Controls */}
                    <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-line">
                      {canOperate && !isBlocked && STARTABLE_WO_STATUSES.has(statusUpper) && (
                        <Button
                          size="sm"
                          disabled={busy}
                          icon={<Play className="w-3.5 h-3.5" aria-hidden="true" />}
                          onClick={() =>
                            void runAction(
                              () =>
                                updateWorkOrderStatus(wo.work_order_id, { status: 'IN_PROGRESS' }),
                              'Work order started.',
                            )
                          }
                        >
                          <Tr text="Start" />
                        </Button>
                      )}
                      {canOperate && !isBlocked && SUBMITTABLE_WO_STATUSES.has(statusUpper) && (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          onClick={() =>
                            void runAction(
                              () =>
                                updateWorkOrderStatus(wo.work_order_id, {
                                  status: 'PENDING_VERIFICATION',
                                }),
                              'Work order submitted for verification.',
                            )
                          }
                        >
                          <Tr text="Submit for Verification" />
                        </Button>
                      )}
                      {canOperate && !['WAIVED', 'CANCELLED'].includes(statusUpper) && (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          icon={<FilePlus2 className="w-3.5 h-3.5" aria-hidden="true" />}
                          onClick={() => {
                            if (actionOpen && activeWoAction.mode === 'evidence') {
                              resetWoAction();
                            } else {
                              resetWoAction();
                              setActiveWoAction({ woId: wo.work_order_id, mode: 'evidence' });
                            }
                          }}
                        >
                          <Tr text="Add Evidence" />
                        </Button>
                      )}
                      {isVerifier && VERIFIABLE_WO_STATUSES.has(statusUpper) && (
                        <>
                          <Button
                            size="sm"
                            disabled={busy}
                            icon={<CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />}
                            onClick={() =>
                              void runAction(
                                () =>
                                  verifyWorkOrder(wo.work_order_id, { decision: 'VERIFIED' }),
                                'Work order verified.',
                              )
                            }
                          >
                            <Tr text="Verify" />
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={busy}
                            icon={<XCircle className="w-3.5 h-3.5" aria-hidden="true" />}
                            onClick={() => {
                              resetWoAction();
                              setActiveWoAction({ woId: wo.work_order_id, mode: 'reject' });
                            }}
                          >
                            <Tr text="Reject" />
                          </Button>
                        </>
                      )}
                      {isVerifier && REOPENABLE_WO_STATUSES.has(statusUpper) && (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          icon={<RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />}
                          onClick={() => {
                            resetWoAction();
                            setActiveWoAction({ woId: wo.work_order_id, mode: 'reopen' });
                          }}
                        >
                          <Tr text="Reopen" />
                        </Button>
                      )}
                      {isSenior && WAIVABLE_WO_STATUSES.has(statusUpper) && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy}
                          onClick={() => {
                            resetWoAction();
                            setActiveWoAction({ woId: wo.work_order_id, mode: 'waive' });
                          }}
                        >
                          <Tr text="Waive" />
                        </Button>
                      )}
                      {isSenior && !['CLOSED', 'CANCELLED'].includes(statusUpper) && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy}
                          onClick={() => {
                            resetWoAction();
                            setAssignUserId(wo.assignee_id ?? '');
                            setAssignDeptId(wo.department_id ?? '');
                            setActiveWoAction({ woId: wo.work_order_id, mode: 'assign' });
                          }}
                        >
                          <Tr text="Assign" />
                        </Button>
                      )}
                    </div>

                    {/* Inline Action Drawer */}
                    {actionOpen && activeWoAction.mode === 'evidence' && (
                      <div className="rounded-[8px] border border-line bg-raised/50 p-3 flex flex-col gap-2 text-[12.5px]">
                        <div className="grid grid-cols-1 sm:grid-cols-[160px_1fr] gap-2">
                          <select
                            aria-label="Evidence type"
                            value={evidenceType}
                            onChange={(e) => setEvidenceType(e.target.value)}
                            className="h-9 px-2.5 rounded-[8px] border border-line bg-surface text-ink"
                          >
                            {EVIDENCE_TYPES.map((t) => (
                              <option key={t} value={t}>
                                {humanize(t)}
                              </option>
                            ))}
                          </select>
                          <input
                            type="url"
                            aria-label="Evidence URL"
                            placeholder="https://... (verified file URL)"
                            value={evidenceUrl}
                            onChange={(e) => setEvidenceUrl(e.target.value)}
                            className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                          />
                        </div>
                        <input
                          type="text"
                          aria-label="Evidence notes"
                          placeholder="Inspection or completion notes (optional)"
                          value={evidenceNotes}
                          onChange={(e) => setEvidenceNotes(e.target.value)}
                          className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            disabled={busy || !safeHttpUrl(evidenceUrl)}
                            onClick={() =>
                              void runAction(
                                () =>
                                  uploadWorkOrderEvidence(wo.work_order_id, {
                                    evidence_type: evidenceType,
                                    file_url: evidenceUrl.trim(),
                                    ...(evidenceNotes.trim()
                                      ? { notes: evidenceNotes.trim() }
                                      : {}),
                                  }),
                                'Evidence attached.',
                                () => {
                                  resetWoAction();
                                  setExpandedEvidenceId(wo.work_order_id);
                                },
                              )
                            }
                          >
                            <Tr text="Save Evidence" />
                          </Button>
                          <Button size="sm" variant="secondary" onClick={resetWoAction}>
                            <Tr text="Cancel" />
                          </Button>
                        </div>
                      </div>
                    )}

                    {actionOpen && activeWoAction.mode === 'reject' && (
                      <div className="rounded-[8px] border border-block/30 bg-block-bg/40 p-3 flex flex-col gap-2 text-[12.5px]">
                        <input
                          type="text"
                          aria-label="Rejection reason"
                          placeholder="Reason for rejecting verification (required)"
                          value={reasonText}
                          onChange={(e) => setReasonText(e.target.value)}
                          className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={busy || reasonText.trim().length < 3}
                            onClick={() =>
                              void runAction(
                                () =>
                                  verifyWorkOrder(wo.work_order_id, {
                                    decision: 'REJECTED',
                                    notes: reasonText.trim(),
                                  }),
                                'Work order rejected.',
                                resetWoAction,
                              )
                            }
                          >
                            <Tr text="Confirm Reject" />
                          </Button>
                          <Button size="sm" variant="secondary" onClick={resetWoAction}>
                            <Tr text="Cancel" />
                          </Button>
                        </div>
                      </div>
                    )}

                    {actionOpen && activeWoAction.mode === 'reopen' && (
                      <div className="rounded-[8px] border border-line bg-raised/50 p-3 flex flex-col gap-2 text-[12.5px]">
                        <input
                          type="text"
                          aria-label="Reopen reason"
                          placeholder="Reason for reopening this work order (min 5 chars)"
                          value={reasonText}
                          onChange={(e) => setReasonText(e.target.value)}
                          className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            disabled={busy || reasonText.trim().length < 5}
                            onClick={() =>
                              void runAction(
                                () => reopenWorkOrder(wo.work_order_id, reasonText.trim()),
                                'Work order reopened.',
                                resetWoAction,
                              )
                            }
                          >
                            <Tr text="Confirm Reopen" />
                          </Button>
                          <Button size="sm" variant="secondary" onClick={resetWoAction}>
                            <Tr text="Cancel" />
                          </Button>
                        </div>
                      </div>
                    )}

                    {actionOpen && activeWoAction.mode === 'waive' && (
                      <div className="rounded-[8px] border border-line bg-raised/50 p-3 flex flex-col gap-2 text-[12.5px]">
                        <input
                          type="text"
                          aria-label="Waive reason"
                          placeholder="Audit justification for waiving this work order"
                          value={reasonText}
                          onChange={(e) => setReasonText(e.target.value)}
                          className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            disabled={busy || reasonText.trim().length < 5}
                            onClick={() =>
                              void runAction(
                                () =>
                                  updateWorkOrderStatus(wo.work_order_id, {
                                    status: 'WAIVED',
                                    waive_reason: reasonText.trim(),
                                  }),
                                'Work order waived.',
                                resetWoAction,
                              )
                            }
                          >
                            <Tr text="Confirm Waive" />
                          </Button>
                          <Button size="sm" variant="secondary" onClick={resetWoAction}>
                            <Tr text="Cancel" />
                          </Button>
                        </div>
                      </div>
                    )}

                    {actionOpen && activeWoAction.mode === 'assign' && (() => {
                      const deptOptions = departmentsQuery.data ?? [];
                      const officerOptions = officersQuery.data ?? [];
                      const matchedOfficer = officerOptions.some((o) => o.user_id === assignUserId);
                      const hasLegacyAssignee =
                        Boolean(wo.assignee_id) &&
                        !officersQuery.isLoading &&
                        assignDeptId === wo.department_id &&
                        !officerOptions.some((o) => o.user_id === wo.assignee_id);
                      return (
                        <div className="rounded-[8px] border border-line bg-raised/50 p-3 flex flex-col gap-2 text-[12.5px]">
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                            <label className="flex flex-col gap-1">
                              <span className="text-[11px] font-medium text-muted">
                                <Tr text="Department" />
                              </span>
                              <select
                                aria-label="Department"
                                value={assignDeptId}
                                disabled={busy || departmentsQuery.isLoading}
                                onChange={(e) => {
                                  setAssignDeptId(e.target.value);
                                  setAssignUserId('');
                                }}
                                className="h-9 px-2.5 rounded-[8px] border border-line bg-surface text-ink"
                              >
                                {!assignDeptId && <option value="">Select department</option>}
                                {assignDeptId && !deptOptions.some((d) => d.department_id === assignDeptId) && (
                                  <option value={assignDeptId}>
                                    {wo.department} ({assignDeptId})
                                  </option>
                                )}
                                {deptOptions.map((dept) => (
                                  <option key={dept.department_id} value={dept.department_id}>
                                    {dept.department_name} ({dept.department_id})
                                  </option>
                                ))}
                              </select>
                            </label>
                            <label className="flex flex-col gap-1">
                              <span className="text-[11px] font-medium text-muted">
                                <Tr text="Officer" />
                              </span>
                              <select
                                aria-label="Assignee officer"
                                value={matchedOfficer ? assignUserId : ''}
                                disabled={busy || !assignDeptId || officersQuery.isLoading}
                                onChange={(e) => setAssignUserId(e.target.value)}
                                className="h-9 px-2.5 rounded-[8px] border border-line bg-surface text-ink"
                              >
                                <option value="">
                                  {officersQuery.isLoading
                                    ? 'Loading officers…'
                                    : 'Department queue (unassigned)'}
                                </option>
                                {officerOptions.map((off) => (
                                  <option key={off.user_id} value={off.user_id}>
                                    {off.name} · {off.active_task_count}/{off.max_active_tasks} active
                                    {off.availability !== 'AVAILABLE' ? ` (${humanize(off.availability)})` : ''}
                                  </option>
                                ))}
                              </select>
                            </label>
                          </div>
                          {departmentsQuery.error && (
                            <p className="text-[11.5px] text-block" role="alert">
                              {getApiErrorMessage(departmentsQuery.error, 'Could not load departments.')}
                            </p>
                          )}
                          {officersQuery.error && (
                            <p className="text-[11.5px] text-block" role="alert">
                              {getApiErrorMessage(officersQuery.error, 'Could not load officers for this department.')}
                            </p>
                          )}
                          {hasLegacyAssignee && (
                            <p className="text-[11.5px] text-muted">
                              Current label &ldquo;{wo.assignee_id}&rdquo; is not linked to an individual officer account. Save to assign to the department queue or select an active officer.
                            </p>
                          )}
                          {!officersQuery.isLoading && !officersQuery.error && assignDeptId && officerOptions.length === 0 && (
                            <p className="text-[11.5px] text-muted">
                              No active individual officer accounts are configured for this department yet. You can assign to the department queue.
                            </p>
                          )}
                          <input
                            type="text"
                            aria-label="Assignment note"
                            placeholder="Assignment note (optional)"
                            value={assignNote}
                            onChange={(e) => setAssignNote(e.target.value)}
                            className="h-9 px-3 rounded-[8px] border border-line bg-surface text-ink placeholder:text-muted"
                          />
                          <div className="flex flex-wrap gap-2">
                            <Button
                              size="sm"
                              disabled={busy || !assignDeptId.trim()}
                              onClick={() =>
                                void runAction(
                                  () =>
                                    assignWorkOrder(wo.work_order_id, {
                                      department_id: assignDeptId.trim(),
                                      assignee_id: matchedOfficer ? assignUserId : '',
                                      ...(assignNote.trim() ? { note: assignNote.trim() } : {}),
                                    }),
                                  'Work order assignment updated.',
                                  resetWoAction,
                                )
                              }
                            >
                              <Tr text="Save Assignment" />
                            </Button>
                            <Button size="sm" variant="secondary" onClick={resetWoAction}>
                              <Tr text="Cancel" />
                            </Button>
                          </div>
                        </div>
                      );
                    })()}

                    {/* Evidence List */}
                    {showEv && (
                      <div className="rounded-[8px] border border-line bg-raised/40 p-3 flex flex-col gap-3 text-[12px]">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h4 className="font-semibold text-ink">
                            <Tr text="Attached evidence" /> ({totalEvCount})
                          </h4>
                          {canOperate &&
                            (linkedAtts.some((a) => !a.file_uri.startsWith('[RESTRICTED')) ||
                              Boolean(wo.ai_verification)) && (
                              <Button
                                size="sm"
                                variant="secondary"
                                loading={analyzingImages}
                                icon={<Sparkles className="w-3.5 h-3.5" aria-hidden="true" />}
                                onClick={() => void handleAnalyzeImages()}
                              >
                                <Tr text="Analyze images" />
                              </Button>
                            )}
                        </div>
                        {linkedAtts.length > 0 && (
                          <div className="flex flex-col gap-2">
                            <span className="text-[11px] font-semibold text-muted uppercase tracking-wide">
                              <Tr text="Collected photos (Mobile / WhatsApp / Field)" />
                            </span>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                              {linkedAtts.map((att) => {
                                const isRestricted = att.file_uri.startsWith('[RESTRICTED');
                                const isImage = (att.content_type ?? '').startsWith('image/');
                                return (
                                  <div
                                    key={att.att_id}
                                    className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-2"
                                  >
                                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                                      <span className="font-semibold text-ink truncate max-w-[200px]">
                                        {att.filename}
                                      </span>
                                      <div className="flex flex-wrap items-center gap-1">
                                        <StatusChip label={att.source} tone="neutral" />
                                        <StatusChip
                                          label={att.role_kind === 'after' ? 'After photo' : 'Before photo'}
                                          tone={att.role_kind === 'after' ? 'success' : 'neutral'}
                                        />
                                      </div>
                                    </div>
                                    {!isRestricted && isImage ? (
                                      <AuthImage
                                        uri={att.thumbnail_uri || att.file_uri}
                                        alt={`${att.source} ${att.role_kind} evidence`}
                                        imgClassName="max-h-48 w-full rounded-[6px] border border-line object-cover bg-raised"
                                      />
                                    ) : isRestricted ? (
                                      <p className="text-muted text-[11.5px]">Restricted preview</p>
                                    ) : null}
                                    {att.vision_note ? (
                                      <BeforeAnalysisBlock
                                        note={att.vision_note}
                                        title={`AI Analysis (${att.source})`}
                                      />
                                    ) : (
                                      <p className="text-[11.5px] text-muted">
                                        Not yet analyzed by AI. Click &ldquo;Analyze images&rdquo; to inspect against the complaint.
                                      </p>
                                    )}
                                    {att.created_at && (
                                      <span className="text-[11px] text-muted tabular-nums">
                                        {formatIstShort(att.created_at)}
                                      </span>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                        {wo.ai_verification && (
                          <AfterComparisonBlock
                            result={wo.ai_verification}
                            workOrderId={wo.work_order_id}
                          />
                        )}
                        {evList.length === 0 && linkedAtts.length === 0 && !wo.ai_verification ? (
                          <p className="text-muted">
                            <Tr text="No evidence uploaded for this work order yet." />
                          </p>
                        ) : evList.length > 0 ? (
                          <ul className="flex flex-col gap-2">
                            {evList.map((ev) => {
                              const href = safeHttpUrl(ev.file_url);
                              return (
                                <li
                                  key={ev.evidence_id}
                                  className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] border border-line bg-surface p-2"
                                >
                                  <div className="min-w-0 flex flex-col gap-0.5">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="font-semibold text-ink">
                                        {humanize(ev.evidence_type)}
                                      </span>
                                      <StatusChip
                                        label={humanize(ev.verification_status)}
                                        tone={mapStatusTone(ev.verification_status)}
                                      />
                                      {href ? (
                                        <a
                                          href={href}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="underline text-ink hover:opacity-80 truncate max-w-[260px]"
                                        >
                                          {href}
                                        </a>
                                      ) : (
                                        <span className="text-muted truncate max-w-[260px]">
                                          {ev.file_url}
                                        </span>
                                      )}
                                    </div>
                                    {ev.notes && <p className="text-muted">{ev.notes}</p>}
                                    {ev.created_at && (
                                      <span className="text-[11px] text-muted tabular-nums">
                                        {formatIstShort(ev.created_at)}
                                      </span>
                                    )}
                                  </div>
                                  {isVerifier &&
                                    (ev.verification_status ?? '').toUpperCase() === 'PENDING' && (
                                      <div className="flex items-center gap-1.5">
                                        <Button
                                          size="sm"
                                          disabled={busy}
                                          onClick={() =>
                                            void runAction(
                                              () =>
                                                verifyWorkOrder(wo.work_order_id, {
                                                  evidence_id: ev.evidence_id,
                                                  decision: 'VERIFIED',
                                                }),
                                              'Evidence verified.',
                                            )
                                          }
                                        >
                                          <Tr text="Verify" />
                                        </Button>
                                        <Button
                                          size="sm"
                                          variant="danger"
                                          disabled={busy}
                                          onClick={() =>
                                            void runAction(
                                              () =>
                                                verifyWorkOrder(wo.work_order_id, {
                                                  evidence_id: ev.evidence_id,
                                                  decision: 'REJECTED',
                                                  notes: 'Rejected during evidence review',
                                                }),
                                              'Evidence rejected.',
                                            )
                                          }
                                        >
                                          <Tr text="Reject" />
                                        </Button>
                                      </div>
                                    )}
                                </li>
                              );
                            })}
                          </ul>
                        ) : null}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}

          {collectedAttachments.length > 0 && (
            <div className="rounded-[10px] border border-line bg-surface p-3 flex flex-col gap-2.5 text-[12px]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-[13px] font-semibold text-ink">
                    <Tr text="Collected photos & AI evidence" /> ({collectedAttachments.length})
                  </h3>
                  <p className="text-[11.5px] text-muted">
                    <Tr text="Photos collected via Mobile app, WhatsApp, or field updates and their AI analysis." />
                  </p>
                </div>
                {(isSenior || role === 'officer' || role === 'department') &&
                  collectedAttachments.some((a) => !a.file_uri.startsWith('[RESTRICTED')) && (
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={analyzingImages}
                      icon={<Sparkles className="w-3.5 h-3.5" aria-hidden="true" />}
                      onClick={() => void handleAnalyzeImages()}
                    >
                      <Tr text="Analyze images" />
                    </Button>
                  )}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {collectedAttachments.map((att) => {
                  const isRestricted = att.file_uri.startsWith('[RESTRICTED');
                  const isImage = (att.content_type ?? '').startsWith('image/');
                  return (
                    <div
                      key={`summary-${att.att_id}`}
                      className="rounded-[8px] border border-line bg-raised/30 p-2.5 flex flex-col gap-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="font-semibold text-ink truncate max-w-[200px]">
                          {att.filename}
                        </span>
                        <div className="flex flex-wrap items-center gap-1">
                          <StatusChip label={att.source} tone="neutral" />
                          <StatusChip
                            label={att.role_kind === 'after' ? 'After photo' : 'Before photo'}
                            tone={att.role_kind === 'after' ? 'success' : 'neutral'}
                          />
                        </div>
                      </div>
                      {!isRestricted && isImage ? (
                        <AuthImage
                          uri={att.thumbnail_uri || att.file_uri}
                          alt={`${att.source} ${att.role_kind} evidence`}
                          imgClassName="max-h-44 w-full rounded-[6px] border border-line object-cover bg-surface"
                        />
                      ) : isRestricted ? (
                        <p className="text-muted text-[11.5px]">Restricted preview</p>
                      ) : null}
                      {att.vision_note ? (
                        <BeforeAnalysisBlock
                          note={att.vision_note}
                          title={`AI Analysis (${att.source})`}
                        />
                      ) : (
                        <p className="text-[11.5px] text-muted">
                          Not yet analyzed by AI. Click &ldquo;Analyze images&rdquo; to inspect against the complaint.
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: DEPENDENCIES & SIMULATOR */}
      {tab === 'dependencies' && (
        <div className="flex flex-col gap-4">
          {/* Layered DAG */}
          <div className="flex flex-col gap-2">
            <h3 className="text-[13px] font-semibold text-ink">
              <Tr text="Execution dependency graph" />
            </h3>
            {dagLayers.length === 0 ? (
              <p className="text-[13px] text-muted">
                <Tr text="No work orders available to visualize." />
              </p>
            ) : (
              <div className="overflow-x-auto pb-1">
                <div className="flex items-stretch gap-3 min-w-max">
                  {dagLayers.map((layer, stageIdx) => (
                    <React.Fragment key={stageIdx}>
                      {stageIdx > 0 && (
                        <div className="flex items-center text-muted" aria-hidden="true">
                          <ArrowRight className="w-4 h-4 shrink-0" />
                        </div>
                      )}
                      <div className="w-[230px] rounded-[10px] border border-line bg-raised/40 p-2.5 flex flex-col gap-2">
                        <div className="text-[11px] font-semibold text-muted tabular-nums">
                          <Tr text="Stage" /> {stageIdx + 1} · {layer.length}{' '}
                          {layer.length === 1 ? 'task' : 'tasks'}
                        </div>
                        {layer.map((wo) => (
                          <div
                            key={wo.work_order_id}
                            className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-1.5"
                          >
                            <div className="text-[12.5px] font-semibold text-ink">
                              {wo.department}
                            </div>
                            <div className="text-[11.5px] text-muted">
                              {humanize(wo.task_type)} ·{' '}
                              <span className="font-mono-code">{wo.issue_code}</span>
                            </div>
                            <div className="flex flex-wrap items-center gap-1">
                              <StatusChip
                                label={humanize(wo.status)}
                                tone={mapStatusTone(wo.status)}
                              />
                              {wo.is_mandatory && (
                                <span className="rounded-[6px] border border-line bg-raised px-1.5 py-0.5 text-[10.5px] font-semibold text-muted">
                                  <Tr text="Mandatory" />
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </React.Fragment>
                  ))}
                </div>
              </div>
            )}

            {/* Explicit Directed Edges */}
            {dependencies.length === 0 ? (
              <p className="text-[12px] text-muted">
                <Tr text="No sequential dependencies. Work orders can execute in parallel." />
              </p>
            ) : (
              <div className="overflow-x-auto rounded-[8px] border border-line">
                <table className="w-full text-left text-[12px] border-collapse">
                  <thead className="bg-raised/60 text-muted">
                    <tr>
                      <th className="px-3 py-2 font-semibold border-b border-line">
                        <Tr text="Predecessor" />
                      </th>
                      <th className="px-2 py-2 border-b border-line" aria-label="Flow" />
                      <th className="px-3 py-2 font-semibold border-b border-line">
                        <Tr text="Successor" />
                      </th>
                      <th className="px-3 py-2 font-semibold border-b border-line">
                        <Tr text="Type" />
                      </th>
                      <th className="px-3 py-2 font-semibold border-b border-line">
                        <Tr text="Release condition" />
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {dependencies.map((dep) => {
                      const pred = woById.get(dep.predecessor_id);
                      const succ = woById.get(dep.successor_id);
                      return (
                        <tr key={dep.dependency_id} className="border-b border-line last:border-b-0">
                          <td className="px-3 py-2 text-ink">
                            {pred
                              ? `${pred.department} (${humanize(pred.task_type)})`
                              : dep.predecessor_id}
                          </td>
                          <td className="px-2 py-2 text-muted">
                            <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                          </td>
                          <td className="px-3 py-2 text-ink">
                            {succ
                              ? `${succ.department} (${humanize(succ.task_type)})`
                              : dep.successor_id}
                          </td>
                          <td className="px-3 py-2 text-muted font-mono-code">
                            {dep.dependency_type}
                            {dep.is_mandatory ? ' · mandatory' : ''}
                          </td>
                          <td className="px-3 py-2 text-muted">{dep.release_condition || '—'}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Workflow Simulator */}
          <div className="rounded-[10px] border border-line bg-raised/35 p-3 flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-col gap-0.5">
                <h3 className="text-[13px] font-semibold text-ink">
                  <Tr text="Workflow simulator" />
                </h3>
                <p className="text-[12px] text-muted">
                  <Tr text="Simulation only — no database changes" />
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusChip
                  label={humanize(simParentStatus)}
                  tone={mapStatusTone(simParentStatus)}
                />
                <span className="text-[12.5px] font-semibold text-ink tabular-nums">
                  {simProgress}%
                </span>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={simBusy || (simulatedDoneIds.length === 0 && !simulation)}
                  icon={<RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />}
                  onClick={handleResetSimulation}
                >
                  <Tr text="Reset" />
                </Button>
              </div>
            </div>

            <div className="h-1.5 w-full rounded-full bg-raised overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-200 ${
                  simProgress >= 100 ? 'bg-allow' : 'bg-accent'
                }`}
                style={{ width: `${simProgress}%` }}
              />
            </div>

            {simError && (
              <p role="alert" className="text-[12px] text-block">
                {simError}
              </p>
            )}

            <ul className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {simulatedTasks.map((task) => {
                const stUpper = (task.simulated_status ?? '').toUpperCase();
                const isDone = simulatedDoneIds.includes(task.work_order_id);
                const canSimComplete = !isDone && SIMULATABLE_STATUSES.has(stUpper);
                return (
                  <li
                    key={task.work_order_id}
                    className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[12.5px] font-semibold text-ink truncate">
                          {task.department} · {humanize(task.task_type)}
                        </div>
                        {task.title && task.title !== `${task.department} · ${humanize(task.task_type)}` && (
                          <div className="text-[11.5px] text-muted truncate">{task.title}</div>
                        )}
                      </div>
                      <StatusChip
                        label={humanize(task.simulated_status)}
                        tone={mapStatusTone(task.simulated_status)}
                      />
                    </div>
                    {task.waiting_for && task.waiting_for.length > 0 && (
                      <p className="text-[11.5px] text-muted">
                        <Tr text="Waiting for" />: {task.waiting_for.join(', ')}
                      </p>
                    )}
                    {canSimComplete && (
                      <div>
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={simBusy}
                          onClick={() => void handleSimulateComplete(task.work_order_id)}
                        >
                          <Tr text="Simulate verified completion" />
                        </Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}

      {/* TAB 3: POLICY & MIGRATION */}
      {tab === 'policy' && (
        <div className="flex flex-col gap-3">
          {policyQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : policyQuery.error ? (
            <div
              role="alert"
              className="rounded-[8px] border border-block/30 bg-block-bg text-block p-3 flex flex-wrap items-center justify-between gap-2 text-[12.5px]"
            >
              <span>{getApiErrorMessage(policyQuery.error, 'Unable to load orchestration policy')}</span>
              <Button size="sm" variant="secondary" onClick={() => void policyQuery.refetch()}>
                <Tr text="Retry" />
              </Button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[8px] border border-line bg-raised/40 px-3 py-2 text-[12.5px]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-muted">
                    <Tr text="Active policy version" />:
                  </span>
                  <span className="font-mono-code font-semibold text-ink">
                    {String(activePolicyVersion)}
                  </span>
                  {policyQuery.data?.updated_at && (
                    <span className="text-muted tabular-nums">
                      · {formatIstShort(policyQuery.data.updated_at)}
                    </span>
                  )}
                  {policyQuery.data?.updated_by && (
                    <span className="text-muted">· {policyQuery.data.updated_by}</span>
                  )}
                </div>
                {isSenior && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={policyBusy || !policyObject}
                    onClick={() => {
                      if (policyObject) {
                        setPolicyDraft(JSON.stringify(policyObject, null, 2));
                        setPolicyDraftDirty(false);
                        setPolicyError('');
                        setPolicyPreview(null);
                      }
                    }}
                  >
                    <Tr text="Reset to active" />
                  </Button>
                )}
                {isAdmin && nextPolicyVersion() && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={policyBusy}
                    onClick={() => {
                      setPolicyDraft(
                        JSON.stringify({ ...policyObject, policy_version: nextPolicyVersion() }, null, 2),
                      );
                      setPolicyDraftDirty(true);
                      setPolicyError('');
                      setPolicyPreview(null);
                    }}
                  >
                    <Tr text="Edit as next version" />
                  </Button>
                )}
                {isAdmin && (historyQuery.data?.applied?.length ?? 0) > 0 && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={policyBusy}
                    onClick={() => void handleRollbackPolicy()}
                  >
                    <Tr text="Roll back to previous" />
                  </Button>
                )}
              </div>

              {isSenior ? (
                <div className="flex flex-col gap-2.5">
                  <PolicyFieldBuilder
                    value={policyDraft}
                    disabled={policyBusy}
                    onChange={(next) => {
                      setPolicyDraft(next);
                      setPolicyDraftDirty(true);
                      setPolicyPreview(null);
                      setPolicyError('');
                    }}
                  />
                  <label className="flex flex-col gap-1 text-[12.5px]">
                    <span className="font-semibold text-ink">
                      <Tr text="Orchestration policy JSON" />
                    </span>
                    <textarea
                      rows={10}
                      spellCheck={false}
                      value={policyDraft}
                      onChange={(e) => {
                        setPolicyDraft(e.target.value);
                        setPolicyDraftDirty(true);
                        setPolicyPreview(null);
                      }}
                      className="w-full rounded-[8px] border border-line bg-raised/40 p-3 font-mono-code text-[12px] leading-5 text-ink"
                    />
                  </label>
                  <input
                    type="text"
                    aria-label="Policy migration note"
                    placeholder="Migration note (optional)"
                    value={policyNote}
                    onChange={(e) => setPolicyNote(e.target.value)}
                    className="h-9 px-3 rounded-[8px] border border-line bg-surface text-[12.5px] text-ink placeholder:text-muted"
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={policyBusy}
                      onClick={() => void handlePreviewPolicy()}
                    >
                      <Tr text="Preview Policy Impact" />
                    </Button>
                    {isAdmin && (
                      <Button
                        size="sm"
                        loading={policyBusy}
                        disabled={policyPreview?.valid === false}
                        onClick={() => void handleApplyPolicy()}
                      >
                        <Tr text="Apply Live Policy" />
                      </Button>
                    )}
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-1.5">
                  <p className="text-[12px] text-muted">
                    <Tr text="Read-only view. Administrators and supervisors can preview and apply live policy updates." />
                  </p>
                  <pre className="max-h-[280px] overflow-auto rounded-[8px] border border-line bg-raised/40 p-3 font-mono-code text-[11.5px] text-ink">
                    {policyObject ? JSON.stringify(policyObject, null, 2) : '—'}
                  </pre>
                </div>
              )}

              {(historyQuery.data?.applied?.length ?? 0) > 0 && (
                <ul aria-label="Policy version history" className="flex flex-col gap-0.5 text-[12px] text-muted">
                  {historyQuery.data?.applied.map((entry) => (
                    <li key={entry.config_version} className="tabular-nums">
                      <span className="font-mono-code text-ink">{entry.policy_version}</span>
                      {entry.activated_at ? ` · ${formatIstShort(entry.activated_at)}` : ''} · {entry.author}
                      {entry.note ? ` · ${entry.note}` : ''}
                    </li>
                  ))}
                </ul>
              )}

              {policyError && (
                <div
                  role="alert"
                  className="rounded-[8px] border border-block/30 bg-block-bg text-block px-3 py-2 text-[12.5px]"
                >
                  {policyError}
                </div>
              )}

              {policyPreview && (
                <div className="rounded-[8px] border border-line bg-raised/40 p-3 flex flex-col gap-2 text-[12.5px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ink">
                      <Tr text="Impact preview" />
                    </span>
                    <StatusChip
                      label={policyPreview.valid === false ? 'Invalid' : 'Valid'}
                      tone={policyPreview.valid === false ? 'danger' : 'success'}
                    />
                  </div>
                  {(affectedCount !== undefined || unchangedCount !== undefined) && (
                    <div className="flex flex-wrap gap-4 tabular-nums text-[12.5px]">
                      <span>
                        <Tr text="Affected work orders" />:{' '}
                        <strong className="text-ink">{affectedCount ?? 0}</strong>
                      </span>
                      <span>
                        <Tr text="Unchanged work orders" />:{' '}
                        <strong className="text-ink">{unchangedCount ?? 0}</strong>
                      </span>
                    </div>
                  )}
                  {policyPreview.summary && <p className="text-muted">{policyPreview.summary}</p>}
                  {Array.isArray(policyPreview.errors) && policyPreview.errors.length > 0 && (
                    <ul className="list-disc pl-5 text-block flex flex-col gap-0.5">
                      {policyPreview.errors.map((err, i) => (
                        <li key={i}>{err}</li>
                      ))}
                    </ul>
                  )}
                  {Array.isArray(policyPreview.warnings) && policyPreview.warnings.length > 0 && (
                    <ul className="list-disc pl-5 text-ask flex flex-col gap-0.5">
                      {policyPreview.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  )}
                  {Array.isArray(policyPreview.affected_work_orders) &&
                    policyPreview.affected_work_orders.length > 0 && (
                      <ul className="flex flex-col gap-1 border-t border-line pt-2 text-[12px]">
                        {policyPreview.affected_work_orders.map((item, idx) => (
                          <li key={item.work_order_id ?? idx} className="text-ink">
                            <span className="font-mono-code">{item.ticket_id ?? item.work_order_id}</span>
                            {item.department ? ` · ${item.department}` : ''}
                            {item.task_type ? ` (${humanize(item.task_type)})` : ''}
                            {item.change ? ` — ${item.change}` : ''}
                          </li>
                        ))}
                      </ul>
                    )}
                </div>
              )}

              {policyApplyResult && (
                <div
                  role="status"
                  className="rounded-[8px] border border-allow/30 bg-allow-bg text-allow p-3 text-[12.5px]"
                >
                  <strong><Tr text="Live policy applied" /></strong>
                  {policyApplyResult.policy_version || policyApplyResult.version
                    ? ` · ${policyApplyResult.policy_version ?? policyApplyResult.version}`
                    : ''}
                  {policyApplyResult.migrated_count !== undefined
                    ? ` · ${policyApplyResult.migrated_count} migrated`
                    : ''}
                  {policyApplyResult.message ? ` — ${policyApplyResult.message}` : ''}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB 4: HISTORY */}
      {tab === 'history' && (
        <div className="flex flex-col gap-2">
          {history.length === 0 ? (
            <p className="text-[13px] text-muted">
              <Tr text="No orchestration events recorded yet." />
            </p>
          ) : (
            <ol className="flex flex-col gap-2.5 border-l border-line pl-3.5">
              {history.map((ev) => (
                <li key={ev.event_id} className="flex flex-col gap-0.5 text-[12.5px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">{humanize(ev.type)}</span>
                    <span className="text-[11.5px] text-muted tabular-nums">
                      {formatIstShort(ev.at)}
                    </span>
                    {(ev.actor_role || ev.actor_id) && (
                      <span className="rounded-[6px] border border-line bg-raised px-1.5 py-0.5 text-[11px] font-medium text-muted">
                        {[ev.actor_role, ev.actor_id].filter(Boolean).join(' · ')}
                      </span>
                    )}
                  </div>
                  <p className="text-ink/90">{ev.message}</p>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </section>
  );
};
