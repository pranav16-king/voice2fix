import { useEffect, useMemo, useRef, useState } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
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
  Map as MapIcon,
  MapPin,
  Maximize,
  Minimize,
  Minus,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  Target,
  TicketCheck,
} from 'lucide-react';
import {
  CompactSortSelect,
  sortGrievanceItems,
  type GrievanceSortKey,
} from '../../components/ui/CompactSortSelect';
import L, { divIcon, latLngBounds, type LatLngTuple } from 'leaflet';
import {
  MapContainer,
  Marker,
  Polygon,
  Polyline,
  TileLayer,
  Tooltip as LeafletTooltip,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { useAuthStore } from '../../store/auth';
import { fetchOverviewTickets } from '../../api/commandCentre';
import type { IncidentCluster, ReviewQueueItem } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { useTheme } from '../../theme/ThemeProvider';
import { useThemeColors, type ResolvedThemeColors } from '../../theme/useThemeColors';
import { getPriorityMapColor, resolveNandedCoords } from '../../utils/nandedGeo';
import { ErrorBanner } from '../../components/cmd/CommandPrimitives';
import { SkeletonCard } from '../../components/ui/Primitives';
import { Categories } from './OverviewPanels';
import { GrievanceHeatLayer, type HeatPoint } from './GrievanceHeatLayer';
import { MapOverlayRail, type RailCategoryStat } from './MapOverlayRail';
import { MapPinDetailCard, type SelectedMapTarget } from './MapPinDetailCard';
import {
  getCategoryVisual,
  isApproximateLocation,
  priorityBadgeColor,
  priorityHeatWeight,
} from './mapCategoryMeta';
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
  ['Taluka view', MapIcon],
] as const;
const options = [
  'Hotspots',
  'Area names',
  'Boundaries',
  'Street map',
  'Last 24 hours',
  'Open only',
] as const;
type LayersState = Record<(typeof options)[number], boolean>;
const defaults: LayersState = {
  Hotspots: true,
  'Area names': true,
  Boundaries: true,
  'Street map': true,
  'Last 24 hours': false,
  'Open only': false,
};

type BaseStyle = 'dark' | 'street' | 'satellite';
const BASE_TILES: Record<
  BaseStyle,
  { label: string; url: string; attribution: string; dark: boolean; invertOsm?: boolean }
> = {
  dark: {
    label: 'Dark',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    dark: true,
    invertOsm: true,
  },
  street: {
    label: 'Street',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    dark: false,
  },
  satellite: {
    label: 'Satellite',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    dark: true,
  },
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

const iconSvgCache = new Map<string, string>();
function getStaticCategorySvg(category: string): string {
  const key = category.trim().toLowerCase();
  const cached = iconSvgCache.get(key);
  if (cached) return cached;
  const { Icon } = getCategoryVisual(category);
  const svg = renderToStaticMarkup(<Icon size={14} strokeWidth={2} aria-hidden="true" />);
  iconSvgCache.set(key, svg);
  return svg;
}

const incidentSvg = renderToStaticMarkup(<Layers size={13} strokeWidth={2} aria-hidden="true" />);

interface ExactTicketPoint {
  ticket: ReviewQueueItem;
  lat: number;
  lng: number;
  approx: boolean;
}

interface ExactIncidentPoint {
  incident: IncidentCluster;
  lat: number;
  lng: number;
}

// Place taluka labels in screen space so neighbouring talukas stay independently clickable.
function AreaLabels({
  areas,
  choose,
  selected,
  heat,
  names,
  subtle,
  themeColors,
}: {
  areas: Areas;
  choose: (name: string) => void;
  selected: string;
  heat: boolean;
  names: boolean;
  subtle: boolean;
  themeColors: ResolvedThemeColors;
}) {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const placed = useMemo(() => {
    const labelWidth = (text: string) => Math.max(26, (names ? text.length * 6.5 : 0) + 34);
    const labels = areas.map((a) => {
      const point = map.project(a.center as LatLngTuple, zoom);
      const name = a.name.split(' ')[0];
      return { a, name, width: labelWidth(name), origin: point, point: point.clone() };
    });
    for (let pass = 0; pass < 40; pass++) {
      let moved = false;
      labels.forEach((a, i) => {
        for (const b of labels.slice(i + 1)) {
          const dx = a.point.x - b.point.x;
          const dy = a.point.y - b.point.y;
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
        'area-label' +
        (a.name === selected ? ' selected' : '') +
        (heat && a.count ? ' hot' : '') +
        (subtle ? ' subtle' : '');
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
  }, [areas, map, zoom, names, selected, heat, subtle, themeColors]);
  return placed.map(({ a, icon, position, shifted }) => (
    <MarkerLabel
      key={a.name}
      a={a}
      icon={icon}
      position={position}
      shifted={shifted}
      choose={choose}
      lineColor={themeColors.muted}
    />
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
          pathOptions={{ weight: 1, color: lineColor, opacity: 0.45, dashArray: '2 3' }}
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

interface PinCluster {
  key: string;
  lat: number;
  lng: number;
  items: ExactTicketPoint[];
  maxPriority: number;
  priorityBand: string;
}

function MapPinLayer({
  ticketPoints,
  incidentPoints,
  onSelectTarget,
  zoomTarget,
  onClearZoomTarget,
}: {
  ticketPoints: ExactTicketPoint[];
  incidentPoints: ExactIncidentPoint[];
  onSelectTarget: (target: SelectedMapTarget) => void;
  zoomTarget: { lat: number; lng: number; nonce: number } | null;
  onClearZoomTarget: () => void;
}) {
  const map = useMap();
  const [zoom, setZoom] = useState(typeof map.getZoom === 'function' ? map.getZoom() : 9);
  useMapEvents({
    zoomend: () => {
      if (typeof map.getZoom === 'function') setZoom(map.getZoom());
    },
  });

  useEffect(() => {
    if (!zoomTarget) return;
    if (typeof map.setView === 'function') {
      const nextZoom = Math.min(18, Math.max(zoom + 2, 13));
      map.setView([zoomTarget.lat, zoomTarget.lng], nextZoom);
    }
    onClearZoomTarget();
  }, [zoomTarget, map, zoom, onClearZoomTarget]);

  // Real screen-space clustering so overlapping pins collapse cleanly into numbered badges.
  const clusters = useMemo<PinCluster[]>(() => {
    if (ticketPoints.length === 0 || typeof map.project !== 'function') return [];
    const radiusPx = zoom >= 16 ? 16 : 44;
    const placed: Array<{
      x: number;
      y: number;
      latSum: number;
      lngSum: number;
      items: ExactTicketPoint[];
      maxPriority: number;
      priorityBand: string;
    }> = [];

    for (const tp of ticketPoints) {
      const pt = map.project([tp.lat, tp.lng], zoom);
      if (!pt || typeof pt.x !== 'number' || typeof pt.y !== 'number') continue;
      let match: (typeof placed)[number] | undefined;
      let bestDist = radiusPx;
      for (const c of placed) {
        const d = Math.hypot(c.x - pt.x, c.y - pt.y);
        if (d < bestDist) {
          bestDist = d;
          match = c;
        }
      }
      if (match) {
        match.items.push(tp);
        match.latSum += tp.lat;
        match.lngSum += tp.lng;
        if (tp.ticket.priority_score > match.maxPriority) {
          match.maxPriority = tp.ticket.priority_score;
          match.priorityBand = tp.ticket.priority_band;
        }
      } else {
        placed.push({
          x: pt.x,
          y: pt.y,
          latSum: tp.lat,
          lngSum: tp.lng,
          items: [tp],
          maxPriority: tp.ticket.priority_score,
          priorityBand: tp.ticket.priority_band,
        });
      }
    }

    return placed.map((c) => {
      const count = c.items.length;
      const firstId = c.items[0].ticket.ticket_id;
      return {
        key: count === 1 ? `pin-${firstId}` : `cluster-${firstId}-${count}`,
        lat: c.latSum / count,
        lng: c.lngSum / count,
        items: c.items,
        maxPriority: c.maxPriority,
        priorityBand: c.priorityBand,
      };
    });
  }, [ticketPoints, map, zoom]);

  return (
    <>
      {clusters.map((cluster) => {
        if (cluster.items.length === 1) {
          const item = cluster.items[0];
          const { color } = getCategoryVisual(item.ticket.category);
          const pColor = priorityBadgeColor(item.ticket.priority_band);
          const el = document.createElement('span');
          el.className = 'district-cat-pin' + (item.approx ? ' is-approx' : '');
          el.style.setProperty('--cat', color);
          el.style.setProperty('--pcol', pColor);
          // Inject only static Lucide SVG markup; all dynamic text stays in textContent/React.
          el.innerHTML = getStaticCategorySvg(item.ticket.category);
          const dot = document.createElement('i');
          dot.className = 'district-cat-pin-dot';
          el.appendChild(dot);

          const icon = divIcon({
            html: el,
            className: 'district-pin-anchor',
            iconSize: [30, 30],
            iconAnchor: [15, 15],
          });

          return (
            <Marker
              key={cluster.key}
              position={[item.lat, item.lng]}
              icon={icon}
              zIndexOffset={250}
              title={`${item.ticket.category} · ${item.ticket.ticket_id}${item.approx ? ' (Approx.)' : ''}`}
              eventHandlers={{
                click: () =>
                  onSelectTarget({
                    kind: 'ticket',
                    ticket: item.ticket,
                    exactGps: !item.approx,
                  }),
              }}
            />
          );
        }

        const pColor = priorityBadgeColor(cluster.priorityBand);
        const count = cluster.items.length;
        const size = count >= 20 ? 44 : count >= 8 ? 38 : 34;
        const el = document.createElement('span');
        el.className = 'district-cluster-pin';
        el.style.setProperty('--pcol', pColor);
        const num = document.createElement('b');
        num.textContent = String(count);
        el.appendChild(num);

        const icon = divIcon({
          html: el,
          className: 'district-pin-anchor',
          iconSize: [size, size],
          iconAnchor: [size / 2, size / 2],
        });

        return (
          <Marker
            key={cluster.key}
            position={[cluster.lat, cluster.lng]}
            icon={icon}
            zIndexOffset={320}
            title={`${count} clustered grievances`}
            eventHandlers={{
              click: () =>
                onSelectTarget({
                  kind: 'cluster',
                  tickets: cluster.items.map((i) => i.ticket),
                  lat: cluster.lat,
                  lng: cluster.lng,
                }),
            }}
          />
        );
      })}

      {incidentPoints.map(({ incident: inc, lat, lng }) => {
        const { color } = getCategoryVisual(inc.category);
        const pColor = priorityBadgeColor(inc.priority_band);
        const count = Math.max(inc.member_count, inc.members.length);
        const el = document.createElement('span');
        el.className = 'district-incident-pin';
        el.style.setProperty('--cat', color);
        el.style.setProperty('--pcol', pColor);
        el.innerHTML = incidentSvg;
        const badge = document.createElement('b');
        badge.textContent = String(count);
        el.appendChild(badge);

        const icon = divIcon({
          html: el,
          className: 'district-pin-anchor',
          iconSize: [42, 26],
          iconAnchor: [21, 13],
        });

        return (
          <Marker
            key={`inc-${inc.incident_id}`}
            position={[lat, lng]}
            icon={icon}
            zIndexOffset={380}
            title={`Incident ${inc.incident_id} · ${count} reports`}
            eventHandlers={{
              click: () =>
                onSelectTarget({
                  kind: 'incident',
                  incident: inc,
                  exactGps: true,
                }),
            }}
          />
        );
      })}
    </>
  );
}

function MapScaleControl() {
  const map = useMap();
  useEffect(() => {
    if (
      typeof L.control?.scale !== 'function' ||
      typeof map.addControl !== 'function' ||
      typeof map.removeControl !== 'function'
    ) {
      return;
    }
    const ctrl = L.control.scale({ position: 'bottomleft', imperial: false, metric: true });
    ctrl.addTo(map);
    return () => {
      map.removeControl(ctrl);
    };
  }, [map]);
  return null;
}

function MapTools({
  expanded,
  toggle,
  baseStyle,
  onChangeBaseStyle,
  fitPoints,
}: {
  expanded: boolean;
  toggle: () => void;
  baseStyle: BaseStyle;
  onChangeBaseStyle: (style: BaseStyle) => void;
  fitPoints: LatLngTuple[];
}) {
  const map = useMap();
  const [styleMenuOpen, setStyleMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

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

  useEffect(() => {
    if (!styleMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setStyleMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [styleMenuOpen]);

  const handleFit = () => {
    if (fitPoints.length > 0) {
      const ptBounds = latLngBounds(fitPoints);
      if (ptBounds.isValid()) {
        map.fitBounds(ptBounds.pad(0.2), { maxZoom: 13 });
        return;
      }
    }
    map.fitBounds(bounds, { padding: [40, 34] });
  };

  return (
    <div className="district-tools" ref={menuRef}>
      <button
        type="button"
        aria-label="Zoom in"
        onClick={() => {
          if (typeof map.zoomIn === 'function') map.zoomIn();
        }}
      >
        <Plus />
      </button>
      <button
        type="button"
        aria-label="Zoom out"
        onClick={() => {
          if (typeof map.zoomOut === 'function') map.zoomOut();
        }}
      >
        <Minus />
      </button>
      <button type="button" aria-label="Fit district" onClick={handleFit}>
        <LocateFixed />
      </button>
      <div className="district-style-wrap">
        <button
          type="button"
          aria-label="Change map style"
          aria-expanded={styleMenuOpen}
          onClick={() => setStyleMenuOpen((v) => !v)}
        >
          <Layers />
        </button>
        {styleMenuOpen && (
          <div className="district-style-menu" role="menu" aria-label="Base map style">
            {(['dark', 'street', 'satellite'] as BaseStyle[]).map((styleKey) => (
              <button
                key={styleKey}
                type="button"
                role="menuitemradio"
                aria-checked={baseStyle === styleKey}
                onClick={() => {
                  onChangeBaseStyle(styleKey);
                  setStyleMenuOpen(false);
                }}
              >
                <Tr text={BASE_TILES[styleKey].label} />
              </button>
            ))}
          </div>
        )}
      </div>
      <button
        type="button"
        aria-label={expanded ? 'Exit full screen' : 'Full screen'}
        onClick={toggle}
      >
        {expanded ? <Minimize /> : <Maximize />}
      </button>
    </div>
  );
}

export function DistrictMap({ days, initialArea, incidents, inspect, resetDays }: Props) {
  const { user } = useAuthStore();
  const { resolvedMode } = useTheme();
  const themeColors = useThemeColors();

  const [now, setNow] = useState(Date.now);
  const [mode, setMode] = useState<(typeof modes)[number][0]>('Heatmap');
  const [selected, setSelected] = useState(
    boundaries.some((a) => a.name === initialArea) ? initialArea : '',
  );
  const [category, setCategory] = useState('');
  const [hiddenCategories, setHiddenCategories] = useState<Set<string>>(() => new Set());
  const [department, setDepartment] = useState('');
  const [priority, setPriority] = useState('');
  const [locality, setLocality] = useState('');
  const [layers, setLayers] = useState(defaults);
  const [expanded, expand] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [layersOpen, setLayersOpen] = useState(false);
  const [areaPanelOpen, setAreaPanelOpen] = useState(true);
  const [railOpen, setRailOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true,
  );
  const [listSort, setListSort] = useState<GrievanceSortKey>('latest');
  const [baseStyleOverride, setBaseStyleOverride] = useState<BaseStyle | null>(null);
  const [selectedTarget, setSelectedTarget] = useState<SelectedMapTarget | null>(null);
  const [zoomTarget, setZoomTarget] = useState<{ lat: number; lng: number; nonce: number } | null>(
    null,
  );

  const baseStyle: BaseStyle = baseStyleOverride ?? (resolvedMode === 'dark' ? 'dark' : 'street');
  const activeTile = BASE_TILES[baseStyle];
  const darkSurface = activeTile.dark;

  const start = midnight(now) - (days - 1) * day;
  const query = useQuery({
    queryKey: ['cmd', 'district', user?.id, user?.role, start],
    queryFn: () => fetchOverviewTickets(new Date(start).toISOString()),
    staleTime: 60_000,
    refetchInterval: 120_000,
    refetchIntervalInBackground: false,
    retry: 1,
  });

  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now()), 60000);
    const close = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (selectedTarget) setSelectedTarget(null);
        else expand(false);
      }
    };
    window.addEventListener('keydown', close);
    return () => {
      window.clearInterval(tick);
      window.removeEventListener('keydown', close);
    };
  }, [selectedTarget]);

  const windowTickets = useMemo(
    () => query.data?.tickets.filter((t) => timestamp(t.created_at) >= start) ?? [],
    [query.data, start],
  );
  const available = useMemo(() => windowTickets.filter(canMap), [windowTickets]);

  // Tickets matching every non-category filter (used to build live category rail counts).
  const baseFilteredAll = useMemo(
    () =>
      windowTickets.filter(
        (t) =>
          (!department || department === t.department) &&
          (!priority || priority === t.priority_band) &&
          (!layers['Last 24 hours'] || timestamp(t.created_at) >= now - day) &&
          (!layers['Open only'] || !isDone(t)) &&
          (!locality || locality === t.locality),
      ),
    [windowTickets, department, priority, layers, now, locality],
  );

  const isCategoryVisible = useMemo(
    () => (cat: string) => (category ? category === cat : !hiddenCategories.has(cat)),
    [category, hiddenCategories],
  );

  const railCategories = useMemo<RailCategoryStat[]>(() => {
    const counts = new Map<string, number>();
    for (const t of baseFilteredAll) {
      if (!canMap(t)) continue;
      counts.set(t.category, (counts.get(t.category) ?? 0) + 1);
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([name, count]) => ({
        name,
        count,
        visible: isCategoryVisible(name),
      }));
  }, [baseFilteredAll, isCategoryVisible]);

  const handleToggleCategory = (catName: string) => {
    setSelectedTarget(null);
    if (category) {
      // Transition cleanly from single-select dropdown into multi-toggle rail state.
      if (category === catName) {
        setCategory('');
        setHiddenCategories(new Set([catName]));
      } else {
        const nextHidden = new Set<string>();
        for (const c of railCategories) {
          if (c.name !== category && c.name !== catName) {
            nextHidden.add(c.name);
          }
        }
        setCategory('');
        setHiddenCategories(nextHidden);
      }
      return;
    }
    setHiddenCategories((prev) => {
      const next = new Set(prev);
      if (next.has(catName)) next.delete(catName);
      else next.add(catName);
      return next;
    });
  };

  const filteredAll = useMemo(
    () => baseFilteredAll.filter((t) => isCategoryVisible(t.category)),
    [baseFilteredAll, isCategoryVisible],
  );
  const hiddenRestricted = useMemo(() => filteredAll.filter((t) => !canMap(t)), [filteredAll]);
  const rows = useMemo(() => filteredAll.filter(canMap), [filteredAll]);

  const { exactTicketPoints, heatPoints, fitPoints, reconciliation } = useMemo(() => {
    const exactPts: ExactTicketPoint[] = [];
    const heatPts: HeatPoint[] = [];
    const fitPts: LatLngTuple[] = [];
    let mapped = 0;
    let approx = 0;
    let unmapped = 0;

    const areaCenterByName = new Map<string, [number, number]>(
      boundaries.map((b) => [b.name, [b.center[0], b.center[1]]]),
    );

    for (const t of rows) {
      const coords = resolveNandedCoords(t.latitude, t.longitude, t.location);
      if (coords !== null) {
        mapped += 1;
        const isApproxMeta = isApproximateLocation(t, true);
        exactPts.push({ ticket: t, lat: coords[0], lng: coords[1], approx: isApproxMeta });
        heatPts.push({
          lat: coords[0],
          lng: coords[1],
          weight: priorityHeatWeight(t.priority_score, isApproxMeta),
          approximate: isApproxMeta,
        });
        fitPts.push(coords);
      } else {
        const talukaName = areaFor(t);
        if (talukaName) {
          approx += 1;
          const center = areaCenterByName.get(talukaName);
          if (center) {
            // Soft area-wide thermal wash only — NEVER rendered as an exact street-level pin.
            heatPts.push({
              lat: center[0],
              lng: center[1],
              weight: priorityHeatWeight(t.priority_score, true),
              approximate: true,
            });
          }
        } else {
          unmapped += 1;
        }
      }
    }

    const hidden = hiddenRestricted.length;
    return {
      exactTicketPoints: exactPts,
      heatPoints: heatPts,
      fitPoints: fitPts,
      reconciliation: {
        total: filteredAll.length,
        mapped,
        approx,
        unmapped,
        hidden,
        unmappedAndHidden: unmapped + hidden,
      },
    };
  }, [rows, hiddenRestricted.length, filteredAll.length]);

  const incidentPoints = useMemo<ExactIncidentPoint[]>(() => {
    const out: ExactIncidentPoint[] = [];
    for (const inc of incidents) {
      if (inc.restricted) continue;
      if (!isCategoryVisible(inc.category)) continue;
      if (department && inc.department !== department && inc.department_id !== department) {
        // Department dropdown uses department names; compare both safely.
        continue;
      }
      if (priority && inc.priority_band !== priority) continue;
      const coords = resolveNandedCoords(inc.centroid_lat, inc.centroid_lng, inc.location_label);
      if (coords === null) continue;
      out.push({ incident: inc, lat: coords[0], lng: coords[1] });
    }
    return out;
  }, [incidents, isCategoryVisible, department, priority]);

  const areas = useMemo(() => district(rows, now, false), [rows, now]);
  const ranked = [...areas].sort((a, b) => b.count - a.count);
  const missing = rows.filter((t) => !areaFor(t));
  const list = sortGrievanceItems(
    selected === 'unmapped' ? missing : rows.filter((t) => !selected || areaFor(t) === selected),
    listSort,
    {
      date: (t) => t.created_at,
      priority: (t) => t.priority_score,
      sla: (t) => t.sla_deadline,
    },
  );
  const choose = (name: string) => setSelected(selected === name ? '' : name);

  const activeFilterCount =
    Number(mode !== 'Heatmap') +
    Number(Boolean(category)) +
    hiddenCategories.size +
    Number(Boolean(department)) +
    Number(Boolean(priority)) +
    Number(Boolean(locality));
  const activeLayerCount = options.filter((key) => layers[key]).length;
  const hasActiveOverrides =
    activeFilterCount > 0 ||
    Boolean(selected) ||
    layers['Last 24 hours'] ||
    layers['Open only'];

  const reset = () => {
    setSelected('');
    setCategory('');
    setHiddenCategories(new Set());
    setPriority('');
    setDepartment('');
    setLocality('');
    setMode('Heatmap');
    setLayers(defaults);
    setSelectedTarget(null);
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
    return (
      <ErrorBanner
        message="Unable to load district grievances"
        onRetry={() => void query.refetch()}
      />
    );

  const showSmoothHeat = mode === 'Heatmap' && layers.Hotspots;
  const showEmptyOverlay =
    reconciliation.mapped === 0 && reconciliation.approx === 0 && incidentPoints.length === 0;
  const showApproxOnlyNotice =
    reconciliation.mapped === 0 && reconciliation.approx > 0 && incidentPoints.length === 0;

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
            <span>
              <Tr text="Map filters" />
            </span>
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
            <span>
              <Tr text="Layer controls" />
            </span>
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
            <span>
              <Tr text="Area grievances" />
            </span>
            <small className="tabular-nums">{list.length}</small>
          </button>
          {activeFilterCount > 0 && (
            <button type="button" className="district-group-reset" onClick={reset}>
              <RotateCcw />
              <span>
                <Tr text="Reset" />
              </span>
            </button>
          )}
        </div>
        <div role="status" aria-label="Map count reconciliation" className="district-reconcile">
          <span className="text-ink">
            <strong className="font-semibold">{reconciliation.total}</strong> <Tr text="Total" />
          </span>
          <span className="text-muted">·</span>
          <span className="text-allow">
            <strong className="font-semibold">{reconciliation.mapped}</strong> <Tr text="Mapped" />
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
        </div>
      </div>

      {(filtersOpen || layersOpen) && (
        <div
          className={
            filtersOpen && layersOpen ? 'district-groups-grid both-open' : 'district-groups-grid'
          }
        >
          {filtersOpen && (
            <section id="district-filters-panel" className="cc-panel district-filters-drawer">
              <div className="district-drawer-head">
                <SlidersHorizontal />
                <h3>
                  <Tr text="Map filters & view" />
                </h3>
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
                    onClick={() => setMode(key)}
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
                  (val) => {
                    setCategory(val);
                    setHiddenCategories(new Set());
                    setSelectedTarget(null);
                  },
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
                <h3>
                  <Tr text="Layer controls" />
                </h3>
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
        <div
          className={[
            'district-map',
            expanded ? 'map-expanded' : '',
            activeTile.invertOsm ? 'v2f-dark-tiles' : '',
          ]
            .filter(Boolean)
            .join(' ')}
          data-map-surface={darkSurface ? 'dark' : 'light'}
        >
          <MapContainer
            bounds={bounds}
            zoomControl={false}
            zoomSnap={0.25}
            zoomDelta={0.5}
            maxZoom={18}
            minZoom={7}
            scrollWheelZoom={true}
            style={{ height: '100%', width: '100%' }}
          >
            {layers['Street map'] && (
              <TileLayer
                key={baseStyle}
                url={activeTile.url}
                attribution={activeTile.attribution}
              />
            )}

            <GrievanceHeatLayer
              points={heatPoints}
              darkSurface={darkSurface}
              enabled={showSmoothHeat}
            />

            {areas.map((a) => {
              const active = selected === a.name;
              const hotspot = a.count > 0 && mode === 'Heatmap' && layers.Hotspots;
              const talukaFill = hotspot
                ? getPriorityMapColor(a.priority, themeColors)
                : mode === 'Taluka view'
                  ? themeColors.accent
                  : themeColors.muted;
              const borderStroke = active
                ? themeColors.text
                : darkSurface
                  ? 'rgba(255,255,255,0.22)'
                  : themeColors.muted;
              return (
                <Polygon
                  key={a.name}
                  positions={a.polygons as LatLngTuple[][][]}
                  pathOptions={{
                    color: borderStroke,
                    weight: active ? 2.25 : showSmoothHeat ? 1.0 : hotspot ? 1.75 : 1.1,
                    opacity: active ? 1 : showSmoothHeat ? 0.55 : 0.72,
                    stroke: layers.Boundaries || active,
                    fillColor: active && !hotspot ? themeColors.accent : talukaFill,
                    // Keep fill delicate under the smooth canvas heatmap so radial colors shine cleanly.
                    fillOpacity: showSmoothHeat
                      ? active
                        ? 0.18
                        : 0.03
                      : active
                        ? 0.42
                        : mode === 'Taluka view' && a.count > 0
                          ? 0.28
                          : 0.06,
                  }}
                  eventHandlers={{
                    click: () => choose(a.name),
                  }}
                >
                  <LeafletTooltip sticky direction="top" opacity={0.95}>
                    {a.name} · {a.count}
                  </LeafletTooltip>
                </Polygon>
              );
            })}

            <MapPinLayer
              ticketPoints={exactTicketPoints}
              incidentPoints={incidentPoints}
              onSelectTarget={setSelectedTarget}
              zoomTarget={zoomTarget}
              onClearZoomTarget={() => setZoomTarget(null)}
            />

            {(layers['Area names'] || (mode === 'Taluka view' && layers.Hotspots)) && (
              <AreaLabels
                areas={areas}
                choose={choose}
                selected={selected}
                heat={layers.Hotspots && mode === 'Heatmap'}
                names={layers['Area names']}
                subtle={showSmoothHeat}
                themeColors={themeColors}
              />
            )}

            <MapScaleControl />
            <MapTools
              expanded={expanded}
              toggle={() => expand(!expanded)}
              baseStyle={baseStyle}
              onChangeBaseStyle={setBaseStyleOverride}
              fitPoints={fitPoints}
            />
          </MapContainer>

          <MapOverlayRail
            open={railOpen}
            onToggleOpen={() => setRailOpen((v) => !v)}
            categories={railCategories}
            onToggleCategory={handleToggleCategory}
            exactCount={reconciliation.mapped}
            approxCount={reconciliation.approx}
            heatEnabled={showSmoothHeat}
            hasActiveOverrides={hasActiveOverrides}
            onReset={reset}
          />

          {selectedTarget && (
            <MapPinDetailCard
              target={selectedTarget}
              onClose={() => setSelectedTarget(null)}
              onZoomToCluster={(lat, lng) => {
                setZoomTarget({ lat, lng, nonce: Date.now() });
                setSelectedTarget(null);
              }}
              onInspectIncident={(id) => {
                setSelectedTarget(null);
                inspect(id);
              }}
              onSelectTicket={(ticket) => {
                const match = exactTicketPoints.find((p) => p.ticket.ticket_id === ticket.ticket_id);
                setSelectedTarget({
                  kind: 'ticket',
                  ticket,
                  exactGps: match ? !match.approx : false,
                });
              }}
            />
          )}

          {showEmptyOverlay && (
            <div className="district-map-empty" role="status">
              <MapPin aria-hidden="true" />
              <span>
                <Tr text="No mapped grievances match the active filters" />
              </span>
              {hasActiveOverrides && (
                <button type="button" onClick={reset}>
                  <RotateCcw aria-hidden="true" />
                  <Tr text="Reset filters" />
                </button>
              )}
            </div>
          )}

          {showApproxOnlyNotice && (
            <div className="district-approx-pill" role="status">
              <span className="tabular-nums">
                0 <Tr text="exact GPS pins" /> · {reconciliation.approx}{' '}
                <Tr text="approx. taluka-level records shown by area" />
              </span>
            </div>
          )}

          <span className="district-caption">
            <Tr text="Nanded District GIS Hotspot Map" />
          </span>
        </div>

        {areaPanelOpen && (
          <aside id="district-area-panel" className="cc-panel district-list">
            <div className="cc-head">
              <h2>
                <MapPin />
                <Tr text="Area grievances" />
              </h2>
              <div className="flex items-center gap-1.5">
                <b>{list.length}</b>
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
            <div className="flex items-center gap-1.5">
              <select
                className="workspace-select flex-1 min-w-0 !h-7 !text-[11px] !px-2"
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
              <CompactSortSelect
                compact
                value={listSort}
                onChange={setListSort}
                ariaLabel="Sort area grievances"
              />
            </div>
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
        <a
          href="https://github.com/rahulwebgis/maharashtra-ndvi-explorer"
          target="_blank"
          rel="noreferrer"
        >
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
