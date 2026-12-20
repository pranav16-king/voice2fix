import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Camera, FileText, History, Image, ImagePlus, ScanEye, ZoomIn } from 'lucide-react';
import { apiClient, getApiErrorMessage, resolveApiUrl } from '../../../api/client';
import { Button, Modal } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatPercent } from '../../../utils/formatters';
import { closed, documents, humanize, photos, restricted, when, type CaseRecord } from './model';
import { Facts, Metrics, Notice, Panel } from './shared';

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
  locked,
}: {
  title: string;
  path?: string | null;
  thumbnail?: string | null;
  locked: boolean;
}) {
  const [open, toggle] = useState(false);
  const [failed, fail] = useState(false);
  const [zoom, setZoom] = useState(false);
  const source = !locked && mediaPath(path);
  return (
    <div className="case-photo">
      <h3>{title}</h3>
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

export default function Evidence({ c, onSaved }: { c: CaseRecord; onSaved: () => void }) {
  const { before, after } = photos(c);
  const locked = restricted(c);
  const check = c.ai_photo_check;
  const extra = c.attachments.filter(
    (a) => a.content_type?.startsWith('image/') && a.file_uri !== before && a.file_uri !== after,
  );
  const history = c.timeline.filter((e) => /PHOTO|IMAGE|EVIDENCE|ATTACH/.test(e.event_type));
  const [file, pick] = useState<File | null>(null);
  const [analyse, setAnalyse] = useState(false);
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
            ).map(([title, path]) => (
              <Photo
                key={title + path}
                title={title}
                path={path}
                thumbnail={c.attachments.find((a) => a.file_uri === path)?.thumbnail_uri}
                locked={locked}
              />
            ))}
            {extra.map((a) => (
              <Photo
                key={a.att_id}
                title={a.filename}
                path={a.file_uri}
                thumbnail={a.thumbnail_uri}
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
          {check ? (
            <>
              <Facts
                rows={[
                  ['Appears resolved', humanize(check.appears_resolved)],
                  ['Confidence', formatPercent(check.confidence)],
                  ['Model', check.model],
                  ['Checked', when(check.checked_at)],
                ]}
              />
              <p>{check.observations}</p>
            </>
          ) : (
            <div className="case-empty">
              <ScanEye />
              <Tr text="No recorded verification result" />
            </div>
          )}
          {c.attachments.map((a) => {
            const note = a.vision_note as { observation?: string; observations?: string } | null;
            return note && (note.observations || note.observation) ? (
              <p key={a.att_id}>
                {a.filename} · {note.observations || note.observation}
              </p>
            ) : null;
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
