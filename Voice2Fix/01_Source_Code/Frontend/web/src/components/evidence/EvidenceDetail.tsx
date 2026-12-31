import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Calculator,
  Check,
  ChevronRight,
  Compass,
  Copy,
  FileCheck2,
  HelpCircle,
  History,
  Image as ImageIcon,
  Info,
  Layers,
  MapPin,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import { apiClient, getApiErrorMessage } from '../../api/client';
import type {
  EvidenceCase,
  EvidenceFinding,
  EvidenceMetadataRecord,
  EvidencePhoto,
  VerificationScoreComponent,
  VerificationScoreSubMeasurement,
} from '../../api/evidence';
import { formatIstShort } from '../../utils/formatters';
import { type StatusTone } from '../ui/Primitives';
import { AuthImage, buttonClass, cardClass, ErrorNote, inputClass, label } from './shared';

const StatusChip: React.FC<{ label: string; tone?: StatusTone; className?: string }> = ({
  label: text,
  tone = 'neutral',
  className = '',
}) => {
  const toneClass =
    tone === 'success'
      ? 'bg-allow-bg text-allow border-allow/25'
      : tone === 'danger'
        ? 'bg-block-bg text-block border-block/25'
        : tone === 'warning' || tone === 'info'
          ? 'bg-ask-bg text-ask border-ask/25'
          : tone === 'primary'
            ? 'bg-accent text-on-accent border-transparent'
            : 'bg-raised text-muted border-line';
  const icon =
    tone === 'success' ? (
      <Check className="h-3.5 w-3.5 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    ) : tone === 'danger' ? (
      <X className="h-3.5 w-3.5 shrink-0" strokeWidth={2.2} aria-hidden="true" />
    ) : tone === 'warning' ? (
      <HelpCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
    ) : (
      <Info className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
    );
  return (
    <span
      className={`inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-[6px] border px-2.5 text-[12px] font-semibold leading-none tabular-nums ${toneClass} ${className}`}
    >
      {icon}
      <span>{text}</span>
    </span>
  );
};

export type { EvidenceCase };

interface GrievanceEvidence {
  grievance: {
    ticket_id: string;
    description: string;
    category: string;
    subcategory?: string;
    location: string;
    department: string;
    status: string;
    latitude?: number | null;
    longitude?: number | null;
  };
  complaint_photos: EvidencePhoto[];
  submissions: EvidenceCase[];
  blocked_reason: string | null;
  tasks?: Array<{ task_id: string; title: string; department: string; status?: string }>;
}

const FINDING_GROUPS = [
  ['MATCHED', 'Matched', 'text-allow'],
  ['SUSPICIOUS', 'Suspicious', 'text-block'],
  ['UNCERTAIN', 'Uncertain or missing', 'text-ask'],
] as const;

const ACTIONS = [
  ['approve', 'Approve evidence'],
  ['request_more', 'Request more evidence'],
  ['reinspect', 'Request reinspection'],
  ['reject', 'Reject evidence'],
  ['escalate', 'Escalate to senior officer'],
] as const;

const SECTION_IDS = [
  'comparison',
  'metadata',
  'location',
  'angle',
  'duplicates',
  'environment',
  'quality',
  'scoring',
  'provenance',
] as const;

type SectionId = (typeof SECTION_IDS)[number];

const CLOSED_SECTIONS: Record<SectionId, boolean> = {
  comparison: false,
  metadata: false,
  location: false,
  angle: false,
  duplicates: false,
  environment: false,
  quality: false,
  scoring: false,
  provenance: false,
};

const OPEN_SECTIONS: Record<SectionId, boolean> = {
  comparison: true,
  metadata: true,
  location: true,
  angle: true,
  duplicates: true,
  environment: true,
  quality: true,
  scoring: true,
  provenance: true,
};

function displayText(value: string | number | boolean | null | undefined, fallback = 'Unavailable'): string {
  if (value === null || value === undefined || value === '') return fallback;
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

function formatNumber(value: number | null | undefined, decimals = 2, suffix = ''): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unavailable';
  return `${value.toFixed(decimals)}${suffix}`;
}

function formatScore(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unscored';
  return `${value.toFixed(2)} / 100`;
}

function formatPct(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Unavailable';
  return `${value.toFixed(2)}%`;
}

function formatBytes(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) return 'Unavailable';
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(2)} MB`;
}

function formatCoords(lat: number | null | undefined, lon: number | null | undefined): string {
  if (typeof lat !== 'number' || !Number.isFinite(lat) || typeof lon !== 'number' || !Number.isFinite(lon)) {
    return 'Unavailable';
  }
  return `${lat.toFixed(6)}, ${lon.toFixed(6)}`;
}

function truncateHash(hash: string | null | undefined): string {
  if (!hash) return 'Unavailable';
  if (hash.length <= 24) return hash;
  return `${hash.slice(0, 12)}…${hash.slice(-8)}`;
}

function formatRoleLabel(role: string | null | undefined): string {
  if (!role) return 'Photo';
  const low = role.toLowerCase();
  if (low === 'citizen' || low === 'complaint') return 'Citizen';
  if (low === 'before') return 'Before';
  if (low === 'after') return 'After';
  if (low === 'additional') return 'Additional';
  return label(role);
}

function toneForStatus(status: string | null | undefined): StatusTone {
  if (!status) return 'neutral';
  const s = status.toUpperCase();
  if (
    s.includes('PLAUSIBLE') ||
    s === 'MATCHED' ||
    s === 'APPROVED' ||
    s === 'LOCATION_MATCH' ||
    s === 'CONSISTENT' ||
    s === 'SIMILAR' ||
    s === 'PASS' ||
    s === 'COMPLETE' ||
    s === 'COMPLETED' ||
    s === 'AVAILABLE' ||
    s === 'YES'
  ) {
    return 'success';
  }
  if (
    s.includes('SUSPICIOUS') ||
    s.includes('MISMATCH') ||
    s.includes('INCONSISTENT') ||
    s.includes('REJECTED') ||
    s.includes('EXACT_MATCH') ||
    s.includes('HIGH_SIMILARITY') ||
    s.includes('REQUIRES_HUMAN') ||
    s.includes('DIFFERENT') ||
    s === 'FAIL' ||
    s === 'NO' ||
    s === 'ESCALATED'
  ) {
    return 'danger';
  }
  if (
    s.includes('UNCERTAIN') ||
    s.includes('INSUFFICIENT') ||
    s.includes('NEEDS_ADDITIONAL') ||
    s.includes('PENDING') ||
    s.includes('APPROXIMATE') ||
    s.includes('POSSIBLE') ||
    s.includes('PARTIAL') ||
    s.includes('MORE_EVIDENCE') ||
    s.includes('REINSPECTION') ||
    s.includes('UNAVAILABLE') ||
    s.includes('MISSING') ||
    s.includes('UNABLE')
  ) {
    return 'warning';
  }
  return 'neutral';
}

function formatAssessmentLabel(value: string | null | undefined): string {
  if (!value) return 'Unscored';
  return label(value);
}

function classifyFinding(finding: EvidenceFinding): SectionId {
  const c = (finding.check || '').toLowerCase();
  if (c.startsWith('reuse') || c.includes('duplicate') || c.includes('crop') || c.includes('hash')) {
    return 'duplicates';
  }
  if (c.startsWith('location') || c.includes('gps')) return 'location';
  if (c.startsWith('time')) return 'metadata';
  if (c.includes('camera') || c.includes('angle') || c.includes('viewpoint') || c.includes('orientation')) {
    return 'angle';
  }
  if (c.includes('environment') || c.includes('landmark')) return 'environment';
  if (c.startsWith('quality') || c.startsWith('metadata') || c.includes('exif') || c.includes('edit') || c.includes('blur') || c.includes('bright')) {
    return 'quality';
  }
  return 'comparison';
}

function formatSubValue(sub: VerificationScoreSubMeasurement): string {
  const val = sub.measured_value;
  if (val === null || val === undefined || val === '') return 'Unavailable';
  if (typeof val === 'boolean') return val ? 'Yes' : 'No';
  if (typeof val === 'number') return Number.isInteger(val) ? String(val) : val.toFixed(2);
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

function formatSubDeduction(sub: VerificationScoreSubMeasurement): string {
  if (typeof sub.deduction === 'number' && Number.isFinite(sub.deduction)) {
    return sub.deduction > 0 ? `-${sub.deduction.toFixed(2)}` : '0.00';
  }
  return '—';
}

function aiReasonText(reason: string | null | undefined): string {
  if (!reason) return 'no vision model answered';
  return `no vision model answered (${label(reason)})`;
}

const FindingList: React.FC<{ findings: EvidenceFinding[]; emptyText?: string }> = ({
  findings,
  emptyText = 'No findings recorded for this section.',
}) => {
  if (findings.length === 0) {
    return <p className="text-xs text-muted">{emptyText}</p>;
  }
  return (
    <ul className="flex flex-col gap-1.5 text-sm">
      {findings.map((f, idx) => {
        const tone = f.category === 'MATCHED' ? 'text-allow' : f.category === 'SUSPICIOUS' ? 'text-block' : 'text-ask';
        return (
          <li key={`${f.check}-${idx}`} className="flex flex-wrap items-baseline gap-2">
            <span className={`text-[11px] font-semibold uppercase tracking-wide ${tone}`}>{f.category}</span>
            <span className="text-ink">{f.message}</span>
          </li>
        );
      })}
    </ul>
  );
};

const DetailField: React.FC<{ labelText: string; value: React.ReactNode }> = ({ labelText, value }) => (
  <div className="min-w-0">
    <dt className="text-[11px] font-semibold text-muted">{labelText}</dt>
    <dd className="mt-0.5 text-[13px] text-ink break-words">{value}</dd>
  </div>
);

interface SectionProps {
  id: SectionId;
  index: number;
  title: string;
  icon: React.ReactNode;
  badge?: React.ReactNode;
  open: boolean;
  onToggle: (id: SectionId, isOpen: boolean) => void;
  children: React.ReactNode;
}

const VerificationSection: React.FC<SectionProps> = ({
  id,
  index,
  title,
  icon,
  badge,
  open,
  onToggle,
  children,
}) => (
  <details
    open={open}
    onToggle={(e) => {
      const next = e.currentTarget.open;
      onToggle(id, next);
    }}
    className="group rounded-[12px] border border-line bg-surface"
  >
    <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm font-semibold text-ink select-none hover:bg-raised/40 [&::-webkit-details-marker]:hidden">
      <span className="inline-flex min-w-0 items-center gap-2">
        <ChevronRight
          className={`h-4 w-4 shrink-0 text-muted transition-transform duration-150 ${open ? 'rotate-90' : ''}`}
          aria-hidden="true"
        />
        <span className="inline-flex shrink-0 text-muted">{icon}</span>
        <span>
          {index}. {title}
        </span>
      </span>
      {badge ? <span className="inline-flex items-center gap-2">{badge}</span> : null}
    </summary>
    <div className="border-t border-line p-4 flex flex-col gap-3">{children}</div>
  </details>
);

function formatMeasuredCompact(val: unknown): string {
  if (val === null || val === undefined || val === '') return 'Unavailable';
  if (typeof val === 'boolean') return val ? 'Yes' : 'No';
  if (typeof val === 'number') return Number.isInteger(val) ? String(val) : val.toFixed(2);
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

const SubMeasurementsTable: React.FC<{
  rows: VerificationScoreSubMeasurement[];
  emptyMessage: string;
}> = ({ rows, emptyMessage }) => {
  if (rows.length === 0) {
    return <p className="text-sm text-muted">{emptyMessage}</p>;
  }
  return (
    <div className="overflow-x-auto rounded-[8px] border border-line">
      <table className="w-full text-left text-[12.5px]">
        <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
          <tr>
            <th className="px-3 py-2">Measurement</th>
            <th className="px-3 py-2">Status</th>
            <th className="px-3 py-2">Measured value</th>
            <th className="px-3 py-2">Threshold</th>
            <th className="px-3 py-2">Points</th>
            <th className="px-3 py-2">Deduction</th>
            <th className="px-3 py-2">Reason</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((sub) => (
            <tr key={sub.key} className="border-t border-line align-top">
              <td className="px-3 py-2 font-medium text-ink">{sub.label || label(sub.key)}</td>
              <td className="px-3 py-2">
                <StatusChip label={label(sub.status)} tone={toneForStatus(sub.status)} />
              </td>
              <td className="px-3 py-2 tabular-nums text-ink">{formatSubValue(sub)}</td>
              <td className="px-3 py-2 tabular-nums text-muted">{displayText(sub.threshold)}</td>
              <td className="px-3 py-2 tabular-nums text-ink">
                {typeof sub.earned_points === 'number'
                  ? `${sub.earned_points.toFixed(2)} / ${sub.max_points.toFixed(2)}`
                  : `Unscored / ${sub.max_points.toFixed(2)}`}
              </td>
              <td className="px-3 py-2 tabular-nums text-muted">{formatSubDeduction(sub)}</td>
              <td className="px-3 py-2 text-muted">{displayText(sub.reason, '—')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

const MetadataRecordCard: React.FC<{ record: EvidenceMetadataRecord }> = ({ record }) => {
  const { evidence_type, capture_source, image, camera_orientation, timestamps, metadata_availability, officer } = record;
  const dims =
    typeof image.width === 'number' && typeof image.height === 'number'
      ? `${image.width} × ${image.height} px`
      : 'Unavailable';
  const orientation = [
    camera_orientation.heading_degrees !== null && camera_orientation.heading_degrees !== undefined
      ? `H ${camera_orientation.heading_degrees.toFixed(1)}°`
      : 'H Unavailable',
    camera_orientation.pitch_degrees !== null && camera_orientation.pitch_degrees !== undefined
      ? `P ${camera_orientation.pitch_degrees.toFixed(1)}°`
      : 'P Unavailable',
    camera_orientation.roll_degrees !== null && camera_orientation.roll_degrees !== undefined
      ? `R ${camera_orientation.roll_degrees.toFixed(1)}°`
      : 'R Unavailable',
  ].join(' · ');
  const cameraMakeModel = [image.camera_make, image.camera_model].filter(Boolean).join(' ') || null;
  const exposureSummary = [
    image.exposure_time ? `${image.exposure_time}s` : null,
    image.iso != null ? `ISO ${image.iso}` : null,
    image.aperture != null ? `f/${image.aperture}` : null,
  ].filter(Boolean).join(' · ') || 'Unavailable';

  return (
    <div className="rounded-[8px] border border-line bg-raised/25 p-3 flex flex-col gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] font-semibold text-ink">
            {formatRoleLabel(evidence_type)} photo
          </span>
          {officer.officer_id && (
            <span className="font-mono text-[11.5px] text-muted">{officer.officer_id}</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip
            label={`Metadata: ${label(metadata_availability || 'MISSING')}`}
            tone={
              metadata_availability === 'PRESENT'
                ? 'success'
                : metadata_availability === 'PARTIAL'
                  ? 'warning'
                  : 'neutral'
            }
          />
          {image.edited_hint || record.edited_hint ? (
            <StatusChip label="Editing hint detected" tone="warning" />
          ) : null}
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-4">
        <DetailField labelText="Capture source" value={displayText(capture_source ? label(capture_source) : null)} />
        <DetailField labelText="Format" value={displayText(image.format)} />
        <DetailField labelText="Resolution" value={dims} />
        <DetailField labelText="File size" value={formatBytes(image.file_size_bytes)} />
        <DetailField labelText="Image orientation" value={displayText(image.image_orientation_label)} />
        <DetailField labelText="EXIF orientation tag" value={displayText(image.exif_orientation)} />
        <DetailField labelText="Camera make / model" value={displayText(cameraMakeModel)} />
        <DetailField
          labelText="Focal length"
          value={typeof image.focal_length_mm === 'number' ? `${image.focal_length_mm} mm` : 'Unavailable'}
        />
        <DetailField labelText="Exposure (shutter · ISO · f/)" value={exposureSummary} />
        <DetailField labelText="Orientation (H / P / R)" value={orientation} />
        <DetailField labelText="Orientation source" value={displayText(camera_orientation.source)} />
        <DetailField labelText="Calibration status" value={displayText(camera_orientation.calibration_status)} />
        <DetailField
          labelText="Capture time"
          value={timestamps.captured_at ? formatIstShort(timestamps.captured_at) : 'Unavailable'}
        />
        <DetailField labelText="Capture time source" value={displayText(timestamps.capture_time_source)} />
        <DetailField
          labelText="EXIF DateTimeOriginal"
          value={timestamps.exif_datetime_original ? formatIstShort(timestamps.exif_datetime_original) : 'Unavailable'}
        />
        <DetailField
          labelText="Upload time"
          value={timestamps.uploaded_at ? formatIstShort(timestamps.uploaded_at) : 'Unavailable'}
        />
        <DetailField labelText="Timezone" value={displayText(timestamps.timezone)} />
        <DetailField
          labelText="Software / editing hint"
          value={
            image.software
              ? `${image.software}${image.edited_hint ? ' (forensic indicator only)' : ''}`
              : 'Unavailable'
          }
        />
        <DetailField labelText="Department" value={displayText(officer.department)} />
        <DetailField labelText="Work order" value={displayText(record.work_order_id)} />
      </dl>
    </div>
  );
};

export interface EvidenceDetailProps {
  ticketId: string;
  evidenceId?: string;
  onRequestSubmit?: (ticketId: string) => void;
}

export const EvidenceDetail: React.FC<EvidenceDetailProps> = ({
  ticketId,
  evidenceId,
  onRequestSubmit,
}) => {
  const client = useQueryClient();
  const [remarks, setRemarks] = useState('');
  const [picked, setPicked] = useState('');
  const [openGroups, setOpenGroups] = useState<Record<SectionId, boolean>>(CLOSED_SECTIONS);

  const { data, error } = useQuery({
    queryKey: ['ticket-evidence', ticketId],
    queryFn: async () =>
      (await apiClient.get<GrievanceEvidence>(`/grievances/${encodeURIComponent(ticketId)}/evidence`)).data,
  });

  const review = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: string }) =>
      apiClient.post(`/evidence/${id}/review`, { action, remarks }),
    onSuccess: () => {
      setRemarks('');
      void client.invalidateQueries();
    },
  });

  const current = useMemo(() => {
    if (!data?.submissions?.length) return undefined;
    return (
      data.submissions.find((s) => s.evidence_id === (picked || evidenceId)) ??
      data.submissions[data.submissions.length - 1]
    );
  }, [data, picked, evidenceId]);

  const findingsBySection = useMemo(() => {
    const grouped: Record<SectionId, EvidenceFinding[]> = {
      comparison: [],
      metadata: [],
      location: [],
      angle: [],
      duplicates: [],
      environment: [],
      quality: [],
      scoring: [],
      provenance: [],
    };
    for (const f of current?.findings ?? []) {
      grouped[classifyFinding(f)].push(f);
    }
    return grouped;
  }, [current]);

  if (error) return <ErrorNote message={getApiErrorMessage(error, 'Evidence could not be loaded')} />;
  if (!data) return <p className="text-sm text-muted">Loading evidence…</p>;

  const allOpen = SECTION_IDS.every((id) => openGroups[id]);
  const toggleGroup = (id: SectionId, isOpen: boolean) => {
    setOpenGroups((prev) => (prev[id] === isOpen ? prev : { ...prev, [id]: isOpen }));
  };

  const before = current?.photos.find((p) => p.role === 'before');
  const after = current?.photos.find((p) => p.role === 'after');
  const additional = current?.photos.filter((p) => p.role === 'additional') ?? [];
  const citizenPhoto = data.complaint_photos[0] ?? current?.complaint_photos?.[0];
  const metadataRecords = current?.metadata_records ?? [];
  const scoring = current?.scoring ?? null;
  const cameraAngleComponent: VerificationScoreComponent | undefined = scoring?.components.find(
    (c) => c.key === 'camera_angle_consistency',
  );
  const viewpoint = current?.camera_viewpoint ?? null;
  const env = current?.environmental_matching ?? null;
  const checklist = current?.department_checklist ?? null;
  const matchedCount = current?.findings.filter((f) => f.category === 'MATCHED').length ?? 0;
  const suspiciousCount = current?.findings.filter((f) => f.category === 'SUSPICIOUS').length ?? 0;
  const uncertainCount = current?.findings.filter((f) => f.category === 'UNCERTAIN').length ?? 0;
  const policyVersion =
    scoring?.policy_version ?? current?.verification_policy?.policy_version ?? null;
  const hasAnyDuplicate =
    current?.matches.some((m) => m.match_type === 'EXACT_MATCH' || m.match_type === 'HIGH_SIMILARITY') ??
    false;

  return (
    <section className="flex flex-col gap-4" aria-label="Evidence review">
      {/* Grievance Header + Submit trigger */}
      <div className={`${cardClass} flex flex-col gap-2`}>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-ink">
              {data.grievance.ticket_id} · {data.grievance.category}
              {data.grievance.subcategory ? ` / ${data.grievance.subcategory}` : ''}
            </h2>
            <p className="mt-0.5 text-sm text-ink">{data.grievance.description}</p>
            <p className="mt-0.5 text-[12.5px] text-muted">
              {data.grievance.department} · {data.grievance.location || 'No location named'} ·{' '}
              Status: {label(data.grievance.status)}
            </p>
          </div>
          {onRequestSubmit && (
            <button
              type="button"
              className={`${buttonClass} inline-flex items-center gap-1.5 shrink-0 cursor-pointer hover:bg-raised`}
              onClick={() => onRequestSubmit(data.grievance.ticket_id)}
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              Submit field evidence
            </button>
          )}
        </div>
        {data.blocked_reason && (
          <p className="rounded-[8px] border border-block/30 bg-block-bg px-3 py-2 text-sm text-block">
            {data.blocked_reason}
          </p>
        )}
      </div>

      {!current && (
        <div className={cardClass}>
          <p className="text-sm text-muted">No field evidence has been submitted for this grievance.</p>
        </div>
      )}

      {current && (
        <>
          {/* Version Selector */}
          {data.submissions.length > 1 && (
            <label className="flex flex-wrap items-center gap-2 text-sm text-ink">
              <span>Version</span>
              <select
                className="rounded-md border border-line bg-surface p-1.5 text-sm text-ink"
                value={current.evidence_id}
                onChange={(e) => setPicked(e.target.value)}
              >
                {data.submissions.map((s) => (
                  <option key={s.evidence_id} value={s.evidence_id}>
                    v{s.version} · {s.task_title ?? 'Whole grievance'} · {label(s.review_status)}
                  </option>
                ))}
              </select>
            </label>
          )}

          {/* 1. Top Summary Card */}
          <div className={`${cardClass} flex flex-col gap-4`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-semibold text-ink">
                    {current.evidence_id}
                  </span>
                  <span className="text-xs text-muted">v{current.version}</span>
                  <StatusChip
                    label={label(current.review_status)}
                    tone={toneForStatus(current.review_status)}
                  />
                  <StatusChip
                    label={current.repair_type === 'TEMPORARY' ? 'Temporary repair' : 'Permanent repair'}
                    tone={current.repair_type === 'TEMPORARY' ? 'warning' : 'neutral'}
                  />
                  {hasAnyDuplicate ? (
                    <StatusChip label="Duplicate warning" tone="danger" />
                  ) : null}
                </div>
                <p className="text-[13px] text-muted">
                  {current.task_title ? `Task: ${current.task_title}` : 'Whole grievance'} · Submitted
                  by <strong className="text-ink">{current.officer_name || 'Unavailable'}</strong> on{' '}
                  {formatIstShort(current.created_at)} · Repair date:{' '}
                  {current.completion_date || 'Unavailable'}
                </p>
                <p className="text-sm text-ink">{current.description}</p>
                {current.remarks && <p className="text-[13px] text-muted">{current.remarks}</p>}
              </div>

              {/* Consistency Score Card (or legacy fallback) */}
              <div className="w-full sm:w-auto sm:min-w-[270px] rounded-[10px] border border-line bg-raised/35 p-3 flex flex-col gap-2">
                {scoring ? (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11.5px] font-semibold uppercase tracking-wide text-muted">
                        Evidence consistency score
                      </span>
                      <StatusChip
                        label={formatAssessmentLabel(scoring.assessment)}
                        tone={toneForStatus(scoring.assessment)}
                      />
                    </div>
                    <div className="flex flex-wrap items-baseline gap-4">
                      <div>
                        <p className="text-xl font-semibold tabular-nums text-ink">
                          {formatScore(scoring.normalized_score)}
                        </p>
                        <p className="text-[11px] text-muted">
                          Normalized (measurable signals only)
                        </p>
                      </div>
                      <div className="border-l border-line pl-3">
                        <p className="text-sm font-semibold tabular-nums text-ink">
                          {formatPct(scoring.evidence_coverage_pct)}
                        </p>
                        <p className="text-[11px] text-muted">Evidence coverage</p>
                      </div>
                    </div>
                    <p className="text-[11.5px] text-muted">
                      Policy version: <span className="font-mono text-ink">{scoring.policy_version}</span>
                    </p>
                  </>
                ) : (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11.5px] font-semibold uppercase tracking-wide text-muted">
                        Legacy check status
                      </span>
                      <StatusChip
                        label={label(current.overall)}
                        tone={toneForStatus(current.overall)}
                      />
                    </div>
                    <p className="text-sm font-semibold text-ink">Unscored</p>
                    <p className="text-[11.5px] text-muted">
                      This record predates weighted consistency scoring.
                    </p>
                  </>
                )}
                <p className="inline-flex items-start gap-1.5 border-t border-line pt-2 text-[11.5px] text-muted">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ask" aria-hidden="true" />
                  <span>Human review required — AI cannot close this grievance.</span>
                </p>
              </div>
            </div>

            {/* Side-by-side Before & After Comparison */}
            <div className="grid gap-3 md:grid-cols-3">
              <figure className="rounded-[10px] border border-line bg-raised/25 p-2.5 flex flex-col gap-2">
                <figcaption className="text-[12px] font-semibold text-ink">
                  Citizen&apos;s original photo
                  <span className="block font-normal text-muted">Before baseline</span>
                </figcaption>
                {citizenPhoto ? (
                  <AuthImage
                    uri={citizenPhoto.file_uri}
                    alt="Original complaint photo"
                    imgClassName="w-full h-48 rounded-md border border-line object-cover"
                  />
                ) : (
                  <p className="flex h-48 items-center justify-center rounded-md border border-dashed border-line px-3 text-center text-xs text-muted">
                    The citizen did not attach a photo.
                  </p>
                )}
              </figure>

              <figure className="rounded-[10px] border border-line bg-raised/25 p-2.5 flex flex-col gap-2">
                <figcaption className="text-[12px] font-semibold text-ink">
                  Officer before photo
                  <span className="block font-normal text-muted">
                    {current.before_is_citizen_baseline ? 'Citizen baseline reused' : 'Optional separate upload'}
                  </span>
                </figcaption>
                {before && !current.before_is_citizen_baseline ? (
                  <AuthImage
                    uri={before.file_uri}
                    alt="Officer before repair"
                    imgClassName="w-full h-48 rounded-md border border-line object-cover"
                  />
                ) : (
                  <p className="flex h-48 items-center justify-center rounded-md border border-dashed border-line px-3 text-center text-xs text-muted">
                    {citizenPhoto
                      ? 'Not uploaded separately — citizen’s original photo used as baseline.'
                      : 'Not provided.'}
                  </p>
                )}
              </figure>

              <figure className="rounded-[10px] border border-line bg-raised/25 p-2.5 flex flex-col gap-2">
                <figcaption className="text-[12px] font-semibold text-ink">
                  Officer after photo
                  <span className="block font-normal text-muted">Repair evidence</span>
                </figcaption>
                {after ? (
                  <AuthImage
                    uri={after.file_uri}
                    alt="Officer after repair"
                    imgClassName="w-full h-48 rounded-md border border-line object-cover"
                  />
                ) : (
                  <p className="flex h-48 items-center justify-center rounded-md border border-dashed border-line px-3 text-center text-xs text-muted">
                    Not provided.
                  </p>
                )}
              </figure>
            </div>

            {additional.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="text-[12px] font-semibold text-muted">
                  Additional photos ({additional.length})
                </p>
                <div className="flex flex-wrap gap-3">
                  {additional.map((p) => (
                    <div key={p.att_id} className="w-40">
                      <AuthImage
                        uri={p.file_uri}
                        alt="Additional evidence"
                        imgClassName="h-28 w-40 rounded-md border border-line object-cover"
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Compact AI Assessment & Findings Overview */}
            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded-[8px] border border-line bg-raised/25 p-3 flex flex-col gap-1.5">
                <h3 className="inline-flex items-center gap-1.5 text-[12.5px] font-semibold text-ink">
                  <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  AI visual assessment
                </h3>
                {current.ai.available ? (
                  <>
                    {(current.ai.before_matches_complaint ||
                      current.ai.same_location ||
                      current.ai.improvement) && (
                      <div className="flex flex-wrap gap-1.5">
                        {current.ai.before_matches_complaint && (
                          <StatusChip
                            label={`Matches complaint: ${label(current.ai.before_matches_complaint)}`}
                            tone={toneForStatus(current.ai.before_matches_complaint)}
                          />
                        )}
                        {current.ai.same_location && (
                          <StatusChip
                            label={`Same place: ${label(current.ai.same_location)}`}
                            tone={toneForStatus(current.ai.same_location)}
                          />
                        )}
                        {current.ai.improvement && (
                          <StatusChip
                            label={`Improvement: ${label(current.ai.improvement)}`}
                            tone={toneForStatus(current.ai.improvement)}
                          />
                        )}
                      </div>
                    )}
                    <p className="text-[13px] text-ink">
                      {displayText(current.ai.observations, 'No observations returned.')}
                    </p>
                    {current.ai.limitations && (
                      <p className="text-[12px] text-muted">{current.ai.limitations}</p>
                    )}
                    <p className="text-[11.5px] text-muted">
                      Model: {displayText(current.ai.model)}
                      {current.ai.confidence !== null && current.ai.confidence !== undefined
                        ? ` · Confidence: ${current.ai.confidence}`
                        : ''}
                      . Not proof of repair.
                    </p>
                    {current.ai.disagreements && current.ai.disagreements.length > 0 && (
                      <p className="text-[11.5px] text-ask">
                        Model disagreements: {current.ai.disagreements.join(', ')}
                      </p>
                    )}
                  </>
                ) : (
                  <p className="text-[13px] text-muted">
                    Not assessed: vision provider unavailable — {aiReasonText(current.ai.reason)}.
                    Compare the photos yourself.
                  </p>
                )}
              </div>

              <div className="rounded-[8px] border border-line bg-raised/25 p-3 flex flex-col gap-1.5">
                <h3 className="text-[12.5px] font-semibold text-ink">Summary &amp; findings</h3>
                <div className="flex flex-wrap gap-2">
                  {FINDING_GROUPS.map(([key, title, tone]) => {
                    const count =
                      key === 'MATCHED' ? matchedCount : key === 'SUSPICIOUS' ? suspiciousCount : uncertainCount;
                    return (
                      <span key={key} className={`text-[12px] font-semibold ${tone}`}>
                        {title}: {count}
                      </span>
                    );
                  })}
                </div>
                <p className="text-[13px] text-ink">
                  <strong>Recommended:</strong> {displayText(current.recommended_action)}
                </p>
                <p className="text-[12px] text-muted">{displayText(current.caveat)}</p>
              </div>
            </div>
          </div>

          {/* 2. Technical Verification Header + Expand/Collapse all */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div>
              <h3 className="text-[15px] font-semibold text-ink">Technical verification</h3>
              <p className="text-[12px] text-muted">
                All 9 diagnostic sections start collapsed. Missing metadata is reported as
                Unavailable and never counted as misconduct.
              </p>
            </div>
            <button
              type="button"
              className={`${buttonClass} cursor-pointer hover:bg-raised`}
              onClick={() => setOpenGroups(allOpen ? CLOSED_SECTIONS : OPEN_SECTIONS)}
            >
              {allOpen ? 'Collapse all' : 'Expand all'}
            </button>
          </div>

          <div className="flex flex-col gap-2.5">
            {/* Group 1: Original complaint & repair comparison */}
            <VerificationSection
              id="comparison"
              index={1}
              title="Original complaint & repair comparison"
              icon={<FileCheck2 className="h-4 w-4" aria-hidden="true" />}
              badge={
                <span className="text-[12px] font-normal text-muted">
                  {checklist
                    ? `${checklist.domain} · ${checklist.visual_checks.length} checks`
                    : `${findingsBySection.comparison.length} findings`}
                </span>
              }
              open={openGroups.comparison}
              onToggle={toggleGroup}
            >
              {checklist ? (
                <div className="flex flex-col gap-2.5 text-[13px]">
                  <p className="text-[12.5px] text-muted">
                    Verification domain: <strong className="text-ink">{checklist.domain}</strong>
                  </p>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-[8px] border border-line bg-raised/20 p-2.5">
                      <h4 className="text-[11.5px] font-semibold text-muted mb-1">Department visual checks</h4>
                      <ul className="list-disc pl-4 space-y-1 text-[12.5px] text-ink">
                        {checklist.visual_checks.map((item, i) => <li key={i}>{item}</li>)}
                      </ul>
                    </div>
                    <div className="rounded-[8px] border border-line bg-raised/20 p-2.5 flex flex-col gap-2">
                      <div>
                        <h4 className="text-[11.5px] font-semibold text-muted mb-1">Supporting evidence requested</h4>
                        <ul className="list-disc pl-4 space-y-1 text-[12.5px] text-ink">
                          {checklist.supporting_evidence_requested.map((item, i) => <li key={i}>{item}</li>)}
                        </ul>
                      </div>
                      <div className="border-t border-line pt-1.5">
                        <h4 className="text-[11.5px] font-semibold text-muted mb-1">Photographic limits</h4>
                        <ul className="list-disc pl-4 space-y-1 text-[12px] text-muted">
                          {checklist.photographic_limits.map((item, i) => <li key={i}>{item}</li>)}
                        </ul>
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-sm text-muted">
                  Department verification checklist unavailable for this submission.
                </p>
              )}
              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">
                  Complaint-matching &amp; general findings
                </h4>
                <FindingList findings={findingsBySection.comparison} />
              </div>
            </VerificationSection>

            {/* Group 2: Image metadata & capture details */}
            <VerificationSection
              id="metadata"
              index={2}
              title="Image metadata & capture details"
              icon={<ImageIcon className="h-4 w-4" aria-hidden="true" />}
              badge={
                <span className="text-[12px] font-normal text-muted">
                  {metadataRecords.length > 0
                    ? `${metadataRecords.length} photo records`
                    : `Time: ${label(current.timestamps.status)}`}
                </span>
              }
              open={openGroups.metadata}
              onToggle={toggleGroup}
            >
              {metadataRecords.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {metadataRecords.map((rec, idx) => (
                    <MetadataRecordCard
                      key={`${rec.evidence_type}-${rec.fingerprints.sha256 ?? idx}`}
                      record={rec}
                    />
                  ))}
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  <p className="text-sm text-muted">
                    Detailed per-photo metadata records are unavailable for this submission.
                  </p>
                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <DetailField labelText="Timestamp status" value={label(current.timestamps.status)} />
                    <DetailField
                      labelText="Uploaded at"
                      value={formatIstShort(current.timestamps.uploaded_at)}
                    />
                    <DetailField
                      labelText="Registered at"
                      value={
                        current.timestamps.registered_at
                          ? formatIstShort(current.timestamps.registered_at)
                          : 'Unavailable'
                      }
                    />
                    <DetailField
                      labelText="Claimed completion"
                      value={displayText(current.timestamps.claimed_completion)}
                    />
                  </dl>
                  {current.timestamps.photos.length > 0 && (
                    <ul className="text-[12.5px] text-muted">
                      {current.timestamps.photos.map((p, i) => (
                        <li key={`${p.role}-${i}`}>
                          {formatRoleLabel(p.role)}:{' '}
                          {p.captured_at ? formatIstShort(p.captured_at) : 'Unavailable'}
                          {p.assumed_ist ? ' (IST assumed)' : ''}
                          {p.software ? ` · software: ${p.software}` : ''}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">Timestamp findings</h4>
                <FindingList findings={findingsBySection.metadata} />
              </div>
            </VerificationSection>

            {/* Group 3: GPS & location verification */}
            <VerificationSection
              id="location"
              index={3}
              title="GPS & location verification"
              icon={<MapPin className="h-4 w-4" aria-hidden="true" />}
              badge={
                <StatusChip
                  label={label(current.location.status)}
                  tone={toneForStatus(current.location.status)}
                />
              }
              open={openGroups.location}
              onToggle={toggleGroup}
            >
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-4">
                <DetailField labelText="Status" value={label(current.location.status)} />
                <DetailField
                  labelText="Distance from complaint"
                  value={
                    current.location.distance_m === null
                      ? 'Unavailable'
                      : `${current.location.distance_m.toFixed(1)} m`
                  }
                />
                <DetailField
                  labelText="Tolerance"
                  value={`${current.location.tolerance_m} m`}
                />
                <DetailField
                  labelText="Complaint coordinates"
                  value={formatCoords(data.grievance.latitude, data.grievance.longitude)}
                />
                <DetailField
                  labelText="Submitted coordinates"
                  value={formatCoords(
                    current.location.submitted?.latitude,
                    current.location.submitted?.longitude,
                  )}
                />
                <DetailField
                  labelText="Submitted accuracy"
                  value={
                    typeof current.location.submitted?.accuracy_m === 'number'
                      ? `±${current.location.submitted.accuracy_m.toFixed(1)} m`
                      : 'Unavailable'
                  }
                />
              </dl>

              <div className="flex flex-col gap-1.5">
                <h4 className="text-[12px] font-semibold text-muted">EXIF photo GPS</h4>
                {current.location.photo_gps && current.location.photo_gps.length > 0 ? (
                  <ul className="text-[13px] text-ink flex flex-col gap-1">
                    {current.location.photo_gps.map((pg, idx) => (
                      <li key={`${pg.role}-${idx}`}>
                        <strong>{formatRoleLabel(pg.role)}:</strong>{' '}
                        {formatCoords(pg.latitude, pg.longitude)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted">No EXIF GPS coordinates present in photos.</p>
                )}
              </div>

              {metadataRecords.length > 0 && (
                <div className="overflow-x-auto rounded-[8px] border border-line">
                  <table className="w-full text-left text-[12.5px]">
                    <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">Photo</th>
                        <th className="px-3 py-2">Source</th>
                        <th className="px-3 py-2">Coordinates</th>
                        <th className="px-3 py-2">Accuracy</th>
                        <th className="px-3 py-2">Altitude</th>
                        <th className="px-3 py-2">Distance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {metadataRecords.map((r, idx) => (
                        <tr key={`${r.evidence_type}-${r.fingerprints.sha256 ?? idx}`} className="border-t border-line">
                          <td className="px-3 py-2 font-medium text-ink">{formatRoleLabel(r.evidence_type)}</td>
                          <td className="px-3 py-2 text-muted">{displayText(r.location.source)}</td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatCoords(r.location.latitude, r.location.longitude)}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatNumber(r.location.accuracy_meters, 1, ' m')}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatNumber(r.location.altitude_meters, 1, ' m')}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatNumber(r.location.distance_from_complaint_meters, 1, ' m')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">Location findings</h4>
                <FindingList findings={findingsBySection.location} />
              </div>
            </VerificationSection>

            {/* Group 4: Camera angle & perspective */}
            <VerificationSection
              id="angle"
              index={4}
              title="Camera angle & perspective"
              icon={<Compass className="h-4 w-4" aria-hidden="true" />}
              badge={
                viewpoint ? (
                  <StatusChip label={label(viewpoint.assessment)} tone={toneForStatus(viewpoint.assessment)} />
                ) : (
                  <span className="text-[12px] font-normal text-muted">Unavailable</span>
                )
              }
              open={openGroups.angle}
              onToggle={toggleGroup}
            >
              {viewpoint ? (
                <>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-4">
                    <DetailField labelText="Viewpoint assessment" value={label(viewpoint.assessment)} />
                    <DetailField labelText="Perspective" value={label(viewpoint.perspective_consistency)} />
                    <DetailField
                      labelText="Heading difference"
                      value={formatNumber(viewpoint.heading_diff_deg, 2, '°')}
                    />
                    <DetailField
                      labelText="Pitch difference"
                      value={formatNumber(viewpoint.pitch_diff_deg, 2, '°')}
                    />
                    <DetailField
                      labelText="Roll difference"
                      value={formatNumber(viewpoint.roll_diff_deg, 2, '°')}
                    />
                    <DetailField
                      labelText="Camera position gap"
                      value={formatNumber(viewpoint.camera_position_distance_m, 2, ' m')}
                    />
                    <DetailField
                      labelText="Homography inliers / overlap"
                      value={`${displayText(viewpoint.homography_inliers)} · ${formatPct(viewpoint.homography_overlap_pct)}`}
                    />
                    <DetailField
                      labelText="Inlier ratio"
                      value={formatNumber(viewpoint.inlier_ratio, 3)}
                    />
                    <DetailField
                      labelText="Configured thresholds"
                      value={`H ${displayText(viewpoint.thresholds?.heading_similar_deg)}° · P ${displayText(
                        viewpoint.thresholds?.pitch_similar_deg,
                      )}° · R ${displayText(viewpoint.thresholds?.roll_similar_deg)}°`}
                    />
                    <DetailField
                      labelText="Before raw orientation"
                      value={`H ${formatNumber(viewpoint.before_orientation?.heading_deg, 1, '°')} · P ${formatNumber(
                        viewpoint.before_orientation?.pitch_deg,
                        1,
                        '°',
                      )} · R ${formatNumber(viewpoint.before_orientation?.roll_deg, 1, '°')}`}
                    />
                    <DetailField
                      labelText="After raw orientation"
                      value={`H ${formatNumber(viewpoint.after_orientation?.heading_deg, 1, '°')} · P ${formatNumber(
                        viewpoint.after_orientation?.pitch_deg,
                        1,
                        '°',
                      )} · R ${formatNumber(viewpoint.after_orientation?.roll_deg, 1, '°')}`}
                    />
                  </dl>
                  {viewpoint.note && <p className="text-[12px] text-muted">{viewpoint.note}</p>}
                </>
              ) : (
                <p className="text-sm text-muted">
                  Camera viewpoint analysis is unavailable for this submission.
                </p>
              )}

              <div className="flex flex-col gap-1.5 border-t border-line pt-2">
                <h4 className="text-[12px] font-semibold text-muted">
                  Camera angle sub-measurements (heading / pitch / roll / scene alignment)
                </h4>
                <SubMeasurementsTable
                  rows={cameraAngleComponent?.sub_measurements ?? []}
                  emptyMessage="No camera angle sub-measurements recorded in the consistency score."
                />
              </div>

              {findingsBySection.angle.length > 0 && (
                <div className="border-t border-line pt-2">
                  <FindingList findings={findingsBySection.angle} />
                </div>
              )}
            </VerificationSection>

            {/* Group 5: Duplicate & cropped image detection */}
            <VerificationSection
              id="duplicates"
              index={5}
              title="Duplicate & cropped image detection"
              icon={<Copy className="h-4 w-4" aria-hidden="true" />}
              badge={
                hasAnyDuplicate ? (
                  <StatusChip label="Duplicate warning" tone="danger" />
                ) : (
                  <span className="text-[12px] font-normal text-muted">
                    {current.matches.length} matches
                  </span>
                )
              }
              open={openGroups.duplicates}
              onToggle={toggleGroup}
            >
              {/* Per-photo hashes and keypoints */}
              {metadataRecords.length > 0 ? (
                <div className="overflow-x-auto rounded-[8px] border border-line">
                  <table className="w-full text-left text-[12.5px]">
                    <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">Photo</th>
                        <th className="px-3 py-2">SHA-256</th>
                        <th className="px-3 py-2">pHash</th>
                        <th className="px-3 py-2">dHash</th>
                        <th className="px-3 py-2">Keypoints / Descriptor ID</th>
                      </tr>
                    </thead>
                    <tbody>
                      {metadataRecords.map((rec, idx) => (
                        <tr key={`${rec.evidence_type}-${rec.fingerprints.sha256 ?? idx}`} className="border-t border-line">
                          <td className="px-3 py-2 font-medium text-ink">
                            {formatRoleLabel(rec.evidence_type)}
                          </td>
                          <td
                            className="px-3 py-2 font-mono text-[11.5px] text-ink"
                            title={rec.fingerprints.sha256 ?? undefined}
                          >
                            {truncateHash(rec.fingerprints.sha256)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[11.5px] text-muted">
                            {displayText(rec.fingerprints.phash)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[11.5px] text-muted">
                            {displayText(rec.fingerprints.dhash)}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-muted">
                            {displayText(rec.fingerprints.keypoints_count)} ·{' '}
                            <span className="font-mono text-[11px]">
                              {displayText(rec.fingerprints.feature_descriptor_id)}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : current.photos.some((p) => p.sha256) ? (
                <ul className="text-[12.5px] text-muted flex flex-col gap-1">
                  {current.photos.map((p) => (
                    <li key={p.att_id}>
                      <strong className="text-ink">{formatRoleLabel(p.role)}:</strong>{' '}
                      <span className="font-mono" title={p.sha256 ?? undefined}>
                        {truncateHash(p.sha256)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">Perceptual hash and keypoint fingerprints unavailable.</p>
              )}

              {/* Reuse findings */}
              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">Reuse findings</h4>
                <FindingList findings={findingsBySection.duplicates} />
              </div>

              {/* Historical matches */}
              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">
                  Historical matches ({current.matches.length})
                </h4>
                {current.matches.length === 0 ? (
                  <p className="text-sm text-muted">No matching photos found in stored evidence.</p>
                ) : (
                  <ul className="flex flex-col gap-3">
                    {current.matches.map((m, i) => (
                      <li
                        key={`${m.role}-${m.matched_photo_id ?? i}`}
                        className="flex flex-wrap items-start gap-3 rounded-[8px] border border-line bg-raised/25 p-3 text-[13px]"
                      >
                        {m.matched_thumbnail_uri ? (
                          <div className="w-36 shrink-0">
                            <AuthImage
                              uri={m.matched_thumbnail_uri}
                              alt="Matching earlier photo"
                              imgClassName="h-24 w-36 rounded-md border border-line object-cover"
                            />
                          </div>
                        ) : null}
                        <div className="min-w-0 flex-1 flex flex-col gap-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <StatusChip label={label(m.match_type)} tone={toneForStatus(m.match_type)} />
                            <span className="font-medium text-ink">{formatRoleLabel(m.role)} photo</span>
                            <span className="text-muted tabular-nums">
                              Similarity: {typeof m.score === 'number' ? m.score.toFixed(3) : 'Unavailable'}
                            </span>
                            {m.method && (
                              <span className="rounded bg-raised px-1.5 py-0.5 font-mono text-[11px] text-muted">
                                {m.method}
                              </span>
                            )}
                          </div>
                          {(m.inliers != null || m.overlap_ratio != null || m.phash_distance != null) && (
                            <p className="text-[12px] text-muted tabular-nums">
                              Inliers: {displayText(m.inliers)} · Inlier ratio: {formatNumber(m.inlier_ratio, 3)} ·
                              Overlap: {typeof m.overlap_ratio === 'number' ? `${(m.overlap_ratio * 100).toFixed(1)}%` : 'Unavailable'} ·
                              pHash dist: {displayText(m.phash_distance)}
                            </p>
                          )}
                          {m.threshold && (
                            <p className="text-[12px] text-muted">Threshold: {m.threshold}</p>
                          )}
                          {m.matched_evidence_id ? (
                            <p className="text-[12.5px] text-ink">
                              Matches <strong>{m.matched_evidence_id}</strong> on{' '}
                              <strong>{displayText(m.matched_ticket_id)}</strong>
                              {m.matched_at ? `, submitted ${formatIstShort(m.matched_at)}` : ''}.
                            </p>
                          ) : (
                            <p className="text-[12px] text-muted">
                              Matched record reference is restricted for your role.
                            </p>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </VerificationSection>

            {/* Group 6: Environmental & landmark matching */}
            <VerificationSection
              id="environment"
              index={6}
              title="Environmental & landmark matching"
              icon={<Layers className="h-4 w-4" aria-hidden="true" />}
              badge={
                env ? (
                  <StatusChip
                    label={label(env.stable_feature_assessment)}
                    tone={toneForStatus(env.stable_feature_assessment)}
                  />
                ) : (
                  <span className="text-[12px] font-normal text-muted">Unavailable</span>
                )
              }
              open={openGroups.environment}
              onToggle={toggleGroup}
            >
              {env ? (
                <>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-4">
                    <DetailField labelText="Stable features" value={label(env.stable_feature_assessment)} />
                    <DetailField labelText="Matched inliers" value={displayText(env.inliers)} />
                    <DetailField labelText="Inlier ratio" value={formatNumber(env.inlier_ratio, 3)} />
                    <DetailField
                      labelText="Overlap ratio"
                      value={typeof env.overlap_ratio === 'number' ? `${(env.overlap_ratio * 100).toFixed(1)}%` : 'Unavailable'}
                    />
                    <DetailField labelText="Method" value={displayText(env.method)} />
                  </dl>
                  {env.features_to_compare && env.features_to_compare.length > 0 && (
                    <div>
                      <h4 className="text-[11.5px] font-semibold text-muted mb-1">Stable landmarks to compare</h4>
                      <ul className="list-disc pl-5 text-[12.5px] text-ink">
                        {env.features_to_compare.map((n, i) => <li key={i}>{n}</li>)}
                      </ul>
                    </div>
                  )}
                  {env.non_penalized_changes && env.non_penalized_changes.length > 0 && (
                    <ul className="list-disc pl-5 text-[12px] text-muted">
                      {env.non_penalized_changes.map((n, i) => <li key={i}>{n}</li>)}
                    </ul>
                  )}
                </>
              ) : (
                <p className="text-sm text-muted">
                  Environmental and landmark matching data is unavailable for this submission.
                </p>
              )}
              <p className="rounded-[8px] border border-line bg-raised/30 px-3 py-2 text-[12px] text-muted">
                Transient differences such as vehicles, pedestrians, weather, shadows, and lighting
                are not penalized on their own.
              </p>
              {findingsBySection.environment.length > 0 && (
                <FindingList findings={findingsBySection.environment} />
              )}
            </VerificationSection>

            {/* Group 7: Image quality & manipulation checks */}
            <VerificationSection
              id="quality"
              index={7}
              title="Image quality & manipulation checks"
              icon={<SlidersHorizontal className="h-4 w-4" aria-hidden="true" />}
              badge={
                <span className="text-[12px] font-normal text-muted">
                  {findingsBySection.quality.length} findings
                </span>
              }
              open={openGroups.quality}
              onToggle={toggleGroup}
            >
              <p className="rounded-[8px] border border-line bg-raised/30 px-3 py-2 text-[12px] text-muted">
                Software tags and editing indicators are forensic signals only — they do not prove
                tampering or misconduct.
              </p>

              {metadataRecords.length > 0 ? (
                <div className="overflow-x-auto rounded-[8px] border border-line">
                  <table className="w-full text-left text-[12.5px]">
                    <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">Photo</th>
                        <th className="px-3 py-2">Blur variance</th>
                        <th className="px-3 py-2">Brightness mean</th>
                        <th className="px-3 py-2">Visibility / occlusion</th>
                        <th className="px-3 py-2">Quality issues</th>
                        <th className="px-3 py-2">Editing software hint</th>
                      </tr>
                    </thead>
                    <tbody>
                      {metadataRecords.map((r, idx) => (
                        <tr key={`${r.evidence_type}-${r.fingerprints.sha256 ?? idx}`} className="border-t border-line align-top">
                          <td className="px-3 py-2 font-medium text-ink">
                            {formatRoleLabel(r.evidence_type)}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatNumber(r.quality.blur_measurement, 2)}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-ink">
                            {formatNumber(r.quality.brightness_mean, 2)}
                          </td>
                          <td className="px-3 py-2 text-ink">
                            {displayText(r.quality.target_visibility)} / {displayText(r.quality.occlusion)}
                          </td>
                          <td className="px-3 py-2 text-muted">
                            {r.quality.quality_issues && r.quality.quality_issues.length > 0
                              ? r.quality.quality_issues.join(', ')
                              : 'None reported'}
                          </td>
                          <td className="px-3 py-2 text-muted">
                            {r.image.software
                              ? `${r.image.software}${r.image.edited_hint ? ' (indicator)' : ''}`
                              : 'Unavailable'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : current.photos.length > 0 ? (
                <ul className="text-[12.5px] text-muted flex flex-col gap-1">
                  {current.photos.map((p) => (
                    <li key={p.att_id}>
                      <strong className="text-ink">{formatRoleLabel(p.role)}:</strong>{' '}
                      {p.quality_issues && p.quality_issues.length > 0
                        ? p.quality_issues.join(', ')
                        : 'Quality metrics unavailable'}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">No photo quality metrics recorded.</p>
              )}

              <div className="border-t border-line pt-2">
                <FindingList findings={findingsBySection.quality} />
              </div>
            </VerificationSection>

            {/* Group 8: Score calculation & deductions */}
            <VerificationSection
              id="scoring"
              index={8}
              title="Score calculation & deductions"
              icon={<Calculator className="h-4 w-4" aria-hidden="true" />}
              badge={
                scoring ? (
                  <span className="text-[12px] font-semibold tabular-nums text-ink">
                    {formatScore(scoring.normalized_score)} · {formatPct(scoring.evidence_coverage_pct)} cov
                  </span>
                ) : (
                  <span className="text-[12px] font-normal text-muted">Unscored</span>
                )
              }
              open={openGroups.scoring}
              onToggle={toggleGroup}
            >
              {scoring ? (
                <>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-5">
                    <DetailField
                      labelText="Earned / measurable max"
                      value={`${scoring.earned_score.toFixed(2)} / ${scoring.max_available_points.toFixed(2)}`}
                    />
                    <DetailField labelText="Normalized score" value={formatScore(scoring.normalized_score)} />
                    <DetailField labelText="Evidence coverage" value={formatPct(scoring.evidence_coverage_pct)} />
                    <DetailField
                      labelText="Total deduction"
                      value={`-${scoring.total_deduction.toFixed(2)}`}
                    />
                    <DetailField labelText="Policy version" value={scoring.policy_version} />
                  </dl>

                  <div className="overflow-x-auto rounded-[8px] border border-line">
                    <table className="w-full text-left text-[12.5px]">
                      <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
                        <tr>
                          <th className="px-3 py-2">Component</th>
                          <th className="px-3 py-2">Status</th>
                          <th className="px-3 py-2">Measured</th>
                          <th className="px-3 py-2">Earned / max</th>
                          <th className="px-3 py-2">Deduction</th>
                          <th className="px-3 py-2">Rule / Threshold</th>
                          <th className="px-3 py-2">Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {scoring.components.map((comp) => (
                          <React.Fragment key={comp.key}>
                            <tr className="border-t border-line align-top">
                              <td className="px-3 py-2 font-medium text-ink">{comp.label}</td>
                              <td className="px-3 py-2">
                                <StatusChip label={label(comp.status)} tone={toneForStatus(comp.status)} />
                              </td>
                              <td className="px-3 py-2 tabular-nums text-muted">
                                {formatMeasuredCompact(comp.measured_value)}
                              </td>
                              <td className="px-3 py-2 tabular-nums text-ink">
                                {comp.status !== 'UNAVAILABLE' && typeof comp.earned_points === 'number'
                                  ? `${comp.earned_points.toFixed(2)} / ${(comp.measurable_max_points ?? comp.max_points).toFixed(2)}`
                                  : `Unscored / ${comp.max_points.toFixed(2)}`}
                              </td>
                              <td className="px-3 py-2 tabular-nums text-muted">
                                {typeof comp.deduction === 'number'
                                  ? `-${comp.deduction.toFixed(2)}`
                                  : '—'}
                              </td>
                              <td className="px-3 py-2 text-[11.5px] text-muted">
                                {displayText(comp.rule, '—')}
                                {comp.threshold ? ` · ${comp.threshold}` : ''}
                              </td>
                              <td className="px-3 py-2 text-muted">{displayText(comp.reason, '—')}</td>
                            </tr>
                            {comp.sub_measurements && comp.sub_measurements.length > 0 && (
                              <tr className="border-t border-line bg-raised/15">
                                <td colSpan={7} className="px-3 py-2">
                                  <SubMeasurementsTable
                                    rows={comp.sub_measurements}
                                    emptyMessage="No sub-measurements."
                                  />
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {scoring.note && <p className="text-[12px] text-muted">{scoring.note}</p>}
                </>
              ) : (
                <p className="text-sm text-muted">
                  Unscored — this legacy submission does not include a weighted consistency score breakdown.
                </p>
              )}
            </VerificationSection>

            {/* Group 9: Evidence provenance & audit history */}
            <VerificationSection
              id="provenance"
              index={9}
              title="Evidence provenance & audit history"
              icon={<History className="h-4 w-4" aria-hidden="true" />}
              badge={
                <span className="text-[12px] font-normal text-muted">
                  {current.history.length} audit events
                </span>
              }
              open={openGroups.provenance}
              onToggle={toggleGroup}
            >
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-4">
                <DetailField
                  labelText="Capture session ID"
                  value={
                    <span className="font-mono text-[12px]">
                      {displayText(
                        current.capture_session_id ?? metadataRecords[0]?.provenance.capture_session_id,
                      )}
                    </span>
                  }
                />
                <DetailField labelText="Policy version" value={displayText(policyVersion)} />
                <DetailField labelText="Device attestation" value="UNAVAILABLE" />
                <DetailField
                  labelText="Original file preserved"
                  value={
                    metadataRecords.length > 0
                      ? displayText(metadataRecords.every((r) => r.provenance.original_file_preserved === true))
                      : 'Unavailable'
                  }
                />
              </dl>

              {metadataRecords.length > 0 && (
                <div className="overflow-x-auto rounded-[8px] border border-line">
                  <table className="w-full text-left text-[12.5px]">
                    <thead className="bg-raised/60 text-[11.5px] font-semibold text-muted">
                      <tr>
                        <th className="px-3 py-2">Photo</th>
                        <th className="px-3 py-2">Original preserved</th>
                        <th className="px-3 py-2">Server hash verified</th>
                        <th className="px-3 py-2">SHA-256</th>
                        <th className="px-3 py-2">Attestation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {metadataRecords.map((r, idx) => (
                        <tr key={`${r.evidence_type}-${r.fingerprints.sha256 ?? idx}`} className="border-t border-line align-top">
                          <td className="px-3 py-2 font-medium text-ink">
                            {formatRoleLabel(r.evidence_type)}
                          </td>
                          <td className="px-3 py-2 text-ink">
                            {displayText(r.provenance.original_file_preserved)}
                          </td>
                          <td className="px-3 py-2 text-ink">
                            {displayText(r.provenance.server_hash_verified)}
                          </td>
                          <td
                            className="px-3 py-2 font-mono text-[11.5px] text-muted"
                            title={r.fingerprints.sha256 ?? undefined}
                          >
                            {truncateHash(r.fingerprints.sha256)}
                          </td>
                          <td className="px-3 py-2 text-muted">
                            {displayText(r.provenance.device_attestation, 'UNAVAILABLE')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="border-t border-line pt-2">
                <h4 className="mb-1.5 text-[12px] font-semibold text-muted">Audit history</h4>
                {current.history.length === 0 ? (
                  <p className="text-sm text-muted">No review history recorded yet.</p>
                ) : (
                  <ul className="flex flex-col gap-1.5 text-[13px] text-ink">
                    {current.history.map((h, i) => (
                      <li key={`${h.at}-${h.action}-${i}`}>
                        <span className="text-muted">{formatIstShort(h.at)}</span> ·{' '}
                        <strong>{label(h.action)}</strong> by {h.role}
                        {h.by ? ` (${h.by})` : ''}
                        {h.remarks ? `: ${h.remarks}` : ''}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </VerificationSection>
          </div>

          {/* 3. Human Review Actions */}
          {current.can_review && (
            <div className={cardClass}>
              <label className="text-sm font-semibold text-ink" htmlFor="review-remarks">
                Reviewer remarks (required except for a clean approval)
              </label>
              <textarea
                id="review-remarks"
                className={`${inputClass} mt-1.5 min-h-[88px]`}
                value={remarks}
                maxLength={500}
                onChange={(e) => setRemarks(e.target.value)}
              />
              <div className="mt-2.5 flex flex-wrap gap-2">
                {ACTIONS.filter(([a]) => !(a === 'escalate' && current.review_status === 'ESCALATED')).map(
                  ([action, text]) => (
                    <button
                      key={action}
                      type="button"
                      className={`${buttonClass} cursor-pointer hover:bg-raised`}
                      disabled={review.isPending}
                      onClick={() => review.mutate({ id: current.evidence_id, action })}
                    >
                      {text}
                    </button>
                  ),
                )}
              </div>
              {review.error && (
                <ErrorNote message={getApiErrorMessage(review.error, 'The decision was not saved')} />
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
};
