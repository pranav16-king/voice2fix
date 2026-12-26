import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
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
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Download,
  Filter,
  Inbox,
  LayoutGrid,
  Link2,
  List,
  Lock,
  MapPin,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Users,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import { fetchBackendHealth, fetchOverviewTickets } from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { ReviewQueueItem } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { useTr, useTranslator } from '../../i18n/TranslatorProvider';
import {
  formatConfidence,
  formatIstShort,
  formatIstTimestamp,
  formatPercent,
  formatSlaCountdown,
} from '../../utils/formatters';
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

import { automatic, reviewing, atRisk, overdue, duplicate, isDone } from './overviewData';

const LOW_CONFIDENCE_THRESHOLD = 0.7;

type QueueFilterKey =
  | 'ALL'
  | 'NEW_UNASSIGNED'
  | 'IN_PROGRESS'
  | 'AUTO_ROUTED'
  | 'AUTO'
  | 'REVIEW'
  | 'RESTRICTED'
  | 'LOW_CONF'
  | 'SLA_ALERTS'
  | 'DUPLICATES'
  | 'DISPUTED'
  | 'RESOLVED';

type ViewMode = 'table' | 'cards';

const isUnassigned = (item: ReviewQueueItem) =>
  !isDone(item) &&
  ['RECEIVED', 'CREATED', 'OPEN', 'NEW'].includes(item.status.toUpperCase());

const isInProgressStatus = (item: ReviewQueueItem) =>
  !isDone(item) &&
  ['ASSIGNED', 'IN_PROGRESS', 'ROUTED', 'ACCEPTED', 'ON_SITE'].includes(
    item.status.toUpperCase(),
  );

const isAutoRouted = (item: ReviewQueueItem) =>
  item.decision.toUpperCase() === 'AUTO_ROUTE' && !automatic(item);

const csvSafe = (val: unknown) => {
  const s = String(val ?? '').replace(/"/g, '""');
  const guarded = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  return `"${guarded}"`;
};

const humanizeStatus = (raw: string) =>
  raw
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/^./, (c) => c.toUpperCase());

const statusTone = (
  status: string,
): 'info' | 'success' | 'warning' | 'danger' | 'neutral' => {
  const s = status.toUpperCase();
  if (['RESOLVED', 'RESOLVED_PENDING_CITIZEN', 'CLOSED', 'CLOSED_AUTO', 'COMPLETED'].includes(s)) {
    return 'success';
  }
  if (['ASSIGNED', 'IN_PROGRESS', 'ROUTED', 'ACCEPTED', 'ON_SITE'].includes(s)) {
    return 'info';
  }
  if (['IN_REVIEW', 'DISPUTED', 'REOPENED', 'PENDING_CITIZEN'].includes(s)) {
    return 'warning';
  }
  if (['REJECTED', 'ESCALATED', 'BREACHED'].includes(s)) {
    return 'danger';
  }
  return 'neutral';
};

const routingLabel = (
  item: ReviewQueueItem,
): { text: string; shortText: string; tone: 'success' | 'warning' | 'danger' | 'neutral' | 'info' } => {
  const dec = (item.decision || '').toUpperCase();
  if (item.restricted || dec === 'HUMAN_REVIEW_RESTRICTED') {
    return { text: 'Restricted', shortText: 'Restricted', tone: 'danger' };
  }
  if (dec === 'AUTO_RESOLVE') {
    return {
      text: automatic(item) ? 'Auto-resolved' : 'Pending resolution',
      shortText: automatic(item) ? 'Auto-resolved' : 'Pending',
      tone: 'success',
    };
  }
  if (dec === 'AUTO_ROUTE') {
    return { text: 'Auto-routed', shortText: 'Auto-routed', tone: 'info' };
  }
  if (dec.startsWith('HUMAN_REVIEW')) {
    return { text: 'Human review required', shortText: 'Human review', tone: 'warning' };
  }
  if (item.rule_applied === 'R-07') {
    return { text: 'Assignment pending', shortText: 'Unassigned', tone: 'warning' };
  }
  return { text: 'Pending review', shortText: 'Pending', tone: 'neutral' };
};

const isIncoherentSummary = (item: ReviewQueueItem) => {
  const sent = (item.sentiment?.label || '').toUpperCase();
  const txt = (item.summary_en || '').trim();
  return sent === 'UNKNOWN' || (txt.length > 0 && txt.split(/\s+/).length < 4);
};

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
  const [expanded, setExpanded] = useState(false);

  if (item.restricted && !canAccessRestricted) {
    return (
      <div className="flex flex-col gap-1 min-w-[165px] max-w-[235px]">
        <div className="inline-flex items-center gap-1 text-[12px] font-medium text-block">
          <Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>{trMasked}</span>
        </div>
        <span className="text-[10px] text-muted">
          Policy R-01 / R-02 protection active
        </span>
      </div>
    );
  }

  const placeParts = [item.locality, item.taluka].filter(Boolean);
  const locationLine = placeParts.length > 0 ? placeParts.join(', ') : item.location;
  const affectedLabel =
    item.affected_people?.display ||
    (item.affected_households != null && String(item.affected_households).trim() !== ''
      ? `${item.affected_households} ${item.affected_households_unit || 'households'} reported`
      : item.affected_scope || '');
  const assignedConfirmed = isInProgressStatus(item) || isDone(item);
  const incoherent = isIncoherentSummary(item);

  return (
    <div className="flex flex-col gap-0.5 min-w-[175px] max-w-[235px]">
      <div className="text-[10px] font-semibold truncate text-muted">
        {trCategory}
        {trSubcategory ? ` · ${trSubcategory}` : ''}
      </div>
      <div className={`text-[12px] leading-[17px] text-ink ${expanded ? '' : 'line-clamp-2'}`}>
        {trSummary}
      </div>
      <div className="flex flex-wrap items-center gap-1 pt-0.5">
        <UnverifiedAiBadge />
        {incoherent ? (
          <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-[5px] border border-ask/25 bg-ask-bg text-ask text-[10px] font-medium">
            <AlertTriangle className="w-2.5 h-2.5 shrink-0" strokeWidth={1.75} />
            Needs clarification
          </span>
        ) : null}
        {(item.summary_en || '').length > 85 ? (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setExpanded((v) => !v);
            }}
            className="text-[10px] font-medium text-muted hover:text-ink underline cursor-pointer"
          >
            {expanded ? 'Less' : 'More'}
          </button>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-x-2 text-[10px] text-muted">
        <span className="truncate max-w-[155px]">
          {assignedConfirmed ? item.department : `Candidate: ${item.department}`}
        </span>
        {locationLine && locationLine !== 'Unknown' ? (
          <span className="inline-flex items-center gap-0.5 truncate max-w-[150px]">
            <MapPin className="w-2.5 h-2.5 shrink-0 opacity-70" strokeWidth={1.75} />
            {locationLine}
          </span>
        ) : null}
        {affectedLabel ? (
          <span
            className="inline-flex items-center gap-0.5 truncate max-w-[165px] text-ink/80"
            title={`Affected: ${affectedLabel}`}
          >
            <Users className="w-2.5 h-2.5 shrink-0 opacity-70" strokeWidth={1.75} />
            {affectedLabel}
          </span>
        ) : null}
      </div>
    </div>
  );
};

export const ReviewQueuePage: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuthStore();
  const { lang, translateTexts } = useTranslator();

  const initialTab = (searchParams.get('tab') as QueueFilterKey) || 'ALL';
  const initialView: ViewMode = searchParams.get('view') === 'cards' ? 'cards' : 'table';

  const [activeFilter, setActiveFilter] = useState<QueueFilterKey>(initialTab);
  const [viewMode, setViewMode] = useState<ViewMode>(initialView);
  const [showFilters, setShowFilters] = useState(false);
  const [facets, setFacets] = useState({
    category: searchParams.get('category') ?? '',
    department: searchParams.get('department') ?? '',
    priority_band: searchParams.get('priority') ?? '',
    status: searchParams.get('status') ?? '',
    sentiment: searchParams.get('sentiment') ?? '',
    decision: searchParams.get('decision') ?? '',
    sla_risk: searchParams.get('sla') ?? '',
    location: searchParams.get('location') ?? '',
  });
  const [searchInput, setSearchInput] = useState(searchParams.get('q') ?? '');
  const [debouncedSearch, setDebouncedSearch] = useState(searchParams.get('q') ?? '');
  const [confidenceModalItem, setConfidenceModalItem] = useState<ReviewQueueItem | null>(null);
  const [policyModalItem, setPolicyModalItem] = useState<ReviewQueueItem | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const canAccessRestricted = user?.role === 'sensitive_cell' || user?.role === 'admin';
  const canExport =
    user?.role === 'admin' ||
    user?.role === 'supervisor' ||
    user?.role === 'officer' ||
    user?.role === 'sensitive_cell';

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchInput), 200);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    const next = new URLSearchParams();
    if (activeFilter !== 'ALL') next.set('tab', activeFilter);
    if (viewMode === 'cards') next.set('view', 'cards');
    if (debouncedSearch.trim()) next.set('q', debouncedSearch.trim());
    if (facets.category) next.set('category', facets.category);
    if (facets.department) next.set('department', facets.department);
    if (facets.priority_band) next.set('priority', facets.priority_band);
    if (facets.status) next.set('status', facets.status);
    if (facets.sentiment) next.set('sentiment', facets.sentiment);
    if (facets.decision) next.set('decision', facets.decision);
    if (facets.sla_risk) next.set('sla', facets.sla_risk);
    if (facets.location) next.set('location', facets.location);
    setSearchParams(next, { replace: true });
  }, [activeFilter, viewMode, debouncedSearch, facets, setSearchParams]);

  // Live 1-second tick for reverse SLA countdowns across table and card views.
  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const trTitle = useTr('Grievance queue');
  const trSubtitle = useTr('Review AI summaries, priority, policy decisions and service deadlines.');
  const trRefresh = useTr('Refresh');
  const trSearch = useTr('Search ID, summary, dept, locality...');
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
  const trAiEstimate = useTr('AI estimate');
  const trShowing = useTr('Showing');
  const trPrev = useTr('Previous');
  const trNext = useTr('Next');

  const trFilterAll = useTr('All');
  const trAutoRouted = useTr('Auto-routed');
  const trAuto = useTr('Auto-resolved');
  const trReview = useTr('In review');
  const trFilterRestricted = useTr('Restricted');
  const trFilterLowConf = useTr('Low confidence');
  const trFilterSla = useTr('SLA Alerts');
  const trFilterDup = useTr('Duplicates');
  const trFilterDisputed = useTr('Disputed / Reopened');

  const queueQuery = useQuery({
    queryKey: ['cmd', 'review-queue', user?.id, user?.role],
    queryFn: () => fetchOverviewTickets(),
    staleTime: 15_000,
    retry: 1,
  });

  const healthQuery = useQuery({
    queryKey: ['cmd', 'health-provenance'],
    queryFn: fetchBackendHealth,
    staleTime: 60_000,
    retry: 0,
  });

  useEffect(() => {
    const onSse = () => {
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'review-queue'] });
    };
    window.addEventListener('v2f:sse', onSse);
    return () => window.removeEventListener('v2f:sse', onSse);
  }, [queryClient]);

  const rawRows = queueQuery.data?.tickets ?? [];

  const stats = useMemo(() => {
    let unassignedCount = 0;
    let inProgressCount = 0;
    let pendingReviewCount = 0;
    let slaAlertCount = 0;
    let resolvedCount = 0;
    for (const r of rawRows) {
      if (isUnassigned(r)) unassignedCount++;
      if (isInProgressStatus(r)) inProgressCount++;
      if (reviewing(r)) pendingReviewCount++;
      if (atRisk(r) || overdue(r, nowMs)) slaAlertCount++;
      if (isDone(r)) resolvedCount++;
    }
    return {
      total: rawRows.length,
      unassigned: unassignedCount,
      inProgress: inProgressCount,
      pendingReview: pendingReviewCount,
      slaAlerts: slaAlertCount,
      resolved: resolvedCount,
    };
  }, [rawRows, nowMs]);

  const provenanceMeta = useMemo(() => {
    const origins = rawRows
      .map((r) => (r.data_origin ?? '').trim().toLowerCase())
      .filter(Boolean);
    const hasSyntheticOrigin = origins.some((o) =>
      /synthetic|demo|seed|mock/.test(o),
    );
    const healthProvenance = healthQuery.data?.data_provenance;
    if (hasSyntheticOrigin || healthProvenance?.is_synthetic === true) {
      return {
        label: 'Synthetic Demo',
        tone: 'warning' as const,
        note: 'Includes synthetic or seeded demo dataset records.',
      };
    }
    if (
      (origins.length > 0 && origins.every((o) => /live/.test(o))) ||
      healthProvenance?.is_synthetic === false
    ) {
      return {
        label: 'Live',
        tone: 'success' as const,
        note: 'Records reported as live database data.',
      };
    }
    return {
      label: 'Origin unverified',
      tone: 'neutral' as const,
      note: 'Dataset provenance was not reported by the backend response.',
    };
  }, [rawRows, healthQuery.data]);

  useEffect(() => {
    if (lang === 'en' || rawRows.length === 0) return;
    const strings = rawRows
      .filter((r) => !r.restricted || canAccessRestricted)
      .flatMap((r) => [r.summary_en, r.category, r.subcategory, r.policy_reasoning ?? '']);
    void translateTexts(strings, lang);
  }, [rawRows, lang, canAccessRestricted, translateTexts]);

  const filteredData = useMemo(() => {
    return rawRows.filter((item) => {
      if (facets.category && facets.category !== item.category) return false;
      if (facets.department && facets.department !== item.department) return false;
      if (facets.priority_band && facets.priority_band !== item.priority_band) return false;
      if (facets.status && facets.status !== item.status) return false;
      if (facets.sentiment && facets.sentiment !== (item.sentiment.label || 'UNKNOWN').toUpperCase()) return false;
      if (facets.decision && facets.decision !== item.decision) return false;
      if (facets.location && facets.location !== (item.taluka || item.locality || item.location)) return false;
      if (facets.sla_risk === 'AT_RISK' && !atRisk(item)) return false;
      if (facets.sla_risk === 'OVERDUE' && !overdue(item, nowMs)) return false;
      if (facets.sla_risk === 'ON_TRACK' && (isDone(item) || atRisk(item) || overdue(item, nowMs))) return false;

      if (activeFilter === 'NEW_UNASSIGNED' && !isUnassigned(item)) return false;
      if (activeFilter === 'IN_PROGRESS' && !isInProgressStatus(item)) return false;
      if (activeFilter === 'AUTO_ROUTED' && !isAutoRouted(item)) return false;
      if (activeFilter === 'AUTO' && !automatic(item)) return false;
      if (activeFilter === 'REVIEW' && !reviewing(item)) return false;
      if (activeFilter === 'RESOLVED' && !isDone(item)) return false;
      if (activeFilter === 'RESTRICTED' && !item.restricted) return false;
      if (activeFilter === 'LOW_CONF') {
        if (
          item.has_policy_decision === false ||
          item.confidence_available === false ||
          item.confidence.final === null ||
          item.confidence.final === undefined
        ) {
          return false;
        }
        if (item.confidence.final >= LOW_CONFIDENCE_THRESHOLD && !item.rule_applied.includes('R-05')) {
          return false;
        }
      }
      if (activeFilter === 'SLA_ALERTS' && !atRisk(item) && !overdue(item, nowMs)) return false;
      if (activeFilter === 'DUPLICATES' && !duplicate(item)) return false;
      if (
        activeFilter === 'DISPUTED' &&
        !item.was_disputed &&
        item.status !== 'DISPUTED' &&
        item.status !== 'REOPENED'
      ) {
        return false;
      }

      const q = debouncedSearch.trim().toLowerCase();
      if (!q) return true;
      const summaryHaystack = item.restricted && !canAccessRestricted ? '' : item.summary_en.toLowerCase();
      const locHaystack = `${item.taluka ?? ''} ${item.locality ?? ''} ${item.location ?? ''}`.toLowerCase();
      const affHaystack = item.restricted && !canAccessRestricted ? '' : `${item.affected_scope ?? ''} ${item.affected_households ?? ''}`.toLowerCase();
      return (
        item.ticket_id.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.subcategory.toLowerCase().includes(q) ||
        item.department.toLowerCase().includes(q) ||
        item.rule_applied.toLowerCase().includes(q) ||
        locHaystack.includes(q) ||
        affHaystack.includes(q) ||
        summaryHaystack.includes(q)
      );
    });
  }, [rawRows, activeFilter, facets, debouncedSearch, canAccessRestricted, nowMs]);

  const activeFacetCount = useMemo(
    () => Object.values(facets).filter(Boolean).length,
    [facets],
  );

  const activeFacetChips = useMemo(() => {
    const list: Array<{ label: string; onClear: () => void }> = [];
    if (activeFilter !== 'ALL') {
      list.push({ label: `Tab: ${humanizeStatus(activeFilter)}`, onClear: () => setActiveFilter('ALL') });
    }
    if (debouncedSearch.trim()) {
      list.push({
        label: `Search: ${debouncedSearch.trim()}`,
        onClear: () => {
          setSearchInput('');
          setDebouncedSearch('');
        },
      });
    }
    for (const [k, v] of Object.entries(facets)) {
      if (v) {
        list.push({
          label: `${humanizeStatus(k.replace('_band', ''))}: ${v}`,
          onClear: () => setFacets((prev) => ({ ...prev, [k]: '' })),
        });
      }
    }
    return list;
  }, [activeFilter, debouncedSearch, facets]);

  const resetAllFilters = () => {
    setActiveFilter('ALL');
    setSearchInput('');
    setDebouncedSearch('');
    setFacets({
      category: '',
      department: '',
      priority_band: '',
      status: '',
      sentiment: '',
      decision: '',
      sla_risk: '',
      location: '',
    });
  };

  const handleExportCsv = () => {
    const headers = [
      'Ticket ID',
      'Submitted (IST)',
      'Status',
      'Category',
      'Subcategory',
      'Department',
      'Location',
      'Affected',
      'Sentiment',
      'Confidence %',
      'Priority Score',
      'Priority Band',
      'Policy Rule',
      'Routing Decision',
      'Duplicate Count',
      'SLA Deadline',
    ];
    const lines = [headers.map(csvSafe).join(',')];
    for (const item of filteredData) {
      const restrictedMasked = item.restricted && !canAccessRestricted;
      const confPct =
        restrictedMasked || item.has_policy_decision === false || item.confidence.final == null
          ? ''
          : `${Math.round(item.confidence.final * 100)}%`;
      lines.push(
        [
          item.ticket_id,
          formatIstTimestamp(item.created_at),
          item.status,
          item.category,
          restrictedMasked ? 'Restricted' : item.subcategory,
          item.department,
          restrictedMasked ? 'Restricted' : item.location,
          restrictedMasked ? 'Restricted' : (item.affected_scope || item.affected_households || ''),
          restrictedMasked ? 'Locked' : item.sentiment.label,
          confPct,
          item.priority_score,
          item.priority_band,
          item.rule_applied,
          item.decision,
          Math.max(1, item.duplicate_count),
          item.sla_deadline ?? '',
        ]
          .map(csvSafe)
          .join(','),
      );
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `voice2fix-grievance-queue-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(`Exported ${filteredData.length} record(s) to CSV.`);
  };

  const handleRowClick = (item: ReviewQueueItem) => {
    if (item.restricted && !canAccessRestricted) {
      toast.error('Restricted ticket locked. Sensitive Cell or Admin role required.');
      return;
    }
    navigate(`/cmd/cases/${encodeURIComponent(item.ticket_id)}`);
  };

  const columns = useMemo(
    () =>
      colHelper.columns([
        colHelper.accessor('ticket_id', {
          id: 'ticket_id',
          header: () => <span>{trColTicket}</span>,
          cell: (info) => {
            const item = info.row.original;
            const locked = item.restricted && !canAccessRestricted;
            return (
              <div className="flex flex-col gap-1 whitespace-nowrap">
                <div className="inline-flex items-center gap-1 text-[12px] font-semibold text-ink tabular-nums">
                  {item.restricted ? (
                    <Lock className="w-3 h-3 shrink-0 text-block" strokeWidth={1.75} aria-label="Restricted" />
                  ) : null}
                  <span>{item.ticket_id}</span>
                  {!locked ? (
                    <ArrowUpRight className="w-3 h-3 text-muted opacity-70" strokeWidth={1.75} aria-hidden="true" />
                  ) : null}
                </div>
                <div className="inline-flex items-center gap-1.5">
                  <StatusChip label={humanizeStatus(item.status)} tone={statusTone(item.status)} className="!h-5 !px-1.5 !text-[10.5px] !gap-1" />
                </div>
                {item.created_at ? (
                  <span className="text-[10px] text-muted tabular-nums">
                    {formatIstShort(item.created_at)}
                  </span>
                ) : null}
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
              return <span className="text-[11px] text-muted opacity-60">Locked</span>;
            }
            return <SentimentChip sentiment={item.sentiment} />;
          },
        }),
        colHelper.accessor((row) => row.confidence.final ?? -1, {
          id: 'confidence',
          header: () => <span>{trColConfidence}</span>,
          cell: (info) => {
            const item = info.row.original;
            const val = item.confidence.final;
            if (
              item.has_policy_decision === false ||
              item.confidence_available === false ||
              val === null ||
              val === undefined ||
              (item.restricted && !canAccessRestricted)
            ) {
              return (
                <span className="text-[12px] text-muted" title="Not assessed">
                  —
                </span>
              );
            }
            const pct = Math.round(Math.min(100, Math.max(0, val <= 1 ? val * 100 : val)));
            const isLow = val < LOW_CONFIDENCE_THRESHOLD;
            return (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setConfidenceModalItem(item);
                }}
                title="View classification & policy confidence breakdown"
                className="flex flex-col items-start gap-1 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded px-0.5 py-0.5 -mx-0.5 whitespace-nowrap"
              >
                <span className={`text-[12px] font-semibold tabular-nums ${isLow ? 'text-ask' : 'text-ink'}`}>
                  {pct}%
                </span>
                <div className="h-1.5 w-12 rounded-full overflow-hidden bg-raised border border-line">
                  <div
                    className={`h-full rounded-full ${isLow ? 'bg-ask' : 'bg-allow'}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <span className="text-[10px] text-muted">
                  {isLow ? 'Low confidence' : 'Policy est.'}
                </span>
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
              <div className="inline-flex flex-col items-start gap-0.5 whitespace-nowrap">
                <PriorityChip
                  score={item.priority_score}
                  band={item.priority_band}
                  factors={item.priority_factors}
                />
                <span className="inline-flex items-center gap-1 text-[10px] text-muted">
                  <ShieldAlert className="w-2.5 h-2.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>{trAiEstimate}</span>
                </span>
              </div>
            );
          },
        }),
        colHelper.accessor('rule_applied', {
          id: 'rule_applied',
          header: () => <span>{trColPolicy}</span>,
          cell: (info) => {
            const item = info.row.original;
            const rt = routingLabel(item);
            const ruleTone = item.restricted
              ? 'bg-block-bg text-block border-block/25'
              : item.rule_applied === 'P-ROUTE' || item.rule_applied === 'P-AUTO'
                ? 'bg-allow-bg text-allow border-allow/25'
                : 'bg-raised text-ink border-line';
            return (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setPolicyModalItem(item);
                }}
                className="flex flex-col gap-1 min-w-[115px] max-w-[155px] text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
                title="View policy & routing decision details"
              >
                <div className="flex items-center gap-1 whitespace-nowrap">
                  <StatusChip label={rt.shortText} tone={rt.tone} className="!h-5 !px-1.5 !text-[10.5px] !gap-1" />
                </div>
                <div className="flex items-center gap-1.5 text-[10px] text-muted">
                  <span className={`font-mono-code font-semibold px-1 py-px rounded border whitespace-nowrap shrink-0 ${ruleTone}`}>
                    {item.rule_applied}
                  </span>
                  <span className="truncate">{item.department}</span>
                </div>
              </button>
            );
          },
        }),
        colHelper.accessor('duplicate_count', {
          id: 'duplicate_count',
          header: () => <span>{trColDup}</span>,
          cell: (info) => {
            const item = info.row.original;
            const count = Math.max(1, item.duplicate_count);
            if (count <= 1) {
              return (
                <span className="text-[11px] text-muted whitespace-nowrap" title="Unique grievance">
                  Unique
                </span>
              );
            }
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
                className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] text-[11px] font-medium tabular-nums whitespace-nowrap cursor-pointer bg-raised text-ink border border-line hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                title={item.incident_id ? `Open incident ${item.incident_id}` : 'View duplicate clusters'}
              >
                <Link2 className="w-3 h-3 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
                <span>{count} related reports</span>
              </button>
            );
          },
        }),
        colHelper.accessor('sla_deadline', {
          id: 'sla_deadline',
          header: () => <span>{trColSla}</span>,
          cell: (info) => {
            const item = info.row.original;
            if (isDone(item)) {
              return <StatusChip label="Completed" tone="success" />;
            }
            if (item.sla_paused) {
              return <StatusChip label="Paused" tone="neutral" />;
            }
            const sla = formatSlaCountdown(item.sla_deadline, nowMs);
            return (
              <div className="flex flex-col gap-1 items-start whitespace-nowrap tabular-nums">
                <StatusChip label={sla.text} tone={sla.tone} className="!h-5 !px-1.5 !text-[10.5px] !gap-1" />
                {item.alert_level || item.risk_band === 'HIGH' || item.risk_band === 'CRITICAL' ? (
                  <span className="inline-flex items-center gap-1 text-[10px] font-medium text-block">
                    <AlertTriangle className="w-2.5 h-2.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    <span>
                      {[item.alert_level, item.risk_band ? `${humanizeStatus(item.risk_band)} risk` : ''].filter(Boolean).join(' · ')}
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
      trAiEstimate,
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
    { key: 'AUTO_ROUTED', label: trAutoRouted },
    { key: 'AUTO', label: trAuto },
    { key: 'REVIEW', label: trReview },
    { key: 'RESTRICTED', label: trFilterRestricted, icon: <Lock className="w-3 h-3" strokeWidth={1.75} /> },
    { key: 'LOW_CONF', label: trFilterLowConf, icon: <SlidersHorizontal className="w-3 h-3" strokeWidth={1.75} /> },
    { key: 'SLA_ALERTS', label: trFilterSla, icon: <AlertTriangle className="w-3 h-3" strokeWidth={1.75} /> },
    { key: 'DUPLICATES', label: trFilterDup, icon: <Link2 className="w-3 h-3" strokeWidth={1.75} /> },
    { key: 'DISPUTED', label: trFilterDisputed, icon: <RotateCcw className="w-3 h-3" strokeWidth={1.75} /> },
  ];

  const kpiCards: Array<{
    key: QueueFilterKey;
    label: string;
    value: number;
    tone?: 'default' | 'warn' | 'risk' | 'ok';
  }> = [
    { key: 'ALL', label: 'Total', value: stats.total },
    { key: 'NEW_UNASSIGNED', label: 'Unassigned', value: stats.unassigned },
    { key: 'IN_PROGRESS', label: 'Active', value: stats.inProgress },
    { key: 'REVIEW', label: 'In review', value: stats.pendingReview, tone: stats.pendingReview > 0 ? 'warn' : 'default' },
    { key: 'SLA_ALERTS', label: 'SLA risk', value: stats.slaAlerts, tone: stats.slaAlerts > 0 ? 'risk' : 'default' },
    { key: 'RESOLVED', label: 'Resolved', value: stats.resolved, tone: stats.resolved > 0 ? 'ok' : 'default' },
  ];

  const rows = table.getRowModel().rows;
  const pageCount = table.getPageCount();
  const pageIndex = table.store.state.pagination?.pageIndex ?? 0;
  const lastUpdatedText = queueQuery.dataUpdatedAt
    ? formatIstShort(new Date(queueQuery.dataUpdatedAt).toISOString())
    : null;

  return (
    <div className="flex flex-col gap-3 min-w-0">
      <PageHeader
        title={trTitle}
        subtitle={trSubtitle}
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            {lastUpdatedText ? (
              <span className="text-[11px] text-muted whitespace-nowrap">
                {lastUpdatedText}
              </span>
            ) : null}
            <span title={provenanceMeta.note}>
              <StatusChip label={provenanceMeta.label} tone={provenanceMeta.tone} />
            </span>
            <div className="inline-flex items-center rounded-[7px] border border-line bg-raised p-0.5" role="group" aria-label="View mode">
              <button
                type="button"
                onClick={() => setViewMode('table')}
                aria-pressed={viewMode === 'table'}
                aria-label="Table view"
                className={`h-6 w-6 inline-flex items-center justify-center rounded-[5px] cursor-pointer transition-colors ${
                  viewMode === 'table' ? 'bg-surface text-ink border border-line' : 'text-muted hover:text-ink'
                }`}
              >
                <List className="w-3.5 h-3.5" strokeWidth={1.75} />
              </button>
              <button
                type="button"
                onClick={() => setViewMode('cards')}
                aria-pressed={viewMode === 'cards'}
                aria-label="Card view"
                className={`h-6 w-6 inline-flex items-center justify-center rounded-[5px] cursor-pointer transition-colors ${
                  viewMode === 'cards' ? 'bg-surface text-ink border border-line' : 'text-muted hover:text-ink'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" strokeWidth={1.75} />
              </button>
            </div>
            {canExport && filteredData.length > 0 ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={handleExportCsv}
                icon={<Download className="w-3.5 h-3.5" strokeWidth={1.75} />}
              >
                Export
              </Button>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'review-queue'] })}
              loading={queueQuery.isFetching}
              icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />}
            >
              {trRefresh}
            </Button>
          </div>
        }
      />

      {queueQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(queueQuery.error, 'Failed to load review queue')}
          onRetry={() => void queueQuery.refetch()}
        />
      ) : null}

      {queueQuery.data?.limited ? (
        <p className="text-[12px] text-ask">The server returned a limited queue. Some records may be missing.</p>
      ) : null}

      {/* Slim Single-Row KPI Strip */}
      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2" aria-label="Grievance statistics">
        {kpiCards.map((card) => {
          const active = activeFilter === card.key;
          const valColor =
            card.tone === 'risk'
              ? 'text-block'
              : card.tone === 'warn'
                ? 'text-ask'
                : card.tone === 'ok'
                  ? 'text-allow'
                  : 'text-ink';
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => setActiveFilter(active && card.key !== 'ALL' ? 'ALL' : card.key)}
              aria-pressed={active}
              className={`h-9 px-2.5 rounded-[8px] border flex items-center justify-between gap-2 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                active
                  ? 'bg-raised border-accent'
                  : 'bg-surface border-line hover:bg-raised'
              }`}
            >
              <span className="text-[11px] text-muted truncate">{card.label}</span>
              <span className={`text-[15px] font-semibold tabular-nums shrink-0 ${valColor}`}>
                {queueQuery.isLoading ? '—' : card.value}
              </span>
            </button>
          );
        })}
      </div>

      {/* Compact Toolbar: Single-Row Tabs + Search + One Small Filters Button */}
      <Card padding="sm" className="!py-2 !px-2.5">
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap xl:flex-nowrap items-center gap-2">
            <div className="w-full sm:w-56 shrink-0">
              <Input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder={trSearch}
                aria-label="Search"
                className="!h-8 text-[12px]"
                leftIcon={<Search className="w-3.5 h-3.5" strokeWidth={1.75} />}
              />
            </div>

            <div
              className="flex items-center gap-1 overflow-x-auto flex-1 min-w-0 py-0.5"
              role="group"
              aria-label="Queue filters"
            >
              {filterChips.map((chip) => {
                const active = activeFilter === chip.key;
                return (
                  <button
                    key={chip.key}
                    type="button"
                    onClick={() => setActiveFilter(chip.key)}
                    aria-pressed={active}
                    className={`h-7 px-2 rounded-[6px] inline-flex items-center gap-1 text-[11px] font-medium whitespace-nowrap shrink-0 border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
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

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => setShowFilters((v) => !v)}
                aria-expanded={showFilters}
                className={`h-8 px-2.5 rounded-[7px] border inline-flex items-center gap-1.5 text-[12px] font-medium whitespace-nowrap cursor-pointer transition-colors ${
                  showFilters || activeFacetCount > 0
                    ? 'bg-raised border-accent text-ink'
                    : 'bg-surface border-line text-muted hover:text-ink hover:bg-raised'
                }`}
              >
                <Filter className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>Filters{activeFacetCount > 0 ? ` (${activeFacetCount})` : ''}</span>
              </button>
              {activeFacetChips.length > 0 ? (
                <button
                  type="button"
                  onClick={resetAllFilters}
                  title="Clear all filters"
                  aria-label="Reset"
                  className="h-8 w-8 rounded-[7px] border border-line bg-surface text-muted hover:text-ink hover:bg-raised inline-flex items-center justify-center cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" strokeWidth={1.75} />
                </button>
              ) : null}
            </div>
          </div>

          {showFilters ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-1.5 pt-2 border-t border-line">
              {(['category', 'department', 'priority_band'] as const).map((key, i) => (
                <select
                  key={key}
                  className="workspace-select !h-8 !text-[11px] !px-2"
                  aria-label={['Category', 'Department', 'Priority'][i]}
                  value={facets[key]}
                  onChange={(e) => setFacets({ ...facets, [key]: e.target.value })}
                >
                  <option value="">{['All categories', 'All departments', 'All priorities'][i]}</option>
                  {[...new Set(rawRows.map((row) => row[key]))].sort().map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              ))}
              <select
                className="workspace-select !h-8 !text-[11px] !px-2"
                aria-label="Status"
                value={facets.status}
                onChange={(e) => setFacets({ ...facets, status: e.target.value })}
              >
                <option value="">All statuses</option>
                {[...new Set(rawRows.map((r) => r.status))].sort().map((v) => (
                  <option key={v} value={v}>{humanizeStatus(v)}</option>
                ))}
              </select>
              <select
                className="workspace-select !h-8 !text-[11px] !px-2"
                aria-label="Sentiment"
                value={facets.sentiment}
                onChange={(e) => setFacets({ ...facets, sentiment: e.target.value })}
              >
                <option value="">All sentiments</option>
                {['POSITIVE', 'NEUTRAL', 'NEGATIVE', 'STRONGLY_NEGATIVE', 'MIXED', 'UNKNOWN'].map((v) => (
                  <option key={v} value={v}>{humanizeStatus(v)}</option>
                ))}
              </select>
              <select
                className="workspace-select !h-8 !text-[11px] !px-2"
                aria-label="Routing decision"
                value={facets.decision}
                onChange={(e) => setFacets({ ...facets, decision: e.target.value })}
              >
                <option value="">All decisions</option>
                {[...new Set(rawRows.map((r) => r.decision))].sort().map((v) => (
                  <option key={v} value={v}>{humanizeStatus(v)}</option>
                ))}
              </select>
              <select
                className="workspace-select !h-8 !text-[11px] !px-2"
                aria-label="SLA risk"
                value={facets.sla_risk}
                onChange={(e) => setFacets({ ...facets, sla_risk: e.target.value })}
              >
                <option value="">All SLA</option>
                <option value="ON_TRACK">On track</option>
                <option value="AT_RISK">At risk</option>
                <option value="OVERDUE">Overdue</option>
              </select>
              <select
                className="workspace-select !h-8 !text-[11px] !px-2"
                aria-label="Location"
                value={facets.location}
                onChange={(e) => setFacets({ ...facets, location: e.target.value })}
              >
                <option value="">All locations</option>
                {[...new Set(rawRows.map((r) => r.taluka || r.locality || r.location).filter(Boolean))].sort().map((v) => (
                  <option key={v} value={v}>{v}</option>
                ))}
              </select>
            </div>
          ) : null}

          {activeFacetChips.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1 text-[10px] pt-1 border-t border-line/60">
              {activeFacetChips.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  onClick={chip.onClear}
                  className="inline-flex items-center gap-1 h-5 px-1.5 rounded-full bg-raised border border-line text-ink hover:border-accent cursor-pointer"
                >
                  <span>{chip.label}</span>
                  <X className="w-2.5 h-2.5 text-muted" />
                </button>
              ))}
              <button
                type="button"
                onClick={resetAllFilters}
                className="text-muted hover:text-ink underline ml-1 cursor-pointer"
              >
                Clear all
              </button>
            </div>
          ) : null}
        </div>
      </Card>

      {activeFilter === 'RESTRICTED' && !canAccessRestricted ? (
        <div className="rounded-[10px] p-2.5 flex items-center gap-2 text-[12px] bg-ask-bg border border-ask/35 text-ask">
          <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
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
      ) : viewMode === 'cards' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5">
          {rows.map((row) => {
            const item = row.original;
            const locked = item.restricted && !canAccessRestricted;
            const rt = routingLabel(item);
            const sla = isDone(item)
              ? { text: 'Completed', tone: 'success' as const }
              : item.sla_paused
                ? { text: 'Paused', tone: 'neutral' as const }
                : formatSlaCountdown(item.sla_deadline, nowMs);
            const val = item.confidence.final;
            const pct =
              !locked && item.has_policy_decision !== false && val != null
                ? Math.round(Math.min(100, Math.max(0, val <= 1 ? val * 100 : val)))
                : null;
            return (
              <div
                key={row.id}
                onClick={() => handleRowClick(item)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleRowClick(item);
                  }
                }}
                className={`rounded-[10px] p-3 border border-line bg-surface hover:bg-raised transition-colors flex flex-col gap-2.5 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent border-l-2 ${
                  item.restricted || item.priority_band === 'CRITICAL'
                    ? 'border-l-block'
                    : item.priority_band === 'HIGH'
                      ? 'border-l-ask'
                      : 'border-l-transparent'
                } ${locked ? 'opacity-75' : ''}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-[12px] font-semibold text-ink tabular-nums flex items-center gap-1">
                      {item.restricted ? <Lock className="w-3 h-3 text-block" /> : null}
                      {item.ticket_id}
                    </div>
                    <div className="text-[10px] text-muted mt-0.5 tabular-nums">
                      {humanizeStatus(item.status)}
                      {item.created_at ? ` · ${formatIstShort(item.created_at)}` : ''}
                    </div>
                  </div>
                  <PriorityChip
                    score={item.priority_score}
                    band={item.priority_band}
                    factors={item.priority_factors}
                  />
                </div>
                <SummaryCell item={item} canAccessRestricted={canAccessRestricted} />
                <div className="flex flex-wrap items-center justify-between gap-1.5 pt-2 border-t border-line tabular-nums">
                  <StatusChip label={rt.shortText} tone={rt.tone} />
                  <StatusChip label={sla.text} tone={sla.tone} />
                </div>
                <div className="flex items-center justify-between gap-2 text-[10px] text-muted">
                  <span>{locked ? 'Locked' : (item.sentiment.label === 'UNKNOWN' ? 'Sentiment: Unknown' : `Sentiment: ${humanizeStatus(item.sentiment.label)}`)}</span>
                  <span className="tabular-nums">{pct != null ? `${pct}% conf.` : '—'}</span>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <Card padding="none" className="overflow-hidden min-w-0">
          <div className="overflow-x-auto">
            <table className="review-table w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-raised">
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr
                    key={headerGroup.id}
                    className="h-8 bg-raised border-b border-line"
                  >
                    {headerGroup.headers.map((header) => {
                      const canSort = header.column.getCanSort();
                      return (
                        <th
                          key={header.id}
                          className="px-2 text-[10px] font-semibold uppercase tracking-wide whitespace-nowrap select-none text-muted"
                        >
                          {canSort ? (
                            <button
                              type="button"
                              onClick={header.column.getToggleSortingHandler()}
                              className="inline-flex items-center gap-1 cursor-pointer hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
                            >
                              <table.FlexRender header={header} />
                              <ArrowDownUp className="w-2.5 h-2.5 opacity-60" strokeWidth={1.75} aria-hidden="true" />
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
                  const leftAccent =
                    item.restricted || item.priority_band === 'CRITICAL' || item.alert_level === 'CRITICAL'
                      ? 'border-l-2 border-l-block'
                      : item.priority_band === 'HIGH' || item.risk_band === 'HIGH' || item.was_disputed
                        ? 'border-l-2 border-l-ask'
                        : 'border-l-2 border-l-transparent';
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
                      className={`${leftAccent} transition-colors duration-120 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        locked
                          ? 'opacity-75 cursor-not-allowed bg-surface'
                          : 'bg-surface hover:bg-raised cursor-pointer'
                      }`}
                    >
                      {row.getAllCells().map((cell) => (
                        <td
                          key={cell.id}
                          data-label={
                            (
                              {
                                confidence: trColConfidence,
                                priority_score: trColPriority,
                                sentiment: trColSentiment,
                                duplicate_count: trColDup,
                                sla_deadline: trColSla,
                                rule_applied: trColPolicy,
                              } as Record<string, string>
                            )[cell.column.id]
                          }
                          className="px-2 py-2.5 align-top"
                        >
                          <table.FlexRender cell={cell} />
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination Footer */}
          <div className="px-3 py-2 border-t border-line flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
            <span className="tabular-nums">
              {trShowing} {rows.length} of {filteredData.length}
              {filteredData.length !== rawRows.length ? ` (${rawRows.length} total)` : ''}
            </span>
            <div className="flex items-center gap-1.5">
              <Button
                variant="secondary"
                size="sm"
                disabled={!table.getCanPreviousPage()}
                onClick={() => table.previousPage()}
                icon={<ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.75} />}
              >
                {trPrev}
              </Button>
              <span className="font-mono-code tabular-nums px-1.5">
                {pageIndex + 1} / {Math.max(1, pageCount)}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={!table.getCanNextPage()}
                onClick={() => table.nextPage()}
              >
                <span>{trNext}</span>
                <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.75} />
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
                Final: {formatPercent(confidenceModalItem.confidence.final)} ({formatConfidence(confidenceModalItem.confidence.final)})
              </span>
            </div>

            <div className="flex flex-col gap-3">
              {(
                [
                  { label: 'Intake classification confidence', val: confidenceModalItem.confidence.intake },
                  { label: 'Category Master semantic match', val: confidenceModalItem.confidence.category_match },
                  { label: 'RAG precedent consistency', val: confidenceModalItem.confidence.rag },
                  { label: 'Final composite policy confidence', val: confidenceModalItem.confidence.final },
                ] as Array<{ label: string; val?: number | null }>
              ).map((metric) => {
                if (metric.val === undefined || metric.val === null) return null;
                const pct = Math.min(100, Math.max(0, metric.val <= 1 ? metric.val * 100 : metric.val));
                return (
                  <div key={metric.label} className="flex flex-col gap-1">
                    <div className="flex items-center justify-between text-[13px]">
                      <span className="text-ink">{metric.label}</span>
                      <span className="font-mono-code font-semibold tabular-nums text-ink">
                        {Math.round(pct)}%
                      </span>
                    </div>
                    <div className="h-2 rounded-full overflow-hidden bg-raised border border-line">
                      <div
                        className={`h-full rounded-full ${pct < LOW_CONFIDENCE_THRESHOLD * 100 ? 'bg-ask' : 'bg-allow'}`}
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

      {/* Policy & Routing Details Modal */}
      <Modal
        open={Boolean(policyModalItem)}
        onClose={() => setPolicyModalItem(null)}
        title="Policy & Routing Decision"
        subtitle={policyModalItem ? `${policyModalItem.ticket_id} · ${policyModalItem.rule_applied}` : undefined}
      >
        {policyModalItem ? (
          <div className="flex flex-col gap-3 text-[13px]">
            <div className="grid grid-cols-2 gap-3 rounded-[10px] p-3 bg-raised border border-line">
              <div>
                <div className="text-[11px] text-muted">Routing decision</div>
                <div className="font-medium text-ink mt-0.5">{routingLabel(policyModalItem).text}</div>
              </div>
              <div>
                <div className="text-[11px] text-muted">Current assignment</div>
                <div className="font-medium text-ink mt-0.5">
                  {isInProgressStatus(policyModalItem) || isDone(policyModalItem)
                    ? `${policyModalItem.department} (${humanizeStatus(policyModalItem.status)})`
                    : `Candidate: ${policyModalItem.department}`}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-muted">Policy rule ID</div>
                <div className="font-mono-code font-medium text-ink mt-0.5">{policyModalItem.rule_applied}</div>
              </div>
              <div>
                <div className="text-[11px] text-muted">Sensitivity</div>
                <div className="font-medium text-ink mt-0.5">
                  {policyModalItem.sensitive || policyModalItem.restricted ? 'Sensitive / restricted' : 'Standard'}
                </div>
              </div>
            </div>
            {policyModalItem.policy_reasoning && (!policyModalItem.restricted || canAccessRestricted) ? (
              <div className="rounded-[10px] p-3 bg-raised border border-line text-muted leading-5">
                {policyModalItem.policy_reasoning}
              </div>
            ) : null}
            <div className="text-[11px] text-muted">
              Submitted: {formatIstTimestamp(policyModalItem.created_at)} · Updated: {formatIstTimestamp(policyModalItem.updated_at || policyModalItem.created_at)}
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
};
