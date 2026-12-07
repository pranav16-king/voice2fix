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
import { fetchReviewQueue } from '../../api/commandCentre';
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
  Input,
  Modal,
  SkeletonCard,
  StatusChip,
  UnverifiedAiBadge,
} from '../../components/ui/Primitives';

type QueueFilterKey =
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
        <div className="inline-flex items-center gap-1.5 text-[13px] font-semibold" style={{ color: 'var(--danger)' }}>
          <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>{trMasked}</span>
        </div>
        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
          Policy R-01 / R-02 protection active
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1 min-w-[160px] max-w-[260px]">
      <div className="text-[11px] font-semibold truncate" style={{ color: 'var(--primary-text)' }}>
        {trCategory}
        {trSubcategory ? ` · ${trSubcategory}` : ''}
      </div>
      <div className="text-[13px] leading-5 line-clamp-2" style={{ color: 'var(--text)' }}>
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
  const [searchQuery, setSearchQuery] = useState('');
  const [confidenceModalItem, setConfidenceModalItem] = useState<ReviewQueueItem | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const canAccessRestricted = user?.role === 'sensitive_cell' || user?.role === 'admin';

  const trTitle = useTr('Review Queue');
  const trSubtitle = useTr('Human review queue with AI summaries, confidence breakdown, and policy gates');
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
    queryKey: ['cmd', 'review-queue'],
    queryFn: () => fetchReviewQueue(),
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

  const rawRows = queueQuery.data ?? [];

  useEffect(() => {
    if (lang === 'en' || rawRows.length === 0) return;
    const strings = rawRows
      .filter((r) => !r.restricted || canAccessRestricted)
      .flatMap((r) => [r.summary_en, r.category, r.subcategory, r.policy_reasoning ?? '']);
    void translateTexts(strings, lang);
  }, [rawRows, lang, canAccessRestricted, translateTexts]);

  const filteredData = useMemo(() => {
    return rawRows.filter((item) => {
      if (activeFilter === 'RESTRICTED') {
        if (!item.restricted) return false;
      } else if (activeFilter === 'LOW_CONF') {
        if (item.confidence.final >= 0.7 && !item.rule_applied.includes('R-05')) return false;
      } else if (activeFilter === 'SLA_ALERTS') {
        const sla = formatSlaCountdown(item.sla_deadline, nowMs);
        if (
          !item.alert_level &&
          item.risk_band !== 'HIGH' &&
          item.risk_band !== 'CRITICAL' &&
          !sla.isOverdue
        ) {
          return false;
        }
      } else if (activeFilter === 'DUPLICATES') {
        if (item.duplicate_count <= 1 && !item.incident_id) return false;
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
  }, [rawRows, activeFilter, searchQuery, canAccessRestricted, nowMs]);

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
              <div className="inline-flex items-center gap-1.5 font-mono-code text-[13px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                {item.restricted ? (
                  <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} style={{ color: 'var(--danger)' }} aria-label="Restricted" />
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
            return <span className="text-[12px]" style={{ color: 'var(--text-disabled)' }}>Locked</span>;
          }
          return <SentimentChip sentiment={item.sentiment} />;
        },
      }),
      colHelper.accessor((row) => row.confidence.final, {
        id: 'confidence',
        header: () => <span>{trColConfidence}</span>,
        cell: (info) => {
          const item = info.row.original;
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
              style={{
                backgroundColor: isLow ? 'var(--warning-bg)' : 'var(--surface-alt)',
                color: isLow ? 'var(--warning)' : 'var(--text)',
                border: '1px solid var(--border)',
              }}
              className="h-7 px-2.5 rounded-[8px] font-mono-code text-[12px] font-semibold tabular-nums cursor-pointer hover:opacity-85"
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
            <div className="flex flex-col gap-1 min-w-[115px] max-w-[170px]">
              <div className="inline-flex items-center gap-1.5">
                <span
                  className="font-mono-code text-[11px] font-semibold px-1.5 py-0.5 rounded-[6px]"
                  style={{
                    backgroundColor: item.restricted ? 'var(--danger-bg)' : 'var(--primary-soft)',
                    color: item.restricted ? 'var(--danger)' : 'var(--primary-text)',
                  }}
                >
                  {item.rule_applied}
                </span>
                <span className="text-[11px] font-semibold" style={{ color: 'var(--text-muted)' }}>
                  {item.decision}
                </span>
              </div>
              {item.policy_reasoning && (!item.restricted || canAccessRestricted) ? (
                <span className="text-[11px] line-clamp-2" style={{ color: 'var(--text-muted)' }}>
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
              <span className="text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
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
              style={{
                backgroundColor: 'var(--info-bg)',
                color: 'var(--info)',
                border: '1px solid var(--border)',
              }}
              className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] text-[12px] font-semibold tabular-nums cursor-pointer"
              title={item.incident_id ? `Open incident ${item.incident_id}` : 'View duplicate clusters'}
            >
              <Link2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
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
          const sla = formatSlaCountdown(item.sla_deadline, nowMs);
          return (
            <div className="flex flex-col gap-1 items-start">
              <StatusChip label={sla.text} tone={sla.tone} />
              {item.alert_level || item.risk_band === 'HIGH' || item.risk_band === 'CRITICAL' ? (
                <span
                  className="inline-flex items-center gap-1 text-[11px] font-semibold"
                  style={{ color: 'var(--danger)' }}
                >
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

      {/* Filter Toolbar */}
      <Card padding="sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Queue filters">
            {filterChips.map((chip) => {
              const active = activeFilter === chip.key;
              return (
                <button
                  key={chip.key}
                  type="button"
                  onClick={() => setActiveFilter(chip.key)}
                  aria-pressed={active}
                  style={{
                    backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                    color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                    border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                  }}
                  className="h-8 px-3 rounded-[8px] inline-flex items-center gap-1.5 text-[12px] font-semibold transition-colors duration-120 cursor-pointer"
                >
                  {chip.icon}
                  <span>{chip.label}</span>
                </button>
              );
            })}
          </div>

          <div className="w-full lg:w-72">
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={trSearch}
              aria-label={trSearch}
              leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
            />
          </div>
        </div>
      </Card>

      {activeFilter === 'RESTRICTED' && !canAccessRestricted ? (
        <div
          className="rounded-[12px] p-3.5 flex items-center gap-2.5 text-[13px]"
          style={{
            backgroundColor: 'var(--warning-bg)',
            border: '1px solid var(--warning)',
            color: 'var(--warning)',
          }}
        >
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
            <table className="w-full border-collapse text-left">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr
                    key={headerGroup.id}
                    style={{ backgroundColor: 'var(--surface-alt)' }}
                    className="h-11 hairline-b"
                  >
                    {headerGroup.headers.map((header) => {
                      const canSort = header.column.getCanSort();
                      return (
                        <th
                          key={header.id}
                          className="px-2.5 text-[12px] font-semibold whitespace-nowrap select-none"
                          style={{ color: 'var(--text-muted)' }}
                        >
                          {canSort ? (
                            <button
                              type="button"
                              onClick={header.column.getToggleSortingHandler()}
                              className="inline-flex items-center gap-1 cursor-pointer hover:text-[var(--text)]"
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
              <tbody className="divide-y divide-[var(--border)]">
                {rows.map((row) => {
                  const item = row.original;
                  const locked = item.restricted && !canAccessRestricted;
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
                      className={`transition-colors duration-120 ${
                        locked
                          ? 'opacity-75 cursor-not-allowed'
                          : 'hover:bg-[var(--surface-alt)] cursor-pointer'
                      }`}
                    >
                      {row.getAllCells().map((cell) => (
                        <td key={cell.id} className="px-2.5 py-2.5 align-top">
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
          <div
            className="px-4 py-3 hairline-t flex items-center justify-between gap-3 text-[12px]"
            style={{ color: 'var(--text-muted)' }}
          >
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
              <span className="font-mono-code text-[14px] font-bold tabular-nums" style={{ color: 'var(--primary-text)' }}>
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
                      <span style={{ color: 'var(--text)' }}>{metric.label}</span>
                      <span className="font-mono-code font-semibold tabular-nums" style={{ color: 'var(--text)' }}>
                        {formatConfidence(metric.val)}
                      </span>
                    </div>
                    <div
                      className="h-2 rounded-full overflow-hidden"
                      style={{ backgroundColor: 'var(--surface-alt)' }}
                    >
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${pct}%`,
                          backgroundColor: pct < 70 ? 'var(--warning)' : 'var(--primary)',
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {confidenceModalItem.policy_reasoning ? (
              <div
                className="rounded-[12px] p-3 text-[13px] leading-5"
                style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)', color: 'var(--text-muted)' }}
              >
                <div className="inline-flex items-center gap-1.5 font-semibold mb-1" style={{ color: 'var(--text)' }}>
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
