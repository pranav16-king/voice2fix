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

const FitMapBounds: React.FC<{ points: LatLngTuple[]; expanded: boolean }> = ({
  points,
  expanded,
}) => {
  const map = useMap();
  useEffect(() => {
    const id = window.setTimeout(() => {
      map.invalidateSize();
      if (points.length === 1) {
        map.setView(points[0], 13);
      } else if (points.length > 1) {
        map.fitBounds(latLngBounds(points).pad(0.18), { maxZoom: 13 });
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
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setExpanded(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [expanded]);

  const markers = geo?.markers ?? [];
  const missingGpsCount = geo?.missing_gps_count ?? 0;
  const talukaCoverage = geo?.taluka_coverage ?? [];
  const areaCoverage = geo?.area_coverage ?? [];
  const groupedIncidents = geo?.grouped_incidents ?? [];
  const woSum = geo?.work_orders_summary;

  // Map each Nanded taluka boundary polygon to real DB counts (zero fake ticket GPS coordinates)
  const talukaPolygons = useMemo(() => {
    return boundaries.map((poly) => {
      const stats = talukaCoverage.find((tc) => talukaMatches(poly.name, tc.taluka));
      return {
        ...poly,
        stats,
        total: stats?.total ?? 0,
        open: stats?.open ?? 0,
        atRisk: stats?.at_risk ?? 0,
        overdue: stats?.overdue ?? 0,
        localities: stats?.localities ?? [],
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
      // Include active taluka centroids alongside GPS pins so locality-only areas stay in view.
      for (const tp of matched) {
        points.push([tp.center[0], tp.center[1]]);
      }
      return points;
    }

    if (matched.length > 0) {
      return matched.flatMap((tp) => [
        [tp.center[0], tp.center[1]] as LatLngTuple,
        ...tp.polygons.flatMap((poly) =>
          poly.flatMap((ring) => ring.map((pt) => [pt[0], pt[1]] as LatLngTuple)),
        ),
      ]);
    }
    return boundaries.flatMap((tp) =>
      tp.polygons.flatMap((poly) =>
        poly.flatMap((ring) => ring.map((pt) => [pt[0], pt[1]] as LatLngTuple)),
      ),
    );
  }, [markers, talukaPolygons, selectedTaluka]);

  const filterChips = useMemo(() => {
    const chips: Array<{ key: string; label: string; count: number }> = [
      { key: 'ALL', label: 'All locations', count: areaCoverage.reduce((s, a) => s + a.total, 0) },
    ];
    for (const tc of talukaCoverage) {
      chips.push({ key: tc.taluka, label: tc.taluka, count: tc.total });
    }
    return chips;
  }, [talukaCoverage, areaCoverage]);

  const filteredAreas = useMemo(() => {
    if (selectedTaluka === 'ALL') return areaCoverage;
    return areaCoverage.filter((a) => {
      if (isUnspecifiedTaluka(selectedTaluka)) {
        return isUnspecifiedTaluka(a.taluka);
      }
      return talukaMatches(a.taluka ?? '', selectedTaluka) || normArea(a.taluka) === normArea(selectedTaluka);
    });
  }, [areaCoverage, selectedTaluka]);

  const filteredIncidents = useMemo(() => {
    if (selectedTaluka === 'ALL') return groupedIncidents;
    return groupedIncidents.filter((inc) => {
      if (isUnspecifiedTaluka(selectedTaluka)) {
        return isUnspecifiedTaluka(inc.taluka);
      }
      const incTal = inc.taluka || '';
      const incLoc = inc.location_label || '';
      return (
        talukaMatches(incTal, selectedTaluka) ||
        incLoc.toLowerCase().includes(selectedTaluka.toLowerCase())
      );
    });
  }, [groupedIncidents, selectedTaluka]);

  const filteredWorkOrders = useMemo(() => {
    if (selectedTaluka === 'ALL') return workOrders;
    return workOrders.filter((wo) => {
      if (isUnspecifiedTaluka(selectedTaluka)) {
        return isUnspecifiedTaluka(wo.taluka);
      }
      const woTal = wo.taluka || '';
      return (
        talukaMatches(woTal, selectedTaluka) ||
        (wo.location || '').toLowerCase().includes(selectedTaluka.toLowerCase()) ||
        (wo.locality || '').toLowerCase().includes(selectedTaluka.toLowerCase())
      );
    });
  }, [workOrders, selectedTaluka]);

  if (isLoading && !geo) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <SkeletonCard lines={6} className="lg:col-span-8" />
        <SkeletonCard lines={6} className="lg:col-span-4" />
      </div>
    );
  }

  if (isError) {
    return (
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-block shrink-0 mt-0.5" strokeWidth={1.75} />
            <div>
              <div className="text-[14px] font-semibold text-ink">
                <Tr text="Unable to load geographic intelligence data" />
              </div>
              <p className="text-[13px] text-muted mt-0.5">{errorText}</p>
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <Tr text="Retry" />
          </Button>
        </div>
      </Card>
    );
  }

  const markerColor = (priorityBand: string) => {
    const p = priorityBand.toUpperCase();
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
      {/* Toolbar: Internal Tabs + Date Range */}
      <Card padding="sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 flex-wrap">
            {(
              [
                { id: 'map', label: 'Live Map', icon: MapPin },
                { id: 'work-orders', label: `Work Orders (${filteredWorkOrders.length})`, icon: ClipboardList },
                { id: 'coverage', label: `Area Coverage (${filteredAreas.length})`, icon: Layers },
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
                  className={`h-8 px-3 rounded-[8px] text-[12px] font-semibold border inline-flex items-center gap-1.5 transition-colors cursor-pointer ${
                    active
                      ? 'bg-accent text-on-accent border-accent'
                      : 'bg-raised text-muted border-line hover:text-ink'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <Tr text={item.label} />
                </button>
              );
            })}
          </div>

          <div className="inline-flex items-center p-0.5 rounded-[8px] bg-raised border border-line self-start sm:self-auto">
            {DAY_OPTIONS.map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => onChangeDays(opt)}
                aria-pressed={days === opt}
                className={`h-7 px-2.5 rounded-[6px] text-[12px] font-semibold cursor-pointer ${
                  days === opt ? 'bg-accent text-on-accent' : 'text-muted hover:text-ink'
                }`}
              >
                {opt}d
              </button>
            ))}
          </div>
        </div>
      </Card>

      {/* Location & Taluka Filter Chips */}
      {filterChips.length > 1 ? (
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
                    ? 'bg-accent text-on-accent border-accent'
                    : 'bg-surface text-ink border-line hover:bg-raised'
                }`}
              >
                <MapPin className="w-3.5 h-3.5 opacity-80" strokeWidth={1.75} />
                <span>{chip.label}</span>
                <span className="tabular-nums opacity-75">({chip.count})</span>
              </button>
            );
          })}
          {selectedTaluka !== 'ALL' ? (
            <button
              type="button"
              onClick={() => setSelectedTaluka('ALL')}
              className="h-8 px-2.5 rounded-[8px] text-[12px] font-medium text-muted hover:text-ink inline-flex items-center gap-1 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
              <Tr text="Clear filter" />
            </button>
          ) : null}
        </div>
      ) : null}

      {missingGpsCount > 0 ? (
        <div
          role="status"
          className="rounded-[12px] border border-ask/30 bg-ask-bg text-ink px-4 py-2.5 text-[12px] flex items-start gap-2.5"
        >
          <Info className="w-4 h-4 text-ask shrink-0 mt-0.5" strokeWidth={1.75} />
          <div>
            <strong className="font-semibold tabular-nums">{missingGpsCount}</strong>{' '}
            <Tr text="ticket(s) have no device GPS coordinates recorded (or are identity-protected). Talukas are shaded using recorded taluka/locality boundaries — no synthetic ticket pins are plotted." />
          </div>
        </div>
      ) : null}

      {/* Main Split: Selected Tab Surface + Field Operations Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 flex flex-col gap-6">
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
                    <MapPin className="w-4 h-4" strokeWidth={1.75} />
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
                    attribution='&copy; OpenStreetMap contributors'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />
                  <FitMapBounds points={activeTalukaPoints} expanded={expanded} />

                  {/* Real Nanded district taluka boundary choropleth */}
                  {talukaPolygons.map((tp) => {
                    const isSelected = selectedTaluka !== 'ALL' && talukaMatches(tp.name, selectedTaluka);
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
                          fillOpacity: tp.total > 0 ? (isSelected ? 0.48 : 0.34) : 0.08,
                        }}
                        eventHandlers={{
                          click: () => {
                            if (tp.stats) {
                              setSelectedTaluka(
                                selectedTaluka === tp.stats.taluka ? 'ALL' : tp.stats.taluka,
                              );
                            } else {
                              setSelectedTaluka(tp.name);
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

                  {/* Verified GPS pins only (never fabricated) */}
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

                {/* Full screen button */}
                {!expanded ? (
                  <button
                    type="button"
                    onClick={() => setExpanded(true)}
                    aria-label="Full screen map"
                    className="absolute top-3 right-3 z-[400] h-8 px-2.5 rounded-[8px] bg-surface/95 border border-line text-[12px] font-semibold text-ink inline-flex items-center gap-1.5 hover:bg-raised cursor-pointer"
                  >
                    <Maximize2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                    <Tr text="Full screen" />
                  </button>
                ) : null}

                {/* Non-blocking compact corner status badge */}
                <div className="pointer-events-none absolute bottom-3 left-3 z-[400] rounded-[8px] bg-surface/95 border border-line px-3 py-1.5 text-[11px] font-medium text-ink shadow-sm">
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
                  <span className="w-2.5 h-2.5 rounded-full border border-line" style={{ backgroundColor: colors.raised }} />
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
                className="px-4 py-2.5 border-b border-line bg-raised text-[12px] text-muted flex items-start gap-2"
              >
                <Info className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
                <span>
                  <Tr text="Showing all-time active work orders" /> ({filteredWorkOrders.length}).{' '}
                  <Tr text={`The ${days}d selector above filters the map, area coverage, and incident summary only.`} />
                </span>
              </div>
              {filteredWorkOrders.length === 0 ? (
                <div className="p-8 text-center text-[13px] text-muted">
                  <Tr text="No active work orders match the selected location." />
                </div>
              ) : (
                <div className="divide-y divide-line">
                  {filteredWorkOrders.map((wo) => {
                    const st = wo.status.toUpperCase();
                    const pendingAccept = st === 'OPEN' || st === 'PENDING' || st === 'ASSIGNED';
                    const resolved = st === 'RESOLVED' || st === 'COMPLETED';
                    const canProgress = st === 'ACCEPTED' || st === 'DISPUTED' || st === 'REOPENED';
                    return (
                      <div
                        key={wo.workorder_id}
                        className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-raised/60"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono-code text-[13px] font-semibold text-ink">
                              {wo.workorder_id}
                            </span>
                            <StatusChip label={wo.status} />
                            <StatusChip label={wo.priority_band} />
                          </div>
                          <p className="text-[13px] text-ink mt-1 line-clamp-1">{wo.summary_en}</p>
                          <div className="text-[12px] text-muted mt-0.5 inline-flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
                            {wo.location ||
                              [wo.locality, wo.taluka].filter(Boolean).join(', ') ||
                              'Location not provided'}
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
                <div className="p-6 text-center text-[13px] text-muted">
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
                      {filteredAreas.map((row, idx) => (
                        <tr
                          key={`${row.taluka ?? 'u'}-${row.locality ?? 'u'}-${row.location ?? idx}`}
                          onClick={() =>
                            setSelectedTaluka(row.taluka || 'Unspecified Taluka')
                          }
                          className="hover:bg-raised/60 cursor-pointer"
                        >
                          <td className="px-4 py-2.5 font-semibold text-ink whitespace-nowrap">
                            {row.taluka || <span className="text-muted font-normal"><Tr text="Unspecified" /></span>}
                          </td>
                          <td className="px-3 py-2.5 text-ink">
                            {row.locality || <span className="text-muted">—</span>}
                          </td>
                          <td className="px-3 py-2.5 text-muted">
                            {row.location || <Tr text="Location not provided" />}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums text-ink font-medium">{row.total}</td>
                          <td className="px-3 py-2.5 text-right tabular-nums text-muted">{row.open}</td>
                          <td className={`px-3 py-2.5 text-right tabular-nums ${row.at_risk > 0 ? 'text-ask font-semibold' : 'text-muted'}`}>
                            {row.at_risk}
                          </td>
                          <td className={`px-3 py-2.5 text-right tabular-nums ${row.overdue > 0 ? 'text-block font-semibold' : 'text-muted'}`}>
                            {row.overdue}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-muted">{row.with_gps}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          ) : null}
        </div>

        {/* Right Side Panel: Field Operations KPIs & Grouped Incidents */}
        <div className="lg:col-span-4 flex flex-col gap-6">
          <Card className="flex flex-col gap-3">
            <h2 className="text-[14px] font-semibold text-ink">
              <Tr text="Field Operations Summary" />
            </h2>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-[8px] bg-raised border border-line p-3">
                <div className="text-[22px] font-semibold tabular-nums text-ink leading-none">
                  {woSum?.total ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1"><Tr text="Total Work Orders" /></div>
              </div>
              <div className="rounded-[8px] bg-ask-bg/60 border border-ask/20 p-3">
                <div className="text-[22px] font-semibold tabular-nums text-ask leading-none">
                  {woSum?.pending_accept ?? 0}
                </div>
                <div className="text-[11px] text-ink mt-1"><Tr text="Pending Accept" /></div>
              </div>
              <div className="rounded-[8px] bg-raised border border-line p-3">
                <div className="text-[22px] font-semibold tabular-nums text-ink leading-none">
                  {woSum?.in_progress ?? 0}
                </div>
                <div className="text-[11px] text-muted mt-1"><Tr text="In Progress" /></div>
              </div>
              <div className="rounded-[8px] bg-allow-bg/60 border border-allow/20 p-3">
                <div className="text-[22px] font-semibold tabular-nums text-allow leading-none">
                  {woSum?.resolved ?? 0}
                </div>
                <div className="text-[11px] text-ink mt-1"><Tr text="Resolved" /></div>
              </div>
            </div>
            {(woSum?.disputed ?? 0) > 0 ? (
              <div className="rounded-[8px] bg-block-bg border border-block/20 px-3 py-2 text-[12px] text-block font-semibold flex items-center justify-between">
                <Tr text="Disputed / Reopened" />
                <span className="tabular-nums">{woSum?.disputed}</span>
              </div>
            ) : null}
          </Card>

          <Card className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-ink">
                <Tr text="Incident Clusters" />
              </h2>
              <StatusChip label={`${filteredIncidents.length}`} tone="neutral" />
            </div>

            {filteredIncidents.length === 0 ? (
              <p className="text-[13px] text-muted">
                <Tr text="No incident clusters match this location filter." />
              </p>
            ) : (
              <div className="flex flex-col gap-2.5 max-h-[380px] overflow-y-auto pr-1">
                {filteredIncidents.slice(0, 12).map((inc) => (
                  <div
                    key={inc.incident_id}
                    className="rounded-[8px] bg-raised border border-line p-3 flex flex-col gap-1.5"
                  >
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="font-mono-code text-[12px] font-semibold text-ink">
                        {inc.incident_id}
                      </span>
                      <StatusChip label={inc.priority_band} />
                    </div>
                    <div className="text-[12px] text-ink">
                      {inc.category}
                      {inc.subcategory ? ` · ${inc.subcategory}` : ''}
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-muted gap-2">
                      <span className="truncate">
                        {[inc.locality, inc.taluka].filter(Boolean).join(', ') ||
                          inc.location_label ||
                          'Unspecified location'}
                      </span>
                      <span className="tabular-nums shrink-0">
                        {inc.member_count} reports · {inc.unique_reporters} citizens
                      </span>
                    </div>
                    {inc.is_chronic ? (
                      <StatusChip label="Chronic cluster" tone="danger" className="self-start" />
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
