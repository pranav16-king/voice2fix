import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  columnFilteringFeature,
  createColumnHelper,
  createFilteredRowModel,
  createPaginatedRowModel,
  createSortedRowModel,
  filterFn_includesString,
  globalFilteringFeature,
  rowPaginationFeature,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  tableFeatures,
  useTable,
} from '@tanstack/react-table';
import {
  AlertTriangle,
  ArrowDownUp,
  ChevronLeft,
  ChevronRight,
  Inbox,
  Link2,
  Lock,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { toast } from 'sonner';
import { fetchOverviewTickets } from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { ReviewQueueItem } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { useTr, useTranslator } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatPercent, formatSlaCountdown } from '../../utils/formatters';
import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  PriorityChip,
  SentimentChip,
} from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  DecisionBadge,
  Input,
  Modal,
  SkeletonCard,
  StatusChip,
  UnverifiedAiBadge,
} from '../../components/ui/Primitives';

import { automatic, reviewing, atRisk, overdue, duplicate, isDone } from './overviewData';

type QueueFilterKey =
  | 'AUTO'
  | 'REVIEW'
  | 'ALL'
  | 'RESTRICTED'
  | 'LOW_CONF'
  | 'SLA_ALERTS'
  | 'DUPLICATES'
  | 'DISPUTED';

const queueFeatures = tableFeatures({
  columnFilteringFeature,
  globalFilteringFeature,
  rowSortingFeature,
  rowPaginationFeature,
  filteredRowModel: createFilteredRowModel(),
  sortedRowModel: createSortedRowModel(),
  paginatedRowModel: createPaginatedRowModel(),
  filterFns: { includesString: filterFn_includesString },
  sortFns: { alphanumeric: sortFn_alphanumeric, basic: sortFn_basic },
});

const colHelper = createColumnHelper<typeof queueFeatures, ReviewQueueItem>();

const SummaryCell: React.FC<{
  item: ReviewQueueItem;
  canAccessRestricted: boolean;
}> = ({ item, canAccessRestricted }) => {
  const trCategory = useTr(item.category);
  const trSubcategory = useTr(item.subcategory);
  const trSummary = useTr(item.summary_en);
  const trMasked = useTr('Restricted Case — Sensitive Cell or Admin access required');

  if (item.restricted && !canAccessRestricted) {
    return (
      <div className="flex flex-col gap-1 min-w-[160px] max-w-[260px]">
        <div className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-block">
          <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>{trMasked}</span>
        </div>
        <span className="text-[11px] text-muted">
          Policy R-01 / R-02 protection active
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1 min-w-[160px] max-w-[260px]">
      <div className="text-[11px] font-semibold truncate text-muted">
        {trCategory}
        {trSubcategory ? ` · ${trSubcategory}` : ''}
      </div>
      <div className="text-[13px] leading-5 line-clamp-2 text-ink">
        {trSummary}
      </div>
      <UnverifiedAiBadge className="self-start" />
    </div>
  );
};

export const ReviewQueuePage: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { lang, translateTexts } = useTranslator();

  const [activeFilter, setActiveFilter] = useState<QueueFilterKey>('ALL');
  const [facets, setFacets] = useState({category:'',department:'',priority_band:''});
  const [searchQuery, setSearchQuery] = useState('');
  const [confidenceModalItem, setConfidenceModalItem] = useState<ReviewQueueItem | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const canAccessRestricted = user?.role === 'sensitive_cell' || user?.role === 'admin';

  const trTitle = useTr('Grievance queue');
  const trSubtitle = useTr('Review AI summaries, priority, policy decisions and service deadlines.');
  const trRefresh = useTr('Refresh');
  const trSearch = useTr('Search');
  const trColTicket = useTr('Ticket ID');
  const trColSummary = useTr('AI Summary');
  const trColSentiment = useTr('Sentiment');
  const trColConfidence = useTr('Confidence');
  const trColPriority = useTr('Priority');
  const trColPolicy = useTr('Policy Gate Rule');
  const trColDup = useTr('Duplicate Group');
  const trColSla = useTr('SLA / Alert');
  const trEmptyTitle = useTr('No grievances match the selected queue filter');
  const trEmptyDesc = useTr('Adjust filter chips or search terms, or wait for incoming citizen reports.');
  const trConfTitle = useTr('Confidence Breakdown');
  const trShowing = useTr('Showing');
  const trPrev = useTr('Previous');
  const trNext = useTr('Next');

  const trFilterAll = useTr('All');
  const trAuto = useTr('Auto-resolved');
  const trReview = useTr('In review');
  const trFilterRestricted = useTr('Restricted');
  const trFilterLowConf = useTr('Low confidence');
  const trFilterSla = useTr('SLA Alerts');
  const trFilterDup = useTr('Duplicates');
  const trFilterDisputed = useTr('Disputed / Reopened');

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60_000);
    return () => window.clearInterval(id);
  }, []);

  const queueQuery = useQuery({
    queryKey: ['cmd', 'review-queue',user?.id,user?.role],
    queryFn: () => fetchOverviewTickets(),
    staleTime: 15_000,
    retry: 1,
  });

  useEffect(() => {
    const onSse = () => {
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'review-queue'] });
    };
    window.addEventListener('v2f:sse', onSse);
    return () => window.removeEventListener('v2f:sse', onSse);
  }, [queryClient]);

  const rawRows = queueQuery.data?.tickets ?? [];

  useEffect(() => {
    if (lang === 'en' || rawRows.length === 0) return;
    const strings = rawRows
      .filter((r) => !r.restricted || canAccessRestricted)
      .flatMap((r) => [r.summary_en, r.category, r.subcategory, r.policy_reasoning ?? '']);
    void translateTexts(strings, lang);
  }, [rawRows, lang, canAccessRestricted, translateTexts]);

  const filteredData = useMemo(() => {
    return rawRows.filter((item) => {
      if (facets.category && facets.category!==item.category) return false;
      if (facets.department && facets.department!==item.department) return false;
      if (facets.priority_band && facets.priority_band!==item.priority_band) return false;
      if (activeFilter==='AUTO' && !automatic(item)) return false;
      if (activeFilter==='REVIEW' && !reviewing(item)) return false;
      if (activeFilter === 'RESTRICTED') {
        if (!item.restricted) return false;
      } else if (activeFilter === 'LOW_CONF') {
        if (item.has_policy_decision === false) return false;
        if (item.confidence.final >= 0.7 && !item.rule_applied.includes('R-05')) return false;
      } else if (activeFilter === 'SLA_ALERTS') {
        if (!atRisk(item) && !overdue(item,nowMs)) return false;
      } else if (activeFilter === 'DUPLICATES') {
        if (!duplicate(item)) return false;
      } else if (activeFilter === 'DISPUTED') {
        if (!item.was_disputed && item.status !== 'DISPUTED' && item.status !== 'REOPENED') {
          return false;
        }
      }

      const q = searchQuery.trim().toLowerCase();
      if (!q) return true;
      const summaryHaystack = item.restricted && !canAccessRestricted ? '' : item.summary_en.toLowerCase();
      return (
        item.ticket_id.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.department.toLowerCase().includes(q) ||
        item.rule_applied.toLowerCase().includes(q) ||
        summaryHaystack.includes(q)
      );
    });
  }, [rawRows, activeFilter, facets, searchQuery, canAccessRestricted, nowMs]);

  const columns = useMemo(
    () =>
      colHelper.columns([
        colHelper.accessor('ticket_id', {
        id: 'ticket_id',
        header: () => <span>{trColTicket}</span>,
        cell: (info) => {
          const item = info.row.original;
          return (
            <div className="flex flex-col gap-1 whitespace-nowrap">
              <div className="inline-flex items-center gap-1.5 font-mono-code text-[13px] font-semibold text-ink">
                {item.restricted ? (
                  <Lock className="w-3.5 h-3.5 shrink-0 text-block" strokeWidth={1.75} aria-label="Restricted" />
                ) : null}
                <span>{item.ticket_id}</span>
              </div>
              <StatusChip label={item.status} />
            </div>
          );
        },
      }),
      colHelper.accessor('summary_en', {
        id: 'summary_en',
        header: () => <span>{trColSummary}</span>,
        cell: (info) => (
          <SummaryCell item={info.row.original} canAccessRestricted={canAccessRestricted} />
        ),
      }),
      colHelper.accessor((row) => row.sentiment.label, {
        id: 'sentiment',
        header: () => <span>{trColSentiment}</span>,
        cell: (info) => {
          const item = info.row.original;
          if (item.restricted && !canAccessRestricted) {
            return <span className="text-[12px] text-muted opacity-60">Locked</span>;
          }
          return <SentimentChip sentiment={item.sentiment} />;
        },
      }),
      colHelper.accessor((row) => row.confidence.final, {
        id: 'confidence',
        header: () => <span>{trColConfidence}</span>,
        cell: (info) => {
          const item = info.row.original;
          if (item.has_policy_decision === false || (item.restricted && !canAccessRestricted)) return '—';
          const val = item.confidence.final;
          const isLow = val < 0.7;
          return (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setConfidenceModalItem(item);
              }}
              title="Click for AI confidence breakdown"
              className={`h-7 px-2.5 rounded-[8px] font-mono-code text-[12px] font-semibold tabular-nums cursor-pointer border transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                isLow
                  ? 'bg-ask-bg text-ask border-ask/25'
                  : 'bg-raised text-ink border-line'
              }`}
            >
              {formatConfidence(val)}
            </button>
          );
        },
      }),
      colHelper.accessor('priority_score', {
        id: 'priority_score',
        header: () => <span>{trColPriority}</span>,
        cell: (info) => {
          const item = info.row.original;
          return (
            <PriorityChip
              score={item.priority_score}
              band={item.priority_band}
              factors={item.priority_factors}
            />
          );
        },
      }),
      colHelper.accessor('rule_applied', {
        id: 'rule_applied',
        header: () => <span>{trColPolicy}</span>,
        cell: (info) => {
          const item = info.row.original;
          return (
            <div className="flex flex-col gap-1 min-w-[115px] max-w-[175px]">
              <div className="inline-flex flex-wrap items-center gap-1.5">
                <span
                  className={`font-mono-code text-[11px] font-semibold px-1.5 py-0.5 rounded-[6px] border ${
                    item.restricted
                      ? 'bg-block-bg text-block border-block/25'
                      : 'bg-raised text-ink border-line'
                  }`}
                >
                  {item.rule_applied}
                </span>
                <DecisionBadge decision={item.decision} label={item.decision} />
              </div>
              {item.policy_reasoning && (!item.restricted || canAccessRestricted) ? (
                <span className="text-[11px] line-clamp-2 text-muted">
                  {item.policy_reasoning}
                </span>
              ) : null}
            </div>
          );
        },
      }),
      colHelper.accessor('duplicate_count', {
        id: 'duplicate_count',
        header: () => <span>{trColDup}</span>,
        cell: (info) => {
          const item = info.row.original;
          if (!item.incident_id && item.duplicate_count <= 1) {
            return (
              <span className="text-[12px] tabular-nums text-muted">
                —
              </span>
            );
          }
          const count = Math.max(1, item.duplicate_count);
          return (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                navigate(
                  item.incident_id
                    ? `/cmd/duplicates?incident=${encodeURIComponent(item.incident_id)}`
                    : '/cmd/duplicates',
                );
              }}
              className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] text-[12px] font-semibold tabular-nums cursor-pointer bg-raised text-ink border border-line hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              title={item.incident_id ? `Open incident ${item.incident_id}` : 'View duplicate clusters'}
            >
              <Link2 className="w-3.5 h-3.5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
              <span>×{count}</span>
            </button>
          );
        },
      }),
      colHelper.accessor('sla_deadline', {
        id: 'sla_deadline',
        header: () => <span>{trColSla}</span>,
        cell: (info) => {
          const item = info.row.original;
          if (isDone(item)) return '—';
          if (item.sla_paused) return 'Paused';
          const sla = formatSlaCountdown(item.sla_deadline, nowMs);
          return (
            <div className="flex flex-col gap-1 items-start">
              <StatusChip label={sla.text} tone={sla.tone} />
              {item.alert_level || item.risk_band === 'HIGH' || item.risk_band === 'CRITICAL' ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-block">
                  <AlertTriangle className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>
                    {[item.alert_level, item.risk_band ? `${item.risk_band} risk` : ''].filter(Boolean).join(' · ')}
                  </span>
                </span>
              ) : null}
            </div>
          );
        },
      }),
    ]),
    [
      trColTicket,
      trColSummary,
      trColSentiment,
      trColConfidence,
      trColPriority,
      trColPolicy,
      trColDup,
      trColSla,
      canAccessRestricted,
      navigate,
      nowMs,
    ],
  );

  const table = useTable({
    features: queueFeatures,
    data: filteredData,
    columns,
    initialState: {
      pagination: { pageIndex: 0, pageSize: 20 },
    },
  });

  const filterChips: Array<{
    key: QueueFilterKey;
    label: string;
    icon?: React.ReactNode;
  }> = [
    { key: 'ALL', label: trFilterAll },
    { key: 'AUTO', label: trAuto },
    { key: 'REVIEW', label: trReview },
    { key: 'RESTRICTED', label: trFilterRestricted, icon: <Lock className="w-3.5 h-3.5" strokeWidth={1.75} /> },
    { key: 'LOW_CONF', label: trFilterLowConf, icon: <SlidersHorizontal className="w-3.5 h-3.5" strokeWidth={1.75} /> },
    { key: 'SLA_ALERTS', label: trFilterSla, icon: <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} /> },
    { key: 'DUPLICATES', label: trFilterDup, icon: <Link2 className="w-3.5 h-3.5" strokeWidth={1.75} /> },
    { key: 'DISPUTED', label: trFilterDisputed, icon: <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} /> },
  ];

  const handleRowClick = (item: ReviewQueueItem) => {
    if (item.restricted && !canAccessRestricted) {
      toast.error('Restricted ticket locked. Sensitive Cell or Admin role required.');
      return;
    }
    navigate(`/cmd/cases/${encodeURIComponent(item.ticket_id)}`);
  };

  const rows = table.getRowModel().rows;
  const pageCount = table.getPageCount();
  const pageIndex = table.store.state.pagination?.pageIndex ?? 0;

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={trTitle}
        subtitle={trSubtitle}
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'review-queue'] })}
            loading={queueQuery.isFetching}
            icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
          >
            {trRefresh}
          </Button>
        }
      />

      {queueQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(queueQuery.error, 'Failed to load review queue')}
          onRetry={() => void queueQuery.refetch()}
        />
      ) : null}

      {queueQuery.data?.limited && <p className="text-ask">The server returned a limited queue. Some records may be missing.</p>}
      {/* Filter Toolbar */}
      <Card padding="sm">
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Queue filters">
            {filterChips.map((chip) => {
              const active = activeFilter === chip.key;
              return (
                <button
                  key={chip.key}
                  type="button"
                  onClick={() => setActiveFilter(chip.key)}
                  aria-pressed={active}
                  className={`h-8 px-3 rounded-[8px] inline-flex items-center gap-1.5 text-[12px] font-semibold border transition-colors duration-120 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                    active
                      ? 'bg-accent text-on-accent border-accent'
                      : 'bg-raised text-muted border-line hover:text-ink'
                  }`}
                >
                  {chip.icon}
                  <span>{chip.label}</span>
                </button>
              );
            })}
          </div>

          <div className="workspace-fields">
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={trSearch}
              aria-label={trSearch}
              leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
            />
            {(['category','department','priority_band'] as const).map((key,i)=>
              <select key={key} className="workspace-select" aria-label={['Category','Department','Priority'][i]} value={facets[key]}
                onChange={e=>setFacets({...facets,[key]:e.target.value})}>
                <option value="">{['All categories','All departments','All priorities'][i]}</option>
                {[...new Set(rawRows.map(row=>row[key]))].sort().map(value=><option key={value}>{value}</option>)}
              </select>)}
            <button className="workspace-select" onClick={()=>{setActiveFilter('ALL');setSearchQuery('');setFacets({category:'',department:'',priority_band:''});}}>Reset</button>
          </div>
        </div>
      </Card>

      {activeFilter === 'RESTRICTED' && !canAccessRestricted ? (
        <div className="rounded-[12px] p-3.5 flex items-center gap-2.5 text-[13px] bg-ask-bg border border-ask/35 text-ask">
          <Lock className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>
            Restricted cases are masked and locked for your current role ({user?.role}). Sensitive Cell or Admin permissions are required to open them.
          </span>
        </div>
      ) : null}

      {queueQuery.isLoading ? (
        <SkeletonCard lines={6} />
      ) : filteredData.length === 0 ? (
        <EmptyState
          icon={<Inbox className="w-6 h-6" strokeWidth={1.75} />}
          title={trEmptyTitle}
          description={trEmptyDesc}
        />
      ) : (
        <Card padding="none" className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="review-table w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-raised">
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr
                    key={headerGroup.id}
                    className="h-9 bg-raised border-b border-line"
                  >
                    {headerGroup.headers.map((header) => {
                      const canSort = header.column.getCanSort();
                      return (
                        <th
                          key={header.id}
                          className="px-2.5 text-[12px] font-semibold whitespace-nowrap select-none text-muted"
                        >
                          {canSort ? (
                            <button
                              type="button"
                              onClick={header.column.getToggleSortingHandler()}
                              className="inline-flex items-center gap-1 cursor-pointer hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
                            >
                              <table.FlexRender header={header} />
                              <ArrowDownUp className="w-3 h-3 opacity-60" strokeWidth={1.75} aria-hidden="true" />
                            </button>
                          ) : (
                            <table.FlexRender header={header} />
                          )}
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((row) => {
                  const item = row.original;
                  const locked = item.restricted && !canAccessRestricted;
                  const rowTint = item.restricted || item.alert_level === 'CRITICAL'
                    ? 'bg-block-bg/45 hover:bg-block-bg/70'
                    : item.risk_band === 'HIGH' || item.was_disputed
                      ? 'bg-ask-bg/45 hover:bg-ask-bg/70'
                      : 'hover:bg-raised';
                  return (
                    <tr
                      key={row.id}
                      onClick={() => handleRowClick(item)}
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handleRowClick(item);
                        }
                      }}
                      className={`transition-colors duration-120 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        locked
                          ? 'opacity-75 cursor-not-allowed bg-block-bg/30'
                          : `${rowTint} cursor-pointer`
                      }`}
                    >
                      {row.getAllCells().map((cell) => (
                        <td key={cell.id} data-label={({
                          confidence:trColConfidence,priority_score:trColPriority,sentiment:trColSentiment,duplicate_count:trColDup,
                          sla_deadline:trColSla,rule_applied:trColPolicy,
                        } as Record<string,string>)[cell.column.id]} className="px-2.5 py-2.5 align-top">
                          <table.FlexRender cell={cell} />
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination Footer (20 items/page) */}
          <div className="px-4 py-3 border-t border-line flex items-center justify-between gap-3 text-[12px] text-muted">
            <span className="tabular-nums">
              {trShowing} {rows.length} of {filteredData.length}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={!table.getCanPreviousPage()}
                onClick={() => table.previousPage()}
                icon={<ChevronLeft className="w-4 h-4" strokeWidth={1.75} />}
              >
                {trPrev}
              </Button>
              <span className="font-mono-code tabular-nums px-2">
                {pageIndex + 1} / {Math.max(1, pageCount)}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={!table.getCanNextPage()}
                onClick={() => table.nextPage()}
              >
                <span>{trNext}</span>
                <ChevronRight className="w-4 h-4" strokeWidth={1.75} />
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Confidence Breakdown Modal */}
      <Modal
        open={Boolean(confidenceModalItem)}
        onClose={() => setConfidenceModalItem(null)}
        title={trConfTitle}
        subtitle={confidenceModalItem ? `${confidenceModalItem.ticket_id} · ${confidenceModalItem.rule_applied}` : undefined}
      >
        {confidenceModalItem ? (
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between gap-2">
              <UnverifiedAiBadge />
              <span className="font-mono-code text-[14px] font-semibold tabular-nums text-ink">
                Final: {formatConfidence(confidenceModalItem.confidence.final)} ({formatPercent(confidenceModalItem.confidence.final)})
              </span>
            </div>

            <div className="flex flex-col gap-3">
              {(
                [
                  { label: 'Intake extraction confidence', val: confidenceModalItem.confidence.intake },
                  { label: 'Category Master semantic match', val: confidenceModalItem.confidence.category_match },
                  { label: 'RAG precedent consistency', val: confidenceModalItem.confidence.rag },
                  { label: 'Final composite policy confidence', val: confidenceModalItem.confidence.final },
                ] as Array<{ label: string; val?: number }>
              ).map((metric) => {
                if (metric.val === undefined) return null;
                const pct = Math.min(100, Math.max(0, metric.val <= 1 ? metric.val * 100 : metric.val));
                return (
                  <div key={metric.label} className="flex flex-col gap-1">
                    <div className="flex items-center justify-between text-[13px]">
                      <span className="text-ink">{metric.label}</span>
                      <span className="font-mono-code font-semibold tabular-nums text-ink">
                        {formatConfidence(metric.val)}
                      </span>
                    </div>
                    <div className="h-2 rounded-full overflow-hidden bg-raised border border-line">
                      <div
                        className={`h-full rounded-full ${pct < 70 ? 'bg-ask' : 'bg-allow'}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {confidenceModalItem.policy_reasoning ? (
              <div className="rounded-[12px] p-3 text-[13px] leading-5 bg-raised border border-line text-muted">
                <div className="inline-flex items-center gap-1.5 font-semibold mb-1 text-ink">
                  <ShieldAlert className="w-4 h-4" strokeWidth={1.75} />
                  <span>Policy reasoning</span>
                </div>
                <p>{confidenceModalItem.policy_reasoning}</p>
              </div>
            ) : null}
          </div>
        ) : null}
      </Modal>
    </div>
  );
};
