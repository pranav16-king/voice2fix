import React, { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  ChevronDown,
  ChevronRight,
  Flame,
  Info,
  Layers,
  Link2,
  MapPin,
  RefreshCw,
  Scissors,
  Users,
} from 'lucide-react';
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet';
import { toast } from 'sonner';
import {
  fetchDirectoryDepartments,
  fetchIncidentDetail,
  fetchIncidents,
  notifyAllIncidentMembers,
  splitIncidentMember,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { IncidentCluster } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { useTheme } from '../../theme/ThemeProvider';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstShort } from '../../utils/formatters';
import {
  getPriorityMapColor,
  NANDED_CENTER,
  resolveNandedCoords,
} from '../../utils/nandedGeo';
import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  PriorityChip,
} from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
  Textarea,
} from '../../components/ui/Primitives';

export const DuplicateGroupsMapPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { resolvedMode } = useTheme();

  const canAccessRestricted = user?.role === 'sensitive_cell' || user?.role === 'admin';
  const initialIncidentId = searchParams.get('incident') ?? '';

  const [selectedIncidentId, setSelectedIncidentId] = useState<string>(initialIncidentId);
  const [filterCategory, setFilterCategory] = useState<string>('');
  const [filterDept, setFilterDept] = useState<string>('');
  const [chronicOnly, setChronicOnly] = useState<boolean>(false);

  const [notifyOpen, setNotifyOpen] = useState<boolean>(false);
  const [notifyMessage, setNotifyMessage] = useState<string>('');
  const [notifyChannel, setNotifyChannel] = useState<string>('ALL');

  const [splitTarget, setSplitTarget] = useState<{ incidentId: string; ticketId: string } | null>(
    null,
  );
  const [splitReason, setSplitReason] = useState<string>('');

  const trTitle = useTr('Duplicate Groups & Map');
  const trSub = useTr('Zero Silent Drops incident clustering and priority-weighted Nanded GIS hotspots');
  const trMapTitle = useTr('Nanded District GIS Hotspot Map');
  const trTableTitle = useTr('Master Incidents');
  const trMembersTitle = useTr('Linked Citizen Tickets');
  const trNotifyAll = useTr('Notify All Members');
  const trSplit = useTr('Split / Unlink');
  const trRefresh = useTr('Refresh');

  const incidentsQuery = useQuery({
    queryKey: ['cmd', 'incidents'],
    queryFn: () => fetchIncidents(),
    staleTime: 20_000,
    retry: 1,
  });

  const departmentsQuery = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    queryFn: () => fetchDirectoryDepartments(true),
    staleTime: 60_000,
    retry: 1,
  });

  const detailQuery = useQuery({
    queryKey: ['cmd', 'incident-detail', selectedIncidentId],
    queryFn: () => fetchIncidentDetail(selectedIncidentId),
    enabled: Boolean(selectedIncidentId),
    staleTime: 15_000,
    retry: 1,
  });

  useEffect(() => {
    if (initialIncidentId) {
      setSelectedIncidentId(initialIncidentId);
    }
  }, [initialIncidentId]);

  const visibleIncidents = useMemo(() => {
    return (incidentsQuery.data ?? []).filter((inc) => {
      if (inc.restricted && !canAccessRestricted) return false;
      if (filterCategory && inc.category !== filterCategory) return false;
      if (filterDept && inc.department_id !== filterDept) return false;
      if (chronicOnly && !inc.is_chronic) return false;
      return true;
    });
  }, [incidentsQuery.data, canAccessRestricted, filterCategory, filterDept, chronicOnly]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    (incidentsQuery.data ?? []).forEach((i) => {
      if (i.category) set.add(i.category);
    });
    return Array.from(set).sort();
  }, [incidentsQuery.data]);

  const selectedIncident: IncidentCluster | null = useMemo(() => {
    if (!selectedIncidentId) return null;
    if (detailQuery.data && detailQuery.data.incident_id === selectedIncidentId) {
      return detailQuery.data;
    }
    return visibleIncidents.find((i) => i.incident_id === selectedIncidentId) ?? null;
  }, [selectedIncidentId, detailQuery.data, visibleIncidents]);

  const notifyMutation = useMutation({
    mutationFn: ({ incidentId, message, channel }: { incidentId: string; message: string; channel: string }) =>
      notifyAllIncidentMembers(incidentId, { message, channel }),
    onSuccess: (res) => {
      toast.success(res.message);
      setNotifyOpen(false);
      setNotifyMessage('');
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to notify cluster members'));
    },
  });

  const splitMutation = useMutation({
    mutationFn: ({ incidentId, ticketId, reason }: { incidentId: string; ticketId: string; reason: string }) =>
      splitIncidentMember(incidentId, { ticket_id: ticketId, reason }),
    onSuccess: (res) => {
      toast.success(res.message);
      setSplitTarget(null);
      setSplitReason('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'incidents'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'incident-detail', selectedIncidentId] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to split ticket from incident'));
    },
  });

  const tileUrl = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  const tileAttribution = '&copy; OpenStreetMap contributors';

  const { mappedIncidents, unmappedIncidents } = useMemo(() => {
    const mapped: Array<{ inc: IncidentCluster; coords: [number, number] }> = [];
    const unmapped: IncidentCluster[] = [];
    for (const inc of visibleIncidents) {
      const coords = resolveNandedCoords(
        inc.centroid_lat,
        inc.centroid_lng,
        `${inc.location_label} ${inc.location_id}`,
      );
      if (coords) {
        mapped.push({ inc, coords });
      } else {
        unmapped.push(inc);
      }
    }
    return { mappedIncidents: mapped, unmappedIncidents: unmapped };
  }, [visibleIncidents]);

  const selectIncident = (incId: string) => {
    const next = selectedIncidentId === incId ? '' : incId;
    setSelectedIncidentId(next);
    if (next) {
      setSearchParams({ incident: next });
    } else {
      setSearchParams({});
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'incidents'] })}
            loading={incidentsQuery.isFetching}
            icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
          >
            {trRefresh}
          </Button>
        }
      />

      {incidentsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(incidentsQuery.error, 'Unable to load duplicate incidents')}
          onRetry={() => void incidentsQuery.refetch()}
        />
      ) : null}

      {/* Filter Bar + Rule 02 Note */}
      <Card padding="sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 flex-1">
            <Select
              aria-label="Filter by category"
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </Select>

            <Select
              aria-label="Filter by department"
              value={filterDept}
              onChange={(e) => setFilterDept(e.target.value)}
            >
              <option value="">All departments</option>
              {(departmentsQuery.data ?? []).map((d) => (
                <option key={d.department_id} value={d.department_id}>
                  {d.department_name}
                </option>
              ))}
            </Select>

            <label
              className="h-10 px-3 rounded-[12px] flex items-center gap-2 text-[13px] font-semibold cursor-pointer whitespace-nowrap"
              style={{
                backgroundColor: chronicOnly ? 'var(--danger-bg)' : 'var(--surface-alt)',
                color: chronicOnly ? 'var(--danger)' : 'var(--text)',
                border: '1px solid var(--border)',
              }}
            >
              <input
                type="checkbox"
                checked={chronicOnly}
                onChange={(e) => setChronicOnly(e.target.checked)}
                className="w-4 h-4 accent-[var(--primary)]"
              />
              <Flame className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span><Tr text="Chronic clusters only" /></span>
            </label>
          </div>

          <div
            className="inline-flex items-center gap-1.5 text-[12px] px-3 py-2 rounded-[10px]"
            style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
          >
            <Info className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span><Tr text="Rule 02: Map weights & priority scores exclude report count" /></span>
          </div>
        </div>
      </Card>

      {/* Interactive Leaflet GIS Hotspot Map (Nanded District) */}
      <Card padding="none" className="overflow-hidden">
        <div className="px-4 py-3 hairline-b flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <MapPin className="w-4 h-4" strokeWidth={1.75} style={{ color: 'var(--primary-text)' }} />
            <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
              {trMapTitle}
            </h2>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px]" style={{ color: 'var(--text-muted)' }}>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444]" /> <Tr text="Critical (80+)" />
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]" /> <Tr text="High (60–79)" />
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#0EA5E9]" /> <Tr text="Medium (35–59)" />
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#10B981]" /> <Tr text="Low (<35)" />
            </span>
          </div>
        </div>

        <div className={`h-[360px] w-full relative z-0 ${resolvedMode === 'dark' ? 'v2f-map-dark' : ''}`}>
          <MapContainer
            center={NANDED_CENTER}
            zoom={10}
            scrollWheelZoom={false}
            style={{ height: '100%', width: '100%' }}
          >
            <TileLayer key={resolvedMode} url={tileUrl} attribution={tileAttribution} />
            {mappedIncidents.map(({ inc, coords }) => {
              const color = getPriorityMapColor(inc.priority_score);
              // Radius weighted strictly by priority_score (NOT member_count, per Rule 02)
              const radius = Math.max(8, Math.min(22, Math.round(inc.priority_score / 5)));

              return (
                <CircleMarker
                  key={inc.incident_id}
                  center={coords}
                  radius={radius}
                  pathOptions={{
                    color,
                    fillColor: color,
                    fillOpacity: 0.45,
                    weight: 2,
                  }}
                  eventHandlers={{
                    click: () => selectIncident(inc.incident_id),
                  }}
                >
                  <Popup>
                    <div className="text-[12px] leading-5 min-w-[200px]">
                      <div className="font-mono-code font-bold">{inc.incident_id}</div>
                      <div className="font-semibold mt-0.5">
                        {inc.category} · {inc.location_label}
                      </div>
                      <div className="mt-1">
                        <Tr text="Priority Score" />: <strong>{inc.priority_score}/100</strong> ({inc.priority_band})
                      </div>
                      <div>
                        <Tr text="Linked Citizen Reports" />: <strong>×{Math.max(inc.member_count, inc.members.length)}</strong>
                      </div>
                      <button
                        type="button"
                        onClick={() => selectIncident(inc.incident_id)}
                        className="mt-2 underline font-semibold text-left cursor-pointer"
                      >
                        <Tr text="Inspect Zero Silent Drops ledger" />
                      </button>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
          </MapContainer>
        </div>

        {unmappedIncidents.length > 0 ? (
          <div
            className="px-4 py-2.5 hairline-t flex flex-wrap items-center justify-between gap-2 text-[12px]"
            style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
          >
            <span>
              <Tr text="Incidents without GPS / locality match (excluded from map pins):" />{' '}
              <strong style={{ color: 'var(--text)' }}>{unmappedIncidents.length}</strong>
            </span>
            <div className="flex flex-wrap gap-1.5">
              {unmappedIncidents.map((u) => (
                <button
                  key={u.incident_id}
                  type="button"
                  onClick={() => selectIncident(u.incident_id)}
                  className="font-mono-code text-[11px] px-2 py-0.5 rounded-[6px] underline cursor-pointer"
                  style={{ backgroundColor: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--primary-text)' }}
                >
                  {u.incident_id}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </Card>

      {/* Master Incidents Table + Zero Silent Drops Inspector */}
      {incidentsQuery.isLoading ? (
        <SkeletonCard lines={5} />
      ) : visibleIncidents.length === 0 ? (
        <EmptyState
          icon={<Layers className="w-6 h-6" strokeWidth={1.75} />}
          title="No duplicate incidents match current filters"
          description="Duplicate complaints within 500m and 72h automatically link into Master Incidents."
        />
      ) : (
        <div className="grid grid-cols-1 2xl:grid-cols-12 gap-6 items-start">
          <Card padding="none" className="2xl:col-span-7 overflow-hidden">
            <div className="px-4 py-3 hairline-b flex items-center justify-between gap-2">
              <h2 className="text-[16px] font-semibold" style={{ color: 'var(--text)' }}>
                {trTableTitle}
              </h2>
              <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                {visibleIncidents.length} <Tr text="clusters" />
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr
                    style={{ backgroundColor: 'var(--surface-alt)', color: 'var(--text-muted)' }}
                    className="h-11 hairline-b text-[12px] font-semibold"
                  >
                    <th className="px-3 whitespace-nowrap"><Tr text="Incident" /></th>
                    <th className="px-3"><Tr text="Category & Location" /></th>
                    <th className="px-3 whitespace-nowrap"><Tr text="Reports" /></th>
                    <th className="px-3 whitespace-nowrap"><Tr text="Priority (excl. count)" /></th>
                    <th className="px-3 whitespace-nowrap"><Tr text="Status" /></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {visibleIncidents.map((inc) => {
                    const isSelected = inc.incident_id === selectedIncidentId;
                    const count = Math.max(inc.member_count, inc.members.length);
                    return (
                      <tr
                        key={inc.incident_id}
                        onClick={() => selectIncident(inc.incident_id)}
                        style={{
                          backgroundColor: isSelected ? 'var(--primary-soft)' : 'transparent',
                        }}
                        className="hover:bg-[var(--surface-alt)] cursor-pointer transition-colors duration-120"
                      >
                        <td className="px-3 py-3 whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5 font-mono-code text-[13px] font-semibold" style={{ color: 'var(--primary-text)' }}>
                            {isSelected ? (
                              <ChevronDown className="w-4 h-4" strokeWidth={1.75} />
                            ) : (
                              <ChevronRight className="w-4 h-4" strokeWidth={1.75} />
                            )}
                            <span>{inc.incident_id}</span>
                          </div>
                          {inc.is_chronic ? (
                            <div className="mt-1">
                              <StatusChip label="CHRONIC" tone="danger" />
                            </div>
                          ) : null}
                        </td>
                        <td className="px-3 py-3">
                          <div className="text-[13px] font-semibold" style={{ color: 'var(--text)' }}>
                            {inc.category}
                          </div>
                          <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                            {inc.location_label} · {inc.department}
                          </div>
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <span
                            className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] font-mono-code text-[12px] font-semibold tabular-nums"
                            style={{ backgroundColor: 'var(--info-bg)', color: 'var(--info)' }}
                          >
                            <Link2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                            <span>×{count}</span>
                          </span>
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <PriorityChip
                            score={inc.priority_score}
                            band={inc.priority_band}
                            factors={inc.priority_factors}
                          />
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap">
                          <StatusChip label={inc.status} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Zero Silent Drops Incident Ledger Panel */}
          <Card className="2xl:col-span-5">
            {!selectedIncident ? (
              <div className="py-8 text-center flex flex-col items-center gap-2">
                <Users className="w-6 h-6" strokeWidth={1.75} style={{ color: 'var(--text-muted)' }} />
                <div className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                  <Tr text="Select an incident cluster" />
                </div>
                <p className="text-[13px] max-w-[320px]" style={{ color: 'var(--text-muted)' }}>
                  <Tr text="Inspect linked citizen GRV tickets in the Zero Silent Drops ledger, broadcast updates, or unlink false-positive duplicates." />
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="font-mono-code text-[15px] font-bold" style={{ color: 'var(--primary-text)' }}>
                      {selectedIncident.incident_id}
                    </div>
                    <div className="text-[13px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {selectedIncident.category} · {selectedIncident.location_label}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    onClick={() => {
                      setNotifyMessage('');
                      setNotifyOpen(true);
                    }}
                    icon={<Bell className="w-4 h-4" strokeWidth={1.75} />}
                  >
                    {trNotifyAll}
                  </Button>
                </div>

                <div
                  className="rounded-[12px] p-3 text-[12px] flex flex-col gap-1"
                  style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold" style={{ color: 'var(--text)' }}>
                      Zero Silent Drops Ledger
                    </span>
                    <span className="font-mono-code tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {selectedIncident.unique_reporters} unique reporters
                    </span>
                  </div>
                  <span style={{ color: 'var(--text-muted)' }}>
                    Every citizen retains an independent GRV ticket ID and localized status notifications while one consolidated work order ({selectedIncident.work_order_id ?? 'pending'}) is dispatched.
                  </span>
                </div>

                <div className="flex items-center justify-between">
                  <h3 className="text-[14px] font-semibold" style={{ color: 'var(--text)' }}>
                    {trMembersTitle}
                  </h3>
                  <span className="font-mono-code text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                    {selectedIncident.members.length} linked
                  </span>
                </div>

                {detailQuery.isFetching && selectedIncident.members.length === 0 ? (
                  <SkeletonCard lines={3} />
                ) : selectedIncident.members.length === 0 ? (
                  <p className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
                    Root ticket: {selectedIncident.root_ticket_id ?? '—'} (no additional linked tickets loaded).
                  </p>
                ) : (
                  <ul className="flex flex-col gap-2.5">
                    {selectedIncident.members.map((m) => (
                      <li
                        key={m.ticket_id}
                        className="rounded-[12px] p-3 flex flex-col gap-2"
                        style={{ backgroundColor: 'var(--surface-alt)', border: '1px solid var(--border)' }}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <Link
                            to={`/cmd/cases/${encodeURIComponent(m.ticket_id)}`}
                            className="font-mono-code text-[13px] font-semibold underline"
                            style={{ color: 'var(--primary-text)' }}
                          >
                            {m.ticket_id}
                          </Link>
                          <div className="flex items-center gap-2">
                            <StatusChip label={m.status} />
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setSplitTarget({
                                  incidentId: selectedIncident.incident_id,
                                  ticketId: m.ticket_id,
                                });
                                setSplitReason('');
                              }}
                              icon={<Scissors className="w-3.5 h-3.5" strokeWidth={1.75} />}
                            >
                              {trSplit}
                            </Button>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]" style={{ color: 'var(--text-muted)' }}>
                          <span>Reporter: {m.citizen_pseudonym}</span>
                          <span>Lang: {m.language.toUpperCase()}</span>
                          <span className="font-mono-code tabular-nums">
                            Link score: {formatConfidence(m.dup_score)} ({m.link_type})
                          </span>
                          {m.created_at ? <span>{formatIstShort(m.created_at)}</span> : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Notify All Members Modal */}
      <Modal
        open={notifyOpen}
        onClose={() => setNotifyOpen(false)}
        title={trNotifyAll}
        subtitle={selectedIncident ? `${selectedIncident.incident_id} · ${selectedIncident.member_count} citizens` : undefined}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!selectedIncident) return;
            notifyMutation.mutate({
              incidentId: selectedIncident.incident_id,
              message: notifyMessage.trim(),
              channel: notifyChannel,
            });
          }}
          className="flex flex-col gap-4"
        >
          <Select
            label="Delivery channels"
            value={notifyChannel}
            onChange={(e) => setNotifyChannel(e.target.value)}
          >
            <option value="ALL">All Citizen Opt-In Channels (Push + WhatsApp + Email)</option>
            <option value="WHATSAPP">WhatsApp only</option>
            <option value="EMAIL">Brevo Email only</option>
            <option value="PUSH">In-app Push only</option>
          </Select>

          <Textarea
            label="Status update message (auto-localized per citizen)"
            value={notifyMessage}
            onChange={(e) => setNotifyMessage(e.target.value)}
            required
            placeholder="Field team dispatched to repair the main feeder line..."
          />

          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" onClick={() => setNotifyOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button type="submit" loading={notifyMutation.isPending}>
              <Tr text="Send Update" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Split / Unlink Ticket Modal */}
      <Modal
        open={Boolean(splitTarget)}
        onClose={() => setSplitTarget(null)}
        title={trSplit}
        subtitle={splitTarget ? `${splitTarget.ticketId} from ${splitTarget.incidentId}` : undefined}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!splitTarget) return;
            splitMutation.mutate({
              incidentId: splitTarget.incidentId,
              ticketId: splitTarget.ticketId,
              reason: splitReason.trim(),
            });
          }}
          className="flex flex-col gap-4"
        >
          <Textarea
            label="Reason for splitting into independent incident"
            value={splitReason}
            onChange={(e) => setSplitReason(e.target.value)}
            required
            placeholder="Separate street location / distinct root cause verified by officer..."
          />
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" onClick={() => setSplitTarget(null)}>
              <Tr text="Cancel" />
            </Button>
            <Button type="submit" loading={splitMutation.isPending}>
              <Tr text="Confirm Split" />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
