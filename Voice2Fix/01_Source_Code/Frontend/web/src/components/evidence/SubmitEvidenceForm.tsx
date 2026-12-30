import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { buttonClass, cardClass, ErrorNote, inputClass } from './shared';

export const SubmitEvidenceForm: React.FC<{ onDone: (ticketId: string) => void }> = ({ onDone }) => {
  const client = useQueryClient();
  const [ticketId, setTicketId] = useState('');
  const [gps, setGps] = useState<{ latitude: number; longitude: number; accuracy: number } | null>(null);
  const [gpsNote, setGpsNote] = useState('Location not added.');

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
        <textarea name="description" required minLength={5} maxLength={1000} className={inputClass} />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={buttonClass} onClick={locate}>Add my current location</button>
        <span className="text-sm opacity-70">{gpsNote}</span>
      </div>
      <div className="md:col-span-2">
        <button type="submit" className={`${buttonClass} border-blue-500 bg-blue-500/10`} disabled={send.isPending}>
          {send.isPending ? 'Uploading and checking…' : 'Submit field evidence'}
        </button>
        <p className="mt-1 text-sm opacity-70">The photos are checked automatically and then sent to a reviewer. The grievance is not closed by this.</p>
        {send.error && <ErrorNote message={getApiErrorMessage(send.error, 'The evidence was not submitted')} />}
      </div>
    </form>
  );
};
