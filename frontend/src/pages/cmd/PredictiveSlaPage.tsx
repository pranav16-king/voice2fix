import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  BellOff,
  Check,
  Clock,
  Play,
  RefreshCw,
  TrendingUp,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  actOnAlert,
  fetchAlerts,
  fetchBottleneckInsights,
  fetchPredictiveRisk,
  triggerPredictiveScan,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstShort, formatPercent } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import { Button, Card, SkeletonCard, StatusChip, UnverifiedAiBadge } from '../../components/ui/Primitives';

export const PredictiveSlaPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [riskBandFilter, setRiskBandFilter] = useState<string>('ALL');

  const trTitle = useTr('Predictive SLA');
  const trSub = useTr('Empirical survival baselines, active breach forecasts, and bottleneck insights');
  const trScanBtn = useTr('Run Predictive Scan Now');
  const trBaselinesTitle = useTr('Empirical SLA Baselines');
  const trRiskTitle = useTr('Active Breach Risk Queue');
  const trAlertsTitle = useTr('Pre-breach Escalation Alerts');
  const trInsightsTitle = useTr('Bottleneck Insights');
  const trAck = useTr('Acknowledge');
  const trSnooze = useTr('Snooze');
  const trDismiss = useTr('Dismiss');
  const trEscalate = useTr('Escalate');

  const riskQuery = useQuery({
    queryKey: ['cmd', 'predictive-risk'],
    queryFn: () => fetchPredictiveRisk(),
    staleTime: 20_000,
    retry: 1,
  });

  const alertsQuery = useQuery({
    queryKey: ['cmd', 'alerts'],
    queryFn: () => fetchAlerts(),
    staleTime: 15_000,
    retry: 1,
  });

  const insightsQuery = useQuery({
    queryKey: ['cmd', 'bottlenecks'],
    queryFn: () => fetchBottleneckInsights(),
    staleTime: 30_000,
    retry: 1,
  });

  const scanMutation = useMutation({
    mutationFn: () => triggerPredictiveScan(),
    onSuccess: (res) => {
      toast.success(res.message);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'predictive-risk'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'alerts'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'bottlenecks'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to run predictive scan'));
    },
  });

  const alertMutation = useMutation({
    mutationFn: ({
      alertId,
      action,
      payload,
    }: {
      alertId: string;
      action: 'ack' | 'snooze' | 'dismiss' | 'escalate';
      payload?: Record<string, unknown>;
    }) => actOnAlert(alertId, action, payload),
    onSuccess: (res) => {
      toast.success(res.message);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'alerts'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Alert action failed'));
    },
  });

  const risks = riskQuery.data?.risks ?? [];
  const baselines = riskQuery.data?.baselines ?? [];
  const alerts = alertsQuery.data ?? [];
  const insights = insightsQuery.data ?? [];

  const filteredRisks = useMemo(() => {
    if (riskBandFilter === 'ALL') return risks;
    return risks.filter((r) => r.band === riskBandFilter);
  }, [risks, riskBandFilter]);

  const anyError = riskQuery.error || alertsQuery.error || insightsQuery.error;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            <Button
              size="sm"
              onClick={() => scanMutation.mutate()}
              loading={scanMutation.isPending}
              icon={<Play className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trScanBtn}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
              loading={riskQuery.isFetching || alertsQuery.isFetching}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              Refresh
            </Button>
          </>
        }
      />

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load predictive SLA telemetry')}
          onRetry={() => {
            void riskQuery.refetch();
            void alertsQuery.refetch();
            void insightsQuery.refetch();
          }}
        />
      ) : null}

      {/* Pre-breach Escalation Alerts + LLM Bottleneck Insights */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <Card className="xl:col-span-7">
          <div className="flex items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--danger)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trAlertsTitle}
              </h2>
            </div>
            <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {alerts.length} alerts
            </span>
          </div>

          {alertsQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : alerts.length === 0 ? (
            <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
              No pre-breach escalation alerts currently open.
            </p>
          ) : (
            <ul className="flex flex-col gap-3">
              {alerts.map((al) => (
                <li
                  key={al.alert_id}
                  className="rounded-[12px] p-3.5 flex flex-col gap-2.5"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusChip
                        label={al.level}
                        tone={al.level === 'L3' || al.level === 'L2' ? 'danger' : 'warning'}
                      />
                      <StatusChip label={al.state} />
                      {al.ticket_id ? (
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(al.ticket_id)}`}
                          className="font-mono-code text-[12px] font-semibold underline"
                          style={{ color: 'var(--primary-text)' }}
                        >
                          {al.ticket_id}
                        </Link>
                      ) : null}
                    </div>
                    <span className="font-mono-code text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIstShort(al.created_at)}
                    </span>
                  </div>

                  <div>
                    <div className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                      {al.title}
                    </div>
                    <p className="text-[13px] mt-0.5 leading-5" style={{ color: 'var(--text-muted)' }}>
                      {al.message}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={alertMutation.isPending}
                      onClick={() => alertMutation.mutate({ alertId: al.alert_id, action: 'ack' })}
                      icon={<Check className="w-3.5 h-3.5" strokeWidth={1.75} />}
                    >
                      {trAck}
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={alertMutation.isPending}
                      onClick={() =>
                        alertMutation.mutate({
                          alertId: al.alert_id,
                          action: 'snooze',
                          payload: { hours: 4 },
                        })
                      }
                      icon={<Clock className="w-3.5 h-3.5" strokeWidth={1.75} />}
                    >
                      {trSnooze}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={alertMutation.isPending}
                      onClick={() => alertMutation.mutate({ alertId: al.alert_id, action: 'dismiss' })}
                      icon={<BellOff className="w-3.5 h-3.5" strokeWidth={1.75} />}
                    >
                      {trDismiss}
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      disabled={alertMutation.isPending}
                      onClick={() => alertMutation.mutate({ alertId: al.alert_id, action: 'escalate' })}
                    >
                      {trEscalate}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* Bottleneck Insights Panel */}
        <Card className="xl:col-span-5">
          <div className="flex items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trInsightsTitle}
              </h2>
            </div>
            <UnverifiedAiBadge />
          </div>

          {insightsQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : insights.length === 0 ? (
            <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
              Run a predictive scan to generate empirical bottleneck summaries.
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {insights.map((ins, idx) => (
                <div
                  key={ins.insight_id ?? idx}
                  className="rounded-[12px] p-3.5 flex flex-col gap-1.5"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                      {ins.title}
                    </span>
                    {ins.breach_rate !== undefined ? (
                      <span className="font-mono-code text-[12px] font-semibold tabular-nums" style={{ color: 'var(--warning)' }}>
                        {formatPercent(ins.breach_rate)} breach
                      </span>
                    ) : null}
                  </div>
                  <p className="text-[13px] leading-5" style={{ color: 'var(--text-muted)' }}>
                    {ins.summary}
                  </p>
                  {ins.recommendation ? (
                    <div className="text-[12px] font-semibold mt-1" style={{ color: 'var(--primary-text)' }}>
                      Suggested action: {ins.recommendation}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Active Breach Risk Queue */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3 hairline-b flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trRiskTitle}
            </h2>
            <UnverifiedAiBadge label="Statistical + AI forecast (unverified)" />
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {['ALL', 'CRITICAL', 'HIGH', 'WATCH', 'LOW'].map((band) => {
              const active = riskBandFilter === band;
              return (
                <button
                  key={band}
                  type="button"
                  onClick={() => setRiskBandFilter(band)}
                  style={{
                    backgroundColor: active ? 'var(--primary-soft)' : 'var(--surface-alt)',
                    color: active ? 'var(--primary-text)' : 'var(--text-muted)',
                    border: `1px solid ${active ? 'var(--primary)' : 'var(--border)'}`,
                  }}
                  className="h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer"
                >
                  {band}
                </button>
              );
            })}
          </div>
        </div>

        {riskQuery.isLoading ? (
          <div className="p-4">
            <SkeletonCard lines={4} />
          </div>
        ) : filteredRisks.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<Activity className="w-6 h-6" strokeWidth={1.75} />}
              title="No active risk assessments"
              description="Click Run Predictive Scan Now to compute survival breach probabilities across open tickets."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr
                  style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                  className="h-11 hairline-b text-[12px] font-semibold"
                >
                  <th className="px-4"><Tr text="Ticket" /></th>
                  <th className="px-4"><Tr text="Risk Band" /></th>
                  <th className="px-4"><Tr text="P(Breach)" /></th>
                  <th className="px-4"><Tr text="Data Confidence & Sample Basis" /></th>
                  <th className="px-4"><Tr text="Explanation" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {filteredRisks.map((r) => (
                  <tr key={r.assessment_id} className="hover:bg-[var(--surface-alt)]">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Link
                        to={`/cmd/cases/${encodeURIComponent(r.ticket_id)}`}
                        className="font-mono-code text-[13px] font-semibold underline"
                        style={{ color: 'var(--primary-text)' }}
                      >
                        {r.ticket_id}
                      </Link>
                      {r.department ? (
                        <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                          {r.department}
                        </div>
                      ) : null}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusChip
                        label={r.band}
                        tone={
                          r.band === 'CRITICAL' || r.band === 'HIGH'
                            ? 'danger'
                            : r.band === 'WATCH'
                              ? 'warning'
                              : 'success'
                        }
                      />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[13px] font-semibold tabular-nums" style={{ color: 'var(--text)' }}>
                      {formatPercent(r.risk)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text)' }}>
                        Conf: {formatConfidence(r.data_confidence)} · n={r.sample_size_n}
                        {r.low_data ? ' (thin data)' : ''}
                      </div>
                      <div className="text-[12px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                        {r.basis_text || 'Historical category SLA baseline'}
                      </div>
                    </td>
                    <td className="px-4 py-3 max-w-[360px]">
                      <div className="text-[13px] leading-5" style={{ color: 'var(--text)' }}>
                        {r.explanation || 'No explanation attached'}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Empirical P50 / P75 / P90 Baseline Table */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3 hairline-b flex items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
            {trBaselinesTitle} (P50 / P75 / P90)
          </h2>
          <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
            {baselines.length} category cohorts
          </span>
        </div>

        {baselines.length === 0 ? (
          <div className="p-4 text-[13px]" style={{ color: 'var(--text-muted)' }}>
            No empirical baseline cohorts returned yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr
                  style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                  className="h-11 hairline-b text-[12px] font-semibold"
                >
                  <th className="px-4"><Tr text="Category" /></th>
                  <th className="px-4"><Tr text="Sample n" /></th>
                  <th className="px-4"><Tr text="SLA Target" /></th>
                  <th className="px-4"><Tr text="P50 (Median)" /></th>
                  <th className="px-4">P75</th>
                  <th className="px-4">P90</th>
                  <th className="px-4"><Tr text="Hist. Breach Rate" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {baselines.map((b, idx) => (
                  <tr key={`${b.category_id}-${b.taluka ?? idx}`}>
                    <td className="px-4 py-2.5">
                      <div className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                        {b.category}
                        {b.subcategory ? ` · ${b.subcategory}` : ''}
                      </div>
                      <div className="font-mono-code text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {b.category_id} {b.taluka ? `· ${b.taluka}` : ''}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">{b.sample_size_n}</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">{b.sla_days}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">{b.p50_days.toFixed(1)}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">{b.p75_days.toFixed(1)}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">{b.p90_days.toFixed(1)}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums">
                      <StatusChip
                        label={formatPercent(b.breach_rate)}
                        tone={b.breach_rate >= 0.5 ? 'danger' : b.breach_rate >= 0.25 ? 'warning' : 'success'}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
