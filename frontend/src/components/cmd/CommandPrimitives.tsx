import React from 'react';
import {
  ChartColumn, ChartPie, Activity, Database, FileText, FolderSearch, Inbox, MapPinned, Send, SlidersHorizontal, LayoutDashboard,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Flame,
  Frown,
  Info,
  Meh,
  RefreshCw,
  ShieldAlert,
  Smile,
} from 'lucide-react';
import { useLocation } from 'react-router-dom';
import type { PriorityBand, PriorityFactors, SentimentInfo } from '../../api/types';
import { useTr } from '../../i18n/TranslatorProvider';
import { Button, Card } from '../ui/Primitives';

/* =========================================================
   PageHeader
   ========================================================= */
export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({ title, subtitle, actions }) => {
  const section = useLocation().pathname.split('/')[2];
  const Icon = ({ analytics: ChartColumn, reports: ChartPie, queue: Inbox, cases: FolderSearch, duplicates: MapPinned, sla: Activity,
    actions: Send, assets: Database, audit: FileText, policy: SlidersHorizontal } as Record<string, typeof Inbox>)[section] ?? LayoutDashboard;
  const trTitle = useTr(title);
  const trSubtitle = useTr(subtitle ?? '');

  return (
    <div className="workspace-heading">
      <div className="workspace-heading-main">
        <span className="workspace-mark"><Icon aria-hidden="true" /></span>
        <div className="min-w-0">
        <h1 className="font-semibold text-ink">
          {trTitle}
        </h1>
        {subtitle ? (
          <p className="text-[13px] leading-5 mt-0.5 text-muted">{trSubtitle}</p>
        ) : null}
      </div>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
};

/* =========================================================
   PriorityChip (Rule 02 holistic score + strict allow/ask/block)
   ========================================================= */
export const PriorityChip: React.FC<{
  score: number;
  band: PriorityBand;
  factors?: PriorityFactors;
}> = ({ score, band, factors }) => {
  const trBand = useTr(band);

  const tone =
    band === 'CRITICAL'
      ? { cls: 'bg-block-bg text-block border-block/25', Icon: Flame }
      : band === 'HIGH'
        ? { cls: 'bg-ask-bg text-ask border-ask/25', Icon: AlertTriangle }
        : band === 'MEDIUM'
          ? { cls: 'bg-raised text-ink border-line', Icon: Info }
          : { cls: 'bg-allow-bg text-allow border-allow/25', Icon: CheckCircle2 };

  const Icon = tone.Icon;

  const tooltip = factors && (factors.safety_risk !== undefined || factors.service_impact !== undefined)
    ? `Priority (${Math.round(score)}/100): Severity ${factors.severity ?? '—'} (40%) + Urgency ${factors.urgency ?? '—'} (25%) + Safety Risk ${factors.safety_risk ?? '—'} (20%) + Service Impact ${factors.service_impact ?? '—'} (15%). Duplicate count excluded.`
    : factors && (factors.severity !== undefined || factors.urgency !== undefined)
      ? `Rule 02 Priority (${Math.round(score)}/100): Severity ${factors.severity ?? '—'} (40%) + Urgency ${factors.urgency ?? '—'} (35%) + Affected pop. ${factors.affected_population ?? '—'} (25%). Duplicate count excluded.`
      : `Rule 02 Holistic Priority (${Math.round(score)}/100) — excludes duplicate complaint count`;

  return (
    <span
      title={tooltip}
      className={`inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] border text-[12px] font-semibold whitespace-nowrap tabular-nums ${tone.cls}`}
    >
      <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <span>{Math.round(score)}</span>
      <span className="opacity-85">{trBand}</span>
    </span>
  );
};

/* =========================================================
   SentimentChip (Rule 04 AI Estimate — decoupled from priority)
   ========================================================= */
const SENTIMENT_LABELS: Record<string, string> = {
  POSITIVE: 'Positive',
  NEUTRAL: 'Neutral',
  NEGATIVE: 'Negative',
  STRONGLY_NEGATIVE: 'Strongly negative',
  MIXED: 'Mixed',
  DISTRESSED: 'Negative',
  UNKNOWN: 'Unknown',
};

export const SentimentChip: React.FC<{ sentiment: SentimentInfo }> = ({ sentiment }) => {
  const rawLabel = (sentiment.label || 'UNKNOWN').toUpperCase();
  const displayLabel = SENTIMENT_LABELS[rawLabel] ?? 'Unknown';
  const trLabel = useTr(displayLabel);
  const trAiNote = useTr('AI estimate');

  const meta =
    rawLabel === 'DISTRESSED' || rawLabel === 'STRONGLY_NEGATIVE'
      ? { cls: 'bg-block-bg text-block border-block/25', Icon: AlertCircle }
      : rawLabel === 'NEGATIVE' || rawLabel === 'MIXED'
        ? { cls: 'bg-ask-bg text-ask border-ask/25', Icon: Frown }
        : rawLabel === 'POSITIVE'
          ? { cls: 'bg-allow-bg text-allow border-allow/25', Icon: Smile }
          : { cls: 'bg-raised text-muted border-line', Icon: Meh };

  const Icon = meta.Icon;
  const isUnknown = rawLabel === 'UNKNOWN' || !(sentiment.score > 0);
  const hasConfidenceMeaning = sentiment.score_meaning === 'confidence_estimate';
  const scorePct = Math.round(
    Math.min(100, Math.max(0, sentiment.score <= 1 ? sentiment.score * 100 : sentiment.score)),
  );
  const ctxHint = sentiment.emotional_context ? ` · ${sentiment.emotional_context}` : '';
  const indicatorsHint = sentiment.indicators?.length
    ? ` Indicators: ${sentiment.indicators.join(', ')}.`
    : '';
  const explHint = sentiment.explanation ? ` ${sentiment.explanation}` : '';
  const scoreMeaningNote = isUnknown
    ? 'Sentiment unavailable or unreliable.'
    : hasConfidenceMeaning
      ? `Confidence estimate: ${scorePct}%.`
      : `Model estimate: ${sentiment.score.toFixed(2)}.`;

  return (
    <div className="inline-flex flex-col items-start gap-0.5">
      <span
        title={`AI-estimated sentiment (unverified)${ctxHint}. ${scoreMeaningNote}${indicatorsHint}${explHint} Independent of priority and routing.`}
        className={`inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] border text-[12px] font-medium whitespace-nowrap ${meta.cls}`}
      >
        <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <span>{trLabel}</span>
      </span>
      {!isUnknown && hasConfidenceMeaning ? (
        <span className="text-[10px] text-muted tabular-nums">
          {scorePct}% confidence
        </span>
      ) : null}
      <span className="inline-flex items-center gap-1 text-[10px] text-muted">
        <ShieldAlert className="w-2.5 h-2.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <span>{trAiNote}</span>
      </span>
    </div>
  );
};

/* =========================================================
   EmptyState & ErrorBanner
   ========================================================= */
export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => {
  const trTitle = useTr(title);
  const trDesc = useTr(description ?? '');

  return (
    <Card className="py-10 px-6">
      <div className="flex flex-col items-center text-center gap-3 max-w-[460px] mx-auto">
        <div className="w-12 h-12 rounded-[12px] bg-raised text-muted border border-line inline-flex items-center justify-center">
          {icon}
        </div>
        <h3 className="text-[16px] font-semibold text-ink">{trTitle}</h3>
        {description ? (
          <p className="text-[13px] leading-5 text-muted">{trDesc}</p>
        ) : null}
        {action ? <div className="pt-1">{action}</div> : null}
      </div>
    </Card>
  );
};

export const ErrorBanner: React.FC<{
  message: string;
  onRetry?: () => void;
}> = ({ message, onRetry }) => {
  const trRetry = useTr('Retry');
  return (
    <div
      role="alert"
      className="rounded-[12px] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-block-bg border border-block text-block"
    >
      <div className="flex items-start gap-2.5 text-[13px] font-medium">
        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
        <span>{message}</span>
      </div>
      {onRetry ? (
        <Button
          variant="secondary"
          size="sm"
          onClick={onRetry}
          icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />}
        >
          {trRetry}
        </Button>
      ) : null}
    </div>
  );
};
