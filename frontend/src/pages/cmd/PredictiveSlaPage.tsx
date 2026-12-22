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
import { getApiErrorMessage, apiClient } from '../../api/client';
import type { DepartmentPredictionsResponse } from '../../api/departmentPortal';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstShort, formatPercent } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import { Button, Card, SkeletonCard, StatusChip, UnverifiedAiBadge } from '../../components/ui/Primitives';
import { PredictiveIntelligencePanel } from '../dept/PredictiveIntelligencePanel';

interface BacktestSummary {
  status: string;
  evaluated_cases: number;
  precision: number;
  recall: number;
  f1: number;
  fpr: number;
  fnr: number;
  brier_score: number;
  baseline_comparison?: {
    brier_score: number;
    brier_improvement: number;
    baseline_mae_days: number | null;
  };
  resolution_evaluation?: {
    evaluated_cases: number;
    mae_days: number | null;
    median_ae_days: number | null;
    p90_coverage: number | null;
  };
  data_provenance?: string;
}

export const PredictiveSlaPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [riskBandFilter, setRiskBandFilter] = useState<string>('ALL');
  const [predictionWindow, setPredictionWindow] = useState<7 | 30 | 90>(30);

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

  const summaryQuery = useQuery({
    queryKey: ['cmd', 'predictive-summary', predictionWindow],
    queryFn: async () => {
      const { data } = await apiClient.get<DepartmentPredictionsResponse>('/predict/summary', {
        params: { window: predictionWindow },
      });
      return data;
    },
    staleTime: 30_000,
    retry: 1,
  });

  const backtestQuery = useQuery({
    queryKey: ['cmd', 'predictive-backtest'],
    queryFn: async () => {
      const { data } = await apiClient.get<BacktestSummary>('/predict/backtest');
      return data;
    },
    staleTime: 120_000,
    retry: 1,
  });

  const pipelineStatusQuery = useQuery({
    queryKey: ['cmd', 'predictive-pipeline-status'],
    queryFn: async () => {
      const { data } = await apiClient.get<{
        historical_archive: { total: number; resolved: number; unresolved_right_censored: number };
        live_grievances_included: { total: number; resolved: number; unresolved_right_censored: number };
        total_training_free_observations: number;
        last_run: { ran_at?: string; trigger?: string } | null;
      }>('/predict/pipeline/status');
      return data;
    },
    staleTime: 30_000,
    retry: 1,
  });

  const pipelineRunMutation = useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<{ message: string }>('/predict/pipeline/run');
      return data;
    },
    onSuccess: (res) => {
      toast.success(res.message);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'predictive-pipeline-status'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'predictive-summary'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'predictive-risk'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'alerts'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Pipeline refresh failed')),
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

      {/* Live Data Feedback Pipeline Bar */}
      {pipelineStatusQuery.data?.historical_archive &&
      pipelineStatusQuery.data?.live_grievances_included ? (
        <Card padding="sm">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 text-[12px]">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
              <span className="font-semibold text-ink">
                <Tr text="Continuous Data Pipeline" />
              </span>
              <span>
                <Tr text="Archive" />:{' '}
                <strong className="text-ink tabular-nums">
                  {pipelineStatusQuery.data.historical_archive.total}
                </strong>{' '}
                ({pipelineStatusQuery.data.historical_archive.resolved} resolved,{' '}
                {pipelineStatusQuery.data.historical_archive.unresolved_right_censored} censored)
              </span>
              <span>
                <Tr text="Live grievances included" />:{' '}
                <strong className="text-allow tabular-nums">
                  {pipelineStatusQuery.data.live_grievances_included.total}
                </strong>{' '}
                ({pipelineStatusQuery.data.live_grievances_included.resolved} resolved)
              </span>
              {pipelineStatusQuery.data.last_run?.ran_at ? (
                <span className="font-mono-code">
                  Last run: {formatIstShort(pipelineStatusQuery.data.last_run.ran_at)}
                </span>
              ) : null}
            </div>
            <Button
              size="sm"
              variant="secondary"
              loading={pipelineRunMutation.isPending}
              onClick={() => pipelineRunMutation.mutate()}
              icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />}
            >
              <Tr text="Sync New Data & Refresh Stats" />
            </Button>
          </div>
        </Card>
      ) : null}

      {riskQuery.data && alertsQuery.data && <div className="workspace-metrics">
        {[
          ['Risk assessments',risks.length],['Baselines',baselines.length],
          ['Open alerts',alerts.filter(a=>['OPEN','ESCALATED'].includes(a.state)).length],
          ['High risk',risks.filter(r=>r.band==='HIGH').length],['Critical risk',risks.filter(r=>r.band==='CRITICAL').length]
        ].map(([label,n])=><div key={label}><Tr text={String(label)}/><strong>{n}</strong></div>)}
      </div>}
      {/* Pre-breach Escalation Alerts + LLM Bottleneck Insights */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <Card className="xl:col-span-7">
          <div className="flex items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-block" strokeWidth={1.75} />
              <h2 className="text-[15px] font-semibold text-ink">
                {trAlertsTitle}
              </h2>
            </div>
            <span className="font-mono-code text-[12px] tabular-nums text-muted">
              {alerts.length} alerts
            </span>
          </div>

          {alertsQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : alerts.length === 0 ? (
            <p className="text-[13px] text-muted">
              No pre-breach escalation alerts currently open.
            </p>
          ) : (
            <ul className="flex flex-col gap-3">
              {alerts.map((al) => (
                <li
                  key={al.alert_id}
                  className="rounded-[12px] p-3.5 flex flex-col gap-2.5 bg-raised border border-line"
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
                          className="font-mono-code text-[12px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                        >
                          {al.ticket_id}
                        </Link>
                      ) : null}
                    </div>
                    <span className="font-mono-code text-[11px] tabular-nums text-muted">
                      {formatIstShort(al.created_at)}
                    </span>
                  </div>

                  <div>
                    <div className="text-[14px] font-semibold text-ink">
                      {al.title}
                    </div>
                    <p className="text-[13px] mt-0.5 leading-5 text-muted">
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
              <TrendingUp className="w-4 h-4 text-ink" strokeWidth={1.75} />
              <h2 className="text-[15px] font-semibold text-ink">
                {trInsightsTitle}
              </h2>
            </div>
            <UnverifiedAiBadge />
          </div>

          {insightsQuery.isLoading ? (
            <SkeletonCard lines={4} />
          ) : insights.length === 0 ? (
            <p className="text-[13px] text-muted">
              Run a predictive scan to generate empirical bottleneck summaries.
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {insights.map((ins, idx) => (
                <div
                  key={ins.insight_id ?? idx}
                  className="rounded-[12px] p-3.5 flex flex-col gap-1.5 bg-raised border border-line"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[14px] font-semibold text-ink">
                      {ins.title}
                    </span>
                    {ins.breach_rate !== undefined ? (
                      <span className="font-mono-code text-[12px] font-semibold tabular-nums text-ask">
                        {formatPercent(ins.breach_rate)} breach
                      </span>
                    ) : null}
                  </div>
                  <p className="text-[13px] leading-5 text-muted">
                    {ins.summary}
                  </p>
                  {ins.recommendation ? (
                    <div className="text-[12px] font-semibold mt-1 text-ink">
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
        <div className="px-4 py-3 border-b border-line flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-ink" strokeWidth={1.75} />
            <h2 className="text-[15px] font-semibold text-ink">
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
                  className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                    active
                      ? 'bg-accent text-on-accent border-accent'
                      : 'bg-raised text-muted border-line hover:text-ink'
                  }`}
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
              <thead className="sticky top-0 z-10 bg-raised">
                <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                  <th className="px-4"><Tr text="Ticket" /></th>
                  <th className="px-4"><Tr text="Risk Band" /></th>
                  <th className="px-4"><Tr text="P(Breach)" /></th>
                  <th className="px-4"><Tr text="Data Confidence & Sample Basis" /></th>
                  <th className="px-4"><Tr text="Explanation" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {filteredRisks.map((r) => (
                  <tr key={r.assessment_id} className="hover:bg-raised transition-colors">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Link
                        to={`/cmd/cases/${encodeURIComponent(r.ticket_id)}`}
                        className="font-mono-code text-[13px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
                      >
                        {r.ticket_id}
                      </Link>
                      {r.department ? (
                        <div className="text-[11px] mt-0.5 text-muted">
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
                    <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[13px] font-semibold tabular-nums text-ink">
                      {formatPercent(r.risk)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-mono-code text-[12px] tabular-nums text-ink">
                        Conf: {formatConfidence(r.data_confidence)} · n={r.sample_size_n}
                        {r.low_data ? ' (thin data)' : ''}
                      </div>
                      <div className="text-[12px] mt-0.5 text-muted">
                        {r.basis_text || 'Historical category SLA baseline'}
                      </div>
                    </td>
                    <td className="px-4 py-3 max-w-[360px]">
                      <div className="text-[13px] leading-5 text-ink">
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
        <div className="px-4 py-3 border-b border-line flex items-center justify-between gap-2">
          <h2 className="text-[15px] font-semibold text-ink">
            {trBaselinesTitle} (P50 / P75 / P90)
          </h2>
          <span className="font-mono-code text-[12px] tabular-nums text-muted">
            {baselines.length} category cohorts
          </span>
        </div>

        {baselines.length === 0 ? (
          <div className="p-4 text-[13px] text-muted">
            No empirical baseline cohorts returned yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-raised">
                <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                  <th className="px-4"><Tr text="Category" /></th>
                  <th className="px-4"><Tr text="Sample n" /></th>
                  <th className="px-4"><Tr text="SLA Target" /></th>
                  <th className="px-4"><Tr text="P50 (Median)" /></th>
                  <th className="px-4">P75</th>
                  <th className="px-4">P90</th>
                  <th className="px-4"><Tr text="Hist. Breach Rate" /></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {baselines.map((b, idx) => (
                  <tr key={`${b.category_id}-${b.taluka ?? idx}`} className="hover:bg-raised/60 transition-colors">
                    <td className="px-4 py-2.5">
                      <div className="text-[13px] font-semibold text-ink">
                        {b.category}
                        {b.subcategory ? ` · ${b.subcategory}` : ''}
                      </div>
                      <div className="font-mono-code text-[11px] text-muted">
                        {b.category_id} {b.taluka ? `· ${b.taluka}` : ''}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums text-ink">{b.sample_size_n}</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums text-ink">{b.sla_days}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums text-ink">{b.p50_days.toFixed(1)}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums text-ink">{b.p75_days.toFixed(1)}d</td>
                    <td className="px-4 py-2.5 font-mono-code text-[12px] tabular-nums text-ink">{b.p90_days.toFixed(1)}d</td>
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

      {/* Unified 3-Output Statistical Intelligence (SLA, Recurrence, Resolution) */}
      {summaryQuery.data?.sla_state_counts && summaryQuery.data?.recurrence ? (
        <PredictiveIntelligencePanel
          data={summaryQuery.data}
          isLoading={summaryQuery.isLoading}
          isError={summaryQuery.isError}
          errorText={summaryQuery.isError ? getApiErrorMessage(summaryQuery.error) : undefined}
          windowDays={predictionWindow}
          onChangeWindow={setPredictionWindow}
          onRetry={() => void summaryQuery.refetch()}
        />
      ) : summaryQuery.isError ? (
        <ErrorBanner
          message={getApiErrorMessage(summaryQuery.error, 'Unable to load predictive summary')}
          onRetry={() => void summaryQuery.refetch()}
        />
      ) : null}

      {/* Chronological Backtest Evaluation Card (No ML Training, Leak-Free) */}
      {backtestQuery.data && backtestQuery.data.status === 'OK' ? (
        <Card className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">
                <Tr text="Chronological Backtest Evaluation (Leak-Free)" />
              </h2>
              <p className="text-[12px] text-muted">
                {backtestQuery.data.data_provenance || 'SYNTHETIC_ARCHIVE (evaluation only)'}
              </p>
            </div>
            <StatusChip
              label={`${backtestQuery.data.evaluated_cases} evaluated cases`}
              tone="neutral"
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5 text-center">
            {[
              ['Precision', `${Math.round(backtestQuery.data.precision * 100)}%`],
              ['Recall', `${Math.round(backtestQuery.data.recall * 100)}%`],
              ['F1 Score', backtestQuery.data.f1.toFixed(2)],
              ['Brier', backtestQuery.data.brier_score.toFixed(3)],
              ['Brier Δ', backtestQuery.data.baseline_comparison?.brier_improvement.toFixed(3) ?? '—'],
              ['MAE (d)', backtestQuery.data.resolution_evaluation?.mae_days ?? '—'],
              ['MedAE (d)', backtestQuery.data.resolution_evaluation?.median_ae_days ?? '—'],
              ['P90 Cov.', backtestQuery.data.resolution_evaluation?.p90_coverage != null ? `${Math.round(backtestQuery.data.resolution_evaluation.p90_coverage * 100)}%` : '—'],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-[8px] bg-raised border border-line p-2.5">
                <div className="text-[18px] font-semibold tabular-nums text-ink leading-none">
                  {val}
                </div>
                <div className="text-[11px] text-muted mt-1">{label}</div>
              </div>
            ))}
          </div>
        </Card>
      ) : null}
    </div>
  );
};
