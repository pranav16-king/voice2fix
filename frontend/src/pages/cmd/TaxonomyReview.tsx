import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { toast } from 'sonner';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { ErrorBanner } from '../../components/cmd/CommandPrimitives';
import { Button, Card, SkeletonCard } from '../../components/ui/Primitives';
import { Tr } from '../../i18n/TranslatorProvider';

type Leaf = {
  main_id: string;
  category: string;
  subcategory: string;
  department: string;
  department_id: string;
  default_priority: string;
  sla_days: number;
  policy_note: string;
  sensitive: boolean;
  identity_hiding: boolean;
  auto_resolution_allowed: boolean;
};
type Proposal = {
  version: string;
  model: string;
  rules: Record<string, Record<string, string | string[]>>;
  leaves: Record<string, Leaf>;
  examples: Record<string, { origin: string; text: string }[]>;
};
type Status = {
  version: string | null;
  routing_enabled: boolean;
  nonoperational_departments: string[];
};
const base = '/v1/admin/taxonomy';

export function TaxonomyReview() {
  const [consent, setConsent] = useState('');
  const query = useQuery({
    queryKey: ['cmd', 'intake-rules'],
    retry: false,
    queryFn: async () => {
      const [status, proposal] = await Promise.all([
        apiClient.get<Status>(base + '/status'),
        apiClient.get<Proposal>(base + '/proposal'),
      ]);
      return { status: status.data, proposal: proposal.data };
    },
  });
  const publish = useMutation({
    mutationFn: (snapshot: Proposal) => apiClient.post(base + '/publish', {
      approved: true, reviewed_version: snapshot.version, rules: snapshot.rules,
    }, { timeout: 120000 }),
    onSuccess: () => {
      setConsent('');
      toast.success('Intake rules published');
      void query.refetch();
    },
    onError: (error) => {
      setConsent('');
      toast.error(getApiErrorMessage(error));
      void query.refetch();
    },
  });
  if (query.error) return <ErrorBanner message={getApiErrorMessage(query.error)} onRetry={() => void query.refetch()} />;
  if (!query.data) return <SkeletonCard />;
  const { status, proposal } = query.data;
  const active = status.version === proposal.version;
  const confirmation = proposal.version + '/' + (status.version ?? '');
  return (
    <Card className="flex flex-col gap-4 text-sm text-ink">
      <div className="flex flex-wrap justify-between gap-3">
        <h2 className="font-semibold"><Tr text="Review intake rules" /></h2>
        <span className="rounded-lg bg-raised px-3 py-1">
          <Tr text={status.routing_enabled ? 'Routing enabled' : 'Shadow mode'} />
        </span>
      </div>
      <p className="text-muted break-words">
        <Tr text="Active version" /> {status.version?.slice(0, 12) ?? '—'} · <Tr text="Proposed version" /> {proposal.version.slice(0, 12)} · {proposal.model}
      </p>
      {!!status.nonoperational_departments.length && (
        <p className="rounded-lg border border-line p-3">
          <Tr text="Departments without operational contacts" /> ({status.nonoperational_departments.length})
          <span className="block mt-1 text-muted">{status.nonoperational_departments.join(', ')}</span>
        </p>
      )}
      <div className="divide-y divide-line">
        {Object.keys(proposal.leaves).sort().map((id) => {
          const leaf = proposal.leaves[id];
          return (
            <details key={id} className="py-3">
              <summary className="cursor-pointer font-medium">
                {id} · {leaf.category} / {leaf.subcategory}
                <span className="block pl-5 text-muted font-normal">{leaf.department} · {leaf.default_priority} · {leaf.sla_days} <Tr text="days" /></span>
              </summary>
              <div className="mt-3 rounded-lg bg-raised p-4 space-y-2 break-words">
                <p>{leaf.main_id} · {leaf.department_id} · {leaf.policy_note}</p>
                <p>{[leaf.sensitive && 'Sensitive', leaf.identity_hiding && 'Identity hidden',
                  leaf.auto_resolution_allowed ? 'Eligible for automated resolution' : 'Human review required'].filter(Boolean).join(' · ')}</p>
                {Object.entries(proposal.rules[id]).map(([field, value]) => (
                  <div className="grid sm:grid-cols-[10rem_1fr] gap-1" key={field}>
                    <strong className="capitalize">{field.replaceAll('_', ' ')}</strong>
                    <span>{Array.isArray(value) ? value.join(' · ') : value}</span>
                  </div>
                ))}
                {proposal.examples[id]?.map((e, i) => <p key={i}>{e.origin} · {e.text}</p>)}
              </div>
            </details>
          );
        })}
      </div>
      {active ? <p><Tr text="This version is active." /></p> : (
        <>
          <label className="flex items-start gap-2">
            <input type="checkbox" checked={consent === confirmation}
              disabled={publish.isPending} onChange={e => setConsent(e.target.checked ? confirmation : '')} />
            <Tr text="I reviewed the rules, examples and department assignments and approve this version for indexing." />
          </label>
          <Button className="self-start" loading={publish.isPending}
            disabled={query.isFetching || consent !== confirmation}
            onClick={() => publish.mutate(proposal)}>
            <Tr text="Publish reviewed version" />
          </Button>
        </>
      )}
    </Card>
  );
}
