import React, { useState } from 'react';
import { apiClient, getApiErrorMessage } from '../api/client';

const CONFIG_FILES = [
  'department_directory.csv',
  'grievance_category_master.csv',
  'fields.csv',
  'local_rules.csv',
] as const;

type PreviewResult = {
  preview: {
    version: string;
    department_id: string;
    department: string;
    due_on: string;
    sla_days: number;
    require_review: boolean;
    identity_hiding: boolean;
    local_rule_applied: boolean;
    evidence_mode: string;
    escalation_hours: number[];
    questions: { field_id: string; prompt: string; reason: string }[];
  };
  counts: Record<string, number>;
};

export function PolicySnapshotPreview() {
  const [files, setFiles] = useState<File[]>([]);
  const [version, setVersion] = useState('V2');
  const [category, setCategory] = useState('');
  const [taluka, setTaluka] = useState('');
  const [submitted, setSubmitted] = useState(new Date().toISOString().slice(0, 10));
  const [answers, setAnswers] = useState('{}');
  const [result, setResult] = useState<PreviewResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function preview(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    setResult(null);
    if (CONFIG_FILES.some((name) => !files.some((file) => file.name === name))) {
      setError('Select all four configuration CSV files from one version.');
      return;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(answers);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error();
    } catch {
      setError('Answers must be a JSON object.');
      return;
    }
    setBusy(true);
    try {
      const entries = await Promise.all(CONFIG_FILES.map(async (name) => {
        const file = files.find((item) => item.name === name)!;
        return [name, await file.text()] as const;
      }));
      const response = await apiClient.post<PreviewResult>('/policy/snapshot/preview', {
        version, files: Object.fromEntries(entries), category_id: category,
        taluka, submitted_on: submitted, answers: parsed,
      });
      setResult(response.data);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      if (detail && typeof detail === 'object' && 'file' in detail) {
        const issue = detail as { file: string; row: number; field: string; reason: string };
        setError(`${issue.file}, row ${issue.row}, ${issue.field}: ${issue.reason}`);
      } else {
        setError(getApiErrorMessage(err, 'Unable to preview the snapshot.'));
      }
    } finally {
      setBusy(false);
    }
  }

  const inputClass = 'rounded border border-slate-400 bg-transparent px-3 py-2';
  return (
    <section className="rounded-xl border border-slate-400/40 p-5 space-y-4">
      <h2 className="text-lg font-semibold">Policy snapshot preview</h2>
      <p className="text-sm">Validate four CSV files and preview a case. This does not activate a policy or change tickets.</p>
      <form onSubmit={preview} className="grid gap-3 md:grid-cols-2">
        <label className="flex flex-col gap-1 md:col-span-2">
          Configuration CSV files
          <input type="file" accept=".csv,text/csv" multiple required
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))} />
          <small>{CONFIG_FILES.join(', ')}</small>
        </label>
        <label className="flex flex-col gap-1">Version
          <input className={inputClass} value={version} onChange={(e) => setVersion(e.target.value)} required />
        </label>
        <label className="flex flex-col gap-1">Category ID
          <input className={inputClass} value={category} onChange={(e) => setCategory(e.target.value)} required />
        </label>
        <label className="flex flex-col gap-1">Taluka
          <input className={inputClass} value={taluka} onChange={(e) => setTaluka(e.target.value)} required />
        </label>
        <label className="flex flex-col gap-1">Original submission date
          <input className={inputClass} type="date" value={submitted} onChange={(e) => setSubmitted(e.target.value)} required />
        </label>
        <label className="flex flex-col gap-1 md:col-span-2">Answers as JSON
          <textarea className={inputClass} value={answers} onChange={(e) => setAnswers(e.target.value)} rows={3} />
        </label>
        <button className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50" disabled={busy}>
          {busy ? 'Previewing…' : 'Validate and preview'}
        </button>
      </form>
      {error && <p role="alert" className="text-red-600">{error}</p>}
      {result && (
        <div aria-live="polite" className="space-y-2 text-sm">
          <p>{result.preview.version} · {result.preview.department} ({result.preview.department_id}) · Due {result.preview.due_on}</p>
          <p>Review required: {result.preview.require_review ? 'Yes' : 'No'} · Identity hiding: {result.preview.identity_hiding ? 'Yes' : 'No'}</p>
          <p>Evidence: {result.preview.evidence_mode} · Escalation hours: {result.preview.escalation_hours.join(' / ')}</p>
          <p>Local rule: {result.preview.local_rule_applied ? 'Applied' : 'No match'}</p>
          <ul className="list-disc pl-5">
            {result.preview.questions.map((q) => <li key={q.field_id}>{q.prompt} ({q.reason})</li>)}
          </ul>
          <p>Snapshot counts · {Object.entries(result.counts).map(([key, count]) => `${key}: ${count}`).join(' · ')}</p>
        </div>
      )}
    </section>
  );
}
