import React, { useEffect, useId } from 'react';
import {
  AlertTriangle,
  Bot,
  Building2,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  ShieldAlert,
  User,
  UserCheck,
  X,
  XCircle,
} from 'lucide-react';
import type { ActorType } from '../../api/types';
import { useTr } from '../../i18n/TranslatorProvider';

/* =========================================================
   Button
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
      ? 'h-9 md:h-8 px-3 text-[13px] rounded-[10px]'
      : 'h-11 md:h-10 px-5 text-[14px] rounded-[12px] min-w-[96px]';

  const variantStyle: React.CSSProperties =
    variant === 'primary'
      ? {
          backgroundColor: isDisabled ? 'var(--surface-alt)' : 'var(--primary)',
          color: isDisabled ? 'var(--text-disabled)' : 'var(--on-primary)',
          border: '1px solid transparent',
        }
      : variant === 'danger'
        ? {
            backgroundColor: isDisabled ? 'var(--surface-alt)' : 'var(--danger-bg)',
            color: isDisabled ? 'var(--text-disabled)' : 'var(--danger)',
            border: '1px solid var(--danger)',
          }
        : variant === 'secondary'
          ? {
              backgroundColor: 'var(--surface)',
              color: isDisabled ? 'var(--text-disabled)' : 'var(--text)',
              border: '1px solid var(--border)',
            }
          : {
              backgroundColor: 'transparent',
              color: isDisabled ? 'var(--text-disabled)' : 'var(--primary-text)',
              border: '1px solid transparent',
            };

  return (
    <button
      type={type}
      disabled={isDisabled}
      style={variantStyle}
      className={`inline-flex items-center justify-center gap-2 font-semibold whitespace-nowrap select-none transition-[background-color,color,transform,opacity] duration-120 ease-out active:scale-[0.97] disabled:pointer-events-none cursor-pointer ${sizeClass} ${className}`}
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
   Card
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
  const padClass = padding === 'none' ? '' : padding === 'sm' ? 'p-4' : 'p-4 lg:p-5';
  return (
    <div
      style={{
        backgroundColor: 'var(--surface)',
        border: '1px solid var(--border)',
        boxShadow: 'var(--shadow-e1)',
        ...style,
      }}
      className={`rounded-[16px] ${padClass} ${className}`}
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
            className="text-[13px] font-semibold leading-5"
            style={{ color: 'var(--text)' }}
          >
            {label}
          </label>
        ) : null}
        <div className="relative flex items-center">
          {leftIcon ? (
            <span
              className="absolute left-3.5 inline-flex items-center pointer-events-none"
              style={{ color: 'var(--text-muted)' }}
            >
              {leftIcon}
            </span>
          ) : null}
          <input
            ref={ref}
            id={inputId}
            style={{
              backgroundColor: 'var(--surface)',
              color: 'var(--text)',
              border: `1px solid ${error ? 'var(--danger)' : 'var(--border)'}`,
            }}
            className={`w-full h-11 md:h-10 rounded-[12px] text-[14px] transition-colors duration-120 placeholder:text-[var(--text-muted)] ${
              leftIcon ? 'pl-10' : 'pl-3.5'
            } ${rightElement ? 'pr-10' : 'pr-3.5'} ${className}`}
            {...rest}
          />
          {rightElement ? (
            <span className="absolute right-2.5 inline-flex items-center">
              {rightElement}
            </span>
          ) : null}
        </div>
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px]" style={{ color: 'var(--danger)' }}>
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : hint ? (
          <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
            {hint}
          </p>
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
            className="text-[13px] font-semibold leading-5"
            style={{ color: 'var(--text)' }}
          >
            {label}
          </label>
        ) : null}
        <select
          ref={ref}
          id={selectId}
          style={{
            backgroundColor: 'var(--surface)',
            color: 'var(--text)',
            border: `1px solid ${error ? 'var(--danger)' : 'var(--border)'}`,
          }}
          className={`w-full h-11 md:h-10 px-3.5 rounded-[12px] text-[14px] transition-colors duration-120 ${className}`}
          {...rest}
        >
          {children}
        </select>
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px]" style={{ color: 'var(--danger)' }}>
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : hint ? (
          <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
            {hint}
          </p>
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
            className="text-[13px] font-semibold leading-5"
            style={{ color: 'var(--text)' }}
          >
            {label}
          </label>
        ) : null}
        <textarea
          ref={ref}
          id={areaId}
          style={{
            backgroundColor: 'var(--surface)',
            color: 'var(--text)',
            border: `1px solid ${error ? 'var(--danger)' : 'var(--border)'}`,
          }}
          className={`w-full min-h-[96px] p-3.5 rounded-[12px] text-[14px] leading-[22px] transition-colors duration-120 placeholder:text-[var(--text-muted)] ${className}`}
          {...rest}
        />
        {error ? (
          <p className="inline-flex items-center gap-1.5 text-[12px]" style={{ color: 'var(--danger)' }}>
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
   StatusChip (icon + text + semantic status color)
   ========================================================= */
export type StatusTone = 'success' | 'warning' | 'danger' | 'info' | 'primary' | 'neutral';

export function inferStatusTone(status: string): StatusTone {
  const s = status.toUpperCase();
  if (s === 'RESOLVED' || s === 'COMPLETED' || s === 'CLOSED' || s === 'YES') return 'success';
  if (s === 'DISPUTED' || s === 'REOPENED' || s === 'CRITICAL' || s === 'BREACHED' || s === 'ESCALATED' || s === 'NO') {
    return 'danger';
  }
  if (s === 'HIGH' || s === 'AT_RISK' || s === 'PENDING' || s === 'PENDING_CITIZEN' || s === 'UNCLEAR') {
    return 'warning';
  }
  if (s === 'IN_PROGRESS' || s === 'ACCEPTED' || s === 'ASSIGNED' || s === 'IN_REVIEW') return 'info';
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

  const toneStyles: Record<StatusTone, { bg: string; fg: string; border: string }> = {
    success: { bg: 'var(--success-bg)', fg: 'var(--success)', border: 'transparent' },
    warning: { bg: 'var(--warning-bg)', fg: 'var(--warning)', border: 'transparent' },
    danger: { bg: 'var(--danger-bg)', fg: 'var(--danger)', border: 'transparent' },
    info: { bg: 'var(--info-bg)', fg: 'var(--info)', border: 'transparent' },
    primary: { bg: 'var(--primary-soft)', fg: 'var(--primary-text)', border: 'transparent' },
    neutral: { bg: 'var(--surface-alt)', fg: 'var(--text-muted)', border: 'var(--border)' },
  };

  const defaultIcon =
    resolvedTone === 'success' ? (
      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    ) : resolvedTone === 'danger' ? (
      <XCircle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    ) : resolvedTone === 'warning' ? (
      <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    ) : resolvedTone === 'info' ? (
      <Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    ) : (
      <Info className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    );

  const st = toneStyles[resolvedTone];

  return (
    <span
      style={{
        backgroundColor: st.bg,
        color: st.fg,
        border: `1px solid ${st.border}`,
      }}
      className={`inline-flex items-center gap-1.5 h-6 px-2.5 text-[12px] font-semibold leading-none whitespace-nowrap shrink-0 tabular-nums ${
        pill ? 'rounded-full' : 'rounded-[6px]'
      } ${className}`}
    >
      {icon ?? defaultIcon}
      <span>{translatedLabel}</span>
    </span>
  );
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
    { icon: React.ReactNode; bg: string; fg: string; title: string }
  > = {
    AI_SYSTEM: {
      icon: <Bot className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      bg: 'var(--primary-soft)',
      fg: 'var(--primary-text)',
      title: [model ? `Model: ${model}` : '', confidence !== undefined ? `Confidence: ${confidence.toFixed(2)}` : '']
        .filter(Boolean)
        .join(' · ') || 'Automated AI system action',
    },
    HUMAN: {
      icon: <UserCheck className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      bg: 'var(--success-bg)',
      fg: 'var(--success)',
      title: detail ? `Officer: ${detail}` : 'Human officer action',
    },
    CITIZEN: {
      icon: <User className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      bg: 'var(--info-bg)',
      fg: 'var(--info)',
      title: 'Citizen submission or confirmation',
    },
    DEPARTMENT: {
      icon: <Building2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      bg: 'var(--surface-alt)',
      fg: 'var(--text)',
      title: 'Department operational update',
    },
    SYSTEM: {
      icon: <Clock className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />,
      bg: 'var(--surface-alt)',
      fg: 'var(--text-muted)',
      title: 'Scheduled system action',
    },
  };

  const c = config[actor];

  return (
    <span
      title={c.title}
      style={{
        backgroundColor: c.bg,
        color: c.fg,
        border: '1px solid var(--border)',
      }}
      className="inline-flex items-center gap-1.5 h-6 px-2 rounded-[6px] text-[12px] font-semibold whitespace-nowrap shrink-0 tabular-nums"
    >
      {c.icon}
      <span>{detail && actor === 'HUMAN' ? detail : actorLabel}</span>
      {actor === 'AI_SYSTEM' && confidence !== undefined ? (
        <span className="font-mono-code text-[11px] opacity-85">{confidence.toFixed(2)}</span>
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
      style={{
        backgroundColor: 'var(--surface-alt)',
        color: 'var(--text-muted)',
        border: '1px solid var(--border)',
      }}
      className={`inline-flex items-center gap-1 h-5 px-2 rounded-[6px] text-[11px] font-semibold whitespace-nowrap ${className}`}
      title="Generated by AI and requires human verification before treating as established fact"
    >
      <ShieldAlert className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <span>{translated}</span>
    </span>
  );
};

/* =========================================================
   SkeletonCard & SkeletonRow (100ms skeleton placeholder)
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
   Modal (520 / 720px centered desktop dialog)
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
      className="fixed inset-0 z-50 flex items-end md:items-center justify-center p-0 md:p-6 bg-black/40"
      role="dialog"
      aria-modal="true"
      aria-labelledby="v2f-modal-title"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          backgroundColor: 'var(--surface)',
          border: '1px solid var(--border)',
          boxShadow: 'var(--shadow-e3)',
        }}
        className={`w-full ${
          size === 'lg' ? 'md:max-w-[720px]' : 'md:max-w-[520px]'
        } max-h-[90dvh] flex flex-col rounded-t-[24px] md:rounded-[16px] overflow-hidden`}
      >
        <div
          className="flex items-start justify-between gap-4 px-5 py-4 hairline-b"
          style={{ backgroundColor: 'var(--surface)' }}
        >
          <div className="min-w-0">
            <h2
              id="v2f-modal-title"
              className="text-[18px] font-semibold leading-6"
              style={{ color: 'var(--text)' }}
            >
              {title}
            </h2>
            {subtitle ? (
              <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                {subtitle}
              </p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={trClose}
            className="w-9 h-9 rounded-full inline-flex items-center justify-center shrink-0 transition-colors duration-120 hover:bg-[var(--surface-alt)] cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            <X className="w-5 h-5" strokeWidth={1.75} />
          </button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
};
