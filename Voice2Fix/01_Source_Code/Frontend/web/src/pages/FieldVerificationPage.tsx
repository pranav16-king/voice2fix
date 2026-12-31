import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Camera, ExternalLink, Search, Sparkles } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient, getApiErrorMessage } from '../api/client';
import { useAuthStore } from '../store/auth';
import { formatIstShort } from '../utils/formatters';
import { EvidenceDetail } from '../components/evidence/EvidenceDetail';
import { SubmitEvidenceForm } from '../components/evidence/SubmitEvidenceForm';
import { Button, StatusChip, type StatusTone } from '../components/ui/Primitives';
import {
  AuthImage,
  buttonClass,
  cardClass,
  ErrorNote,
  Filters,
  inputClass,
  label,
} from '../components/evidence/shared';
import {
  AfterComparisonBlock,
  BeforeAnalysisBlock,
} from '../components/evidence/VisionAnalysisBlocks';

interface Row {
  evidence_id: string;
  ticket_id: string;
  version: number;
  department: string;
  officer_name: string;
  category: string;
  created_at: string;
  review_status: string;
  overall: string;
  priority: string;
  duplicate_warning: boolean;
  location_status: string;
  timestamp_status: string;
  normalized_score?: number | null;
  evidence_coverage_pct?: number | null;
  assessment?: string | null;
  viewpoint_assessment?: string | null;
  policy_version?: string | null;
}

interface GalleryPhoto {
  url: string;
  thumbnail_url?: string | null;
  att_id?: string | null;
  work_order_id?: string | null;
  source: string;
  verification_status?: string | null;
  created_at?: string | null;
}

interface GalleryWorkOrder {
  work_order_id: string;
  department: string;
  status: string;
  notes: string;
  completed_at?: string | null;
  verified_at?: string | null;
  has_before: boolean;
  has_after: boolean;
}

interface GalleryItem {
  ticket_id: string;
  summary_en: string;
  category: string;
  subcategory: string;
  department_id: string;
  department: string;
  location: string;
  status: string;
  priority_band: string;
  priority_score: number;
  created_at?: string | null;
  resolved_at?: string | null;
  before_images: GalleryPhoto[];
  after_images: GalleryPhoto[];
  total_images: number;
  has_before: boolean;
  has_after: boolean;
  has_pair: boolean;
  has_analyzer: boolean;
  work_orders: GalleryWorkOrder[];
  ai_verifications: Array<{ work_order_id: string; result: Record<string, unknown> }>;
  vision_notes: Array<{ att_id: string; source: string; note: Record<string, unknown> }>;
  formal_evidence: {
    evidence_id: string;
    version: number;
    review_status: string;
    overall: string;
    repair_type: string;
    officer_name?: string | null;
    created_at?: string | null;
    location_status?: string | null;
    distance_m?: number | null;
    timestamp_status?: string | null;
    ai?: { available?: boolean; model?: string; observations?: string; limitations?: string };
    matched_count: number;
    suspicious_count: number;
    uncertain_count: number;
    findings_count: number;
    duplicate_warning: boolean;
    normalized_score?: number | null;
    evidence_coverage_pct?: number | null;
    assessment?: string | null;
    viewpoint_assessment?: string | null;
    policy_version?: string | null;
  } | null;
}

const GALLERY_FILTERS = [
  ['all', 'All with photos'],
  ['both', 'Before & After'],
  ['before_only', 'Before only'],
  ['after_only', 'After only'],
  ['analyzed', 'AI analyzed'],
  ['pending_review', 'Pending formal review'],
] as const;

const QUEUE_FILTERS = [
  ['all', 'All formal evidence'],
  ['pending', 'Pending review'],
  ['matched', 'Matched'],
  ['suspicious', 'Suspicious'],
  ['uncertain', 'Uncertain'],
  ['more', 'More evidence required'],
  ['approved', 'Approved'],
  ['rejected', 'Rejected'],
] as const;

function formatScore(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unscored';
  return `${value.toFixed(2)} / 100`;
}

function formatPct(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unavailable';
  return `${value.toFixed(2)}%`;
}

function badgeTone(status: string | null | undefined): StatusTone {
  if (!status) return 'neutral';
  const s = status.toUpperCase();
  if (s.includes('PLAUSIBLE') || s === 'SIMILAR' || s === 'MATCHED' || s === 'APPROVED') return 'success';
  if (s.includes('REQUIRES_HUMAN') || s.includes('DIFFERENT') || s === 'SUSPICIOUS' || s === 'REJECTED') {
    return 'danger';
  }
  if (s.includes('NEEDS_ADDITIONAL') || s.includes('INSUFFICIENT') || s.includes('UNCERTAIN') || s.includes('UNAVAILABLE')) {
    return 'warning';
  }
  return 'neutral';
}

function toneClasses(tone: StatusTone): string {
  if (tone === 'success') return 'bg-allow-bg text-allow border-allow/25';
  if (tone === 'danger') return 'bg-block-bg text-block border-block/25';
  if (tone === 'warning' || tone === 'info') return 'bg-ask-bg text-ask border-ask/25';
  return 'bg-raised text-muted border-line';
}

const QueueBadge: React.FC<{ text: string; tone: StatusTone }> = ({ text, tone }) => (
  <span
    className={`inline-flex h-6 shrink-0 items-center whitespace-nowrap rounded-[6px] border px-2 text-[11.5px] font-semibold leading-none tabular-nums ${toneClasses(tone)}`}
  >
    {text}
  </span>
);

const FieldVerificationPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const isStaff = user?.role !== 'department';

  const [galleryFilter, setGalleryFilter] = useState('all');
  const [gallerySearch, setGallerySearch] = useState('');
  const [queueFilter, setQueueFilter] = useState('all');
  const [open, setOpen] = useState<{ ticketId: string; evidenceId?: string } | null>(null);
  const [adding, setAdding] = useState(false);
  const [submitDefaultTicketId, setSubmitDefaultTicketId] = useState<string | undefined>(undefined);
  const [lookup, setLookup] = useState('');
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);
  const submitContainerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (adding && typeof submitContainerRef.current?.scrollIntoView === 'function') {
      submitContainerRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [adding, submitDefaultTicketId]);

  const openSubmitForm = (ticketId?: string) => {
    setSubmitDefaultTicketId(ticketId);
    setAdding(true);
  };

  const galleryQuery = useQuery({
    queryKey: ['evidence-gallery', galleryFilter, gallerySearch.trim()],
    queryFn: async () =>
      (
        await apiClient.get<{ counts: Record<string, number>; items: GalleryItem[] }>(
          `/evidence/gallery?filter=${encodeURIComponent(galleryFilter)}&q=${encodeURIComponent(gallerySearch.trim())}`,
        )
      ).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    placeholderData: (previous) => previous,
  });

  const queueQuery = useQuery({
    queryKey: ['evidence-queue', queueFilter],
    queryFn: async () =>
      (
        await apiClient.get<{ counts: Record<string, number>; cases: Row[] }>(
          `/evidence?filter=${encodeURIComponent(queueFilter)}`,
        )
      ).data,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    placeholderData: (previous) => previous,
  });

  const analyzeMutation = useMutation({
    mutationFn: async (ticketId: string) =>
      (
        await apiClient.post<{
          ticket_id: string;
          before_analyzed: boolean;
          after_analyzed: boolean;
          vision_offline: boolean;
        }>(`/evidence/gallery/${encodeURIComponent(ticketId)}/analyze`)
      ).data,
    onMutate: (ticketId) => setAnalyzingId(ticketId),
    onSuccess: (res) => {
      if (res.vision_offline) {
        toast.warning(
          `Vision AI unavailable for ${res.ticket_id}; saved fallback note without guessing image contents.`,
        );
      } else {
        toast.success(
          `Analyzed ${res.ticket_id} (${[
            res.before_analyzed ? 'before image' : '',
            res.after_analyzed ? 'after/comparison' : '',
          ]
            .filter(Boolean)
            .join(' + ') || 'complete'}).`,
        );
      }
      void queryClient.invalidateQueries({ queryKey: ['evidence-gallery'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to analyze images')),
    onSettled: () => setAnalyzingId(null),
  });

  const hasFormalQueue =
    (queueQuery.data?.counts?.all ?? 0) > 0 || (queueQuery.data?.cases?.length ?? 0) > 0;

  return (
    <main className="flex flex-col gap-5 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-[22px] font-semibold text-ink">Field Verification</h1>
          <p className="text-sm text-muted">
            Before &amp; after grievance photos, status, detected visual issues, and AI repair
            verification against the complaint. Only grievances with at least one photo are shown.
          </p>
        </div>
        <button
          type="button"
          className={`${buttonClass} cursor-pointer hover:bg-raised`}
          onClick={() => {
            if (adding) {
              setAdding(false);
              setSubmitDefaultTicketId(undefined);
            } else {
              openSubmitForm(undefined);
            }
          }}
        >
          {adding ? 'Close form' : 'Submit field evidence'}
        </button>
      </header>

      {adding && (
        <div ref={submitContainerRef}>
          <SubmitEvidenceForm
            defaultTicketId={submitDefaultTicketId}
            onDone={(ticketId) => {
              setAdding(false);
              setSubmitDefaultTicketId(undefined);
              setOpen({ ticketId });
            }}
          />
        </div>
      )}

      <div className="flex flex-col gap-3">
        <Filters
          options={GALLERY_FILTERS}
          value={galleryFilter}
          counts={galleryQuery.data?.counts}
          onChange={setGalleryFilter}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <div className="relative">
            <Search
              className="w-4 h-4 text-muted absolute left-3 top-1/2 -translate-y-1/2"
              aria-hidden="true"
            />
            <input
              className={`${inputClass} pl-9`}
              aria-label="Filter photo grievances"
              placeholder="Search ticket ID, category, department, location…"
              value={gallerySearch}
              onChange={(e) => setGallerySearch(e.target.value)}
            />
          </div>
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (lookup.trim()) setOpen({ ticketId: lookup.trim() });
            }}
          >
            <input
              className={inputClass}
              aria-label="Grievance ID"
              placeholder="Open a grievance by ID"
              value={lookup}
              onChange={(e) => setLookup(e.target.value)}
            />
            <button type="submit" className={buttonClass}>
              Open
            </button>
          </form>
        </div>
      </div>

      <ErrorNote
        message={
          galleryQuery.error
            ? getApiErrorMessage(galleryQuery.error, 'Before/after evidence could not be loaded')
            : ''
        }
      />

      {!galleryQuery.data && !galleryQuery.error && (
        <p className="text-sm text-muted">Loading grievances with photos…</p>
      )}

      {galleryQuery.data && Array.isArray(galleryQuery.data.items) && galleryQuery.data.items.length === 0 && (
        <div className={cardClass}>
          <p className="text-sm text-muted">
            No grievances with at least one image match this filter.
          </p>
        </div>
      )}

      {galleryQuery.data && Array.isArray(galleryQuery.data.items) && galleryQuery.data.items.length > 0 && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          {galleryQuery.data.items.map((item) => {
            const firstBefore = item.before_images[0];
            const firstAfter = item.after_images[0];
            const primaryWo = item.work_orders[0];
            const primaryAi = item.ai_verifications[0];
            const primaryVision = item.vision_notes[0];
            const formal = item.formal_evidence;
            const resolvedTone =
              item.status === 'RESOLVED' ||
              item.status === 'CLOSED' ||
              item.status === 'CLOSED_AUTO' ||
              item.status === 'COMPLETED'
                ? 'success'
                : item.status === 'DISPUTED' || item.status === 'REOPENED'
                  ? 'danger'
                  : 'warning';

            return (
              <article key={item.ticket_id} className={`${cardClass} flex flex-col gap-3`}>
                {/* Card Header */}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[14px] font-semibold text-ink">
                        {item.ticket_id}
                      </span>
                      <StatusChip label={label(item.status)} tone={resolvedTone} />
                      <StatusChip
                        label={
                          item.has_pair
                            ? 'Before & After'
                            : item.has_before
                              ? 'Before only'
                              : 'After only'
                        }
                        tone={item.has_pair ? 'success' : 'neutral'}
                      />
                      {formal ? (
                        <StatusChip
                          label={`Review: ${label(formal.review_status)}`}
                          tone={
                            formal.overall === 'SUSPICIOUS'
                              ? 'danger'
                              : formal.review_status === 'APPROVED'
                                ? 'success'
                                : 'warning'
                          }
                        />
                      ) : null}
                    </div>
                    <p className="text-[12.5px] text-muted mt-1">
                      {item.category}
                      {item.subcategory ? ` · ${item.subcategory}` : ''} · {item.department}
                      {item.location ? ` · ${item.location}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0 text-[12px]">
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={analyzingId === item.ticket_id}
                      icon={<Sparkles className="w-3.5 h-3.5" aria-hidden="true" />}
                      onClick={() => analyzeMutation.mutate(item.ticket_id)}
                    >
                      Analyze images
                    </Button>
                    <button
                      type="button"
                      className="underline text-muted hover:text-ink cursor-pointer"
                      onClick={() => openSubmitForm(item.ticket_id)}
                    >
                      Submit field evidence
                    </button>
                    {isStaff && (
                      <Link
                        to={`/cmd/cases/${encodeURIComponent(item.ticket_id)}`}
                        className="inline-flex items-center gap-1 text-accent hover:underline"
                      >
                        Case <ExternalLink className="w-3 h-3" aria-hidden="true" />
                      </Link>
                    )}
                    <button
                      type="button"
                      className="underline text-ink cursor-pointer"
                      onClick={() =>
                        setOpen({
                          ticketId: item.ticket_id,
                          evidenceId: formal?.evidence_id,
                        })
                      }
                    >
                      Review
                    </button>
                  </div>
                </div>

                {item.summary_en ? (
                  <p className="text-[13px] text-ink line-clamp-2">{item.summary_en}</p>
                ) : null}

                {/* Side-by-Side Before & After Images */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <figure className="rounded-[8px] border border-line bg-raised/40 p-2 flex flex-col gap-1.5">
                    <figcaption className="flex items-center justify-between text-[11.5px] font-semibold text-ink">
                      <span>Before ({item.before_images.length})</span>
                      {firstBefore?.created_at ? (
                        <span className="font-normal text-muted">
                          {formatIstShort(firstBefore.created_at)}
                        </span>
                      ) : null}
                    </figcaption>
                    {firstBefore ? (
                      <AuthImage
                        uri={firstBefore.thumbnail_url || firstBefore.url}
                        alt={`Before photo for ${item.ticket_id}`}
                        imgClassName="w-full h-44 rounded-md border border-line object-cover"
                      />
                    ) : (
                      <div className="h-44 rounded-md border border-dashed border-line flex items-center justify-center text-[12px] text-muted">
                        <Camera className="w-4 h-4 mr-1.5 opacity-60" aria-hidden="true" />
                        No before photo
                      </div>
                    )}
                  </figure>

                  <figure className="rounded-[8px] border border-line bg-raised/40 p-2 flex flex-col gap-1.5">
                    <figcaption className="flex items-center justify-between text-[11.5px] font-semibold text-ink">
                      <span>After ({item.after_images.length})</span>
                      {firstAfter?.created_at ? (
                        <span className="font-normal text-muted">
                          {formatIstShort(firstAfter.created_at)}
                        </span>
                      ) : null}
                    </figcaption>
                    {firstAfter ? (
                      <AuthImage
                        uri={firstAfter.thumbnail_url || firstAfter.url}
                        alt={`After photo for ${item.ticket_id}`}
                        imgClassName="w-full h-44 rounded-md border border-line object-cover"
                      />
                    ) : (
                      <div className="h-44 rounded-md border border-dashed border-line flex items-center justify-center text-[12px] text-muted">
                        <Camera className="w-4 h-4 mr-1.5 opacity-60" aria-hidden="true" />
                        No after photo yet
                      </div>
                    )}
                  </figure>
                </div>

                {/* Work Order Status + Both Before Analysis & After Comparison */}
                <div className="rounded-[8px] border border-line bg-raised/30 p-3 flex flex-col gap-2.5 text-[12px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
                      <Sparkles className="w-3.5 h-3.5 text-accent" aria-hidden="true" />
                      Grievance-Matched Image Analysis
                    </span>
                    <span className="text-muted">
                      {item.created_at ? `Filed ${formatIstShort(item.created_at)}` : ''}
                      {item.resolved_at ? ` · Resolved ${formatIstShort(item.resolved_at)}` : ''}
                    </span>
                  </div>

                  {primaryWo ? (
                    <div className="text-ink">
                      <span className="font-medium">
                        {primaryWo.work_order_id} · {label(primaryWo.status)}
                      </span>
                      {primaryWo.notes ? (
                        <span className="text-muted"> — {primaryWo.notes}</span>
                      ) : null}
                    </div>
                  ) : null}

                  {primaryVision ? (
                    <BeforeAnalysisBlock note={primaryVision.note} />
                  ) : item.has_before ? (
                    <p className="text-muted">
                      Before photo not analyzed yet — click <strong>Analyze images</strong> to detect
                      visible issues (e.g. potholes, leaks, garbage) and match department work.
                    </p>
                  ) : null}

                  {primaryAi ? (
                    <AfterComparisonBlock
                      result={primaryAi.result}
                      workOrderId={primaryAi.work_order_id}
                    />
                  ) : item.has_after ? (
                    <p className="text-muted">
                      After photo not verified against the complaint yet — click{' '}
                      <strong>Analyze images</strong>.
                    </p>
                  ) : null}

                  {formal ? (
                    <div className="rounded-[8px] border border-line bg-surface p-2.5 flex flex-col gap-2 text-[12px]">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="tabular-nums font-semibold text-ink">
                          Score: {formatScore(formal.normalized_score)}
                        </span>
                        <span className="tabular-nums text-muted">
                          Coverage: {formatPct(formal.evidence_coverage_pct)}
                        </span>
                        {formal.assessment ? (
                          <StatusChip
                            label={label(formal.assessment)}
                            tone={badgeTone(formal.assessment)}
                          />
                        ) : null}
                        {formal.viewpoint_assessment ? (
                          <StatusChip
                            label={`Viewpoint: ${label(formal.viewpoint_assessment)}`}
                            tone={badgeTone(formal.viewpoint_assessment)}
                          />
                        ) : null}
                        {formal.policy_version ? (
                          <span className="font-mono text-[11px] text-muted">
                            {formal.policy_version}
                          </span>
                        ) : null}
                      </div>
                      <div className="text-ink flex flex-wrap gap-3">
                        <span>
                          Formal checks: <strong>{label(formal.overall)}</strong>
                        </span>
                        <span>Matched: {formal.matched_count}</span>
                        <span>Suspicious: {formal.suspicious_count}</span>
                        <span>Uncertain: {formal.uncertain_count}</span>
                        {formal.location_status ? (
                          <span>Location: {label(formal.location_status)}</span>
                        ) : null}
                        {formal.timestamp_status ? (
                          <span>Time: {label(formal.timestamp_status)}</span>
                        ) : null}
                        {formal.duplicate_warning ? (
                          <span className="text-block font-semibold">Duplicate warning</span>
                        ) : null}
                      </div>
                      {formal.ai?.available && formal.ai.observations ? (
                        <p className="text-muted">
                          <strong className="text-ink">Formal AI check:</strong>{' '}
                          {formal.ai.observations}
                          {formal.ai.model ? ` (${formal.ai.model})` : ''}
                        </p>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Formal Extension 04 Review Queue (only shown when submissions exist) */}
      {hasFormalQueue && (
        <section className="flex flex-col gap-3 pt-4 border-t border-line">
          <h2 className="text-[16px] font-semibold text-ink">Formal Verification Submissions</h2>
          <Filters
            options={QUEUE_FILTERS}
            value={queueFilter}
            counts={queueQuery.data?.counts}
            onChange={setQueueFilter}
          />
          <ErrorNote
            message={
              queueQuery.error
                ? getApiErrorMessage(queueQuery.error, 'Evidence queue could not be loaded')
                : ''
            }
          />
          {queueQuery.data && queueQuery.data.cases.length > 0 && (
            <div className="overflow-x-auto rounded-[12px] border border-line bg-surface">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    {[
                      'Grievance and evidence',
                      'Department and officer',
                      'Submitted',
                      'Status',
                      'Checks',
                      'Priority',
                      'Action',
                    ].map((h) => (
                      <th key={h} className="p-3">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {queueQuery.data.cases.map((r) => (
                    <tr key={r.evidence_id} className="border-t border-line align-top">
                      <td className="p-3">
                        <strong>{r.ticket_id}</strong>
                        <span className="block opacity-70">
                          {r.evidence_id} v{r.version} · {r.category}
                        </span>
                      </td>
                      <td className="p-3">
                        {r.department}
                        <span className="block opacity-70">{r.officer_name}</span>
                      </td>
                      <td className="p-3">{formatIstShort(r.created_at)}</td>
                      <td className="p-3">{label(r.review_status)}</td>
                      <td className="p-3">
                        <div className="flex flex-col gap-1">
                          <strong>{label(r.overall)}</strong>
                          <span className="text-[12px] tabular-nums text-ink">
                            Score: {formatScore(r.normalized_score)} · Coverage:{' '}
                            {formatPct(r.evidence_coverage_pct)}
                          </span>
                          {(r.assessment || r.viewpoint_assessment) && (
                            <div className="flex flex-wrap gap-1.5">
                              {r.assessment ? (
                                <QueueBadge
                                  text={label(r.assessment)}
                                  tone={badgeTone(r.assessment)}
                                />
                              ) : null}
                              {r.viewpoint_assessment ? (
                                <QueueBadge
                                  text={`Viewpoint: ${label(r.viewpoint_assessment)}`}
                                  tone={badgeTone(r.viewpoint_assessment)}
                                />
                              ) : null}
                            </div>
                          )}
                          {r.duplicate_warning && (
                            <span className="block text-block">Duplicate warning</span>
                          )}
                          <span className="block opacity-70">{label(r.location_status)}</span>
                          <span className="block opacity-70">Time: {label(r.timestamp_status)}</span>
                        </div>
                      </td>
                      <td className="p-3">{label(r.priority)}</td>
                      <td className="p-3">
                        <button
                          type="button"
                          className="underline cursor-pointer"
                          onClick={() =>
                            setOpen({ ticketId: r.ticket_id, evidenceId: r.evidence_id })
                          }
                        >
                          Review
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {open && (
        <EvidenceDetail
          key={`${open.ticketId}-${open.evidenceId ?? ''}`}
          ticketId={open.ticketId}
          evidenceId={open.evidenceId}
          onRequestSubmit={(ticketId) => openSubmitForm(ticketId)}
        />
      )}
    </main>
  );
};

export default FieldVerificationPage;
