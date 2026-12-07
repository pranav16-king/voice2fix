import React from 'react';
import {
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
import type { PriorityBand, PriorityFactors, SentimentInfo } from '../../api/types';
import { useTr } from '../../i18n/TranslatorProvider';
import { Button, Card } from '../ui/Primitives';

/* =========================================================
   PageHeader (56-72px clean header)
   ========================================================= */
export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({ title, subtitle, actions }) => {
  const trTitle = useTr(title);
  const trSubtitle = useTr(subtitle ?? '');

  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 min-h-[56px]">
      <div className="min-w-0">
        <h1
          className="text-[22px] lg:text-[24px] font-bold leading-8 truncate"
          style={{ color: 'var(--text)' }}
        >
          {trTitle}
        </h1>
        {subtitle ? (
          <p className="text-[13px] lg:text-[14px] leading-5 mt-0.5" style={{ color: 'var(--text-muted)' }}>
            {trSubtitle}
          </p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div> : null}
    </div>
  );
};

/* =========================================================
   PriorityChip (Rule 02 holistic score + tooltip)
   ========================================================= */
export const PriorityChip: React.FC<{
  score: number;
  band: PriorityBand;
  factors?: PriorityFactors;
}> = ({ score, band, factors }) => {
  const trBand = useTr(band);

  const tone =
    band === 'CRITICAL'
      ? { bg: 'var(--danger-bg)', fg: 'var(--danger)', Icon: Flame }
      : band === 'HIGH'
        ? { bg: 'var(--warning-bg)', fg: 'var(--warning)', Icon: AlertTriangle }
        : band === 'MEDIUM'
          ? { bg: 'var(--info-bg)', fg: 'var(--info)', Icon: Info }
          : { bg: 'var(--surface-alt)', fg: 'var(--text-muted)', Icon: CheckCircle2 };

  const Icon = tone.Icon;

  const tooltip = factors && (factors.severity !== undefined || factors.urgency !== undefined)
    ? `Rule 02 Priority (${Math.round(score)}/100): Severity ${factors.severity ?? '—'} (40%) + Urgency ${factors.urgency ?? '—'} (35%) + Affected pop. ${factors.affected_population ?? '—'} (25%). Duplicate count excluded.`
    : `Rule 02 Holistic Priority (${Math.round(score)}/100) — excludes duplicate complaint count`;

  return (
    <span
      title={tooltip}
      style={{
        backgroundColor: tone.bg,
        color: tone.fg,
        border: '1px solid var(--border)',
      }}
      className="inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] text-[12px] font-semibold whitespace-nowrap tabular-nums"
    >
      <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <span>{Math.round(score)}</span>
      <span className="opacity-85">{trBand}</span>
    </span>
  );
};

/* =========================================================
   SentimentChip (Rule 04 AI Estimate)
   ========================================================= */
export const SentimentChip: React.FC<{ sentiment: SentimentInfo }> = ({ sentiment }) => {
  const label = sentiment.label.toUpperCase();
  const trLabel = useTr(label);
  const trAiNote = useTr('AI estimate');

  const meta =
    label === 'DISTRESSED'
      ? { bg: 'var(--danger-bg)', fg: 'var(--danger)', Icon: AlertCircle }
      : label === 'NEGATIVE'
        ? { bg: 'var(--warning-bg)', fg: 'var(--warning)', Icon: Frown }
        : label === 'POSITIVE'
          ? { bg: 'var(--success-bg)', fg: 'var(--success)', Icon: Smile }
          : { bg: 'var(--surface-alt)', fg: 'var(--text-muted)', Icon: Meh };

  const Icon = meta.Icon;

  return (
    <div className="inline-flex flex-col items-start gap-0.5">
      <span
        title={`AI-estimated sentiment (unverified). Score: ${sentiment.score.toFixed(2)}. Does not alter priority directly.`}
        style={{
          backgroundColor: meta.bg,
          color: meta.fg,
          border: '1px solid var(--border)',
        }}
        className="inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] text-[12px] font-semibold whitespace-nowrap tabular-nums"
      >
        <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <span>{trLabel}</span>
        <span className="font-mono-code text-[11px] opacity-80">{sentiment.score.toFixed(2)}</span>
      </span>
      <span className="inline-flex items-center gap-1 text-[10px]" style={{ color: 'var(--text-muted)' }}>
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
        <div
          className="w-12 h-12 rounded-[12px] inline-flex items-center justify-center"
          style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
        >
          {icon}
        </div>
        <h3 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
          {trTitle}
        </h3>
        {description ? (
          <p className="text-[13px] leading-5" style={{ color: 'var(--text-muted)' }}>
            {trDesc}
          </p>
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
      className="rounded-[12px] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
      style={{
        backgroundColor: 'var(--danger-bg)',
        border: '1px solid var(--danger)',
        color: 'var(--danger)',
      }}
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
