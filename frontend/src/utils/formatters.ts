export function formatIstTimestamp(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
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

export function formatIstShort(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(d);
  } catch {
    return d.toISOString();
  }
}

export function formatSlaCountdown(
  slaDeadline?: string | null,
  nowMs = Date.now(),
): { text: string; tone: 'danger' | 'warning' | 'info' | 'neutral'; isOverdue: boolean } {
  if (!slaDeadline) {
    return { text: 'No deadline', tone: 'neutral', isOverdue: false };
  }
  const target = new Date(slaDeadline).getTime();
  if (Number.isNaN(target)) {
    return { text: 'Unknown', tone: 'neutral', isOverdue: false };
  }
  const diffMs = target - nowMs;
  const absMins = Math.floor(Math.abs(diffMs) / 60_000);
  const days = Math.floor(absMins / (60 * 24));
  const hours = Math.floor((absMins % (60 * 24)) / 60);
  const mins = absMins % 60;

  const span = days > 0 ? `${days}d ${hours}h` : hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  if (diffMs < 0) {
    return { text: `Overdue ${span}`, tone: 'danger', isOverdue: true };
  }
  if (diffMs <= 24 * 60 * 60 * 1000) {
    return { text: `${span} left`, tone: 'warning', isOverdue: false };
  }
  return { text: `${span} left`, tone: 'info', isOverdue: false };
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
