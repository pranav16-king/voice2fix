import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Camera, Compass, MapPin, X } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import {
  GuidedCameraCapture,
  type CapturedSensorMeta,
} from './GuidedCameraCapture';
import { AuthImage, buttonClass, cardClass, ErrorNote, inputClass } from './shared';

interface ComplaintPhoto {
  att_id: string;
  file_uri: string;
  thumbnail_url?: string | null;
  thumbnail_uri?: string | null;
}

interface TicketEvidenceLookup {
  complaint_photos?: ComplaintPhoto[];
  tasks?: Array<{ task_id: string; title: string; department: string }>;
}

interface PhotoSelection {
  file: File;
  previewUrl: string;
  captureSource: 'LIVE_CAMERA' | 'GALLERY_UPLOAD';
  meta: Omit<CapturedSensorMeta, 'file' | 'captureSource'> | null;
}

export interface SubmitEvidenceFormProps {
  onDone: (ticketId: string) => void;
  defaultTicketId?: string;
}

function generateId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID();
  }
  if (typeof globalThis.crypto?.getRandomValues === 'function') {
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  }
  return `v2f-${Date.now()}-${performance.now().toString(36)}`;
}

function safeCreateObjectUrl(file: File): string {
  if (typeof URL === 'undefined' || typeof URL.createObjectURL !== 'function') {
    return '';
  }
  return URL.createObjectURL(file);
}

function safeRevokeObjectUrl(url: string | undefined | null): void {
  if (url && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
    URL.revokeObjectURL(url);
  }
}

function appendIfPresent(
  form: FormData,
  key: string,
  value: string | number | null | undefined,
): void {
  if (value === null || value === undefined || value === '') return;
  form.set(key, String(value));
}

function appendPhotoMetadata(
  form: FormData,
  prefix: 'before' | 'after',
  photo: PhotoSelection,
): void {
  form.set(prefix, photo.file);
  form.set(`${prefix}_capture_source`, photo.captureSource);
  if (!photo.meta) return;
  appendIfPresent(form, `${prefix}_latitude`, photo.meta.latitude);
  appendIfPresent(form, `${prefix}_longitude`, photo.meta.longitude);
  appendIfPresent(form, `${prefix}_accuracy_m`, photo.meta.accuracyM);
  appendIfPresent(form, `${prefix}_altitude_m`, photo.meta.altitudeM);
  appendIfPresent(form, `${prefix}_heading_deg`, photo.meta.headingDeg);
  appendIfPresent(form, `${prefix}_pitch_deg`, photo.meta.pitchDeg);
  appendIfPresent(form, `${prefix}_roll_deg`, photo.meta.rollDeg);
  appendIfPresent(form, `${prefix}_captured_at`, photo.meta.capturedAt);
  appendIfPresent(form, `${prefix}_timezone`, photo.meta.timezone);
}

const PhotoPreviewChip: React.FC<{
  photo: PhotoSelection;
  onClear: () => void;
}> = ({ photo, onClear }) => (
  <div className="mt-2 flex items-start gap-2.5 rounded-[8px] border border-line bg-raised/40 p-2 text-xs">
    {photo.previewUrl && (
      <img
        src={photo.previewUrl}
        alt={photo.file.name}
        className="h-14 w-16 shrink-0 rounded border border-line object-cover"
      />
    )}
    <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="inline-flex rounded border border-line bg-surface px-1.5 py-0.5 font-medium">
          {photo.captureSource === 'LIVE_CAMERA' ? 'Live camera' : 'Manual upload'}
        </span>
        <span className="truncate text-muted">{photo.file.name}</span>
      </div>
      {photo.meta ? (
        <div className="mt-1 flex flex-wrap gap-x-2.5 gap-y-0.5 text-muted">
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3 w-3" aria-hidden="true" />
            {photo.meta.accuracyM !== null
              ? `±${Math.round(photo.meta.accuracyM)} m`
              : photo.meta.latitude !== null
                ? 'GPS recorded'
                : 'Location unavailable'}
            {photo.meta.altitudeM !== null ? ` · Alt ${photo.meta.altitudeM} m` : ''}
          </span>
          <span className="inline-flex items-center gap-1">
            <Compass className="h-3 w-3" aria-hidden="true" />
            Heading {photo.meta.headingDeg !== null ? `${photo.meta.headingDeg}°` : 'Unavailable'} ·
            Pitch {photo.meta.pitchDeg !== null ? `${photo.meta.pitchDeg}°` : 'Unavailable'} ·
            Roll {photo.meta.rollDeg !== null ? `${photo.meta.rollDeg}°` : 'Unavailable'}
          </span>
          {(photo.meta.blurVariance !== null || photo.meta.brightnessMean !== null) && (
            <span>
              Sharpness {photo.meta.blurVariance ?? 'Unavailable'} · Brightness{' '}
              {photo.meta.brightnessMean ?? 'Unavailable'}
            </span>
          )}
        </div>
      ) : (
        <p className="mt-1 text-muted">No live sensor metadata captured.</p>
      )}
    </div>
    <button
      type="button"
      onClick={onClear}
      aria-label={`Remove ${photo.file.name}`}
      className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded border border-line bg-surface hover:bg-raised"
    >
      <X className="h-3.5 w-3.5" aria-hidden="true" />
    </button>
  </div>
);

export const SubmitEvidenceForm: React.FC<SubmitEvidenceFormProps> = ({
  onDone,
  defaultTicketId,
}) => {
  const client = useQueryClient();
  const [ticketId, setTicketId] = useState(defaultTicketId ?? '');
  const [lookup, setLookup] = useState(defaultTicketId?.trim() ?? '');
  const [gps, setGps] = useState<{ latitude: number; longitude: number; accuracy: number } | null>(
    null,
  );
  const [gpsNote, setGpsNote] = useState('Location not added.');
  const [description, setDescription] = useState('');
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceError, setVoiceError] = useState('');
  const [formError, setFormError] = useState('');

  const [beforePhoto, setBeforePhoto] = useState<PhotoSelection | null>(null);
  const [afterPhoto, setAfterPhoto] = useState<PhotoSelection | null>(null);
  const [activeCamera, setActiveCamera] = useState<'before' | 'after' | null>(null);

  const captureSessionIdRef = useRef<string>(generateId());
  const idempotencyKeyRef = useRef<string>(generateId());
  const beforeInputRef = useRef<HTMLInputElement | null>(null);
  const afterInputRef = useRef<HTMLInputElement | null>(null);
  const beforePreviewRef = useRef<string>('');
  const afterPreviewRef = useRef<string>('');
  const recorder = useRef<MediaRecorder | null>(null);
  const recordingStream = useRef<MediaStream | null>(null);
  const mounted = useRef(true);

  const bumpIdempotencyKey = () => {
    idempotencyKeyRef.current = generateId();
  };

  useEffect(() => {
    if (defaultTicketId !== undefined) {
      setTicketId(defaultTicketId);
      setLookup(defaultTicketId.trim());
    }
  }, [defaultTicketId]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === 'recording') recorder.current.stop();
      recordingStream.current?.getTracks().forEach((track) => track.stop());
      safeRevokeObjectUrl(beforePreviewRef.current);
      safeRevokeObjectUrl(afterPreviewRef.current);
    };
  }, []);

  const updatePhoto = (role: 'before' | 'after', next: PhotoSelection | null) => {
    bumpIdempotencyKey();
    setFormError('');
    if (role === 'before') {
      safeRevokeObjectUrl(beforePreviewRef.current);
      beforePreviewRef.current = next?.previewUrl ?? '';
      setBeforePhoto(next);
      if (beforeInputRef.current) beforeInputRef.current.value = '';
    } else {
      safeRevokeObjectUrl(afterPreviewRef.current);
      afterPreviewRef.current = next?.previewUrl ?? '';
      setAfterPhoto(next);
      if (afterInputRef.current) afterInputRef.current.value = '';
    }
  };

  const handleManualFile = (role: 'before' | 'after', file: File | undefined) => {
    if (!file) {
      updatePhoto(role, null);
      return;
    }
    const previewUrl = safeCreateObjectUrl(file);
    bumpIdempotencyKey();
    setFormError('');
    if (role === 'before') {
      safeRevokeObjectUrl(beforePreviewRef.current);
      beforePreviewRef.current = previewUrl;
      setBeforePhoto({ file, previewUrl, captureSource: 'GALLERY_UPLOAD', meta: null });
    } else {
      safeRevokeObjectUrl(afterPreviewRef.current);
      afterPreviewRef.current = previewUrl;
      setAfterPhoto({ file, previewUrl, captureSource: 'GALLERY_UPLOAD', meta: null });
    }
  };

  const handleCameraCapture = (role: 'before' | 'after', captured: CapturedSensorMeta) => {
    const { file, captureSource, ...meta } = captured;
    const previewUrl = safeCreateObjectUrl(file);
    updatePhoto(role, { file, previewUrl, captureSource, meta });
    setActiveCamera(null);
  };

  const ticketInfo = useQuery({
    queryKey: ['evidence-tasks', lookup],
    enabled: lookup !== '',
    retry: false,
    queryFn: async () =>
      (
        await apiClient.get<TicketEvidenceLookup>(
          `/grievances/${encodeURIComponent(lookup)}/evidence`,
        )
      ).data,
  });
  const tasks = ticketInfo.data?.tasks ?? [];
  const complaintPhotos = ticketInfo.data?.complaint_photos ?? [];
  const hasCitizenBeforePhoto = complaintPhotos.length > 0;

  const send = useMutation({
    mutationFn: async (form: FormData) =>
      apiClient.post(`/grievances/${encodeURIComponent(ticketId.trim())}/evidence`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 90_000,
      }),
    onSuccess: () => {
      bumpIdempotencyKey();
      void client.invalidateQueries();
      onDone(ticketId.trim());
    },
  });

  const locate = () => {
    if (!navigator.geolocation) {
      setGpsNote('This device cannot share a location.');
      return;
    }
    setGpsNote('Finding your location…');
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        bumpIdempotencyKey();
        setGps({
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracy: coords.accuracy,
        });
        setGpsNote(`Location added (accurate to about ${Math.round(coords.accuracy)} m).`);
      },
      () => setGpsNote('Location was not shared. You can still submit.'),
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  const startVoiceReport = async () => {
    setVoiceError('');
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setVoiceError(
        'Voice recording is not available in this browser. You can type the field report instead.',
      );
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      recordingStream.current = stream;
      const chunks: BlobPart[] = [];
      const activeRecorder = new MediaRecorder(stream);
      recorder.current = activeRecorder;
      activeRecorder.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      activeRecorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        recordingStream.current = null;
        recorder.current = null;
        if (mounted.current) setRecording(false);
        if (!mounted.current) return;
        const mime = activeRecorder.mimeType || 'audio/webm';
        const extension = mime.includes('ogg') ? 'ogg' : mime.includes('mp4') ? 'm4a' : 'webm';
        const audio = new File([new Blob(chunks, { type: mime })], `field-report.${extension}`, {
          type: mime,
        });
        if (!audio.size) {
          if (mounted.current)
            setVoiceError('No audio was captured. Please try again or type the report.');
          return;
        }
        const form = new FormData();
        form.append('file', audio);
        form.append('language', 'auto');
        form.append('hint_text', description.slice(0, 260));
        if (mounted.current) setTranscribing(true);
        try {
          const response = await apiClient.post<{
            text?: string;
            error?: string;
            no_speech?: boolean;
          }>('/stt/transcribe', form, { timeout: 60_000 });
          const transcript = response.data.text?.trim();
          if (!transcript) throw new Error(response.data.error || 'No speech was recognized.');
          if (mounted.current) {
            bumpIdempotencyKey();
            setDescription((current) => [current.trim(), transcript].filter(Boolean).join('\n'));
          }
        } catch (error) {
          if (mounted.current)
            setVoiceError(
              getApiErrorMessage(
                error,
                'Voice report could not be transcribed. Type it instead.',
              ),
            );
        } finally {
          if (mounted.current) setTranscribing(false);
        }
      };
      activeRecorder.start();
      setRecording(true);
    } catch {
      recordingStream.current?.getTracks().forEach((track) => track.stop());
      recordingStream.current = null;
      setVoiceError('Microphone access was not available. You can type the field report instead.');
    }
  };

  const stopVoiceReport = () => {
    if (recorder.current?.state === 'recording') recorder.current.stop();
    else recordingStream.current?.getTracks().forEach((track) => track.stop());
  };

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError('');

    if (!afterPhoto) {
      setFormError('Please provide an after repair photo.');
      return;
    }
    if (!hasCitizenBeforePhoto && !beforePhoto) {
      setFormError(
        'Please provide a before repair photo because this grievance does not have a citizen photo.',
      );
      return;
    }

    const form = new FormData(event.currentTarget);
    form.delete('ticket_id');
    form.delete('before');
    form.delete('after');
    if (!form.get('task_id')) form.delete('task_id');

    form.set('capture_session_id', captureSessionIdRef.current);
    form.set('idempotency_key', idempotencyKeyRef.current);

    if (beforePhoto) {
      appendPhotoMetadata(form, 'before', beforePhoto);
    }
    appendPhotoMetadata(form, 'after', afterPhoto);

    // Backwards-compatible top-level GPS: prefer after photo GPS, then before photo GPS, then manual button.
    const afterHasGps =
      afterPhoto.meta !== null &&
      afterPhoto.meta.latitude !== null &&
      afterPhoto.meta.longitude !== null;
    const beforeMeta = beforePhoto?.meta ?? null;
    const beforeHasGps =
      beforeMeta !== null &&
      beforeMeta.latitude !== null &&
      beforeMeta.longitude !== null;

    if (afterHasGps && afterPhoto.meta) {
      appendIfPresent(form, 'latitude', afterPhoto.meta.latitude);
      appendIfPresent(form, 'longitude', afterPhoto.meta.longitude);
      appendIfPresent(form, 'accuracy_m', afterPhoto.meta.accuracyM);
    } else if (beforeHasGps && beforeMeta) {
      appendIfPresent(form, 'latitude', beforeMeta.latitude);
      appendIfPresent(form, 'longitude', beforeMeta.longitude);
      appendIfPresent(form, 'accuracy_m', beforeMeta.accuracyM);
    } else if (gps) {
      form.set('latitude', String(gps.latitude));
      form.set('longitude', String(gps.longitude));
      form.set('accuracy_m', String(gps.accuracy));
    }

    if (afterPhoto.meta?.capturedAt) {
      form.set('device_captured_at', afterPhoto.meta.capturedAt);
    }

    send.mutate(form);
  };

  return (
    <>
      <form className={`${cardClass} grid gap-3 md:grid-cols-2`} onSubmit={submit}>
        <label className="text-sm">
          Grievance ID
          <input
            name="ticket_id"
            required
            className={inputClass}
            value={ticketId}
            onChange={(e) => {
              bumpIdempotencyKey();
              const next = e.target.value;
              setTicketId(next);
              if (lookup && next.trim() !== lookup) {
                setLookup('');
              }
            }}
            onBlur={() => setLookup(ticketId.trim())}
          />
        </label>
        <label className="text-sm">
          Repair completion date
          <input
            name="completion_date"
            type="date"
            required
            className={inputClass}
            onChange={bumpIdempotencyKey}
          />
        </label>
        <label className="text-sm">
          Repair status
          <select
            name="repair_type"
            className={inputClass}
            defaultValue="PERMANENT"
            onChange={bumpIdempotencyKey}
          >
            <option value="PERMANENT">Permanent repair</option>
            <option value="TEMPORARY">Temporary repair</option>
          </select>
        </label>
        {tasks.length > 0 && (
          <label className="text-sm md:col-span-2">
            Which task is this evidence for?
            <select
              name="task_id"
              className={inputClass}
              defaultValue=""
              onChange={bumpIdempotencyKey}
            >
              <option value="">The grievance as a whole</option>
              {tasks.map((t) => (
                <option key={t.task_id} value={t.task_id}>
                  {t.title} ({t.department})
                </option>
              ))}
            </select>
          </label>
        )}

        {hasCitizenBeforePhoto && (
          <div className="rounded-[8px] border border-line bg-raised/40 p-3 text-sm md:col-span-2">
            <p className="font-medium">
              Citizen&apos;s before photo{complaintPhotos.length > 1 ? 's' : ''} (linked automatically)
            </p>
            <p className="mt-0.5 text-xs text-muted">
              Uploaded by citizen — attached automatically as the before baseline. Upload an officer
              before photo only if you also took one on arrival.
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {complaintPhotos.map((photo, index) => (
                <div key={photo.att_id} className="w-28">
                  <AuthImage
                    uri={photo.thumbnail_uri || photo.thumbnail_url || photo.file_uri}
                    alt={`Citizen before photo ${index + 1}`}
                    imgClassName="h-20 w-28 rounded-md border border-line object-cover"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="flex flex-col text-sm">
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="evidence-before-input">
              {hasCitizenBeforePhoto ? 'Before repair photo (optional)' : 'Before repair photo'}
            </label>
            <button
              type="button"
              className={`${buttonClass} inline-flex items-center gap-1.5 px-2.5 py-1 text-xs`}
              onClick={() => setActiveCamera('before')}
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Open guided camera
            </button>
          </div>
          {hasCitizenBeforePhoto && (
            <p className="mb-1 text-xs text-muted">
              Citizen&apos;s before photo is linked automatically as the baseline. Upload an officer
              before photo only if you also took one on arrival.
            </p>
          )}
          <input
            id="evidence-before-input"
            ref={beforeInputRef}
            name="before"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            capture="environment"
            required={!hasCitizenBeforePhoto && !beforePhoto}
            className={inputClass}
            onChange={(e) => handleManualFile('before', e.target.files?.[0])}
          />
          {beforePhoto && (
            <PhotoPreviewChip photo={beforePhoto} onClear={() => updatePhoto('before', null)} />
          )}
        </div>

        <div className="flex flex-col text-sm">
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="evidence-after-input">After repair photo</label>
            <button
              type="button"
              className={`${buttonClass} inline-flex items-center gap-1.5 px-2.5 py-1 text-xs`}
              onClick={() => setActiveCamera('after')}
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Open guided camera
            </button>
          </div>
          <input
            id="evidence-after-input"
            ref={afterInputRef}
            name="after"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            capture="environment"
            required={!afterPhoto}
            className={inputClass}
            onChange={(e) => handleManualFile('after', e.target.files?.[0])}
          />
          {afterPhoto && (
            <PhotoPreviewChip photo={afterPhoto} onClear={() => updatePhoto('after', null)} />
          )}
        </div>

        <label className="text-sm">
          More photos (optional, up to 4)
          <input
            name="additional"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            className={inputClass}
            onChange={bumpIdempotencyKey}
          />
        </label>
        <label className="text-sm">
          Remarks (optional)
          <input name="remarks" maxLength={500} className={inputClass} onChange={bumpIdempotencyKey} />
        </label>
        <label className="text-sm md:col-span-2">
          What was repaired
          <textarea
            name="description"
            required
            minLength={5}
            maxLength={1000}
            className={inputClass}
            value={description}
            onChange={(event) => {
              bumpIdempotencyKey();
              setDescription(event.target.value);
            }}
          />
        </label>
        <div className="md:col-span-2 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={buttonClass}
            disabled={transcribing || send.isPending}
            onClick={() => void (recording ? stopVoiceReport() : startVoiceReport())}
          >
            {recording ? 'Stop voice report' : transcribing ? 'Transcribing…' : 'Record voice report'}
          </button>
          <span className="text-sm opacity-70">
            Review and edit the transcript before submitting. Audio is used for transcription, not
            attached as evidence.
          </span>
          {voiceError && <ErrorNote message={voiceError} />}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={buttonClass} onClick={locate}>
            Add my current location
          </button>
          <span className="text-sm opacity-70">{gpsNote}</span>
        </div>
        <div className="md:col-span-2">
          <button
            type="submit"
            className={`${buttonClass} border-blue-500 bg-blue-500/10`}
            disabled={send.isPending}
          >
            {send.isPending ? 'Uploading and checking…' : 'Submit field evidence'}
          </button>
          <p className="mt-1 text-sm opacity-70">
            The photos are checked automatically and then sent to a reviewer. A temporary repair
            stays open until permanent repair evidence is approved.
          </p>
          {formError && <ErrorNote message={formError} />}
          {send.error && (
            <ErrorNote message={getApiErrorMessage(send.error, 'The evidence was not submitted')} />
          )}
        </div>
      </form>

      {activeCamera && (
        <GuidedCameraCapture
          role={activeCamera}
          captureSessionId={captureSessionIdRef.current}
          referencePhotoUrl={
            activeCamera === 'after'
              ? beforePhoto?.previewUrl || complaintPhotos[0]?.file_uri || null
              : null
          }
          referenceOrientation={
            activeCamera === 'after' && beforePhoto?.meta
              ? {
                  headingDeg: beforePhoto.meta.headingDeg,
                  pitchDeg: beforePhoto.meta.pitchDeg,
                  rollDeg: beforePhoto.meta.rollDeg,
                }
              : null
          }
          onCapture={(captured) => handleCameraCapture(activeCamera, captured)}
          onClose={() => setActiveCamera(null)}
        />
      )}
    </>
  );
};
