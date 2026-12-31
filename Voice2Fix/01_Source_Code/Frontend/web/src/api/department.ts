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

function cleanString(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value.trim() : fallback;
}

function finiteNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function normalizeDepartment(raw: RawDepartmentRecord): Department {
  return {
    department_id: cleanString(raw.department_id) || cleanString(raw.id),
    department_name: cleanString(raw.department_name) || cleanString(raw.name) || 'Department',
    service_scope: cleanString(raw.service_scope),
    jurisdiction_type: cleanString(raw.jurisdiction_type) || 'District-wide',
    jurisdiction_mapping: cleanString(raw.jurisdiction_mapping) || cleanString(raw.jurisdiction),
    contact_email: cleanString(raw.contact_email) || cleanString(raw.email),
    contact_channel: cleanString(raw.contact_channel) || 'Email + webhook',
    mock_webhook_id: cleanString(raw.mock_webhook_id),
    is_real_contact: raw.is_real_contact,
    notes: raw.notes,
    active_tickets_count: finiteNumber(raw.active_tickets_count) ?? undefined,
    open_workorders_count: finiteNumber(raw.open_workorders_count) ?? undefined,
  };
}

function normalizePriorityBand(band: unknown, score: number | null): PriorityBand {
  const s = typeof band === 'string' ? band.trim().toUpperCase() : '';
  if (s === 'CRITICAL' || s === 'HIGH' || s === 'MEDIUM' || s === 'LOW' || s === 'UNKNOWN') return s;
  if (score === null) return 'UNKNOWN';
  if (score >= 80) return 'CRITICAL';
  if (score >= 60) return 'HIGH';
  if (score >= 35) return 'MEDIUM';
  return 'LOW';
}

interface RawWorkOrderRecord {
  workorder_id?: string;
  work_order_id?: string;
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
  ai_verification_json?: WorkOrder['ai_photo_check'];
  created_at?: string | null;
  updated_at?: string | null;
  accepted_at?: string | null;
  resolved_at?: string | null;
}

function normalizeWorkOrder(raw: RawWorkOrderRecord): WorkOrder {
  const rawScore =
    finiteNumber(raw.priority_score) ??
    finiteNumber(raw.priority) ??
    (typeof raw.priority === 'object' && raw.priority !== null
      ? finiteNumber(raw.priority.score)
      : null);

  const rawBand =
    raw.priority_band ??
    (typeof raw.priority === 'object' && raw.priority !== null ? raw.priority.band : undefined);

  const status = cleanString(raw.status).toUpperCase() || 'OPEN';
  const isDisputed = Boolean(
    raw.is_disputed || raw.disputed || status === 'DISPUTED' || status === 'REOPENED',
  );
  const rawPhotoCheck = raw.ai_photo_check ?? raw.ai_verification_json ?? null;
  const aiPhotoCheck =
    rawPhotoCheck && typeof rawPhotoCheck === 'object' ? rawPhotoCheck : null;
  const attachments = Array.isArray(raw.attachments)
    ? raw.attachments.filter(
        (att): att is NonNullable<WorkOrder['attachments']>[number] =>
          Boolean(att && typeof att === 'object' && typeof att.url === 'string' && att.url.trim()),
      )
    : [];

  return {
    workorder_id:
      cleanString(raw.workorder_id) ||
      cleanString(raw.work_order_id) ||
      cleanString(raw.id) ||
      cleanString(raw.ticket_id),
    ticket_id:
      cleanString(raw.ticket_id) ||
      cleanString(raw.workorder_id) ||
      cleanString(raw.work_order_id) ||
      cleanString(raw.id),
    incident_id: raw.incident_id ?? null,
    department_id: cleanString(raw.department_id),
    department_name: cleanString(raw.department_name) || cleanString(raw.department),
    assignee_id: raw.assignee_id ?? null,
    assignee_name: raw.assignee_name ?? null,
    category: cleanString(raw.category) || 'General',
    subcategory: cleanString(raw.subcategory),
    summary_en:
      cleanString(raw.summary_en) ||
      cleanString(raw.summary) ||
      cleanString(raw.description) ||
      'No summary available',
    summary_original: raw.summary_original ?? null,
    original_lang: raw.original_lang ?? null,
    ai_summary_unverified: raw.ai_summary_unverified ?? true,
    location: cleanString(raw.location) || cleanString(raw.location_name),
    locality: cleanString(raw.locality ?? raw.broad_location_locality) || null,
    taluka: cleanString(raw.taluka ?? raw.broad_location_taluka) || null,
    location_id: raw.location_id ?? null,
    latitude: finiteNumber(raw.latitude),
    longitude: finiteNumber(raw.longitude),
    urgency: raw.urgency ?? null,
    citizen_pseudonym: raw.citizen_pseudonym ?? null,
    ticket_status: raw.ticket_status ?? null,
    ticket_created_at: raw.ticket_created_at ?? null,
    priority_score: rawScore !== null ? Math.round(rawScore) : 0,
    priority_band: normalizePriorityBand(rawBand, rawScore),
    priority_rationale: raw.priority_rationale ?? null,
    sentiment_label: raw.sentiment_label ?? null,
    sensitive: Boolean(raw.sensitive),
    identity_hiding: Boolean(raw.identity_hiding),
    restricted: Boolean(raw.restricted),
    status,
    sla_deadline: raw.sla_deadline ?? null,
    sla_days: finiteNumber(raw.sla_days) ?? undefined,
    is_disputed: isDisputed,
    dispute_reason: raw.dispute_reason ?? null,
    dispute_count: finiteNumber(raw.dispute_count) ?? (isDisputed ? 1 : 0),
    before_photo_url: raw.before_photo_url ?? null,
    after_photo_url: raw.after_photo_url ?? null,
    attachments,
    resolution_note: raw.resolution_note ?? null,
    ai_photo_check: aiPhotoCheck,
    created_at: typeof raw.created_at === 'string' ? raw.created_at : '',
    updated_at: typeof raw.updated_at === 'string' ? raw.updated_at : undefined,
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
    : Array.isArray(data?.departments)
      ? data.departments
      : Array.isArray(data?.items)
        ? data.items
        : [];

  return list.map(normalizeDepartment);
}

export async function fetchLoginDepartments(): Promise<Department[]> {
  const { data } = await apiClient.get<
    RawDepartmentRecord[] | { departments?: RawDepartmentRecord[]; items?: RawDepartmentRecord[] }
  >('/directory/departments', { params: { for_login: true } });

  const list = Array.isArray(data)
    ? data
    : Array.isArray(data?.departments)
      ? data.departments
      : Array.isArray(data?.items)
        ? data.items
        : [];

  return list.map(normalizeDepartment);
}

export async function updateDepartmentEmail(
  departmentId: string,
  email: string,
): Promise<{ message: string; contact_email: string; verification_sent: boolean }> {
  const cleanDeptId = departmentId.trim();
  const cleanEmail = email.trim();
  if (!cleanDeptId) {
    throw new Error('Department ID is required to update the contact email.');
  }
  if (!cleanEmail) {
    throw new Error('A valid email address is required.');
  }

  const { data } = await apiClient.put<{
    message?: string;
    contact_email?: string;
    email?: string;
    verification_sent?: boolean;
  }>(`/directory/departments/${encodeURIComponent(cleanDeptId)}/email`, {
    contact_email: cleanEmail,
    email: cleanEmail,
  });

  const verificationSent = Boolean(data?.verification_sent);
  const resolvedEmail = cleanString(data?.contact_email) || cleanString(data?.email) || cleanEmail;
  return {
    message:
      cleanString(data?.message) ||
      (verificationSent
        ? 'Department contact email updated and verification dispatched.'
        : 'Department contact email updated.'),
    contact_email: resolvedEmail,
    verification_sent: verificationSent,
  };
}

export async function fetchDepartmentWorkOrders(departmentId?: string): Promise<WorkOrder[]> {
  const cleanDeptId = departmentId?.trim();
  const params = cleanDeptId ? { department_id: cleanDeptId } : undefined;
  const { data } = await apiClient.get<
    RawWorkOrderRecord[] | { workorders?: RawWorkOrderRecord[]; items?: RawWorkOrderRecord[] }
  >('/workorders', { params });
  const list = Array.isArray(data)
    ? data
    : Array.isArray(data?.workorders)
      ? data.workorders
      : Array.isArray(data?.items)
        ? data.items
        : [];
  return list.map(normalizeWorkOrder);
}

export async function updateWorkOrderStatus(
  workorderId: string,
  status: 'ACCEPTED' | 'IN_PROGRESS' | 'COMPLETED' | 'RESOLVED',
  reason?: string,
): Promise<WorkOrder> {
  const cleanId = workorderId.trim();
  if (!cleanId) {
    throw new Error('Work order ID is required.');
  }
  const { data } = await apiClient.patch<RawWorkOrderRecord | { workorder?: RawWorkOrderRecord }>(
    `/workorders/${encodeURIComponent(cleanId)}/status`,
    { status, reason: reason ?? `Department marked ${status}` },
  );
  const record =
    data && typeof data === 'object' && 'workorder' in data && data.workorder
      ? data.workorder
      : (data as RawWorkOrderRecord);
  return normalizeWorkOrder(record);
}

export async function resolveWorkOrderWithPhoto(
  workorderId: string,
  payload: { file?: File | null; notes: string },
): Promise<WorkOrder> {
  const cleanId = workorderId.trim();
  if (!cleanId) {
    throw new Error('Work order ID is required.');
  }
  const formData = new FormData();
  if (payload.file) {
    formData.append('after_photo', payload.file);
  }
  formData.append('resolution_note', payload.notes);
  formData.append('status', 'RESOLVED');

  const { data } = await apiClient.post<RawWorkOrderRecord | { workorder?: RawWorkOrderRecord }>(
    `/workorders/${encodeURIComponent(cleanId)}/resolve`,
    formData,
    {
      headers: { 'Content-Type': undefined },
    },
  );
  const record =
    data && typeof data === 'object' && 'workorder' in data && data.workorder
      ? data.workorder
      : (data as RawWorkOrderRecord);
  return normalizeWorkOrder(record);
}
