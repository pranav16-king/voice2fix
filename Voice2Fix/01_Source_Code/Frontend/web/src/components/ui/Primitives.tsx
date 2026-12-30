import React, { useEffect, useId } from 'react';
import {
  AlertTriangle,
  Bot,
  Building2,
  Check,
  Clock,
  HelpCircle,
  Info,
  Loader2,
  ShieldAlert,
  User,
  UserCheck,
  X,
} from 'lucide-react';
import type { ActorType } from '../../api/types';
import { useTr } from '../../i18n/TranslatorProvider';

/* =========================================================
   Button (36px min touch target, strict accent/neutral tokens)
   ========================================================= */
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md';
  loading?: boolean;
  icon?: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  icon,
  children,
  className = '',
  type = 'button',
  ...rest
}) => {
  const isDisabled = disabled || loading;

  const sizeClass =
    size === 'sm'
      ? 'h-9 px-3 text-[13px] rounded-[8px]'
      : 'h-10 px-4 text-[14px] rounded-[8px] min-w-[96px]';

  const variantClass = isDisabled
    ? 'bg-raised text-muted border border-line opacity-60'
    : variant === 'primary'
      ? 'bg-accent text-on-accent border border-transparent hover:opacity-90'
      : variant === 'danger'
        ? 'bg-block-bg text-block border border-block hover:opacity-90'
        : variant === 'secondary'
          ? 'bg-surface text-ink border border-line hover:bg-raised'
          : 'bg-transparent text-ink border border-transparent hover:bg-raised';

  return (
    <button
      type={type}
      disabled={isDisabled}
      className={`inline-flex items-center justify-center gap-2 font-semibold whitespace-nowrap select-none transition-[background-color,color,transform,opacity] duration-120 ease-out active:scale-[0.98] disabled:pointer-events-none cursor-pointer ${sizeClass} ${variantClass} ${className}`}
      {...rest}
    >
      {loading ? (
        <Loader2 className="w-4 h-4 animate-spin shrink-0" strokeWidth={1.75} aria-hidden="true" />
      ) : icon ? (
        <span className="shrink-0 inline-flex items-center">{icon}</span>
      ) : null}
      <span className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap">
        {children}
      </span>
    </button>
  );
};

/* =========================================================
   Card (12px radius, 1px hairline border, no heavy shadows)
   ========================================================= */
export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  padding?: 'none' | 'sm' | 'md';
}

export const Card: React.FC<CardProps> = ({
  padding = 'md',
  children,
  className = '',
  style,
  ...rest
}) => {
  const padClass = padding === 'none' ? '' : 'p-4';
  return (
    <div
      style={style}
      className={`workspace-card bg-surface border border-line rounded-[12px] ${padClass} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
};

/* =========================================================
   Input / Select / Textarea
   ========================================================= */
export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
  leftIcon?: React.ReactNode;
  rightElement?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, hint, leftIcon, rightElement, id, className = '', ...rest }, ref) => {
    const generatedId = useId();
    const inputId = id ?? `in-${generatedId}`;
    return (
      <div className="flex flex-col gap-1.5 w-full">
        {label ? (
          <label
            htmlFor={inputId}
            className="text-[13px] font-semibold leading-5 text-ink"
          >
            {label}
          </label>
        ) : null}
        <div className="relative flex items-center">
          {leftIcon ? (
            <span className="absolute left-3 inline-flex items-center pointer-events-none text-muted">
              {leftIcon}
            </span>
          ) : null}
          <input
            ref={ref}
            id={inputId}
            className={`w-full h-10 rounded-[8px] text-[14px] bg-surface text-ink border transition-colors duration-120 placeholder:text-muted ${
              error ? 'border-block' : 'border-line'
            } ${leftIcon ? 'pl-9' : 'pl-3'} ${rightElement ? 'pr-9' : 'pr-3'} ${className}`}
            {...rest}
          />
          {rightElement ? (
            <span className="absolute right-2.5 inline-flex items-center">
              {rightElement}
            </span>
          ) : null}
        </div>
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px] text-block">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : hint ? (
          <p className="text-[12px] text-muted">{hint}</p>
        ) : null}
      </div>
    );
  },
);
Input.displayName = 'Input';

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  ({ label, error, hint, id, className = '', children, ...rest }, ref) => {
    const generatedId = useId();
    const selectId = id ?? `sel-${generatedId}`;
    return (
      <div className="flex flex-col gap-1.5 w-full">
        {label ? (
          <label
            htmlFor={selectId}
            className="text-[13px] font-semibold leading-5 text-ink"
          >
            {label}
          </label>
        ) : null}
        <select
          ref={ref}
          id={selectId}
          className={`w-full h-10 px-3 rounded-[8px] text-[14px] bg-surface text-ink border transition-colors duration-120 ${
            error ? 'border-block' : 'border-line'
          } ${className}`}
          {...rest}
        >
          {children}
        </select>
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px] text-block">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : hint ? (
          <p className="text-[12px] text-muted">{hint}</p>
        ) : null}
      </div>
    );
  },
);
Select.displayName = 'Select';

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, error, id, className = '', ...rest }, ref) => {
    const generatedId = useId();
    const areaId = id ?? `ta-${generatedId}`;
    return (
      <div className="flex flex-col gap-1.5 w-full">
        {label ? (
          <label
            htmlFor={areaId}
            className="text-[13px] font-semibold leading-5 text-ink"
          >
            {label}
          </label>
        ) : null}
        <textarea
          ref={ref}
          id={areaId}
          className={`w-full min-h-[96px] p-3 rounded-[8px] text-[14px] leading-[22px] bg-surface text-ink border transition-colors duration-120 placeholder:text-muted ${
            error ? 'border-block' : 'border-line'
          } ${className}`}
          {...rest}
        />
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px] text-block">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : null}
      </div>
    );
  },
);
Textarea.displayName = 'Textarea';

/* =========================================================
   DecisionBadge & StatusChip (icon + label + allow/block/ask tokens)
   ========================================================= */
export type StatusTone = 'success' | 'warning' | 'danger' | 'info' | 'primary' | 'neutral';

export function inferStatusTone(status: string): StatusTone {
  const s = status.toUpperCase();
  if (s === 'ALLOW' || s === 'RESOLVED' || s === 'COMPLETED' || s === 'CLOSED' || s === 'VERIFIED' || s === 'INTACT' || s === 'LIVE' || s === 'YES') {
    return 'success';
  }
  if (s === 'BLOCK' || s === 'DISPUTED' || s === 'REOPENED' || s === 'CRITICAL' || s === 'BREACHED' || s === 'ESCALATED' || s === 'REJECTED' || s === 'SEVERE' || s === 'BROKEN' || s === 'NO') {
    return 'danger';
  }
  if (s === 'ASK' || s === 'HIGH' || s === 'AT_RISK' || s === 'PENDING' || s === 'PENDING_CITIZEN' || s === 'UNCLEAR' || s === 'IN_REVIEW' || s === 'HUMAN_REVIEW' || s === 'RECEIVED' || s === 'IN_PROGRESS' || s === 'ACCEPTED' || s === 'ASSIGNED' || s === 'OPEN') {
    return 'warning';
  }
  return 'neutral';
}

export interface StatusChipProps {
  label: string;
  tone?: StatusTone;
  icon?: React.ReactNode;
  pill?: boolean;
  className?: string;
}

export const StatusChip: React.FC<StatusChipProps> = ({
  label,
  tone,
  icon,
  pill = false,
  className = '',
}) => {
  const translatedLabel = useTr(label);
  const resolvedTone = tone ?? inferStatusTone(label);

  const toneClass =
    resolvedTone === 'success'
      ? 'bg-allow-bg text-allow border-allow/25'
      : resolvedTone === 'danger'
        ? 'bg-block-bg text-block border-block/25'
        : resolvedTone === 'warning' || resolvedTone === 'info'
          ? 'bg-ask-bg text-ask border-ask/25'
          : resolvedTone === 'primary'
            ? 'bg-accent text-on-accent border-transparent'
            : 'bg-raised text-muted border-line';

  const defaultIcon =
    resolvedTone === 'success' ? (
      <Check className="w-3.5 h-3.5 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    ) : resolvedTone === 'danger' ? (
      <X className="w-3.5 h-3.5 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    ) : resolvedTone === 'warning' ? (
      <HelpCircle className="w-3.5 h-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
    ) : resolvedTone === 'info' ? (
      <Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    ) : (
      <Info className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    );

  return (
    <span
      className={`inline-flex items-center gap-1.5 h-6 px-2.5 text-[12px] font-semibold leading-none whitespace-nowrap shrink-0 tabular-nums border ${
        pill ? 'rounded-full' : 'rounded-[6px]'
      } ${toneClass} ${className}`}
    >
      {icon ?? defaultIcon}
      <span>{translatedLabel}</span>
    </span>
  );
};

export const DecisionBadge: React.FC<{
  decision: 'ALLOW' | 'BLOCK' | 'ASK' | string;
  label?: string;
  className?: string;
}> = ({ decision, label, className = '' }) => {
  const upper = decision.toUpperCase();
  const tone: StatusTone =
    upper.includes('ALLOW') || upper.includes('AUTO') || upper.includes('VERIFIED')
      ? 'success'
      : upper.includes('BLOCK') || upper.includes('REJECT') || upper.includes('BREACH')
        ? 'danger'
        : 'warning';
  return <StatusChip label={label ?? upper} tone={tone} className={className} />;
};

/* =========================================================
   ActorBadge (AI_SYSTEM / HUMAN / CITIZEN / DEPARTMENT / SYSTEM)
   ========================================================= */
export interface ActorBadgeProps {
  actor: ActorType;
  detail?: string;
  model?: string;
  confidence?: number;
}

export const ActorBadge: React.FC<ActorBadgeProps> = ({
  actor,
  detail,
  model,
  confidence,
}) => {
  const actorLabel = useTr(actor);

  const config: Record<
    ActorType,
    { icon: React.ReactNode; cls: string; title: string }
  > = {
    AI_SYSTEM: {
      icon: <Bot className="w-3.5 h-3.5 shrink-0 text-ink" strokeWidth={1.75} aria-hidden="true" />,
      cls: 'bg-raised text-ink border-line',
      title: [model ? `Model: ${model}` : '', confidence !== undefined ? `Confidence: ${confidence.toFixed(2)}` : '']
        .filter(Boolean)
        .join(' · ') || 'Automated AI system action',
    },
    HUMAN: {
      icon: <UserCheck className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      cls: 'bg-allow-bg text-allow border-allow/25',
      title: detail ? `Officer: ${detail}` : 'Human officer action',
    },
    CITIZEN: {
      icon: <User className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      cls: 'bg-ask-bg text-ask border-ask/25',
      title: 'Citizen submission or confirmation',
    },
    DEPARTMENT: {
      icon: <Building2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      cls: 'bg-surface text-ink border-line',
      title: 'Department operational update',
    },
    SYSTEM: {
      icon: <Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      cls: 'bg-raised text-muted border-line',
      title: 'Scheduled system action',
    },
  };

  const c = config[actor];

  return (
    <span
      title={c.title}
      className={`inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] border text-[12px] font-semibold whitespace-nowrap shrink-0 tabular-nums ${c.cls}`}
    >
      {c.icon}
      <span>{detail && actor === 'HUMAN' ? detail : actorLabel}</span>
      {actor === 'AI_SYSTEM' && confidence !== undefined ? (
        <span className="font-mono-code text-[11px] text-muted">{confidence.toFixed(2)}</span>
      ) : null}
    </span>
  );
};

/* =========================================================
   UnverifiedAiBadge (Responsible AI Rule 04)
   ========================================================= */
export const UnverifiedAiBadge: React.FC<{ label?: string; className?: string }> = ({
  label = 'AI-generated, unverified',
  className = '',
}) => {
  const translated = useTr(label);
  return (
    <span
      className={`inline-flex items-center gap-1 h-5 px-2 rounded-[6px] border border-line bg-raised text-muted text-[11px] font-semibold whitespace-nowrap ${className}`}
      title="Generated by AI and requires human verification before treating as established fact"
    >
      <ShieldAlert className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <span>{translated}</span>
    </span>
  );
};

/* =========================================================
   SkeletonCard
   ========================================================= */
export const SkeletonCard: React.FC<{ lines?: number; className?: string }> = ({
  lines = 3,
  className = '',
}) => {
  return (
    <Card className={className} aria-busy="true" aria-label="Loading content">
      <div className="flex flex-col gap-3">
        <div className="v2f-skeleton h-4 w-2/5 rounded-[6px]" />
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className="v2f-skeleton h-3.5 rounded-[6px]"
            style={{ width: idx === lines - 1 ? '65%' : '100%' }}
          />
        ))}
      </div>
    </Card>
  );
};

/* =========================================================
   Modal
   ========================================================= */
export interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  size?: 'md' | 'lg';
  children: React.ReactNode;
}

export const Modal: React.FC<ModalProps> = ({
  open,
  onClose,
  title,
  subtitle,
  size = 'md',
  children,
}) => {
  const trClose = useTr('Close');

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown, true);
    return () => document.removeEventListener('keydown', onKeyDown, true);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end md:items-center justify-center p-0 md:p-6 bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-labelledby="v2f-modal-title"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className={`w-full ${
          size === 'lg' ? 'md:max-w-[720px]' : 'md:max-w-[520px]'
        } max-h-[90dvh] flex flex-col rounded-t-[16px] md:rounded-[12px] overflow-hidden bg-surface border border-line`}
      >
        <div className="flex items-start justify-between gap-4 px-5 py-4 bg-surface hairline-b">
          <div className="min-w-0">
            <h2
              id="v2f-modal-title"
              className="text-[18px] font-semibold leading-6 text-ink"
            >
              {title}
            </h2>
            {subtitle ? (
              <p className="text-[13px] mt-0.5 text-muted">{subtitle}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={trClose}
            className="w-9 h-9 rounded-[8px] inline-flex items-center justify-center shrink-0 transition-colors duration-120 hover:bg-raised text-muted cursor-pointer"
          >
            <X className="w-5 h-5" strokeWidth={1.75} />
          </button>
        </div>
        <div className="p-5 overflow-y-auto bg-surface text-ink">{children}</div>
      </div>
    </div>
  );
};
