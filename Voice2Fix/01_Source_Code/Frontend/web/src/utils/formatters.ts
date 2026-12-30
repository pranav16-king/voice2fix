export function formatIstTimestamp(iso?: string | null): string {
  const d = parseUtcDate(iso);
  if (!d) return iso || '—';
  try {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(d) + ' IST';
  } catch {
    return d.toISOString();
  }
}

export function parseUtcDate(iso?: string | null): Date | null {
  if (!iso) return null;
  const normalized =
    /T/.test(iso) && !/(Z|[+-]\d\d:\d\d)$/i.test(iso) ? `${iso}Z` : iso;
  const d = new Date(normalized);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatIstShort(iso?: string | null): string {
  const d = parseUtcDate(iso);
  if (!d) return iso || '—';
  try {
    return (
      new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).format(d) + ' IST'
    );
  } catch {
    return d.toISOString();
  }
}

export function formatSlaCountdown(
  slaDeadline?: string | null,
  nowMs = Date.now(),
): {
  text: string;
  tone: 'danger' | 'warning' | 'info' | 'neutral';
  isOverdue: boolean;
  atRisk: boolean;
} {
  if (!slaDeadline) {
    return { text: 'No deadline', tone: 'neutral', isOverdue: false, atRisk: false };
  }
  const parsed = parseUtcDate(slaDeadline);
  if (!parsed) {
    return { text: 'Unknown', tone: 'neutral', isOverdue: false, atRisk: false };
  }
  const target = parsed.getTime();
  const diffMs = target - nowMs;
  const totalSecs = Math.floor(Math.abs(diffMs) / 1000);
  const days = Math.floor(totalSecs / 86_400);
  const hours = Math.floor((totalSecs % 86_400) / 3600);
  const mins = Math.floor((totalSecs % 3600) / 60);
  const secs = totalSecs % 60;
  const pad = (n: number) => String(n).padStart(2, '0');

  const span =
    days > 0
      ? `${days}d ${pad(hours)}h ${pad(mins)}m ${pad(secs)}s`
      : hours > 0
        ? `${pad(hours)}h ${pad(mins)}m ${pad(secs)}s`
        : `${pad(mins)}m ${pad(secs)}s`;
  if (diffMs < 0) {
    return { text: `Overdue ${span}`, tone: 'danger', isOverdue: true, atRisk: true };
  }
  if (diffMs <= 24 * 60 * 60 * 1000) {
    return { text: `${span} left`, tone: 'warning', isOverdue: false, atRisk: true };
  }
  return { text: `${span} left`, tone: 'info', isOverdue: false, atRisk: false };
}

export function formatConfidence(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const normalized = val > 1 ? val / 100 : val;
  return normalized.toFixed(2);
}

export function formatPercent(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const pct = val <= 1 ? val * 100 : val;
  return `${Math.round(pct)}%`;
}
