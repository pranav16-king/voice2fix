import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { GitBranch, Save, Users } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient, getApiErrorMessage } from '../../api/client';
import type { Department } from '../../api/types';
import { Button, Card, Input, Select } from '../../components/ui/Primitives';

type HierarchyRole = 'department' | 'officer' | 'supervisor' | 'sensitive_cell' | 'admin';
interface HierarchyLevel { label: string; role: HierarchyRole; user_ids: string[]; response_hours: number }
interface OfficerRow {
  user_id: string; name: string; availability: 'AVAILABLE' | 'BUSY' | 'OFF_DUTY' | 'LEAVE';
  active_task_count: number | null; max_active_tasks: number; skill_category_ids: string[]; jurisdiction_ids: string[];
}
interface RoutingDraft {
  availability: OfficerRow['availability']; max_active_tasks: string; skills: string; jurisdictions: string;
}

export const OfficerHierarchyPanel: React.FC<{ departments: Department[] }> = ({ departments }) => {
  const client = useQueryClient();
  const [departmentId, setDepartmentId] = useState('');
  const [levels, setLevels] = useState<HierarchyLevel[]>([]);
  const [drafts, setDrafts] = useState<Record<string, RoutingDraft>>({});
  useEffect(() => {
    if (!departmentId && departments.length) setDepartmentId(departments[0].department_id);
  }, [departmentId, departments]);

  const hierarchy = useQuery({
    queryKey: ['department-hierarchy', departmentId],
    enabled: Boolean(departmentId),
    queryFn: async () => (await apiClient.get<{ version: number; levels: HierarchyLevel[] }>(`/departments/${encodeURIComponent(departmentId)}/hierarchy`)).data,
  });
  const officers = useQuery({
    queryKey: ['routing-officers', departmentId],
    enabled: Boolean(departmentId),
    queryFn: async () => (await apiClient.get<{ officers: OfficerRow[] }>(`/tasks/officers?department_id=${encodeURIComponent(departmentId)}`)).data.officers,
  });
  useEffect(() => {
    if (hierarchy.data?.levels) setLevels(hierarchy.data.levels);
  }, [hierarchy.data]);
  useEffect(() => {
    if (!officers.data) return;
    setDrafts((previous) => Object.fromEntries(officers.data.map((officer) => [officer.user_id, previous[officer.user_id] ?? {
      availability: officer.availability,
      max_active_tasks: String(officer.max_active_tasks),
      skills: officer.skill_category_ids.join(', '),
      jurisdictions: officer.jurisdiction_ids.join(', '),
    }])));
  }, [officers.data]);

  const saveHierarchy = useMutation({
    mutationFn: async () => apiClient.put(`/admin/departments/${encodeURIComponent(departmentId)}/hierarchy`, { levels }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['department-hierarchy', departmentId] });
      toast.success('Hierarchy version saved');
    },
    onError: (error) => toast.error(getApiErrorMessage(error, 'Could not save hierarchy')),
  });
  const saveProfile = useMutation({
    mutationFn: async ({ userId, draft }: { userId: string; draft: RoutingDraft }) => apiClient.put(`/admin/officers/${encodeURIComponent(userId)}/routing-profile`, {
      availability: draft.availability,
      max_active_tasks: Number(draft.max_active_tasks),
      skill_category_ids: draft.skills.split(',').map((item) => item.trim()).filter(Boolean),
      jurisdiction_ids: draft.jurisdictions.split(',').map((item) => item.trim()).filter(Boolean),
    }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['routing-officers', departmentId] });
      toast.success('Officer routing profile saved');
    },
    onError: (error) => toast.error(getApiErrorMessage(error, 'Could not save officer profile')),
  });

  const patchLevel = (index: number, changes: Partial<HierarchyLevel>) => setLevels((current) => current.map((level, row) => row === index ? { ...level, ...changes } : level));
  const patchDraft = (userId: string, changes: Partial<RoutingDraft>) => setDrafts((current) => {
    const existing = current[userId] ?? { availability: 'AVAILABLE', max_active_tasks: '8', skills: '', jurisdictions: '' };
    return { ...current, [userId]: { ...existing, ...changes } };
  });

  return (
    <section className="flex flex-col gap-4" aria-label="Officer availability and hierarchy settings">
      <Card padding="sm" className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-[240px]"><Select label="Department" value={departmentId} onChange={(event) => setDepartmentId(event.target.value)}>
          {departments.map((row) => <option key={row.department_id} value={row.department_id}>{row.department_name}</option>)}
        </Select></div>
        <div className="text-sm text-muted">Saving creates a new hierarchy version; existing cases retain their recorded policy.</div>
      </Card>

      <Card padding="md" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2"><h2 className="m-0 flex items-center gap-2 text-base font-semibold"><GitBranch className="h-4 w-4" aria-hidden="true" /> Escalation hierarchy v{hierarchy.data?.version ?? 0}</h2>
          <Button size="sm" loading={saveHierarchy.isPending} onClick={() => saveHierarchy.mutate()} icon={<Save className="h-4 w-4" aria-hidden="true" />}>Save version</Button></div>
        {hierarchy.isError && <p role="alert" className="m-0 text-sm text-block">{getApiErrorMessage(hierarchy.error, 'Could not load hierarchy')}</p>}
        {levels.map((level, index) => <div key={index} className="grid gap-2 rounded-lg border border-line p-3 md:grid-cols-[1fr_1fr_1fr_120px_auto]">
          <Input label={`Level ${index + 1} label`} value={level.label} onChange={(event) => patchLevel(index, { label: event.target.value })} />
          <Select label="Eligible role" value={level.role} onChange={(event) => patchLevel(index, { role: event.target.value as HierarchyRole })}>
            <option value="department">Department officer</option><option value="officer">Officer</option><option value="supervisor">Supervisor</option><option value="sensitive_cell">Sensitive cell</option><option value="admin">Administrator</option>
          </Select>
          <Input label="Explicit user IDs (comma separated)" value={level.user_ids.join(', ')} onChange={(event) => patchLevel(index, { user_ids: event.target.value.split(',').map((value) => value.trim()).filter(Boolean) })} />
          <Input label="Response hours" type="number" min="1" max="720" value={String(level.response_hours)} onChange={(event) => patchLevel(index, { response_hours: Number(event.target.value) })} />
          <Button variant="ghost" size="sm" onClick={() => setLevels((current) => current.filter((_, row) => row !== index))}>Remove</Button>
        </div>)}
        <div className="flex flex-wrap gap-2"><Button variant="secondary" size="sm" onClick={() => setLevels((current) => [...current, { label: `Level ${current.length + 1}`, role: 'supervisor', user_ids: [], response_hours: 24 }])}>Add level</Button>
          <span className="self-center text-xs text-muted">A level without a user ID selects an active matching role. The final missed level requests human intervention.</span></div>
      </Card>

      <Card padding="md" className="flex flex-col gap-3">
        <h2 className="m-0 flex items-center gap-2 text-base font-semibold"><Users className="h-4 w-4" aria-hidden="true" /> Availability and assignment capacity</h2>
        {officers.isError && <p role="alert" className="m-0 text-sm text-block">{getApiErrorMessage(officers.error, 'Could not load department officers')}</p>}
        {officers.isLoading ? <p className="m-0 text-sm text-muted">Loading officers…</p> : !officers.isError && (officers.data ?? []).length === 0 ? <p className="m-0 text-sm text-muted">No active department officer accounts found.</p> : (officers.data ?? []).map((officer) => {
          const draft = drafts[officer.user_id] ?? { availability: officer.availability, max_active_tasks: String(officer.max_active_tasks), skills: '', jurisdictions: '' };
          return <div key={officer.user_id} className="grid gap-2 rounded-lg border border-line p-3 md:grid-cols-[1fr_150px_120px_1fr_1fr_auto]">
            <div className="self-end pb-2"><strong>{officer.name}</strong><div className="text-xs text-muted">{officer.user_id} · {officer.active_task_count ?? 0} active tasks</div></div>
            <Select label="Availability" value={draft.availability} onChange={(event) => patchDraft(officer.user_id, { availability: event.target.value as RoutingDraft['availability'] })}>
              <option value="AVAILABLE">Available</option><option value="BUSY">Busy</option><option value="OFF_DUTY">Off duty</option><option value="LEAVE">Leave</option>
            </Select>
            <Input label="Capacity" type="number" min="1" max="100" value={draft.max_active_tasks} onChange={(event) => patchDraft(officer.user_id, { max_active_tasks: event.target.value })} />
            <Input label="Category IDs" value={draft.skills} onChange={(event) => patchDraft(officer.user_id, { skills: event.target.value })} placeholder="Empty means any category" />
            <Input label="Ward / locality IDs" value={draft.jurisdictions} onChange={(event) => patchDraft(officer.user_id, { jurisdictions: event.target.value })} placeholder="Empty means any jurisdiction" />
            <Button size="sm" variant="secondary" onClick={() => saveProfile.mutate({ userId: officer.user_id, draft })} loading={saveProfile.isPending}>Save</Button>
          </div>;
        })}
      </Card>
    </section>
  );
};
