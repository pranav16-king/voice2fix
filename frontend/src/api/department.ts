import axios from 'axios';
import { apiClient } from './client';
import type { Department, PriorityBand, WorkOrder } from './types';

interface RawDepartmentRecord {
  department_id?: string;
  id?: string;
  department_name?: string;
  name?: string;
  service_scope?: string;
  jurisdiction_type?: string;
  jurisdiction_mapping?: string;
  jurisdiction?: string;
  contact_email?: string;
  email?: string;
  contact_channel?: string;
  mock_webhook_id?: string;
  is_real_contact?: boolean | string;
  notes?: string;
  active_tickets_count?: number;
  open_workorders_count?: number;
}

function normalizeDepartment(raw: RawDepartmentRecord): Department {
  return {
    department_id: raw.department_id ?? raw.id ?? '',
    department_name: raw.department_name ?? raw.name ?? 'Department',
    service_scope: raw.service_scope ?? '',
    jurisdiction_type: raw.jurisdiction_type ?? 'District-wide',
    jurisdiction_mapping: raw.jurisdiction_mapping ?? raw.jurisdiction ?? '',
    contact_email: raw.contact_email ?? raw.email ?? '',
    contact_channel: raw.contact_channel ?? 'Email + webhook',
    mock_webhook_id: raw.mock_webhook_id ?? '',
    is_real_contact: raw.is_real_contact,
    notes: raw.notes,
    active_tickets_count: raw.active_tickets_count,
    open_workorders_count: raw.open_workorders_count,
  };
}

function normalizePriorityBand(band: unknown, score: number): PriorityBand {
  const s = typeof band === 'string' ? band.toUpperCase() : '';
  if (s === 'CRITICAL' || s === 'HIGH' || s === 'MEDIUM' || s === 'LOW') return s;
  if (score >= 80) return 'CRITICAL';
  if (score >= 60) return 'HIGH';
  if (score >= 35) return 'MEDIUM';
  return 'LOW';
}

interface RawWorkOrderRecord {
  workorder_id?: string;
  id?: string;
  ticket_id?: string;
  incident_id?: string | null;
  department_id?: string;
  department?: string;
  department_name?: string;
  assignee_id?: string | null;
  assignee_name?: string | null;
  category?: string;
  subcategory?: string;
  summary_en?: string;
  summary?: string;
  description?: string;
  summary_original?: string | null;
  original_lang?: string | null;
  ai_summary_unverified?: boolean;
  location?: string;
  location_name?: string;
  locality?: string | null;
  broad_location_locality?: string | null;
  taluka?: string | null;
  broad_location_taluka?: string | null;
  location_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  urgency?: string | null;
  citizen_pseudonym?: string | null;
  ticket_status?: string | null;
  ticket_created_at?: string | null;
  priority_score?: number;
  priority?: number | { score?: number; band?: string };
  priority_band?: string;
  priority_rationale?: string | null;
  sentiment_label?: string | null;
  sensitive?: boolean;
  identity_hiding?: boolean;
  restricted?: boolean;
  status?: string;
  sla_deadline?: string | null;
  sla_days?: number;
  is_disputed?: boolean;
  disputed?: boolean;
  dispute_reason?: string | null;
  dispute_count?: number;
  before_photo_url?: string | null;
  after_photo_url?: string | null;
  attachments?: WorkOrder['attachments'];
  resolution_note?: string | null;
  ai_photo_check?: WorkOrder['ai_photo_check'];
  created_at?: string;
  updated_at?: string;
  accepted_at?: string | null;
  resolved_at?: string | null;
}

function normalizeWorkOrder(raw: RawWorkOrderRecord): WorkOrder {
  const priorityScore =
    typeof raw.priority_score === 'number'
      ? raw.priority_score
      : typeof raw.priority === 'number'
        ? raw.priority
        : typeof raw.priority === 'object' && typeof raw.priority?.score === 'number'
          ? raw.priority.score
          : 50;

  const rawBand =
    raw.priority_band ??
    (typeof raw.priority === 'object' ? raw.priority?.band : undefined);

  const status = (raw.status ?? 'OPEN').toUpperCase();
  const isDisputed = Boolean(
    raw.is_disputed || raw.disputed || status === 'DISPUTED' || status === 'REOPENED',
  );

  return {
    workorder_id: raw.workorder_id ?? raw.id ?? raw.ticket_id ?? '',
    ticket_id: raw.ticket_id ?? raw.workorder_id ?? raw.id ?? '',
    incident_id: raw.incident_id ?? null,
    department_id: raw.department_id ?? '',
    department_name: raw.department_name ?? raw.department ?? '',
    assignee_id: raw.assignee_id ?? null,
    assignee_name: raw.assignee_name ?? null,
    category: raw.category ?? 'General',
    subcategory: raw.subcategory ?? '',
    summary_en: raw.summary_en ?? raw.summary ?? raw.description ?? 'No summary available',
    summary_original: raw.summary_original ?? null,
    original_lang: raw.original_lang ?? null,
    ai_summary_unverified: raw.ai_summary_unverified ?? true,
    location: (raw.location ?? raw.location_name ?? '').trim(),
    locality: (raw.locality ?? raw.broad_location_locality ?? null) || null,
    taluka: (raw.taluka ?? raw.broad_location_taluka ?? null) || null,
    location_id: raw.location_id ?? null,
    latitude: typeof raw.latitude === 'number' ? raw.latitude : null,
    longitude: typeof raw.longitude === 'number' ? raw.longitude : null,
    urgency: raw.urgency ?? null,
    citizen_pseudonym: raw.citizen_pseudonym ?? null,
    ticket_status: raw.ticket_status ?? null,
    ticket_created_at: raw.ticket_created_at ?? null,
    priority_score: Math.round(priorityScore),
    priority_band: normalizePriorityBand(rawBand, priorityScore),
    priority_rationale: raw.priority_rationale ?? null,
    sentiment_label: raw.sentiment_label ?? null,
    sensitive: Boolean(raw.sensitive),
    identity_hiding: Boolean(raw.identity_hiding),
    restricted: Boolean(raw.restricted),
    status,
    sla_deadline: raw.sla_deadline ?? null,
    sla_days: raw.sla_days,
    is_disputed: isDisputed,
    dispute_reason: raw.dispute_reason ?? null,
    dispute_count: raw.dispute_count ?? (isDisputed ? 1 : 0),
    before_photo_url: raw.before_photo_url ?? null,
    after_photo_url: raw.after_photo_url ?? null,
    attachments: Array.isArray(raw.attachments) ? raw.attachments : [],
    resolution_note: raw.resolution_note ?? null,
    ai_photo_check: raw.ai_photo_check ?? null,
    created_at: raw.created_at ?? new Date().toISOString(),
    updated_at: raw.updated_at,
    accepted_at: raw.accepted_at ?? null,
    resolved_at: raw.resolved_at ?? null,
  };
}

export async function fetchDepartments(): Promise<Department[]> {
  const { data } = await apiClient.get<
    RawDepartmentRecord[] | { departments?: RawDepartmentRecord[]; items?: RawDepartmentRecord[] }
  >('/directory/departments');

  const list = Array.isArray(data)
    ? data
    : data?.departments ?? data?.items ?? [];

  return list.map(normalizeDepartment);
}

export async function updateDepartmentEmail(
  departmentId: string,
  email: string,
): Promise<{ message: string; contact_email: string; verification_sent?: boolean }> {
  const { data } = await apiClient.put<{
    message?: string;
    contact_email?: string;
    email?: string;
    verification_sent?: boolean;
  }>(`/directory/departments/${encodeURIComponent(departmentId)}/email`, { email });

  return {
    message: data?.message ?? 'Department contact email updated and verification dispatched.',
    contact_email: data?.contact_email ?? data?.email ?? email,
    verification_sent: data?.verification_sent ?? true,
  };
}

export async function fetchDepartmentWorkOrders(departmentId?: string): Promise<WorkOrder[]> {
  const params = departmentId ? { department_id: departmentId } : undefined;
  try {
    const { data } = await apiClient.get<
      RawWorkOrderRecord[] | { workorders?: RawWorkOrderRecord[]; items?: RawWorkOrderRecord[] }
    >('/workorders', { params });
    const list = Array.isArray(data) ? data : data?.workorders ?? data?.items ?? [];
    return list.map(normalizeWorkOrder);
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404) {
      const { data } = await apiClient.get<
        RawWorkOrderRecord[] | { grievances?: RawWorkOrderRecord[]; tickets?: RawWorkOrderRecord[]; items?: RawWorkOrderRecord[] }
      >('/grievances', { params: departmentId ? { dept: departmentId } : undefined });
      const list = Array.isArray(data)
        ? data
        : data?.grievances ?? data?.tickets ?? data?.items ?? [];
      return list.map(normalizeWorkOrder);
    }
    throw err;
  }
}

export async function updateWorkOrderStatus(
  workorderId: string,
  status: 'ACCEPTED' | 'IN_PROGRESS' | 'COMPLETED' | 'RESOLVED',
  reason?: string,
): Promise<WorkOrder> {
  try {
    const { data } = await apiClient.patch<RawWorkOrderRecord | { workorder?: RawWorkOrderRecord }>(
      `/workorders/${encodeURIComponent(workorderId)}/status`,
      { status, reason: reason ?? `Department marked ${status}` },
    );
    const record =
      data && typeof data === 'object' && 'workorder' in data && data.workorder
        ? data.workorder
        : (data as RawWorkOrderRecord);
    return normalizeWorkOrder(record);
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404 && status === 'ACCEPTED') {
      const { data } = await apiClient.post<RawWorkOrderRecord>(
        `/workorders/${encodeURIComponent(workorderId)}/accept`,
        { reason: reason ?? 'Accepted by department officer' },
      );
      return normalizeWorkOrder(data);
    }
    throw err;
  }
}

export async function resolveWorkOrderWithPhoto(
  workorderId: string,
  payload: { file?: File | null; notes: string },
): Promise<WorkOrder> {
  const formData = new FormData();
  if (payload.file) {
    formData.append('after_photo', payload.file);
    formData.append('file', payload.file);
  }
  formData.append('resolution_note', payload.notes);
  formData.append('notes', payload.notes);
  formData.append('status', 'RESOLVED');

  try {
    const { data } = await apiClient.post<RawWorkOrderRecord | { workorder?: RawWorkOrderRecord }>(
      `/workorders/${encodeURIComponent(workorderId)}/resolve`,
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
      },
    );
    const record =
      data && typeof data === 'object' && 'workorder' in data && data.workorder
        ? data.workorder
        : (data as RawWorkOrderRecord);
    return normalizeWorkOrder(record);
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404) {
      return updateWorkOrderStatus(workorderId, 'RESOLVED', payload.notes);
    }
    throw err;
  }
}
