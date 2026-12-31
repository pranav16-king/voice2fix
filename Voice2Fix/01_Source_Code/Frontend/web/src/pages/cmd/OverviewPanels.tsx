import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  ChartPie,
  ChevronLeft,
  ChevronRight,
  ListFilter,
  LockKeyhole,
  MapPin,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  CompactSortSelect,
  sortGrievanceItems,
  type GrievanceSortKey,
} from '../../components/ui/CompactSortSelect';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import type { ReviewQueueItem as Ticket } from '../../api/types';
import {
  atRisk,
  automatic,
  distribution,
  district,
  duplicate,
  isDone,
  overdue,
  remaining,
  reviewing,
  series,
} from './overviewData';

type PanelProps = { rows: Ticket[]; now: number };
const hue = (n: number) => 'var(--cc-' + ['brand', 'info', 'green', 'gold', 'orange', 'muted'][n % 6] + ')';

export function Trend({ rows, start, days }: { rows: Ticket[]; start: number; days: number }) {
  const [metric, change] = useState<'volume' | 'resolved'>('volume');
  const data = series(rows, start, days);
  const color = metric === 'volume' ? 'var(--cc-brand)' : 'var(--cc-green)';
  const label = useTr(metric === 'volume' ? 'Volume' : 'Resolved');
  const missing = metric === 'resolved' && rows.some((t) => isDone(t) && !t.resolved_at && !t.closed_at);
  return (
    <section className="cc-panel cc-trend">
      <div className="cc-head">
        <h2>
          <ChartNoAxesCombined />
          <Tr text="Grievance trend" />
        </h2>
        <div className="cc-switch">
          {(['volume', 'resolved'] as const).map((k) => (
            <button key={k} type="button" aria-pressed={metric === k} onClick={() => change(k)}>
              <Tr text={k === 'volume' ? 'Volume' : 'Resolved'} />
            </button>
          ))}
        </div>
      </div>
      <div className="cc-chart" aria-label={label}>
        {rows.length === 0 || missing ? (
          <div className="cc-empty">
            <Tr text={missing ? 'Resolution dates unavailable' : 'No grievances in this period'} />
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%" minWidth={1}>
            <AreaChart data={data} margin={{ top: 10, right: 22, bottom: 4, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--cc-line)" />
              <XAxis
                dataKey="date"
                axisLine={false}
                tickLine={false}
                minTickGap={10}
                tickMargin={9}
                interval="preserveStartEnd"
              />
              <YAxis
                allowDecimals={false}
                width={30}
                tickCount={5}
                tickLine={false}
                axisLine={false}
                domain={[0, (max: number) => Math.max(1, max)]}
              />
              <Tooltip
                contentStyle={{
                  background: 'rgb(var(--surface))',
                  border: '1px solid var(--cc-line)',
                  borderRadius: 8,
                }}
              />
              <Area
                type="linear"
                dataKey={metric}
                name={label}
                stroke={color}
                fill={color}
                fillOpacity={0.1}
                strokeWidth={2}
                isAnimationActive={false}
                dot={
                  days <= 14
                    ? { r: 3.5, fill: color, stroke: 'rgb(var(--surface))', strokeWidth: 1.5 }
                    : false
                }
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}

export function Categories({ rows }: { rows: Ticket[] }) {
  const groups = distribution(rows);
  const [hover, setHover] = useState<string>();
  const focus = groups.find((g) => g.name === hover);
  let offset = 0;
  return (
    <section className="cc-panel">
      <div className="cc-head">
        <h2>
          <ChartPie />
          <Tr text="Grievances by category" />
        </h2>
      </div>
      {rows.length === 0 ? (
        <div className="cc-empty">
          <Tr text="No categories in this period" />
        </div>
      ) : (
        <div className="cc-category">
          <div className="cc-ring">
            <svg viewBox="0 0 110 110" aria-hidden="true">
              {groups.map(({ name, value }, i) => {
                const arc = (value / rows.length) * 100;
                const from = offset;
                offset += arc;
                return (
                  <circle
                    key={name}
                    cx="55"
                    cy="55"
                    r="44"
                    fill="none"
                    strokeWidth="19"
                    pathLength="100"
                    strokeDasharray={arc + ' ' + (100 - arc)}
                    strokeDashoffset={-from}
                    stroke={hue(i)}
                    opacity={focus && name !== hover ? 0.35 : 1}
                    transform="rotate(-90 55 55)"
                    onMouseEnter={() => setHover(name)}
                    onMouseLeave={() => setHover(undefined)}
                  />
                );
              })}
            </svg>
            <div>
              <strong>{(focus?.value ?? rows.length).toLocaleString('en-IN')}</strong>
              <span>
                <Tr text={focus ? 'Cases' : 'Total'} />
              </span>
            </div>
          </div>
          <ul>
            {groups.map(({ name, value }, i) => (
              <li
                key={name}
                title={name + ' · ' + value}
                onMouseEnter={() => setHover(name)}
                onMouseLeave={() => setHover(undefined)}
              >
                <i style={{ background: hue(i) }} />
                <span>{name}</span>
                <b>{Math.round((100 * value) / rows.length)}%</b>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

// Nanded taluka outlines simplified and projected from Rahul Gawai's Maharashtra GeoJSON.
export function District({ rows, now, days }: PanelProps & { days: number }) {
  const areas = district(rows, now);
  const [selected, select] = useState('');
  const area = areas.find((a) => a.name === selected);
  const totals = area ? [area] : areas;
  const late = totals.reduce((sum, a) => sum + a.late, 0);
  const risk = totals.reduce((sum, a) => sum + a.risk, 0);
  const total = totals.reduce((sum, a) => sum + a.count, 0);
  return (
    <section className="cc-panel">
      <div className="cc-head">
        <h2>
          <MapPin />
          <Tr text="District overview" />
        </h2>
        <Link to={'/cmd/duplicates?days=' + days + '&area=' + encodeURIComponent(selected)}>
          <Tr text="View map" /> <ArrowUpRight />
        </Link>
      </div>
      <div className="cc-district">
        <svg viewBox="-6 -6 221 269" aria-label="Nanded district by taluka">
          {areas.map((a) => (
            <path
              key={a.name}
              d={a.path}
              className={a.name === selected ? 'chosen' : a.count ? 'loaded' : ''}
              onClick={() => select(a.name === selected ? '' : a.name)}
            >
              <title>
                {a.name} · {a.count}
              </title>
            </path>
          ))}
          {areas
            .filter((a) => a.count)
            .map((a) => (
              <g
                key={a.name}
                transform={'translate(' + a.x + ' ' + a.y + ')'}
                pointerEvents="none"
                fill={a.late ? 'var(--cc-red)' : a.risk ? 'var(--cc-gold)' : 'var(--cc-green)'}
              >
                <circle r="14" opacity=".25" />
                <circle r="6.5" stroke="rgb(var(--surface))" strokeWidth="1.7" />
              </g>
            ))}
        </svg>
        <div>
          <select aria-label="Taluka" value={selected} onChange={(e) => select(e.target.value)}>
            <option value="">{areas.length} talukas</option>
            {areas.map((a) => (
              <option key={a.name}>{a.name}</option>
            ))}
          </select>
          <small>
            <Tr text="Mapped open cases" />
          </small>
          {[
            [late, 'Overdue', 'red'],
            [risk, 'At risk', 'gold'],
            [total - late - risk, 'On track', 'green'],
          ].map(([count, label, tone]) => (
            <div className="cc-key" key={label}>
              <i style={{ background: 'var(--cc-' + tone + ')' }} />
              <b>{count}</b>
              <Tr text={String(label)} />
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Queue({ rows, now, privileged }: PanelProps & { privileged: boolean }) {
  const [filter, choose] = useState('All');
  const [sortBy, setSortBy] = useState<GrievanceSortKey>('latest');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [page, go] = useState(0);
  const [liveNow, setLiveNow] = useState(now);
  useEffect(() => {
    const id = window.setInterval(() => {
      if (!document.hidden) setLiveNow(Date.now());
    }, 30_000);
    return () => window.clearInterval(id);
  }, []);
  const categories = distribution(rows).map((group) => group.name);
  const tabs: [string, Ticket[]][] = [
    ['All', rows],
    ['Auto-resolved', rows.filter(automatic)],
    ['Human review', rows.filter(reviewing)],
    ['Duplicates', rows.filter(duplicate)],
    ['SLA risk', rows.filter((t) => atRisk(t) || overdue(t, liveNow))],
  ];
  const baseFiltered = tabs.find(([name]) => name === filter)![1];
  const priFiltered = priorityFilter
    ? baseFiltered.filter((t) => (t.priority_band || '').toUpperCase() === priorityFilter)
    : baseFiltered;
  const filtered = sortGrievanceItems(priFiltered, sortBy, {
    date: (t) => t.created_at,
    priority: (t) => t.priority_score,
    sla: (t) => t.sla_deadline,
  });
  const pages = Math.ceil(filtered.length / 5);
  const index = Math.max(0, Math.min(page, pages - 1));
  return (
    <section className="cc-panel cc-queue">
      <div className="cc-head flex-wrap gap-2">
        <h2>
          <ListFilter />
          <Tr text="Live grievance queue" />
        </h2>
        <div className="flex items-center gap-1.5 flex-wrap">
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value);
              go(0);
            }}
            className="h-7 px-2 rounded-[7px] border border-line bg-surface text-ink text-[11px] font-medium outline-none cursor-pointer"
          >
            <option value="">All priorities</option>
            <option value="CRITICAL">Critical</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </select>
          <CompactSortSelect
            compact
            value={sortBy}
            onChange={(v) => {
              setSortBy(v);
              go(0);
            }}
            ariaLabel="Sort live grievance queue"
          />
          <Link to="/cmd/queue">
            <Tr text="View all" /> <ArrowUpRight />
          </Link>
        </div>
      </div>
      <div className="cc-tabs">
        {tabs.map(([name, items]) => (
          <button
            key={name}
            type="button"
            aria-pressed={name === filter}
            onClick={() => {
              choose(name);
              go(0);
            }}
          >
            <Tr text={name} /> ({items.length})
          </button>
        ))}
      </div>
      {filtered.length === 0 ? (
        <div className="cc-empty">
          <Tr text="No grievances match this filter" />
        </div>
      ) : (
        <div className="cc-table">
          <table>
            <thead>
              <tr>
                {['Ref. no.', 'Summary', 'Category', 'Priority', 'AI score', 'Status', 'SLA left'].map(
                  (t) => (
                    <th key={t}>
                      <Tr text={t} />
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {filtered.slice(index * 5, index * 5 + 5).map((t) => {
                const locked = (t.sensitive || t.identity_hiding || t.restricted) && !privileged;
                const status = automatic(t) ? 'Auto-resolved' : t.status.toLowerCase().replaceAll('_', ' ');
                const summary = locked ? 'Restricted case' : t.summary_en;
                return (
                  <tr key={t.ticket_id}>
                    <td>
                      {locked ? (
                        <span>
                          <LockKeyhole />
                          {t.ticket_id}
                        </span>
                      ) : (
                        <Link to={'/cmd/cases/' + encodeURIComponent(t.ticket_id)}>{t.ticket_id}</Link>
                      )}
                    </td>
                    <td title={summary}>{summary}</td>
                    <td>
                      <span
                        title={t.category}
                        className="cc-tag"
                        style={{
                          color: hue(categories.includes(t.category) ? categories.indexOf(t.category) : 5),
                        }}
                      >
                        {t.category}
                      </span>
                    </td>
                    <td>
                      <span className={'cc-tag ' + t.priority_band}>{t.priority_band.toLowerCase()}</span>
                    </td>
                    <td>
                      <small>
                        <Tr text="AI score" />{' '}
                      </small>
                      {!locked && t.has_policy_decision ? t.confidence.final.toFixed(2) : '—'}
                    </td>
                    <td>
                      <span
                        className={'cc-tag ' + (isDone(t) ? 'done' : reviewing(t) ? 'review' : 'active')}
                        title={status}
                      >
                        {status}
                      </span>
                    </td>
                    <td className={`tabular-nums whitespace-nowrap ${overdue(t, liveNow) ? 'late' : ''}`}>{remaining(t, liveNow)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <div className="cc-pager">
          <button aria-label="Previous page" disabled={!index} onClick={() => go(index - 1)}>
            <ChevronLeft />
          </button>
          {index + 1} / {pages}
          <button aria-label="Next page" disabled={index + 1 === pages} onClick={() => go(index + 1)}>
            <ChevronRight />
          </button>
        </div>
      )}
    </section>
  );
}
