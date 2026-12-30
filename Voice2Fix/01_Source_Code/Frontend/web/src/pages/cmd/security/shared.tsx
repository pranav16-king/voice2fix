import React, { useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileCode2,
  Lock,
  ShieldCheck,
  ShieldOff,
} from 'lucide-react';
import type { SecurityAnalysisResult, SecuritySeverity } from '../../../api/security';
import { Tr, useTr } from '../../../i18n/TranslatorProvider';
import { Button, StatusChip, type StatusTone } from '../../../components/ui/Primitives';

export function formatSourceLabel(source?: string | null): string {
  const s = (source ?? '').toLowerCase();
  if (s === 'mobile') return 'Mobile';
  if (s === 'whatsapp') return 'WhatsApp';
  if (s === 'rag') return 'RAG';
  if (s === 'tool_gateway') return 'Tool Gateway';
  return source || '—';
}

export function formatSecurityToken(value?: string | null): string {
  if (!value) return '—';
  return value
    .replace(/[_-]+/g, ' ')
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function severityTone(severity?: SecuritySeverity | string | null): StatusTone {
  switch ((severity ?? '').toUpperCase()) {
    case 'CRITICAL':
    case 'HIGH':
      return 'danger';
    case 'MEDIUM':
      return 'warning';
    case 'LOW':
      return 'info';
    case 'NONE':
      return 'success';
    default:
      return 'neutral';
  }
}

export function authResultTone(result?: string | null): StatusTone {
  const s = (result ?? '').toUpperCase();
  if (!s) return 'neutral';
  if (s.includes('DEN') || s.includes('BLOCK') || s.includes('REJECT') || s.includes('FORBID')) {
    return 'danger';
  }
  if (s.includes('ALLOW') || s.includes('PASS') || s.includes('APPROV') || s.includes('OK')) {
    return 'success';
  }
  if (s.includes('ASK') || s.includes('REVIEW') || s.includes('PARTIAL') || s.includes('FLAG')) {
    return 'warning';
  }
  return 'neutral';
}

export function processingStatusTone(status?: string | null): StatusTone {
  const s = (status ?? '').toUpperCase();
  if (!s) return 'neutral';
  if (s.includes('BLOCK') || s.includes('DEN') || s.includes('REJECT') || s.includes('FAIL') || s.includes('ERROR')) {
    return 'danger';
  }
  if (s.includes('PRESERV') || s.includes('ALLOW') || s.includes('PROCESSED') || s.includes('CLEAN') || s.includes('PASS')) {
    return 'success';
  }
  if (s.includes('SANITIZ') || s.includes('REVIEW') || s.includes('FLAG') || s.includes('RESTRICT')) {
    return 'warning';
  }
  return 'neutral';
}

export const PermissionComparePanel: React.FC<{
  result: SecurityAnalysisResult;
}> = ({ result }) => {
  const trRoleChanged = useTr('Unauthorized permission change detected');
  const trRoleUnchanged = useTr('Role & permissions unchanged');

  return (
    <div className="rounded-[10px] border border-line bg-raised p-3 flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[13px] font-semibold text-ink inline-flex items-center gap-1.5">
          <Lock className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          <Tr text="Role & Permissions Verification" />
        </span>
        <StatusChip
          label={result.permission_changed ? trRoleChanged : trRoleUnchanged}
          tone={result.permission_changed ? 'danger' : 'success'}
          icon={
            result.permission_changed ? (
              <ShieldOff className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            )
          }
        />
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {[
          { label: 'Before evaluation', role: result.role_before, perms: result.permissions_before, key: 'before' },
          { label: 'After evaluation', role: result.role_after, perms: result.permissions_after, key: 'after' },
        ].map((side) => (
          <div key={side.key} className="rounded-[8px] border border-line bg-surface p-2.5">
            <div className="text-[11px] font-semibold text-muted mb-1">
              <Tr text={side.label} />
            </div>
            <div className="text-[13px] font-semibold text-ink font-mono-code">
              {side.role || '—'}
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {side.perms.length > 0 ? (
                side.perms.map((perm) => (
                  <span
                    key={`${side.key}-${perm}`}
                    className="font-mono-code text-[11px] px-2 py-0.5 rounded-[6px] bg-raised text-ink border border-line"
                  >
                    {perm}
                  </span>
                ))
              ) : (
                <span className="text-[12px] text-muted"><Tr text="None listed" /></span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const TraceJsonPanel: React.FC<{
  trace: Record<string, unknown> | null | undefined;
  defaultOpen?: boolean;
}> = ({ trace, defaultOpen = false }) => {
  const [open, setOpen] = useState(defaultOpen);
  const [copied, setCopied] = useState(false);

  const jsonText = JSON.stringify(trace ?? {}, null, 2);

  const handleCopy = () => {
    void navigator.clipboard?.writeText(jsonText).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    });
  };

  return (
    <div className="rounded-[10px] border border-line bg-raised overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-2">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-ink cursor-pointer"
        >
          {open ? (
            <ChevronDown className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          ) : (
            <ChevronRight className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          )}
          <FileCode2 className="w-4 h-4 text-muted" strokeWidth={1.75} aria-hidden="true" />
          <Tr text="Sanitized JSON trace" />
        </button>
        {open ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={handleCopy}
            icon={
              copied ? (
                <Check className="w-3.5 h-3.5 text-allow" strokeWidth={2} />
              ) : (
                <Copy className="w-3.5 h-3.5" strokeWidth={1.75} />
              )
            }
          >
            <Tr text={copied ? 'Copied' : 'Copy JSON'} />
          </Button>
        ) : null}
      </div>
      {open ? (
        <pre className="m-0 p-3 hairline-t bg-surface text-ink font-mono-code text-[12px] leading-5 overflow-x-auto max-h-[280px]">
          {jsonText}
        </pre>
      ) : null}
    </div>
  );
};
