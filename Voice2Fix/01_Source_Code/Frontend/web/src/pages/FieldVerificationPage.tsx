import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../api/client';
import { formatIstShort } from '../utils/formatters';
import { EvidenceDetail } from '../components/evidence/EvidenceDetail';
import { SubmitEvidenceForm } from '../components/evidence/SubmitEvidenceForm';
import { buttonClass, ErrorNote, Filters, inputClass, label } from '../components/evidence/shared';

interface Row {
  evidence_id: string; ticket_id: string; version: number; department: string; officer_name: string; category: string;
  created_at: string; review_status: string; overall: string; priority: string; duplicate_warning: boolean;
  location_status: string; timestamp_status: string;
}

const FILTERS = [
  ['all', 'All evidence'], ['pending', 'Pending review'], ['matched', 'Matched'], ['suspicious', 'Suspicious'],
  ['uncertain', 'Uncertain'], ['more', 'More evidence required'], ['approved', 'Approved'], ['rejected', 'Rejected'],
] as const;

const FieldVerificationPage: React.FC = () => {
  const [filter, setFilter] = useState('all');
  const [open, setOpen] = useState<{ ticketId: string; evidenceId?: string } | null>(null);
  const [adding, setAdding] = useState(false);
  const [lookup, setLookup] = useState('');
  const { data, error } = useQuery({
    queryKey: ['evidence-queue', filter],
    queryFn: async () => (await apiClient.get<{ counts: Record<string, number>; cases: Row[] }>(`/evidence?filter=${filter}`)).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    placeholderData: (previous) => previous,
  });

  return (
    <main className="flex flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-[22px] font-semibold">Field Verification</h1>
          <p className="text-sm opacity-80">Check repair photos against the complaint. A person makes the final decision.</p>
        </div>
        <button type="button" className={buttonClass} onClick={() => setAdding(!adding)}>
          {adding ? 'Close form' : 'Submit field evidence'}
        </button>
      </header>
      {adding && <SubmitEvidenceForm onDone={(ticketId) => { setAdding(false); setOpen({ ticketId }); }} />}
      <Filters options={FILTERS} value={filter} counts={data?.counts} onChange={setFilter} />
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (lookup.trim()) setOpen({ ticketId: lookup.trim() }); }}>
        <input className={inputClass} aria-label="Grievance ID" placeholder="Open a grievance by ID" value={lookup} onChange={(e) => setLookup(e.target.value)} />
        <button type="submit" className={buttonClass}>Open</button>
      </form>
      <ErrorNote message={error ? getApiErrorMessage(error, 'Evidence could not be loaded') : ''} />
      {!data && !error && <p className="text-sm">Loading evidence…</p>}
      {data && data.cases.length === 0 && <p className="text-sm">No evidence in this view yet.</p>}
      {data && data.cases.length > 0 && (
        <div className="overflow-x-auto rounded-[12px] border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead><tr>{['Grievance and evidence', 'Department and officer', 'Submitted', 'Status', 'Checks', 'Priority', 'Action'].map((h) => <th key={h} className="p-3">{h}</th>)}</tr></thead>
            <tbody>
              {data.cases.map((r) => (
                <tr key={r.evidence_id} className="border-t border-line align-top">
                  <td className="p-3"><strong>{r.ticket_id}</strong><span className="block opacity-70">{r.evidence_id} v{r.version} · {r.category}</span></td>
                  <td className="p-3">{r.department}<span className="block opacity-70">{r.officer_name}</span></td>
                  <td className="p-3">{formatIstShort(r.created_at)}</td>
                  <td className="p-3">{label(r.review_status)}</td>
                  <td className="p-3">
                    <strong>{label(r.overall)}</strong>
                    {r.duplicate_warning && <span className="block text-block">Duplicate warning</span>}
                    <span className="block opacity-70">{label(r.location_status)}</span>
                    <span className="block opacity-70">Time: {label(r.timestamp_status)}</span>
                  </td>
                  <td className="p-3">{label(r.priority)}</td>
                  <td className="p-3"><button type="button" className="underline" onClick={() => setOpen({ ticketId: r.ticket_id, evidenceId: r.evidence_id })}>Review</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open && <EvidenceDetail key={`${open.ticketId}-${open.evidenceId ?? ''}`} ticketId={open.ticketId} evidenceId={open.evidenceId} />}
    </main>
  );
};

export default FieldVerificationPage;
