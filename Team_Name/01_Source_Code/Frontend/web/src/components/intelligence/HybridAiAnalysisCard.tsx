import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  BrainCircuit,
  Building2,
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  FileSearch,
  Lock,
  MapPin,
  RefreshCw,
  ShieldAlert,
  X,
} from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import { Tr } from '../../i18n/TranslatorProvider';
import { Button, SkeletonCard, StatusChip, type StatusTone } from '../ui/Primitives';

export type HybridDecisionState =
  | 'VALIDATED'
  | 'NEEDS_CLARIFICATION'
  | 'NEEDS_HUMAN_REVIEW';

export interface HybridAnalysisLocation {
  district?: string | null;
  area?: string | null;
  landmark?: string | null;
  candidates?: string[];
}

export interface HybridAnalysisIssue {
  issue_code: string;
  issue_key: string;
  category: string;
  category_id?: string | null;
  description: string;
  department?: string | null;
  supporting_evidence?: string | null;
  is_sensitive?: boolean;
}

export interface HybridMissingInformation {
  required_fields: string[];
  missing_fields: string[];
  questions: string[];
}

export interface HybridCrossValidation {
  agreements: string[];
  disagreements: string[];
  negation_consistent: boolean;
  location_consistent: boolean;
  duration_consistent: boolean;
  category_grounded: boolean;
}

export interface HybridNlpEntity {
  label: string;
  text: string;
}

export interface HybridNlpDetails {
  spacy_mode: string;
  provider_used: string;
  model_used: string;
  fallback_used: boolean;
  entities: HybridNlpEntity[];
  negations: string[];
  temporal_expressions: string[];
  numeric_values: string[];
  infrastructure_terms: string[];
  latency_ms: number;
}

export interface HybridAnalysisResult {
  decision_state: HybridDecisionState;
  human_review_reason: string | null;
  language: string;
  language_variant: string;
  policy_version: string;
  location: HybridAnalysisLocation;
  issues: HybridAnalysisIssue[];
  missing_information: HybridMissingInformation;
  cross_validation: HybridCrossValidation;
  heuristic_score: number | null;
  score_type: 'heuristic_uncalibrated';
  sensitive_indicators: string[];
  nlp_details: HybridNlpDetails;
}

export interface HybridAiAnalysisCardProps {
  ticketId: string;
  userRole?: string;
}

const AUTHORIZED_SENSITIVE_ROLES = new Set([
  'admin',
  'supervisor',
  'sensitive_cell',
  'officer',
]);

const DECISION_META: Record<HybridDecisionState, { label: string; tone: StatusTone }> = {
  VALIDATED: { label: 'Validated', tone: 'success' },
  NEEDS_CLARIFICATION: { label: 'Needs Clarification', tone: 'warning' },
  NEEDS_HUMAN_REVIEW: { label: 'Needs Human Review', tone: 'danger' },
};

const LANGUAGE_LABELS: Record<string, string> = {
  en: 'English',
  mr: 'Marathi',
  hi: 'Hindi',
};

const VARIANT_LABELS: Record<string, string> = {
  english: 'English',
  marathi: 'Marathi',
  hindi: 'Hindi',
  hinglish: 'Hinglish',
  romanized_marathi: 'Romanized Marathi',
  mixed: 'Mixed',
};

function canAccessSensitiveIndicators(userRole?: string): boolean {
  const normalized = (userRole ?? '').trim().toLowerCase().replace(/-/g, '_');
  return AUTHORIZED_SENSITIVE_ROLES.has(normalized);
}

function humanizeToken(raw?: string | null): string {
  if (!raw) return '';
  return raw
    .replace(/[_-]+/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' ');
}

function formatLanguage(code?: string | null): string {
  const clean = (code ?? '').trim().toLowerCase();
  if (!clean) return 'Unknown';
  return LANGUAGE_LABELS[clean] ?? clean.toUpperCase();
}

function formatVariant(variant?: string | null): string {
  const clean = (variant ?? '').trim().toLowerCase();
  if (!clean) return '';
  return VARIANT_LABELS[clean] ?? humanizeToken(clean);
}

function formatHeuristicScore(score: number): string {
  if (score >= 0 && score <= 1) {
    return score.toFixed(2);
  }
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

function isHybridAnalysisResult(value: unknown): value is HybridAnalysisResult {
  if (!value || typeof value !== 'object') return false;
  const record = value as Record<string, unknown>;
  return (
    typeof record.decision_state === 'string' &&
    record.decision_state in DECISION_META
  );
}

function isNotFoundError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const response = (err as { response?: { status?: number } }).response;
  return response?.status === 404;
}

function isCanceledError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const e = err as { name?: string; code?: string };
  return e.name === 'CanceledError' || e.name === 'AbortError' || e.code === 'ERR_CANCELED';
}

const ConsistencyChip: React.FC<{ label: string; ok: boolean }> = ({ label, ok }) => (
  <span
    className={`inline-flex items-center gap-1 h-6 px-2 rounded-[6px] border text-[12px] font-medium whitespace-nowrap ${
      ok
        ? 'bg-allow-bg text-allow border-allow/25'
        : 'bg-block-bg text-block border-block/25'
    }`}
  >
    {ok ? (
      <Check className="w-3 h-3 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    ) : (
      <X className="w-3 h-3 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    )}
    <Tr text={label} />
  </span>
);

const DetailChipList: React.FC<{
  title: string;
  items: string[];
  tone?: 'neutral' | 'allow' | 'block' | 'ask';
}> = ({ title, items, tone = 'neutral' }) => {
  const chipClass =
    tone === 'allow'
      ? 'bg-allow-bg text-allow border-allow/25'
      : tone === 'block'
        ? 'bg-block-bg text-block border-block/25'
        : tone === 'ask'
          ? 'bg-ask-bg text-ask border-ask/25'
          : 'bg-surface text-ink border-line';

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-[12px] font-semibold text-muted">
        <Tr text={title} />
      </span>
      {items.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {items.map((item, idx) => (
            <span
              key={`${title}-${idx}-${item}`}
              className={`inline-flex items-center px-2 py-0.5 rounded-[6px] border text-[12px] leading-4 ${chipClass}`}
            >
              {item}
            </span>
          ))}
        </div>
      ) : (
        <span className="text-[12px] text-muted">
          <Tr text="None" />
        </span>
      )}
    </div>
  );
};

export const HybridAiAnalysisCard: React.FC<HybridAiAnalysisCardProps> = ({
  ticketId,
  userRole,
}) => {
  const [result, setResult] = useState<HybridAnalysisResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [showTechnical, setShowTechnical] = useState(false);

  const canViewSensitive = canAccessSensitiveIndicators(userRole);
  const endpoint = `/intelligence/hybrid/ticket/${encodeURIComponent(ticketId)}`;

  const fetchExisting = useCallback(
    async (signal?: AbortSignal) => {
      if (!ticketId.trim()) {
        setResult(null);
        setErrorMessage(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      setErrorMessage(null);
      try {
        const { data } = await apiClient.get<HybridAnalysisResult | null>(endpoint, { signal });
        if (signal?.aborted) return;
        setResult(isHybridAnalysisResult(data) ? data : null);
      } catch (err) {
        if (signal?.aborted || isCanceledError(err)) return;
        if (isNotFoundError(err)) {
          setResult(null);
          setErrorMessage(null);
        } else {
          setResult(null);
          setErrorMessage(getApiErrorMessage(err, 'Unable to load hybrid analysis.'));
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [endpoint, ticketId],
  );

  useEffect(() => {
    setShowTechnical(false);
    setResult(null);
    const controller = new AbortController();
    void fetchExisting(controller.signal);
    return () => {
      controller.abort();
    };
  }, [fetchExisting]);

  const handleRunAnalysis = async () => {
    if (!ticketId.trim() || running) return;
    setRunning(true);
    setErrorMessage(null);
    try {
      const { data } = await apiClient.post<HybridAnalysisResult>(endpoint, {});
      if (isHybridAnalysisResult(data)) {
        setResult(data);
      } else {
        setErrorMessage('Hybrid analysis returned an unexpected response.');
      }
    } catch (err) {
      setErrorMessage(getApiErrorMessage(err, 'Unable to run hybrid analysis.'));
    } finally {
      setRunning(false);
    }
  };

  if (loading) {
    return <SkeletonCard lines={4} />;
  }

  const decisionMeta = result ? DECISION_META[result.decision_state] : null;
  const issues = result?.issues ?? [];
  const missingInfo = result?.missing_information ?? {
    required_fields: [],
    missing_fields: [],
    questions: [],
  };
  const crossValidation = result?.cross_validation;
  const nlp = result?.nlp_details;
  const sensitiveIndicators = canViewSensitive ? (result?.sensitive_indicators ?? []) : [];
  const variantLabel = formatVariant(result?.language_variant);

  const primaryLocationParts = result
    ? [result.location?.landmark, result.location?.area, result.location?.district]
        .map((part) => (typeof part === 'string' ? part.trim() : ''))
        .filter(Boolean)
    : [];
  const candidateLocations = result?.location?.candidates?.filter((c) => c.trim()) ?? [];
  const hasLocationLine = primaryLocationParts.length > 0 || candidateLocations.length > 0;

  const hasHeuristicScore =
    result !== null &&
    typeof result.heuristic_score === 'number' &&
    Number.isFinite(result.heuristic_score);

  return (
    <section
      aria-label="Hybrid AI Analysis"
      className="bg-surface border border-line rounded-[12px] p-4 flex flex-col gap-4"
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-[8px] bg-raised border border-line text-ink inline-flex items-center justify-center shrink-0">
            <BrainCircuit className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold leading-5 text-ink">
              <Tr text="Hybrid AI Analysis" />
            </h2>
            <p className="text-[12px] leading-4 text-muted mt-0.5">
              <Tr text="spaCy + LLM + Policy Engine" />
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {decisionMeta ? (
            <StatusChip label={decisionMeta.label} tone={decisionMeta.tone} />
          ) : null}
          <Button
            size="sm"
            variant={result ? 'secondary' : 'primary'}
            loading={running}
            icon={
              result ? (
                <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <BrainCircuit className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
              )
            }
            onClick={() => void handleRunAnalysis()}
          >
            <Tr text={result ? 'Re-run Analysis' : 'Run Hybrid Analysis'} />
          </Button>
        </div>
      </div>

      {/* Error banner (non-404 errors only) */}
      {errorMessage ? (
        <div
          role="alert"
          className="rounded-[8px] border border-block/25 bg-block-bg text-block px-3 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[13px]"
        >
          <div className="flex items-start gap-2 min-w-0">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
            <span className="break-words">{errorMessage}</span>
          </div>
          {!result ? (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void fetchExisting()}
            >
              <Tr text="Retry" />
            </Button>
          ) : null}
        </div>
      ) : null}

      {/* Unanalyzed empty state */}
      {!result && !errorMessage ? (
        <div className="rounded-[10px] border border-line bg-raised px-4 py-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 min-w-0">
            <FileSearch className="w-4 h-4 text-muted shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-[13px] font-medium text-ink">
                <Tr text="No hybrid analysis recorded yet." />
              </p>
              <p className="text-[12px] text-muted mt-0.5">
                <Tr text="Run hybrid analysis to cross-check extracted entities, language variant, policy routing, and missing details." />
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* Analysis content */}
      {result ? (
        <div className="flex flex-col gap-4" aria-live="polite">
          {/* KPI strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
            <div className="rounded-[8px] border border-line bg-raised px-3 py-2.5 flex flex-col gap-1">
              <span className="text-[11px] font-semibold text-muted">
                <Tr text="Detected issues" />
              </span>
              <span className="text-[16px] font-semibold text-ink tabular-nums">
                {issues.length}
              </span>
            </div>

            <div className="rounded-[8px] border border-line bg-raised px-3 py-2.5 flex flex-col gap-1 min-w-0">
              <span className="text-[11px] font-semibold text-muted">
                <Tr text="Language" />
              </span>
              <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                <span className="text-[14px] font-semibold text-ink">
                  {formatLanguage(result.language)}
                </span>
                {variantLabel ? (
                  <span className="inline-flex items-center h-5 px-1.5 rounded-[6px] border border-line bg-surface text-muted text-[11px] font-medium whitespace-nowrap">
                    {variantLabel}
                  </span>
                ) : null}
              </div>
            </div>

            <div className="rounded-[8px] border border-line bg-raised px-3 py-2.5 flex flex-col gap-1 min-w-0">
              <span className="text-[11px] font-semibold text-muted">
                <Tr text="Policy" />
              </span>
              <span className="text-[14px] font-semibold text-ink font-mono-code truncate">
                {result.policy_version || '—'}
              </span>
            </div>

            {hasHeuristicScore ? (
              <div className="rounded-[8px] border border-line bg-raised px-3 py-2.5 flex flex-col gap-1 min-w-0">
                <span className="text-[11px] font-semibold text-muted">
                  <Tr text="Heuristic score (uncalibrated)" />
                </span>
                <span className="text-[16px] font-semibold text-ink tabular-nums">
                  {formatHeuristicScore(result.heuristic_score as number)}
                </span>
              </div>
            ) : null}
          </div>

          {/* Human review notice */}
          {result.human_review_reason ? (
            <div
              className={`rounded-[8px] border px-3 py-2.5 flex items-start gap-2 text-[13px] ${
                result.decision_state === 'NEEDS_HUMAN_REVIEW'
                  ? 'border-block/25 bg-block-bg text-block'
                  : 'border-ask/25 bg-ask-bg text-ask'
              }`}
            >
              <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
              <div className="min-w-0">
                <span className="font-semibold">
                  <Tr text="Human review required" />
                  {': '}
                </span>
                <span>{result.human_review_reason}</span>
              </div>
            </div>
          ) : null}

          {/* Sensitive indicators (authorized staff roles only) */}
          {canViewSensitive && sensitiveIndicators.length > 0 ? (
            <div
              data-testid="sensitive-indicators-panel"
              className="rounded-[8px] border border-ask/25 bg-ask-bg px-3 py-2.5 flex flex-col gap-1.5"
            >
              <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-ask">
                <Lock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <Tr text="Sensitive indicators (restricted to authorized staff)" />
              </div>
              <div className="flex flex-wrap gap-1.5">
                {sensitiveIndicators.map((indicator, idx) => (
                  <span
                    key={`${indicator}-${idx}`}
                    className="inline-flex items-center px-2 py-0.5 rounded-[6px] border border-ask/25 bg-surface text-ink text-[12px]"
                  >
                    {indicator}
                  </span>
                ))}
              </div>
            </div>
          ) : null}

          {/* Location line */}
          {hasLocationLine ? (
            <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink">
              <span className="inline-flex items-center gap-1.5 font-semibold text-muted">
                <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <Tr text="Location" />
                {':'}
              </span>
              {primaryLocationParts.length > 0 ? (
                <span>{primaryLocationParts.join(', ')}</span>
              ) : null}
              {candidateLocations.length > 0 ? (
                <span className="text-[12px] text-muted">
                  ({candidateLocations.join(' · ')})
                </span>
              ) : null}
            </div>
          ) : null}

          {/* Issues */}
          <div className="flex flex-col gap-2">
            <h3 className="text-[13px] font-semibold text-ink">
              <Tr text="Extracted issues" />
            </h3>
            {issues.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {issues.map((issue) => {
                  const deptLabel = issue.department?.trim() || 'Pending policy review';
                  const showSensitiveBadge = canViewSensitive && Boolean(issue.is_sensitive);
                  return (
                    <article
                      key={`${issue.issue_code}-${issue.issue_key}`}
                      className="rounded-[10px] border border-line bg-surface p-3 flex flex-col gap-2 min-w-0"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 flex flex-wrap items-center gap-1.5">
                          <span className="font-mono-code text-[11px] font-semibold text-muted">
                            {issue.issue_code}
                          </span>
                          <span className="text-[13px] font-semibold text-ink">
                            {humanizeToken(issue.category) || issue.issue_key}
                          </span>
                          {issue.category_id ? (
                            <span className="font-mono-code text-[11px] text-muted">
                              ({issue.category_id})
                            </span>
                          ) : null}
                        </div>
                        {showSensitiveBadge ? (
                          <span className="inline-flex items-center gap-1 h-5 px-2 rounded-[6px] border border-block/25 bg-block-bg text-block text-[11px] font-semibold whitespace-nowrap">
                            <Lock className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                            <Tr text="Sensitive" />
                          </span>
                        ) : null}
                      </div>

                      <p className="text-[13px] leading-5 text-ink">{issue.description}</p>

                      <div className="inline-flex items-center gap-1.5 text-[12px] text-muted">
                        <Building2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        <span>
                          {issue.department?.trim() ? (
                            deptLabel
                          ) : (
                            <Tr text="Pending policy review" />
                          )}
                        </span>
                      </div>

                      {issue.supporting_evidence?.trim() ? (
                        <blockquote className="m-0 border-l-2 border-line pl-2.5 text-[12px] leading-4 text-muted italic">
                          “{issue.supporting_evidence.trim()}”
                        </blockquote>
                      ) : null}
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="text-[13px] text-muted rounded-[8px] border border-line bg-raised px-3 py-2.5">
                <Tr text="No issues extracted from this grievance." />
              </p>
            )}
          </div>

          {/* Missing information & clarification questions */}
          {missingInfo.missing_fields.length > 0 || missingInfo.questions.length > 0 ? (
            <div className="rounded-[10px] border border-ask/25 bg-ask-bg p-3 flex flex-col gap-2">
              <h3 className="text-[13px] font-semibold text-ask">
                <Tr text="Missing required information" />
              </h3>

              {missingInfo.missing_fields.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {missingInfo.missing_fields.map((field) => (
                    <span
                      key={field}
                      className="inline-flex items-center px-2 py-0.5 rounded-[6px] border border-ask/25 bg-surface text-ink text-[12px] font-medium"
                    >
                      {humanizeToken(field)}
                    </span>
                  ))}
                </div>
              ) : null}

              {missingInfo.questions.length > 0 ? (
                <ul className="m-0 pl-4 list-disc flex flex-col gap-1 text-[13px] leading-5 text-ink">
                  {missingInfo.questions.map((question, idx) => (
                    <li key={`${idx}-${question}`}>{question}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          {/* Collapsible technical details (collapsed by default) */}
          <div className="border-t border-line pt-3">
            <button
              type="button"
              aria-expanded={showTechnical}
              onClick={() => setShowTechnical((prev) => !prev)}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-[8px] border border-line bg-raised text-[13px] font-semibold text-ink hover:opacity-90 transition-opacity duration-120 cursor-pointer"
            >
              <span className="inline-flex items-center gap-2">
                {showTechnical ? (
                  <ChevronDown className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
                )}
                <Tr text="Technical analysis details" />
              </span>
              {nlp ? (
                <span className="inline-flex items-center gap-1 text-[12px] font-medium text-muted tabular-nums">
                  <Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  {nlp.latency_ms} ms
                </span>
              ) : null}
            </button>

            {showTechnical ? (
              <div className="mt-3 rounded-[10px] border border-line bg-raised p-3.5 flex flex-col gap-4">
                {/* Runtime metadata */}
                {nlp ? (
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="text-[11px] font-semibold text-muted">
                        <Tr text="spaCy mode" />
                      </span>
                      <span className="text-[12px] text-ink font-mono-code truncate">
                        {nlp.spacy_mode || '—'}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="text-[11px] font-semibold text-muted">
                        <Tr text="Provider" />
                      </span>
                      <span className="text-[12px] text-ink truncate">
                        {nlp.provider_used || '—'}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="text-[11px] font-semibold text-muted">
                        <Tr text="Model" />
                      </span>
                      <span className="text-[12px] text-ink font-mono-code truncate">
                        {nlp.model_used || '—'}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="text-[11px] font-semibold text-muted">
                        <Tr text="Fallback" />
                      </span>
                      <span
                        className={`text-[12px] font-semibold ${
                          nlp.fallback_used ? 'text-ask' : 'text-ink'
                        }`}
                      >
                        <Tr text={nlp.fallback_used ? 'Fallback used' : 'Primary'} />
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="text-[11px] font-semibold text-muted">
                        <Tr text="Latency" />
                      </span>
                      <span className="text-[12px] text-ink font-mono-code tabular-nums">
                        {nlp.latency_ms} ms
                      </span>
                    </div>
                  </div>
                ) : null}

                {/* Cross-validation consistency flags */}
                {crossValidation ? (
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap gap-1.5">
                      <ConsistencyChip
                        label="Negation consistent"
                        ok={crossValidation.negation_consistent}
                      />
                      <ConsistencyChip
                        label="Location consistent"
                        ok={crossValidation.location_consistent}
                      />
                      <ConsistencyChip
                        label="Duration consistent"
                        ok={crossValidation.duration_consistent}
                      />
                      <ConsistencyChip
                        label="Category grounded"
                        ok={crossValidation.category_grounded}
                      />
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <DetailChipList
                        title="Agreements"
                        items={crossValidation.agreements}
                        tone="allow"
                      />
                      <DetailChipList
                        title="Disagreements"
                        items={crossValidation.disagreements}
                        tone="block"
                      />
                    </div>
                  </div>
                ) : null}

                {/* NLP extractions */}
                {nlp ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 border-t border-line pt-3">
                    <DetailChipList
                      title="Entities"
                      items={nlp.entities.map((ent) => `${ent.label}: ${ent.text}`)}
                    />
                    <DetailChipList title="Negations" items={nlp.negations} tone="ask" />
                    <DetailChipList
                      title="Temporal expressions"
                      items={nlp.temporal_expressions}
                    />
                    <DetailChipList title="Numeric values" items={nlp.numeric_values} />
                    <DetailChipList
                      title="Infrastructure terms"
                      items={nlp.infrastructure_terms}
                    />
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  );
};

export default HybridAiAnalysisCard;
