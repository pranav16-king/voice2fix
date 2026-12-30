import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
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
  Check,
  GitFork,
  Layers,
  MapPin,
  Maximize2,
  Minimize2,
  RefreshCw,
  SearchCheck,
  Unlink,
  Users,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import { apiClient, getApiErrorMessage } from '../../../api/client';
import { fetchIncidentDetail, fetchIncidents, splitIncidentMember } from '../../../api/commandCentre';
import { Button, StatusChip } from '../../../components/ui/Primitives';
import { Tr } from '../../../i18n/TranslatorProvider';
import { useThemeColors } from '../../../theme/useThemeColors';
import { formatPercent } from '../../../utils/formatters';
import { resolveNandedCoords } from '../../../utils/nandedGeo';
import { boundaries } from '../overviewData';
import { mayInspect, restricted, urlFor, when, humanize, type CaseRecord } from './model';
import { Facts, Metrics, Notice, Panel } from './shared';
import { useAuthStore } from '../../../store/auth';

interface DedupSuggestionRow {
  suggestion_id: string;
  ticket_id: string;
  candidate_ticket_id: string;
  candidate_incident_id: string;
  dup_score: number;
  factors?: Record<string, unknown>;
  llm_check?: { reason?: string; verdict?: string; same_issue?: boolean } | null;
  status: string;
  citizen_feedback?: 'SAME_INCIDENT' | 'SEPARATE_ISSUE' | 'UNSURE' | null;
  created_at?: string | null;
}

const DEFAULT_CENTER: LatLngTuple = [19.1663, 77.3112];
const TALUKA_ALIASES: Record<string, string> = {
  deglur: 'degloor',
  degloor: 'deglur',
  'naigaon khairgaon': 'naigaon',
  naigaon: 'naigaon khairgaon',
  'himayat nagar': 'himayatnagar',
  himayatnagar: 'himayat nagar',
};

function norm(val?: string | null): string {
  return (val ?? '').trim().toLowerCase();
}

function matchTaluka(name: string, locationText: string, talukaField?: string | null): boolean {
  const target = norm(name);
  if (!target) return false;
  const tal = norm(talukaField);
  if (tal && (tal === target || TALUKA_ALIASES[tal] === target || TALUKA_ALIASES[target] === tal)) {
    return true;
  }
  const parts = locationText.split(',').map((p) => norm(p));
  return parts.some((p) => p === target || TALUKA_ALIASES[p] === target || TALUKA_ALIASES[target] === p);
}

const MapController: React.FC<{ points: LatLngTuple[]; expanded: boolean }> = ({
  points,
  expanded,
}) => {
  const map = useMap();
  useEffect(() => {
    const id = window.setTimeout(() => {
      map.invalidateSize();
      if (points.length === 1) {
        map.setView(points[0], 14);
      } else if (points.length > 1) {
        map.fitBounds(latLngBounds(points).pad(0.2), { maxZoom: 13 });
      }
    }, 80);
    return () => window.clearTimeout(id);
  }, [map, points, expanded]);
  return null;
};

export default function Mapping({
  c,
  scope,
  onSaved,
}: {
  c: CaseRecord;
  scope: readonly unknown[];
  onSaved: () => void;
}) {
  const { user } = useAuthStore();
  const colors = useThemeColors();
  const cache = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [selectedTaluka, setSelectedTaluka] = useState('');

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setExpanded(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [expanded]);

  const isRestricted = restricted(c);
  const canSeeDetails = !isRestricted || mayInspect(user?.role);

  const incidentQuery = useQuery({
    queryKey: [...scope, 'incident', c.incident_id],
    enabled: Boolean(c.incident_id),
    queryFn: () => fetchIncidentDetail(c.incident_id!),
    retry: false,
  });

  const allIncidentsQuery = useQuery({
    queryKey: ['cmd', 'incidents', 'mapping-summary'],
    queryFn: () => fetchIncidents(),
    staleTime: 30_000,
    retry: false,
  });

  const suggestionsQuery = useQuery({
    queryKey: ['cmd', 'dedup-suggestions', 'PENDING'],
    queryFn: async () => {
      const { data } = await apiClient.get<{ suggestions?: DedupSuggestionRow[] }>(
        '/dedup/suggestions',
        { params: { status: 'PENDING' } },
      );
      return Array.isArray(data?.suggestions) ? data.suggestions : [];
    },
    retry: false,
  });

  const evaluateMutation = useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post(`/dedup/evaluate/${encodeURIComponent(c.ticket_id)}`);
      return data;
    },
    onSuccess: () => {
      toast.success(`Duplicate check completed for ${c.ticket_id}`);
      void incidentQuery.refetch();
      void allIncidentsQuery.refetch();
      void suggestionsQuery.refetch();
      void cache.invalidateQueries({ queryKey: scope });
      onSaved();
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to run duplicate check')),
  });

  const splitMutation = useMutation({
    mutationFn: (memberTicketId: string) =>
      splitIncidentMember(c.incident_id!, {
        ticket_id: memberTicketId,
        reason: `Unlinked from ${c.incident_id} via Case Details Mapping tab`,
      }),
    onSuccess: (res) => {
      toast.success(res.message);
      void incidentQuery.refetch();
      void allIncidentsQuery.refetch();
      onSaved();
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to unlink duplicate ticket')),
  });

  const confirmMutation = useMutation({
    mutationFn: async ({ suggestionId, reason }: { suggestionId: string; reason: string }) => {
      const { data } = await apiClient.post(
        `/dedup/suggestions/${encodeURIComponent(suggestionId)}/confirm`,
        { reason },
      );
      return data;
    },
    onSuccess: () => {
      toast.success('Duplicate link confirmed');
      void incidentQuery.refetch();
      void allIncidentsQuery.refetch();
      void suggestionsQuery.refetch();
      onSaved();
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to confirm duplicate link')),
  });

  const rejectMutation = useMutation({
    mutationFn: async (suggestionId: string) => {
      const { data } = await apiClient.post(
        `/dedup/suggestions/${encodeURIComponent(suggestionId)}/reject`,
        { reason: `Rejected duplicate suggestion via ${c.ticket_id} Mapping tab` },
      );
      return data;
    },
    onSuccess: () => {
      toast.success('Duplicate suggestion rejected');
      void suggestionsQuery.refetch();
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Unable to reject duplicate suggestion')),
  });

  const incident = incidentQuery.data;
  const members = incident?.members ?? [];
  const linkedOtherCount = members.filter((m) => m.ticket_id !== c.ticket_id).length;

  const caseSuggestions = useMemo(
    () =>
      (suggestionsQuery.data ?? []).filter(
        (s) => s.ticket_id === c.ticket_id || s.candidate_ticket_id === c.ticket_id,
      ),
    [suggestionsQuery.data, c.ticket_id],
  );

  const hasDuplication = members.length > 1 || caseSuggestions.length > 0;

  const rawLat = c.latitude ?? null;
  const rawLng = c.longitude ?? null;
  const verifiedPin = canSeeDetails ? resolveNandedCoords(rawLat, rawLng, c.location ?? '') : null;

  const matchedTaluka = useMemo(() => {
    if (!canSeeDetails) return null;
    return (
      boundaries.find((b) =>
        matchTaluka(b.name, c.location ?? '', c.taluka ?? c.broad_location_taluka),
      ) ?? null
    );
  }, [canSeeDetails, c]);

  // Aggregate real duplicate & report counts per Nanded taluka across authorized incidents
  const districtStats = useMemo(() => {
    const incidents = allIncidentsQuery.data ?? [];
    return boundaries.map((b) => {
      let clusters = 0;
      let reports = 0;
      let dupClusters = 0;
      let dupReports = 0;
      const areas = new Set<string>();
      for (const inc of incidents) {
        if (inc.restricted && !mayInspect(user?.role)) continue;
        if (!matchTaluka(b.name, inc.location_label ?? '', undefined)) continue;
        clusters += 1;
        const count = Number(inc.member_count || 1);
        reports += count;
        if (count > 1) {
          dupClusters += 1;
          dupReports += count;
        }
        if (inc.location_label) areas.add(inc.location_label);
      }
      const isCaseTaluka = Boolean(matchedTaluka && b.name === matchedTaluka.name);
      return {
        ...b,
        clusters,
        reports,
        dupClusters,
        dupReports,
        areas: Array.from(areas),
        isCaseTaluka,
      };
    });
  }, [allIncidentsQuery.data, user?.role, matchedTaluka]);

  const focusedTaluka = selectedTaluka || matchedTaluka?.name || '';
  const focusedRows = focusedTaluka
    ? districtStats.filter((d) => d.name === focusedTaluka)
    : districtStats;
  const sumHighDup = focusedRows.reduce((s, d) => s + (d.dupReports >= 3 ? d.dupReports : 0), 0);
  const sumPairDup = focusedRows.reduce(
    (s, d) => s + (d.dupReports === 2 ? d.dupReports : 0),
    0,
  );
  const sumSingle = focusedRows.reduce((s, d) => s + (d.reports - d.dupReports), 0);

  const mapPoints = useMemo<LatLngTuple[]>(() => {
    if (verifiedPin) return [verifiedPin];
    const target = boundaries.find((b) => b.name === focusedTaluka) ?? matchedTaluka;
    if (target) {
      return target.polygons.flatMap((poly) =>
        poly.flatMap((ring) => ring.map((pt) => [pt[0], pt[1]] as LatLngTuple)),
      );
    }
    return boundaries.flatMap((b) =>
      b.polygons.flatMap((poly) =>
        poly.flatMap((ring) => ring.map((pt) => [pt[0], pt[1]] as LatLngTuple)),
      ),
    );
  }, [verifiedPin, focusedTaluka, matchedTaluka]);

  const talukaText =
    c.taluka || c.broad_location_taluka || matchedTaluka?.name || null;
  const localityText =
    c.locality || c.broad_location_locality || null;

  const precisionMeta = useMemo((): {
    label: string;
    tone: 'success' | 'warning' | 'danger' | 'neutral';
  } => {
    if (!canSeeDetails) {
      return { label: 'Restricted', tone: 'danger' };
    }
    const rawPrecision = (c.location_precision ?? '').trim().toLowerCase();
    const rawSource = (c.location_source ?? '').trim().toLowerCase();
    if (verifiedPin) {
      if (rawPrecision.includes('taluka')) {
        return { label: 'Taluka Approx', tone: 'warning' };
      }
      if (
        rawPrecision.includes('locality') ||
        rawPrecision.includes('approx') ||
        (rawSource && (rawSource.includes('locality') || rawSource.includes('geocod')) && !rawSource.includes('gps'))
      ) {
        return { label: 'Locality Approx', tone: 'warning' };
      }
      return { label: 'Exact GPS', tone: 'success' };
    }
    if (rawPrecision.includes('taluka')) {
      return { label: 'Taluka Approx', tone: 'warning' };
    }
    if (rawPrecision.includes('locality') || localityText) {
      return { label: 'Locality Approx', tone: 'warning' };
    }
    if (matchedTaluka || talukaText) {
      return { label: 'Taluka Approx', tone: 'warning' };
    }
    return { label: 'Unmapped', tone: 'neutral' };
  }, [canSeeDetails, c.location_precision, c.location_source, verifiedPin, localityText, matchedTaluka, talukaText]);

  const dotColor = (dupReports: number, reports: number) => {
    if (dupReports >= 3) return colors.block;
    if (dupReports >= 2) return colors.ask;
    if (reports > 0) return colors.allow;
    return colors.muted;
  };

  const leafletSection = (
    <div
      className={
        expanded
          ? 'fixed inset-0 z-[1000] bg-bg p-4 flex flex-col gap-3'
          : 'relative h-[340px] w-full rounded-[10px] overflow-hidden border border-line'
      }
    >
      {expanded ? (
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-ink">
            <MapPin className="w-4 h-4" strokeWidth={1.75} />
            <span>
              {c.ticket_id} · <Tr text="Area & Duplication Map" />
              {focusedTaluka ? ` — ${focusedTaluka}` : ''}
            </span>
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setExpanded(false)}
            icon={<Minimize2 />}
          >
            <Tr text="Minimize" />
          </Button>
        </div>
      ) : null}

      <div
        className={
          expanded
            ? 'relative flex-1 min-h-0 rounded-[12px] overflow-hidden border border-line'
            : 'relative h-full w-full'
        }
      >
        <MapContainer
          center={verifiedPin ?? DEFAULT_CENTER}
          zoom={verifiedPin ? 14 : 9}
          className="h-full w-full z-0"
          scrollWheelZoom={expanded}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapController points={mapPoints} expanded={expanded} />
          {districtStats.map((d) => {
            const isActive = d.name === focusedTaluka;
            const fill = dotColor(d.dupReports, d.reports);
            return (
              <Polygon
                key={d.name}
                positions={d.polygons as LatLngExpression[][][]}
                pathOptions={{
                  color: isActive ? colors.text : d.reports > 0 ? fill : colors.border,
                  weight: isActive ? 2.5 : d.reports > 0 ? 1.6 : 0.8,
                  fillColor: d.reports > 0 ? fill : colors.raised,
                  fillOpacity: d.reports > 0 ? (isActive ? 0.44 : 0.28) : 0.08,
                }}
                eventHandlers={{
                  click: () => setSelectedTaluka(d.name === selectedTaluka ? '' : d.name),
                }}
              >
                <LeafletTooltip sticky>
                  <div className="text-[12px] leading-snug">
                    <div className="font-semibold">
                      {d.name} Taluka{d.isCaseTaluka ? ' (this case)' : ''}
                    </div>
                    <div>
                      {d.reports} report(s) · {d.dupReports} in duplicate cluster(s)
                    </div>
                    {d.areas.length > 0 ? (
                      <div className="opacity-80 mt-0.5">{d.areas.slice(0, 3).join(', ')}</div>
                    ) : null}
                  </div>
                </LeafletTooltip>
              </Polygon>
            );
          })}
          {verifiedPin ? (
            <CircleMarker
              center={verifiedPin}
              radius={9}
              pathOptions={{
                color: colors.surface,
                weight: 2,
                fillColor: colors.block,
                fillOpacity: 0.95,
              }}
            >
              <Popup>
                <div className="text-[12px]">
                  <strong>{c.ticket_id}</strong>
                  <div>{c.location}</div>
                </div>
              </Popup>
            </CircleMarker>
          ) : null}
        </MapContainer>

        {!expanded ? (
          <button
            type="button"
            onClick={() => setExpanded(true)}
            aria-label="Full screen map"
            title="Full screen"
            className="absolute top-2.5 right-2.5 z-[400] h-8 px-2.5 rounded-[8px] bg-surface/95 border border-line text-[12px] font-semibold text-ink inline-flex items-center gap-1.5 hover:bg-raised cursor-pointer"
          >
            <Maximize2 className="w-3.5 h-3.5" strokeWidth={1.75} />
            <Tr text="Full screen" />
          </button>
        ) : null}

        <div className="pointer-events-none absolute bottom-2.5 left-2.5 z-[400] rounded-[8px] bg-surface/95 border border-line px-2.5 py-1.5 text-[11px] font-medium text-ink flex items-center gap-2 flex-wrap">
          <StatusChip label={precisionMeta.label} tone={precisionMeta.tone} />
          {verifiedPin ? (
            <Tr text="Verified GPS pin plotted" />
          ) : focusedTaluka ? (
            <span>
              <Tr text="Mapped by taluka boundary" />: <strong>{focusedTaluka}</strong> ·{' '}
              <Tr text="0 verified GPS pins" />
            </span>
          ) : (
            <Tr text="No coordinates recorded — zero fabricated pins" />
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <Metrics
        items={[
          [
            Layers,
            'Duplication status',
            members.length > 1
              ? `Yes · ${linkedOtherCount} duplicate(s)`
              : caseSuggestions.length > 0
                ? `${caseSuggestions.length} pending match(es)`
                : 'No duplicates',
            members.length > 1 ? 'warn' : caseSuggestions.length > 0 ? 'warn' : 'good',
          ],
          [GitFork, 'Cluster reports', incident?.member_count ?? 1],
          [Users, 'Unique citizens', incident?.unique_reporters ?? 1],
          [SearchCheck, 'Pending suggestions', caseSuggestions.length],
        ]}
      />

      {isRestricted && (
        <Notice>
          <Tr text="Protected / sensitive case: automatic merging into routine incident clusters is disabled and restricted location details remain masked." />
        </Notice>
      )}

      {/* District Overview Duplication SVG + Interactive Full-Screen Leaflet Map */}
      <Panel
        icon={MapPin}
        title="District overview & duplication map"
        action={
          <div className="flex items-center gap-2 flex-wrap">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setExpanded((v) => !v)}
              icon={expanded ? <Minimize2 /> : <Maximize2 />}
            >
              <Tr text={expanded ? 'Minimize' : 'Full screen'} />
            </Button>
            {c.incident_id ? (
              <Link
                className="case-link"
                to={'/cmd/duplicates?incident=' + encodeURIComponent(c.incident_id)}
              >
                <Tr text="Open Map & duplicates" />
              </Link>
            ) : null}
          </div>
        }
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Compact 16-Taluka Silhouette SVG matching Overview District Card */}
          <div className="lg:col-span-5 rounded-[12px] bg-raised border border-line p-4 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[13px] font-semibold text-ink">
                <Tr text="District overview" />
              </span>
              <span className="text-[11px] text-muted tabular-nums">
                {boundaries.length} <Tr text="talukas" />
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <svg
                viewBox="-6 -6 221 269"
                aria-label="Nanded district duplication map by taluka"
                className="sm:col-span-6 w-full max-h-[210px]"
              >
                {districtStats.map((a) => {
                  const active = a.name === focusedTaluka;
                  return (
                    <path
                      key={a.name}
                      d={a.path}
                      onClick={() => setSelectedTaluka(a.name === selectedTaluka ? '' : a.name)}
                      className="cursor-pointer transition-opacity"
                      fill={
                        active
                          ? colors.muted
                          : a.reports > 0
                            ? colors.surface
                            : colors.bg
                      }
                      stroke={active ? colors.text : colors.border}
                      strokeWidth={active ? 1.8 : 0.7}
                    >
                      <title>
                        {a.name}: {a.reports} report(s), {a.dupReports} duplicate(s)
                      </title>
                    </path>
                  );
                })}
                {districtStats
                  .filter((a) => a.reports > 0 || a.isCaseTaluka)
                  .map((a) => {
                    const col = dotColor(a.dupReports, a.reports);
                    const haloR = a.dupReports >= 3 ? 16 : a.dupReports >= 2 ? 14 : 11;
                    return (
                      <g
                        key={a.name}
                        transform={`translate(${a.x} ${a.y})`}
                        pointerEvents="none"
                        fill={col}
                      >
                        <circle r={haloR} opacity={0.28} />
                        <circle r={6.5} stroke={colors.surface} strokeWidth={1.7} />
                      </g>
                    );
                  })}
              </svg>

              <div className="sm:col-span-6 flex flex-col gap-2.5 text-[12px]">
                <select
                  aria-label="Select taluka"
                  value={selectedTaluka}
                  onChange={(e) => setSelectedTaluka(e.target.value)}
                  className="h-9 px-2.5 rounded-[8px] bg-surface border border-line text-ink font-semibold text-[12px]"
                >
                  <option value="">{boundaries.length} talukas (all)</option>
                  {districtStats.map((a) => (
                    <option key={a.name} value={a.name}>
                      {a.name} ({a.reports})
                    </option>
                  ))}
                </select>
                <div className="text-[11px] text-muted">
                  <Tr text="Mapped duplication counts" />
                </div>
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 text-ink">
                    <i className="w-2.5 h-2.5 rounded-full" style={{ background: colors.block }} />
                    <Tr text="3+ duplicates" />
                  </span>
                  <strong className="tabular-nums text-ink">{sumHighDup}</strong>
                </div>
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 text-ink">
                    <i className="w-2.5 h-2.5 rounded-full" style={{ background: colors.ask }} />
                    <Tr text="2 duplicates" />
                  </span>
                  <strong className="tabular-nums text-ink">{sumPairDup}</strong>
                </div>
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 text-ink">
                    <i className="w-2.5 h-2.5 rounded-full" style={{ background: colors.allow }} />
                    <Tr text="Single reports" />
                  </span>
                  <strong className="tabular-nums text-ink">{sumSingle}</strong>
                </div>
              </div>
            </div>
          </div>

          {/* Right Side: Interactive Leaflet Map + Case Location Facts */}
          <div className="lg:col-span-7 flex flex-col gap-3">
            {leafletSection}
            <Facts
              rows={[
                [
                  'Location precision',
                  <span className="inline-flex items-center gap-2 flex-wrap">
                    <StatusChip label={precisionMeta.label} tone={precisionMeta.tone} />
                    {canSeeDetails && c.location_source ? (
                      <span className="text-[11px] text-muted font-mono-code">
                        {c.location_source}
                      </span>
                    ) : null}
                  </span>,
                ],
                ['Taluka', canSeeDetails ? talukaText : 'Restricted'],
                ['Locality', canSeeDetails ? localityText : 'Restricted'],
                ['Recorded location', canSeeDetails ? c.location : 'Restricted'],
                [
                  'GPS coordinates',
                  verifiedPin
                    ? `${verifiedPin[0].toFixed(5)}, ${verifiedPin[1].toFixed(5)}`
                    : 'Not recorded (showing taluka boundary only)',
                ],
              ]}
            />
          </div>
        </div>
      </Panel>

      {/* Incident Cluster & Linked Duplicates */}
      <Panel
        icon={Layers}
        title="Duplicate cluster & linked cases"
        action={
          <Button
            size="sm"
            variant="secondary"
            loading={evaluateMutation.isPending}
            disabled={isRestricted}
            onClick={() => evaluateMutation.mutate()}
            icon={<RefreshCw />}
          >
            <Tr text="Run duplicate check" />
          </Button>
        }
      >
        {incidentQuery.isLoading ? (
          <p className="text-muted"><Tr text="Loading incident cluster details…" /></p>
        ) : incident ? (
          <div className="flex flex-col gap-3">
            <Facts
              rows={[
                [
                  'Cluster status',
                  <span className="inline-flex items-center gap-2 flex-wrap">
                    <StatusChip
                      label={hasDuplication ? 'Duplicates available' : 'No duplicates linked'}
                      tone={hasDuplication ? 'warning' : 'success'}
                    />
                    {incident.is_chronic ? <StatusChip label="Chronic cluster" tone="danger" /> : null}
                  </span>,
                ],
                ['Incident ID', <span className="font-mono-code">{incident.incident_id}</span>],
                [
                  'Root ticket',
                  incident.root_ticket_id ? (
                    <Link
                      className="case-textlink font-mono-code"
                      to={urlFor(incident.root_ticket_id, 'overview')}
                    >
                      {incident.root_ticket_id}
                    </Link>
                  ) : (
                    '—'
                  ),
                ],
                ['Cluster location', canSeeDetails ? incident.location_label : 'Protected / Restricted'],
                ['Priority note', 'Group count does not inflate ticket priority score.'],
              ]}
            />

            {members.length > 0 ? (
              <div className="case-scroll">
                <table className="case-table">
                  <thead>
                    <tr>
                      <th><Tr text="Ticket ID" /></th>
                      <th><Tr text="Link type" /></th>
                      <th><Tr text="Match score" /></th>
                      <th><Tr text="Status" /></th>
                      <th><Tr text="Summary" /></th>
                      <th><Tr text="Submitted" /></th>
                      <th><Tr text="Action" /></th>
                    </tr>
                  </thead>
                  <tbody>
                    {members.map((m) => {
                      const isCurrent = m.ticket_id === c.ticket_id;
                      const isRoot = m.ticket_id === incident.root_ticket_id;
                      return (
                        <tr key={m.ticket_id}>
                          <td>
                            <Link
                              className="case-textlink font-mono-code"
                              to={urlFor(m.ticket_id, 'overview')}
                            >
                              {m.ticket_id}
                            </Link>
                            {isCurrent ? (
                              <span className="ml-1.5 text-[11px] text-muted">(current)</span>
                            ) : null}
                          </td>
                          <td>
                            <StatusChip label={humanize(m.link_type)} tone={isRoot ? 'info' : 'warning'} />
                          </td>
                          <td className="tabular-nums">
                            {m.dup_score != null ? formatPercent(m.dup_score) : '—'}
                          </td>
                          <td>
                            <StatusChip label={humanize(m.status)} />
                          </td>
                          <td className="max-w-[260px] truncate">{m.summary_en || '—'}</td>
                          <td className="whitespace-nowrap">{when(m.created_at)}</td>
                          <td>
                            {members.length > 1 && !isRoot ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                loading={splitMutation.isPending && splitMutation.variables === m.ticket_id}
                                onClick={() => splitMutation.mutate(m.ticket_id)}
                                icon={<Unlink />}
                              >
                                <Tr text="Unlink" />
                              </Button>
                            ) : (
                              <span className="text-muted text-[12px]">{isRoot ? 'Root' : '—'}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-muted">
                <Tr text="Only this grievance is currently linked to the incident cluster." />
              </p>
            )}
          </div>
        ) : (
          <p className="text-muted">
            <Tr text="No incident cluster is linked to this grievance yet. Click 'Run duplicate check' to scan for similar complaints." />
          </p>
        )}
      </Panel>

      {/* Pending Duplicate Suggestions */}
      <Panel icon={SearchCheck} title="Pending duplicate suggestions">
        {suggestionsQuery.isLoading ? (
          <p className="text-muted"><Tr text="Checking pending duplicate suggestions…" /></p>
        ) : caseSuggestions.length === 0 ? (
          <p className="text-muted">
            <Tr text="No pending duplicate suggestions require review for this case." />
          </p>
        ) : (
          <div className="case-scroll">
            <table className="case-table">
              <thead>
                <tr>
                  <th><Tr text="Suggestion ID" /></th>
                  <th><Tr text="Matched ticket" /></th>
                  <th><Tr text="Target incident" /></th>
                  <th><Tr text="Similarity" /></th>
                  <th><Tr text="Assessment" /></th>
                  <th><Tr text="Citizen response" /></th>
                  <th><Tr text="Actions" /></th>
                </tr>
              </thead>
              <tbody>
                {caseSuggestions.map((s) => {
                  const otherTicket =
                    s.ticket_id === c.ticket_id ? s.candidate_ticket_id : s.ticket_id;
                  return (
                    <tr key={s.suggestion_id}>
                      <td className="font-mono-code">{s.suggestion_id}</td>
                      <td>
                        <Link
                          className="case-textlink font-mono-code"
                          to={urlFor(otherTicket, 'overview')}
                        >
                          {otherTicket}
                        </Link>
                      </td>
                      <td className="font-mono-code">{s.candidate_incident_id}</td>
                      <td className="tabular-nums font-semibold">
                        {formatPercent(s.dup_score)}
                      </td>
                      <td className="max-w-[260px]">
                        {s.llm_check?.reason || 'Candidate match based on category, locality & text similarity'}
                      </td>
                      <td>{s.citizen_feedback ? humanize(s.citizen_feedback) : 'No response yet'}</td>
                      <td>
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <Button
                            size="sm"
                            variant="primary"
                            disabled={isRestricted}
                            loading={confirmMutation.isPending && confirmMutation.variables?.suggestionId === s.suggestion_id}
                            onClick={() => {
                              const reason = s.citizen_feedback === 'SEPARATE_ISSUE'
                                ? window.prompt('The citizen marked this as a separate issue. Enter the reason to override that response.')
                                : `Confirmed duplicate link via ${c.ticket_id} Mapping tab`;
                              if (reason?.trim()) confirmMutation.mutate({ suggestionId: s.suggestion_id, reason: reason.trim() });
                            }}
                            icon={<Check />}
                          >
                            <Tr text="Confirm link" />
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            loading={rejectMutation.isPending && rejectMutation.variables === s.suggestion_id}
                            onClick={() => rejectMutation.mutate(s.suggestion_id)}
                            icon={<X />}
                          >
                            <Tr text="Reject" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
