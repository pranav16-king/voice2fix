import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet';
import { Activity, Building2, Plus, RefreshCw, ScanSearch } from 'lucide-react';
import { toast } from 'sonner';
import { getApiErrorMessage } from '../../api/client';
import {
  CivicAssetRecord,
  createCivicAsset,
  fetchCivicAssetDetail,
  fetchCivicAssetRisk,
  fetchCivicAssets,
  recordCivicAssetInspection,
  scanCivicAssetRisk,
} from '../../api/civicAssets';
import { fetchDirectoryDepartments } from '../../api/commandCentre';
import { useAuthStore } from '../../store/auth';
import { Button, Card, Input, Modal, Select, StatusChip } from '../../components/ui/Primitives';

export const CivicAssetsPanel: React.FC = () => {
  const client = useQueryClient();
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const canRecordInspection = useAuthStore((state) => Boolean(state.user && state.user.role !== 'citizen'));
  const [showAdd, setShowAdd] = useState(false);
  const [assetType, setAssetType] = useState('');
  const [name, setName] = useState('');
  const [departmentId, setDepartmentId] = useState('');
  const [wardId, setWardId] = useState('');
  const [locationId, setLocationId] = useState('');
  const [criticality, setCriticality] = useState<CivicAssetRecord['criticality']>('MEDIUM');
  const [condition, setCondition] = useState('100');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [nextInspection, setNextInspection] = useState('');
  const [selectedAssetId, setSelectedAssetId] = useState('');
  const [inspectionNote, setInspectionNote] = useState('');
  const [inspectionCondition, setInspectionCondition] = useState('100');
  const [showRiskMap, setShowRiskMap] = useState(false);
  const assets = useQuery({ queryKey: ['civic-assets'], queryFn: fetchCivicAssets });
  const risks = useQuery({ queryKey: ['civic-asset-risk'], queryFn: fetchCivicAssetRisk });
  const departments = useQuery({ queryKey: ['civic-asset-departments'], queryFn: () => fetchDirectoryDepartments(true) });
  const detail = useQuery({
    queryKey: ['civic-asset-detail', selectedAssetId],
    enabled: Boolean(selectedAssetId),
    queryFn: () => fetchCivicAssetDetail(selectedAssetId),
  });
  const mappedAssets = (assets.data ?? []).filter((asset) => Number.isFinite(asset.latitude)
    && Number.isFinite(asset.longitude) && asset.latitude != null && asset.longitude != null);
  const create = useMutation({
    mutationFn: () => createCivicAsset({
      asset_type: assetType.trim(), name: name.trim(), department_id: departmentId.trim(),
      ward_id: wardId.trim(), location_id: locationId.trim(), criticality,
      condition_score: Number(condition),
      latitude: latitude.trim() ? Number(latitude) : undefined,
      longitude: longitude.trim() ? Number(longitude) : undefined,
      next_inspection_at: nextInspection ? new Date(`${nextInspection}T12:00:00`).toISOString() : undefined,
    }),
    onSuccess: () => {
      setShowAdd(false);
      setAssetType(''); setName(''); setDepartmentId(''); setWardId(''); setLocationId(''); setLatitude(''); setLongitude(''); setNextInspection('');
      void client.invalidateQueries({ queryKey: ['civic-assets'] });
      void client.invalidateQueries({ queryKey: ['civic-asset-risk'] });
      toast.success('Civic asset registered');
    },
    onError: (error) => toast.error(getApiErrorMessage(error, 'Could not register asset')),
  });
  const scan = useMutation({
    mutationFn: scanCivicAssetRisk,
    onSuccess: (result) => {
      void client.invalidateQueries({ queryKey: ['civic-asset-risk'] });
      toast.success(`${result.proposals_created_or_pending} inspection proposal(s) need review`);
    },
    onError: (error) => toast.error(getApiErrorMessage(error, 'Could not scan asset risks')),
  });
  const inspection = useMutation({
    mutationFn: () => recordCivicAssetInspection(selectedAssetId, { summary: inspectionNote.trim(), condition_score: Number(inspectionCondition) }),
    onSuccess: () => {
      setInspectionNote('');
      void client.invalidateQueries({ queryKey: ['civic-assets'] });
      void client.invalidateQueries({ queryKey: ['civic-asset-detail', selectedAssetId] });
      void client.invalidateQueries({ queryKey: ['civic-asset-risk'] });
      toast.success('Inspection recorded');
    },
    onError: (error) => toast.error(getApiErrorMessage(error, 'Could not record inspection')),
  });

  return (
    <section className="flex flex-col gap-4" aria-labelledby="civic-assets-title">
      <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="civic-assets-title" className="m-0 text-base font-semibold">Civic asset registry</h2>
          <p className="m-0 mt-1 text-sm text-muted">Asset records, inspection history and reviewable maintenance signals.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => { void assets.refetch(); void risks.refetch(); }}
            icon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}>Refresh</Button>
          {isAdmin && <Button variant="secondary" size="sm" onClick={() => scan.mutate()} loading={scan.isPending}
            icon={<ScanSearch className="h-4 w-4" aria-hidden="true" />}>Scan risk</Button>}
          {isAdmin && <Button size="sm" onClick={() => setShowAdd(true)} icon={<Plus className="h-4 w-4" aria-hidden="true" />}>Register asset</Button>}
          <Button variant="secondary" size="sm" onClick={() => setShowRiskMap((open) => !open)}>
            {showRiskMap ? 'Hide asset risk map' : 'View asset risk map'}
          </Button>
        </div>
      </Card>

      {showRiskMap && (
        <Card padding="sm">
          <h3 className="m-0 text-sm font-semibold">Civic asset risk map</h3>
          <p className="mb-3 mt-1 text-xs text-muted">Markers use registered asset coordinates and live risk signals. Assets without coordinates are not placed on the map.</p>
          {mappedAssets.length === 0 ? (
            <p className="m-0 rounded-lg border border-line p-4 text-sm text-muted">No registered civic assets currently have usable GPS coordinates.</p>
          ) : (
            <div className="h-[360px] overflow-hidden rounded-lg border border-line" aria-label="Map of registered civic asset risk">
              <MapContainer center={[mappedAssets[0].latitude!, mappedAssets[0].longitude!]} zoom={12} scrollWheelZoom className="h-full w-full">
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                {mappedAssets.map((asset) => {
                  const signal = risks.data?.find((item) => item.asset_id === asset.asset_id);
                  const color = signal?.risk_band === 'HIGH' ? 'rgb(var(--block))'
                    : signal?.risk_band === 'MEDIUM' ? 'rgb(var(--ask))'
                      : signal?.risk_band === 'LOW' ? 'rgb(var(--allow))' : 'rgb(var(--muted))';
                  return (
                    <CircleMarker key={asset.asset_id} center={[asset.latitude!, asset.longitude!]} radius={9}
                      pathOptions={{ color, fillColor: color, fillOpacity: 0.72 }}>
                      <Popup>
                        <strong>{asset.name}</strong><br />
                        {asset.asset_type} · {asset.department_id}<br />
                        Risk: {signal?.risk_band ?? 'UNKNOWN'} · {signal?.confidence.toLowerCase() ?? 'unknown'} confidence<br />
                        {signal?.recommendation ?? 'No risk recommendation available.'}
                      </Popup>
                    </CircleMarker>
                  );
                })}
              </MapContainer>
            </div>
          )}
        </Card>
      )}

      {assets.isError && <p role="alert" className="text-sm text-block">{getApiErrorMessage(assets.error, 'Unable to load civic assets')}</p>}
      {risks.isError && <p role="alert" className="text-sm text-block">{getApiErrorMessage(risks.error, 'Unable to load civic asset risk signals')}</p>}
      {assets.isLoading ? <Card padding="md"><p className="m-0 text-sm text-muted">Loading civic assets…</p></Card> : (
        <Card padding="none" className="overflow-hidden">
          {(assets.data ?? []).length === 0 ? (
            <div className="p-6 text-center">
              <Building2 className="mx-auto mb-2 h-6 w-6 text-muted" aria-hidden="true" />
              <p className="m-0 text-sm text-muted">No civic assets have been registered yet.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead><tr className="border-b border-line text-muted"><th className="p-3">Asset</th><th className="p-3">Department / ward</th><th className="p-3">Condition</th><th className="p-3">Next inspection</th><th className="p-3">Risk signal</th><th className="p-3">History</th></tr></thead>
                <tbody>{(assets.data ?? []).map((asset) => {
                  const risk = risks.data?.find((row) => row.asset_id === asset.asset_id);
                  return <tr key={asset.asset_id} className="border-b border-line last:border-0">
                    <td className="p-3"><strong>{asset.name}</strong><div className="text-xs text-muted">{asset.asset_id} · {asset.asset_type}</div></td>
                    <td className="p-3">{asset.department_id}<div className="text-xs text-muted">{asset.ward_id || asset.location_id || 'Location not set'}</div></td>
                    <td className="p-3">{asset.condition_score}% · {asset.status}</td>
                    <td className="p-3">{asset.next_inspection_at ? new Date(asset.next_inspection_at).toLocaleDateString() : 'Not scheduled'}</td>
                    <td className="p-3">{risk ? <span className="inline-flex items-center gap-2"><StatusChip label={risk.risk_band} tone={risk.risk_band === 'HIGH' ? 'danger' : risk.risk_band === 'MEDIUM' ? 'warning' : 'neutral'} /><span>{risk.risk_score ?? '—'} · {risk.confidence.toLowerCase()} confidence</span></span> : '—'}</td>
                    <td className="p-3"><Button size="sm" variant="secondary" onClick={() => setSelectedAssetId(asset.asset_id)}>Details</Button></td>
                  </tr>;
                })}</tbody>
              </table>
                
                
                  
                
            </div>
          )}
        </Card>
      )}

      <Card padding="sm" className="flex gap-2 text-xs text-muted">
        <Activity className="h-4 w-4 shrink-0" aria-hidden="true" />
        Maintenance signals are transparent rules over asset condition, linked grievances and inspection dates. They are not trained failure predictions; every proposed inspection requires staff review.
      </Card>

      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Register civic asset" subtitle="Use an existing verified department and ward identifier.">
        <form className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
          <Input label="Asset name" value={name} onChange={(event) => setName(event.target.value)} required />
          <Input label="Asset type" value={assetType} onChange={(event) => setAssetType(event.target.value)} placeholder="Road segment, water line, drain…" required />
          <Select label="Owning department" value={departmentId} onChange={(event) => setDepartmentId(event.target.value)} required>
            <option value="">Select department</option>
            {(departments.data ?? []).map((department) => <option key={department.department_id} value={department.department_id}>{department.department_name} ({department.department_id})</option>)}
          </Select>
          <Input label="Ward ID" value={wardId} onChange={(event) => setWardId(event.target.value)} />
          <Input label="Location label" value={locationId} onChange={(event) => setLocationId(event.target.value)} />
          <div className="grid grid-cols-2 gap-2"><Input label="Latitude" type="number" min="-90" max="90" step="any" value={latitude} onChange={(event) => setLatitude(event.target.value)} /><Input label="Longitude" type="number" min="-180" max="180" step="any" value={longitude} onChange={(event) => setLongitude(event.target.value)} /></div>
          <Input label="Next inspection date" type="date" value={nextInspection} onChange={(event) => setNextInspection(event.target.value)} />
          <Select label="Criticality" value={criticality} onChange={(event) => setCriticality(event.target.value as CivicAssetRecord['criticality'])}>
            <option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option><option value="CRITICAL">Critical</option>
          </Select>
          <Input label="Condition score (0–100)" type="number" min="0" max="100" value={condition} onChange={(event) => setCondition(event.target.value)} required />
          <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setShowAdd(false)}>Cancel</Button><Button type="submit" loading={create.isPending}>Save asset</Button></div>
        </form>
      </Modal>
      <Modal open={Boolean(selectedAssetId)} onClose={() => setSelectedAssetId('')} title={detail.data?.asset.name || 'Civic asset details'} subtitle={selectedAssetId}>
        {detail.isLoading ? <p className="text-sm text-muted">Loading asset history…</p> : detail.isError ? (
          <p role="alert" className="text-sm text-block">{getApiErrorMessage(detail.error, 'Could not load asset details')}</p>
        ) : detail.data && <div className="flex flex-col gap-4">
          <Card padding="sm"><p className="m-0 text-sm">{detail.data.asset.asset_type} · {detail.data.asset.department_id} · {detail.data.asset.ward_id || detail.data.asset.location_id || 'Location not set'}</p><p className="m-0 mt-1 text-sm">Condition {detail.data.asset.condition_score}% · {detail.data.asset.criticality} criticality · {detail.data.risk.risk_band} risk ({detail.data.risk.confidence.toLowerCase()} confidence)</p>{detail.data.risk.factors?.map((factor) => <small key={factor.name} className="mt-1 block">{factor.name}: {factor.value} · contribution {factor.risk_contribution ?? 'unknown'}</small>)}</Card>
          {canRecordInspection && <form className="flex flex-col gap-2 rounded-lg border border-line p-3" onSubmit={(event) => { event.preventDefault(); inspection.mutate(); }}>
            <h3 className="m-0 text-sm font-semibold">Record inspection</h3>
            <Input label="Inspection finding" value={inspectionNote} onChange={(event) => setInspectionNote(event.target.value)} minLength={4} required />
            <Input label="Updated condition (0–100)" type="number" min="0" max="100" value={inspectionCondition} onChange={(event) => setInspectionCondition(event.target.value)} required />
            <div><Button size="sm" type="submit" loading={inspection.isPending}>Save inspection</Button></div>
          </form>}
          <div><h3 className="m-0 mb-2 text-sm font-semibold">Inspection and maintenance history</h3>{detail.data.events.length ? detail.data.events.map((event) => <article key={event.event_id} className="border-b border-line py-2 last:border-0"><strong className="text-sm">{event.event_type} · {event.condition_score == null ? 'condition not recorded' : `${event.condition_score}%`}</strong><p className="m-0 text-sm">{event.summary}</p><small className="text-muted">{event.created_at ? new Date(event.created_at).toLocaleString() : 'Date unavailable'}{event.ticket_id ? ` · grievance ${event.ticket_id}` : ''}</small></article>) : <p className="text-sm text-muted">No recorded history yet.</p>}</div>
          <div><h3 className="m-0 mb-2 text-sm font-semibold">Linked grievances</h3>{detail.data.linked_grievances.length ? detail.data.linked_grievances.map((ticket) => <p key={ticket.ticket_id} className="m-0 py-1 text-sm">{ticket.ticket_id} · {ticket.status}</p>) : <p className="text-sm text-muted">No grievances linked to this asset.</p>}</div>
        </div>}
      </Modal>
    </section>
  );
};
