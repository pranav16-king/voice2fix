import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  ChartColumn,
  Download,
  Printer,
} from 'lucide-react';
import { fetchBackendHealth, fetchOverviewTickets } from '../../api/commandCentre';
import type { ReviewQueueItem } from '../../api/types';
import { PageHeader, ErrorBanner } from '../../components/cmd/CommandPrimitives';
import { SkeletonCard } from '../../components/ui/Primitives';
import { Tr } from '../../i18n/TranslatorProvider';
import { useAuthStore } from '../../store/auth';
import { Categories, Trend } from './OverviewPanels';
import {
  automatic,
  atRisk,
  day,
  isDone,
  midnight,
  overdue,
  reviewing,
  timestamp,
} from './overviewData';
import './overview.css';

const pages = {
  analytics: [
    'Analytics & insights',
    'Grievances received in the selected period, grouped by their current status.',
  ],
  reports: ['Reports', 'Review resolution rates and export aggregate counts for the selected period.'],
};
const groups = ['Summary', 'Department', 'Category', 'Status', 'SLA'] as const;
const headers = ['Group', 'Total', 'Resolved', 'Open', 'At risk', 'Overdue', 'Resolution rate'];

function groupData(rows: ReviewQueueItem[], group: (typeof groups)[number], now: number) {
  const totals = new Map<string, { total: number; done: number; risk: number; late: number }>();
  for (const t of rows) {
    const name =
      group === 'Department'
        ? t.department
        : group === 'Category'
          ? t.category
          : group === 'Status'
            ? t.status
            : group === 'SLA'
              ? isDone(t)
                ? 'Resolved'
                : t.sla_paused
                  ? 'Paused'
                  : overdue(t, now)
                    ? 'Overdue'
                    : atRisk(t)
                      ? 'At risk'
                      : t.sla_deadline
                        ? 'On track'
                        : 'No deadline'
              : 'All grievances';
    const item = totals.get(name) ?? { total: 0, done: 0, risk: 0, late: 0 };
    item.total++;
    if (isDone(t)) item.done++;
    else if (overdue(t, now)) item.late++;
    else if (atRisk(t)) item.risk++;
    totals.set(name, item);
  }
  return [...totals]
    .sort((a, b) => b[1].total - a[1].total)
    .map(([name, g]) => [
      name,
      g.total,
      g.done,
      g.total - g.done,
      g.risk,
      g.late,
      Math.round((100 * g.done) / g.total) + '%',
    ]);
}

function downloadCsv(data: (string | number)[][], name: string) {
  const csv = [headers, ...data]
    .map((row) =>
      row
        .map((value) => {
          const text = String(value);
          const safe = /^[\s]*[=+@-]/.test(text) ? "'" + text : text;
          return '"' + safe.replaceAll('"', '""') + '"';
        })
        .join(','),
    )
    .join('\r\n');
  const url = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function InsightsPage({ view }: { view: keyof typeof pages }) {
  const { user } = useAuthStore();
  const [days, changeDays] = useState(30);
  const [group, changeGroup] = useState<(typeof groups)[number]>('Summary');
  const now = Date.now();
  const start = midnight(now) - (days - 1) * day;
  const query = useQuery({
    queryKey: ['cmd', 'insights', user?.id, user?.role, start],
    queryFn: () => fetchOverviewTickets(new Date(start).toISOString()),
    staleTime: 20000,
    retry: 1,
  });
  const health = useQuery({
    queryKey: ['cmd', 'backend-health'],
    queryFn: fetchBackendHealth,
    staleTime: 30000,
    retry: 0,
  });
  const rows = query.data?.tickets.filter((t) => timestamp(t.created_at) >= start) ?? [];
  const totals = groupData(rows, group, now);
  const durations = rows
    .filter(isDone)
    .map((t) => timestamp(t.resolved_at || t.closed_at) - timestamp(t.created_at))
    .filter((ms) => ms >= 0);
  const average = durations.length
    ? (durations.reduce((sum, ms) => sum + ms, 0) / durations.length / day).toFixed(2)
    : '—';
  const stats = [
    ['Total grievances', rows.length],
    ['Auto-resolved', rows.filter(automatic).length],
    ['In human review', rows.filter(reviewing).length],
    ['At risk', rows.filter((t) => atRisk(t) && !overdue(t, now)).length],
    ['Overdue', rows.filter((t) => overdue(t, now)).length],
  ];
  const format = (n: number) => new Date(n + 330 * 60000).toISOString().slice(0, 10);
  const source = health.data?.data_provenance;
  const evaluation = source?.is_synthetic;
  const verified = source?.provenance_verified;
  const suffix = evaluation ? 'evaluation' : verified ? 'verified' : 'unverified';
  return (
    <div className="cc insights">
      <PageHeader
        title={pages[view][0]}
        subtitle={pages[view][1]}
        actions={
          <select
            className="workspace-select"
            aria-label="Date range"
            value={days}
            onChange={(e) => changeDays(Number(e.target.value))}
          >
            {[7, 14, 30, 90].map((d) => (
              <option key={d} value={d}>
                <Tr text={'Last ' + d + ' days'} />
              </option>
            ))}
          </select>
        }
      />
      {(evaluation || !verified || query.data?.limited) && (
        <div className="cc-notice">
          {evaluation ? (
            <Tr text="Synthetic HackFusion evaluation data" />
          ) : !verified ? (
            <Tr text="Data source unverified" />
          ) : null}
          {query.data?.limited && (
            <Tr text="The server returned a limited queue. Totals may be incomplete." />
          )}
        </div>
      )}
      {query.error ? (
        <ErrorBanner message="Unable to load grievances" onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <SkeletonCard lines={6} />
      ) : (
        <>
          <div className="workspace-metrics">
            {stats.map(([label, value]) => (
              <div key={label}>
                <Tr text={String(label)} />
                <strong>{value}</strong>
              </div>
            ))}
          </div>
          <div className="cc-quiet">
            <Tr text="Average resolution time (days)" /> <b>{average}</b> · {durations.length}{' '}
            <Tr text="cases with recorded resolution dates" />
          </div>
          {view === 'analytics' && (
            <div className="insight-charts">
              <Trend rows={rows} days={days} start={start} />
              <Categories rows={rows} />
            </div>
          )}
          {view === 'reports' && (
            <section className="cc-panel">
              <div className="cc-head">
                <h2>
                  <Tr text="Grievance report" /> · {format(start)} – {format(now)} IST
                </h2>
                <div className="cc-tools">
                  <button disabled={!rows.length} onClick={() => window.print()}>
                    <Printer />
                    <Tr text="Print / Save PDF" />
                  </button>
                  <button
                    disabled={!rows.length}
                    onClick={() =>
                      downloadCsv(
                        totals,
                        'Voice2Fix-' +
                          group +
                          '-' +
                          format(start) +
                          '-' +
                          format(now) +
                          '-' +
                          suffix +
                          (query.data?.limited ? '-partial' : ''),
                      )
                    }
                  >
                    <Download />
                    <Tr text="Export CSV" />
                  </button>
                </div>
              </div>
              <div className="cc-tabs">
                {groups.map((k) => (
                  <button key={k} aria-pressed={group === k} onClick={() => changeGroup(k)}>
                    <Tr text={k} />
                  </button>
                ))}
              </div>
              <div className="overflow-x-auto">
                <table className="insight-table">
                  <thead>
                    <tr>
                      {headers.map((h, i) => (
                        <th key={h}>
                          <Tr text={i ? h : group} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {totals.map((row) => (
                      <tr key={row[0]}>
                        {row.map((v, i) => (
                          <td key={i}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!rows.length && (
                  <div className="cc-empty">
                    <Tr text="No grievances in this period" />
                  </div>
                )}
              </div>
            </section>
          )}
          <section className="cc-panel">
            <div className="cc-head">
              <h2>
                <ChartColumn />
                <Tr text="Resolution by department" />
              </h2>
              <Link to="/cmd/assets">
                <Tr text="Departments" />
                <ArrowUpRight />
              </Link>
            </div>
            {groupData(rows, 'Department', now).map(([name, total, done, , , , pct]) => (
              <div key={name} className="insight-bar">
                <span>{name}</span>
                <i>
                  <span style={{ width: String(pct) }} />
                </i>
                <b>
                  {done}/{total} · {pct}
                </b>
              </div>
            ))}
            {!rows.length && (
              <div className="cc-empty">
                <Tr text="No departments in this period" />
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
