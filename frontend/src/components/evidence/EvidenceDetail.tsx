import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { formatIstShort } from '../../utils/formatters';
import { AuthImage, buttonClass, cardClass, ErrorNote, inputClass, label } from './shared';

interface Photo { att_id: string; file_uri: string; role?: string }
interface Finding { category: 'MATCHED' | 'SUSPICIOUS' | 'UNCERTAIN'; check: string; message: string }
interface Match { role: string; match_type: string; score: number; matched_evidence_id?: string; matched_ticket_id?: string; matched_at?: string; matched_thumbnail_uri?: string }
export interface EvidenceCase {
  evidence_id: string; ticket_id: string; version: number; review_status: string; overall: string;
  task_id?: string | null; task_title?: string | null;
  officer_name: string; created_at: string; description: string; completion_date: string; remarks: string;
  repair_type?: 'TEMPORARY' | 'PERMANENT';
  recommended_action: string; caveat: string; can_review: boolean; photos: Photo[];
  findings: Finding[]; matches: Match[];
  location: { status: string; distance_m: number | null; tolerance_m: number };
  timestamps: { status: string; uploaded_at: string; claimed_completion: string; photos: { role: string; captured_at: string | null }[] };
  ai: { available: boolean; model?: string; observations?: string; limitations?: string };
  history: { at: string; action: string; role: string; remarks: string }[];
}
interface GrievanceEvidence {
  grievance: { ticket_id: string; description: string; category: string; location: string; department: string; status: string };
  complaint_photos: Photo[];
  submissions: EvidenceCase[];
  blocked_reason: string | null;
}

const GROUPS = [
  ['MATCHED', 'Matched', 'text-green-700'],
  ['SUSPICIOUS', 'Suspicious', 'text-block'],
  ['UNCERTAIN', 'Uncertain or missing', 'text-amber-700'],
] as const;
const ACTIONS = [
  ['approve', 'Approve evidence'],
  ['request_more', 'Request more evidence'],
  ['reinspect', 'Request reinspection'],
  ['reject', 'Reject evidence'],
  ['escalate', 'Escalate to senior officer'],
] as const;

export const EvidenceDetail: React.FC<{ ticketId: string; evidenceId?: string }> = ({ ticketId, evidenceId }) => {
  const client = useQueryClient();
  const [remarks, setRemarks] = useState('');
  const [picked, setPicked] = useState('');
  const { data, error } = useQuery({
    queryKey: ['ticket-evidence', ticketId],
    queryFn: async () => (await apiClient.get<GrievanceEvidence>(`/grievances/${encodeURIComponent(ticketId)}/evidence`)).data,
  });
  const review = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: string }) =>
      apiClient.post(`/evidence/${id}/review`, { action, remarks }),
    onSuccess: () => {
      setRemarks('');
      void client.invalidateQueries();
    },
  });

  if (error) return <ErrorNote message={getApiErrorMessage(error, 'Evidence could not be loaded')} />;
  if (!data) return <p className="text-sm">Loading evidence…</p>;
  const current = data.submissions.find((s) => s.evidence_id === (picked || evidenceId))
    ?? data.submissions[data.submissions.length - 1];
  const before = current?.photos.find((p) => p.role === 'before');
  const after = current?.photos.find((p) => p.role === 'after');

  return (
    <section className="flex flex-col gap-4" aria-label="Evidence review">
      <div className={cardClass}>
        <h2 className="text-base font-semibold">{data.grievance.ticket_id} · {data.grievance.category}</h2>
        <p className="text-sm">{data.grievance.description}</p>
        <p className="text-sm opacity-70">{data.grievance.department} · {data.grievance.location || 'No location named'}</p>
        {data.blocked_reason && <p className="mt-2 text-sm text-block">{data.blocked_reason}</p>}
      </div>

      {!current && <p className="text-sm">No field evidence has been submitted for this grievance.</p>}
      {current && (
        <>
          {data.submissions.length > 1 && (
            <label className="text-sm">Version{' '}
              <select className="rounded-md border border-line bg-surface p-1" value={current.evidence_id}
                onChange={(e) => setPicked(e.target.value)}>
                {data.submissions.map((s) => (
                  <option key={s.evidence_id} value={s.evidence_id}>v{s.version} · {s.task_title ?? 'Whole grievance'} · {label(s.review_status)}</option>
                ))}
              </select>
            </label>
          )}
          <div className={cardClass}>
            <p className="text-sm"><strong>{current.evidence_id}</strong> · {label(current.review_status)} {current.task_title ? ` · task: ${current.task_title}` : ''} · submitted by {current.officer_name} on {formatIstShort(current.created_at)}</p>
            <p className="text-sm">{current.description} (repair date {current.completion_date}; {current.repair_type === 'TEMPORARY' ? 'temporary repair' : 'permanent repair'})</p>
            {current.remarks && <p className="text-sm opacity-70">{current.remarks}</p>}
            <p className="mt-2 text-sm"><strong>Recommended:</strong> {current.recommended_action}</p>
            <p className="text-sm opacity-70">{current.caveat}</p>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <figure className={cardClass}>
              <figcaption className="mb-2 text-sm font-semibold">Citizen's original photo</figcaption>
              {data.complaint_photos[0]
                ? <AuthImage uri={data.complaint_photos[0].file_uri} alt="Original complaint" />
                : <p className="text-sm opacity-70">The citizen did not attach a photo.</p>}
            </figure>
            <figure className={cardClass}>
              <figcaption className="mb-2 text-sm font-semibold">Before repair (officer)</figcaption>
              {before && <AuthImage uri={before.file_uri} alt="Before repair" />}
            </figure>
            <figure className={cardClass}>
              <figcaption className="mb-2 text-sm font-semibold">After repair (officer)</figcaption>
              {after && <AuthImage uri={after.file_uri} alt="After repair" />}
            </figure>
          </div>
          {current.photos.filter((p) => p.role === 'additional').map((p) => (
            <div key={p.att_id} className="max-w-xs"><AuthImage uri={p.file_uri} alt="Additional evidence" /></div>
          ))}

          <div className="grid gap-3 md:grid-cols-3">
            {GROUPS.map(([key, title, tone]) => {
              const items = current.findings.filter((f) => f.category === key);
              return (
                <div key={key} className={cardClass}>
                  <h3 className={`text-sm font-semibold ${tone}`}>{title} ({items.length})</h3>
                  <ul className="mt-2 flex flex-col gap-2 text-sm">
                    {items.map((f, i) => <li key={`${f.check}-${i}`}>{f.message}</li>)}
                    {items.length === 0 && <li className="opacity-60">Nothing here.</li>}
                  </ul>
                </div>
              );
            })}
          </div>

          {current.matches.length > 0 && (
            <div className={cardClass}>
              <h3 className="text-sm font-semibold">Similar photos found</h3>
              <ul className="mt-2 flex flex-col gap-3 text-sm">
                {current.matches.map((m, i) => (
                  <li key={i} className="flex flex-wrap items-start gap-3">
                    {m.matched_thumbnail_uri && <div className="w-40"><AuthImage uri={m.matched_thumbnail_uri} alt="Matching earlier photo" /></div>}
                    <span>
                      {label(m.match_type)} for the {m.role} photo (similarity {m.score}).
                      {m.matched_evidence_id && <span className="block">Matches {m.matched_evidence_id} on {m.matched_ticket_id}, submitted {formatIstShort(m.matched_at ?? '')}.</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid gap-3 md:grid-cols-3">
            <div className={cardClass}>
              <h3 className="text-sm font-semibold">Location</h3>
              <p className="text-sm">{label(current.location.status)}</p>
              <p className="text-sm opacity-70">{current.location.distance_m === null ? 'No distance calculated.' : `${current.location.distance_m} m from the complaint; tolerance ${current.location.tolerance_m} m.`}</p>
            </div>
            <div className={cardClass}>
              <h3 className="text-sm font-semibold">Time</h3>
              <p className="text-sm">{label(current.timestamps.status)}</p>
              <ul className="text-sm opacity-70">
                {current.timestamps.photos.map((p, i) => <li key={i}>{p.role}: {p.captured_at ? formatIstShort(p.captured_at) : 'no capture time'}</li>)}
                <li>uploaded: {formatIstShort(current.timestamps.uploaded_at)}</li>
              </ul>
            </div>
            <div className={cardClass}>
              <h3 className="text-sm font-semibold">AI observation</h3>
              {current.ai.available ? (
                <>
                  <p className="text-sm">{current.ai.observations}</p>
                  <p className="text-sm opacity-70">{current.ai.limitations}</p>
                  <p className="text-sm opacity-60">Model: {current.ai.model}. Not proof of repair.</p>
                </>
              ) : <p className="text-sm">Not assessed: no vision model answered. Compare the photos yourself.</p>}
            </div>
          </div>

          {current.can_review && (
            <div className={cardClass}>
              <label className="text-sm font-semibold" htmlFor="review-remarks">Reviewer remarks (required except for a clean approval)</label>
              <textarea id="review-remarks" className={inputClass} value={remarks} maxLength={500} onChange={(e) => setRemarks(e.target.value)} />
              <div className="mt-2 flex flex-wrap gap-2">
                {ACTIONS.filter(([a]) => !(a === 'escalate' && current.review_status === 'ESCALATED')).map(([action, text]) => (
                  <button key={action} type="button" className={buttonClass} disabled={review.isPending}
                    onClick={() => review.mutate({ id: current.evidence_id, action })}>{text}</button>
                ))}
              </div>
              {review.error && <ErrorNote message={getApiErrorMessage(review.error, 'The decision was not saved')} />}
            </div>
          )}

          <div className={cardClass}>
            <h3 className="text-sm font-semibold">History</h3>
            <ul className="text-sm">
              {current.history.map((h, i) => <li key={i}>{formatIstShort(h.at)} · {label(h.action)} by {h.role}{h.remarks ? `: ${h.remarks}` : ''}</li>)}
            </ul>
          </div>
        </>
      )}
    </section>
  );
};
