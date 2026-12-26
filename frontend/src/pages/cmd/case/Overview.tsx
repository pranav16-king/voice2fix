import { Link } from 'react-router-dom';
import {
  Activity,
  BadgeCheck,
  BookOpen,
  BrainCircuit,
  Camera,
  ClipboardList,
  Clock3,
  FileText,
  Gauge,
  Gavel,
  Link2,
  ShieldCheck,
  UserRound,
} from 'lucide-react';
import { Tr } from '../../../i18n/TranslatorProvider';
import { UnverifiedAiBadge } from '../../../components/ui/Primitives';
import { formatConfidence, formatPercent } from '../../../utils/formatters';
import { decision, documents, eligibility, humanize, photos, urlFor, when, type CaseRecord } from './model';
import { Facts, Metrics, Panel } from './shared';

export function Overview({ c, sla }: { c: CaseRecord; sla: string }) {
  const p = c.policy_decision;
  const target = (tab: string) => urlFor(c.ticket_id, tab);
  const recent = c.timeline.slice(-3).reverse();
  const related = [
    [BookOpen, 'Past cases', c.rag_evidence.precedents.length, 'past-cases'],
    [Camera, 'Photographs', photos(c).count + ' / 2', 'evidence'],
    [FileText, 'Documents', documents(c).length, 'evidence'],
    [Activity, 'Timeline events', c.timeline.length, 'timeline'],
  ] as const;
  return (
    <>
      <Metrics
        items={[
          [
            Gauge,
            'Priority score',
            c.priority_score != null ? c.priority_score + ' / 100' : '—',
            c.priority_score >= 60 ? 'risk' : 'plain',
          ],
          [BrainCircuit, 'Policy confidence · estimate', formatPercent(p?.confidence?.final)],
          [Clock3, 'SLA status', sla, sla.startsWith('Overdue') ? 'risk' : 'plain'],
          [Gavel, 'Policy decision', decision(c), p?.decision?.includes('HUMAN') ? 'warn' : 'plain'],
        ]}
      />
      <div className="case-three">
        <Panel icon={UserRound} title="Citizen issue" action={<small>{c.citizen_pseudonym}</small>}>
          <div className="case-copy">
            <h3>
              <Tr text="Original submission" /> · {c.language?.toUpperCase()}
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
        <Panel icon={ClipboardList} title="Case information">
          <Facts
            rows={[
              ['Category', c.category],
              ['Subcategory', c.subcategory],
              ['Category ID', c.category_id],
              ['Department', c.department],
              [
                c.assignee_id ? 'Assignee' : 'Default assignee',
                c.assignee_id || c.master_row?.default_assignee,
              ],
              ['Location', c.location],
              [
                'Issue Duration',
                c.issue_duration?.display || c.duration_text || null,
              ],
              [
                'People Affected',
                c.affected_people?.display ||
                  (c.affected_households != null && String(c.affected_households).trim() !== ''
                    ? `Not specified (${c.affected_households} ${c.affected_households_unit || 'households'} reported)`
                    : c.affected_scope || null),
              ],
              [
                'Configured SLA',
                c.sla_days != null ? c.sla_days + (c.sla_days === 1 ? ' day' : ' days') : null,
              ],
              ['Submitted', when(c.created_at)],
              ['Last updated', when(c.updated_at)],
            ]}
          />
        </Panel>
        <Panel icon={ShieldCheck} title="Policy summary" ai>
          <Facts
            rows={[
              ['Applied rule', p?.rule_applied],
              ['Decision', decision(c)],
              ['Sensitive', c.sensitive ? 'Yes' : 'No'],
              ['Identity hiding', c.identity_hiding ? 'Yes' : 'No'],
              ['Auto-resolution', eligibility(c)],
              ['Issue severity', c.severity ? humanize(c.severity) : null],
              ['Safety risk', c.safety_risk ? humanize(c.safety_risk) : null],
              ['Intake confidence', formatConfidence(p?.confidence?.intake)],
              ['Category check', formatConfidence(p?.confidence?.category_match)],
              ['RAG support', formatConfidence(p?.confidence?.rag)],
              ['Final confidence', formatConfidence(p?.confidence?.final)],
            ]}
          />
          {(p?.reasoning || p?.rule_text) && (
            <div className="case-rationale">
              <h3>
                <BadgeCheck />
                <Tr text="Decision rationale" />
              </h3>
              <p>{p.reasoning || p.rule_text}</p>
            </div>
          )}
        </Panel>
      </div>
      <div className="case-two">
        <Panel icon={Link2} title="Evidence & related data">
          <div className="case-related">
            {related.map(([Icon, label, count, tab]) => (
              <Link key={label} to={target(tab)}>
                <Icon />
                <span>
                  <Tr text={label} />
                </span>
                <strong>{count}</strong>
                <small>
                  <Tr text="View" /> →
                </small>
              </Link>
            ))}
          </div>
          {c.rag_evidence.disclaimer && <small>{c.rag_evidence.disclaimer}</small>}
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
          {!recent.length && (
            <small>
              <Tr text="No recorded events" />
            </small>
          )}
          {recent.map((e) => (
            <div className="case-activity" key={e.event_id}>
              <span />
              <b>{humanize(e.event_type)}</b>
              <small>{when(e.created_at)}</small>
            </div>
          ))}
        </Panel>
      </div>
    </>
  );
}
