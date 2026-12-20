import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, FileSearch, FolderSearch } from 'lucide-react';
import { fetchReviewQueue } from '../../../api/commandCentre';
import { Button, Card, Input, SkeletonCard, UnverifiedAiBadge } from '../../../components/ui/Primitives';
import { EmptyState, ErrorBanner, PageHeader, PriorityChip } from '../../../components/cmd/CommandPrimitives';
import { useTr } from '../../../i18n/TranslatorProvider';
import { useAuthStore } from '../../../store/auth';

export function CaseSelector() {
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const canReviewRestricted = ['admin', 'sensitive_cell', 'supervisor'].includes(user?.role ?? '');
  const [selectedInput, setSelectedInput] = useState('');
  const trTitle = useTr('Cases & Evidence');
  const trSub = useTr('Inspect a grievance, its supporting evidence and recorded decisions.');
  const trSelectorTitle = useTr('Select a case to inspect');
  const queueQuery = useQuery({
    queryKey: ['cmd', 'case-selector', user?.id, user?.role],
    queryFn: () => fetchReviewQueue(),
    staleTime: 15000,
    retry: 1,
  });
  const candidates = (queueQuery.data ?? []).filter(
    (item) => !(item.restricted || item.identity_hiding || item.sensitive) || canReviewRestricted,
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={trTitle} subtitle={trSub} />

      <Card>
        <div className="flex flex-col gap-4 max-w-[680px]">
          <h2 className="text-[15px] font-semibold text-ink">{trSelectorTitle}</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (selectedInput.trim()) {
                navigate(`/cmd/cases/${encodeURIComponent(selectedInput.trim())}`);
              }
            }}
            className="flex flex-col sm:flex-row gap-3"
          >
            <Input
              value={selectedInput}
              onChange={(e) => setSelectedInput(e.target.value)}
              placeholder="GRV-20261110-0017"
              aria-label="Ticket ID"
            />
            <Button type="submit" icon={<FolderSearch className="w-4 h-4" strokeWidth={1.75} />}>
              Inspect Case
            </Button>
          </form>
        </div>
      </Card>

      {queueQuery.error ? (
        <ErrorBanner message="Unable to load cases" onRetry={() => void queueQuery.refetch()} />
      ) : queueQuery.isLoading ? (
        <SkeletonCard lines={5} />
      ) : candidates.length === 0 ? (
        <EmptyState
          icon={<FileSearch className="w-6 h-6" strokeWidth={1.75} />}
          title="No cases available to inspect"
          description="Open the Review Queue or submit a citizen grievance to inspect Policy Gate decisions and RAG evidence."
          action={
            <Link to="/cmd/queue">
              <Button variant="secondary">Review Queue</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {candidates.slice(0, 12).map((item) => (
            <Card
              key={item.ticket_id}
              className="flex flex-col justify-between gap-3 hover:bg-raised transition-colors duration-120"
            >
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-code text-[13px] font-semibold text-ink">{item.ticket_id}</span>
                  <PriorityChip score={item.priority_score} band={item.priority_band} />
                </div>
                <div className="text-[12px] font-semibold text-muted">{item.category}</div>
                <p className="text-[13px] line-clamp-2 text-ink">{item.summary_en}</p>
                <UnverifiedAiBadge className="self-start" />
              </div>
              <div className="flex items-center justify-between pt-2 border-t border-line">
                <span className="font-mono-code text-[11px] text-muted">{item.rule_applied}</span>
                <Link
                  to={`/cmd/cases/${encodeURIComponent(item.ticket_id)}`}
                  className="text-[13px] font-semibold inline-flex items-center gap-1 text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                >
                  <span>Inspect</span>
                  <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
