import { useState } from 'react';
import { Activity, Bot, Clock, History, Lightbulb, Play, UserRound, Users } from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../../api/client';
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
  const [replay, setReplay] = useState<{
    replay_complete: boolean; snapshot_chain_valid: boolean; history_note?: string | null;
    snapshots: Array<{ version: number; at: string; actor_id: string; snapshot_hash: string; state: { tasks: Array<{ task_id: string; title: string; status: string }> } }>;
  } | null>(null);
  const [copilot, setCopilot] = useState<{
    summary: string; explanation: string; next_actions: Array<{ priority: string; task_id: string; action: string; reason: string }>;
  } | null>(null);
  const [toolError, setToolError] = useState('');
  const [loading, setLoading] = useState<'replay' | 'copilot' | null>(null);
  const loadTool = async (tool: 'replay' | 'copilot') => {
    setLoading(tool);
    setToolError('');
    try {
      const { data } = await apiClient.get(`/grievances/${encodeURIComponent(c.ticket_id)}/${tool}`);
      if (tool === 'replay') setReplay(data);
      else setCopilot(data);
    } catch (error) {
      setToolError(getApiErrorMessage(error, `Could not load ${tool}`));
    } finally {
      setLoading(null);
    }
  };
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
        <div className="case-buttons" aria-label="Staff case tools">
          <Button size="sm" variant="secondary" loading={loading === 'replay'} onClick={() => void loadTool('replay')} icon={<Play aria-hidden="true" />}>
            Replay workflow
          </Button>
          <Button size="sm" variant="secondary" loading={loading === 'copilot'} onClick={() => void loadTool('copilot')} icon={<Lightbulb aria-hidden="true" />}>
            Officer copilot
          </Button>
        </div>
        {toolError && <p role="alert" className="text-block">{toolError}</p>}
        {replay && (
          <section className="case-copy" aria-label="Grievance workflow replay">
            <h3>Workflow replay · {replay.replay_complete ? 'complete' : 'partial'}</h3>
            <p role="status">Snapshot chain: {replay.snapshot_chain_valid ? 'valid' : 'integrity check failed'}. {replay.history_note}</p>
            {replay.snapshots.map((snapshot) => (
              <details key={snapshot.version}>
                <summary>Version {snapshot.version} · {when(snapshot.at)} · {snapshot.state.tasks.length} task(s)</summary>
                <Facts rows={[
                  ['Recorded by', snapshot.actor_id],
                  ['Snapshot hash', snapshot.snapshot_hash],
                  ...snapshot.state.tasks.map((task) => [task.title, humanize(task.status)] as [string, string]),
                ]} />
              </details>
            ))}
          </section>
        )}
        {copilot && (
          <section className="case-copy" aria-label="Officer copilot recommendations">
            <h3>Officer copilot · review suggestions</h3>
            <p>{copilot.summary}</p>
            {!copilot.next_actions.length ? <small>No immediate task action is suggested from the recorded workflow.</small> : copilot.next_actions.map((item, itemIndex) => (
              <div key={`${item.task_id}-${itemIndex}`}>
                <strong>{item.priority} · {item.task_id}</strong>
                <p>{item.action}</p>
                <small>{item.reason}</small>
              </div>
            ))}
            <small>{copilot.explanation}</small>
          </section>
        )}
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
