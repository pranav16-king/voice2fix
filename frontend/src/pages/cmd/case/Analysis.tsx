import { useQuery } from '@tanstack/react-query';
import {
  Sparkles,
  Activity,
  BrainCircuit,
  ClipboardList,
  Gauge,
  GitBranch,
  Layers,
  Radar,
  ShieldCheck,
} from 'lucide-react';
import { apiClient } from '../../../api/client';
import type { IncidentCluster, TraceDirectoryItem, TraceSpanNode } from '../../../api/types';
import { Button, SkeletonCard } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatConfidence, formatPercent } from '../../../utils/formatters';
import { decision, eligibility, humanize, when, type CaseRecord } from './model';
import { Facts, Panel, TraceLink } from './shared';

type Scope = readonly unknown[];
type Span = TraceSpanNode & {
  input_summary?: string;
  output_summary?: string;
  status?: string;
  token_usage?: number;
};
type Risk = {
  risk?: number;
  band?: string;
  basis_text?: string;
  explanation?: string;
  model?: string;
  data_confidence?: number;
  estimated_delay_days?: number;
  low_data?: boolean;
  multipliers?: { signal: string; factor: number; reason: string }[];
};

type Preview = NonNullable<CaseRecord['policy_decision']> & {
  ticket_id: string;
  priority?: { score?: number; band?: string };
};

function PolicyPreview({ c, scope }: { c: CaseRecord; scope: Scope }) {
  const preview = useQuery({
    queryKey: [...scope, 'policy-preview', c.updated_at, c.policy_decision?.decision_id],
    enabled: false,
    retry: false,
    gcTime: 0,
    queryFn: async ({ signal }) => {
      // The evaluation API persists when config_override is absent or null.
      // An empty override uses the configured rules without updating this ticket.
      const { data } = await apiClient.post<Preview>(
        '/policy/evaluate/' + encodeURIComponent(c.ticket_id),
        { config_override: {} },
        { signal, timeout: 90000 },
      );
      if (data?.ticket_id !== c.ticket_id || !data.decision) throw new Error('No analysis returned');
      return data;
    },
  });
  const result = preview.data;
  return (
    <section className="case-panel">
      <div className="case-top">
        <div>
          <h2>
            <Sparkles />
            <Tr text="Policy preview" />
          </h2>
          <small>
            <Tr text="Check current policy and similar cases without changing the recorded decision or assignment." />
          </small>
        </div>
        <Button
          size="sm"
          loading={preview.isFetching}
          icon={<BrainCircuit />}
          onClick={() => void preview.refetch()}
        >
          <Tr text="Run AI Analysis" />
        </Button>
      </div>
      {preview.isFetching ? (
        <small role="status">
          <Tr text="Retrieving past cases and checking policy…" />
        </small>
      ) : preview.error ? (
        <p role="alert" className="text-block">
          <Tr text="Analysis unavailable. Try again. The recorded decision is unchanged." />
        </p>
      ) : (
        result && (
          <div className="case-two" aria-live="polite">
            <Facts
              rows={[
                ['Preview decision', humanize(result.decision)],
                ['Applied rule', result.rule_applied],
                ['Confidence estimate', formatPercent(result.confidence?.final)],
                ['Priority score', result.priority?.score],
                ['Model', result.model],
              ]}
            />
            <div className="case-rationale">
              <h3>
                <Tr text="AI preview · Unverified" />
              </h3>
              <p>{result.reasoning || result.rule_text || '—'}</p>
              <small>
                <Tr text="Officer actions apply to the recorded case, not this preview." />
              </small>
            </div>
          </div>
        )
      )}
    </section>
  );
}

function Priority({ c }: { c: CaseRecord }) {
  const hasV2 = c.priority_factors?.safety_risk != null || c.priority_factors?.service_impact != null;
  const factors = hasV2
    ? ([
        ['severity', 'Severity', Math.round((c.priority_factors?.weights?.severity ?? 0.4) * 100)],
        ['urgency', 'Urgency', Math.round((c.priority_factors?.weights?.urgency ?? 0.25) * 100)],
        ['safety_risk', 'Safety risk', Math.round((c.priority_factors?.weights?.safety_risk ?? 0.2) * 100)],
        ['service_impact', 'Service impact', Math.round((c.priority_factors?.weights?.service_impact ?? 0.15) * 100)],
      ] as const)
    : ([
        ['severity', 'Severity', 40],
        ['urgency', 'Urgency', 35],
        ['affected_population', 'Affected population', 25],
      ] as const);
  const reasons = c.priority_reasons ?? c.analysis_snapshot?.priority_reasons ?? [];
  const unknowns = c.unknown_factors ?? c.analysis_snapshot?.unknown_factors ?? [];
  return (
    <Panel icon={Gauge} title="Holistic priority breakdown">
      <div className="case-score">
        <div>
          {factors.map(([key, label, weight]) => {
            const raw = c.priority_factors?.[key];
            const value = raw == null ? null : raw > 1 ? raw / 100 : raw;
            return (
              <div className="case-factor" key={key}>
                <span>
                  <Tr text={label} /> · {weight}%
                </span>
                {value == null ? <span /> : <meter min={0} max={1} value={value} aria-label={label} />}
                <b>{formatConfidence(value)}</b>
              </div>
            );
          })}
        </div>
        <div>
          <small>
            <Tr text="Final priority" />
          </small>
          <strong>{c.priority_score ?? '—'} / 100</strong>
          <b>{humanize(c.priority_band)}</b>
          {c.policy_version && <small>{c.policy_version}</small>}
        </div>
      </div>
      {reasons.length > 0 && (
        <div className="case-rationale">
          <h3><Tr text="Priority reasons" /></h3>
          <ul>
            {reasons.map((r, i) => <li key={i}>{r}</li>)}
          </ul>
        </div>
      )}
      {unknowns.length > 0 && (
        <small>
          <Tr text="Unknown factors (not assumed):" /> {unknowns.join(' · ')}
        </small>
      )}
      <small>
        <Tr text="Duplicate report counts do not affect priority." />
      </small>
    </Panel>
  );
}

function Inspector({ c, scope }: { c: CaseRecord; scope: Scope }) {
  const trace = useQuery({
    queryKey: [...scope, 'trace'],
    queryFn: async ({ signal }) => {
      const { data } = await apiClient.get<{ traces: TraceDirectoryItem[] }>('/traces', {
        params: { ticket_id: c.ticket_id },
        signal,
      });
      return (
        data.traces?.find((t) => t.ticket_id === c.ticket_id && (!c.trace_id || t.trace_id === c.trace_id)) ??
        null
      );
    },
    staleTime: 60000,
    retry: false,
  });
  const spans: Span[] = trace.data?.spans ?? [];
  const p = c.policy_decision;
  return (
    <Panel
      icon={GitBranch}
      title="Agent execution"
      action={<TraceLink url={trace.data?.langfuse_url ?? c.trace_url} />}
    >
      {trace.isLoading ? (
        <SkeletonCard lines={2} />
      ) : trace.error ? (
        <Button size="sm" variant="secondary" onClick={() => void trace.refetch()}>
          Trace unavailable · Retry
        </Button>
      ) : spans.length === 0 ? (
        <small>
          <Tr text="No agent trace was recorded for this case." />
        </small>
      ) : (
        <div className="case-spans">
          {spans.map((span, i) => (
            <details key={span.span_id ?? i}>
              <summary>
                <em>{String(i + 1).padStart(2, '0')}</em>
                <span>
                  <b>{humanize(span.agent || span.name)}</b>
                  <small>
                    {span.status || humanize(span.name)}
                    {span.duration_ms != null ? ' · ' + span.duration_ms + ' ms' : ''}
                  </small>
                </span>
              </summary>
              <Facts
                rows={[
                  ['Event', span.name],
                  ['Timestamp', when(span.timestamp)],
                  ['Actor', span.actor],
                  ['Status', span.status],
                  ['Duration', span.duration_ms != null ? span.duration_ms + ' ms' : null],
                  ['Model', span.model],
                  ['Tokens', typeof span.token_usage === 'number' ? span.token_usage : null],
                  ['Confidence', formatPercent(span.confidence)],
                  ['Policy rule', span.rule_applied],
                  ['Input summary', span.input_summary],
                  ['Output summary', span.output_summary || span.reasoning],
                  ['Span ID', span.span_id],
                ]}
              />
            </details>
          ))}
        </div>
      )}
      <div className="case-meta">
        <b>
          <Tr text="Policy model" />
        </b>{' '}
        {p?.model || '—'}{' '}
        <b>
          <Tr text="Trace ID" />
        </b>{' '}
        {trace.data?.trace_id || c.trace_id || '—'}
      </div>
    </Panel>
  );
}

export default function Analysis({ c, scope }: { c: CaseRecord; scope: Scope }) {
  const p = c.policy_decision;
  const incident = useQuery({
    queryKey: [...scope, 'incident', c.incident_id],
    enabled: !!c.incident_id,
    retry: false,
    staleTime: 60000,
    queryFn: async ({ signal }) => {
      const { data } = await apiClient.get<{ incident: IncidentCluster }>(
        '/incidents/' + encodeURIComponent(c.incident_id!),
        { signal },
      );
      if (data.incident?.incident_id !== c.incident_id) throw new Error('Incident unavailable');
      return data.incident;
    },
  });
  const member = incident.data?.members?.find((m) => m.ticket_id === c.ticket_id);
  // This endpoint can calculate a missing assessment, so invoke only by explicit request.
  const risk = useQuery({
    queryKey: [...scope, 'sla'],
    enabled: false,
    retry: false,
    queryFn: async ({ signal }) =>
      (
        await apiClient.get<Risk>('/predict/risk/' + encodeURIComponent(c.ticket_id) + '/why', {
          signal,
          timeout: 60000,
        })
      ).data,
  });
  const r = risk.data;
  return (
    <>
      <PolicyPreview c={c} scope={scope} />
      <div className="case-two">
        <div className="case-stack">
          <Panel icon={BrainCircuit} title="AI decision summary" ai>
            <Facts
              rows={[
                ['Final confidence', formatPercent(p?.confidence?.final)],
                [
                  'Priority',
                  c.priority_score != null
                    ? c.priority_score + ' / 100 · ' + humanize(c.priority_band)
                    : null,
                ],
                [
                  'Sentiment · AI estimate',
                  c.sentiment?.label
                    ? humanize(c.sentiment.label) + ' · ' + formatConfidence(c.sentiment.score)
                    : null,
                ],
                ['Recommended action', decision(c)],
                ['Auto-resolution', eligibility(c)],
              ]}
            />
          </Panel>
          <Panel icon={ClipboardList} title="Classification analysis">
            <Facts
              rows={[
                ['Language', c.language?.toUpperCase()],
                ['Category', c.category],
                ['Subcategory', c.subcategory],
                ['Category master', c.category_id],
                ['Department', c.department],
                ['Location', c.location],
                ['Intake confidence', formatPercent(p?.confidence?.intake)],
                ['Category match', formatPercent(p?.confidence?.category_match)],
                ['Case memory confidence', formatPercent(p?.confidence?.rag)],
              ]}
            />
          </Panel>
        </div>
        <div className="case-stack">
          <Priority c={c} />
          <Panel icon={ShieldCheck} title="Policy gate analysis">
            <Facts
              rows={[
                ['Applied rule', p?.rule_applied],
                ['Sensitive', c.sensitive ? 'Yes' : 'No'],
                ['Identity hiding', c.identity_hiding ? 'Yes' : 'No'],
                ['Configured SLA', c.sla_days != null ? c.sla_days + ' d' : null],
                ['Policy decision', humanize(p?.decision)],
              ]}
            />
            {(p?.reasoning || p?.rule_text) && (
              <div className="case-rationale">{p.reasoning || p.rule_text}</div>
            )}
          </Panel>
        </div>
      </div>
      <Inspector c={c} scope={scope} />
      <div className="case-two">
        <Panel icon={Layers} title="Duplicate analysis">
          {!c.incident_id ? (
            <small>
              <Tr text="No linked incident" />
            </small>
          ) : incident.isLoading ? (
            <SkeletonCard lines={2} />
          ) : incident.error ? (
            <Button variant="secondary" size="sm" onClick={() => void incident.refetch()}>
              Incident unavailable · Retry
            </Button>
          ) : (
            <Facts
              rows={[
                ['Incident', c.incident_id],
                ['Linked reports', incident.data?.member_count],
                ['Grouping', humanize(member?.link_type)],
                [
                  'Similarity',
                  member?.link_type === 'ROOT' ? 'Not applicable' : formatPercent(member?.dup_score),
                ],
              ]}
            />
          )}
        </Panel>
        <Panel
          icon={Radar}
          title="Predictive SLA"
          action={
            <Button
              variant="secondary"
              size="sm"
              loading={risk.isFetching}
              onClick={() => void risk.refetch()}
              icon={<Activity />}
            >
              <Tr text={r ? 'Refresh assessment' : 'Analyse SLA risk'} />
            </Button>
          }
        >
          {risk.error ? (
            <p role="alert">
              <Tr text="Risk assessment unavailable. Try again." />
            </p>
          ) : r && r.risk != null ? (
            <>
              <Facts
                rows={[
                  ['Breach probability', formatPercent(r.risk)],
                  ['Risk level', humanize(r.band)],
                  ['Data confidence', formatPercent(r.data_confidence)],
                  ['Estimated delay', r.estimated_delay_days != null ? r.estimated_delay_days + ' d' : null],
                  ['Model', r.model],
                ]}
              />
              {r.low_data && (
                <small>
                  <Tr text="Limited historical data" />
                </small>
              )}
              <p>{r.explanation || r.basis_text}</p>
              {r.multipliers?.map((m) => (
                <small key={m.signal}>
                  {m.reason} · ×{m.factor}
                </small>
              ))}
            </>
          ) : (
            <small>
              <Tr text="Request the latest risk estimate and contributing factors for this case." />
            </small>
          )}
        </Panel>
      </div>
    </>
  );
}
