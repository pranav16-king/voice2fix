import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Camera, FileText, History, Image, ImagePlus, ScanEye, Sparkles, ZoomIn } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient, getApiErrorMessage, resolveApiUrl } from '../../../api/client';
import { fetchMasterCategories } from '../../../api/commandCentre';
import { analyzeTicketImages } from '../../../api/orchestrator';
import type { CivicVisionReport } from '../../../api/types';
import { AfterComparisonBlock, BeforeAnalysisBlock } from '../../../components/evidence/VisionAnalysisBlocks';
import { Button, Modal, StatusChip } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatPercent } from '../../../utils/formatters';
import { closed, documents, humanize, photos, restricted, when, type CaseRecord } from './model';
import { Facts, Metrics, Notice, Panel } from './shared';
import { useAuthStore } from '../../../store/auth';

function mediaPath(path?: string | null) {
  if (!path) return;
  if (/^\/?(?:api\/)?media\/file\/[\w.-]+$/.test(path))
    return resolveApiUrl('/media/file/' + path.split('/').at(-1));
  if (/^https:\/\/res\.cloudinary\.com\//i.test(path)) return path;
}

function Photo({
  title,
  path,
  thumbnail,
  sourceLabel,
  locked,
}: {
  title: string;
  path?: string | null;
  thumbnail?: string | null;
  sourceLabel?: string | null;
  locked: boolean;
}) {
  const [open, toggle] = useState(false);
  const [failed, fail] = useState(false);
  const [zoom, setZoom] = useState(false);
  const source = !locked && mediaPath(path);
  return (
    <div className="case-photo">
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <h3>{title}</h3>
        {sourceLabel ? <StatusChip label={sourceLabel} tone="neutral" /> : null}
      </div>
      {source && !failed ? (
        <button onClick={() => toggle(true)} aria-label={'Preview ' + title}>
          <img
            src={mediaPath(thumbnail) || source}
            loading="lazy"
            alt={title}
            onError={() => fail(true)}
            referrerPolicy="no-referrer"
          />
          <ZoomIn />
        </button>
      ) : (
        <div className="case-empty">
          <Image />
          <span>{!path ? 'No photo uploaded' : locked ? 'Restricted preview' : 'Preview unavailable'}</span>
        </div>
      )}
      {open && source && (
        <Modal open title={title} size="lg" onClose={() => toggle(false)}>
          <div className="case-preview">
            <button
              aria-label="Toggle zoom"
              onClick={() => setZoom(!zoom)}
              style={{ width: zoom ? '200%' : '100%', cursor: zoom ? 'zoom-out' : 'zoom-in' }}
            >
              <img
                src={source}
                alt={title}
                referrerPolicy="no-referrer"
                onError={() => {
                  toggle(false);
                  fail(true);
                }}
              />
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function RegionPreview({
  title,
  path,
  regions,
}: {
  title: string;
  path?: string | null;
  regions: NonNullable<CivicVisionReport['detected_issues']>[number]['visual_regions'];
}) {
  const source = mediaPath(path);
  if (!source || !regions?.length) return null;
  return (
    <figure className="m-0 mt-3 max-w-md">
      <div className="relative overflow-hidden rounded-lg border border-line">
        <img src={source} alt={`${title}, with provisional visual regions marked`} className="block h-auto w-full" loading="lazy" />
        {regions.map((region, index) => (
          <div
            key={`${region.x}-${region.y}-${index}`}
            className="pointer-events-none absolute border-2 border-ask bg-ask/10"
            style={{ left: `${region.x / 10}%`, top: `${region.y / 10}%`, width: `${region.width / 10}%`, height: `${region.height / 10}%` }}
            aria-hidden="true"
          />
        ))}
      </div>
      <figcaption className="mt-1 text-xs text-muted">Approximate AI regions only. An officer must confirm the issue against the full photo.</figcaption>
    </figure>
  );
}

export default function Evidence({ c, onSaved }: { c: CaseRecord; onSaved: () => void }) {
  const { user } = useAuthStore();
  const { before, after } = photos(c);
  const locked = restricted(c);
  const check = c.ai_photo_check;
  const extra = c.attachments.filter(
    (a) => a.content_type?.startsWith('image/') && a.file_uri !== before && a.file_uri !== after,
  );
  const history = c.timeline.filter((e) => /PHOTO|IMAGE|EVIDENCE|ATTACH/.test(e.event_type));
  const [file, pick] = useState<File | null>(null);
  const [analyse, setAnalyse] = useState(false);
  const [reviewAttId, setReviewAttId] = useState('');
  const [reviewDecision, setReviewDecision] = useState<'CONFIRM' | 'CORRECT'>('CONFIRM');
  const [reviewCategoryId, setReviewCategoryId] = useState('');
  const [reviewSeverity, setReviewSeverity] = useState('');
  const [reviewNote, setReviewNote] = useState('Officer reviewed the preliminary visual triage.');
  const canReview = !!user && user.role !== 'citizen';
  const categories = useQuery({
    queryKey: ['vision-review-categories', user?.department_id, user?.role],
    queryFn: () => fetchMasterCategories(user?.role === 'department' ? { department_id: user.department_id || undefined } : undefined),
    enabled: canReview,
    staleTime: 60_000,
  });
  const upload = useMutation({
    mutationFn: async (photo: File) => {
      const body = new FormData();
      body.append('file', photo);
      await apiClient.post('/tickets/' + encodeURIComponent(c.ticket_id) + '/attachments', body, {
        headers: { 'Content-Type': 'multipart/form-data' },
        params: { analyse },
        timeout: 60000,
      });
    },
    retry: false,
    onSuccess: () => {
      pick(null);
      onSaved();
    },
  });
  const analyzeImages = useMutation({
    mutationFn: () => analyzeTicketImages(c.ticket_id),
    retry: false,
    onSuccess: (res) => {
      if (res.vision_offline) {
        toast.warning('Photo analysis service is temporarily unavailable; saved basic image details.');
      } else {
        toast.success(
          `Analyzed ${[
            res.before_analyzed ? `${res.before_analyzed_count ?? 1} citizen photo(s)` : '',
            res.after_analyzed ? 'work comparison' : '',
          ]
            .filter(Boolean)
            .join(' + ')}`,
        );
      }
      onSaved();
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Could not analyze the attached images'));
    },
  });
  const hasAnyImage = !!(before || after || extra.length > 0);
  const review = useMutation({
    mutationFn: async () => {
      await apiClient.post(
        '/tickets/' + encodeURIComponent(c.ticket_id) + '/attachments/' + encodeURIComponent(reviewAttId) + '/vision-review',
        {
          decision: reviewDecision,
          category_id: reviewDecision === 'CORRECT' ? reviewCategoryId || null : null,
          severity: reviewDecision === 'CORRECT' ? reviewSeverity || null : null,
          note: reviewNote,
        },
      );
    },
    retry: false,
    onSuccess: () => {
      setReviewAttId('');
      setReviewDecision('CONFIRM');
      setReviewCategoryId('');
      setReviewSeverity('');
      setReviewNote('Officer reviewed the preliminary visual triage.');
      onSaved();
    },
  });
  return (
    <>
      <Metrics
        items={[
          [Camera, 'Before photo', before ? 'Attached' : 'None'],
          [Image, 'After photo', after ? 'Attached' : 'None'],
          [FileText, 'Documents', documents(c).length],
          [ScanEye, 'AI verification', check ? 'Unverified' : 'Unavailable'],
        ]}
      />
      {locked && (
        <Notice>
          Restricted media previews and uploads are unavailable because the current file service does not
          enforce private access.
        </Notice>
      )}
      <div className="case-evidence">
        <Panel title="Before & after photographs" icon={Camera}>
          <div className="case-two">
            {(
              [
                ['Before photo', before],
                ['After photo', after],
              ] as const
            ).map(([title, path]) => {
              const matchedAtt = c.attachments.find((a) => a.file_uri === path);
              return (
                <Photo
                  key={title + path}
                  title={title}
                  path={path}
                  thumbnail={matchedAtt?.thumbnail_uri}
                  sourceLabel={matchedAtt?.source}
                  locked={locked}
                />
              );
            })}
            {extra.map((a) => (
              <Photo
                key={a.att_id}
                title={a.filename}
                path={a.file_uri}
                thumbnail={a.thumbnail_uri}
                sourceLabel={a.source}
                locked={locked}
              />
            ))}
          </div>
          {!locked && !closed(c) && (
            <>
              <div className="case-buttons">
                <label className="case-link">
                  <ImagePlus /> Attach case photo
                  <input
                    className="sr-only"
                    type="file"
                    disabled={upload.isPending}
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(e) => {
                      pick(e.target.files?.[0] ?? null);
                      upload.reset();
                      e.target.value = '';
                    }}
                  />
                </label>
                {file && (
                  <>
                    <span>{file.name}</span>
                    <label>
                      <input
                        type="checkbox"
                        checked={analyse}
                        onChange={(e) => setAnalyse(e.target.checked)}
                      />{' '}
                      Request AI observations
                    </label>
                    <Button size="sm" loading={upload.isPending} onClick={() => upload.mutate(file)}>
                      {upload.error ? 'Retry upload' : 'Upload'}
                    </Button>
                  </>
                )}
              </div>
              <small>JPEG, PNG or WebP. After photos are supplied through work order resolution.</small>
              {upload.error && (
                <p className="text-block" role="alert">
                  {getApiErrorMessage(upload.error, 'Photo upload failed')}
                </p>
              )}
              {upload.isSuccess && <small role="status">Photo attached.</small>}
            </>
          )}
        </Panel>
        <Panel icon={ScanEye} title="Image verification" ai>
          {canReview && !locked && hasAnyImage && (
            <div className="case-buttons">
              <Button
                size="sm"
                variant="secondary"
                loading={analyzeImages.isPending}
                icon={<Sparkles className="w-3.5 h-3.5" aria-hidden="true" />}
                onClick={() => analyzeImages.mutate()}
              >
                Analyze images
              </Button>
            </div>
          )}
          {check ? (
            <>
              <AfterComparisonBlock result={check as unknown as Record<string, unknown>} />
              <Facts
                rows={[
                  ['Appears resolved', humanize(check.appears_resolved)],
                  ['Confidence', formatPercent(check.confidence)],
                  ['Model', check.model],
                  ['Checked', when(check.checked_at)],
                ]}
              />
            </>
          ) : (
            <div className="case-empty">
              <ScanEye />
              <Tr text="No recorded verification result" />
            </div>
          )}
          {c.attachments.map((a) => {
            const note = a.vision_note as CivicVisionReport | null;
            if (!note || !(note.observation || note.inspection_report || note.detected_issues?.length)) return null;
            const pending = note.human_review_required === true;
            return (
              <div key={a.att_id} className="case-copy">
                <div className="flex flex-wrap items-center gap-1.5">
                  <h3>{a.filename} · {pending ? 'Preliminary; officer review required' : 'Reviewed visual triage'}</h3>
                  {a.source ? <StatusChip label={a.source} tone="neutral" /> : null}
                </div>
                {note.emergency_review_required && <strong role="status">Urgent officer review recommended</strong>}
                <BeforeAnalysisBlock
                  note={note as unknown as Record<string, unknown>}
                  title={`AI image analysis${a.source ? ` (${a.source})` : ''}`}
                />
                {!!note.detected_issues?.length && note.detected_issues.map((issue, index) => (
                  issue.visual_regions?.length ? (
                    <RegionPreview
                      key={issue.category_id || index}
                      title={a.filename}
                      path={a.file_uri}
                      regions={issue.visual_regions}
                    />
                  ) : null
                ))}
                {note.image_quality && (
                  <small>
                    Image quality: {note.image_quality.width ?? '—'}×{note.image_quality.height ?? '—'} px
                    {note.image_quality.issues?.length ? ` · ${note.image_quality.issues.join(', ')}` : ' · no quality issue detected'}
                  </small>
                )}
                {note.duplicate_image?.exact_match_found && (
                  <small>Exact image match found in {note.duplicate_image.exact_match_count} other attachment(s). Officer check recommended.</small>
                )}
                {note.privacy_redaction && (
                  <small>
                    Privacy scan: {note.privacy_redaction.status || 'checked'} · {note.privacy_redaction.faces_blurred || 0} face(s), {note.privacy_redaction.plates_blurred || 0} plate(s) blurred.
                  </small>
                )}
                {note.image_authenticity?.note && <small>{note.image_authenticity.note}</small>}
                {note.multimodal_fusion && (
                  <small>
                    Evidence fusion: {[
                      note.multimodal_fusion.image_used && 'photo',
                      note.multimodal_fusion.complaint_text_or_voice_transcript_used && 'complaint text/transcript',
                      note.multimodal_fusion.location_used_locally && 'local jurisdiction context',
                    ].filter(Boolean).join(' + ')}. Location context is matched locally; findings remain provisional.
                  </small>
                )}
                {note.human_review?.note && <small>Officer note: {note.human_review.note}</small>}
                {canReview && pending && (
                  <div className="case-copy">
                    {reviewAttId !== a.att_id ? (
                      <Button size="sm" onClick={() => setReviewAttId(a.att_id)}>Review AI triage</Button>
                    ) : (
                      <>
                        <label>
                          Review decision{' '}
                          <select value={reviewDecision} onChange={(event) => setReviewDecision(event.target.value as 'CONFIRM' | 'CORRECT')}>
                            <option value="CONFIRM">Confirm</option>
                            <option value="CORRECT">Correct</option>
                          </select>
                        </label>
                        {reviewDecision === 'CORRECT' && (
                          <>
                            <label>
                              Correct category{' '}
                              <select value={reviewCategoryId} onChange={(event) => setReviewCategoryId(event.target.value)}>
                                <option value="">Keep category unchanged</option>
                                {(categories.data || []).map((item) => (
                                  <option key={item.category_id} value={item.category_id}>
                                    {item.category} · {item.subcategory}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <label>
                              Correct severity{' '}
                              <select value={reviewSeverity} onChange={(event) => setReviewSeverity(event.target.value)}>
                                <option value="">Keep severity unchanged</option>
                                {['P1', 'P2', 'P3', 'P4'].map((level) => <option key={level}>{level}</option>)}
                              </select>
                            </label>
                          </>
                        )}
                        <label>
                          Review note{' '}
                          <input value={reviewNote} maxLength={600} onChange={(event) => setReviewNote(event.target.value)} />
                        </label>
                        <div className="case-buttons">
                          <Button
                            size="sm"
                            loading={review.isPending}
                            disabled={
                              reviewNote.trim().length < 5 ||
                              (reviewDecision === 'CORRECT' && !reviewCategoryId && !reviewSeverity)
                            }
                            onClick={() => review.mutate()}
                          >
                            Save officer review
                          </Button>
                          <Button size="sm" variant="secondary" onClick={() => setReviewAttId('')}>Cancel</Button>
                        </div>
                        {review.error && <p className="text-block" role="alert">{getApiErrorMessage(review.error, 'Could not save the officer review')}</p>}
                      </>
                    )}
                  </div>
                )}
              </div>
            );
          })}
          <small>
            <Tr text="Image analysis is supporting evidence. An officer must verify the outcome." />
          </small>
        </Panel>
      </div>
      <div className="case-two">
        <Panel title="Supporting attachments" icon={FileText}>
          {!c.attachments.length && <small>No files attached.</small>}
          {c.attachments.map((a) => (
            <div key={a.att_id} className="case-copy">
              <h3>{a.filename}</h3>
              <small>
                {[a.content_type, a.source, a.uploaded_by, a.created_at && when(a.created_at)]
                  .filter(Boolean)
                  .join(' · ')}
              </small>
            </div>
          ))}
          <small>The case upload service accepts images only.</small>
        </Panel>
        <Panel title="Evidence history" icon={History}>
          {!history.length && <small>No evidence events recorded.</small>}
          {history.map((e) => (
            <div key={e.event_id} className="case-copy">
              <h3>{humanize(e.event_type)}</h3>
              <small>
                {when(e.created_at)} · {e.actor}
              </small>
              <p>{e.reasoning}</p>
            </div>
          ))}
        </Panel>
      </div>
    </>
  );
}
