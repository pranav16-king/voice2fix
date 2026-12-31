import React, { useEffect, useMemo, useState } from 'react';
import {
  CompactSortSelect,
  INCIDENT_SORT_OPTIONS,
  sortGrievanceItems,
  type GrievanceSortKey,
} from '../../components/ui/CompactSortSelect';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Flame,
  Info,
  Layers,
  Link2,
  RefreshCw,
  Scissors,
  Users,
  X,
} from 'lucide-react';
import { DistrictMap } from './DistrictMap';
import { RecurringHotspotsPanel } from '../../components/cmd/RecurringHotspotsPanel';
import { toast } from 'sonner';
import {
  fetchDirectoryDepartments,
  fetchIncidentDetail,
  fetchIncidentLedger,
  fetchIncidents,
  notifyAllIncidentMembers,
  splitIncidentMember,
} from '../../api/commandCentre';
import { getApiErrorMessage } from '../../api/client';
import type { IncidentCluster } from '../../api/types';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatConfidence, formatIstShort } from '../../utils/formatters';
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
  const canAccessRestricted = user?.role === 'sensitive_cell' || user?.role === 'admin';
  const initialIncidentId = searchParams.get('incident') ?? '';
  const activeTab = searchParams.get('tab') === 'hotspots' ? 'hotspots' : 'map';
  const setActiveTab = (tab: 'map' | 'hotspots') =>
    setSearchParams((prev) => {
      if (tab === 'hotspots') prev.set('tab', 'hotspots');
      else prev.delete('tab');
      return prev;
    });

  const [selectedIncidentId, setSelectedIncidentId] = useState<string>(initialIncidentId);
  const [filterCategory, setFilterCategory] = useState<string>('');
  const [filterDept, setFilterDept] = useState<string>('');
  const [chronicOnly, setChronicOnly] = useState<boolean>(false);
  const [sortBy, setSortBy] = useState<GrievanceSortKey>('latest');
  const [duplicatesOpen, setDuplicatesOpen] = useState<boolean>(false);
  const [pageSize, setPageSize] = useState<number>(5);
  const [pageIndex, setPageIndex] = useState<number>(0);

  const [notifyOpen, setNotifyOpen] = useState<boolean>(false);
  const [notifyMessage, setNotifyMessage] = useState<string>('');
  const [notifyChannel, setNotifyChannel] = useState<string>('ALL');

  const [splitTarget, setSplitTarget] = useState<{ incidentId: string; ticketId: string } | null>(
    null,
  );
  const [splitReason, setSplitReason] = useState<string>('');

  const trTitle = useTr('Grievance map');
  const trSub = useTr('Nanded district · Grievance hotspots, taluka activity and duplicate groups');
  const period = Number(searchParams.get('days'));
  const days = [7,14,30,90].includes(period) ? period : 7;
  const setDays = (d:number) => setSearchParams(prev=>{prev.set('days',String(d));return prev;});
  const trTableTitle = useTr('Master Incidents');
  const trMembersTitle = useTr('Linked Citizen Tickets');
  const trNotifyAll = useTr('Notify All Members');
  const trSplit = useTr('Split / Unlink');
  const trRefresh = useTr('Refresh');

  const incidentsQuery = useQuery({
    queryKey: ['cmd', 'incidents'],
    queryFn: () => fetchIncidents(),
    enabled: activeTab === 'map',
    staleTime: 60_000,
    retry: 1,
  });

  const departmentsQuery = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    queryFn: () => fetchDirectoryDepartments(true),
    enabled: activeTab === 'map',
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const detailQuery = useQuery({
    queryKey: ['cmd', 'incident-detail', selectedIncidentId],
    queryFn: () => fetchIncidentDetail(selectedIncidentId),
    enabled: Boolean(selectedIncidentId),
    staleTime: 15_000,
    retry: 1,
  });

  const ledgerQuery = useQuery({
    queryKey: ['cmd', 'incident-ledger', selectedIncidentId],
    queryFn: () => fetchIncidentLedger(selectedIncidentId),
    enabled: Boolean(selectedIncidentId),
    staleTime: 15_000,
    retry: 1,
  });

  useEffect(() => {
    setSelectedIncidentId(initialIncidentId);
  }, [initialIncidentId]);

  const visibleIncidents = useMemo(() => {
    const filtered = (incidentsQuery.data ?? []).filter((inc) => {
      if (inc.restricted && !canAccessRestricted) return false;
      if (filterCategory && inc.category !== filterCategory) return false;
      if (filterDept && inc.department_id !== filterDept) return false;
      if (chronicOnly && !inc.is_chronic) return false;
      return true;
    });
    return sortGrievanceItems(filtered, sortBy, {
      date: (inc) => inc.last_reported_at || inc.first_reported_at,
      priority: (inc) => inc.priority_score,
      reports: (inc) => Math.max(inc.member_count, inc.members.length),
    });
  }, [incidentsQuery.data, canAccessRestricted, filterCategory, filterDept, chronicOnly, sortBy]);

  const totalLinkedReports = useMemo(
    () => visibleIncidents.reduce((sum, inc) => sum + Math.max(inc.member_count, inc.members.length), 0),
    [visibleIncidents],
  );
  const pageCount = Math.max(1, Math.ceil(visibleIncidents.length / pageSize));
  const safePageIndex = Math.min(pageIndex, pageCount - 1);
  const paginatedIncidents = useMemo(
    () => visibleIncidents.slice(safePageIndex * pageSize, safePageIndex * pageSize + pageSize),
    [visibleIncidents, safePageIndex, pageSize],
  );

  useEffect(() => {
    setPageIndex(0);
  }, [filterCategory, filterDept, chronicOnly, sortBy, pageSize]);

  useEffect(() => {
    if (!selectedIncidentId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !notifyOpen && !splitTarget) {
        setSelectedIncidentId('');
        setSearchParams((prev) => {
          prev.delete('incident');
          return prev;
        });
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedIncidentId, notifyOpen, splitTarget, setSearchParams]);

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

  const selectIncident = (incId: string) => {
    const next = selectedIncidentId === incId ? '' : incId;
    setSelectedIncidentId(next);
    setSearchParams(prev=>{
      if(next) prev.set('incident',next);
      else prev.delete('incident');
      return prev;
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          activeTab === 'hotspots' ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'hotspots'] })}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trRefresh}
            </Button>
          ) : (
            <>
              <select
                value={days}
                aria-label="Date range"
                className="workspace-select"
                onChange={(e) => setDays(Number(e.target.value))}
              >
                {[7, 14, 30, 90].map((d) => (
                  <option key={d} value={d}>
                    <Tr text={'Last ' + d + ' days'} />
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd', 'incidents'] })}
                loading={incidentsQuery.isFetching}
                icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
              >
                {trRefresh}
              </Button>
            </>
          )
        }
      />

      <div className="flex flex-wrap items-center gap-2 border-b border-line pb-2">
        {[
          { id: 'map' as const, label: 'Map & duplicate groups' },
          { id: 'hotspots' as const, label: 'Recurring hotspots & root causes' },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`px-3.5 py-2 rounded-[8px] text-[13px] font-semibold transition-colors ${
              activeTab === tab.id
                ? 'bg-accent text-on-accent'
                : 'text-muted hover:text-ink hover:bg-raised'
            }`}
          >
            <Tr text={tab.label} />
          </button>
        ))}
      </div>

      {activeTab === 'hotspots' ? (
        <RecurringHotspotsPanel />
      ) : (
        <>
      {incidentsQuery.error ? (
        <ErrorBanner
          message={getApiErrorMessage(incidentsQuery.error, 'Unable to load duplicate incidents')}
          onRetry={() => void incidentsQuery.refetch()}
        />
      ) : null}

      <DistrictMap days={days} initialArea={searchParams.get('area') ?? ''}
        incidents={incidentsQuery.data ?? []} resetDays={()=>setDays(7)}
        inspect={id=>{
          setFilterCategory('');setFilterDept('');setChronicOnly(false);
          setDuplicatesOpen(true);
          if(selectedIncidentId!==id) selectIncident(id);
          document.getElementById('incident-register')?.scrollIntoView({behavior:'smooth'});
        }}/>
      <section id="incident-register" className="scroll-mt-20 rounded-[12px] bg-surface border border-line overflow-hidden">
        <button
          type="button"
          aria-expanded={duplicatesOpen}
          aria-controls="duplicate-groups-accordion"
          onClick={() => setDuplicatesOpen((v) => !v)}
          className="w-full px-4 py-3.5 flex flex-wrap items-center justify-between gap-3 text-left hover:bg-raised/60 transition-colors cursor-pointer"
        >
          <div className="flex flex-wrap items-center gap-2.5 min-w-0">
            <Layers className="w-4 h-4 text-accent shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="text-[16px] font-semibold text-ink">
              <Tr text="Duplicate Groups" />
            </h2>
            <span className="inline-flex items-center h-6 px-2 rounded-[6px] border border-line bg-raised text-[12px] font-semibold tabular-nums text-ink">
              {visibleIncidents.length} <Tr text="incidents" />
            </span>
            <span className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] border border-line bg-raised text-[12px] font-semibold tabular-nums text-muted">
              <Link2 className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />
              {totalLinkedReports} <Tr text="linked reports" />
            </span>
          </div>
          <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-muted">
            <Tr text={duplicatesOpen ? 'Hide' : 'Show'} />
            {duplicatesOpen ? (
              <ChevronDown className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <ChevronRight className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            )}
          </span>
        </button>

        {duplicatesOpen && (
          <div id="duplicate-groups-accordion" className="border-t border-line p-4 flex flex-col gap-4">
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
                  className={`h-10 px-3 rounded-[8px] flex items-center gap-2 text-[13px] font-medium cursor-pointer whitespace-nowrap border transition-colors ${
                    chronicOnly
                      ? 'bg-block-bg text-block border-block/25'
                      : 'bg-raised text-ink border-line hover:bg-surface'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={chronicOnly}
                    onChange={(e) => setChronicOnly(e.target.checked)}
                    className="w-4 h-4 accent-accent"
                  />
                  <Flame className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span><Tr text="Chronic clusters only" /></span>
                </label>
              </div>

              <div className="inline-flex items-center gap-2 flex-wrap">
                <CompactSortSelect
                  value={sortBy}
                  onChange={setSortBy}
                  options={INCIDENT_SORT_OPTIONS}
                  ariaLabel="Sort master incidents"
                />
                <div className="inline-flex items-center gap-2 text-[12px] px-3 py-2 rounded-[8px] bg-raised text-muted border border-line">
                  <Info className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span><Tr text="Rule 02: Map weights & priority scores exclude report count" /></span>
                </div>
              </div>
            </div>

            {incidentsQuery.isLoading ? (
              <SkeletonCard lines={4} />
            ) : visibleIncidents.length === 0 ? (
              <EmptyState
                icon={<Layers className="w-6 h-6" strokeWidth={1.75} />}
                title="No duplicate incidents match current filters"
                description="Duplicate complaints within 500m and 72h automatically link into Master Incidents."
              />
            ) : (
              <Card padding="none" className="overflow-hidden">
                <div className="px-4 py-2.5 border-b border-line flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[14px] font-semibold text-ink">
                    {trTableTitle}
                  </h3>
                  <div className="flex items-center gap-2 text-[12px] text-muted">
                    <label htmlFor="incident-page-size" className="whitespace-nowrap">
                      <Tr text="Rows per page" />
                    </label>
                    <select
                      id="incident-page-size"
                      value={pageSize}
                      onChange={(e) => setPageSize(Number(e.target.value))}
                      className="h-7 px-2 rounded-[6px] border border-line bg-raised text-ink text-[12px] font-semibold"
                    >
                      <option value={5}>5</option>
                      <option value={10}>10</option>
                    </select>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left">
                    <thead className="sticky top-0 z-10 bg-raised">
                      <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                        <th className="px-3 whitespace-nowrap"><Tr text="Incident" /></th>
                        <th className="px-3"><Tr text="Category & Location" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="Reports" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="Priority (excl. count)" /></th>
                        <th className="px-3 whitespace-nowrap"><Tr text="Status" /></th>
                        <th className="px-3 whitespace-nowrap text-right"><Tr text="Details" /></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {paginatedIncidents.map((inc) => {
                        const isSelected = inc.incident_id === selectedIncidentId;
                        const count = Math.max(inc.member_count, inc.members.length);
                        return (
                          <tr
                            key={inc.incident_id}
                            onClick={() => selectIncident(inc.incident_id)}
                            className={`${
                              isSelected ? 'bg-accent/15' : 'hover:bg-raised'
                            } cursor-pointer transition-colors duration-120`}
                          >
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <div className="inline-flex items-center gap-1.5 font-mono-code text-[12.5px] font-semibold text-ink">
                                <span>{inc.incident_id}</span>
                              </div>
                              {inc.is_chronic ? (
                                <div className="mt-1">
                                  <StatusChip label="CHRONIC" tone="danger" />
                                </div>
                              ) : null}
                            </td>
                            <td className="px-3 py-2.5">
                              <div className="text-[12.5px] font-semibold text-ink">
                                {inc.category}
                              </div>
                              <div className="text-[11.5px] text-muted">
                                {inc.location_label} · {inc.department}
                              </div>
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <span className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] font-mono-code text-[12px] font-semibold tabular-nums bg-raised text-ink border border-line">
                                <Link2 className="w-3.5 h-3.5 text-muted" strokeWidth={1.75} aria-hidden="true" />
                                <span>×{count}</span>
                              </span>
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <PriorityChip
                                score={inc.priority_score}
                                band={inc.priority_band}
                                factors={inc.priority_factors}
                              />
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <StatusChip label={inc.status} />
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap text-right">
                              <Button
                                variant="secondary"
                                size="sm"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  selectIncident(inc.incident_id);
                                }}
                              >
                                <Tr text={isSelected ? 'Open' : 'Details'} />
                              </Button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="px-4 py-2.5 border-t border-line flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
                  <span className="tabular-nums">
                    <Tr text="Showing" /> {safePageIndex * pageSize + 1}–{Math.min((safePageIndex + 1) * pageSize, visibleIncidents.length)} <Tr text="of" /> {visibleIncidents.length}
                  </span>
                  <div className="inline-flex items-center gap-2">
                    <button
                      type="button"
                      disabled={safePageIndex <= 0}
                      onClick={() => setPageIndex((p) => Math.max(0, p - 1))}
                      className="h-7 px-2 rounded-[6px] border border-line bg-raised text-ink disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer disabled:cursor-not-allowed"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
                      <Tr text="Prev" />
                    </button>
                    <span className="font-mono-code tabular-nums text-ink">
                      {safePageIndex + 1} / {pageCount}
                    </span>
                    <button
                      type="button"
                      disabled={safePageIndex >= pageCount - 1}
                      onClick={() => setPageIndex((p) => Math.min(pageCount - 1, p + 1))}
                      className="h-7 px-2 rounded-[6px] border border-line bg-raised text-ink disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer disabled:cursor-not-allowed"
                    >
                      <Tr text="Next" />
                      <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              </Card>
            )}
          </div>
        )}
      </section>

      {/* Right-Side Incident Details Drawer */}
      {selectedIncident ? (
        <div
          className="fixed inset-0 z-50 bg-black/45 flex justify-end"
          onClick={() => {
            setSelectedIncidentId('');
            setSearchParams((prev) => {
              prev.delete('incident');
              return prev;
            });
          }}
        >
          <aside
            role="dialog"
            aria-modal="true"
            aria-label={`Incident ${selectedIncident.incident_id}`}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[520px] h-full bg-surface border-l border-line flex flex-col overflow-hidden"
          >
            <div className="px-5 py-4 border-b border-line flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="font-mono-code text-[15px] font-semibold text-ink">
                  {selectedIncident.incident_id}
                </div>
                <div className="text-[13px] mt-0.5 text-muted">
                  {selectedIncident.category} · {selectedIncident.location_label}
                </div>
              </div>
              <button
                type="button"
                aria-label="Close incident details drawer"
                onClick={() => {
                  setSelectedIncidentId('');
                  setSearchParams((prev) => {
                    prev.delete('incident');
                    return prev;
                  });
                }}
                className="w-8 h-8 rounded-[8px] border border-line bg-raised text-muted hover:text-ink inline-flex items-center justify-center shrink-0 cursor-pointer"
              >
                <X className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <PriorityChip
                    score={selectedIncident.priority_score}
                    band={selectedIncident.priority_band}
                    factors={selectedIncident.priority_factors}
                  />
                  <StatusChip label={selectedIncident.status} />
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

              <div className="rounded-[12px] p-3 text-[12px] flex flex-col gap-1 bg-raised border border-line">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    Zero Silent Drops Ledger
                  </span>
                  <span className="font-mono-code tabular-nums text-muted">
                    {selectedIncident.unique_reporters} unique reporters
                  </span>
                </div>
                <span className="text-muted">
                  Every citizen retains an independent GRV ticket ID and localized status notifications while one consolidated work order ({selectedIncident.work_order_id ?? 'pending'}) is dispatched.
                </span>
              </div>

              <div className="flex items-center justify-between">
                <h3 className="text-[14px] font-semibold text-ink">
                  {trMembersTitle}
                </h3>
                <span className="font-mono-code text-[12px] tabular-nums text-muted">
                  {selectedIncident.members.length} linked
                </span>
              </div>

              {detailQuery.isFetching && selectedIncident.members.length === 0 ? (
                <SkeletonCard lines={3} />
              ) : selectedIncident.members.length === 0 ? (
                <div className="rounded-[10px] border border-line bg-raised p-4 text-[13px] text-muted flex flex-col items-center gap-2 text-center">
                  <Users className="w-5 h-5" strokeWidth={1.75} />
                  <span>
                    Root ticket: {selectedIncident.root_ticket_id ?? '—'} (no additional linked tickets loaded).
                  </span>
                </div>
              ) : (
                <ul className="flex flex-col gap-2.5">
                  {selectedIncident.members.map((m) => (
                    <li
                      key={m.ticket_id}
                      className="rounded-[12px] p-3 flex flex-col gap-2 bg-raised border border-line"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Link
                          to={`/cmd/cases/${encodeURIComponent(m.ticket_id)}`}
                          className="font-mono-code text-[13px] font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4 hover:opacity-80"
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

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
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

              <div className="pt-2 border-t border-line flex flex-col gap-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[14px] font-semibold text-ink">
                    <Tr text="Timeline & Notifications" />
                  </h3>
                  <span className="font-mono-code text-[11.5px] tabular-nums text-muted">
                    {ledgerQuery.data?.length ?? 0} <Tr text="events" />
                  </span>
                </div>
                {(selectedIncident.first_reported_at || selectedIncident.last_reported_at) ? (
                  <div className="rounded-[10px] border border-line bg-raised px-3 py-2 text-[12px] flex flex-wrap items-center justify-between gap-2 text-muted">
                    {selectedIncident.first_reported_at ? (
                      <span>
                        <Tr text="First reported" />: <strong className="text-ink">{formatIstShort(selectedIncident.first_reported_at)}</strong>
                      </span>
                    ) : null}
                    {selectedIncident.last_reported_at ? (
                      <span>
                        <Tr text="Last reported" />: <strong className="text-ink">{formatIstShort(selectedIncident.last_reported_at)}</strong>
                      </span>
                    ) : null}
                  </div>
                ) : null}
                {ledgerQuery.isLoading ? (
                  <SkeletonCard lines={2} />
                ) : ledgerQuery.error ? (
                  <ErrorBanner
                    message={getApiErrorMessage(ledgerQuery.error, 'Unable to load notification ledger')}
                    onRetry={() => void ledgerQuery.refetch()}
                  />
                ) : (ledgerQuery.data ?? []).length === 0 ? (
                  <p className="text-[12px] text-muted">
                    <Tr text="No notification deliveries recorded for this incident yet." />
                  </p>
                ) : (
                  <ul className="flex flex-col gap-2">
                    {(ledgerQuery.data ?? []).slice(0, 12).map((entry) => (
                      <li
                        key={entry.ledger_id}
                        className="rounded-[10px] border border-line bg-raised px-3 py-2 text-[12px] flex flex-col gap-1"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-ink">
                            {entry.event} · {entry.channel}
                          </span>
                          <StatusChip label={entry.status} />
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-muted">
                          <span className="font-mono-code">{entry.ticket_id}</span>
                          <span>Attempts: {entry.attempts}</span>
                          {entry.created_at ? <span>{formatIstShort(entry.created_at)}</span> : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </aside>
        </div>
      ) : null}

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
        </>
      )}
    </div>
  );
};
