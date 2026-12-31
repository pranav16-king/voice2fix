import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { buttonClass, cardClass, ErrorNote, Filters, inputClass, label } from '../../components/evidence/shared';
import { formatIstShort } from '../../utils/formatters';
import { boundaries } from '../cmd/overviewData';

interface Factor {
  label: string; status: 'KNOWN' | 'UNKNOWN'; score: number | null; weight: number; contribution: number | null;
  confidence: number; evidence: string[]; sources: string[]; observed_at: string | null; missing_reason: string;
}
interface Alert { code: string; reason: string }
interface Incident {
  incident_id: string; category: string; subcategory: string; locality: string; taluka: string; department: string;
  department_id: string; status: string; complaint_count: number; restricted: boolean; sla_deadline: string | null;
  score: number | null; band: string; state: string; evidence_completeness: number; confidence: string;
  missing_factors: string[]; calculation: string; alerts: Alert[]; attention_reason: string; next_step: string;
}
interface Detail extends Incident {
  factors: Record<string, Factor>;
  complaints: { ticket_id: string; status: string; priority: string; reported_at: string | null }[];
  possible_associations: { suggestion_id: string; ticket_id: string; candidate_ticket_id: string }[];
  resolution_history: { ticket_id: string; resolved_at: string | null; reopened: number }[];
  actions: { action: string; reason: string; by: string; at: string }[];
}
interface Area {
  taluka: string; locality: string; incidents: number; critical: number; high: number; repeated: number;
  complaints: number; max_score: number; categories: string[];
}
interface Overview {
  total: number; critical: number; high: number; medium: number; low: number; requires_attention: number;
  incomplete_evidence: number; disclaimer: string; uses_synthetic_history: boolean;
}

const BANDS = [['', 'All'], ['CRITICAL', 'Critical'], ['HIGH', 'High'], ['MEDIUM', 'Medium'], ['LOW', 'Low']] as const;
const BAND_STYLE: Record<string, string> = {
  CRITICAL: 'bg-block-bg text-block', HIGH: 'bg-block-bg text-block',
  MEDIUM: 'border border-line', LOW: 'border border-line opacity-70', UNSCORED: 'border border-line opacity-70',
};
const STATE_TEXT: Record<string, string> = {
  COMPLETE: 'All five factors', PROVISIONAL: 'Provisional', INSUFFICIENT_EVIDENCE: 'Insufficient evidence',
};
const ACTIONS = [
  ['ACKNOWLEDGE', 'Acknowledge'], ['REQUEST_INFORMATION', 'Request information'],
  ['RECOMMEND_INSPECTION', 'Recommend inspection'], ['FORWARD', 'Forward to department'],
  ['DECISION', 'Record decision'],
] as const;
const PAGE = 10;

const get = <T,>(url: string, params?: Record<string, unknown>) => async () =>
  (await apiClient.get<T>(url, { params })).data;

const Score: React.FC<{ item: Incident }> = ({ item }) => (
  <span className={`inline-block rounded-md px-2 py-1 text-sm font-semibold ${BAND_STYLE[item.band] ?? ''}`}>
    {item.score ?? '—'} · {label(item.band)}
  </span>
);

const FactorBar: React.FC<{ factor: Factor }> = ({ factor }) => (
  <li className="flex flex-col gap-1">
    <div className="flex justify-between gap-2 text-sm">
      <strong>{factor.label}</strong>
      <span>
        {factor.status === 'KNOWN'
          ? `${factor.score}/100 × ${Math.round(factor.weight * 100)}% = ${factor.contribution} points`
          : 'Unknown'}
      </span>
    </div>
    <div className="h-2 rounded-full border border-line" aria-hidden="true">
      <div className="h-full rounded-full bg-blue-500" style={{ width: `${factor.score ?? 0}%` }} />
    </div>
    {factor.evidence.map((e) => <p key={e} className="text-sm opacity-80">{e}</p>)}
    <p className="text-xs opacity-60">
      {factor.status === 'KNOWN'
        ? `Source: ${factor.sources.join(', ')} · reliability ${Math.round(factor.confidence * 100)}%${factor.observed_at ? ` · latest report ${formatIstShort(factor.observed_at)}` : ''}`
        : factor.missing_reason}
    </p>
  </li>
);

const DetailPanel: React.FC<{ id: string; onClose: () => void }> = ({ id, onClose }) => {
  const client = useQueryClient();
  const [reason, setReason] = useState('');
  const [department, setDepartment] = useState('');
  const detail = useQuery({ queryKey: ['civic', 'detail', id], queryFn: get<Detail>(`/civic/incidents/${id}`) });
  const act = useMutation({
    mutationFn: async (action: string) => apiClient.post(`/civic/incidents/${id}/actions`, {
      action, reason, ...(action === 'FORWARD' ? { department_id: department } : {}),
    }),
    onSuccess: () => {
      setReason('');
      void client.invalidateQueries({ queryKey: ['civic'] });
    },
  });
  const item = detail.data;
  return (
    <section className={cardClass} aria-label="Incident detail">
      <div className="flex items-start justify-between gap-2">
        <h2 className="text-base font-semibold">{item ? `${item.category} · ${item.locality || 'locality not recorded'}` : id}</h2>
        <button type="button" className={buttonClass} onClick={onClose}>Close</button>
      </div>
      <ErrorNote message={detail.isError ? getApiErrorMessage(detail.error) : ''} />
      {detail.isLoading && <p className="text-sm opacity-70">Loading evidence…</p>}
      {item && (
        <div className="mt-2 flex flex-col gap-4">
          <div>
            <Score item={item} />
            <p className="mt-1 text-sm">
              {STATE_TEXT[item.state]} · evidence {item.evidence_completeness}% complete · {label(item.confidence)} confidence
            </p>
            <p className="text-sm opacity-80">{item.calculation}</p>
          </div>
          <ul className="flex flex-col gap-3">
            {Object.entries(item.factors).map(([key, factor]) => <FactorBar key={key} factor={factor} />)}
          </ul>
          <div className="text-sm">
            <p><strong>Department:</strong> {item.department || 'Not assigned'} · {label(item.status)}</p>
            <p><strong>SLA date:</strong> {item.sla_deadline ? formatIstShort(item.sla_deadline) : 'Not set'}</p>
            <p><strong>Recommended next step:</strong> {item.next_step}</p>
          </div>
          <div className="text-sm">
            <h3 className="font-semibold">Linked complaints ({item.complaints.length})</h3>
            {item.complaints.map((c) => (
              <p key={c.ticket_id}>{c.ticket_id} · {label(c.status)} · priority {label(c.priority)}</p>
            ))}
            {item.possible_associations.map((p) => (
              <p key={p.suggestion_id}>Possibly related: {p.ticket_id} and {p.candidate_ticket_id}. Needs human review.</p>
            ))}
          </div>
          <div className="text-sm">
            <h3 className="font-semibold">Previous resolution history</h3>
            {item.resolution_history.length === 0 && <p className="opacity-70">No earlier resolution recorded.</p>}
            {item.resolution_history.map((h) => (
              <p key={h.ticket_id}>
                {h.ticket_id} · {h.resolved_at ? `resolved ${formatIstShort(h.resolved_at)}` : 'not resolved'} · reopened {h.reopened} time(s)
              </p>
            ))}
          </div>
          <div className="text-sm">
            <h3 className="font-semibold">Officer actions</h3>
            {item.actions.length === 0 && <p className="opacity-70">None recorded yet.</p>}
            {item.actions.map((a) => (
              <p key={a.at}>{formatIstShort(a.at)} · {label(a.action)} by {a.by}: {a.reason}</p>
            ))}
          </div>
          <div className="flex flex-col gap-2">
            <label className="text-sm">
              Reason (required, kept in the audit trail)
              <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <label className="text-sm">
              Department ID (only for forwarding)
              <input className={inputClass} value={department} onChange={(e) => setDepartment(e.target.value)} />
            </label>
            <div className="flex flex-wrap gap-2">
              {ACTIONS.map(([key, text]) => (
                <button key={key} type="button" className={buttonClass} onClick={() => act.mutate(key)}
                  disabled={act.isPending || reason.trim().length < 5 || (key === 'FORWARD' && !department.trim())}>
                  {text}
                </button>
              ))}
            </div>
            <ErrorNote message={act.isError ? getApiErrorMessage(act.error) : ''} />
          </div>
        </div>
      )}
    </section>
  );
};

const HotspotMap: React.FC<{ areas: Area[] }> = ({ areas }) => {
  const byTaluka = (name: string) => areas.filter((a) => a.taluka.toLowerCase() === name.toLowerCase());
  return (
    <section className={cardClass}>
      <h2 className="text-base font-semibold">Impact hotspots</h2>
      <p className="text-sm opacity-70">Open problems by area. Areas only, never addresses.</p>
      <div className="mt-2 grid gap-4 md:grid-cols-[220px_1fr]">
        <svg viewBox="-6 -6 221 269" aria-label="Civic impact by taluka" className="w-full max-w-[260px]">
          {boundaries.map((b) => {
            const top = Math.max(0, ...byTaluka(b.name).map((a) => a.max_score));
            return (
              <path key={b.name} d={b.path} stroke="currentColor" strokeWidth={0.6}
                className={top >= 60 ? 'text-block' : top > 0 ? 'text-blue-500' : 'opacity-40'}
                fill="currentColor" fillOpacity={top ? 0.15 + top / 160 : 0.05}>
                <title>{b.name}{top ? `: highest impact ${top}` : ': no open problems'}</title>
              </path>
            );
          })}
        </svg>
        <ul className="flex flex-col gap-2 text-sm">
          {areas.length === 0 && <li className="opacity-70">No open problem has a recorded area.</li>}
          {areas.map((a) => (
            <li key={`${a.taluka}-${a.locality}`}>
              <strong>{a.locality || a.taluka}</strong>{a.locality && a.taluka ? `, ${a.taluka}` : ''} · highest {a.max_score}
              <span className="opacity-70">
                {' '}· {a.incidents} problem(s), {a.complaints} complaint(s), {a.critical} critical, {a.high} high, {a.repeated} repeated
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
};

const CivicImpactDashboard: React.FC = () => {
  const [band, setBand] = useState('');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState('');
  const overview = useQuery({ queryKey: ['civic', 'overview'], queryFn: get<Overview>('/civic/overview') });
  const list = useQuery({
    queryKey: ['civic', 'list', band, page],
    queryFn: get<{ total: number; incidents: Incident[] }>('/civic/incidents', {
      band: band || undefined, limit: PAGE, offset: page * PAGE,
    }),
    placeholderData: (previous) => previous,
  });
  const alerts = useQuery({ queryKey: ['civic', 'alerts'], queryFn: get<{ alerts: Incident[] }>('/civic/alerts') });
  const hotspots = useQuery({ queryKey: ['civic', 'hotspots'], queryFn: get<{ areas: Area[] }>('/civic/hotspots') });
  const o = overview.data;
  const rows = list.data?.incidents ?? [];
  const cards = o ? [
    ['Incidents analysed', o.total], ['Critical impact', o.critical], ['High impact', o.high],
    ['Medium impact', o.medium], ['Requires attention', o.requires_attention],
    ['Incomplete evidence', o.incomplete_evidence],
  ] : [];
  const error = overview.error ?? list.error ?? alerts.error ?? hotspots.error;
  return (
    <div className="flex flex-col gap-4 p-4">
      <header>
        <h1 className="text-xl font-semibold">Civic Impact Intelligence</h1>
        <p className="text-sm opacity-70">Which public problem is affecting citizens most, and why. Impact counts cover open problems only.</p>
        {o && <p className="text-xs opacity-60">{o.disclaimer}</p>}
        {o?.uses_synthetic_history && (
          <p className="text-xs opacity-60">Historical records used for recurrence are SYNTHETIC demonstration data, not verified municipal records.</p>
        )}
      </header>
      <ErrorNote message={error ? getApiErrorMessage(error) : ''} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {cards.map(([text, value]) => (
          <div key={text} className={cardClass}>
            <p className="text-sm opacity-70">{text}</p>
            <p className="text-2xl font-semibold">{value}</p>
          </div>
        ))}
      </div>
      <div className={`grid gap-4 ${selected ? 'xl:grid-cols-2' : ''}`}>
        <section className={cardClass}>
          <h2 className="text-base font-semibold">Highest impact civic problems</h2>
          <div className="my-2"><Filters options={BANDS} value={band} onChange={(v) => { setBand(v); setPage(0); }} /></div>
          {list.isLoading && <p className="text-sm opacity-70">Analysing incidents…</p>}
          {list.data && rows.length === 0 && <p className="text-sm opacity-70">No open incidents in this view.</p>}
          <ol className="flex flex-col gap-3">
            {rows.map((item, i) => (
              <li key={item.incident_id} className="border-t border-line pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{page * PAGE + i + 1}. {item.category} · {item.locality || 'locality not recorded'}</strong>
                  <Score item={item} />
                </div>
                <p className="text-sm opacity-70">
                  {item.incident_id} · {item.complaint_count} complaint(s) · {item.department || 'no department'} · {label(item.status)}
                </p>
                <p className="text-sm opacity-70">
                  {STATE_TEXT[item.state]} · evidence {item.evidence_completeness}% · {label(item.confidence)} confidence
                  {item.missing_factors.length > 0 && ` · unknown: ${item.missing_factors.join(', ')}`}
                </p>
                <p className="text-sm">{item.attention_reason || item.next_step}</p>
                <button type="button" className={`${buttonClass} mt-1`} onClick={() => setSelected(item.incident_id)}
                  aria-label={`Open ${item.incident_id}`}>
                  Why this score
                </button>
              </li>
            ))}
          </ol>
          {(list.data?.total ?? 0) > PAGE && (
            <div className="mt-3 flex items-center gap-2 text-sm">
              <button type="button" className={buttonClass} disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page + 1} of {Math.ceil((list.data?.total ?? 0) / PAGE)}</span>
              <button type="button" className={buttonClass} disabled={(page + 1) * PAGE >= (list.data?.total ?? 0)}
                onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
        </section>
        {selected && <DetailPanel key={selected} id={selected} onClose={() => setSelected('')} />}
      </div>
      <section className={cardClass}>
        <h2 className="text-base font-semibold">Attention required</h2>
        {alerts.data?.alerts.length === 0 && <p className="text-sm opacity-70">Nothing needs attention right now.</p>}
        <ul className="flex flex-col gap-2">
          {(alerts.data?.alerts ?? []).map((item) => (
            <li key={item.incident_id} className="border-t border-line pt-2 text-sm">
              <button type="button" className="font-semibold underline" onClick={() => setSelected(item.incident_id)}>
                {item.category} · {item.locality || item.incident_id}
              </button>
              {item.alerts.map((a) => <p key={a.code}>{a.reason}</p>)}
            </li>
          ))}
        </ul>
      </section>
      <HotspotMap areas={hotspots.data?.areas ?? []} />
    </div>
  );
};

export default CivicImpactDashboard;
