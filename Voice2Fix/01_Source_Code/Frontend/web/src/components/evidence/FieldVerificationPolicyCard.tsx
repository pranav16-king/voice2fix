import React, { useEffect, useId, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Camera,
  ChevronDown,
  Lock,
  RefreshCw,
  Save,
  ShieldCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import { getApiErrorMessage } from '../../api/client';
import {
  fetchFieldVerificationPolicy,
  updateFieldVerificationPolicy,
  type FieldVerificationPolicy,
} from '../../api/evidence';
import { useAuthStore } from '../../store/auth';
import { formatIstTimestamp } from '../../utils/formatters';
import { ErrorBanner } from '../cmd/CommandPrimitives';
import {
  Button,
  Card,
  Input,
  SkeletonCard,
  StatusChip,
} from '../ui/Primitives';

type ToggleKey =
  | 'require_before_after_photos'
  | 'enable_duplicate_detection'
  | 'enable_crop_detection'
  | 'enable_location_verification'
  | 'enable_timestamp_verification'
  | 'enable_ai_visual_assessment';

type NumericKey =
  | 'location_match_m'
  | 'location_tolerance_m'
  | 'plausible_score_threshold'
  | 'heading_similar_deg'
  | 'pitch_similar_deg'
  | 'roll_similar_deg'
  | 'phash_max_distance'
  | 'copy_correlation_min';

interface ToggleFieldDef {
  key: ToggleKey;
  label: string;
  description: string;
}

interface NumericFieldDef {
  key: NumericKey;
  label: string;
  hint: string;
  min: number;
  max: number;
  step: string;
  integer?: boolean;
}

const TOGGLE_FIELDS: readonly ToggleFieldDef[] = [
  {
    key: 'require_before_after_photos',
    label: 'Require before & after photos',
    description: 'Submissions must include both a before-repair photo and an after-repair photo.',
  },
  {
    key: 'enable_duplicate_detection',
    label: 'Enable duplicate image detection',
    description: 'Compare uploaded photos against previously submitted evidence using SHA-256 and perceptual hashes.',
  },
  {
    key: 'enable_crop_detection',
    label: 'Enable cropped image detection',
    description: 'Use local feature alignment and pixel correlation to flag cropped, resized, or re-saved copies.',
  },
  {
    key: 'enable_location_verification',
    label: 'Enable location verification',
    description: 'Check submitted GPS and image metadata coordinates against the complaint location.',
  },
  {
    key: 'enable_timestamp_verification',
    label: 'Enable timestamp verification',
    description: 'Validate photo capture timestamps against complaint registration, repair date, and upload time.',
  },
  {
    key: 'enable_ai_visual_assessment',
    label: 'Enable AI visual assessment',
    description: 'Request provisional visual comparison notes when a vision provider is available.',
  },
];

const NUMERIC_FIELDS: readonly NumericFieldDef[] = [
  {
    key: 'location_match_m',
    label: 'Location match radius (m)',
    hint: 'Distance within which coordinates count as a direct match',
    min: 0,
    max: 10000,
    step: '1',
  },
  {
    key: 'location_tolerance_m',
    label: 'Location tolerance radius (m)',
    hint: 'Maximum distance allowed for an approximate location match',
    min: 0,
    max: 50000,
    step: '1',
  },
  {
    key: 'plausible_score_threshold',
    label: 'Plausible evidence threshold',
    hint: 'Normalized score threshold (0–100) for plausible evidence assessment',
    min: 0,
    max: 100,
    step: '1',
  },
  {
    key: 'heading_similar_deg',
    label: 'Heading similarity threshold (°)',
    hint: 'Maximum compass heading difference between before and after shots',
    min: 0,
    max: 180,
    step: '1',
  },
  {
    key: 'pitch_similar_deg',
    label: 'Pitch similarity threshold (°)',
    hint: 'Maximum camera pitch tilt difference between before and after shots',
    min: 0,
    max: 180,
    step: '1',
  },
  {
    key: 'roll_similar_deg',
    label: 'Roll similarity threshold (°)',
    hint: 'Maximum camera roll difference between before and after shots',
    min: 0,
    max: 180,
    step: '1',
  },
  {
    key: 'phash_max_distance',
    label: 'pHash max distance',
    hint: 'Maximum Hamming distance (0–32) treated as a perceptual match',
    min: 0,
    max: 32,
    step: '1',
    integer: true,
  },
  {
    key: 'copy_correlation_min',
    label: 'Copy correlation min',
    hint: 'Minimum aligned pixel correlation (0.5–1.0) to flag a copy or crop',
    min: 0.5,
    max: 1,
    step: '0.01',
  },
];

type PolicyDraft = Pick<FieldVerificationPolicy, ToggleKey> & Record<NumericKey, string>;

function isFieldVerificationPolicy(value: unknown): value is FieldVerificationPolicy {
  if (!value || typeof value !== 'object') return false;
  const candidate = value as Partial<FieldVerificationPolicy>;
  return (
    typeof candidate.policy_version === 'string' &&
    candidate.policy_version.trim().length > 0 &&
    typeof candidate.location_match_m === 'number' &&
    Number.isFinite(candidate.location_match_m) &&
    typeof candidate.location_tolerance_m === 'number' &&
    Number.isFinite(candidate.location_tolerance_m)
  );
}

function policyToDraft(policy: FieldVerificationPolicy): PolicyDraft {
  return {
    require_before_after_photos: policy.require_before_after_photos,
    enable_duplicate_detection: policy.enable_duplicate_detection,
    enable_crop_detection: policy.enable_crop_detection,
    enable_location_verification: policy.enable_location_verification,
    enable_timestamp_verification: policy.enable_timestamp_verification,
    enable_ai_visual_assessment: policy.enable_ai_visual_assessment,
    location_match_m: String(policy.location_match_m),
    location_tolerance_m: String(policy.location_tolerance_m),
    plausible_score_threshold: String(policy.plausible_score_threshold),
    heading_similar_deg: String(policy.heading_similar_deg),
    pitch_similar_deg: String(policy.pitch_similar_deg),
    roll_similar_deg: String(policy.roll_similar_deg),
    phash_max_distance: String(policy.phash_max_distance),
    copy_correlation_min: String(policy.copy_correlation_min),
  };
}

export const FieldVerificationPolicyCard: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const isAdmin = user?.role === 'admin';
  const panelId = useId();

  const [isExpanded, setIsExpanded] = useState(false);
  const [draft, setDraft] = useState<PolicyDraft | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const policyQuery = useQuery({
    queryKey: ['evidence', 'policy'],
    queryFn: fetchFieldVerificationPolicy,
    staleTime: 30_000,
    retry: 1,
  });

  const policy = isFieldVerificationPolicy(policyQuery.data) ? policyQuery.data : undefined;

  useEffect(() => {
    if (policy) {
      setDraft(policyToDraft(policy));
      setValidationError(null);
    } else {
      setDraft(null);
    }
  }, [policy]);

  const saveMutation = useMutation({
    mutationFn: (payload: Partial<FieldVerificationPolicy>) =>
      updateFieldVerificationPolicy(payload),
    onSuccess: (updated) => {
      setDraft(policyToDraft(updated));
      setValidationError(null);
      queryClient.setQueryData(['evidence', 'policy'], updated);
      toast.success(`Field verification policy ${updated.policy_version} saved`);
      void queryClient.invalidateQueries({ queryKey: ['evidence', 'policy'] });
    },
    onError: (err) => {
      toast.error(getApiErrorMessage(err, 'Unable to update field verification policy'));
    },
  });

  const handleToggle = (key: ToggleKey) => {
    if (!isAdmin) return;
    setDraft((prev) => (prev ? { ...prev, [key]: !prev[key] } : prev));
    setValidationError(null);
  };

  const handleNumericChange = (key: NumericKey, value: string) => {
    if (!isAdmin) return;
    setDraft((prev) => (prev ? { ...prev, [key]: value } : prev));
    setValidationError(null);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft || !isAdmin) return;

    const numericValues = {} as Record<NumericKey, number>;
    for (const field of NUMERIC_FIELDS) {
      const raw = draft[field.key].trim();
      const parsed = Number(raw);
      if (raw === '' || !Number.isFinite(parsed)) {
        setValidationError(`${field.label} must be a valid number.`);
        return;
      }
      if (parsed < field.min || parsed > field.max) {
        setValidationError(`${field.label} must be between ${field.min} and ${field.max}.`);
        return;
      }
      if (field.integer && !Number.isInteger(parsed)) {
        setValidationError(`${field.label} must be a whole number.`);
        return;
      }
      numericValues[field.key] = parsed;
    }

    if (numericValues.location_match_m > numericValues.location_tolerance_m) {
      setValidationError('Location match radius cannot exceed the location tolerance radius.');
      return;
    }

    saveMutation.mutate({
      require_before_after_photos: draft.require_before_after_photos,
      enable_duplicate_detection: draft.enable_duplicate_detection,
      enable_crop_detection: draft.enable_crop_detection,
      enable_location_verification: draft.enable_location_verification,
      enable_timestamp_verification: draft.enable_timestamp_verification,
      enable_ai_visual_assessment: draft.enable_ai_visual_assessment,
      ...numericValues,
    });
  };

  const hasInvalidResponse = !policyQuery.isLoading && !policyQuery.error && policyQuery.data !== undefined && !policy;
  const summaryChipLabel = policy
    ? `${policy.policy_version} · ${
        policy.require_human_review_for_doubtful ? 'Human review enforced' : 'Human review status loaded'
      }`
    : policyQuery.error || hasInvalidResponse
      ? 'Policy unavailable'
      : 'Loading policy…';

  const summaryChipTone = policy ? 'neutral' : policyQuery.error || hasInvalidResponse ? 'danger' : 'neutral';

  return (
    <Card padding="none" className="overflow-hidden">
      <button
        type="button"
        aria-expanded={isExpanded}
        aria-controls={panelId}
        onClick={() => setIsExpanded((prev) => !prev)}
        className="w-full p-4 flex flex-wrap items-center justify-between gap-3 text-left bg-surface hover:bg-raised transition-colors duration-120 cursor-pointer"
      >
        <div className="flex items-start gap-3 min-w-0">
          <Camera className="w-4 h-4 text-ink shrink-0 mt-0.5" strokeWidth={1.75} aria-hidden="true" />
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold text-ink">
              Field Verification Policy
            </h2>
            <p className="text-[12px] text-muted mt-0.5">
              Photo forensics, location and timestamp thresholds, viewpoint similarity, and locked human-review guardrails
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <StatusChip label={summaryChipLabel} tone={summaryChipTone} />
          <ChevronDown
            className={`w-4 h-4 text-muted transition-transform duration-150 ${
              isExpanded ? 'rotate-180' : ''
            }`}
            strokeWidth={1.75}
            aria-hidden="true"
          />
        </div>
      </button>

      {!isExpanded && policyQuery.error ? (
        <div className="px-4 pb-4">
          <ErrorBanner
            message={getApiErrorMessage(policyQuery.error, 'Unable to fetch field verification policy')}
            onRetry={() => void policyQuery.refetch()}
          />
        </div>
      ) : null}

      {isExpanded ? (
        <div id={panelId} className="p-4 border-t border-line flex flex-col gap-5">
          {policyQuery.error ? (
            <ErrorBanner
              message={getApiErrorMessage(policyQuery.error, 'Unable to fetch field verification policy')}
              onRetry={() => void policyQuery.refetch()}
            />
          ) : null}

          {policyQuery.isLoading ? (
            <SkeletonCard lines={6} className="border-0 p-0" />
          ) : !policy || !draft ? (
            !policyQuery.error ? (
              <p className="text-[13px] text-muted">
                {hasInvalidResponse
                  ? 'The field verification policy response was incomplete or unavailable.'
                  : 'No field verification policy record is available.'}
              </p>
            ) : null
          ) : (
            <form onSubmit={handleSubmit} className="flex flex-col gap-5" noValidate>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted">
                  <StatusChip label={policy.policy_version} tone="neutral" />
                  {policy.updated_at ? (
                    <span className="font-mono-code text-[11px]">
                      Updated: {formatIstTimestamp(policy.updated_at)}
                    </span>
                  ) : null}
                  {policy.updated_by ? (
                    <span className="text-[11px]">by {policy.updated_by}</span>
                  ) : null}
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => void policyQuery.refetch()}
                  loading={policyQuery.isFetching}
                  icon={<RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />}
                >
                  Refresh
                </Button>
              </div>

              {!isAdmin ? (
                <div className="rounded-[12px] p-3 flex items-center gap-2 text-[12.5px] bg-ask-bg border border-ask/35 text-ask">
                  <Lock className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Read-only view. Admin role is required to save field verification policy changes.</span>
                </div>
              ) : null}

              {/* Verification Checks */}
              <div className="flex flex-col gap-2.5">
                <h3 className="text-[13px] font-semibold text-ink">Verification Checks</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {TOGGLE_FIELDS.map((field) => {
                    const checked = draft[field.key];
                    return (
                      <label
                        key={field.key}
                        className={`rounded-[12px] p-3 border border-line bg-raised flex items-start justify-between gap-3 ${
                          isAdmin ? 'cursor-pointer' : 'opacity-80 cursor-not-allowed'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="text-[13px] font-semibold text-ink">{field.label}</div>
                          <p className="text-[12px] text-muted mt-0.5 leading-5">{field.description}</p>
                        </div>
                        <span className="relative inline-flex items-center shrink-0 mt-0.5">
                          <input
                            type="checkbox"
                            className="sr-only peer"
                            checked={checked}
                            disabled={!isAdmin}
                            onChange={() => handleToggle(field.key)}
                          />
                          <span
                            aria-hidden="true"
                            className={`w-10 h-6 rounded-full border transition-colors duration-150 flex items-center px-0.5 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${
                              checked
                                ? 'bg-accent border-transparent justify-end'
                                : 'bg-surface border-line justify-start'
                            }`}
                          >
                            <span
                              className={`w-4 h-4 rounded-full transition-transform duration-150 ${
                                checked ? 'bg-on-accent' : 'bg-muted'
                              }`}
                            />
                          </span>
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>

              {/* Locked Server-Enforced Guardrails */}
              <div className="flex flex-col gap-2.5">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-block" strokeWidth={1.75} aria-hidden="true" />
                  <h3 className="text-[13px] font-semibold text-ink">Server-Locked Safety Guardrails</h3>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  <div className="rounded-[12px] p-3 border border-line bg-raised flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-[13px] font-semibold text-ink">
                        <Lock className="w-3.5 h-3.5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
                        <span>
                          Require human review for doubtful evidence (
                          {policy.require_human_review_for_doubtful ? 'Always ON' : 'OFF'})
                        </span>
                      </div>
                      <p className="text-[12px] text-muted mt-0.5 leading-5">
                        Doubtful, incomplete, or flagged evidence submissions are locked server-side to require human officer review.
                      </p>
                    </div>
                    <StatusChip
                      label="Locked"
                      tone="danger"
                      icon={<Lock className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />}
                    />
                  </div>

                  <div className="rounded-[12px] p-3 border border-line bg-raised flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-[13px] font-semibold text-ink">
                        <Lock className="w-3.5 h-3.5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden="true" />
                        <span>
                          Automatic repair closure by AI (
                          {policy.auto_close_by_ai ? 'ON' : 'Always OFF — Disabled · Locked'})
                        </span>
                      </div>
                      <p className="text-[12px] text-muted mt-0.5 leading-5">
                        AI visual observations are strictly advisory and can never automatically close a grievance.
                      </p>
                    </div>
                    <StatusChip
                      label="Locked"
                      tone="danger"
                      icon={<Lock className="w-3 h-3" strokeWidth={1.75} aria-hidden="true" />}
                    />
                  </div>
                </div>
              </div>

              {/* Numeric Thresholds */}
              <div className="flex flex-col gap-2.5">
                <h3 className="text-[13px] font-semibold text-ink">Thresholds &amp; Matching Parameters</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  {NUMERIC_FIELDS.map((field) => (
                    <Input
                      key={field.key}
                      label={field.label}
                      type="number"
                      min={field.min}
                      max={field.max}
                      step={field.step}
                      disabled={!isAdmin}
                      value={draft[field.key]}
                      onChange={(e) => handleNumericChange(field.key, e.target.value)}
                      hint={field.hint}
                    />
                  ))}
                </div>
              </div>

              {validationError ? (
                <div
                  role="alert"
                  className="rounded-[8px] px-3 py-2 text-[12.5px] bg-block-bg border border-block text-block"
                >
                  {validationError}
                </div>
              ) : null}

              <div className="flex justify-end pt-1">
                <Button
                  type="submit"
                  disabled={!isAdmin}
                  loading={saveMutation.isPending}
                  icon={<Save className="w-4 h-4" strokeWidth={1.75} />}
                >
                  Save Field Verification Policy
                </Button>
              </div>
            </form>
          )}
        </div>
      ) : null}
    </Card>
  );
};
