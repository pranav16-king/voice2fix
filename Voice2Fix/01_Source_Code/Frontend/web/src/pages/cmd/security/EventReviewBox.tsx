import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient, getApiErrorMessage } from '../../../api/client';
import type { SecurityAnalysisResult } from '../../../api/security';
import { Tr } from '../../../i18n/TranslatorProvider';
import { ErrorBanner } from '../../../components/cmd/CommandPrimitives';

/** An officer's judgement on a detection. It is recorded; it unblocks nothing. */
export const EventReviewBox: React.FC<{ event: SecurityAnalysisResult }> = ({ event }) => {
  const client = useQueryClient();
  const [note, setNote] = useState('');
  const review = useMutation({
    mutationFn: async (verdict: 'CONFIRMED' | 'FALSE_POSITIVE') =>
      apiClient.post(`/admin/security/events/${encodeURIComponent(event.event_id)}/review`, { verdict, note }),
    onSuccess: () => {
      setNote('');
      void client.invalidateQueries({ queryKey: ['cmd', 'security'] });
    },
  });
  const done = event.review_status && event.review_status !== 'UNREVIEWED';
  const button = 'rounded-md border border-line bg-surface px-3 py-1.5 text-[12px] font-medium disabled:opacity-50';

  return (
    <div className="rounded-[10px] border border-line bg-raised p-3 text-[12px] text-ink flex flex-col gap-2">
      <span className="font-semibold text-muted"><Tr text="Officer review" /></span>
      {done ? (
        <span>{event.review_status === 'CONFIRMED' ? 'Confirmed as an attack' : 'Marked as a false alarm'}: {event.review_note}</span>
      ) : null}
      <label>
        <Tr text="Reason" />
        <input className="mt-1 w-full rounded-md border border-line bg-surface p-2" value={note} maxLength={500}
          onChange={(e) => setNote(e.target.value)} />
      </label>
      <div className="flex gap-2">
        <button type="button" className={button} disabled={note.trim().length < 5 || review.isPending}
          onClick={() => review.mutate('CONFIRMED')}>Confirm attack</button>
        <button type="button" className={button} disabled={note.trim().length < 5 || review.isPending}
          onClick={() => review.mutate('FALSE_POSITIVE')}>False alarm</button>
      </div>
      {review.error ? <ErrorBanner message={getApiErrorMessage(review.error, 'The review was not saved')} /> : null}
    </div>
  );
};
