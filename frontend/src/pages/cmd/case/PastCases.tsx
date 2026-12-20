import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, ChartColumn, Clock, FileSearch, RefreshCw, Target } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../../api/client';
import { Button, Modal } from '../../../components/ui/Primitives';
import { formatPercent } from '../../../utils/formatters';
import { Tr } from '../../../i18n/TranslatorProvider';
import { useAuthStore } from '../../../store/auth';
import { Metrics, Notice, Panel } from './shared';
import { mayInspect, type CaseRecord, type EvidencePack, type Match } from './model';

function Comparison({ c, item, close }: { c: CaseRecord; item: Match; close: () => void }) {
  const { user } = useAuthStore();
  const history = useQuery({
    queryKey: ['cmd', 'case-detail', c.ticket_id, user?.id, user?.role, 'match', item.case_id],
    enabled: item.source_type === 'history' && !!item.case_id,
    retry: false,
    staleTime: 60000,
    queryFn: async ({ signal }) => {
      const { data } = await apiClient.get('/history/' + encodeURIComponent(item.case_id), { signal });
      const record = data.case;
      if (
        record?.grievance_id !== item.case_id ||
        ((record.sensitive || record.identity_hiding) && !mayInspect(user?.role))
      )
        throw new Error('History unavailable');
      return record as Match & { department_id?: string; broad_location_locality?: string };
    },
  });
  const prior = history.data ?? item;
  const rows = [
    ['Summary', c.summary_en, prior.complaint_text],
    ['Category', c.category, prior.category],
    ['Subcategory', c.subcategory, prior.subcategory],
    ['Department', c.department, prior.department || history.data?.department_id],
    ['Location', c.location, item.location || history.data?.broad_location_locality],
    ['Priority', c.priority_band, prior.priority],
    ['Sensitive', c.sensitive, prior.sensitive],
    ['Identity hiding', c.identity_hiding, prior.identity_hiding],
    ['Status', c.status, prior.status],
    ['Decision / resolution', c.policy_decision?.reasoning, prior.resolution_text],
    ['Resolution actor', null, prior.resolution_actor],
    ['Citizen feedback', null, prior.citizen_feedback],
  ];
  return (
    <Modal open title="Compare cases" subtitle={item.case_id} size="lg" onClose={close}>
      {history.isLoading && <p>Loading case details…</p>}
      {history.error && <p>Only retrieved evidence is available.</p>}
      <div className="case-scroll">
        <table className="case-table">
          <thead>
            <tr>
              <th>Field</th>
              <th>{c.ticket_id}</th>
              <th>{item.case_id}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, now, then]) => (
              <tr key={String(label)} data-diff={now != null && then != null && now !== then}>
                <th>{label}</th>
                <td>{String(now ?? '—')}</td>
                <td>{String(then ?? '—')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}

export default function PastCases({ c, scope }: { c: CaseRecord; scope: readonly unknown[] }) {
  const cache = useQueryClient();
  const { user } = useAuthStore();
  const [selected, select] = useState<Match | null>(null);
  const retrieve = useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<EvidencePack>(
        '/rag/retrieve',
        { ticket_id: c.ticket_id },
        { timeout: 60000 },
      );
      if (!Array.isArray(data?.precedents)) throw new Error('No retrieval response');
      return data;
    },
    onSuccess: (pack) =>
      cache.setQueryData<CaseRecord>(scope, (old) => (old ? { ...old, rag_evidence: pack } : old)),
    retry: false,
  });
  const pack = c.rag_evidence;
  const items = pack.precedents.filter(
    (p) => mayInspect(user?.role) || !(p.restricted || p.sensitive || p.identity_hiding),
  );
  const scores = items.map((p) => p.similarity_score).filter(Number.isFinite);
  return (
    <>
      <Metrics
        items={[
          [BookOpen, 'Retrieved cases', items.length],
          [Target, 'Highest similarity', scores.length ? formatPercent(Math.max(...scores)) : '—'],
          [
            ChartColumn,
            'Average similarity',
            scores.length ? formatPercent(scores.reduce((a, b) => a + b, 0) / scores.length) : '—',
          ],
          [Clock, 'Median resolution', pack.median_days != null ? pack.median_days + ' d' : '—'],
        ]}
      />
      <Panel
        icon={BookOpen}
        title="Historical case memory"
        action={
          <Button
            size="sm"
            variant="secondary"
            icon={<RefreshCw />}
            loading={retrieve.isPending}
            onClick={() => retrieve.mutate()}
          >
            Retry retrieval
          </Button>
        }
      >
        {retrieve.error && (
          <p role="alert" className="text-block">
            {getApiErrorMessage(retrieve.error, 'Retrieval failed. Try again.')}
          </p>
        )}
        {!items.length ? (
          <div className="case-empty">
            <FileSearch />
            <h3>
              <Tr text="No matching historical cases" />
            </h3>
            <p>
              <Tr text="No accessible precedents were returned for this grievance." />
            </p>
          </div>
        ) : (
          <>
            <div className="case-scroll">
              <table className="case-table">
                <thead>
                  <tr>
                    {[
                      'Case',
                      'Similarity',
                      'Category',
                      'Department',
                      'Resolution',
                      'Duration',
                      'Actor',
                      'Feedback',
                      'Compare',
                    ].map((k) => (
                      <th key={k}>
                        <Tr text={k} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.case_id}>
                      <td>{item.case_id}</td>
                      <td>{formatPercent(item.similarity_score)}</td>
                      <td>{[item.category, item.subcategory].filter(Boolean).join(' · ')}</td>
                      <td>{item.department || '—'}</td>
                      <td>{item.resolution_text || '—'}</td>
                      <td>{item.resolution_days == null ? '—' : item.resolution_days + ' d'}</td>
                      <td>{item.resolution_actor || '—'}</td>
                      <td>{item.citizen_feedback ?? '—'}</td>
                      <td>
                        <Button size="sm" variant="secondary" onClick={() => select(item)}>
                          Compare
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pack.synthesis_note && (
              <div className="case-copy">
                <h3>AI summary · Unverified</h3>
                <p>{pack.synthesis_note}</p>
              </div>
            )}
          </>
        )}
        <Notice>
          {pack.disclaimer || 'Historical matches provide context only. They cannot decide this case.'}
        </Notice>
      </Panel>
      {selected && <Comparison c={c} item={selected} close={() => select(null)} />}
    </>
  );
}
