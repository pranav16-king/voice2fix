import { useState } from 'react';
import { Activity, Bot, Clock, History, UserRound, Users } from 'lucide-react';
import { Tr } from '../../../i18n/TranslatorProvider';
import { ActorBadge, Button } from '../../../components/ui/Primitives';
import { formatPercent } from '../../../utils/formatters';
import type { TimelineEvent } from '../../../api/types';
import { Facts, Metrics, Panel } from './shared';
import { humanize, when, type CaseRecord } from './model';

const filters: Record<string, (e: TimelineEvent) => boolean> = {
  'All events': () => true,
  Citizen: (e) => e.actor === 'CITIZEN',
  'AI system': (e) => e.actor === 'AI_SYSTEM',
  Officer: (e) => e.actor === 'HUMAN' || e.actor === 'DEPARTMENT',
  Policy: (e) => e.event_type.includes('POLICY') || !!e.rule_applied,
  'Status changes': (e) => !!e.status_to && e.status_from !== e.status_to,
  Evidence: (e) => /PHOTO|IMAGE|EVIDENCE|ATTACH/.test(e.event_type),
  'Tool actions': (e) => /TOOL|WEBHOOK|NOTIF/.test(e.event_type),
};
const pageSize = 12;
export default function Timeline({ c }: { c: CaseRecord }) {
  const [filter, setFilter] = useState('All events');
  const [page, go] = useState(0);
  const events = c.timeline.filter(filters[filter]);
  const pages = Math.ceil(events.length / pageSize);
  const index = Math.max(0, Math.min(page, pages - 1));
  return (
    <>
      <Metrics
        items={[
          [History, 'Total events', c.timeline.length],
          [Activity, 'Current status', humanize(c.status)],
          [Users, 'Last actor', humanize(c.last_actor)],
          [Clock, 'Last recorded event', when(c.timeline.at(-1)?.created_at)],
        ]}
      />
      <Panel title="Case timeline" icon={History}>
        <div className="case-buttons">
          {Object.entries(filters).map(([key, test]) => (
            <button
              type="button"
              className="case-link"
              key={key}
              aria-pressed={key === filter}
              onClick={() => {
                setFilter(key);
                go(0);
              }}
            >
              <Tr text={key} /> ({c.timeline.filter(test).length})
            </button>
          ))}
        </div>
        {!events.length && (
          <small>
            <Tr text="No events for this filter" />
          </small>
        )}
        <div className="case-events">
          {events.slice(index * pageSize, (index + 1) * pageSize).map((e) => (
            <details key={e.event_id}>
              <summary>
                <span>{e.actor === 'AI_SYSTEM' ? <Bot /> : <UserRound />}</span>
                <div>
                  <h3>
                    {humanize(e.event_type)} <ActorBadge actor={e.actor} />
                    {e.rule_applied && <code>{e.rule_applied}</code>}
                  </h3>
                  <small>
                    {when(e.created_at)} {e.status_to && ' · ' + humanize(e.status_to)}
                  </small>
                  <p>{e.reasoning}</p>
                </div>
              </summary>
              <Facts
                rows={[
                  ['Event ID', e.event_id],
                  ['Actor ID', e.actor_id],
                  ['Actor role', e.actor_role],
                  ['Previous state', humanize(e.status_from)],
                  ['New state', humanize(e.status_to)],
                  ['Model', e.model],
                  ['Confidence', formatPercent(e.confidence)],
                  ['Trace ID', e.trace_id],
                ]}
              />
            </details>
          ))}
        </div>
        {pages > 1 && (
          <div className="case-buttons">
            <Button disabled={!index} size="sm" variant="secondary" onClick={() => go(index - 1)}>
              Previous
            </Button>
            {index + 1} / {pages}
            <Button size="sm" variant="secondary" disabled={index + 1 >= pages} onClick={() => go(index + 1)}>
              Next
            </Button>
          </div>
        )}
      </Panel>
    </>
  );
}
