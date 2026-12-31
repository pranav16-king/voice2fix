import React, { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  GitCompareArrows,
  Info,
  RefreshCw,
  Search,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  compareBurstVsRecurring,
  fetchRecurringHotspots,
  reviewHotspotInspection,
  type RecurringHotspot,
} from '../../api/hotspots';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { EmptyState, ErrorBanner } from './CommandPrimitives';
import {
  Button,
  Card,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
} from '../ui/Primitives';

const PATTERN_META: Record<
  string,
  { label: string; tone: 'neutral' | 'warning' | 'danger' | 'success' }
> = {
  CROSS_CATEGORY_SIGNAL: { label: 'Cross-category root cause', tone: 'danger' },
  CHRONIC_POST_REPAIR: { label: 'Post-repair return', tone: 'danger' },
  RECURRING_MULTI_INCIDENT: { label: 'Recurring incidents', tone: 'warning' },
  WATCH_SEPARATED_EPISODES: { label: 'Separated episodes', tone: 'neutral' },
  SINGLE_INCIDENT_BURST: { label: 'Single-incident burst', tone: 'success' },
};

const INSPECTION_TONE: Record<string, 'neutral' | 'success' | 'warning' | 'danger'> = {
  PENDING_REVIEW: 'warning',
  APPROVED: 'success',
  DISMISSED: 'neutral',
  REJECTED: 'danger',
  COMPLETED: 'success',
};

const LOOKBACK_OPTIONS = [90, 180, 365, 730] as const;
const PAGE_SIZE = 10;

type Decision = 'APPROVE' | 'REJECT' | 'DISMISS' | 'COMPLETE';

const DECISIONS: Record<Decision, { title: string; confirm: string; note: string }> = {
  APPROVE: {
    title: 'Approve preventive inspection',
    confirm: 'Confirm Approval',
    note: 'Officer review note (optional)',
  },
  REJECT: {
    title: 'Reject the hypothesis',
    confirm: 'Confirm Rejection',
    note: 'Why the finding is wrong (required)',
  },
  DISMISS: {
    title: 'Dismiss preventive inspection',
    confirm: 'Confirm Dismissal',
    note: 'Reason for dismissal (required)',
  },
  COMPLETE: {
    title: 'Record the inspection',
    confirm: 'Save Findings',
    note: 'What the inspection found (required)',
  },
};

export const RecurringHotspotsPanel: React.FC = () => {
  const queryClient = useQueryClient();
  const userRole = useAuthStore((s) => s.user?.role);
  const canOpenCmdCase = ['admin', 'officer', 'sensitive_cell', 'supervisor'].includes(userRole ?? '');
  const [searchParams, setSearchParams] = useSearchParams();
  const urlLookback = Number(searchParams.get('lookback'));
  const lookbackDays = LOOKBACK_OPTIONS.includes(urlLookback as (typeof LOOKBACK_OPTIONS)[number])
    ? urlLookback
    : 365;
  const setLookbackDays = (next: number) =>
    setSearchParams((prev) => {
      prev.set('lookback', String(next));
      return prev;
    });

  const [patternFilter, setPatternFilter] = useState<string>('ALL');
  const [query, setQuery] = useState<string>('');
  const [pageIndex, setPageIndex] = useState<number>(0);
  const [expandedId, setExpandedId] = useState<string>('');
  const [reviewTarget, setReviewTarget] = useState<{
    hotspot: RecurringHotspot;
    decision: Decision;
  } | null>(null);
  const [reviewNote, setReviewNote] = useState<string>('');

  const hotspotsQuery = useQuery({
    queryKey: ['cmd', 'hotspots', 'recurring', lookbackDays],
    queryFn: () => fetchRecurringHotspots({ lookback_days: lookbackDays }),
    staleTime: 60_000,
    retry: 1,
  });

  // Fallback to POST /hotspots/compare only when talking to an older backend without embedded comparison.
  const hasEmbeddedComparison = Boolean(hotspotsQuery.data && 'comparison' in hotspotsQuery.data);
  const compareQuery = useQuery({
    queryKey: ['cmd', 'hotspots', 'compare', lookbackDays],
    queryFn: () => compareBurstVsRecurring({ lookback_days: lookbackDays }),
    enabled: Boolean(hotspotsQuery.data) && !hasEmbeddedComparison,
    staleTime: 60_000,
    retry: 1,
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      hotspotId,
      decision,
      note,
    }: {
      hotspotId: string;
      decision: Decision;
      note: string;
    }) => reviewHotspotInspection(hotspotId, { decision, note, lookback_days: lookbackDays }),
    onSuccess: (insp) => {
      toast.success(`Inspection ${insp.inspection_id} marked ${insp.status.replace('_', ' ')}.`);
      setReviewTarget(null);
      setReviewNote('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'hotspots'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to update preventive inspection')),
  });

  const allHotspots = hotspotsQuery.data?.hotspots ?? [];
  const filteredHotspots = useMemo(() => {
    const term = query.trim().toLowerCase();
    return allHotspots.filter((h) => {
      if (patternFilter === 'CROSS_CATEGORY' && !h.is_cross_category) return false;
      if (patternFilter === 'POST_REPAIR' && h.post_repair_returns === 0) return false;
      if (patternFilter === 'APPROVED' && h.existing_inspection?.status !== 'APPROVED') return false;
      if (patternFilter === 'COMPLETED' && h.existing_inspection?.status !== 'COMPLETED') return false;
      if (term) {
        const hay = [
          h.locality,
          h.taluka,
          h.hotspot_id,
          h.root_cause_title,
          ...h.cited_cases.map((c) => c.primary_case_id),
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(term)) return false;
      }
      return true;
    });
  }, [allHotspots, patternFilter, query]);

  const filteredBursts = useMemo(() => {
    const bursts = hotspotsQuery.data?.single_incident_bursts ?? [];
    const term = query.trim().toLowerCase();
    if (!term) return bursts;
    return bursts.filter((b) =>
      [b.locality, b.taluka, b.hotspot_id, ...b.cited_cases.map((c) => c.primary_case_id)]
        .join(' ')
        .toLowerCase()
        .includes(term),
    );
  }, [hotspotsQuery.data?.single_incident_bursts, query]);

  useEffect(() => {
    setPageIndex(0);
  }, [lookbackDays, patternFilter, query]);

  const pageCount = Math.max(1, Math.ceil(filteredHotspots.length / PAGE_SIZE));
  const safePageIndex = Math.min(pageIndex, pageCount - 1);
  const visibleHotspots = useMemo(
    () => filteredHotspots.slice(safePageIndex * PAGE_SIZE, safePageIndex * PAGE_SIZE + PAGE_SIZE),
    [filteredHotspots, safePageIndex],
  );

  const summary = hotspotsQuery.data?.summary;
  const compare = hotspotsQuery.data?.comparison ?? compareQuery.data;

  return (
    <div className="flex flex-col gap-5">
      {/* Honest provenance note */}
      <div className="rounded-[10px] border border-ask/30 bg-ask-bg px-4 py-3 text-[12.5px] text-ink flex items-start gap-2.5">
        <Info className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
        <div>
          <strong className="font-semibold">
            <Tr text="Unverified hypotheses · Officer review required" />
          </strong>
          {' — '}
          <Tr text="Derived from recorded database grievances and historical archive cases. Separate incidents over time are distinguished from duplicate report bursts; no work order is dispatched automatically." />
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        {[
          { label: 'Recurring hotspots', value: summary?.recurring_hotspots ?? '—' },
          { label: 'Post-repair returns', value: summary?.post_repair_hotspots ?? '—' },
          { label: 'Cross-category signals', value: summary?.cross_category_signals ?? '—' },
          { label: 'Bursts excluded', value: summary?.single_incident_bursts_excluded ?? '—' },
          { label: 'Approved inspections', value: summary?.approved_inspections ?? '—' },
          { label: 'Completed inspections', value: summary?.completed_inspections ?? '—' },
        ].map((kpi) => (
          <Card key={kpi.label} padding="sm">
            <div className="text-[11.5px] text-muted font-medium">
              <Tr text={kpi.label} />
            </div>
            <div className="text-[22px] font-bold text-ink mt-1">{kpi.value}</div>
          </Card>
        ))}
      </div>

      {/* Controls */}
      <Card padding="sm">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-center">
          <Select
            aria-label="Lookback window"
            value={String(lookbackDays)}
            onChange={(e) => setLookbackDays(Number(e.target.value))}
          >
            <option value="90">Last 90 days</option>
            <option value="180">Last 180 days</option>
            <option value="365">Last 365 days</option>
            <option value="730">Last 730 days</option>
          </Select>

          <Select
            aria-label="Pattern filter"
            value={patternFilter}
            onChange={(e) => setPatternFilter(e.target.value)}
          >
            <option value="ALL">All recurring patterns</option>
            <option value="CROSS_CATEGORY">Cross-category root causes</option>
            <option value="POST_REPAIR">Returned after earlier repair</option>
            <option value="APPROVED">Approved inspections</option>
            <option value="COMPLETED">Completed inspections</option>
          </Select>

          <div className="relative">
            <Search
              className="w-4 h-4 text-muted absolute left-3 top-1/2 -translate-y-1/2"
              aria-hidden="true"
            />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search locality or case ID…"
              className="w-full h-10 pl-9 pr-3 rounded-[8px] border border-line bg-raised text-ink text-[13px] outline-none focus:border-accent"
            />
          </div>

          <Button
            variant="secondary"
            size="sm"
            loading={hotspotsQuery.isFetching || compareQuery.isFetching}
            icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'hotspots'] })}
          >
            <Tr text="Refresh analysis" />
          </Button>
        </div>
      </Card>

      {hotspotsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(hotspotsQuery.error, 'Unable to load recurring hotspots')}
          onRetry={() => void hotspotsQuery.refetch()}
        />
      ) : null}

      {/* Side-by-Side Comparison: Single-Incident Burst vs Recurring Problem */}
      <Card padding="md">
        <div className="flex items-center gap-2 mb-3">
          <GitCompareArrows className="w-4 h-4 text-accent" strokeWidth={1.75} aria-hidden="true" />
          <h3 className="text-[15px] font-semibold text-ink">
            <Tr text="Single-incident burst vs recurring problem" />
          </h3>
        </div>
        {hotspotsQuery.isLoading || (!hasEmbeddedComparison && compareQuery.isLoading) ? (
          <SkeletonCard lines={3} />
        ) : compareQuery.error && !hasEmbeddedComparison ? (
          <ErrorBanner
            message={getApiErrorMessage(
              compareQuery.error,
              'Unable to load burst vs recurring comparison',
            )}
            onRetry={() => void compareQuery.refetch()}
          />
        ) : compare?.single_incident_burst && compare?.recurring_hotspot ? (
          <div className="flex flex-col gap-3">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="rounded-[10px] border border-allow/30 bg-allow-bg/40 p-3.5">
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-[13px] font-semibold text-ink">
                    {compare.single_incident_burst.locality}
                  </span>
                  <StatusChip label="NOT recurring" tone="success" />
                </div>
                <p className="text-[12px] text-muted mb-2">
                  {compare.single_incident_burst.explanation}
                </p>
                <div className="text-[12px] text-ink flex flex-wrap gap-3">
                  <span>
                    <strong>{compare.single_incident_burst.total_reports}</strong> reports
                  </span>
                  <span>
                    <strong>{compare.single_incident_burst.independent_incidents}</strong> incident
                  </span>
                  <span>
                    <strong>{compare.single_incident_burst.span_days}d</strong> span
                  </span>
                </div>
              </div>

              <div className="rounded-[10px] border border-block/30 bg-block-bg/40 p-3.5">
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-[13px] font-semibold text-ink">
                    {compare.recurring_hotspot.locality}
                  </span>
                  <StatusChip label="Recurring problem" tone="danger" />
                </div>
                <p className="text-[12px] text-muted mb-2">
                  {compare.recurring_hotspot.explanation}
                </p>
                <div className="text-[12px] text-ink flex flex-wrap gap-3">
                  <span>
                    <strong>{compare.recurring_hotspot.total_reports}</strong> reports
                  </span>
                  <span>
                    <strong>{compare.recurring_hotspot.independent_incidents}</strong> episodes
                  </span>
                  <span>
                    <strong>{compare.recurring_hotspot.post_repair_returns}</strong> post-repair
                  </span>
                  <span>
                    <strong>{compare.recurring_hotspot.span_days}d</strong> span
                  </span>
                </div>
              </div>
            </div>
            {compare.why_only_recurring_counts.length > 0 ? (
              <ul className="text-[12px] text-muted list-disc pl-5 space-y-1">
                {compare.why_only_recurring_counts.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : (
          <p className="text-[12.5px] text-muted">
            <Tr text="No live single-incident burst with 2+ grouped reports is currently present alongside a recurring hotspot in this window. Separate multi-incident hotspots are listed below." />
          </p>
        )}
      </Card>

      {/* Recurring Hotspots List */}
      {!hotspotsQuery.isLoading && allHotspots.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
          <span>
            Showing <strong className="text-ink">{filteredHotspots.length}</strong> of{' '}
            <strong className="text-ink">{allHotspots.length}</strong> recurring hotspots
            {hotspotsQuery.data?.reference_end_date
              ? ` · through ${hotspotsQuery.data.reference_end_date}`
              : ''}
          </span>
          {pageCount > 1 ? (
            <div className="inline-flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={safePageIndex === 0}
                icon={<ChevronLeft className="w-3.5 h-3.5" />}
                onClick={() => setPageIndex((p) => Math.max(0, p - 1))}
              >
                Prev
              </Button>
              <span className="tabular-nums">
                Page {safePageIndex + 1} / {pageCount}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={safePageIndex >= pageCount - 1}
                icon={<ChevronRight className="w-3.5 h-3.5" />}
                onClick={() => setPageIndex((p) => Math.min(pageCount - 1, p + 1))}
              >
                Next
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}

      {hotspotsQuery.isLoading ? (
        <SkeletonCard lines={5} />
      ) : visibleHotspots.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="w-5 h-5" strokeWidth={1.75} />}
          title="No recurring hotspots found"
          description="No locality met the multi-incident recurrence criteria for the selected filters and lookback window."
        />
      ) : (
        <div className="flex flex-col gap-3">
          {visibleHotspots.map((h) => {
            const meta = PATTERN_META[h.pattern_type] ?? {
              label: h.pattern_type,
              tone: 'warning' as const,
            };
            const isOpen = expandedId === h.hotspot_id;
            const insp = h.existing_inspection;
            const status = insp?.status ?? null;
            const isCompleted = status === 'COMPLETED';
            const isApproved = status === 'APPROVED';
            const isClosedDecision = status === 'REJECTED' || status === 'DISMISSED';

            return (
              <Card key={h.hotspot_id} padding="md">
                <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1.5">
                      <h4 className="text-[15px] font-semibold text-ink">
                        {h.locality}
                        {h.taluka ? ` · ${h.taluka}` : ''}
                      </h4>
                      <StatusChip label={meta.label} tone={meta.tone} />
                      <StatusChip label={`Confidence: ${h.confidence_level}`} tone="neutral" />
                      {insp ? (
                        <StatusChip
                          label={`Inspection: ${insp.status.replace('_', ' ')}`}
                          tone={INSPECTION_TONE[insp.status] ?? 'neutral'}
                        />
                      ) : null}
                    </div>
                    <p className="text-[13px] font-medium text-ink">
                      {h.root_cause_title}{' '}
                      <span className="text-muted font-normal">(unverified hypothesis)</span>
                    </p>
                    <p className="text-[12.5px] text-muted mt-1">{h.root_cause_hypothesis}</p>
                    <div className="flex flex-wrap gap-4 mt-2.5 text-[12px] text-muted">
                      <span>
                        <strong className="text-ink">{h.independent_incidents}</strong> separate
                        episodes
                      </span>
                      <span>
                        <strong className="text-ink">{h.total_reports}</strong> total reports
                      </span>
                      <span>
                        <strong className="text-ink">{h.post_repair_returns}</strong> post-repair
                        return(s)
                      </span>
                      <span>
                        <strong className="text-ink">{h.span_days}d</strong> time span
                      </span>
                      <span>
                        Source: <strong className="text-ink">{h.data_provenance}</strong>
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setExpandedId(isOpen ? '' : h.hotspot_id)}
                    >
                      {isOpen ? 'Hide evidence' : 'Inspect evidence'}
                    </Button>
                    {!isCompleted && !isApproved && !isClosedDecision ? (
                      <Button
                        size="sm"
                        icon={<ClipboardCheck className="w-4 h-4" strokeWidth={1.75} />}
                        onClick={() => {
                          setReviewTarget({ hotspot: h, decision: 'APPROVE' });
                          setReviewNote(insp?.review_note ?? '');
                        }}
                      >
                        <Tr text="Approve inspection" />
                      </Button>
                    ) : null}
                    {isApproved ? (
                      <Button
                        size="sm"
                        icon={<ClipboardCheck className="w-4 h-4" strokeWidth={1.75} />}
                        onClick={() => {
                          setReviewTarget({ hotspot: h, decision: 'COMPLETE' });
                          setReviewNote('');
                        }}
                      >
                        <Tr text="Record inspection" />
                      </Button>
                    ) : null}
                    {isClosedDecision ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setReviewTarget({ hotspot: h, decision: 'APPROVE' });
                          setReviewNote('');
                        }}
                      >
                        <Tr text="Reopen for approval" />
                      </Button>
                    ) : null}
                    {!isCompleted && !isClosedDecision ? (
                      <>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setReviewTarget({ hotspot: h, decision: 'REJECT' });
                            setReviewNote('');
                          }}
                        >
                          <Tr text="Reject" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          icon={<XCircle className="w-4 h-4" strokeWidth={1.75} />}
                          onClick={() => {
                            setReviewTarget({ hotspot: h, decision: 'DISMISS' });
                            setReviewNote('');
                          }}
                        >
                          <Tr text="Dismiss" />
                        </Button>
                      </>
                    ) : null}
                  </div>
                </div>

                {isOpen ? (
                  <div className="mt-4 pt-4 border-t border-line flex flex-col gap-4">
                    {/* Recorded inspection outcome & audit trail */}
                    {insp ? (
                      <div className="rounded-[8px] border border-line bg-raised/50 p-3 text-[12px]">
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                          <span className="font-semibold text-ink">
                            Inspection {insp.inspection_id} · {insp.status.replace('_', ' ')}
                          </span>
                          {insp.reviewed_at ? (
                            <span className="text-muted">
                              Updated {formatIstShort(insp.reviewed_at)}
                              {insp.reviewed_by ? ` by ${insp.reviewed_by}` : ''}
                            </span>
                          ) : null}
                        </div>
                        {insp.review_note ? (
                          <p className="text-ink mt-1">Note / findings: {insp.review_note}</p>
                        ) : null}
                        {insp.history && insp.history.length > 0 ? (
                          <ul className="mt-2 space-y-1 text-muted list-disc pl-4">
                            {insp.history.map((entry, idx) => (
                              <li key={`${insp.inspection_id}-h-${idx}`}>
                                <strong className="text-ink">
                                  {entry.status.replace('_', ' ')}
                                </strong>
                                {entry.by ? ` · ${entry.by}` : ''}
                                {entry.at ? ` · ${formatIstShort(entry.at)}` : ''}
                                {entry.note ? ` — ${entry.note}` : ''}
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </div>
                    ) : null}

                    {/* Cited cases table */}
                    <div>
                      <h5 className="text-[12.5px] font-semibold text-ink mb-2">
                        <Tr text="Cited case timeline" /> ({h.cited_cases.length})
                      </h5>
                      <div className="overflow-x-auto">
                        <table className="w-full text-[12px] border-collapse">
                          <thead>
                            <tr className="border-b border-line text-left text-muted">
                              <th className="py-1.5 pr-3 font-medium">Case ID</th>
                              <th className="py-1.5 pr-3 font-medium">Category</th>
                              <th className="py-1.5 pr-3 font-medium">Location</th>
                              <th className="py-1.5 pr-3 font-medium">Reported</th>
                              <th className="py-1.5 pr-3 font-medium">Resolved</th>
                              <th className="py-1.5 pr-3 font-medium">Gap</th>
                              <th className="py-1.5 pr-3 font-medium">Reports</th>
                              <th className="py-1.5 font-medium">Origin</th>
                            </tr>
                          </thead>
                          <tbody>
                            {h.cited_cases.map((ep) => (
                              <tr
                                key={`${h.hotspot_id}-${ep.primary_case_id}`}
                                className="border-b border-line/60 text-ink"
                              >
                                <td className="py-1.5 pr-3 font-mono whitespace-nowrap">
                                  {ep.source === 'LIVE_DATABASE' && canOpenCmdCase ? (
                                    <Link
                                      to={`/cmd/cases/${encodeURIComponent(ep.primary_case_id)}`}
                                      className="text-accent hover:underline"
                                    >
                                      {ep.primary_case_id}
                                    </Link>
                                  ) : (
                                    ep.primary_case_id
                                  )}
                                </td>
                                <td className="py-1.5 pr-3">
                                  {ep.category} · {ep.subcategory}
                                </td>
                                <td className="py-1.5 pr-3 whitespace-nowrap">{ep.locality}</td>
                                <td className="py-1.5 pr-3 whitespace-nowrap">
                                  {ep.submitted_date}
                                </td>
                                <td className="py-1.5 pr-3 whitespace-nowrap">
                                  {ep.resolved_date ?? 'Unresolved'}
                                </td>
                                <td className="py-1.5 pr-3 whitespace-nowrap">
                                  {ep.gap_days_from_previous !== null
                                    ? `${ep.gap_days_from_previous}d${ep.post_repair_return ? ' (post-repair)' : ''}`
                                    : 'First'}
                                </td>
                                <td className="py-1.5 pr-3">{ep.report_count}</td>
                                <td className="py-1.5 whitespace-nowrap text-muted">{ep.source}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    {/* Uncertainty & proposed inspection side-by-side */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="rounded-[8px] border border-line bg-surface p-3">
                        <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink mb-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 text-ask" aria-hidden="true" />
                          <Tr text="Uncertainty & limitations" />
                        </div>
                        <ul className="text-[12px] text-muted list-disc pl-4 space-y-1">
                          {h.uncertainty_factors.map((u, idx) => (
                            <li key={idx}>{u}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="rounded-[8px] border border-line bg-surface p-3">
                        <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink mb-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-accent" aria-hidden="true" />
                          {h.proposed_inspection.title}
                        </div>
                        <p className="text-[11.5px] text-muted mb-1.5">
                          Departments:{' '}
                          {h.proposed_inspection.departments.join(', ') || 'Pending assignment'}
                        </p>
                        <ul className="text-[12px] text-ink list-disc pl-4 space-y-1">
                          {h.proposed_inspection.checklist.map((step, idx) => (
                            <li key={idx}>{step}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      )}

      {/* Excluded single-incident bursts */}
      {filteredBursts.length > 0 ? (
        <Card padding="sm">
          <h4 className="text-[13.5px] font-semibold text-ink mb-2">
            <Tr text="Single-incident bursts (excluded from recurrence)" /> ({filteredBursts.length})
          </h4>
          <div className="flex flex-col gap-2">
            {filteredBursts.map((b) => (
              <div
                key={b.hotspot_id}
                className="rounded-[8px] border border-line px-3 py-2 text-[12px] flex flex-wrap items-center justify-between gap-2"
              >
                <div>
                  <span className="font-semibold text-ink">{b.locality}</span>{' '}
                  <span className="text-muted">— {b.explanation}</span>
                </div>
                <StatusChip label={`${b.total_reports} reports = 1 incident`} tone="success" />
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      {/* Review modal */}
      <Modal
        open={Boolean(reviewTarget)}
        onClose={() => setReviewTarget(null)}
        title={DECISIONS[reviewTarget?.decision ?? 'APPROVE'].title}
        subtitle={
          reviewTarget
            ? `${reviewTarget.hotspot.locality} · ${reviewTarget.hotspot.proposed_inspection.title}`
            : undefined
        }
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!reviewTarget) return;
            reviewMutation.mutate({
              hotspotId: reviewTarget.hotspot.hotspot_id,
              decision: reviewTarget.decision,
              note: reviewNote.trim(),
            });
          }}
        >
          <Textarea
            label={DECISIONS[reviewTarget?.decision ?? 'APPROVE'].note}
            required={reviewTarget?.decision !== 'APPROVE'}
            value={reviewNote}
            onChange={(e) => setReviewNote(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setReviewTarget(null)}>
              <Tr text="Cancel" />
            </Button>
            <Button type="submit" loading={reviewMutation.isPending}>
              <Tr text={DECISIONS[reviewTarget?.decision ?? 'APPROVE'].confirm} />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
