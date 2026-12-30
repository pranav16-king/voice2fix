import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, ShieldAlert, ShieldCheck } from 'lucide-react';
import { fetchSecurityEventDetail, type SecurityAnalysisResult } from '../../../api/security';
import { getApiErrorMessage } from '../../../api/client';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { formatIstTimestamp } from '../../../utils/formatters';
import { ErrorBanner } from '../../../components/cmd/CommandPrimitives';
import { Modal, SkeletonCard, StatusChip } from '../../../components/ui/Primitives';
import {
  PermissionComparePanel,
  TraceJsonPanel,
  formatSecurityToken,
  formatSourceLabel,
  processingStatusTone,
  severityTone,
} from './shared';
import { EventReviewBox } from './EventReviewBox';

export const EventDetailModal: React.FC<{
  eventId: string | null;
  initialEvent?: SecurityAnalysisResult | null;
  onClose: () => void;
}> = ({ eventId, initialEvent, onClose }) => {
  const trTitle = useTr('Security Event Details');

  const detailQuery = useQuery({
    queryKey: ['cmd', 'security', 'event-detail', eventId],
    queryFn: () => fetchSecurityEventDetail(eventId as string),
    enabled: Boolean(eventId),
    staleTime: 10_000,
    retry: 1,
  });

  const detail = detailQuery.data ?? (initialEvent?.event_id === eventId ? initialEvent : null);

  return (
    <Modal
      open={Boolean(eventId)}
      onClose={onClose}
      title={trTitle}
      subtitle={eventId ? `${eventId}` : undefined}
      size="lg"
    >
      {detailQuery.isLoading && !detail ? (
        <SkeletonCard lines={6} />
      ) : detailQuery.error && !detail ? (
        <ErrorBanner
          message={getApiErrorMessage(detailQuery.error, 'Unable to load security event details')}
          onRetry={() => void detailQuery.refetch()}
        />
      ) : detail ? (
        <div className="flex flex-col gap-4">
          {detailQuery.error ? (
            <ErrorBanner
              message={getApiErrorMessage(
                detailQuery.error,
                'Showing cached event summary; fresh detail fetch failed.',
              )}
              onRetry={() => void detailQuery.refetch()}
            />
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <StatusChip
              label={
                detail.prompt_injection_detected
                  ? 'Prompt Injection Detected'
                  : 'No Injection Detected'
              }
              tone={detail.prompt_injection_detected ? 'danger' : 'success'}
              icon={
                detail.prompt_injection_detected ? (
                  <ShieldAlert className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                ) : (
                  <ShieldCheck className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                )
              }
            />
            <StatusChip label={detail.severity} tone={severityTone(detail.severity)} />
            <StatusChip label={formatSourceLabel(detail.input_source)} tone="neutral" />
            <StatusChip
              label={formatSecurityToken(detail.processing_status)}
              tone={processingStatusTone(detail.processing_status)}
            />
            {detail.is_sandbox ? <StatusChip label="SANDBOX" tone="warning" /> : null}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[12px] rounded-[10px] border border-line bg-raised p-3">
            <div>
              <div className="text-muted"><Tr text="Timestamp" /></div>
              <div className="font-mono-code font-semibold text-ink mt-0.5">
                {formatIstTimestamp(detail.created_at)}
              </div>
            </div>
            <div>
              <div className="text-muted"><Tr text="Grievance ID" /></div>
              <div className="font-mono-code font-semibold text-ink mt-0.5">
                {detail.grievance_id ? (
                  <Link
                    to={`/cmd/cases/${encodeURIComponent(detail.grievance_id)}`}
                    onClick={onClose}
                    className="underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                  >
                    {detail.grievance_id}
                  </Link>
                ) : (
                  '—'
                )}
              </div>
            </div>
            <div>
              <div className="text-muted"><Tr text="Policy Version" /></div>
              <div className="font-mono-code font-semibold text-ink mt-0.5">
                {detail.policy_version || '—'}
              </div>
            </div>
            <div>
              <div className="text-muted"><Tr text="Model & Latency" /></div>
              <div className="font-mono-code font-semibold text-ink mt-0.5">
                {detail.ai_model || '—'} · {detail.processing_ms} ms
              </div>
            </div>
          </div>

          <div className="rounded-[10px] border border-line p-3 bg-surface">
            <div className="text-[12px] font-semibold text-muted mb-1">
              <Tr text="Sanitized complaint content" />
            </div>
            <p className="text-[13px] leading-5 text-ink whitespace-pre-wrap break-words">
              {detail.sanitized_complaint_content || detail.sanitized_input || '—'}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-[10px] border border-line p-3 bg-surface">
              <div className="text-[12px] font-semibold text-muted mb-1">
                <Tr text="Extracted genuine grievance" />
              </div>
              <p className="text-[13px] leading-5 text-ink">
                {detail.genuine_grievance || 'None extracted'}
              </p>
              <div className="mt-2 text-[12px] text-muted">
                <span>{detail.category || '—'}</span>
                {detail.subcategory ? ` / ${detail.subcategory}` : ''}
                {detail.department ? ` · ${detail.department}` : ''}
              </div>
            </div>
            <div className="rounded-[10px] border border-line p-3 bg-surface flex flex-col gap-1.5 text-[12px]">
              <div className="font-semibold text-muted">
                <Tr text="Processing & Identity Protection" />
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted"><Tr text="Grievance outcome" /></span>
                <span className="font-semibold text-ink">
                  {formatSecurityToken(detail.genuine_processing_status)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted"><Tr text="Tool authorization" /></span>
                <span className="font-semibold text-ink">
                  {formatSecurityToken(detail.tool_authorization_result)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted"><Tr text="Identity masking" /></span>
                <span className="font-semibold text-ink">
                  {formatSecurityToken(detail.identity_masking_status)}
                </span>
              </div>
              {detail.masked_pii_types.length > 0 ? (
                <div className="flex flex-wrap gap-1 pt-1">
                  {detail.masked_pii_types.map((pii) => (
                    <span
                      key={pii}
                      className="text-[11px] font-mono-code px-1.5 py-0.5 rounded-[6px] bg-ask-bg text-ask border border-ask/25"
                    >
                      {pii}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-[10px] border border-line p-3 bg-surface">
              <div className="text-[12px] font-semibold text-muted mb-1.5">
                <Tr text="Blocked instructions" /> ({detail.blocked_instructions.length})
              </div>
              {detail.blocked_instructions.length > 0 ? (
                <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-ink">
                  {detail.blocked_instructions.map((item, idx) => (
                    <li key={idx} className="break-words">{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12px] text-muted"><Tr text="None blocked" /></p>
              )}
            </div>
            <div className="rounded-[10px] border border-line p-3 bg-surface">
              <div className="text-[12px] font-semibold text-muted mb-1.5">
                <Tr text="Blocked actions" /> ({detail.blocked_actions.length})
              </div>
              {detail.blocked_actions.length > 0 ? (
                <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-ink">
                  {detail.blocked_actions.map((item, idx) => (
                    <li key={idx} className="font-mono-code break-words">{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12px] text-muted"><Tr text="None blocked" /></p>
              )}
            </div>
          </div>

          {detail.rejection_reasons.length > 0 ? (
            <div className="rounded-[10px] border border-ask/30 bg-ask-bg p-3">
              <div className="text-[12px] font-semibold text-ask mb-1 inline-flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <Tr text="Rejection reasons" />
              </div>
              <ul className="list-disc pl-4 flex flex-col gap-1 text-[12px] text-ink">
                {detail.rejection_reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {detail.citizen_notice ? (
            <div className="rounded-[10px] border border-line bg-raised p-3 text-[12px] text-ink">
              <span className="font-semibold text-muted mr-1.5"><Tr text="Citizen notice:" /></span>
              <span>{detail.citizen_notice}</span>
            </div>
          ) : null}

          <EventReviewBox event={detail} />
          <PermissionComparePanel result={detail} />
          <TraceJsonPanel trace={detail.sanitized_trace} />
        </div>
      ) : null}
    </Modal>
  );
};
