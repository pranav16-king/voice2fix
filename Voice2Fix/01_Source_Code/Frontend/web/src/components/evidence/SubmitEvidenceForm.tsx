import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { buttonClass, cardClass, ErrorNote, inputClass } from './shared';

export const SubmitEvidenceForm: React.FC<{ onDone: (ticketId: string) => void }> = ({ onDone }) => {
  const client = useQueryClient();
  const [ticketId, setTicketId] = useState('');
  const [gps, setGps] = useState<{ latitude: number; longitude: number; accuracy: number } | null>(null);
  const [gpsNote, setGpsNote] = useState('Location not added.');
  const [description, setDescription] = useState('');
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceError, setVoiceError] = useState('');
  const recorder = useRef<MediaRecorder | null>(null);
  const recordingStream = useRef<MediaStream | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === 'recording') recorder.current.stop();
      recordingStream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const [lookup, setLookup] = useState('');
  const tasks = useQuery({
    queryKey: ['evidence-tasks', lookup],
    enabled: lookup !== '',
    retry: false,
    queryFn: async () => (await apiClient.get<{ tasks?: Array<{ task_id: string; title: string; department: string }> }>(
      `/grievances/${encodeURIComponent(lookup)}/evidence`)).data.tasks ?? [],
  });

  const send = useMutation({
    mutationFn: async (form: FormData) =>
      apiClient.post(`/grievances/${encodeURIComponent(ticketId.trim())}/evidence`, form, {
        headers: { 'Content-Type': 'multipart/form-data' }, timeout: 90_000,
      }),
    onSuccess: () => {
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
        setGps({ latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy });
        setGpsNote(`Location added (accurate to about ${Math.round(coords.accuracy)} m).`);
      },
      () => setGpsNote('Location was not shared. You can still submit.'),
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  const startVoiceReport = async () => {
    setVoiceError('');
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setVoiceError('Voice recording is not available in this browser. You can type the field report instead.');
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
        const audio = new File([new Blob(chunks, { type: mime })], `field-report.${extension}`, { type: mime });
        if (!audio.size) {
          if (mounted.current) setVoiceError('No audio was captured. Please try again or type the report.');
          return;
        }
        const form = new FormData();
        form.append('file', audio);
        form.append('language', 'auto');
        form.append('hint_text', description.slice(0, 260));
        if (mounted.current) setTranscribing(true);
        try {
          const response = await apiClient.post<{ text?: string; error?: string; no_speech?: boolean }>(
            '/stt/transcribe', form, { timeout: 60_000 },
          );
          const transcript = response.data.text?.trim();
          if (!transcript) throw new Error(response.data.error || 'No speech was recognized.');
          if (mounted.current) setDescription((current) => [current.trim(), transcript].filter(Boolean).join('\n'));
        } catch (error) {
          if (mounted.current) setVoiceError(getApiErrorMessage(error, 'Voice report could not be transcribed. Type it instead.'));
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
    const form = new FormData(event.currentTarget);
    form.delete('ticket_id');
    if (!form.get('task_id')) form.delete('task_id');
    if (gps) {
      form.set('latitude', String(gps.latitude));
      form.set('longitude', String(gps.longitude));
      form.set('accuracy_m', String(gps.accuracy));
    }
    send.mutate(form);
  };

  return (
    <form className={`${cardClass} grid gap-3 md:grid-cols-2`} onSubmit={submit}>
      <label className="text-sm">Grievance ID
        <input name="ticket_id" required className={inputClass} value={ticketId} onChange={(e) => setTicketId(e.target.value)} onBlur={() => setLookup(ticketId.trim())} />
      </label>
      <label className="text-sm">Repair completion date
        <input name="completion_date" type="date" required className={inputClass} />
      </label>
      <label className="text-sm">Repair status
        <select name="repair_type" className={inputClass} defaultValue="PERMANENT">
          <option value="PERMANENT">Permanent repair</option>
          <option value="TEMPORARY">Temporary repair</option>
        </select>
      </label>
      {(tasks.data?.length ?? 0) > 0 && (
        <label className="text-sm md:col-span-2">Which task is this evidence for?
          <select name="task_id" className={inputClass} defaultValue="">
            <option value="">The grievance as a whole</option>
            {tasks.data?.map((t) => <option key={t.task_id} value={t.task_id}>{t.title} ({t.department})</option>)}
          </select>
        </label>
      )}
      <label className="text-sm">Before repair photo
        <input name="before" type="file" accept="image/jpeg,image/png,image/webp" capture="environment" required className={inputClass} />
      </label>
      <label className="text-sm">After repair photo
        <input name="after" type="file" accept="image/jpeg,image/png,image/webp" capture="environment" required className={inputClass} />
      </label>
      <label className="text-sm">More photos (optional, up to 4)
        <input name="additional" type="file" accept="image/jpeg,image/png,image/webp" multiple className={inputClass} />
      </label>
      <label className="text-sm">Remarks (optional)
        <input name="remarks" maxLength={500} className={inputClass} />
      </label>
      <label className="text-sm md:col-span-2">What was repaired
        <textarea name="description" required minLength={5} maxLength={1000} className={inputClass}
          value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>
      <div className="md:col-span-2 flex flex-wrap items-center gap-2">
        <button type="button" className={buttonClass} disabled={transcribing || send.isPending}
          onClick={() => void (recording ? stopVoiceReport() : startVoiceReport())}>
          {recording ? 'Stop voice report' : transcribing ? 'Transcribing…' : 'Record voice report'}
        </button>
        <span className="text-sm opacity-70">Review and edit the transcript before submitting. Audio is used for transcription, not attached as evidence.</span>
        {voiceError && <ErrorNote message={voiceError} />}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={buttonClass} onClick={locate}>Add my current location</button>
        <span className="text-sm opacity-70">{gpsNote}</span>
      </div>
      <div className="md:col-span-2">
        <button type="submit" className={`${buttonClass} border-blue-500 bg-blue-500/10`} disabled={send.isPending}>
          {send.isPending ? 'Uploading and checking…' : 'Submit field evidence'}
        </button>
        <p className="mt-1 text-sm opacity-70">The photos are checked automatically and then sent to a reviewer. A temporary repair stays open until permanent repair evidence is approved.</p>
        {send.error && <ErrorNote message={getApiErrorMessage(send.error, 'The evidence was not submitted')} />}
      </div>
    </form>
  );
};
