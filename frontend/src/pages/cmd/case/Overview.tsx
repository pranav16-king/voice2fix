import { Link } from 'react-router-dom';
import {
  Activity,
  BookOpen,
  Camera,
  ClipboardList,
  FileText,
  ShieldCheck,
  UserRound,
} from 'lucide-react';
import { Tr } from '../../../i18n/TranslatorProvider';
import { UnverifiedAiBadge } from '../../../components/ui/Primitives';
import { formatPercent } from '../../../utils/formatters';
import { decision, documents, humanize, photos, urlFor, when, type CaseRecord } from './model';
import { Facts, Panel } from './shared';

export function Overview({ c, sla }: { c: CaseRecord; sla: string }) {
  const p = c.policy_decision;
  const target = (tab: string) => urlFor(c.ticket_id, tab);
  const recent = c.timeline.slice(-3).reverse();

  const durationText = c.issue_duration?.display || c.duration_text || null;
  const affectedText =
    c.affected_people?.display ||
    (c.affected_households != null && String(c.affected_households).trim() !== ''
      ? `${c.affected_households} ${c.affected_households_unit || 'households'}`
      : c.affected_scope || null);

  const infoRows: [string, string | null | undefined][] = [
    ['Department', c.department],
    [
      c.assignee_id ? 'Assignee' : 'Default assignee',
      c.assignee_id || c.master_row?.default_assignee,
    ],
    ['Location', c.location],
    ...(durationText ? ([['Duration', durationText]] as [string, string][]) : []),
    ...(affectedText ? ([['People affected', affectedText]] as [string, string][]) : []),
    [
      'SLA target',
      c.sla_days != null ? `${c.sla_days} ${c.sla_days === 1 ? 'day' : 'days'}` : null,
    ],
    ['Submitted', when(c.created_at)],
    ['Last updated', when(c.updated_at)],
  ];

  const related = [
    [BookOpen, 'Past cases', c.rag_evidence.precedents.length, 'past-cases'],
    [Camera, 'Photographs', `${photos(c).count} / 2`, 'evidence'],
    [FileText, 'Documents', documents(c).length, 'evidence'],
    [Activity, 'Timeline events', c.timeline.length, 'timeline'],
  ] as const;

  const isRiskyPriority = c.priority_score != null && c.priority_score >= 60;
  const isOverdue = sla.startsWith('Overdue');
  const isHumanDecision = Boolean(p?.decision?.includes('HUMAN'));
  const next = c.next_action;
  const waiting = next?.waiting_seconds == null
    ? '—'
    : next.waiting_seconds < 3600
      ? `${Math.floor(next.waiting_seconds / 60)} min`
      : next.waiting_seconds < 86400
        ? `${Math.floor(next.waiting_seconds / 3600)} hr`
        : `${Math.floor(next.waiting_seconds / 86400)} days`;

  return (
    <div className="case-overview-minimal">
      {/* Compact single-row summary strip (replaces 4 large KPI cards) */}
      <div className="case-summary-strip" role="region" aria-label="Case summary">
        <div data-tone={isRiskyPriority ? 'risk' : 'plain'}>
          <span>
            <Tr text="Priority" />
          </span>
          <strong>{c.priority_score != null ? `${c.priority_score} / 100` : '—'}</strong>
        </div>
        <div data-tone={isOverdue ? 'risk' : 'plain'}>
          <span>
            <Tr text="SLA status" />
          </span>
          <strong>{sla}</strong>
        </div>
        <div data-tone={isHumanDecision ? 'warn' : 'plain'}>
          <span>
            <Tr text="Decision" />
          </span>
          <strong>{decision(c)}</strong>
        </div>
        <div data-tone="plain">
          <span>
            <Tr text="Confidence" />
          </span>
          <strong>{formatPercent(p?.confidence?.final)}</strong>
        </div>
      </div>

      {/* Minimal 2-column government officer layout */}
      <div className="case-officer-grid">
        <div className="case-stack">
          <Panel
            icon={UserRound}
            title="Citizen issue"
            action={c.citizen_pseudonym ? <small>{c.citizen_pseudonym}</small> : undefined}
          >
            <div className="case-copy">
              <h3>
                <Tr text="Original submission" />
                {c.language ? <small>{c.language.toUpperCase()}</small> : null}
              </h3>
              <blockquote>{c.description_original || '—'}</blockquote>
            </div>
            {c.corrected_description && (
              <div className="case-copy">
                <h3>
                  <Tr text="Corrected submission" />
                </h3>
                <p>{c.corrected_description}</p>
              </div>
            )}
            {c.description_en &&
              c.description_en !== c.description_original &&
              c.description_en !== c.summary_en && (
                <div className="case-copy">
                  <h3>
                    <Tr text="English working translation" />
                  </h3>
                  <p>{c.description_en}</p>
                </div>
              )}
            <div className="case-copy">
              <h3>
                <Tr text="AI summary" /> <UnverifiedAiBadge />
              </h3>
              <p>{c.summary_en || '—'}</p>
            </div>
          </Panel>

          <Panel
            icon={ShieldCheck}
            title="Recommendation"
            action={
              <Link className="case-textlink" to={target('ai-analysis')}>
                <Tr text="View full AI analysis" /> →
              </Link>
            }
          >
            {p?.rule_applied && (
              <div className="case-rule-meta">
                <small>
                  <Tr text="Applied rule" />
                </small>
                <strong>{p.rule_applied}</strong>
              </div>
            )}
            <p className="case-decision-note">
              {p?.reasoning || p?.rule_text || <Tr text="No decision rationale recorded." />}
            </p>
          </Panel>
        </div>

        <div className="case-stack">
          <Panel icon={ClipboardList} title="Case details">
            <Facts rows={infoRows} />
          </Panel>

          <Panel icon={ClipboardList} title="Current responsibility and next action">
            {next ? (
              <>
                <Facts
                  rows={[
                    ['Accountable owner', next.accountable_owner],
                    ['Current department', next.current_department],
                    ['Pending action', next.pending_action],
                    ['Next authority', next.next_authority],
                    ['Waiting since last update', waiting],
                    ['Policy deadline', next.deadline ? when(next.deadline) : 'Not recorded'],
                    ['SLA state', next.overdue ? 'Overdue' : 'Within deadline'],
                    ['Blocked dependencies', String(next.blocked_dependency_count ?? 0)],
                    ['Policy version', next.policy_version],
                  ]}
                />
                <p className="case-decision-note">{next.reason}</p>
              </>
            ) : (
              <small>Next action data is unavailable for this case.</small>
            )}
          </Panel>

          <Panel
            icon={Activity}
            title="Recent activity"
            action={
              <Link className="case-textlink" to={target('timeline')}>
                <Tr text="View full timeline" /> →
              </Link>
            }
          >
            {!recent.length ? (
              <small>
                <Tr text="No recorded events" />
              </small>
            ) : (
              <div className="case-activity-list">
                {recent.map((e) => (
                  <div className="case-activity" key={e.event_id}>
                    <span />
                    <b>{humanize(e.event_type)}</b>
                    <small>{when(e.created_at)}</small>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>

      {/* Slim bottom quick-jump strip + RAG evidence disclaimer */}
      <div className="case-related-shell">
        <div className="case-related-strip">
          {related.map(([Icon, label, count, tab]) => (
            <Link key={label} to={target(tab)}>
              <Icon />
              <span>
                <Tr text={label} />
              </span>
              <strong>{count}</strong>
            </Link>
          ))}
        </div>
        {c.rag_evidence.disclaimer && <small>{c.rag_evidence.disclaimer}</small>}
      </div>
    </div>
  );
}
