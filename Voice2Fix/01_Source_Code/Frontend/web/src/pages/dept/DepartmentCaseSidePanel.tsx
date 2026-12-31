import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Clock,
  Eye,
  GitBranch,
  History,
  ImageOff,
  Layers,
  Lock,
  MapPin,
  Paperclip,
  Scale,
} from 'lucide-react';
import { BACKEND_ORIGIN, getStoredToken, resolveApiUrl } from '../../api/client';
import type { DepartmentGrievanceDetailResponse } from '../../api/departmentPortal';
import type { WorkOrder } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { EscalationPanel } from '../../components/escalation/Escalation';
import { TaskBoard } from '../../components/tasks/TaskBoard';
import { SecurityNotice } from '../../components/security/SecurityNotice';
import { formatIstShort } from '../../utils/formatters';
import { Button, Card, SkeletonCard, StatusChip, UnverifiedAiBadge } from '../../components/ui/Primitives';

interface Props {
  selectedOrder: WorkOrder | null;
  detail?: DepartmentGrievanceDetailResponse;
  isLoading: boolean;
  isError: boolean;
  errorText?: string;
  onRetry: () => void;
  onOpenFullModal: (wo: WorkOrder) => void;
  slaLabel: string;
  slaTone: 'danger' | 'warning' | 'info' | 'neutral' | 'success';
}

const LOCAL_MEDIA_PATTERN = /^\/?(?:api\/)?media\/file\/([\w.-]+)$/i;

function parseProtectedMediaEndpoint(raw?: string | null): string | null {
  if (!raw || typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;

  const relMatch = LOCAL_MEDIA_PATTERN.exec(trimmed);
  if (relMatch?.[1] && !relMatch[1].includes('..')) {
    return resolveApiUrl(`/media/file/${relMatch[1]}`);
  }

  if (/^https?:\/\//i.test(trimmed)) {
    try {
      const parsed = new URL(trimmed);
      const pathMatch = LOCAL_MEDIA_PATTERN.exec(parsed.pathname);
      if (pathMatch?.[1] && !pathMatch[1].includes('..')) {
        const backendOrigin = new URL(BACKEND_ORIGIN).origin;
        const apiOrigin = /^https?:\/\//i.test(resolveApiUrl(''))
          ? new URL(resolveApiUrl('')).origin
          : window.location.origin;
        if (parsed.origin === backendOrigin || parsed.origin === apiOrigin) {
          return resolveApiUrl(`/media/file/${pathMatch[1]}`);
        }
      }
    } catch {
      return null;
    }
  }
  return null;
}

function getDirectExternalMediaUrl(raw?: string | null): string | null {
  if (!raw || typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (/^https?:\/\//i.test(trimmed) && !parseProtectedMediaEndpoint(trimmed)) {
    return trimmed;
  }
  return null;
}

export const AuthenticatedMediaImage: React.FC<{
  src?: string | null;
  alt: string;
  className?: string;
  fallbackLabel?: string;
}> = ({ src, alt, className = '', fallbackLabel = 'Preview unavailable' }) => {
  const protectedUrl = parseProtectedMediaEndpoint(src);
  const directUrl = getDirectExternalMediaUrl(src);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(protectedUrl));
  const [failed, setFailed] = useState<boolean>(false);

  useEffect(() => {
    setFailed(false);
    if (!protectedUrl) {
      setBlobUrl(null);
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    let createdUrl: string | null = null;
    setLoading(true);
    setBlobUrl(null);

    const token = getStoredToken();
    fetch(protectedUrl, {
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      signal: controller.signal,
    })
      .then((res) => {
        if (!res.ok) throw new Error(`Media load failed (${res.status})`);
        return res.blob();
      })
      .then((blob) => {
        if (controller.signal.aborted) return;
        createdUrl = URL.createObjectURL(blob);
        setBlobUrl(createdUrl);
        setLoading(false);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setFailed(true);
        setLoading(false);
      });

    return () => {
      controller.abort();
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [protectedUrl]);

  const resolvedSrc = protectedUrl ? blobUrl : directUrl;

  if (loading) {
    return (
      <div
        className={`v2f-skeleton rounded-[8px] border border-line ${className}`}
        aria-label={`Loading ${alt}`}
      />
    );
  }

  if (!resolvedSrc || failed) {
    return (
      <div
        className={`rounded-[8px] border border-line bg-raised flex flex-col items-center justify-center gap-1.5 p-3 text-center text-muted ${className}`}
      >
        <ImageOff className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <span className="text-[11px] font-medium">
          <Tr text={fallbackLabel} />
        </span>
      </div>
    );
  }

  return (
    <img
      src={resolvedSrc}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={`rounded-[8px] border border-line object-cover ${className}`}
    />
  );
};

function formatSafePct(value: unknown): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  const pct = value <= 1 && value >= 0 ? value * 100 : value;
  return `${Math.round(pct)}%`;
}

export const DepartmentCaseSidePanel: React.FC<Props> = ({
  selectedOrder,
  detail,
  isLoading,
  isError,
  errorText,
  onRetry,
  onOpenFullModal,
  slaLabel,
  slaTone,
}) => {
  if (!selectedOrder) {
    return (
      <Card className="min-h-[240px] flex flex-col items-center justify-center text-center gap-2">
        <Eye className="w-6 h-6 text-muted" strokeWidth={1.75} aria-hidden="true" />
        <div className="text-[14px] font-semibold text-ink">
          <Tr text="Select a grievance to inspect" />
        </div>
        <p className="text-[12px] text-muted max-w-[240px]">
          <Tr text="Click any row to view its live timeline, duplicate incident cluster, policy decision, risk assessment, and RAG precedents." />
        </p>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card className="flex flex-col gap-3">
        <div className="flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-block shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <div>
            <div className="text-[13px] font-semibold text-ink">
              <Tr text="Unable to load case intelligence" />
            </div>
            <p className="text-[12px] text-muted mt-0.5">{errorText || 'Request failed.'}</p>
          </div>
        </div>
        <Button size="sm" variant="secondary" onClick={onRetry} className="self-start">
          <Tr text="Retry" />
        </Button>
      </Card>
    );
  }

  const loadingDetails = isLoading && !detail;

  const t = detail?.ticket;
  const cluster = detail?.incident_cluster;
  const clusterMembers = Array.isArray(cluster?.members) ? cluster.members : [];
  const policy = detail?.policy_decision;
  const risk = detail?.risk_assessment;
  const rag = Array.isArray(detail?.rag_precedents) ? detail.rag_precedents.filter(Boolean) : [];
  const timeline = Array.isArray(detail?.timeline) ? detail.timeline.filter(Boolean) : [];
  const attachments = Array.isArray(detail?.attachments)
    ? detail.attachments.filter((a) => Boolean(a && a.url))
    : [];

  const isProtected = Boolean(
    t?.restricted ||
      t?.sensitive ||
      t?.identity_hiding ||
      selectedOrder.restricted ||
      selectedOrder.sensitive ||
      selectedOrder.identity_hiding,
  );

  const locationText =
    t?.location ||
    [t?.locality, t?.taluka].filter(Boolean).join(', ') ||
    selectedOrder.location ||
    [selectedOrder.locality, selectedOrder.taluka].filter(Boolean).join(', ') ||
    'Location not provided';

  const statusText = t?.status || selectedOrder.status || 'OPEN';
  const priorityScore = t?.priority_score ?? selectedOrder.priority_score ?? 0;
  const priorityBand = t?.priority_band || selectedOrder.priority_band || 'UNKNOWN';
  const summaryText = t?.summary_en || selectedOrder.summary_en || 'No summary available';
  const categoryText = t?.category || selectedOrder.category || 'General';
  const subcategoryText = t?.subcategory || selectedOrder.subcategory || '';

  return (
    <Card
      padding="none"
      className="flex flex-col divide-y divide-line lg:sticky lg:top-[72px] lg:max-h-[calc(100dvh-96px)] lg:overflow-y-auto"
    >
      {/* Header */}
      <div className="px-4 py-3.5 flex flex-col gap-3">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold text-muted uppercase tracking-wide">
              <Tr text="Case Details" />
            </div>
            <div className="font-mono-code text-[14px] font-semibold text-ink mt-0.5 truncate">
              {selectedOrder.ticket_id}
            </div>
            <div className="font-mono-code text-[11px] text-muted truncate">
              {selectedOrder.workorder_id}
            </div>
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => onOpenFullModal(selectedOrder)}
            icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />}
          >
            <Tr text="Full Case" />
          </Button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <StatusChip label={statusText} />
          <StatusChip label={`${priorityScore} ${priorityBand}`} />
          <StatusChip
            label={slaLabel}
            tone={slaTone}
            icon={<Clock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
          />
          {isProtected ? (
            <StatusChip
              label="Protected"
              tone="warning"
              icon={<Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
            />
          ) : null}
        </div>
      </div>

      {loadingDetails ? (
        <div className="p-4">
          <SkeletonCard lines={6} />
        </div>
      ) : (
        <>
      {/* Summary & Location */}
      <section className="px-4 py-3.5 flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-[12px] font-semibold text-muted">
            {categoryText}
            {subcategoryText ? ` · ${subcategoryText}` : ''}
          </span>
          <UnverifiedAiBadge />
        </div>
        <p className="text-[13px] leading-5 text-ink">{summaryText}</p>
        <div className="text-[12px] text-muted inline-flex items-center gap-1.5 pt-0.5">
          <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="min-w-0 break-words">{locationText}</span>
        </div>
      </section>

      {/* Evidence & Attachments */}
      {attachments.length > 0 || isProtected ? (
        <section className="px-4 py-3.5 flex flex-col gap-2">
          <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
            <Paperclip className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
            <Tr text="Evidence & Attachments" /> ({attachments.length})
          </div>
          {isProtected && attachments.length === 0 ? (
            <div className="flex items-center gap-2 text-[12px] text-ask">
              <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>
                <Tr text="Restricted evidence is withheld to protect reporter privacy." />
              </span>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              {attachments.slice(0, 4).map((att) => (
                <div key={att.att_id || att.url} className="flex flex-col gap-1 min-w-0">
                  <AuthenticatedMediaImage
                    src={att.thumbnail_url || att.url}
                    alt={att.filename || 'Case attachment'}
                    className="w-full aspect-[4/3]"
                  />
                  <span className="text-[11px] text-muted truncate">
                    {att.filename || 'Attachment'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : null}

      {/* Security Notice, Escalation & Departmental Task Board (hidden when all return null) */}
      <div className="px-4 py-3.5 flex flex-col gap-3 empty:hidden">
        <SecurityNotice ticketId={selectedOrder.ticket_id} />
        <EscalationPanel ticketId={selectedOrder.ticket_id} />
        <TaskBoard ticketId={selectedOrder.ticket_id} />
      </div>

      {/* Incident Cluster (Agent 4 — Dedup) */}
      {cluster ? (
        <section className="px-4 py-3.5 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Layers className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
              <Tr text="Incident Cluster" />
            </span>
            <span className="font-mono-code text-[11px] text-muted truncate">
              {cluster.incident_id}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2 text-[12px]">
            <span className="text-muted">
              <strong className="text-ink tabular-nums">
                {cluster.member_count ?? clusterMembers.length}
              </strong>{' '}
              <Tr text="reports" /> ·{' '}
              <strong className="text-ink tabular-nums">
                {cluster.unique_reporters ?? '—'}
              </strong>{' '}
              <Tr text="citizens" />
            </span>
            {cluster.is_chronic ? <StatusChip label="Chronic" tone="danger" /> : null}
          </div>
          {clusterMembers.length > 1 ? (
            <div className="flex flex-wrap gap-1">
              {clusterMembers.slice(0, 6).map((m, idx) => (
                <span
                  key={m.ticket_id || `member-${idx}`}
                  className="font-mono-code text-[10px] px-1.5 py-0.5 rounded-[4px] bg-raised border border-line text-muted"
                >
                  {m.ticket_id}
                </span>
              ))}
              {clusterMembers.length > 6 ? (
                <span className="text-[10px] px-1.5 py-0.5 text-muted tabular-nums">
                  +{clusterMembers.length - 6} more
                </span>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}

      {/* Policy Decision (Agent 3) */}
      {policy ? (
        <section className="px-4 py-3.5 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Scale className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
              <Tr text="Policy Decision" />
            </span>
            <div className="flex items-center gap-1.5 flex-wrap">
              <UnverifiedAiBadge label="AI estimate · unverified" />
              <StatusChip label={policy.decision || 'UNKNOWN'} />
            </div>
          </div>
          <div className="text-[11px] text-muted font-mono-code tabular-nums">
            {policy.rule_applied || '—'} · conf {formatSafePct(policy.confidence_final)}
          </div>
          <p className="text-[12px] text-ink leading-5">
            {policy.reasoning || 'No reasoning recorded.'}
          </p>
          <p className="text-[11px] text-muted pt-1">
            <Tr text="Automated policy estimate — officer verification required." />
          </p>
        </section>
      ) : null}

      {/* Predictive SLA Risk (Agent 5) */}
      {risk ? (
        <section className="px-4 py-3.5 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Bot className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
              <Tr text="Predictive SLA Risk" />
            </span>
            <div className="flex items-center gap-1.5 flex-wrap">
              <UnverifiedAiBadge label="AI estimate · unverified" />
              <StatusChip label={`${formatSafePct(risk.risk)} · ${risk.band || 'UNKNOWN'}`} />
            </div>
          </div>
          <p className="text-[12px] text-muted leading-5">
            {risk.explanation || risk.basis_text || 'No statistical rationale recorded.'}
          </p>
          {risk.low_data ? (
            <span className="text-[11px] text-ask font-medium tabular-nums">
              <Tr text="Low historical sample size" /> (n={risk.sample_size_n ?? '—'})
            </span>
          ) : null}
          <p className="text-[11px] text-muted pt-1">
            <Tr text="Statistical estimate from historical data, not a guaranteed SLA outcome." />
          </p>
        </section>
      ) : null}

      {/* RAG Precedents (Agent 2) */}
      {rag.length > 0 ? (
        <section className="px-4 py-3.5 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <History className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
              <Tr text="RAG Historical Precedents" /> ({rag.length})
            </div>
            <UnverifiedAiBadge label="AI estimate · unverified" />
          </div>
          <ul className="flex flex-col divide-y divide-line">
            {rag.slice(0, 3).map((item, idx) => {
              const sim = item.similarity ?? item.score;
              return (
                <li key={item.grievance_id || item.ticket_id || `rag-${idx}`} className="py-2 first:pt-0 last:pb-0 text-[12px]">
                  <div className="flex items-center justify-between gap-2 font-semibold text-ink">
                    <span className="font-mono-code text-[11px] truncate">
                      {item.grievance_id || item.ticket_id || `Case ${idx + 1}`}
                    </span>
                    {typeof sim === 'number' && Number.isFinite(sim) ? (
                      <span className="font-mono-code text-[11px] text-muted shrink-0 tabular-nums">
                        {formatSafePct(sim)}
                      </span>
                    ) : null}
                  </div>
                  {item.resolution_text || item.summary_en ? (
                    <p className="text-muted text-[11px] leading-4 mt-0.5 line-clamp-2">
                      {item.resolution_text || item.summary_en}
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ul>
          <p className="text-[11px] text-muted pt-1">
            <Tr text="Retrieved reference context only — does not verify or decide this ticket." />
          </p>
        </section>
      ) : null}

      {/* Case Timeline */}
      <section className="px-4 py-3.5 flex flex-col gap-2.5">
        <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
          <GitBranch className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
          <Tr text="Case Timeline" /> ({timeline.length})
        </div>
        {timeline.length === 0 ? (
          <p className="text-[12px] text-muted">
            <Tr text="No timeline events recorded yet." />
          </p>
        ) : (
          <ol className="flex flex-col gap-2.5 pl-2.5 border-l border-line">
            {timeline.map((ev, idx) => (
              <li key={ev.event_id || `ev-${idx}`} className="pl-2.5 relative text-[12px]">
                <span className="w-2 h-2 rounded-full bg-accent absolute -left-[14.5px] top-1.5" />
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    {(ev.event_type || 'EVENT').replace(/_/g, ' ')}
                  </span>
                  <span className="text-[10px] text-muted shrink-0">
                    {ev.actor || 'SYSTEM'}
                  </span>
                </div>
                {ev.reasoning ? (
                  <p className="text-muted mt-0.5 line-clamp-2 leading-4">{ev.reasoning}</p>
                ) : null}
                {ev.created_at ? (
                  <div className="text-[10px] text-muted mt-0.5 tabular-nums">
                    {formatIstShort(ev.created_at)}
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </section>
        </>
      )}
    </Card>
  );
};
