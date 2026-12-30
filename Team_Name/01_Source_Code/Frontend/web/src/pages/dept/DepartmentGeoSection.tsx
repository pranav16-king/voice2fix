import {
  CompactSortSelect,
  INCIDENT_SORT_OPTIONS,
  sortGrievanceItems,
  type GrievanceSortKey,
} from '../../components/ui/CompactSortSelect';
import React, { useEffect, useMemo, useState } from 'react';
import {
  CircleMarker,
  MapContainer,
  Polygon,
  Popup,
  TileLayer,
  Tooltip as LeafletTooltip,
  useMap,
} from 'react-leaflet';
import { latLngBounds, type LatLngExpression, type LatLngTuple } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  ClipboardList,
  Eye,
  Info,
  Layers,
  MapPin,
  Maximize2,
  Minimize2,
  Play,
  X,
} from 'lucide-react';
import type { DepartmentGeoResponse } from '../../api/departmentPortal';
import type { WorkOrder } from '../../api/types';
import { Tr } from '../../i18n/TranslatorProvider';
import { useThemeColors } from '../../theme/useThemeColors';
import { Button, Card, SkeletonCard, StatusChip } from '../../components/ui/Primitives';
import { boundaries } from '../cmd/overviewData';

type GeoTab = 'map' | 'work-orders' | 'coverage';

interface Props {
  geo?: DepartmentGeoResponse;
  isLoading: boolean;
  isError: boolean;
  errorText?: string;
  days: number;
  onChangeDays: (days: number) => void;
  onRetry: () => void;
  workOrders: WorkOrder[];
  onAcceptOrder: (wo: WorkOrder) => void;
  onProgressOrder: (wo: WorkOrder) => void;
  onResolveOrder: (wo: WorkOrder) => void;
  onInspectOrder: (wo: WorkOrder) => void;
  pendingWorkorderId?: string | null;
}

const DEFAULT_CENTER: LatLngTuple = [19.1663, 77.3112];
const DAY_OPTIONS = [7, 14, 30, 90] as const;

const PENDING_ACCEPT_STATUSES = new Set([
  'OPEN',
  'PENDING',
  'ASSIGNED',
  'CREATED',
  'RECEIVED',
  'IN_REVIEW',
]);
const RESOLVED_STATUSES = new Set([
  'RESOLVED',
  'RESOLVED_PENDING_CITIZEN',
  'COMPLETED',
  'CLOSED',
  'CLOSED_AUTO',
]);
const PROGRESSABLE_STATUSES = new Set(['ACCEPTED', 'DISPUTED', 'REOPENED']);

const TALUKA_ALIASES: Record<string, string> = {
  deglur: 'degloor',
  degloor: 'deglur',
  'naigaon khairgaon': 'naigaon',
  naigaon: 'naigaon khairgaon',
  'himayat nagar': 'himayatnagar',
  himayatnagar: 'himayat nagar',
};

function normArea(val: string | null | undefined): string {
  return (val ?? '').trim().toLowerCase();
}

function talukaMatches(polyName: string, rawTaluka: string): boolean {
  const p = normArea(polyName);
  const t = normArea(rawTaluka);
  if (!p || !t) return false;
  return p === t || TALUKA_ALIASES[p] === t || TALUKA_ALIASES[t] === p;
}

function isUnspecifiedTaluka(val: string | null | undefined): boolean {
  const n = normArea(val);
  return !n || n === 'unspecified taluka' || n === 'unspecified';
}

function isValidCoord(lat: unknown, lng: unknown): lat is number {
  return (
    typeof lat === 'number' &&
    typeof lng === 'number' &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    Math.abs(lat) <= 90 &&
    Math.abs(lng) <= 180 &&
    !(lat === 0 && lng === 0)
  );
}

function isValidLatLngPair(pt: unknown): pt is LatLngTuple {
  return Array.isArray(pt) && pt.length >= 2 && isValidCoord(pt[0], pt[1]);
}

const FitMapBounds: React.FC<{ points: LatLngTuple[]; expanded: boolean }> = ({
  points,
  expanded,
}) => {
  const map = useMap();
  useEffect(() => {
    const valid = points.filter(isValidLatLngPair);
    const id = window.setTimeout(() => {
      try {
        map.invalidateSize();
        if (valid.length === 1) {
          map.setView(valid[0], 13);
        } else if (valid.length > 1) {
          const bounds = latLngBounds(valid);
          if (bounds.isValid()) {
            map.fitBounds(bounds.pad(0.18), { maxZoom: 13 });
          }
        }
      } catch {
        // Map container may have unmounted or resized during transition
      }
    }, 80);
    return () => window.clearTimeout(id);
  }, [map, points, expanded]);
  return null;
};

export const DepartmentGeoSection: React.FC<Props> = ({
  geo,
  isLoading,
  isError,
  errorText,
  days,
  onChangeDays,
  onRetry,
  workOrders,
  onAcceptOrder,
  onProgressOrder,
  onResolveOrder,
  onInspectOrder,
  pendingWorkorderId,
}) => {
  const colors = useThemeColors();
  const [tab, setTab] = useState<GeoTab>('map');
  const [selectedTaluka, setSelectedTaluka] = useState<string>('ALL');
  const [woSort, setWoSort] = useState<GrievanceSortKey>('latest');
  const [incSort, setIncSort] = useState<GrievanceSortKey>('latest');
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setExpanded(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [expanded]);

  const rawMarkers = useMemo(
    () => (Array.isArray(geo?.markers) ? geo.markers : []),
    [geo?.markers],
  );
  // Strictly drop null, non-finite, out-of-range, or (0, 0) placeholder coordinates
  const markers = useMemo(
    () => rawMarkers.filter((m) => isValidCoord(m?.latitude, m?.longitude)),
    [rawMarkers],
  );
  const droppedInvalidGps = rawMarkers.length - markers.length;
  const missingGpsCount =
    (typeof geo?.missing_gps_count === 'number' && Number.isFinite(geo.missing_gps_count)
      ? geo.missing_gps_count
      : 0) + droppedInvalidGps;

  const talukaCoverage = useMemo(
    () => (Array.isArray(geo?.taluka_coverage) ? geo.taluka_coverage : []),
    [geo?.taluka_coverage],
  );
  const areaCoverage = useMemo(
    () => (Array.isArray(geo?.area_coverage) ? geo.area_coverage : []),
    [geo?.area_coverage],
  );
  const groupedIncidents = useMemo(
    () => (Array.isArray(geo?.grouped_incidents) ? geo.grouped_incidents : []),
    [geo?.grouped_incidents],
  );
  const safeWorkOrders = useMemo(
    () => (Array.isArray(workOrders) ? workOrders : []),
    [workOrders],
  );
  const woSum = geo?.work_orders_summary;

  // Map each Nanded taluka boundary polygon to real DB counts (zero fake ticket GPS coordinates)
  const talukaPolygons = useMemo(() => {
    return boundaries
      .filter((poly) => Array.isArray(poly.polygons) && poly.polygons.length > 0)
      .map((poly) => {
        const stats = talukaCoverage.find((tc) => talukaMatches(poly.name, tc?.taluka ?? ''));
        return {
          ...poly,
          stats,
          total: stats?.total ?? 0,
          open: stats?.open ?? 0,
          atRisk: stats?.at_risk ?? 0,
          overdue: stats?.overdue ?? 0,
          localities: Array.isArray(stats?.localities) ? stats.localities : [],
        };
      });
  }, [talukaCoverage]);

  const activeTalukaPoints = useMemo<LatLngTuple[]>(() => {
    const relevantMarkers =
      selectedTaluka === 'ALL'
        ? markers
        : isUnspecifiedTaluka(selectedTaluka)
          ? markers.filter((m) => isUnspecifiedTaluka(m.taluka))
          : markers.filter((m) => talukaMatches(m.taluka ?? '', selectedTaluka));

    const matched = talukaPolygons.filter((tp) =>
      selectedTaluka !== 'ALL' ? talukaMatches(tp.name, selectedTaluka) : tp.total > 0,
    );

    const points: LatLngTuple[] = relevantMarkers.map((m) => [m.latitude, m.longitude]);
    if (points.length > 0) {
      for (const tp of matched) {
        if (isValidLatLngPair(tp.center)) {
          points.push([tp.center[0], tp.center[1]]);
        }
      }
      return points;
    }

    if (matched.length > 0) {
      return matched.flatMap((tp) => {
        const polyPts = tp.polygons.flatMap((poly) =>
          poly.flatMap((ring) =>
            ring.filter(isValidLatLngPair).map((pt) => [pt[0], pt[1]] as LatLngTuple),
          ),
        );
        return isValidLatLngPair(tp.center)
          ? [[tp.center[0], tp.center[1]] as LatLngTuple, ...polyPts]
          : polyPts;
      });
    }
    return talukaPolygons.flatMap((tp) =>
      tp.polygons.flatMap((poly) =>
        poly.flatMap((ring) =>
          ring.filter(isValidLatLngPair).map((pt) => [pt[0], pt[1]] as LatLngTuple),
        ),
      ),
    );
  }, [markers, talukaPolygons, selectedTaluka]);

  const filterChips = useMemo(() => {
    const chips: Array<{ key: string; label: string; count: number }> = [
      {
        key: 'ALL',
        label: 'All locations',
        count: areaCoverage.reduce((s, a) => s + (a?.total ?? 0), 0),
      },
    ];
    for (const tc of talukaCoverage) {
      if (!tc?.taluka) continue;
      chips.push({ key: tc.taluka, label: tc.taluka, count: tc.total ?? 0 });
    }
    return chips;
  }, [talukaCoverage, areaCoverage]);

  const filteredAreas = useMemo(() => {
    if (selectedTaluka === 'ALL') return areaCoverage;
    return areaCoverage.filter((a) => {
      if (isUnspecifiedTaluka(selectedTaluka)) {
        return isUnspecifiedTaluka(a?.taluka);
      }
      return (
        talukaMatches(a?.taluka ?? '', selectedTaluka) ||
        normArea(a?.taluka) === normArea(selectedTaluka)
      );
    });
  }, [areaCoverage, selectedTaluka]);

  const filteredIncidents = useMemo(() => {
    const base =
      selectedTaluka === 'ALL'
        ? groupedIncidents
        : groupedIncidents.filter((inc) => {
            if (isUnspecifiedTaluka(selectedTaluka)) {
              return isUnspecifiedTaluka(inc?.taluka);
            }
            const incTal = (inc?.taluka ?? '').trim();
            if (incTal) {
              return talukaMatches(incTal, selectedTaluka);
            }
            return (inc?.location_label ?? '').toLowerCase().includes(selectedTaluka.toLowerCase());
          });
    const bandRank = (b?: string | null) => {
      const u = (b || '').toUpperCase();
      if (u === 'CRITICAL') return 4;
      if (u === 'HIGH') return 3;
      if (u === 'MEDIUM') return 2;
      if (u === 'LOW') return 1;
      return 0;
    };
    return sortGrievanceItems(base, incSort, {
      date: (inc) => inc.last_reported_at,
      priority: (inc) => bandRank(inc.priority_band),
      reports: (inc) => inc.member_count ?? 1,
    });
  }, [groupedIncidents, selectedTaluka, incSort]);

  const filteredWorkOrders = useMemo(() => {
    const base =
      selectedTaluka === 'ALL'
        ? safeWorkOrders
        : safeWorkOrders.filter((wo) => {
            if (isUnspecifiedTaluka(selectedTaluka)) {
              return isUnspecifiedTaluka(wo?.taluka);
            }
            const woTal = (wo?.taluka ?? '').trim();
            if (woTal) {
              return talukaMatches(woTal, selectedTaluka);
            }
            const selLow = selectedTaluka.toLowerCase();
            return (
              (wo?.location ?? '').toLowerCase().includes(selLow) ||
              (wo?.locality ?? '').toLowerCase().includes(selLow)
            );
          });
    return sortGrievanceItems(base, woSort, {
      date: (wo) => wo.ticket_created_at || wo.created_at,
      priority: (wo) => wo.priority_score,
      sla: (wo) => wo.sla_deadline,
    });
  }, [safeWorkOrders, selectedTaluka, woSort]);

  if (isLoading && !geo) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <SkeletonCard lines={6} className="lg:col-span-8" />
        <SkeletonCard lines={6} className="lg:col-span-4" />
      </div>
    );
  }

  if (isError) {
    return (
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-block shrink-0 mt-0.5" strokeWidth={1.75} />
            <div>
              <div className="text-[14px] font-semibold text-ink">
                <Tr text="Unable to load geographic intelligence data" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">
                {errorText || 'Please verify your connection and retry.'}
              </p>
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <Tr text="Retry" />
          </Button>
        </div>
      </Card>
    );
  }

  const markerColor = (priorityBand?: string | null) => {
    const p = (priorityBand ?? '').toUpperCase();
    if (p === 'CRITICAL') return colors.block;
    if (p === 'HIGH') return colors.ask;
    if (p === 'MEDIUM') return colors.accent;
    return colors.allow;
  };

  const polygonFillColor = (total: number, overdue: number, atRisk: number) => {
    if (total === 0) return colors.raised;
    if (overdue > 0) return colors.block;
    if (atRisk > 0 || total >= 3) return colors.ask;
    return colors.accent;
  };

  const mappedTalukaCount = talukaPolygons.filter((tp) => tp.total > 0).length;

  return (
    <div className="flex flex-col gap-5">
      {/* Clean Underline Tab Bar & Date Range */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 border-b border-line pb-2">
        <div className="flex items-center gap-5 flex-wrap">
          {(
            [
              { id: 'map', label: 'Live Map', icon: MapPin },
              {
                id: 'work-orders',
                label: `Work Orders (${filteredWorkOrders.length})`,
                icon: ClipboardList,
              },
              {
                id: 'coverage',
                label: `Area Coverage (${filteredAreas.length})`,
                icon: Layers,
              },
            ] as Array<{
              id: GeoTab;
              label: string;
              icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
            }>
          ).map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                aria-pressed={active}
                className={`pb-2 -mb-[9px] text-[13px] font-semibold border-b-2 inline-flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'border-accent text-ink'
                    : 'border-transparent text-muted hover:text-ink'
                }`}
              >
                <Icon className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <Tr text={item.label} />
              </button>
            );
          })}
        </div>

        <div className="inline-flex items-center gap-4 self-start sm:self-auto" role="group" aria-label="Date range">
          {DAY_OPTIONS.map((opt) => {
            const active = days === opt;
            return (
              <button
                key={opt}
                type="button"
                onClick={() => onChangeDays(opt)}
                aria-pressed={active}
                className={`pb-2 -mb-[9px] text-[12px] font-semibold border-b-2 transition-colors cursor-pointer whitespace-nowrap ${
                  active
                    ? 'border-accent text-ink'
                    : 'border-transparent text-muted hover:text-ink'
                }`}
              >
                {opt}d
              </button>
            );
          })}
        </div>
      </div>

      {/* Location & Taluka Filter Strip */}
      {filterChips.length > 1 || selectedTaluka !== 'ALL' ? (
        <div className="flex items-center gap-2 flex-wrap">
          {filterChips.map((chip) => {
            const active = selectedTaluka === chip.key;
            return (
              <button
                key={chip.key}
                type="button"
                onClick={() => setSelectedTaluka(chip.key)}
                aria-pressed={active}
                className={`h-8 px-3 rounded-[8px] text-[12px] font-semibold border inline-flex items-center gap-1.5 transition-colors cursor-pointer ${
                  active
                    ? 'bg-accent text-on-accent border-transparent'
                    : 'bg-surface text-ink border-line hover:bg-raised'
                }`}
              >
                <MapPin className="w-3.5 h-3.5 opacity-80" strokeWidth={1.75} aria-hidden="true" />
                <span>{chip.label}</span>
                <span className="tabular-nums opacity-75">({chip.count})</span>
              </button>
            );
          })}
          {selectedTaluka !== 'ALL' ? (
            <button
              type="button"
              onClick={() => setSelectedTaluka('ALL')}
              className="h-8 px-2.5 rounded-[8px] text-[12px] font-medium text-muted hover:text-ink border border-line bg-surface inline-flex items-center gap-1 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
              <Tr text="Clear filter" />
              {!filterChips.some((c) => c.key === selectedTaluka) ? `: ${selectedTaluka}` : null}
            </button>
          ) : null}
        </div>
      ) : null}

      {missingGpsCount > 0 ? (
        <div
          role="status"
          className="rounded-[12px] border border-line bg-ask-bg text-ink px-4 py-2.5 text-[12px] flex items-start gap-2.5"
        >
          <Info className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <div>
            <strong className="font-semibold tabular-nums">{missingGpsCount}</strong>{' '}
            <Tr text="ticket(s) have no verified device GPS coordinates recorded (or are identity-protected). Talukas are shaded using recorded taluka/locality boundaries — no synthetic ticket pins are plotted." />
          </div>
        </div>
      ) : null}

      {/* Main Split: Selected Tab Surface + Field Operations Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-8 flex flex-col gap-6 min-w-0">
          {tab === 'map' ? (
            <Card
              padding="none"
              className={
                expanded
                  ? 'fixed inset-0 z-[1000] rounded-none border-0 bg-bg p-4 flex flex-col gap-3'
                  : 'overflow-hidden'
              }
            >
              {expanded ? (
                <div className="flex items-center justify-between gap-2 px-1">
                  <div className="flex items-center gap-2 text-[14px] font-semibold text-ink">
                    <MapPin className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
                    <Tr text="Geo Intelligence & Operations — Full Screen Map" />
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => setExpanded(false)}
                    icon={<Minimize2 className="w-3.5 h-3.5" strokeWidth={1.75} />}
                  >
                    <Tr text="Minimize" />
                  </Button>
                </div>
              ) : null}
              <div
                className={
                  expanded
                    ? 'relative flex-1 min-h-0 rounded-[12px] overflow-hidden border border-line'
                    : 'relative h-[430px] w-full'
                }
              >
                <MapContainer
                  center={DEFAULT_CENTER}
                  zoom={9}
                  className="h-full w-full z-0"
                  scrollWheelZoom={expanded}
                >
                  <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />
                  <FitMapBounds points={activeTalukaPoints} expanded={expanded} />

                  {/* Real Nanded district taluka boundary choropleth */}
                  {talukaPolygons.map((tp) => {
                    const isSelected =
                      selectedTaluka !== 'ALL' && talukaMatches(tp.name, selectedTaluka);
                    const fill = polygonFillColor(tp.total, tp.overdue, tp.atRisk);
                    return (
                      <Polygon
                        key={tp.name}
                        positions={tp.polygons as LatLngExpression[][][]}
                        pathOptions={{
                          color: isSelected
                            ? colors.text
                            : tp.total > 0
                              ? fill
                              : colors.border,
                          weight: isSelected ? 2.5 : tp.total > 0 ? 1.8 : 0.9,
                          fillColor: fill,
                          fillOpacity: tp.total > 0 ? (isSelected ? 0.45 : 0.32) : 0.08,
                        }}
                        eventHandlers={{
                          click: () => {
                            if (tp.stats) {
                              setSelectedTaluka(
                                selectedTaluka === tp.stats.taluka ? 'ALL' : tp.stats.taluka,
                              );
                            } else {
                              setSelectedTaluka(selectedTaluka === tp.name ? 'ALL' : tp.name);
                            }
                          },
                        }}
                      >
                        <LeafletTooltip sticky>
                          <div className="text-[12px] leading-snug">
                            <div className="font-semibold">{tp.name} Taluka</div>
                            <div>
                              {tp.total} grievance(s) · {tp.open} open · {tp.overdue} overdue
                            </div>
                            {tp.localities.length > 0 ? (
                              <div className="opacity-80 mt-0.5">
                                Localities: {tp.localities.slice(0, 4).join(', ')}
                              </div>
                            ) : null}
                          </div>
                        </LeafletTooltip>
                        <Popup>
                          <div className="text-[12px] leading-snug max-w-[240px]">
                            <div className="font-semibold">{tp.name} Taluka</div>
                            <div className="mt-1 tabular-nums">
                              Total: <strong>{tp.total}</strong> · Open: <strong>{tp.open}</strong> · At Risk:{' '}
                              <strong>{tp.atRisk}</strong> · Overdue: <strong>{tp.overdue}</strong>
                            </div>
                            {tp.localities.length > 0 ? (
                              <div className="mt-1.5">
                                <span className="font-semibold">Recorded localities:</span>{' '}
                                {tp.localities.join(', ')}
                              </div>
                            ) : (
                              <div className="mt-1 opacity-75">No recorded tickets in this period.</div>
                            )}
                          </div>
                        </Popup>
                      </Polygon>
                    );
                  })}

                  {/* Verified GPS pins only (never fabricated or 0,0) */}
                  {markers.map((m) => (
                    <CircleMarker
                      key={m.ticket_id}
                      center={[m.latitude, m.longitude]}
                      radius={8}
                      pathOptions={{
                        color: colors.surface,
                        weight: 2,
                        fillColor: markerColor(m.priority_band),
                        fillOpacity: 0.95,
                      }}
                    >
                      <Popup>
                        <div className="text-[12px] leading-snug max-w-[220px]">
                          <div className="font-semibold">{m.ticket_id}</div>
                          <div className="opacity-75 mt-0.5">
                            {m.category}
                            {m.subcategory ? ` · ${m.subcategory}` : ''}
                          </div>
                          <div className="mt-1">{m.summary_en}</div>
                          <div className="mt-1 opacity-75">{m.location}</div>
                        </div>
                      </Popup>
                    </CircleMarker>
                  ))}
                </MapContainer>

                {!expanded ? (
                  <button
                    type="button"
                    onClick={() => setExpanded(true)}
                    aria-label="Full screen map"
                    className="absolute top-3 right-3 z-[400] h-8 px-2.5 rounded-[8px] bg-surface border border-line text-[12px] font-semibold text-ink inline-flex items-center gap-1.5 hover:bg-raised cursor-pointer"
                  >
                    <Maximize2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                    <Tr text="Full screen" />
                  </button>
                ) : null}

                <div className="pointer-events-none absolute bottom-3 left-3 z-[400] rounded-[8px] bg-surface border border-line px-3 py-1.5 text-[11px] font-medium text-ink">
                  <span className="tabular-nums font-semibold">{mappedTalukaCount}</span>{' '}
                  <Tr text="taluka(s) mapped by locality" /> ·{' '}
                  <span className="tabular-nums font-semibold">{markers.length}</span>{' '}
                  <Tr text="verified GPS pins" />
                </div>
              </div>

              <div className="px-4 py-2.5 border-t border-line bg-surface flex flex-wrap items-center gap-4 text-[12px] text-muted">
                <span className="font-semibold text-ink"><Tr text="Taluka shading" />:</span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors.block }} />
                  <Tr text="Has overdue" />
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors.ask }} />
                  <Tr text="At risk / 3+" />
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors.accent }} />
                  <Tr text="Active (1–2)" />
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="w-2.5 h-2.5 rounded-full border border-line"
                    style={{ backgroundColor: colors.raised }}
                  />
                  <Tr text="No tickets" />
                </span>
                <span className="ml-auto tabular-nums">
                  {markers.length} <Tr text="verified GPS pins" />
                </span>
              </div>
            </Card>
          ) : null}

          {tab === 'work-orders' ? (
            <Card padding="none" className="overflow-hidden">
              <div
                role="status"
                className="px-4 py-2.5 border-b border-line bg-raised text-[12px] text-muted flex flex-wrap items-center justify-between gap-2"
              >
                <span className="flex items-start gap-2 min-w-0">
                  <Info className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>
                    <Tr text="Showing all-time active work orders" /> ({filteredWorkOrders.length}).{' '}
                    <Tr
                      text={`The ${days}d selector above filters the map, area coverage, and incident summary only.`}
                    />
                  </span>
                </span>
                <CompactSortSelect
                  compact
                  value={woSort}
                  onChange={setWoSort}
                  ariaLabel="Sort geo work orders"
                />
              </div>
              {filteredWorkOrders.length === 0 ? (
                <div className="p-8 text-center text-[13px] text-muted">
                  <Tr text="No active work orders match the selected location." />
                </div>
              ) : (
                <div className="divide-y divide-line">
                  {filteredWorkOrders.map((wo) => {
                    const st = (wo.status ?? '').toUpperCase();
                    const tst = (wo.ticket_status ?? '').toUpperCase();
                    const resolved = RESOLVED_STATUSES.has(st) || RESOLVED_STATUSES.has(tst);
                    const pendingAccept = !resolved && PENDING_ACCEPT_STATUSES.has(st);
                    const canProgress = !resolved && PROGRESSABLE_STATUSES.has(st);
                    return (
                      <div
                        key={wo.workorder_id}
                        className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-raised"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono-code text-[13px] font-semibold text-ink">
                              {wo.workorder_id}
                            </span>
                            <StatusChip label={wo.status || 'UNKNOWN'} />
                            <StatusChip label={wo.priority_band || 'LOW'} />
                          </div>
                          <p className="text-[13px] text-ink mt-1 line-clamp-1">
                            {wo.summary_en || 'No summary provided'}
                          </p>
                          <div className="text-[12px] text-muted mt-0.5 inline-flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                            <span>
                              {wo.location ||
                                [wo.locality, wo.taluka].filter(Boolean).join(', ') ||
                                'Location not provided'}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 flex-wrap shrink-0">
                          {pendingAccept ? (
                            <Button
                              size="sm"
                              variant="primary"
                              loading={pendingWorkorderId === wo.workorder_id}
                              onClick={() => onAcceptOrder(wo)}
                              icon={<CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />}
                            >
                              <Tr text="Accept" />
                            </Button>
                          ) : null}
                          {canProgress ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              loading={pendingWorkorderId === wo.workorder_id}
                              onClick={() => onProgressOrder(wo)}
                              icon={<Play className="w-3.5 h-3.5" strokeWidth={1.75} />}
                            >
                              <Tr text="In Progress" />
                            </Button>
                          ) : null}
                          {!resolved ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => onResolveOrder(wo)}
                              icon={<Camera className="w-3.5 h-3.5" strokeWidth={1.75} />}
                            >
                              <Tr text="Resolve" />
                            </Button>
                          ) : null}
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => onInspectOrder(wo)}
                            icon={<Eye className="w-3.5 h-3.5" strokeWidth={1.75} />}
                          >
                            <Tr text="Inspect" />
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>
          ) : null}

          {/* Location & Locality-wise Area Coverage Table */}
          {tab === 'map' || tab === 'coverage' ? (
            <Card padding="none" className="overflow-hidden">
              <div className="px-4 py-3 border-b border-line flex items-center justify-between gap-2 flex-wrap">
                <h2 className="text-[14px] font-semibold text-ink">
                  <Tr text="Location & Locality Coverage" />
                </h2>
                <span className="text-[12px] text-muted tabular-nums">
                  {filteredAreas.length} <Tr text="location group(s)" />
                </span>
              </div>
              {filteredAreas.length === 0 ? (
                <div className="p-8 text-center text-[13px] text-muted">
                  <Tr text="No grievances recorded for the selected location filter." />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-[13px]">
                    <thead className="bg-raised border-b border-line text-[12px] font-semibold text-muted">
                      <tr className="h-9">
                        <th className="px-4"><Tr text="Taluka" /></th>
                        <th className="px-3"><Tr text="Locality" /></th>
                        <th className="px-3"><Tr text="Recorded Location" /></th>
                        <th className="px-3 text-right"><Tr text="Total" /></th>
                        <th className="px-3 text-right"><Tr text="Open" /></th>
                        <th className="px-3 text-right"><Tr text="At Risk" /></th>
                        <th className="px-3 text-right"><Tr text="Overdue" /></th>
                        <th className="px-4 text-right"><Tr text="With GPS" /></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {filteredAreas.map((row, idx) => {
                        const targetTaluka = row.taluka || 'Unspecified Taluka';
                        return (
                          <tr
                            key={`${row.taluka ?? 'u'}-${row.locality ?? 'u'}-${row.location ?? idx}-${idx}`}
                            tabIndex={0}
                            onClick={() => setSelectedTaluka(targetTaluka)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault();
                                setSelectedTaluka(targetTaluka);
                              }
                            }}
                            className="hover:bg-raised cursor-pointer"
                          >
                            <td className="px-4 py-2.5 font-semibold text-ink whitespace-nowrap">
                              {row.taluka || (
                                <span className="text-muted font-normal">
                                  <Tr text="Unspecified" />
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-ink">
                              {row.locality || <span className="text-muted">—</span>}
                            </td>
                            <td className="px-3 py-2.5 text-muted">
                              {row.location || <Tr text="Location not provided" />}
                            </td>
                            <td className="px-3 py-2.5 text-right tabular-nums text-ink font-medium">
                              {row.total ?? 0}
                            </td>
                            <td className="px-3 py-2.5 text-right tabular-nums text-muted">
                              {row.open ?? 0}
                            </td>
                            <td
                              className={`px-3 py-2.5 text-right tabular-nums ${
                                (row.at_risk ?? 0) > 0 ? 'text-ask font-semibold' : 'text-muted'
                              }`}
                            >
                              {row.at_risk ?? 0}
                            </td>
                            <td
                              className={`px-3 py-2.5 text-right tabular-nums ${
                                (row.overdue ?? 0) > 0 ? 'text-block font-semibold' : 'text-muted'
                              }`}
                            >
                              {row.overdue ?? 0}
                            </td>
                            <td className="px-4 py-2.5 text-right tabular-nums text-muted">
                              {row.with_gps ?? 0}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          ) : null}
        </div>

        {/* Right Side Panel: Flat Hairline Field Ops KPIs & Incident Clusters */}
        <div className="lg:col-span-4 flex flex-col gap-6 min-w-0">
          <Card padding="none" className="overflow-hidden">
            <div className="px-4 py-3 border-b border-line flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Field Operations Summary" />
              </h2>
              <span className="text-[11px] text-muted"><Tr text="All-time" /></span>
            </div>
            <div className="bg-line grid grid-cols-2 gap-px">
              <div className="bg-surface p-3.5">
                <div className="text-[24px] font-semibold tabular-nums text-ink leading-none">
                  {woSum?.total ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1.5"><Tr text="Total Work Orders" /></div>
              </div>
              <div className="bg-surface p-3.5">
                <div className="text-[24px] font-semibold tabular-nums text-ask leading-none">
                  {woSum?.pending_accept ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1.5"><Tr text="Pending Accept" /></div>
              </div>
              <div className="bg-surface p-3.5">
                <div className="text-[24px] font-semibold tabular-nums text-ink leading-none">
                  {woSum?.in_progress ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1.5"><Tr text="In Progress" /></div>
              </div>
              <div className="bg-surface p-3.5">
                <div className="text-[24px] font-semibold tabular-nums text-allow leading-none">
                  {woSum?.resolved ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1.5"><Tr text="Resolved" /></div>
              </div>
            </div>
            {(woSum?.disputed ?? 0) > 0 ? (
              <div className="border-t border-line bg-block-bg px-4 py-2.5 text-[12px] text-block font-semibold flex items-center justify-between">
                <Tr text="Disputed / Reopened" />
                <span className="tabular-nums">{woSum?.disputed}</span>
              </div>
            ) : null}
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="px-4 py-3 border-b border-line flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h2 className="text-[14px] font-semibold text-ink">
                  <Tr text="Incident Clusters" />
                </h2>
                <p className="text-[11px] text-muted"><Tr text="All-time department clusters" /></p>
              </div>
              <div className="flex items-center gap-1.5">
                <CompactSortSelect
                  compact
                  value={incSort}
                  onChange={setIncSort}
                  options={INCIDENT_SORT_OPTIONS}
                  ariaLabel="Sort incident clusters"
                />
                <StatusChip label={`${filteredIncidents.length}`} tone="neutral" />
              </div>
            </div>

            {filteredIncidents.length === 0 ? (
              <p className="p-4 text-[13px] text-muted">
                <Tr text="No incident clusters match this location filter." />
              </p>
            ) : (
              <div className="divide-y divide-line max-h-[420px] overflow-y-auto">
                {filteredIncidents.slice(0, 12).map((inc) => (
                  <div
                    key={inc.incident_id}
                    className="px-4 py-3 flex flex-col gap-1.5 hover:bg-raised"
                  >
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="font-mono-code text-[12px] font-semibold text-ink">
                        {inc.incident_id}
                      </span>
                      <StatusChip label={inc.priority_band || 'LOW'} />
                    </div>
                    <div className="text-[12px] text-ink">
                      {inc.category || 'General'}
                      {inc.subcategory ? ` · ${inc.subcategory}` : ''}
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-muted gap-2">
                      <span className="truncate">
                        {[inc.locality, inc.taluka].filter(Boolean).join(', ') ||
                          inc.location_label ||
                          'Unspecified location'}
                      </span>
                      <span className="tabular-nums shrink-0">
                        {inc.member_count ?? 1} reports · {inc.unique_reporters ?? 1} citizens
                      </span>
                    </div>
                    {inc.is_chronic ? (
                      <StatusChip label="Chronic cluster" tone="danger" className="self-start mt-0.5" />
                    ) : null}
                  </div>
                ))}
                {filteredIncidents.length > 12 ? (
                  <div className="px-4 py-2 text-[11px] text-muted text-center">
                    <Tr text={`Showing 12 of ${filteredIncidents.length} clusters`} />
                  </div>
                ) : null}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
