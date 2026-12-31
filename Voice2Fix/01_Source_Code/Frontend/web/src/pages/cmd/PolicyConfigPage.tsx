import React, { useEffect, useState } from 'react';
import { PolicySnapshotPreview } from '../../components/PolicySnapshotPreview';
import { FieldVerificationPolicyCard } from '../../components/evidence/FieldVerificationPolicyCard';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Lock,
  Play,
  Power,
  RefreshCw,
  Save,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  evaluatePolicyForTicket,
  fetchPolicyConfig,
  fetchReviewQueue,
  updatePolicyConfig,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { PolicyConfigData, PolicyEvaluateResult } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstTimestamp } from '../../utils/formatters';
import { ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  DecisionBadge,
  Input,
  Select,
  SkeletonCard,
  StatusChip,
  UnverifiedAiBadge,
} from '../../components/ui/Primitives';

const HARD_SAFETY_RULES = [
  {
    code: 'R-01',
    name: 'Sensitive Cases Never Auto-Closed',
    invariant: 'If Category Master sensitive = TRUE, AUTO_RESOLVE is permanently blocked. Only HUMAN officers may resolve.',
  },
  {
    code: 'R-02',
    name: 'Identity-Hiding Firewall & Holistic Priority',
    invariant: 'Identity-hiding cases strip PII into ANON-CITIZEN pseudonyms. Priority excludes duplicate report counts.',
  },
  {
    code: 'R-03',
    name: 'Category Master Supremacy',
    invariant: 'Department routing, SLA days, and sensitive flags strictly originate from Category Master, never LLM overrides.',
  },
  {
    code: 'R-04',
    name: 'No Automated Rejection or Legal Liability',
    invariant: 'AI_SYSTEM has no reject state transition and output filters block liability assertions.',
  },
  {
    code: 'R-05',
    name: 'Human Review Confidence & Urgency Floor',
    invariant: 'Low composite confidence, thin RAG precedent support, or HIGH/CRITICAL urgency route cases to human officers.',
  },
  {
    code: 'R-06',
    name: 'Citizen Dispute Immunity Gate',
    invariant: 'Reopened/disputed tickets automatically escalate to human review and can never be auto-resolved again.',
  },
] as const;

export const PolicyConfigPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const isAdmin = user?.role === 'admin';

  const [formState, setFormState] = useState<PolicyConfigData | null>(null);
  const [simTicketId, setSimTicketId] = useState('');
  const [simResult, setSimResult] = useState<PolicyEvaluateResult | null>(null);

  const trTitle = useTr('Settings & policy');
  const trSub = useTr('Versioned confidence thresholds, auto-resolve kill switch, and live rule simulator');
  const trThresholdsTitle = useTr('Policy Thresholds');
  const trHardRulesTitle = useTr('Hard Safety Rules');
  const trSimTitle = useTr('Live Policy Simulator');
  const trEvalBtn = useTr('Evaluate Ticket');
  const trSaveBtn = useTr('Save Policy Config');

  const configQuery = useQuery({
    queryKey: ['cmd', 'policy-config'],
    queryFn: () => fetchPolicyConfig(),
    staleTime: 30_000,
    retry: 1,
  });

  const queueQuery = useQuery({
    queryKey: ['cmd', 'review-queue'],
    queryFn: () => fetchReviewQueue(),
    staleTime: 30_000,
    retry: 1,
  });

  useEffect(() => {
    if (configQuery.data) {
      setFormState(configQuery.data);
    }
  }, [configQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: Partial<PolicyConfigData>) => updatePolicyConfig(payload),
    onSuccess: (updated) => {
      setFormState(updated);
      toast.success(`Policy config v${updated.version} saved and audited`);
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'policy-config'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to update policy config'));
    },
  });

  const evalMutation = useMutation({
    mutationFn: (ticketId: string) => evaluatePolicyForTicket(ticketId, formState ?? undefined),
    onSuccess: (res) => {
      setSimResult(res);
      toast.success(`Policy evaluation completed for ${res.ticket_id}`);
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Policy simulation failed'));
    },
  });

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formState) return;
    saveMutation.mutate(formState);
  };

  const handleSimulate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!simTicketId.trim()) return;
    evalMutation.mutate(simTicketId.trim());
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            {formState ? (
              <StatusChip label={`v${formState.version}`} tone="neutral" />
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void configQuery.refetch()}
              loading={configQuery.isFetching}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              Refresh
            </Button>
          </>
        }
      />

      <PolicySnapshotPreview />

      {configQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(configQuery.error, 'Unable to fetch policy configuration')}
          onRetry={() => void configQuery.refetch()}
        />
      ) : null}

      {!isAdmin ? (
        <div className="rounded-[12px] p-3.5 flex items-center gap-2.5 text-[13px] bg-ask-bg border border-ask/35 text-ask">
          <Lock className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>
            Viewing policy thresholds in read-only mode. Admin role is required to commit policy changes.
          </span>
        </div>
      ) : null}

      {configQuery.isLoading || !formState ? (
        <SkeletonCard lines={6} />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
          <nav className="workspace-links xl:col-span-12" aria-label="Settings sections">
            <a href="#thresholds">{trThresholdsTitle}</a>
            <a href="#safety">{trHardRulesTitle}</a>
            <a href="#simulator">{trSimTitle}</a>
            <a href="#field-verification">Field Verification</a>
          </nav>
          {/* Left 7 cols: Tunable Policy Thresholds + Kill Switch */}
          <Card id="thresholds" className="xl:col-span-7">
            <form onSubmit={handleSave} className="flex flex-col gap-5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <SlidersHorizontal className="w-4 h-4 text-ink" strokeWidth={1.75} />
                  <h2 className="text-[15px] font-semibold text-ink">
                    {trThresholdsTitle}
                  </h2>
                </div>
                {formState.updated_at ? (
                  <span className="font-mono-code text-[11px] text-muted">
                    Updated: {formatIstTimestamp(formState.updated_at)}
                  </span>
                ) : null}
              </div>

              {/* Kill Switch */}
              <div
                className={`rounded-[12px] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border ${
                  formState.auto_resolve_enabled
                    ? 'bg-raised border-line'
                    : 'bg-surface border-block/35 border-l-4 border-l-block'
                }`}
              >
                <div className="flex items-start gap-3">
                  <Power
                    className={`w-5 h-5 shrink-0 mt-0.5 ${
                      formState.auto_resolve_enabled ? 'text-allow' : 'text-block'
                    }`}
                    strokeWidth={1.75}
                  />
                  <div>
                    <div className="text-[14px] font-semibold text-ink">
                      <Tr text="Auto-Resolve Kill Switch" /> ({formState.auto_resolve_enabled ? <Tr text="ENABLED" /> : <Tr text="DISABLED" />})
                    </div>
                    <p className="text-[12px] mt-0.5 text-muted">
                      <Tr text="When disabled, non-sensitive cases skip AUTO_RESOLVE and fall back to AUTO_ROUTE or HUMAN_REVIEW." />
                    </p>
                  </div>
                </div>
                <Button
                  type="button"
                  variant={formState.auto_resolve_enabled ? 'danger' : 'primary'}
                  size="sm"
                  disabled={!isAdmin}
                  onClick={() =>
                    setFormState((prev) =>
                      prev ? { ...prev, auto_resolve_enabled: !prev.auto_resolve_enabled } : prev,
                    )
                  }
                >
                  {formState.auto_resolve_enabled ? 'Disable Auto-Resolve' : 'Enable Auto-Resolve'}
                </Button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Confidence needed to resolve automatically"
                  type="number"
                  step="0.01"
                  min="0.50"
                  max="1.00"
                  disabled={!isAdmin}
                  value={formState.auto_resolve_confidence_min}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      auto_resolve_confidence_min: Number(e.target.value),
                    })
                  }
                  hint="Below this, the case is not resolved automatically"
                />

                <Input
                  label="Confidence needed to skip human review"
                  type="number"
                  step="0.01"
                  min="0.10"
                  max="0.90"
                  disabled={!isAdmin}
                  value={formState.human_review_confidence_below}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      human_review_confidence_below: Number(e.target.value),
                    })
                  }
                  hint="Below this, a person must review the case (rule R-05)"
                />

                <Input
                  label="Minimum similarity to a past case"
                  type="number"
                  step="0.01"
                  min="0.30"
                  max="1.00"
                  disabled={!isAdmin}
                  value={formState.rag_min_top_similarity}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      rag_min_top_similarity: Number(e.target.value),
                    })
                  }
                  hint="Minimum top cosine similarity from Qdrant precedent search"
                />

                <Input
                  label="Similarity needed to link duplicates"
                  type="number"
                  step="0.01"
                  min="0.50"
                  max="1.00"
                  disabled={!isAdmin}
                  value={formState.dup_auto_link_threshold}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      dup_auto_link_threshold: Number(e.target.value),
                    })
                  }
                  hint="Composite spatial-temporal-semantic threshold for cluster linking"
                />

                <Input
                  label="Past cases needed as support"
                  type="number"
                  min="1"
                  max="10"
                  disabled={!isAdmin}
                  value={formState.rag_min_supporting_cases}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      rag_min_supporting_cases: Number(e.target.value),
                    })
                  }
                />

                <Input
                  label="Days to fix a reopened case"
                  type="number"
                  min="1"
                  max="14"
                  disabled={!isAdmin}
                  value={formState.reopen_sla_days}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      reopen_sla_days: Number(e.target.value),
                    })
                  }
                />
              </div>

              <div className="flex justify-end pt-1">
                <Button
                  type="submit"
                  disabled={!isAdmin}
                  loading={saveMutation.isPending}
                  icon={<Save className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trSaveBtn}
                </Button>
              </div>
            </form>
          </Card>

          {/* Right 5 cols: Hard Safety Rules (Read-Only) + Live Policy Simulator */}
          <div className="xl:col-span-5 flex flex-col gap-6">
            <Card id="safety">
              <div className="flex items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-block" strokeWidth={1.75} />
                  <h2 className="text-[15px] font-semibold text-ink">
                    {trHardRulesTitle}
                  </h2>
                </div>
                <StatusChip
                  label="Locked Read-Only"
                  tone="danger"
                  icon={<Lock className="w-3 h-3" strokeWidth={1.75} />}
                />
              </div>

              <ul className="flex flex-col gap-2.5">
                {HARD_SAFETY_RULES.map((rule) => (
                  <li
                    key={rule.code}
                    className="rounded-[12px] p-3 flex flex-col gap-1 bg-raised border border-line"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-code text-[11px] font-semibold px-1.5 py-0.5 rounded-[6px] bg-block-bg text-block border border-block/25">
                          {rule.code}
                        </span>
                        <span className="text-[13px] font-semibold text-ink">
                          <Tr text={rule.name} />
                        </span>
                      </div>
                      <Lock className="w-3.5 h-3.5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
                    </div>
                    <p className="text-[12px] leading-5 text-muted">
                      <Tr text={rule.invariant} />
                    </p>
                  </li>
                ))}
              </ul>
            </Card>

            {/* Live Policy Simulator */}
            <Card id="simulator">
              <div className="flex items-center justify-between gap-2 mb-3">
                <h2 className="text-[15px] font-semibold text-ink">
                  {trSimTitle}
                </h2>
                <UnverifiedAiBadge />
              </div>

              <form onSubmit={handleSimulate} className="flex flex-col gap-3">
                {(queueQuery.data ?? []).length > 0 ? (
                  <Select
                    label="Pick ticket from queue"
                    value={simTicketId}
                    onChange={(e) => setSimTicketId(e.target.value)}
                  >
                    <option value="">Select or type ticket ID below</option>
                    {(queueQuery.data ?? []).slice(0, 15).map((q) => (
                      <option key={q.ticket_id} value={q.ticket_id}>
                        {q.ticket_id} · {q.category} ({q.rule_applied})
                      </option>
                    ))}
                  </Select>
                ) : null}

                <Input
                  label="Ticket ID to evaluate"
                  value={simTicketId}
                  onChange={(e) => setSimTicketId(e.target.value)}
                  required
                  placeholder="GRV-20261110-0017"
                />

                <Button
                  type="submit"
                  variant="secondary"
                  loading={evalMutation.isPending}
                  icon={<Play className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trEvalBtn}
                </Button>
              </form>

              {simResult ? (
                <div className="mt-4 rounded-[12px] p-3.5 flex flex-col gap-2 bg-raised border border-line">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono-code text-[12px] font-semibold text-ink">
                      {simResult.rule_applied}
                    </span>
                    <DecisionBadge decision={simResult.decision} label={simResult.decision} />
                  </div>
                  <p className="text-[13px] leading-5 text-ink">
                    {simResult.reasoning}
                  </p>
                  <div className="font-mono-code text-[12px] tabular-nums flex items-center justify-between pt-2 border-t border-line text-muted">
                    <span>Conf: {formatConfidence(simResult.confidence.final)}</span>
                    <span>
                      Sensitive: {String(simResult.sensitive)} · Identity-Hiding: {String(simResult.identity_hiding)}
                    </span>
                  </div>
                </div>
              ) : null}
            </Card>
          </div>

          <div id="field-verification" className="xl:col-span-12 scroll-mt-[72px]">
            <FieldVerificationPolicyCard />
          </div>
        </div>
      )}
    </div>
  );
};

