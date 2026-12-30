import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { ShieldAlert } from 'lucide-react';
import { apiClient } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';

export interface SecurityFinding {
  event_id: string;
  detected_at: string | null;
  source: string;
  categories: string[];
  risk_level: string;
  blocked_actions: string[];
  reasons: string[];
  genuine_grievance_processed: boolean;
}

const plain = (code: string) => code.replace(/^TOOL_DENIED:/, 'denied ').replace(/_/g, ' ').toLowerCase();

/** Officer-only note about suspicious input on a case. Renders nothing for clean cases. */
export const SecurityNotice: React.FC<{ ticketId: string }> = ({ ticketId }) => {
  const { user } = useAuthStore();
  const { data } = useQuery({
    queryKey: ['case-security', ticketId, user?.id],
    queryFn: async () =>
      (await apiClient.get<{ events: SecurityFinding[] }>(`/grievances/${encodeURIComponent(ticketId)}/security`)).data,
    retry: false,
  });
  const events = data?.events;
  if (!Array.isArray(events) || events.length === 0) return null;

  return (
    <section role="status" className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-4 text-sm">
      <h3 className="flex items-center gap-2 font-semibold">
        <ShieldAlert className="h-4 w-4" aria-hidden />
        <Tr text="Suspicious input detected" />
      </h3>
      {events.map((e) => (
        <dl key={e.event_id} className="mt-3 grid gap-1">
          <div><dt className="inline font-medium"><Tr text="Risk" />: </dt><dd className="inline">{e.risk_level} · {e.categories.map(plain).join(', ')}</dd></div>
          <div><dt className="inline font-medium"><Tr text="Blocked" />: </dt><dd className="inline">{e.blocked_actions.map(plain).join(', ') || '—'}</dd></div>
          <div><dt className="inline font-medium"><Tr text="Why" />: </dt><dd className="inline">{e.reasons.join(' ')}</dd></div>
          <div><dt className="inline font-medium"><Tr text="Genuine complaint" />: </dt><dd className="inline">{e.genuine_grievance_processed ? <Tr text="processed normally" /> : <Tr text="none found" />}</dd></div>
          <div className="text-xs opacity-70">{e.detected_at ? formatIstShort(e.detected_at) : ''} · {e.source}</div>
        </dl>
      ))}
    </section>
  );
};
