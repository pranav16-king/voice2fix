import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  BrainCircuit,
  Gauge,
  Layers,
  Radar,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../../api/client';
import type { IncidentCluster } from '../../../api/types';
import { Button, SkeletonCard } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { formatConfidence, formatPercent } from '../../../utils/formatters';
import { decision, eligibility, humanize, type CaseRecord } from './model';
import { Facts, Panel } from './shared';

type Scope = readonly unknown[];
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
      // Empty config_override runs live evaluation without overwriting the recorded decision.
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
      <div className="case-preview-bar">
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
          {getApiErrorMessage(preview.error, 'Analysis unavailable. Try again. The recorded decision is unchanged.')}
        </p>
      ) : (
        result && (
          <div className="case-two" aria-live="polite">
            <Facts
              rows={[
                ['Preview decision', humanize(result.decision)],
                ['Applied rule', result.rule_applied],
                ['Confidence estimate', formatPercent(result.confidence?.final)],
                ['Intake / Category / RAG', `${formatPercent(result.confidence?.intake)} · ${formatPercent(result.confidence?.category_match)} · ${formatPercent(result.confidence?.rag)}`],
                ['Priority score', result.priority?.score != null ? `${result.priority.score} / 100` : null],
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

function PriorityAndDecision({ c }: { c: CaseRecord }) {
  const p = c.policy_decision;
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
    <Panel icon={Gauge} title="Priority & decision" ai>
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
        </div>
      </div>

      <Facts
        rows={[
          ['Recommended action', decision(c)],
          ['Final confidence', formatPercent(p?.confidence?.final)],
          ['Auto-resolution', eligibility(c)],
          ...(c.sentiment?.label
            ? ([
                [
                  'Sentiment · AI estimate',
                  `${humanize(c.sentiment.label)} · ${formatConfidence(c.sentiment.score)}`,
                ],
              ] as [string, string][])
            : []),
        ]}
      />

      {reasons.length > 0 && (
        <div className="case-rationale">
          <h3>
            <Tr text="Priority reasons" />
          </h3>
          <ul>
            {reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </div>
      )}
      {unknowns.length > 0 && (
        <small>
          <Tr text="Unknown factors (not assumed):" /> {unknowns.join(' · ')}
        </small>
      )}
    </Panel>
  );
}

function ClassificationAndPolicy({ c }: { c: CaseRecord }) {
  const p = c.policy_decision;
  return (
    <Panel icon={ShieldCheck} title="Classification & policy">
      <Facts
        rows={[
          ['Category', [c.category, c.subcategory].filter(Boolean).join(' · ')],
          ['Category ID', c.category_id],
          ['Department', c.department],
          ['Language', c.language?.toUpperCase()],
          ['Applied rule', p?.rule_applied],
          ['Sensitive / Identity', `${c.sensitive ? 'Yes' : 'No'} · ${c.identity_hiding ? 'Yes' : 'No'}`],
          ['Intake confidence', formatPercent(p?.confidence?.intake)],
          ['Category match', formatPercent(p?.confidence?.category_match)],
          ['RAG support', formatPercent(p?.confidence?.rag)],
        ]}
      />
      {(p?.reasoning || p?.rule_text) && (
        <div className="case-rationale">{p.reasoning || p.rule_text}</div>
      )}
    </Panel>
  );
}

export default function Analysis({ c, scope }: { c: CaseRecord; scope: Scope }) {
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
    <div className="case-analysis-minimal">
      <PolicyPreview c={c} scope={scope} />

      <div className="case-two">
        <PriorityAndDecision c={c} />
        <ClassificationAndPolicy c={c} />
      </div>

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
            <p role="alert" className="text-block">
              {getApiErrorMessage(risk.error, 'Risk assessment unavailable. Try again.')}
            </p>
          ) : r && r.risk != null ? (
            <>
              <Facts
                rows={[
                  ['Breach probability', formatPercent(r.risk)],
                  ['Risk level', humanize(r.band)],
                  ['Data confidence', formatPercent(r.data_confidence)],
                  ['Estimated delay', r.estimated_delay_days != null ? `${r.estimated_delay_days} d` : null],
                  ['Model', r.model],
                ]}
              />
              {r.low_data && (
                <small>
                  <Tr text="Limited historical data" />
                </small>
              )}
              <p>{r.explanation || r.basis_text}</p>
            </>
          ) : (
            <small>
              <Tr text="Request the latest risk estimate and contributing factors for this case." />
            </small>
          )}
        </Panel>
      </div>
    </div>
  );
}
