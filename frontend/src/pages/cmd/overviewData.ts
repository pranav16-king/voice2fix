import type { ReviewQueueItem as Ticket } from '../../api/types';
import talukas from './nandedTalukas.json';

export const day = 86_400_000;
const ist = 330 * 60_000;
export const midnight = (ms: number) => Math.floor((ms + ist) / day) * day - ist;

// MongoDB Atlas UTC values can lack an explicit time zone on legacy mirrored records.
export function timestamp(value?: string | null) {
  if (!value) return NaN;
  return Date.parse(/T/.test(value) && !/(Z|[+-]\d\d:\d\d)$/i.test(value) ? value + 'Z' : value);
}

export function isDone(t: Ticket) {
  return ['CLOSED', 'CLOSED_AUTO', 'RESOLVED', 'RESOLVED_PENDING_CITIZEN', 'COMPLETED'].includes(t.status);
}
export const automatic = (t: Ticket) =>
  t.status === 'CLOSED_AUTO' || (isDone(t) && t.decision === 'AUTO_RESOLVE');
export const reviewing = (t: Ticket) =>
  !isDone(t) &&
  (t.status === 'IN_REVIEW' ||
    t.status === 'OPEN' ||
    (t.decision.startsWith('HUMAN_REVIEW') && !['ASSIGNED', 'IN_PROGRESS', 'ROUTED'].includes(t.status)));
export const duplicate = (t: Ticket) => t.duplicate_count > 1;
export const overdue = (t: Ticket, now: number) =>
  !isDone(t) && !t.sla_paused && timestamp(t.sla_deadline) < now;
export const atRisk = (t: Ticket) =>
  !isDone(t) && !t.sla_paused && (Boolean(t.alert_level) || ['HIGH', 'CRITICAL'].includes(t.risk_band ?? ''));

export function remaining(t: Ticket, now: number) {
  if (isDone(t)) return '—';
  if (t.sla_paused) return 'Paused';
  const diff = timestamp(t.sla_deadline) - now;
  if (!Number.isFinite(diff)) return '—';
  const totalSecs = Math.floor(Math.abs(diff) / 1000);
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
  return diff < 0 ? `Overdue ${span}` : `${span} left`;
}

export function distribution(rows: Ticket[]) {
  const counts = new Map<string, number>();
  for (const t of rows) counts.set(t.category, (counts.get(t.category) ?? 0) + 1);
  const sorted = [...counts].sort((a, b) => b[1] - a[1]);
  const top = sorted.slice(0, sorted.length > 6 ? 5 : 6).map(([name, value]) => ({ name, value }));
  if (sorted.length > 6) top.push({ name: 'Others', value: sorted.slice(5).reduce((n, [, v]) => n + v, 0) });
  return top;
}

export function series(rows: Ticket[], start: number, days: number) {
  const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short' });
  const points = Array.from({ length: days }, (_, i) => ({
    date: date.format(start + i * day),
    volume: 0,
    resolved: 0,
  }));
  for (const t of rows) {
    const created = Math.floor((timestamp(t.created_at) - start) / day);
    if (points[created]) points[created].volume++;
    const resolved = Math.floor((timestamp(t.resolved_at || t.closed_at) - start) / day);
    if (isDone(t) && points[resolved]) points[resolved].resolved++;
  }
  return points;
}

const aliases: Record<string, string> = {
  deglur: 'degloor',
  'naigaon khairgaon': 'naigaon',
  'himayat nagar': 'himayatnagar',
};
const normalize = (s: string) => aliases[s.trim().toLowerCase()] ?? s.trim().toLowerCase();

// Simplified WGS84 outlines from Rahul Gawai's Maharashtra taluka dataset.
// Centers are label anchors within the polygons, never ticket coordinates.
const points = talukas.flatMap((a) => a.polygons.flat(2));
const west = Math.min(...points.map((p) => p[1]));
const north = Math.max(...points.map((p) => p[0]));
const scale = 256 / (north - Math.min(...points.map((p) => p[0])));
const project = ([lat, lng]: number[]) => [
  +(scale * (lng - west) * Math.cos((north * Math.PI) / 180)).toFixed(1),
  +(scale * (north - lat)).toFixed(1),
];
export const boundaries = talukas.map((a) => {
  const [x, y] = project(a.center);
  const path = a.polygons.flatMap((p) => p.map((ring) => 'M' + ring.map(project).join(' ') + 'Z')).join('');
  return { ...a, path, x, y };
});
export const canMap = (t: Ticket) => !(t.restricted || t.sensitive || t.identity_hiding);
export function areaFor(t: Ticket) {
  if (!canMap(t)) return;
  const names = t.taluka?.trim() ? [normalize(t.taluka)] : t.location.split(',').map(normalize);
  const matches = boundaries.filter((a) => names.includes(normalize(a.name)));
  if (matches.length === 1) return matches[0].name;
}

export function district(rows: Ticket[], now: number, openOnly = true) {
  const areas = boundaries.map((area) => ({ ...area, count: 0, late: 0, risk: 0, priority: 0 }));
  for (const t of rows) {
    if (openOnly && isDone(t)) continue;
    const name = areaFor(t);
    const area = areas.find((a) => a.name === name);
    if (!area) continue;
    area.count++;
    area.priority = Math.max(area.priority, t.priority_score);
    if (overdue(t, now)) area.late++;
    else if (atRisk(t)) area.risk++;
  }
  return areas;
}
