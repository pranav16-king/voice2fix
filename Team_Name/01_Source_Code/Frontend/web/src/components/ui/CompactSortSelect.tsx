import React from 'react';
import { ArrowUpDown } from 'lucide-react';
import { useTr } from '../../i18n/TranslatorProvider';

export type GrievanceSortKey =
  | 'latest'
  | 'oldest'
  | 'priority_desc'
  | 'sla_asc'
  | 'reports_desc'
  | 'confidence_asc';

export interface SortOption {
  value: GrievanceSortKey;
  label: string;
}

export const DEFAULT_GRIEVANCE_SORT_OPTIONS: SortOption[] = [
  { value: 'latest', label: 'Latest' },
  { value: 'oldest', label: 'Oldest' },
  { value: 'priority_desc', label: 'Highest priority' },
  { value: 'sla_asc', label: 'SLA due soonest' },
];

export const INCIDENT_SORT_OPTIONS: SortOption[] = [
  { value: 'latest', label: 'Latest' },
  { value: 'oldest', label: 'Oldest' },
  { value: 'priority_desc', label: 'Highest priority' },
  { value: 'reports_desc', label: 'Most reports' },
];

export function parseSortTimestamp(value?: string | null): number | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  const hasTz = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(trimmed);
  const normalized = trimmed.includes('T')
    ? hasTz
      ? trimmed
      : `${trimmed}Z`
    : hasTz
      ? trimmed
      : `${trimmed.replace(' ', 'T')}Z`;
  const ms = Date.parse(normalized);
  return Number.isFinite(ms) ? ms : null;
}

export function sortGrievanceItems<T>(
  items: T[],
  sortKey: GrievanceSortKey,
  accessors: {
    date: (item: T) => string | null | undefined;
    priority?: (item: T) => number | null | undefined;
    sla?: (item: T) => string | null | undefined;
    reports?: (item: T) => number | null | undefined;
    confidence?: (item: T) => number | null | undefined;
  },
): T[] {
  const copy = [...items];
  copy.sort((a, b) => {
    if (sortKey === 'latest' || sortKey === 'oldest') {
      const ta = parseSortTimestamp(accessors.date(a));
      const tb = parseSortTimestamp(accessors.date(b));
      if (ta === null && tb === null) return 0;
      if (ta === null) return 1;
      if (tb === null) return -1;
      return sortKey === 'latest' ? tb - ta : ta - tb;
    }
    if (sortKey === 'priority_desc' && accessors.priority) {
      const pa = Number(accessors.priority(a) ?? -1);
      const pb = Number(accessors.priority(b) ?? -1);
      if (pa !== pb) return pb - pa;
    } else if (sortKey === 'sla_asc' && accessors.sla) {
      const sa = parseSortTimestamp(accessors.sla(a));
      const sb = parseSortTimestamp(accessors.sla(b));
      if (sa === null && sb === null) return 0;
      if (sa === null) return 1;
      if (sb === null) return -1;
      return sa - sb;
    } else if (sortKey === 'reports_desc' && accessors.reports) {
      const ra = Number(accessors.reports(a) ?? 0);
      const rb = Number(accessors.reports(b) ?? 0);
      if (ra !== rb) return rb - ra;
    } else if (sortKey === 'confidence_asc' && accessors.confidence) {
      const ca = accessors.confidence(a);
      const cb = accessors.confidence(b);
      const va = typeof ca === 'number' && Number.isFinite(ca) ? ca : Number.POSITIVE_INFINITY;
      const vb = typeof cb === 'number' && Number.isFinite(cb) ? cb : Number.POSITIVE_INFINITY;
      if (va !== vb) return va - vb;
    }
    const ta = parseSortTimestamp(accessors.date(a)) ?? 0;
    const tb = parseSortTimestamp(accessors.date(b)) ?? 0;
    return tb - ta;
  });
  return copy;
}

export const CompactSortSelect: React.FC<{
  value: GrievanceSortKey;
  onChange: (value: GrievanceSortKey) => void;
  options?: SortOption[];
  ariaLabel?: string;
  compact?: boolean;
}> = ({
  value,
  onChange,
  options = DEFAULT_GRIEVANCE_SORT_OPTIONS,
  ariaLabel = 'Sort grievances',
  compact = false,
}) => {
  const trAria = useTr(ariaLabel);
  return (
    <label
      className={`inline-flex items-center gap-1 rounded-[7px] border border-line bg-surface text-muted hover:text-ink transition-colors shrink-0 ${
        compact ? 'h-7 px-1.5 text-[11px]' : 'h-8 px-2 text-[11.5px]'
      }`}
    >
      <ArrowUpDown className="w-3 h-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
      <select
        aria-label={trAria}
        value={value}
        onChange={(e) => onChange(e.target.value as GrievanceSortKey)}
        className="bg-transparent text-ink font-medium outline-none cursor-pointer pr-0.5 leading-none"
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value} className="bg-surface text-ink">
            {opt.label}
          </option>
        ))}
      </select>
    </label>
  );
};
