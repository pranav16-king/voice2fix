import { apiClient } from './client';

export interface CivicAssetRecord {
  asset_id: string;
  asset_type: string;
  name: string;
  department_id: string;
  ward_id: string;
  location_id: string;
  latitude?: number | null;
  longitude?: number | null;
  criticality: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  condition_score: number;
  status: string;
  last_inspected_at?: string | null;
  next_inspection_at?: string | null;
}

export interface CivicAssetRiskSignal {
  asset_id: string;
  asset_name: string;
  risk_score: number | null;
  risk_band: 'UNKNOWN' | 'LOW' | 'MEDIUM' | 'HIGH';
  confidence: 'LOW' | 'MEDIUM' | 'HIGH';
  recommendation: string;
  linked_grievances_90d: number;
  open_grievances_90d: number;
  factors?: Array<{ name: string; value: string | number; risk_contribution: number | null }>;
  human_review_required?: boolean;
}

export interface CivicAssetDetail {
  asset: CivicAssetRecord;
  events: Array<{ event_id: string; event_type: string; summary: string; ticket_id?: string | null; work_order_id?: string | null; condition_score?: number | null; evidence_urls: string[]; created_at?: string | null }>;
  linked_grievances: Array<{ ticket_id: string; status: string; created_at?: string | null }>;
  risk: CivicAssetRiskSignal;
}

export async function fetchCivicAssets(): Promise<CivicAssetRecord[]> {
  const { data } = await apiClient.get<{ assets: CivicAssetRecord[] }>('/assets/registry');
  return data.assets ?? [];
}

export async function fetchCivicAssetRisk(): Promise<CivicAssetRiskSignal[]> {
  const { data } = await apiClient.get<{ signals: CivicAssetRiskSignal[] }>('/assets/registry/risk');
  return data.signals ?? [];
}

export async function createCivicAsset(payload: {
  asset_type: string;
  name: string;
  department_id: string;
  ward_id?: string;
  location_id?: string;
  criticality: CivicAssetRecord['criticality'];
  condition_score: number;
  latitude?: number;
  longitude?: number;
  next_inspection_at?: string;
}): Promise<CivicAssetRecord> {
  const { data } = await apiClient.post<{ asset: CivicAssetRecord }>('/assets/registry', payload);
  return data.asset;
}

export async function scanCivicAssetRisk(): Promise<{ proposals_created_or_pending: number }> {
  const { data } = await apiClient.post<{ proposals_created_or_pending: number }>('/assets/registry/risk/scan', {});
  return data;
}

export async function fetchCivicAssetDetail(assetId: string): Promise<CivicAssetDetail> {
  const { data } = await apiClient.get<CivicAssetDetail>(`/assets/registry/${encodeURIComponent(assetId)}`);
  return data;
}

export async function recordCivicAssetInspection(assetId: string, payload: { summary: string; condition_score: number }): Promise<void> {
  await apiClient.post(`/assets/registry/${encodeURIComponent(assetId)}/events`, {
    event_type: 'INSPECTION', summary: payload.summary, condition_score: payload.condition_score,
  });
}
