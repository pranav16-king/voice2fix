import React from 'react';
import {
  AlertTriangle,
  Bot,
  Clock,
  Eye,
  GitBranch,
  History,
  Layers,
  MapPin,
  Scale,
  ShieldAlert,
} from 'lucide-react';
import type { DepartmentGrievanceDetailResponse } from '../../api/departmentPortal';
import type { WorkOrder } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { EscalationPanel } from '../../components/escalation/Escalation';
import { TaskBoard } from '../../components/tasks/TaskBoard';
import { SecurityNotice } from '../../components/security/SecurityNotice';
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
      <Card className="h-full min-h-[260px] flex flex-col items-center justify-center text-center gap-2">
        <Eye className="w-7 h-7 text-muted" strokeWidth={1.75} />
        <div className="text-[14px] font-semibold text-ink">
          <Tr text="Select a grievance to inspect" />
        </div>
        <p className="text-[12px] text-muted max-w-[240px]">
          <Tr text="Click any row to view its live timeline, duplicate incident cluster, policy decision, risk assessment, and RAG precedents." />
        </p>
      </Card>
    );
  }

  if (isLoading && !detail) {
    return <SkeletonCard lines={8} />;
  }

  if (isError) {
    return (
      <Card className="flex flex-col gap-3">
        <div className="flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-block shrink-0 mt-0.5" strokeWidth={1.75} />
          <div>
            <div className="text-[13px] font-semibold text-ink">
              <Tr text="Unable to load case intelligence" />
            </div>
            <p className="text-[12px] text-muted mt-0.5">{errorText}</p>
          </div>
        </div>
        <Button size="sm" variant="secondary" onClick={onRetry} className="self-start">
          <Tr text="Retry" />
        </Button>
      </Card>
    );
  }

  const t = detail?.ticket;
  const cluster = detail?.incident_cluster;
  const policy = detail?.policy_decision;
  const risk = detail?.risk_assessment;
  const rag = detail?.rag_precedents ?? [];
  const timeline = detail?.timeline ?? [];

  return (
    <Card className="flex flex-col gap-4 sticky top-[72px] max-h-[calc(100dvh-96px)] overflow-y-auto">
      {/* Header */}
      <div className="flex items-start justify-between gap-2 pb-3 border-b border-line">
        <div className="min-w-0">
          <div className="text-[11px] font-semibold text-muted uppercase tracking-wide">
            <Tr text="Case Details" />
          </div>
          <div className="font-mono-code text-[14px] font-semibold text-ink mt-0.5">
            {selectedOrder.ticket_id}
          </div>
          <div className="font-mono-code text-[11px] text-muted">
            {selectedOrder.workorder_id}
          </div>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => onOpenFullModal(selectedOrder)}
          icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} />}
        >
          <Tr text="Full Case" />
        </Button>
      </div>

      {/* Chips */}
      <div className="flex flex-wrap items-center gap-1.5">
        <StatusChip label={selectedOrder.status} />
        <StatusChip label={`${selectedOrder.priority_score} ${selectedOrder.priority_band}`} />
        <StatusChip
          label={slaLabel}
          tone={slaTone}
          icon={<Clock className="w-3 h-3 shrink-0" strokeWidth={1.75} />}
        />
        {t?.restricted || selectedOrder.restricted ? (
          <StatusChip label="Protected" tone="warning" icon={<ShieldAlert className="w-3 h-3" />} />
        ) : null}
      </div>

      <SecurityNotice ticketId={selectedOrder.ticket_id} />
      <EscalationPanel ticketId={selectedOrder.ticket_id} />
      <TaskBoard ticketId={selectedOrder.ticket_id} />

      {/* Summary & Location */}
      <div className="rounded-[10px] bg-raised border border-line p-3 flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-[12px] font-semibold text-muted">
            {t?.category || selectedOrder.category}
            {(t?.subcategory || selectedOrder.subcategory) ? ` · ${t?.subcategory || selectedOrder.subcategory}` : ''}
          </span>
          <UnverifiedAiBadge />
        </div>
        <p className="text-[13px] leading-snug text-ink">
          {t?.summary_en || selectedOrder.summary_en}
        </p>
        <div className="text-[12px] text-muted inline-flex items-center gap-1 pt-1 border-t border-line">
          <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
          <span>
            {t?.location ||
              [t?.locality, t?.taluka].filter(Boolean).join(', ') ||
              selectedOrder.location ||
              [selectedOrder.locality, selectedOrder.taluka].filter(Boolean).join(', ') ||
              'Location not provided'}
          </span>
        </div>
      </div>

      {/* Incident Cluster (Agent 4 — Dedup) */}
      {cluster ? (
        <div className="rounded-[10px] bg-raised border border-line p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Layers className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
              <Tr text="Incident Cluster" />
            </span>
            <span className="font-mono-code text-[11px] text-muted">{cluster.incident_id}</span>
          </div>
          <div className="flex items-center justify-between text-[12px]">
            <span className="text-muted">
              <strong className="text-ink tabular-nums">{cluster.member_count}</strong> <Tr text="reports" /> ·{' '}
              <strong className="text-ink tabular-nums">{cluster.unique_reporters}</strong> <Tr text="citizens" />
            </span>
            {cluster.is_chronic ? <StatusChip label="Chronic" tone="danger" /> : null}
          </div>
          {cluster.members.length > 1 ? (
            <div className="flex flex-wrap gap-1 pt-1">
              {cluster.members.slice(0, 6).map((m) => (
                <span
                  key={m.ticket_id}
                  className="font-mono-code text-[10px] px-1.5 py-0.5 rounded bg-surface border border-line text-muted"
                >
                  {m.ticket_id}
                </span>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Policy Decision (Agent 3) */}
      {policy ? (
        <div className="rounded-[10px] bg-raised border border-line p-3 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Scale className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
              <Tr text="Policy Decision" />
            </span>
            <div className="flex items-center gap-1.5 flex-wrap">
              <UnverifiedAiBadge label="AI estimate · unverified" />
              <StatusChip label={policy.decision} />
            </div>
          </div>
          <div className="text-[11px] text-muted font-mono-code">
            {policy.rule_applied} · conf {Math.round(policy.confidence_final * 100)}%
          </div>
          <p className="text-[12px] text-ink leading-snug">{policy.reasoning}</p>
          <p className="text-[11px] text-muted border-t border-line pt-1">
            <Tr text="Automated policy estimate — officer verification required." />
          </p>
        </div>
      ) : null}

      {/* Predictive SLA Risk (Agent 5) */}
      {risk ? (
        <div className="rounded-[10px] bg-raised border border-line p-3 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <Bot className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
              <Tr text="Predictive SLA Risk" />
            </span>
            <div className="flex items-center gap-1.5 flex-wrap">
              <UnverifiedAiBadge label="AI estimate · unverified" />
              <StatusChip label={`${Math.round(risk.risk * 100)}% · ${risk.band}`} />
            </div>
          </div>
          <p className="text-[12px] text-muted leading-snug">
            {risk.explanation || risk.basis_text}
          </p>
          {risk.low_data ? (
            <span className="text-[11px] text-ask font-medium">
              <Tr text="Low historical sample size" /> (n={risk.sample_size_n})
            </span>
          ) : null}
          <p className="text-[11px] text-muted border-t border-line pt-1">
            <Tr text="Statistical estimate from historical data, not a guaranteed SLA outcome." />
          </p>
        </div>
      ) : null}

      {/* RAG Precedents (Agent 2) */}
      {rag.length > 0 ? (
        <div className="rounded-[10px] bg-raised border border-line p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
              <History className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
              <Tr text="RAG Historical Precedents" /> ({rag.length})
            </div>
            <UnverifiedAiBadge label="AI estimate · unverified" />
          </div>
          <div className="flex flex-col gap-1.5">
            {rag.slice(0, 3).map((item, idx) => (
              <div key={idx} className="rounded-[6px] bg-surface border border-line p-2 text-[11px]">
                <div className="flex items-center justify-between gap-2 font-semibold text-ink">
                  <span className="truncate">{item.grievance_id || item.ticket_id || `Case ${idx + 1}`}</span>
                  {item.similarity != null || item.score != null ? (
                    <span className="font-mono-code text-muted shrink-0">
                      {Math.round(((item.similarity ?? item.score ?? 0) as number) * 100)}%
                    </span>
                  ) : null}
                </div>
                {item.resolution_text || item.summary_en ? (
                  <p className="text-muted mt-0.5 line-clamp-2">{item.resolution_text || item.summary_en}</p>
                ) : null}
              </div>
            ))}
          </div>
          <p className="text-[11px] text-muted border-t border-line pt-1">
            <Tr text="Retrieved reference context only — does not verify or decide this ticket." />
          </p>
        </div>
      ) : null}

      {/* Case Timeline */}
      <div className="flex flex-col gap-2 pt-1 border-t border-line">
        <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ink">
          <GitBranch className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} />
          <Tr text="Case Timeline" /> ({timeline.length})
        </div>
        {timeline.length === 0 ? (
          <p className="text-[12px] text-muted">
            <Tr text="No timeline events recorded yet." />
          </p>
        ) : (
          <ol className="flex flex-col gap-2 pl-2 border-l border-line">
            {timeline.map((ev) => (
              <li key={ev.event_id} className="pl-2.5 relative text-[12px]">
                <span className="w-2 h-2 rounded-full bg-accent absolute -left-[5px] top-1.5" />
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{ev.event_type.replace(/_/g, ' ')}</span>
                  <span className="text-[10px] text-muted shrink-0">{ev.actor}</span>
                </div>
                {ev.reasoning ? <p className="text-muted mt-0.5 line-clamp-2">{ev.reasoning}</p> : null}
                {ev.created_at ? (
                  <div className="text-[10px] text-muted mt-0.5">
                    {new Date(ev.created_at).toLocaleString()}
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </div>
    </Card>
  );
};
