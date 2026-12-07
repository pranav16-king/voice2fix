import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowUpRight,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  FileSearch,
  FolderSearch,
  Info,
  Lock,
  MessageSquarePlus,
  RefreshCw,
  Route,
  Scale,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  fetchCaseDetail,
  fetchDirectoryDepartments,
  fetchReviewQueue,
  performReviewAction,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { ReviewActionType, TimelineEvent } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr, useTranslator } from '../../i18n/TranslatorProvider';
import {
  formatConfidence,
  formatIstTimestamp,
  formatPercent,
  formatSlaCountdown,
} from '../../utils/formatters';
import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  PriorityChip,
  SentimentChip,
} from '../../components/cmd/CommandPrimitives';
import {
  ActorBadge,
  Button,
  Card,
  Input,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
  UnverifiedAiBadge,
} from '../../components/ui/Primitives';

const TimelineRow: React.FC<{ ev: TimelineEvent }> = ({ ev }) => {
  const [expanded, setExpanded] = useState(false);
  const trReasoning = useTr(ev.reasoning);

  return (
    <li className="py-3.5 first:pt-0 last:pb-0 flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ActorBadge
            actor={ev.actor}
            detail={ev.actor_role ? `${ev.actor_id ?? 'Officer'} (${ev.actor_role})` : ev.actor_id ?? undefined}
            model={ev.model ?? undefined}
            confidence={ev.confidence ?? undefined}
          />
          <span className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
            {ev.event_type}
          </span>
          {ev.status_to ? <StatusChip label={ev.status_to} /> : null}
          {ev.rule_applied ? (
            <span
              className="font-mono-code text-[11px] font-semibold px-1.5 py-0.5 rounded-[6px]"
              style={{ backgroundColor: 'var(--primary-soft)', color: 'var(--primary-text)' }}
            >
              {ev.rule_applied}
            </span>
          ) : null}
        </div>
        <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
          {formatIstTimestamp(ev.created_at)}
        </span>
      </div>

      {ev.reasoning ? (
        <div className="text-[13px] leading-5" style={{ color: 'var(--text-muted)' }}>
          {trReasoning}
        </div>
      ) : null}

      {ev.actor === 'AI_SYSTEM' && (ev.model || ev.confidence !== null || ev.trace_id) ? (
        <div className="flex flex-col gap-1.5">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="self-start inline-flex items-center gap-1 text-[11px] font-semibold cursor-pointer"
            style={{ color: 'var(--primary-text)' }}
          >
            {expanded ? (
              <ChevronUp className="w-3.5 h-3.5" strokeWidth={1.75} />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" strokeWidth={1.75} />
            )}
            <span>AI model metadata</span>
          </button>
          {expanded ? (
            <div
              className="rounded-[10px] p-2.5 text-[12px] font-mono-code flex flex-wrap gap-x-4 gap-y-1"
              style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)', color: 'var(--text-muted)' }}
            >
              <span>model: {ev.model ?? 'unspecified'}</span>
              <span>confidence: {formatConfidence(ev.confidence)}</span>
              {ev.trace_id ? <span>trace: {ev.trace_id}</span> : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </li>
  );
};

export const CaseDetailPage: React.FC = () => {
  const { ticketId } = useParams<{ ticketId?: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { lang, translateTexts } = useTranslator();

  const canRevealIdentity = user?.role === 'sensitive_cell' || user?.role === 'admin';

  const [selectedInput, setSelectedInput] = useState(ticketId ?? '');
  const [actionModal, setActionModal] = useState<
    null | 'reroute' | 'request-info' | 'resolve' | 'escalate' | 'reveal-identity'
  >(null);
  const [rerouteDeptId, setRerouteDeptId] = useState('');
  const [actionText, setActionText] = useState('');

  const trTitle = useTr('Cases & Evidence');
  const trSub = useTr('Policy Gate inspection, RAG case precedents, verification photos, and actor timeline');
  const trSelectorTitle = useTr('Select a case to inspect');
  const trCitizenIssue = useTr('Citizen Issue');
  const trAiSummary = useTr('AI Summary');
  const trPolicyPanel = useTr('Policy Gate Panel');
  const trRagPanel = useTr('RAG Case Memory Evidence');
  const trRagDisclaimer = useTr(
    'Supporting evidence only — historical precedents provide context and never constitute an autonomous decision.',
  );
  const trPhotosTitle = useTr('Before / After Photos & AI Verification');
  const trTimelineTitle = useTr('Case Timeline');

  const trBtnAccept = useTr('Accept AI');
  const trBtnReroute = useTr('Reroute Department');
  const trBtnReqInfo = useTr('Request Info');
  const trBtnResolve = useTr('Resolve');
  const trBtnEscalate = useTr('Escalate');
  const trBtnReveal = useTr('Reveal Identity');

  useEffect(() => {
    setSelectedInput(ticketId ?? '');
  }, [ticketId]);

  const queueQuery = useQuery({
    queryKey: ['cmd', 'review-queue'],
    queryFn: () => fetchReviewQueue(),
    staleTime: 30_000,
    retry: 1,
  });

  const departmentsQuery = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    queryFn: () => fetchDirectoryDepartments(true),
    staleTime: 60_000,
    retry: 1,
  });

  const caseQuery = useQuery({
    queryKey: ['cmd', 'case-detail', ticketId],
    queryFn: () => fetchCaseDetail(ticketId!),
    enabled: Boolean(ticketId),
    staleTime: 15_000,
    retry: 1,
  });

  useEffect(() => {
    const c = caseQuery.data;
    if (!c || lang === 'en') return;
    void translateTexts(
      [
        c.summary_en,
        c.description_en,
        c.category,
        c.subcategory,
        c.policy_decision?.reasoning ?? '',
        ...c.rag_evidence.precedents.map((p) => p.resolution_text),
      ],
      lang,
    );
  }, [caseQuery.data, lang, translateTexts]);

  const actionMutation = useMutation({
    mutationFn: ({
      action,
      payload,
    }: {
      action: ReviewActionType;
      payload: Record<string, unknown>;
    }) => performReviewAction(ticketId!, action, payload),
    onSuccess: (res) => {
      toast.success(res.message);
      setActionModal(null);
      setActionText('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'case-detail', ticketId] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'review-queue'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to execute review action'));
    },
  });

  const c = caseQuery.data;
  const sla = useMemo(() => formatSlaCountdown(c?.sla_deadline), [c?.sla_deadline]);

  const trSummary = useTr(c?.summary_en ?? '');
  const trDescEn = useTr(c?.description_en ?? '');
  const trCategory = useTr(c?.category ?? '');
  const trSubcategory = useTr(c?.subcategory ?? '');

  // Case Selector view when /cmd/cases is visited without :ticketId
  if (!ticketId) {
    const candidates = (queueQuery.data ?? []).filter(
      (item) => !item.restricted || canRevealIdentity,
    );

    return (
      <div className="flex flex-col gap-6">
        <PageHeader title={trTitle} subtitle={trSub} />

        <Card>
          <div className="flex flex-col gap-4 max-w-[680px]">
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trSelectorTitle}
            </h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (selectedInput.trim()) {
                  navigate(`/cmd/cases/${encodeURIComponent(selectedInput.trim())}`);
                }
              }}
              className="flex flex-col sm:flex-row gap-3"
            >
              <Input
                value={selectedInput}
                onChange={(e) => setSelectedInput(e.target.value)}
                placeholder="GRV-20261110-0017"
                aria-label="Ticket ID"
              />
              <Button type="submit" icon={<FolderSearch className="w-4 h-4" strokeWidth={1.75} />}>
                Inspect Case
              </Button>
            </form>
          </div>
        </Card>

        {queueQuery.isLoading ? (
          <SkeletonCard lines={5} />
        ) : candidates.length === 0 ? (
          <EmptyState
            icon={<FileSearch className="w-6 h-6" strokeWidth={1.75} />}
            title="No cases available to inspect"
            description="Open the Review Queue or submit a citizen grievance to inspect Policy Gate decisions and RAG evidence."
            action={
              <Link to="/cmd/queue">
                <Button variant="secondary">Review Queue</Button>
              </Link>
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {candidates.slice(0, 12).map((item) => (
              <Card
                key={item.ticket_id}
                className="flex flex-col justify-between gap-3 hover:bg-[var(--surface-alt)] transition-colors duration-120"
              >
                <div className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-code text-[13px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                      {item.ticket_id}
                    </span>
                    <PriorityChip score={item.priority_score} band={item.priority_band} />
                  </div>
                  <div className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                    {item.category}
                  </div>
                  <p className="text-[13px] line-clamp-2" style={{ color: 'var(--text)' }}>
                    {item.summary_en}
                  </p>
                  <UnverifiedAiBadge className="self-start" />
                </div>
                <div className="flex items-center justify-between pt-2 hairline-t">
                  <span className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {item.rule_applied}
                  </span>
                  <Link
                    to={`/cmd/cases/${encodeURIComponent(item.ticket_id)}`}
                    className="text-[13px] font-semibold inline-flex items-center gap-1"
                    style={{ color: 'var(--primary-text)' }}
                  >
                    <span>Inspect</span>
                    <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                  </Link>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={`${trTitle} · ${ticketId}`}
        subtitle={c ? `${trCategory}${trSubcategory ? ` · ${trSubcategory}` : ''}` : trSub}
        actions={
          <>
            {c?.trace_url ? (
              <a
                href={c.trace_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex"
              >
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<ArrowUpRight className="w-4 h-4" strokeWidth={1.75} />}
                >
                  Open in Langfuse
                </Button>
              </a>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void caseQuery.refetch()}
              loading={caseQuery.isFetching}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              Refresh
            </Button>
          </>
        }
      />

      {caseQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(caseQuery.error, `Unable to fetch case ${ticketId}`)}
          onRetry={() => void caseQuery.refetch()}
        />
      ) : null}

      {caseQuery.isLoading || !c ? (
        <div className="grid grid-cols-1 gap-4">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={5} />
        </div>
      ) : (
        <>
          {/* Top Case Identity & Status Strip */}
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="font-mono-code text-[15px] font-bold" style={{ color: 'var(--primary-text)' }}>
                  {c.ticket_id}
                </span>
                <StatusChip label={c.status} />
                <PriorityChip
                  score={c.priority_score}
                  band={c.priority_band}
                  factors={c.priority_factors}
                />
                <StatusChip label={sla.text} tone={sla.tone} />
                {c.sensitive ? (
                  <StatusChip
                    label="Sensitive"
                    tone="danger"
                    icon={<Lock className="w-3.5 h-3.5" strokeWidth={1.75} />}
                  />
                ) : null}
                {c.identity_hiding ? (
                  <StatusChip
                    label="Identity-Hiding"
                    tone="warning"
                    icon={<ShieldAlert className="w-3.5 h-3.5" strokeWidth={1.75} />}
                  />
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-3 text-[12px]" style={{ color: 'var(--text-muted)' }}>
                <span><Tr text="Last action" />:</span>
                <ActorBadge actor={c.last_actor} />
                {c.incident_id ? (
                  <Link
                    to={`/cmd/duplicates?incident=${encodeURIComponent(c.incident_id)}`}
                    className="font-mono-code font-semibold underline"
                    style={{ color: 'var(--primary-text)' }}
                  >
                    {c.incident_id}
                  </Link>
                ) : null}
              </div>
            </div>

            {c.sensitive ? (
              <div
                className="mt-4 rounded-[12px] p-3 flex items-start gap-2.5 text-[13px]"
                style={{
                  backgroundColor: 'var(--danger-bg)',
                  border: '1px solid var(--danger)',
                  color: 'var(--danger)',
                }}
              >
                <Lock className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                <span>
                  Rule R-01 Active: Sensitive grievances can NEVER be auto-closed by AI_SYSTEM. Only an authorized human officer may resolve or close this case.
                </span>
              </div>
            ) : null}
          </Card>

          {/* Human Actions Bar */}
          <Card padding="sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  onClick={() =>
                    actionMutation.mutate({
                      action: 'accept-ai',
                      payload: { reason: 'Officer accepted AI routing recommendation' },
                    })
                  }
                  loading={actionMutation.isPending}
                  icon={<CheckCircle2 className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnAccept}
                </Button>

                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setRerouteDeptId(c.department_id);
                    setActionText('');
                    setActionModal('reroute');
                  }}
                  icon={<Route className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnReroute}
                </Button>

                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setActionText('');
                    setActionModal('request-info');
                  }}
                  icon={<MessageSquarePlus className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnReqInfo}
                </Button>

                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setActionText('');
                    setActionModal('resolve');
                  }}
                  icon={<UserCheck className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnResolve}
                </Button>

                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => {
                    setActionText('');
                    setActionModal('escalate');
                  }}
                  icon={<AlertTriangle className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnEscalate}
                </Button>
              </div>

              {(c.identity_hiding || c.restricted) && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!canRevealIdentity}
                  title={
                    canRevealIdentity
                      ? 'Privileged audited identity reveal'
                      : 'Only Sensitive Cell or Admin roles can reveal masked identities'
                  }
                  onClick={() => {
                    setActionText('');
                    setActionModal('reveal-identity');
                  }}
                  icon={<Eye className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trBtnReveal}
                </Button>
              )}
            </div>
          </Card>

          {/* Main 12-Col Detail Grid */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
            {/* Left 7 cols: Citizen Issue, RAG Evidence, Photos, Timeline */}
            <div className="xl:col-span-7 flex flex-col gap-6">
              {/* Citizen Issue + Unverified AI Summary */}
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                    {trCitizenIssue}
                  </h2>
                  <span className="font-mono-code text-[12px]" style={{ color: 'var(--text-muted)' }}>
                    Citizen: {c.citizen_pseudonym} · Lang: {c.language.toUpperCase()}
                  </span>
                </div>

                {c.revealed_identity ? (
                  <div
                    className="mb-4 rounded-[12px] p-3 text-[13px] flex flex-col gap-1"
                    style={{ backgroundColor: 'var(--warning-bg)', border: '1px solid var(--warning)', color: 'var(--text)' }}
                  >
                    <div className="font-semibold inline-flex items-center gap-1.5">
                      <Eye className="w-4 h-4" strokeWidth={1.75} />
                      <span>Identity Revealed (Audited)</span>
                    </div>
                    <div>
                      {c.revealed_identity.full_name} · {c.revealed_identity.email} · {c.revealed_identity.mobile_number}
                    </div>
                    {c.revealed_identity.reason ? (
                      <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                        Reason: {c.revealed_identity.reason}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div
                    className="rounded-[12px] p-3.5"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="text-[12px] font-semibold mb-1.5" style={{ color: 'var(--text-muted)' }}>
                      Original submission ({c.language.toUpperCase()})
                    </div>
                    <p className="text-[14px] leading-6 whitespace-pre-wrap" style={{ color: 'var(--text)' }}>
                      {c.description_original || '—'}
                    </p>
                  </div>

                  <div
                    className="rounded-[12px] p-3.5"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                      <span className="text-[12px] font-semibold whitespace-nowrap" style={{ color: 'var(--text-muted)' }}>
                        <Tr text="English working translation" />
                      </span>
                      <UnverifiedAiBadge />
                    </div>
                    <p className="text-[14px] leading-6 whitespace-pre-wrap" style={{ color: 'var(--text)' }}>
                      {trDescEn || '—'}
                    </p>
                  </div>
                </div>

                <div className="mt-4 pt-4 hairline-t flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                  <div className="flex flex-col gap-1.5 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                        {trAiSummary}
                      </span>
                      <UnverifiedAiBadge />
                    </div>
                    <p className="text-[14px] leading-6" style={{ color: 'var(--text)' }}>
                      {trSummary}
                    </p>
                  </div>
                  <div className="shrink-0">
                    <SentimentChip sentiment={c.sentiment} />
                  </div>
                </div>
              </Card>

              {/* RAG Case Memory Evidence Panel */}
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-2">
                    <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                      {trRagPanel}
                    </h2>
                    <UnverifiedAiBadge />
                  </div>
                  {c.rag_evidence.median_days !== null && c.rag_evidence.median_days !== undefined ? (
                    <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      Median resolution: {c.rag_evidence.median_days}d
                    </span>
                  ) : null}
                </div>

                <div
                  className="rounded-[10px] p-3 mb-4 flex items-start gap-2 text-[12px]"
                  style={{ backgroundColor: 'var(--info-bg)', color: 'var(--info)', border: '1px solid var(--border)' }}
                >
                  <Info className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>{trRagDisclaimer}</span>
                </div>

                {c.rag_evidence.precedents.length === 0 ? (
                  <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                    No matching historical RAG precedents were attached to this case.
                  </p>
                ) : (
                  <div className="flex flex-col gap-3">
                    {c.rag_evidence.precedents.map((p) => (
                      <div
                        key={p.case_id}
                        className="rounded-[12px] p-3.5 flex flex-col gap-1.5"
                        style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-mono-code text-[12px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                              {p.case_id}
                            </span>
                            <StatusChip label={p.status} />
                          </div>
                          <div className="flex items-center gap-3 font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                            <span>Sim: {formatConfidence(p.similarity_score)}</span>
                            {p.resolution_days !== null && p.resolution_days !== undefined ? (
                              <span>{p.resolution_days}d</span>
                            ) : null}
                          </div>
                        </div>
                        <p className="text-[13px] leading-5" style={{ color: 'var(--text)' }}>
                          {p.resolution_text || 'Resolved without text summary'}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              {/* Before / After Photos & AI Verification */}
              <Card>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-2">
                    <Camera className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
                    <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                      {trPhotosTitle}
                    </h2>
                  </div>
                  {c.ai_photo_check ? <UnverifiedAiBadge label="AI check (unverified)" /> : null}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                      Before photo
                    </span>
                    {c.before_photo_url ? (
                      <img
                        src={c.before_photo_url}
                        alt="Before resolution"
                        loading="lazy"
                        className="w-full aspect-[4/3] object-cover rounded-[12px] hairline"
                      />
                    ) : (
                      <div
                        className="w-full aspect-[4/3] rounded-[12px] hairline flex items-center justify-center text-[12px]"
                        style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                      >
                        No before photo uploaded
                      </div>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <span className="text-[12px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                      After photo
                    </span>
                    {c.after_photo_url ? (
                      <img
                        src={c.after_photo_url}
                        alt="After resolution"
                        loading="lazy"
                        className="w-full aspect-[4/3] object-cover rounded-[12px] hairline"
                      />
                    ) : (
                      <div
                        className="w-full aspect-[4/3] rounded-[12px] hairline flex items-center justify-center text-[12px]"
                        style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                      >
                        No after photo uploaded yet
                      </div>
                    )}
                  </div>
                </div>

                {c.ai_photo_check ? (
                  <div
                    className="mt-4 rounded-[12px] p-3.5 flex flex-col gap-1.5"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                          Appears resolved:
                        </span>
                        <StatusChip label={c.ai_photo_check.appears_resolved.toUpperCase()} />
                      </div>
                      <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        Conf: {formatConfidence(c.ai_photo_check.confidence)}
                      </span>
                    </div>
                    <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                      {c.ai_photo_check.observations}
                    </p>
                  </div>
                ) : null}
              </Card>
            </div>

            {/* Right 5 cols: Policy Gate Panel & Timeline */}
            <div className="xl:col-span-5 flex flex-col gap-6">
              <Card>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-2">
                    <Scale className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
                    <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                      {trPolicyPanel}
                    </h2>
                  </div>
                  <UnverifiedAiBadge />
                </div>

                <div className="flex flex-col gap-3">
                  {/* Category Master Source of Truth Row */}
                  <div
                    className="rounded-[12px] p-3 text-[12px] flex flex-col gap-1.5"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold" style={{ color: 'var(--text)' }}>
                        Category Master Row
                      </span>
                      <span className="font-mono-code font-semibold" style={{ color: 'var(--primary-text)' }}>
                        {c.master_row?.category_id ?? c.category_id}
                      </span>
                    </div>
                    <div style={{ color: 'var(--text-muted)' }}>
                      {c.category} {c.subcategory ? `· ${c.subcategory}` : ''}
                    </div>
                    <div style={{ color: 'var(--text-muted)' }}>
                      Department: <strong style={{ color: 'var(--text)' }}>{c.department}</strong> · SLA:{' '}
                      <span className="font-mono-code tabular-nums">{c.sla_days}d</span>
                    </div>
                    {c.master_row?.default_assignee ? (
                      <div style={{ color: 'var(--text-muted)' }}>
                        Default assignee: {c.master_row.default_assignee}
                      </div>
                    ) : null}
                  </div>

                  {/* Exact Policy Gate Decision */}
                  {c.policy_decision ? (
                    <div
                      className="rounded-[12px] p-3.5 flex flex-col gap-2"
                      style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span
                          className="font-mono-code text-[12px] font-semibold px-2 py-0.5 rounded-[6px]"
                          style={{ backgroundColor: 'var(--primary-soft)', color: 'var(--primary-text)' }}
                        >
                          {c.policy_decision.rule_applied}
                        </span>
                        <StatusChip label={c.policy_decision.decision} tone="primary" />
                      </div>
                      <p className="text-[13px] leading-5" style={{ color: 'var(--text)' }}>
                        {c.policy_decision.reasoning}
                      </p>
                      <div className="pt-2 hairline-t flex items-center justify-between text-[12px] font-mono-code tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        <span>Final conf: {formatConfidence(c.policy_decision.confidence.final)}</span>
                        <span>{formatPercent(c.policy_decision.confidence.final)}</span>
                      </div>
                    </div>
                  ) : null}

                  {/* Rule 02 Holistic Priority Breakdown */}
                  <div
                    className="rounded-[12px] p-3 text-[12px]"
                    style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                  >
                    <div className="flex items-center justify-between font-semibold mb-1" style={{ color: 'var(--text)' }}>
                      <span>Holistic Priority Breakdown (Rule 02)</span>
                      <span className="font-mono-code tabular-nums">{c.priority_score}/100</span>
                    </div>
                    <div style={{ color: 'var(--text-muted)' }}>
                      40% Severity ({c.priority_factors.severity ?? '—'}) · 35% Urgency ({c.priority_factors.urgency ?? '—'}) · 25% Affected Pop. ({c.priority_factors.affected_population ?? '—'})
                    </div>
                    <div className="mt-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      Duplicate report count is strictly excluded from priority scoring.
                    </div>
                  </div>
                </div>
              </Card>

              {/* Case Timeline with Strict Actor Badges */}
              <Card>
                <div className="flex items-center justify-between gap-2 mb-4">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
                    <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                      {trTimelineTitle}
                    </h2>
                  </div>
                  <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                    {c.timeline.length} events
                  </span>
                </div>

                {c.timeline.length === 0 ? (
                  <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                    No timeline events recorded yet.
                  </p>
                ) : (
                  <ul className="flex flex-col divide-y divide-[var(--border)]">
                    {c.timeline.map((ev) => (
                      <TimelineRow key={ev.event_id} ev={ev} />
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>

          {/* Action Dialog Modal */}
          <Modal
            open={actionModal !== null}
            onClose={() => setActionModal(null)}
            title={
              actionModal === 'reroute'
                ? trBtnReroute
                : actionModal === 'request-info'
                  ? trBtnReqInfo
                  : actionModal === 'resolve'
                    ? trBtnResolve
                    : actionModal === 'escalate'
                      ? trBtnEscalate
                      : trBtnReveal
            }
            subtitle={`${c.ticket_id} · Actor: HUMAN (${user?.email ?? 'Officer'})`}
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!actionModal) return;
                if (actionModal === 'reroute') {
                  actionMutation.mutate({
                    action: 'reroute',
                    payload: { department_id: rerouteDeptId, reason: actionText.trim() },
                  });
                } else if (actionModal === 'request-info') {
                  actionMutation.mutate({
                    action: 'request-info',
                    payload: { message: actionText.trim(), reason: actionText.trim() },
                  });
                } else if (actionModal === 'resolve') {
                  actionMutation.mutate({
                    action: 'resolve',
                    payload: { resolution_note: actionText.trim(), reason: actionText.trim() },
                  });
                } else if (actionModal === 'escalate') {
                  actionMutation.mutate({
                    action: 'escalate',
                    payload: { reason: actionText.trim() },
                  });
                } else if (actionModal === 'reveal-identity') {
                  actionMutation.mutate({
                    action: 'reveal-identity',
                    payload: { reason: actionText.trim() },
                  });
                }
              }}
              className="flex flex-col gap-4"
            >
              {actionModal === 'reroute' ? (
                <Select
                  label="Target department"
                  value={rerouteDeptId}
                  onChange={(e) => setRerouteDeptId(e.target.value)}
                  required
                >
                  <option value="">Select department</option>
                  {(departmentsQuery.data ?? []).map((dept) => (
                    <option key={dept.department_id} value={dept.department_id}>
                      {dept.department_id} · {dept.department_name}
                    </option>
                  ))}
                </Select>
              ) : null}

              {actionModal === 'reveal-identity' ? (
                <div
                  className="rounded-[10px] p-3 text-[12px]"
                  style={{ backgroundColor: 'var(--warning-bg)', color: 'var(--warning)', border: '1px solid var(--warning)' }}
                >
                  This privileged reveal is permanently logged to the immutable audit ledger with your officer ID and justification.
                </div>
              ) : null}

              <Textarea
                label={
                  actionModal === 'request-info'
                    ? 'Message to citizen'
                    : actionModal === 'resolve'
                      ? 'Human officer resolution note'
                      : 'Audit reason / justification'
                }
                value={actionText}
                onChange={(e) => setActionText(e.target.value)}
                required
                placeholder="Enter detailed operational reasoning..."
              />

              <div className="flex items-center justify-end gap-2 pt-1">
                <Button variant="ghost" onClick={() => setActionModal(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant={actionModal === 'escalate' ? 'danger' : 'primary'}
                  loading={actionMutation.isPending}
                >
                  Confirm Action
                </Button>
              </div>
            </form>
          </Modal>
        </>
      )}
    </div>
  );
};
