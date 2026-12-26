import React, { useMemo, useState } from 'react';
import { useAuthStore } from '../../store/auth';
import { TaxonomyReview } from './TaxonomyReview';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Building2,
  Database,
  Download,
  FileSpreadsheet,
  History,
  Lock,
  Mail,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  createDirectoryDepartment,
  fetchAssetsManifest,
  fetchDirectoryDepartments,
  fetchMasterCategories,
  searchGrievanceHistory,
  updateDirectoryDepartmentEmail,
} from '../../api/commandCentre';
import { apiClient, getApiErrorMessage } from '../../api/client';
import type { CreateDepartmentPayload, Department } from '../../api/types';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { formatIstShort } from '../../utils/formatters';
import { EmptyState, ErrorBanner, PageHeader } from '../../components/cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  Modal,
  Select,
  SkeletonCard,
  StatusChip,
} from '../../components/ui/Primitives';

type AssetsTab = 'departments' | 'categories' | 'history' | 'manifests' | 'intake';

export const DepartmentsAssetsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const intakeLabel = useTr('Intake rules');
  const [activeTab, setActiveTab] = useState<AssetsTab>('departments');

  // Add Department Modal State
  const [addDeptOpen, setAddDeptOpen] = useState(false);
  const [deptName, setDeptName] = useState('');
  const [serviceScope, setServiceScope] = useState('');
  const [jurisdictionMapping, setJurisdictionMapping] = useState('Nanded; Ardhapur; Mudkhed');
  const [contactEmail, setContactEmail] = useState('');
  const [deptPassword, setDeptPassword] = useState('');
  const [includeCategory, setIncludeCategory] = useState(false);
  const [catName, setCatName] = useState('');
  const [subcatName, setSubcatName] = useState('');
  const [catSlaDays, setCatSlaDays] = useState('5');
  const [catSensitive, setCatSensitive] = useState(false);
  const [catIdentityHiding, setCatIdentityHiding] = useState(false);
  const [catPriority, setCatPriority] = useState('MEDIUM');

  // Change Dept Email Modal State
  const [emailEditDept, setEmailEditDept] = useState<Department | null>(null);
  const [newDeptEmail, setNewDeptEmail] = useState('');

  // History Browser State
  const [historyQueryText, setHistoryQueryText] = useState('');
  const [historySearchCommitted, setHistorySearchCommitted] = useState('');
  const [historyCategoryFilter, setHistoryCategoryFilter] = useState('');
  const [historyOffset, setHistoryOffset] = useState(0);

  // Category filter
  const [onlySensitiveCats, setOnlySensitiveCats] = useState(false);
  const [exportingCsv, setExportingCsv] = useState(false);

  const handleExportCategoriesCsv = async () => {
    setExportingCsv(true);
    try {
      const { data } = await apiClient.get<Blob>('/master/categories?format=csv', {
        responseType: 'blob',
      });
      const blob =
        data instanceof Blob
          ? data
          : new Blob([data as BlobPart], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'category_master.csv';
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast.success('Exported category_master.csv');
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to export category master CSV'));
    } finally {
      setExportingCsv(false);
    }
  };

  const trTitle = useTr('Departments & Assets');
  const trSub = useTr('Department directory provisioning, Category Master source of truth, and historical archive');
  const trAddDept = useTr('Add New Department');
  const trChangeEmail = useTr('Change Dept Email');
  const trTabDepts = useTr('Department Directory');
  const trTabCats = useTr('Category Master');
  const trTabHist = useTr('Grievance History');
  const trTabAssets = useTr('Data Assets');

  const deptsQuery = useQuery({
    queryKey: ['cmd', 'directory-departments'],
    queryFn: () => fetchDirectoryDepartments(true),
    staleTime: 30_000,
    retry: 1,
  });

  const catsQuery = useQuery({
    queryKey: ['cmd', 'master-categories'],
    queryFn: () => fetchMasterCategories(),
    staleTime: 60_000,
    retry: 1,
  });

  const assetsQuery = useQuery({
    queryKey: ['cmd', 'assets-manifest'],
    queryFn: () => fetchAssetsManifest(),
    staleTime: 60_000,
    retry: 1,
  });

  const historyQuery = useQuery({
    queryKey: ['cmd', 'history-search', historySearchCommitted, historyCategoryFilter, historyOffset],
    queryFn: () =>
      searchGrievanceHistory({
        q: historySearchCommitted || undefined,
        category: historyCategoryFilter || undefined,
        limit: 20,
        offset: historyOffset,
      }),
    staleTime: 20_000,
    retry: 1,
  });

  const createDeptMutation = useMutation({
    mutationFn: (payload: CreateDepartmentPayload) => createDirectoryDepartment(payload),
    onSuccess: (res) => {
      toast.success(
        `Department ${res.department.department_name} (${res.department.department_id}) created; welcome email dispatched via Brevo`,
      );
      setAddDeptOpen(false);
      setDeptName('');
      setServiceScope('');
      setContactEmail('');
      setDeptPassword('');
      setIncludeCategory(false);
      setCatName('');
      setSubcatName('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'directory-departments'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'master-categories'] });
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'assets-manifest'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Failed to create department'));
    },
  });

  const updateEmailMutation = useMutation({
    mutationFn: ({ deptId, email }: { deptId: string; email: string }) =>
      updateDirectoryDepartmentEmail(deptId, email),
    onSuccess: (res) => {
      toast.success(`Updated ${res.department.department_id} contact email to ${res.department.contact_email}`);
      setEmailEditDept(null);
      setNewDeptEmail('');
      void queryClient.invalidateQueries({ queryKey: ['cmd', 'directory-departments'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Failed to update department email'));
    },
  });

  const importDatasetsMutation = useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<{
        departments?: number;
        categories?: number;
        grievance_history?: number;
      }>('/rag/index/seed', {});
      return data;
    },
    onSuccess: (res) => {
      toast.success(
        `Imported ${res.departments ?? 0} departments, ${res.categories ?? 0} categories, ${res.grievance_history ?? 0} historical cases`,
      );
      void queryClient.invalidateQueries({ queryKey: ['cmd'] });
    },
    onError: (err) => toast.error(getApiErrorMessage(err, 'Failed to import datasets')),
  });

  const departments = deptsQuery.data ?? [];
  const [directorySearch, setDirectorySearch] = useState('');
  const matchingDepartments = departments.filter(d =>
    [d.department_id, d.department_name, d.jurisdiction_mapping, d.service_scope]
      .join(' ').toLowerCase().includes(directorySearch.toLowerCase().trim()));
  const categories = catsQuery.data ?? [];
  const assets = assetsQuery.data;
  const historyRes = historyQuery.data;

  const filteredCategories = useMemo(() => {
    if (!onlySensitiveCats) return categories;
    return categories.filter((c) => c.sensitive || c.identity_hiding);
  }, [categories, onlySensitiveCats]);

  const distinctCategoryNames = useMemo(() => {
    const s = new Set<string>();
    categories.forEach((c) => s.add(c.category));
    return Array.from(s).sort();
  }, [categories]);

  const handleCreateDeptSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const jurisdictions = jurisdictionMapping
      .split(/[;,]/)
      .map((s) => s.trim())
      .filter(Boolean);

    const payload: CreateDepartmentPayload = {
      department_name: deptName.trim(),
      service_scope: serviceScope.trim(),
      jurisdiction_type: jurisdictions.length >= 10 ? 'District-wide' : 'Taluka-specific',
      jurisdictions: jurisdictions.length > 0 ? jurisdictions : ['Nanded'],
      contact_email: contactEmail.trim(),
      initial_password: deptPassword.trim() || undefined,
    };

    if (includeCategory && catName.trim() && subcatName.trim()) {
      payload.default_category = {
        category: catName.trim(),
        subcategory: subcatName.trim(),
        sla_days: Math.max(1, Number(catSlaDays) || 5),
        sensitive: catSensitive,
        identity_hiding: catIdentityHiding,
        default_priority: catPriority,
      };
    }

    createDeptMutation.mutate(payload);
  };

  const anyError = deptsQuery.error || catsQuery.error || assetsQuery.error;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={trTitle}
        subtitle={trSub}
        actions={
          <>
            <Button
              size="sm"
              onClick={() => setAddDeptOpen(true)}
              icon={<Plus className="w-4 h-4" strokeWidth={1.75} />}
            >
              {trAddDept}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.75} />}
            >
              <Tr text="Refresh" />
            </Button>
          </>
        }
      />

      {anyError ? (
        <ErrorBanner
          message={getApiErrorMessage(anyError, 'Unable to load departments and assets')}
          onRetry={() => void queryClient.invalidateQueries({ queryKey: ['cmd'] })}
        />
      ) : null}

      {/* Tabs */}
      <div className="flex flex-wrap items-center gap-2" role="tablist">
        {(
          [
            { id: 'departments', label: trTabDepts, count: departments.length, Icon: Building2 },
            { id: 'categories', label: trTabCats, count: categories.length, Icon: FileSpreadsheet },
            ...(isAdmin ? [{ id: 'intake', label: intakeLabel, count: categories.length, Icon: ShieldAlert }] : []),
            { id: 'history', label: trTabHist, count: assets?.live_counts.grievance_history ?? historyRes?.total ?? 0, Icon: History },
            { id: 'manifests', label: trTabAssets, count: assets?.assets.length ?? 0, Icon: Database },
          ] as Array<{ id: AssetsTab; label: string; count: number; Icon: typeof Building2 }>
        ).map(({ id, label, count, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(id)}
              className={`h-9 px-3.5 rounded-[10px] inline-flex items-center gap-2 text-[13px] font-semibold cursor-pointer border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                active
                  ? 'bg-accent text-on-accent border-accent'
                  : 'bg-surface text-muted border-line hover:bg-raised hover:text-ink'
              }`}
            >
              <Icon className="w-4 h-4" strokeWidth={1.75} />
              <span>{label}</span>
              <span
                className={`font-mono-code text-[11px] px-1.5 py-0.5 rounded-[6px] tabular-nums ${
                  active ? 'bg-surface/20 text-on-accent' : 'bg-raised text-ink'
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {isAdmin && activeTab === 'intake' && <TaxonomyReview />}

      {/* 1. Department Directory */}
      {activeTab === 'departments' && (
        <Card padding="none" className="overflow-hidden">
          <div className="px-4 py-3 border-b border-line flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[15px] font-semibold text-ink">
              {trTabDepts}
            </h2>
            <span className="font-mono-code text-[12px] tabular-nums text-muted">
              {matchingDepartments.length} / {departments.length}
            </span>
            <div className="w-full sm:w-72"><Input aria-label="Search departments" placeholder="Search departments or talukas" value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)}/></div>
          </div>

          <div
            role="status"
            className="px-4 py-2.5 border-b border-line bg-ask-bg/60 flex flex-wrap items-center gap-2 text-[12px] text-ink"
          >
            <StatusChip label="Synthetic Archive · Non-real contacts" tone="warning" />
            <span className="text-muted">
              <Tr text="Seeded directory contacts and mock webhooks are non-production placeholders unless updated by an administrator." />
            </span>
          </div>

          {deptsQuery.isLoading ? (
            <div className="p-4">
              <SkeletonCard lines={5} />
            </div>
          ) : departments.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={<Building2 className="w-6 h-6" strokeWidth={1.75} />}
                title="No departments found"
                description="Create a new department or run dataset seeding."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead className="sticky top-0 z-10 bg-raised">
                  <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                    <th className="px-4">ID</th>
                    <th className="px-4"><Tr text="Department & Scope" /></th>
                    <th className="px-4"><Tr text="Jurisdiction" /></th>
                    <th className="px-4"><Tr text="Department contact email" /></th>
                    <th className="px-4"><Tr text="Actions" /></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {!matchingDepartments.length && <tr><td className="p-4" colSpan={5}><Tr text="No departments match this search"/></td></tr>}
                  {matchingDepartments.map((d) => (
                    <tr key={d.department_id} className="hover:bg-raised transition-colors">
                      <td className="px-4 py-3 font-mono-code text-[12px] font-semibold whitespace-nowrap text-ink">
                        {d.department_id}
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-[13px] font-semibold text-ink">
                          {d.department_name}
                        </div>
                        <div className="text-[12px] line-clamp-2 max-w-[320px] text-muted">
                          {d.service_scope}
                        </div>
                      </td>
                      <td className="px-4 py-3 max-w-[240px]">
                        <div className="text-[12px] font-semibold text-ink">
                          {d.jurisdiction_type}
                        </div>
                        <div className="text-[11px] line-clamp-2 text-muted">
                          {d.jurisdiction_mapping}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-mono-code text-[12px] text-ink">
                          {d.contact_email}
                        </div>
                        <div className="text-[11px] text-muted">
                          {d.contact_channel}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            setEmailEditDept(d);
                            setNewDeptEmail(d.contact_email);
                          }}
                          icon={<Mail className="w-3.5 h-3.5" strokeWidth={1.75} />}
                        >
                          {trChangeEmail}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* 2. Category Master Viewer */}
      {activeTab === 'categories' && (
        <Card padding="none" className="overflow-hidden">
          <div className="px-4 py-3 border-b border-line flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[15px] font-semibold text-ink">
                {trTabCats} (Read-only Source of Truth)
              </h2>
              <p className="text-[12px] text-muted">
                Sensitive and Identity-Hiding rules enforced deterministically by Policy Agent 2
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex items-center gap-2 text-[12px] font-semibold cursor-pointer px-2.5 h-8 rounded-[8px] bg-raised border border-line text-ink hover:bg-surface">
                <input
                  type="checkbox"
                  checked={onlySensitiveCats}
                  onChange={(e) => setOnlySensitiveCats(e.target.checked)}
                  className="w-4 h-4 accent-accent"
                />
                <span>Sensitive / Identity-Hiding only</span>
              </label>
              <Button
                variant="secondary"
                size="sm"
                loading={exportingCsv}
                onClick={() => void handleExportCategoriesCsv()}
                icon={<Download className="w-3.5 h-3.5" strokeWidth={1.75} />}
              >
                Export CSV
              </Button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-raised">
                <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                  <th className="px-4">ID</th>
                  <th className="px-4">Category & Subcategory</th>
                  <th className="px-4">Department</th>
                  <th className="px-4">SLA</th>
                  <th className="px-4">Flags</th>
                  <th className="px-4">Auto-Resolve</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {filteredCategories.map((cat) => {
                  const isRestricted = cat.sensitive || cat.identity_hiding;
                  return (
                    <tr
                      key={cat.category_id}
                      className={isRestricted ? 'bg-block-bg/40 hover:bg-block-bg/60' : 'hover:bg-raised transition-colors'}
                    >
                      <td className="px-4 py-3 font-mono-code text-[12px] font-semibold whitespace-nowrap text-ink">
                        {cat.category_id}
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-[13px] font-semibold text-ink">
                          {cat.category}
                        </div>
                        <div className="text-[12px] text-muted">
                          {cat.subcategory}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-[12px] text-ink">
                        {cat.responsible_department} ({cat.responsible_department_id})
                      </td>
                      <td className="px-4 py-3 font-mono-code text-[12px] tabular-nums whitespace-nowrap text-ink">
                        {cat.sla_days}d
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex flex-wrap gap-1.5">
                          {cat.sensitive ? (
                            <StatusChip
                              label="Sensitive"
                              tone="danger"
                              icon={<Lock className="w-3 h-3" strokeWidth={1.75} />}
                            />
                          ) : null}
                          {cat.identity_hiding ? (
                            <StatusChip
                              label="Identity-Hiding"
                              tone="warning"
                              icon={<ShieldAlert className="w-3 h-3" strokeWidth={1.75} />}
                            />
                          ) : null}
                          {!isRestricted ? (
                            <span className="text-[12px] text-muted">
                              Standard
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <StatusChip
                          label={cat.auto_resolution_allowed ? 'ALLOWED' : 'BLOCKED'}
                          tone={cat.auto_resolution_allowed ? 'success' : 'danger'}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* 3. Mock Grievance History Search Browser (800 records) */}
      {activeTab === 'history' && (
        <div className="flex flex-col gap-4">
          <Card padding="sm">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setHistoryOffset(0);
                setHistorySearchCommitted(historyQueryText);
              }}
              className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
            >
              <div className="md:col-span-6">
                <Input
                  label="Semantic / keyword search across historical archive"
                  value={historyQueryText}
                  onChange={(e) => setHistoryQueryText(e.target.value)}
                  placeholder="Pipeline leakage, Vishnupuri, pothole..."
                  leftIcon={<Search className="w-4 h-4" strokeWidth={1.75} />}
                />
              </div>
              <div className="md:col-span-4">
                <Select
                  label="Category filter"
                  value={historyCategoryFilter}
                  onChange={(e) => {
                    setHistoryOffset(0);
                    setHistoryCategoryFilter(e.target.value);
                  }}
                >
                  <option value="">All categories</option>
                  {distinctCategoryNames.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="md:col-span-2">
                <Button type="submit" className="w-full">
                  Search
                </Button>
              </div>
            </form>
          </Card>

          <Card padding="none" className="overflow-hidden">
            <div className="px-4 py-3 border-b border-line flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
              <span className="font-semibold text-ink">
                Historical Archive Records ({historyRes?.total ?? 0})
              </span>
              <span className="font-mono-code">Engine: {historyRes?.mode ?? 'mongodb_atlas'}</span>
            </div>

            <div
              role="status"
              className="px-4 py-2.5 border-b border-line bg-ask-bg/60 flex flex-wrap items-center gap-2 text-[12px] text-ink"
            >
              <StatusChip label="Synthetic Archive · Non-real contacts" tone="warning" />
              <span className="text-muted">
                <Tr text="Historical grievance archive records are synthetic/seeded reference data with non-real contacts." />
              </span>
            </div>

            {historyQuery.isLoading ? (
              <div className="p-4">
                <SkeletonCard lines={5} />
              </div>
            ) : (historyRes?.results ?? []).length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={<History className="w-6 h-6" strokeWidth={1.75} />}
                  title="No historical records matched"
                  description="Try clearing filters or using broader keywords."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left">
                  <thead className="sticky top-0 z-10 bg-raised">
                    <tr className="h-9 bg-raised text-muted border-b border-line text-[12px] font-semibold">
                      <th className="px-4">Case ID</th>
                      <th className="px-4">Complaint & Resolution</th>
                      <th className="px-4">Taluka / Locality</th>
                      <th className="px-4">Duration vs SLA</th>
                      <th className="px-4">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {(historyRes?.results ?? []).map((h) => (
                      <tr key={h.grievance_id} className="hover:bg-raised/60 transition-colors">
                        <td className="px-4 py-3 whitespace-nowrap font-mono-code text-[12px] font-semibold text-ink">
                          {h.grievance_id}
                          {h.similarity_score !== undefined ? (
                            <div className="text-[11px] text-muted">
                              Sim: {h.similarity_score.toFixed(2)}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 max-w-[380px]">
                          <div className="text-[12px] font-semibold text-muted">
                            {h.category} · {h.subcategory}
                          </div>
                          <p className="text-[13px] line-clamp-2 mt-0.5 text-ink">
                            {h.complaint_text}
                          </p>
                          {h.resolution_text ? (
                            <p className="text-[12px] line-clamp-1 mt-1 text-muted">
                              Resolution: {h.resolution_text}
                            </p>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 text-[12px] whitespace-nowrap">
                          <div className="text-ink">{h.broad_location_taluka}</div>
                          <div className="text-muted">{h.broad_location_locality}</div>
                        </td>
                        <td className="px-4 py-3 font-mono-code text-[12px] tabular-nums whitespace-nowrap text-ink">
                          {h.resolution_days ?? '—'}d / {h.sla_days}d
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <StatusChip label={h.breached ? 'BREACHED' : h.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {!historySearchCommitted && (historyRes?.total ?? 0) > 20 ? (
              <div className="px-4 py-3 border-t border-line flex items-center justify-between text-[12px]">
                <span className="tabular-nums text-muted">
                  Offset {historyOffset} · 20 per page
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={historyOffset === 0}
                    onClick={() => setHistoryOffset((v) => Math.max(0, v - 20))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={historyOffset + 20 >= (historyRes?.total ?? 0)}
                    onClick={() => setHistoryOffset((v) => v + 20)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            ) : null}
          </Card>
        </div>
      )}

      {/* 4. Data Asset Manifests & Vector Store */}
      {activeTab === 'manifests' && (
        <div className="flex flex-col gap-4">
          <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-[13px] text-muted">
              <Tr text="Load official CSV datasets (departments, category master, historical archive, and Qdrant index) when starting from an empty schema." />
            </div>
            <Button
              size="sm"
              variant="primary"
              loading={importDatasetsMutation.isPending}
              onClick={() => importDatasetsMutation.mutate()}
              icon={<Database className="w-4 h-4" strokeWidth={1.75} />}
            >
              <Tr text="Import Official CSV Datasets" />
            </Button>
          </Card>

          {assets ? (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {assets.assets.map((a) => (
                <Card key={a.asset_name} className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[15px] font-semibold text-ink">
                      {a.asset_name}
                    </span>
                    <StatusChip label={`${a.row_count} rows`} tone="neutral" />
                  </div>
                  <div className="font-mono-code text-[12px] text-muted">
                    {a.filename} · v{a.master_version}
                  </div>
                  <div className="rounded-[8px] p-2.5 font-mono-code text-[11px] break-all bg-raised border border-line text-muted">
                    SHA-256: {a.sha256}
                  </div>
                  <div className="text-[11px] text-muted">
                    Loaded: {formatIstShort(a.loaded_at)}
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <SkeletonCard lines={4} />
          )}

          {assets?.vector_store ? (
            <Card>
              <h3 className="text-[15px] font-semibold mb-2 text-ink">
                Qdrant Vector Index Status
              </h3>
              <pre className="rounded-[10px] p-3 text-[12px] font-mono-code overflow-x-auto bg-raised border border-line text-muted">
                {JSON.stringify({ live_counts: assets.live_counts, vector_store: assets.vector_store }, null, 2)}
              </pre>
            </Card>
          ) : null}
        </div>
      )}

      {/* Add New Department Modal */}
      <Modal
        open={addDeptOpen}
        onClose={() => setAddDeptOpen(false)}
        title={trAddDept}
        subtitle="Creates Department Directory row, department officer login, optional Category Master entry, and dispatches Brevo setup email"
        size="lg"
      >
        <form onSubmit={handleCreateDeptSubmit} className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Department name"
              value={deptName}
              onChange={(e) => setDeptName(e.target.value)}
              required
              placeholder="Solar & Renewable Energy Department"
            />
            <Input
              label="Contact email"
              type="email"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              required
              placeholder="solar.dept@example.org"
            />
          </div>

          <Input
            label="Service scope"
            value={serviceScope}
            onChange={(e) => setServiceScope(e.target.value)}
            required
            placeholder="Solar streetlights, rural microgrids, rooftop panels"
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Jurisdiction mapping"
              value={jurisdictionMapping}
              onChange={(e) => setJurisdictionMapping(e.target.value)}
              hint="Semicolon or comma separated talukas"
              placeholder="Nanded; Ardhapur; Mudkhed"
            />
            <Input
              label="Department login password"
              type="password"
              value={deptPassword}
              onChange={(e) => setDeptPassword(e.target.value)}
              minLength={8}
              required
              placeholder="Minimum 8 characters"
            />
          </div>

          <label className="flex items-center gap-2 text-[13px] font-semibold cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={includeCategory}
              onChange={(e) => setIncludeCategory(e.target.checked)}
              className="w-4 h-4 accent-accent"
            />
            <span className="text-ink">Also create default Category Master entry</span>
          </label>

          {includeCategory ? (
            <div className="rounded-[12px] p-4 flex flex-col gap-3 bg-raised border border-line">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Input
                  label="Category"
                  value={catName}
                  onChange={(e) => setCatName(e.target.value)}
                  required={includeCategory}
                  placeholder="Renewable Infrastructure"
                />
                <Input
                  label="Subcategory"
                  value={subcatName}
                  onChange={(e) => setSubcatName(e.target.value)}
                  required={includeCategory}
                  placeholder="Solar Streetlight Fault"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Input
                  label="SLA days"
                  type="number"
                  min={1}
                  max={90}
                  value={catSlaDays}
                  onChange={(e) => setCatSlaDays(e.target.value)}
                />
                <Select
                  label="Default priority"
                  value={catPriority}
                  onChange={(e) => setCatPriority(e.target.value)}
                >
                  <option value="LOW">LOW</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                  <option value="CRITICAL">CRITICAL</option>
                </Select>
              </div>
              <div className="flex flex-wrap gap-4 pt-1">
                <label className="inline-flex items-center gap-2 text-[12px] cursor-pointer text-ink">
                  <input
                    type="checkbox"
                    checked={catSensitive}
                    onChange={(e) => setCatSensitive(e.target.checked)}
                    className="w-4 h-4 accent-accent"
                  />
                  <span>Sensitive (Rule R-01)</span>
                </label>
                <label className="inline-flex items-center gap-2 text-[12px] cursor-pointer text-ink">
                  <input
                    type="checkbox"
                    checked={catIdentityHiding}
                    onChange={(e) => setCatIdentityHiding(e.target.checked)}
                    className="w-4 h-4 accent-accent"
                  />
                  <span>Identity-Hiding (Rule R-02)</span>
                </label>
              </div>
            </div>
          ) : null}

          <div className="flex items-center justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={() => setAddDeptOpen(false)}>
              <Tr text="Cancel" />
            </Button>
            <Button type="submit" loading={createDeptMutation.isPending}>
              <Tr text="Create Department" />
            </Button>
          </div>
        </form>
      </Modal>

      {/* Inline Change Department Email Modal */}
      <Modal
        open={Boolean(emailEditDept)}
        onClose={() => setEmailEditDept(null)}
        title={trChangeEmail}
        subtitle={emailEditDept ? `${emailEditDept.department_id} · ${emailEditDept.department_name}` : undefined}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!emailEditDept) return;
            updateEmailMutation.mutate({
              deptId: emailEditDept.department_id,
              email: newDeptEmail.trim(),
            });
          }}
          className="flex flex-col gap-4"
        >
          <Input
            label="New department contact email"
            type="email"
            value={newDeptEmail}
            onChange={(e) => setNewDeptEmail(e.target.value)}
            required
          />
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" onClick={() => setEmailEditDept(null)}>
              <Tr text="Cancel" />
            </Button>
            <Button type="submit" loading={updateEmailMutation.isPending}>
              <Tr text="Update Email" />
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
