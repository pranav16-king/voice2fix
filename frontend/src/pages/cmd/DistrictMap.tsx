import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  Building2,
  ChartBar,
  CircleDot,
  Clock3,
  Flame,
  Layers,
  LocateFixed,
  Map,
  MapPin,
  Maximize,
  Minimize,
  PanelRightClose,
  PanelRightOpen,
  RotateCcw,
  SlidersHorizontal,
  Target,
  TicketCheck,
} from 'lucide-react';
import { divIcon, latLngBounds, type LatLngTuple } from 'leaflet';
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polygon,
  Polyline,
  Popup,
  TileLayer,
  Tooltip as LeafletTooltip,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { useAuthStore } from '../../store/auth';
import { fetchOverviewTickets } from '../../api/commandCentre';
import type { ReviewQueueItem, IncidentCluster } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors, type ResolvedThemeColors } from '../../theme/useThemeColors';
import { getPriorityMapColor, resolveNandedCoords } from '../../utils/nandedGeo';
import { ErrorBanner } from '../../components/cmd/CommandPrimitives';
import { SkeletonCard } from '../../components/ui/Primitives';
import { Categories } from './OverviewPanels';
import {
  areaFor,
  atRisk,
  automatic,
  boundaries,
  canMap,
  day,
  district,
  isDone,
  midnight,
  overdue,
  reviewing,
  timestamp,
} from './overviewData';
import './overview.css';
import './district.css';

const bounds = latLngBounds(boundaries.flatMap((a) => a.polygons.flat(2)) as LatLngTuple[]);
const modes = [
  ['Heatmap', Flame],
  ['Clusters', Layers],
  ['Taluka view', Map],
] as const;
const options = ['Hotspots', 'Area names', 'Boundaries', 'Street map', 'Last 24 hours', 'Open only'] as const;
type LayersState = Record<(typeof options)[number], boolean>;
const defaults: LayersState = {
  Hotspots: true,
  'Area names': true,
  Boundaries: true,
  'Street map': true,
  'Last 24 hours': false,
  'Open only': false,
};
type Areas = ReturnType<typeof district>;
type Props = {
  days: number;
  initialArea: string;
  incidents: IncidentCluster[];
  inspect: (id: string) => void;
  resetDays: () => void;
};
const unique = (items: string[]) => [...new Set(items.filter(Boolean))].sort();

// Place labels in screen space so neighbouring talukas stay independently clickable.
function AreaLabels({
  areas,
  choose,
  selected,
  heat,
  names,
  themeColors,
}: {
  areas: Areas;
  choose: (name: string) => void;
  selected: string;
  heat: boolean;
  names: boolean;
  themeColors: ResolvedThemeColors;
}) {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const placed = useMemo(() => {
    const labelWidth = (text: string) => Math.max(26, (names ? text.length * 6.5 : 0) + 34);
    const labels = areas.map((a) => {
      // Both project() and unproject() operate in global world pixel space at `zoom`.
      // Mixing latLngToLayerPoint() with unproject() threw labels & leader lines off to the top-left.
      const point = map.project(a.center as LatLngTuple, zoom);
      const name = a.name.split(' ')[0];
      return { a, name, width: labelWidth(name), origin: point, point: point.clone() };
    });
    // Split overlap between neighbours instead of pushing the last label
    // across unrelated talukas. Keep the center available for a leader line.
    for (let pass = 0; pass < 40; pass++) {
      let moved = false;
      labels.forEach((a, i) => {
        for (const b of labels.slice(i + 1)) {
          const dx = a.point.x - b.point.x,
            dy = a.point.y - b.point.y;
          const overlapX = (a.width + b.width) / 2 + 4 - Math.abs(dx);
          const overlapY = 28 - Math.abs(dy);
          if (overlapX < 0.1 || overlapY < 0.1) continue;
          const axis = overlapX < overlapY ? 'x' : 'y';
          const push =
            (axis === 'x' ? overlapX : overlapY) * 0.51 * (a.point[axis] >= b.point[axis] ? 1 : -1);
          a.point[axis] += push;
          b.point[axis] -= push;
          moved = true;
        }
      });
      if (!moved) break;
    }
    return labels.map(({ a, name, width, point, origin }) => {
      const color = a.count ? getPriorityMapColor(a.priority, themeColors) : themeColors.muted;
      const label = document.createElement('span');
      label.className =
        'area-label' + (a.name === selected ? ' selected' : '') + (heat && a.count ? ' hot' : '');
      label.style.setProperty('--tone', color);
      const badge = document.createElement('b');
      badge.textContent = String(a.count);
      label.append(badge, names ? name : '');
      const icon = divIcon({
        html: label,
        className: 'area-anchor',
        iconSize: [width, 24],
        iconAnchor: [width / 2, 12],
      });
      return { a, icon, position: map.unproject(point, zoom), shifted: point.distanceTo(origin) > 14 };
    });
  }, [areas, map, zoom, names, selected, heat, themeColors]);
  return placed.map(({ a, icon, position, shifted }) => (
    <MarkerLabel key={a.name} {...{ a, icon, position, shifted, choose, lineColor: themeColors.muted }} />
  ));
}

function MarkerLabel({
  a,
  icon,
  position,
  shifted,
  choose,
  lineColor,
}: {
  a: Areas[number];
  icon: ReturnType<typeof divIcon>;
  position: import('leaflet').LatLng;
  shifted: boolean;
  choose: (n: string) => void;
  lineColor: string;
}) {
  return (
    <>
      {shifted && (
        <Polyline
          interactive={false}
          positions={[a.center as LatLngTuple, position]}
          pathOptions={{ weight: 1, color: lineColor, opacity: 0.55, dashArray: '2 3' }}
        />
      )}
      <Marker
        icon={icon}
        position={position}
        title={a.name + ' · ' + a.count}
        eventHandlers={{ click: () => choose(a.name) }}
      />
    </>
  );
}

function MapTools({ expanded, toggle }: { expanded: boolean; toggle: () => void }) {
  const map = useMap();
  useEffect(() => {
    let lastW = 0;
    let lastH = 0;
    const observer = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (!rect || rect.width < 10 || rect.height < 10) return;
      if (Math.abs(rect.width - lastW) <= 4 && Math.abs(rect.height - lastH) <= 4) return;
      lastW = rect.width;
      lastH = rect.height;
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [36, 30], animate: false });
    });
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);
  return (
    <div className="district-tools">
      <button aria-label={expanded ? 'Exit full screen' : 'Full screen'} onClick={toggle}>
        {expanded ? <Minimize /> : <Maximize />}
      </button>
      <button aria-label="Fit district" onClick={() => map.fitBounds(bounds, { padding: [40, 34] })}>
        <LocateFixed />
      </button>
    </div>
  );
}

export function DistrictMap({ days, initialArea, incidents, inspect, resetDays }: Props) {
  const { user } = useAuthStore();
  const themeColors = useThemeColors();
  const [now, setNow] = useState(Date.now);
  const [mode, setMode] = useState<(typeof modes)[number][0]>('Heatmap');
  const [selected, setSelected] = useState(boundaries.some((a) => a.name === initialArea) ? initialArea : '');
  const [category, setCategory] = useState('');
  const [department, setDepartment] = useState('');
  const [priority, setPriority] = useState('');
  const [locality, setLocality] = useState('');
  const [layers, setLayers] = useState(defaults);
  const [expanded, expand] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [layersOpen, setLayersOpen] = useState(false);
  const [areaPanelOpen, setAreaPanelOpen] = useState(true);
  const start = midnight(now) - (days - 1) * day;
  const query = useQuery({
    queryKey: ['cmd', 'district', user?.id, user?.role, start],
    queryFn: () => fetchOverviewTickets(new Date(start).toISOString()),
    staleTime: 20000,
    refetchInterval: 60000,
    retry: 1,
  });
  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now()), 60000);
    const close = (e: KeyboardEvent) => {
      if (e.key === 'Escape') expand(false);
    };
    window.addEventListener('keydown', close);
    return () => {
      window.clearInterval(tick);
      window.removeEventListener('keydown', close);
    };
  }, []);
  const windowTickets = useMemo(
    () => query.data?.tickets.filter((t) => timestamp(t.created_at) >= start) ?? [],
    [query.data, start],
  );
  const available = useMemo(() => windowTickets.filter(canMap), [windowTickets]);
  const filteredAll = useMemo(
    () =>
      windowTickets.filter(
        (t) =>
          (!category || category === t.category) &&
          (!department || department === t.department) &&
          (!priority || priority === t.priority_band) &&
          (!layers['Last 24 hours'] || timestamp(t.created_at) >= now - day) &&
          (!layers['Open only'] || !isDone(t)) &&
          (!locality || locality === t.locality),
      ),
    [windowTickets, category, department, priority, layers, now, locality],
  );
  const hiddenRestricted = useMemo(() => filteredAll.filter((t) => !canMap(t)), [filteredAll]);
  const rows = useMemo(() => filteredAll.filter(canMap), [filteredAll]);
  const reconciliation = useMemo(() => {
    let mapped = 0;
    let approx = 0;
    let unmapped = 0;
    for (const t of rows) {
      if (resolveNandedCoords(t.latitude, t.longitude, t.location) !== null) {
        mapped += 1;
      } else if (areaFor(t)) {
        approx += 1;
      } else {
        unmapped += 1;
      }
    }
    const hidden = hiddenRestricted.length;
    return {
      total: filteredAll.length,
      mapped,
      approx,
      unmapped,
      hidden,
      unmappedAndHidden: unmapped + hidden,
    };
  }, [rows, hiddenRestricted.length, filteredAll.length]);
  const areas = useMemo(() => district(rows, now, false), [rows, now]);
  const ranked = [...areas].sort((a, b) => b.count - a.count);
  const missing = rows.filter((t) => !areaFor(t));
  const list = (
    selected === 'unmapped' ? missing : rows.filter((t) => !selected || areaFor(t) === selected)
  ).sort((a, b) => timestamp(b.created_at) - timestamp(a.created_at));
  const linked = new Set(rows.map((t) => t.incident_id));
  const clusters = incidents.filter((i) => !i.restricted && linked.has(i.incident_id));
  const pins = clusters.flatMap((i) => {
    const coords = resolveNandedCoords(i.centroid_lat, i.centroid_lng, i.location_label);
    return coords ? [{ i, coords }] : [];
  });
  const clustersWithoutGps = Math.max(0, clusters.length - pins.length);
  const choose = (name: string) => setSelected(selected === name ? '' : name);
  const activeFilterCount =
    Number(mode !== 'Heatmap') +
    Number(Boolean(category)) +
    Number(Boolean(department)) +
    Number(Boolean(priority)) +
    Number(Boolean(locality));
  const activeLayerCount = options.filter((key) => layers[key]).length;
  const reset = () => {
    setSelected('');
    setCategory('');
    setPriority('');
    setDepartment('');
    setLocality('');
    setMode('Heatmap');
    setLayers(defaults);
    resetDays();
  };
  const filter = (name: string, values: string[], value: string, onChange: (value: string) => void) => (
    <label className="district-filter">
      <Tr text={name} />
      <select aria-label={name} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">
          <Tr text="All" />
        </option>
        {unique(values).map((v) => (
          <option key={v}>{v}</option>
        ))}
      </select>
    </label>
  );
  if (query.isLoading) return <SkeletonCard lines={8} />;
  if (query.error)
    return <ErrorBanner message="Unable to load district grievances" onRetry={() => void query.refetch()} />;
  return (
    <div className="cc district">
      {query.data?.limited && (
        <div className="cc-notice">
          <Tr text="The server returned a limited queue. Map totals may be incomplete." />
        </div>
      )}
      <div className="cc-panel district-toolbar">
        <div className="district-group-buttons">
          <button
            type="button"
            className="district-group-toggle"
            aria-expanded={filtersOpen}
            aria-controls="district-filters-panel"
            onClick={() => setFiltersOpen((v) => !v)}
          >
            <SlidersHorizontal />
            <span><Tr text="Map filters" /></span>
            <small className="tabular-nums">
              {activeFilterCount > 0 ? activeFilterCount : mode}
            </small>
          </button>
          <button
            type="button"
            className="district-group-toggle"
            aria-expanded={layersOpen}
            aria-controls="district-layers-panel"
            onClick={() => setLayersOpen((v) => !v)}
          >
            <Layers />
            <span><Tr text="Layer controls" /></span>
            <small className="tabular-nums">
              {activeLayerCount}/{options.length}
            </small>
          </button>
          <button
            type="button"
            className="district-group-toggle"
            aria-expanded={areaPanelOpen}
            aria-controls="district-area-panel"
            onClick={() => setAreaPanelOpen((v) => !v)}
          >
            {areaPanelOpen ? <PanelRightClose /> : <PanelRightOpen />}
            <span><Tr text={mode === 'Clusters' ? 'Incident clusters' : 'Area grievances'} /></span>
            <small className="tabular-nums">
              {mode === 'Clusters' ? clusters.length : list.length}
            </small>
          </button>
          {activeFilterCount > 0 && (
            <button
              type="button"
              className="district-group-reset"
              onClick={reset}
            >
              <RotateCcw />
              <span><Tr text="Reset" /></span>
            </button>
          )}
        </div>
        <div
          role="status"
          aria-label="Map count reconciliation"
          className="district-reconcile"
        >
          <span className="text-ink">
            <strong className="font-semibold">{reconciliation.total}</strong>{' '}
            <Tr text="Total" />
          </span>
          <span className="text-muted">·</span>
          <span className="text-allow">
            <strong className="font-semibold">{reconciliation.mapped}</strong>{' '}
            <Tr text="Mapped" />
          </span>
          <span className="text-muted">·</span>
          <span className="text-ask">
            <strong className="font-semibold">{reconciliation.approx}</strong>{' '}
            <Tr text="Approx/Cluster" />
          </span>
          <span className="text-muted">·</span>
          <span className="text-muted">
            <strong className="font-semibold text-ink">{reconciliation.unmappedAndHidden}</strong>{' '}
            <Tr text="Unmapped/Hidden" />
            <span className="ml-1">
              ({reconciliation.unmapped} <Tr text="unmapped" /> · {reconciliation.hidden}{' '}
              <Tr text="hidden" />)
            </span>
          </span>
          {mode === 'Clusters' ? (
            <span className="district-reconcile-note">
              {clusters.length} <Tr text="clusters" /> · {pins.length} <Tr text="GPS pins" /> ·{' '}
              {clustersWithoutGps} <Tr text="without GPS" />
            </span>
          ) : null}
        </div>
      </div>

      {(filtersOpen || layersOpen) && (
        <div className={filtersOpen && layersOpen ? 'district-groups-grid both-open' : 'district-groups-grid'}>
          {filtersOpen && (
            <section id="district-filters-panel" className="cc-panel district-filters-drawer">
              <div className="district-drawer-head">
                <SlidersHorizontal />
                <h3><Tr text="Map filters & view" /></h3>
                <button type="button" className="district-drawer-reset" onClick={reset}>
                  <RotateCcw />
                  <Tr text="Reset" />
                </button>
              </div>
              <div className="cc-switch">
                {modes.map(([key, Icon]) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={mode === key}
                    onClick={() => {
                      setMode(key);
                      if (key === 'Clusters') setSelected('');
                    }}
                  >
                    <Icon />
                    <Tr text={key} />
                  </button>
                ))}
              </div>
              <div className="district-filters-fields">
                {filter(
                  'Category',
                  available.map((t) => t.category),
                  category,
                  setCategory,
                )}
                {filter(
                  'Department',
                  available.map((t) => t.department),
                  department,
                  setDepartment,
                )}
                {filter(
                  'Priority',
                  available.map((t) => t.priority_band),
                  priority,
                  setPriority,
                )}
                {filter(
                  'City / locality',
                  available.map((t) => t.locality ?? ''),
                  locality,
                  setLocality,
                )}
              </div>
            </section>
          )}

          {layersOpen && (
            <section id="district-layers-panel" className="cc-panel district-layers-drawer">
              <div className="district-drawer-head">
                <Layers />
                <h3><Tr text="Layer controls" /></h3>
              </div>
              <div className="district-layer-toggles">
                {options.map((key) => (
                  <button
                    key={key}
                    type="button"
                    role="switch"
                    aria-checked={layers[key]}
                    onClick={() => setLayers({ ...layers, [key]: !layers[key] })}
                  >
                    <Tr text={key} />
                    <i />
                  </button>
                ))}
              </div>
              <div className="district-legend-inline">
                <span className="district-legend-title">
                  <Tr text="Highest priority" />:
                </span>
                {[
                  [80, 'Critical · 80+'],
                  [60, 'High · 60–79'],
                  [35, 'Medium · 35–59'],
                  [0, 'Low · under 35'],
                ].map(([score, label]) => (
                  <div key={score}>
                    <i style={{ background: getPriorityMapColor(Number(score), themeColors) }} />
                    <Tr text={String(label)} />
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      <div className={areaPanelOpen ? 'district-board' : 'district-board area-collapsed'}>
        <div className={expanded ? 'district-map map-expanded' : 'district-map'}>
          <MapContainer
            bounds={bounds}
            zoomSnap={0.25}
            zoomDelta={0.5}
            maxZoom={18}
            minZoom={7}
            scrollWheelZoom={false}
            style={{ height: '100%', width: '100%' }}
          >
            {layers['Street map'] && (
              <TileLayer
                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution="&copy; OpenStreetMap contributors"
              />
            )}
            {areas.map((a) => {
              const active = selected === a.name;
              const hotspot = a.count > 0 && mode === 'Heatmap' && layers.Hotspots;
              const color = hotspot
                ? getPriorityMapColor(a.priority, themeColors)
                : mode === 'Taluka view'
                  ? themeColors.accent
                  : themeColors.muted;
              return (
                <Polygon
                  key={a.name}
                  positions={a.polygons as LatLngTuple[][][]}
                  pathOptions={{
                    color: active ? themeColors.text : hotspot ? color : themeColors.muted,
                    weight: active ? 2.5 : hotspot ? 1.75 : 1.1,
                    opacity: active ? 1 : hotspot ? 0.9 : 0.65,
                    stroke: layers.Boundaries || active,
                    fillColor: active && !hotspot ? themeColors.accent : color,
                    fillOpacity: active ? 0.45 : hotspot ? 0.42 : mode === 'Clusters' ? 0.06 : 0.08,
                  }}
                  eventHandlers={{
                    click: () => {
                      if (mode === 'Clusters') setMode('Taluka view');
                      choose(a.name);
                    },
                  }}
                >
                  <LeafletTooltip sticky direction="top" opacity={0.95}>
                    {a.name} · {a.count}
                  </LeafletTooltip>
                </Polygon>
              );
            })}
            {mode !== 'Clusters' && (layers['Area names'] || layers.Hotspots) && (
              <AreaLabels
                areas={areas}
                choose={choose}
                selected={selected}
                heat={layers.Hotspots && mode === 'Heatmap'}
                names={layers['Area names']}
                themeColors={themeColors}
              />
            )}
            {mode === 'Clusters' &&
              pins.map(({ i, coords }) => (
                <CircleMarker
                  key={i.incident_id}
                  center={coords}
                  radius={Math.max(8, i.priority_score / 5)}
                  pathOptions={{
                    color: themeColors.surface,
                    fillColor: getPriorityMapColor(i.priority_score, themeColors),
                    weight: 2,
                    fillOpacity: 0.88,
                  }}
                >
                  <Popup>
                    <b>
                      {i.category} · {i.location_label}
                    </b>
                    <p>
                      {i.priority_band} · {i.priority_score}/100
                    </p>
                    <button
                      onClick={() => {
                        expand(false);
                        inspect(i.incident_id);
                      }}
                    >
                      <Tr text="Inspect incident" /> →
                    </button>
                  </Popup>
                </CircleMarker>
              ))}
            <MapTools expanded={expanded} toggle={() => expand(!expanded)} />
          </MapContainer>
          <span className="district-caption">
            <Tr text="Nanded District GIS Hotspot Map" />
          </span>
        </div>
        {areaPanelOpen && (
        <aside id="district-area-panel" className="cc-panel district-list">
          <div className="cc-head">
            <h2>
              <MapPin />
              <Tr text={mode === 'Clusters' ? 'Incident clusters' : 'Area grievances'} />
            </h2>
            <div className="flex items-center gap-1.5">
              <b>{mode === 'Clusters' ? clusters.length : list.length}</b>
              <button
                type="button"
                aria-label="Collapse area grievances panel"
                onClick={() => setAreaPanelOpen(false)}
                className="district-panel-close"
              >
                <PanelRightClose />
              </button>
            </div>
          </div>
          {mode === 'Clusters' ? (
            <>
              <small className="tabular-nums">
                {pins.length} <Tr text="with verified coordinates" /> · {clustersWithoutGps}{' '}
                <Tr text="without GPS" />
              </small>
              <div className="district-items">
                {clusters.map((i) => (
                  <button key={i.incident_id} onClick={() => inspect(i.incident_id)}>
                    <Layers />
                    <span>
                      {i.category}
                      <small>
                        {i.incident_id} · {i.location_label}
                      </small>
                    </span>
                    <b>{i.priority_score}</b>
                  </button>
                ))}
                {!clusters.length && (
                  <div className="cc-empty">
                    <Tr text="No linked incidents in this period" />
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <select
                className="workspace-select"
                aria-label="Select taluka"
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
              >
                <option value="">All talukas ({rows.length})</option>
                {areas.map((a) => (
                  <option key={a.name} value={a.name}>
                    {a.name} ({a.count})
                  </option>
                ))}
                <option value="unmapped">Unmapped ({missing.length})</option>
              </select>
              <div className="district-items" key={selected}>
                {list.map((t) => (
                  <Grievance key={t.ticket_id} ticket={t} />
                ))}
                {!list.length && (
                  <div className="cc-empty">
                    <Tr text="No grievances match these filters" />
                  </div>
                )}
              </div>
              {selected ? (
                <button className="district-link" onClick={() => setSelected('')}>
                  <Tr text="Show all talukas" /> →
                </button>
              ) : (
                <button className="district-link" onClick={() => setSelected('unmapped')}>
                  {missing.length} <Tr text="without a matching taluka" /> →
                </button>
              )}
            </>
          )}
        </aside>
        )}
      </div>
      <div className="district-bottom">
        <section className="cc-panel">
          <div className="cc-head">
            <h2>
              <Building2 />
              <Tr text="District overview" />
            </h2>
          </div>
          <div className="district-metrics">
            {(
              [
                [TicketCheck, 'Total', rows.length],
                [CircleDot, 'Auto-resolved', rows.filter(automatic).length],
                [Clock3, 'In review', rows.filter(reviewing).length],
                [Target, 'At risk', rows.filter((t) => atRisk(t) && !overdue(t, now)).length],
                [Flame, 'Overdue', rows.filter((t) => overdue(t, now)).length],
              ] as const
            ).map(([Icon, label, n]) => (
              <div key={label}>
                <Icon />
                <b>{n}</b>
                <small>
                  <Tr text={label} />
                </small>
              </div>
            ))}
          </div>
        </section>
        <section className="cc-panel">
          <div className="cc-head">
            <h2>
              <ChartBar />
              <Tr text="Grievances by taluka" />
            </h2>
          </div>
          <div className="district-ranking">
            {ranked.map((a) => (
              <button
                key={a.name}
                onClick={() => {
                  setMode('Taluka view');
                  choose(a.name);
                }}
                aria-pressed={selected === a.name}
              >
                <span>{a.name}</span>
                <b>{a.count}</b>
                <i>
                  <span style={{ width: (100 * a.count) / (ranked[0].count || 1) + '%' }} />
                </i>
              </button>
            ))}
          </div>
        </section>
        <Categories rows={rows} />
      </div>
      <footer>
        <span>
          <Tr text="Restricted cases are excluded. Labels represent areas, not individual addresses." />
        </span>
        <a href="https://github.com/rahulwebgis/maharashtra-ndvi-explorer" target="_blank" rel="noreferrer">
          Nanded boundaries · Rahul Gawai <ArrowUpRight />
        </a>
      </footer>
    </div>
  );
}

function Grievance({ ticket: t }: { ticket: ReviewQueueItem }) {
  return (
    <Link to={'/cmd/cases/' + encodeURIComponent(t.ticket_id)}>
      <TicketCheck />
      <span>
        {t.summary_en}
        <small>
          {t.ticket_id} · {t.locality || t.location}
        </small>
      </span>
      <span className={'cc-tag ' + t.priority_band}>{t.priority_band.toLowerCase()}</span>
    </Link>
  );
}
