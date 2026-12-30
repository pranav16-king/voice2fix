import type { CaseDetail, RagEvidencePack, RagPrecedent, CaseAttachment } from '../../../api/types';
import { apiClient } from '../../../api/client';
import { formatIstTimestamp } from '../../../utils/formatters';

export type Match = RagPrecedent & {
  restricted?: boolean;
  sensitive?: boolean;
  identity_hiding?: boolean;
  source_type?: string;
  department?: string;
  resolution_actor?: string;
  complaint_text?: string;
  priority?: string;
};
export type EvidencePack = Omit<RagEvidencePack, 'precedents'> & { precedents: Match[] };
export type RecordFile = CaseAttachment & { created_at?: string; uploaded_by?: string; source?: string };
export type CaseRecord = Omit<CaseDetail, 'attachments' | 'rag_evidence'> & {
  description?: string;
  corrected_description?: string;
  severity?: string | null;
  safety_risk?: string | null;
  priority_reasons?: string[];
  unknown_factors?: string[];
  issue_duration?: { display?: string | null; original_text?: string | null; normalized_days?: number | null } | null;
  duration_text?: string | null;
  affected_people?: { count?: number | null; display?: string | null } | null;
  affected_households?: number | string | null;
  affected_households_unit?: string | null;
  affected_scope?: string | null;
  policy_version?: string | null;
  ai_summary?: string | null;
  analysis_snapshot?: import('../../../api/types').AnalysisSnapshot | null;
  sla_paused?: boolean;
  rag_evidence: EvidencePack;
  attachments: RecordFile[];
};
export const humanize = (text?: string | null) =>
  text
    ? text
        .toLowerCase()
        .replaceAll('_', ' ')
        .replace(/^./, (c) => c.toUpperCase())
    : '—';
export const utc = (iso?: string | null) =>
  iso && /^\d{4}-\d{2}-\d{2}T/.test(iso) && !/(Z|[+-]\d\d:\d\d)$/i.test(iso) ? iso + 'Z' : iso;
export const when = (iso?: string | null) => formatIstTimestamp(utc(iso));
export const restricted = (c: CaseRecord) =>
  !!(
    c.restricted ||
    c.sensitive ||
    c.identity_hiding ||
    c.master_row?.sensitive ||
    c.master_row?.identity_hiding
  );
export const closed = (c: CaseRecord) =>
  ['CLOSED', 'CLOSED_AUTO', 'RESOLVED', 'RESOLVED_PENDING_CITIZEN', 'COMPLETED'].includes(c.status);
export const decision = (c: CaseRecord) =>
  c.policy_decision?.decision?.startsWith('HUMAN_REVIEW')
    ? 'Human review required'
    : humanize(c.policy_decision?.decision);
export function eligibility(c: CaseRecord) {
  if (
    restricted(c) ||
    c.was_disputed ||
    c.reopen_count ||
    c.master_row?.auto_resolution_allowed === false ||
    c.policy_decision?.decision?.startsWith('HUMAN_REVIEW')
  )
    return 'Blocked';
  return c.policy_decision?.decision === 'AUTO_RESOLVE'
    ? 'Recommended'
    : c.master_row?.auto_resolution_allowed
      ? 'Permitted by category'
      : 'Not recorded';
}
export const urlFor = (id: string, section: string) => '/cmd/cases/' + encodeURIComponent(id) + '/' + section;
export const traceUrl = (url?: string | null) => (url && /^https?:\/\//i.test(url) ? url : undefined);
export function photos(c: CaseRecord) {
  const before =
    c.before_photo_url ||
    c.attachments.find((a) => a.content_type?.startsWith('image/') && a.file_uri !== c.after_photo_url)
      ?.file_uri;
  const after = c.after_photo_url;
  return { before, after, count: Number(!!before) + Number(!!after) };
}
export const documents = (c: CaseRecord) =>
  c.attachments.filter((a) => a.content_type && !a.content_type.startsWith('image/'));
export function mayInspect(role?: string) {
  return ['admin', 'sensitive_cell', 'supervisor'].includes(role ?? '');
}

// Use the case response directly. The generic client supplies fallback scores,
// timestamps and labels even when the server did not return those measurements.
export async function getCase(
  id: string,
  role: string | undefined,
  signal: AbortSignal,
): Promise<CaseRecord> {
  const { data } = await apiClient.get<CaseRecord>('/review/' + encodeURIComponent(id), {
    signal,
    timeout: 60000,
  });
  if (!data || data.ticket_id !== id) throw new Error('Case information unavailable');
  if (restricted(data) && !mayInspect(role))
    throw new Error('Restricted case. Sensitive Cell, supervisor or administrator access required.');
  const timeline = [...(data.timeline ?? [])].sort(
    (a, b) => Date.parse(utc(a.created_at)!) - Date.parse(utc(b.created_at)!),
  );
  return {
    ...data,
    timeline,
    description_original: data.description_original ?? data.description ?? '',
    attachments: data.attachments ?? [],
    rag_evidence: { ...data.rag_evidence, precedents: data.rag_evidence?.precedents ?? [] },
  };
}
