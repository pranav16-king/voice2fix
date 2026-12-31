import { apiClient } from './client';

export interface FieldVerificationPolicy {
  policy_version: string;
  require_before_after_photos: boolean;
  enable_duplicate_detection: boolean;
  enable_crop_detection: boolean;
  enable_location_verification: boolean;
  enable_timestamp_verification: boolean;
  enable_ai_visual_assessment: boolean;
  require_human_review_for_doubtful: boolean; // locked true server-side
  auto_close_by_ai: boolean; // locked false server-side
  location_match_m: number;
  location_tolerance_m: number;
  plausible_score_threshold: number;
  heading_similar_deg: number;
  pitch_similar_deg: number;
  roll_similar_deg: number;
  phash_max_distance: number;
  copy_correlation_min: number;
  updated_at?: string | null;
  updated_by?: string | null;
}

export interface EvidencePhoto {
  att_id: string;
  file_uri: string;
  thumbnail_uri?: string | null;
  role?: string;
  photo_id?: string;
  sha256?: string;
  quality_issues?: string[];
}

export interface EvidenceFinding {
  category: 'MATCHED' | 'SUSPICIOUS' | 'UNCERTAIN';
  check: string;
  message: string;
}

export interface EvidenceMatch {
  role: string;
  match_type: string;
  score: number;
  photo_id?: string;
  matched_photo_id?: string;
  matched_evidence_id?: string;
  matched_ticket_id?: string;
  matched_at?: string;
  matched_att_id?: string;
  matched_thumbnail_uri?: string | null;
  method?: string;
  threshold?: string;
  phash_distance?: number | null;
  dhash_distance?: number | null;
  inliers?: number | null;
  matched_features?: number | null;
  inlier_ratio?: number | null;
  overlap_ratio?: number | null;
  correlation?: number | null;
}

export interface EvidenceMatchesResponse {
  evidence_id: string;
  matches: EvidenceMatch[];
}

export interface EvidenceLocationSubmission {
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
}

export interface EvidencePhotoGps {
  role: string;
  latitude: number | null;
  longitude: number | null;
}

export interface EvidenceLocationCheck {
  status: string;
  distance_m: number | null;
  tolerance_m: number;
  submitted?: EvidenceLocationSubmission | null;
  photo_gps?: EvidencePhotoGps[];
}

export interface EvidenceTimestampPhoto {
  role: string;
  captured_at: string | null;
  assumed_ist?: boolean | null;
  software?: string | null;
}

export interface EvidenceTimestampCheck {
  status: string;
  uploaded_at: string;
  registered_at?: string | null;
  claimed_completion: string;
  photos: EvidenceTimestampPhoto[];
}

export interface EvidenceAiAssessment {
  available: boolean;
  reason?: string | null;
  model?: string | null;
  observations?: string | null;
  limitations?: string | null;
  before_matches_complaint?: string | null;
  same_location?: string | null;
  improvement?: string | null;
  confidence?: string | number | null;
  disagreements?: string[];
}

export interface EvidenceHistoryEntry {
  at: string;
  action: string;
  by?: string;
  role: string;
  remarks: string;
}

export interface EvidenceMetadataIdentity {
  photo_id?: string | null;
  evidence_id?: string | null;
  ticket_id?: string | null;
  capture_session_id?: string | null;
  att_id?: string | null;
  role?: string | null;
}

export interface EvidenceMetadataOfficer {
  officer_id?: string | null;
  officer_name?: string | null;
  role?: string | null;
  department_id?: string | null;
  department?: string | null;
}

export interface EvidenceMetadataType {
  repair_type?: string | null;
  phase?: string | null;
  task_id?: string | null;
  category?: string | null;
  subcategory?: string | null;
}

export interface EvidenceMetadataCaptureSource {
  source?: string | null;
  app_capture?: boolean | null;
  device_platform?: string | null;
  device_model?: string | null;
  camera_facing?: string | null;
  user_agent?: string | null;
  exif_software?: string | null;
  edited_hint?: boolean | null;
}

export interface EvidenceMetadataLocation {
  submitted_latitude?: number | null;
  submitted_longitude?: number | null;
  submitted_accuracy_m?: number | null;
  exif_latitude?: number | null;
  exif_longitude?: number | null;
  altitude_m?: number | null;
  location_source?: string | null;
  distance_from_complaint_m?: number | null;
  location_status?: string | null;
}

export interface EvidenceCameraOrientation {
  heading_deg?: number | null;
  pitch_deg?: number | null;
  roll_deg?: number | null;
  compass_accuracy_deg?: number | null;
  cardinal_direction?: string | null;
  orientation_source?: string | null;
  available?: boolean | null;
}

export interface EvidenceMetadataTimestamps {
  device_captured_at?: string | null;
  exif_captured_at?: string | null;
  exif_captured_at_assumed_ist?: boolean | null;
  uploaded_at?: string | null;
  claimed_completion_date?: string | null;
  registered_at?: string | null;
  capture_to_upload_seconds?: number | null;
  status?: string | null;
}

export interface EvidenceMetadataImage {
  filename?: string | null;
  content_type?: string | null;
  file_size_bytes?: number | null;
  width?: number | null;
  height?: number | null;
  aspect_ratio?: number | null;
  file_uri?: string | null;
  thumbnail_uri?: string | null;
}

export interface EvidenceMetadataFingerprints {
  sha256?: string | null;
  phash?: string | null;
  dhash?: string | null;
  orb_keypoints_count?: number | null;
  orb_descriptors_count?: number | null;
}

export interface EvidenceMetadataQuality {
  blur_score?: number | null;
  brightness_score?: number | null;
  quality_issues?: string[];
  usable?: boolean | null;
}

export interface EvidenceMetadataAvailability {
  has_gps?: boolean | null;
  has_exif_gps?: boolean | null;
  has_device_gps?: boolean | null;
  has_orientation?: boolean | null;
  has_heading?: boolean | null;
  has_pitch?: boolean | null;
  has_roll?: boolean | null;
  has_exif_timestamp?: boolean | null;
  has_device_timestamp?: boolean | null;
  has_software_tag?: boolean | null;
  coverage_pct?: number | null;
  missing_fields?: string[];
}

export interface EvidenceMetadataProvenance {
  original_preserved?: boolean | null;
  original_sha256?: string | null;
  exif_is_untrusted_claim?: boolean | null;
  tamper_signals?: string[];
  notes?: string | null;
}

export interface EvidenceMetadataRecord {
  evidence_id: string;
  case_id: string;
  work_order_id?: string | null;
  evidence_type: string;
  capture_source: string;
  officer: {
    officer_id?: string | null;
    department_id?: string | null;
    department?: string | null;
  };
  location: {
    latitude?: number | null;
    longitude?: number | null;
    accuracy_meters?: number | null;
    altitude_meters?: number | null;
    source?: string | null;
    distance_from_complaint_meters?: number | null;
  };
  camera_orientation: {
    heading_degrees?: number | null;
    pitch_degrees?: number | null;
    roll_degrees?: number | null;
    heading_reference?: string | null;
    source?: string | null;
    calibration_status?: string | null;
  };
  timestamps: {
    captured_at?: string | null;
    uploaded_at?: string | null;
    capture_time_source?: string | null;
    exif_datetime_original?: string | null;
    timezone?: string | null;
  };
  image: {
    format?: string | null;
    width?: number | null;
    height?: number | null;
    file_size_bytes?: number | null;
    exif_orientation?: number | null;
    image_orientation_label?: string | null;
    camera_make?: string | null;
    camera_model?: string | null;
    focal_length_mm?: number | null;
    iso?: number | null;
    exposure_time?: string | null;
    aperture?: number | null;
    software?: string | null;
    edited_hint?: boolean | null;
  };
  fingerprints: {
    sha256?: string | null;
    phash?: string | null;
    dhash?: string | null;
    keypoints_count?: number | null;
    feature_descriptor_id?: string | null;
    embedding_id?: string | null;
  };
  quality: {
    blur_measurement?: number | null;
    brightness_mean?: number | null;
    target_visibility?: string | null;
    occlusion?: string | null;
    quality_issues?: string[];
  };
  edited_hint?: boolean | null;
  metadata_availability?: string | null;
  provenance: {
    capture_session_id?: string | null;
    original_file_preserved?: boolean | null;
    server_hash_verified?: boolean | null;
    device_attestation?: string | null;
  };
}

export interface CameraViewpointOrientation {
  heading_deg?: number | null;
  pitch_deg?: number | null;
  roll_deg?: number | null;
}

export interface CameraViewpointAnalysis {
  before_orientation?: CameraViewpointOrientation | null;
  after_orientation?: CameraViewpointOrientation | null;
  heading_diff_deg?: number | null;
  pitch_diff_deg?: number | null;
  roll_diff_deg?: number | null;
  camera_position_distance_m?: number | null;
  homography_inliers?: number | null;
  inlier_ratio?: number | null;
  homography_overlap_pct?: number | null;
  perspective_consistency: string;
  assessment: string;
  thresholds?: {
    heading_similar_deg?: number | null;
    pitch_similar_deg?: number | null;
    roll_similar_deg?: number | null;
  } | null;
  note?: string | null;
}

export interface EnvironmentalMatching {
  stable_feature_assessment: string;
  inliers?: number | null;
  inlier_ratio?: number | null;
  overlap_ratio?: number | null;
  method?: string | null;
  features_to_compare?: string[];
  non_penalized_changes?: string[];
}

export interface DepartmentChecklist {
  domain: string;
  visual_checks: string[];
  stable_landmarks: string[];
  supporting_evidence_requested: string[];
  non_penalized_changes: string[];
  photographic_limits: string[];
}

export interface VerificationScoreSubMeasurement {
  key: string;
  label: string;
  status: string;
  max_points: number;
  earned_points: number | null;
  deduction: number | null;
  measured_value: unknown;
  rule?: string | null;
  threshold?: string | number | null;
  reason?: string | null;
  evidence_ref?: string | null;
  policy_version?: string | null;
}

export interface VerificationScoreComponent {
  key: string;
  label: string;
  status: string;
  max_points: number;
  measurable_max_points?: number | null;
  earned_points: number | null;
  deduction: number | null;
  measured_value?: unknown;
  rule?: string | null;
  threshold?: string | number | null;
  reason?: string | null;
  evidence_ref?: string | null;
  policy_version?: string | null;
  sub_measurements?: VerificationScoreSubMeasurement[];
}

export interface VerificationScoring {
  policy_version: string;
  assessment: string;
  plausible_score_threshold?: number;
  earned_score: number;
  max_available_points: number;
  total_possible_points?: number;
  normalized_score: number | null;
  evidence_coverage_pct: number;
  total_deduction: number;
  components: VerificationScoreComponent[];
  reasons?: string[];
  human_review_required: boolean;
  auto_close_allowed: boolean;
  note: string;
}

export interface EvidenceCase {
  evidence_id: string;
  ticket_id: string;
  version: number;
  review_status: string;
  overall: string;
  department_id?: string | null;
  department?: string | null;
  category?: string | null;
  task_id?: string | null;
  task_title?: string | null;
  officer_id?: string | null;
  officer_name: string;
  created_at: string;
  description: string;
  completion_date: string;
  remarks: string;
  repair_type?: 'TEMPORARY' | 'PERMANENT';
  device_captured_at?: string | null;
  reopen_count?: number | null;
  recommended_action: string;
  caveat: string;
  can_review: boolean;
  priority?: string | null;
  photos: EvidencePhoto[];
  complaint_photos?: EvidencePhoto[];
  findings: EvidenceFinding[];
  matches: EvidenceMatch[];
  location: EvidenceLocationCheck;
  timestamps: EvidenceTimestampCheck;
  ai: EvidenceAiAssessment;
  history: EvidenceHistoryEntry[];
  capture_session_id?: string | null;
  work_order_id?: string | null;
  before_is_citizen_baseline?: boolean;
  metadata_records?: EvidenceMetadataRecord[];
  camera_viewpoint?: CameraViewpointAnalysis | null;
  environmental_matching?: EnvironmentalMatching | null;
  department_checklist?: DepartmentChecklist | null;
  scoring?: VerificationScoring | null;
  verification_policy?: Partial<FieldVerificationPolicy> | null;
}

export async function fetchFieldVerificationPolicy(): Promise<FieldVerificationPolicy> {
  const { data } = await apiClient.get<FieldVerificationPolicy>('/evidence/policy');
  return data;
}

export async function updateFieldVerificationPolicy(
  payload: Partial<FieldVerificationPolicy>,
): Promise<FieldVerificationPolicy> {
  const { data } = await apiClient.put<FieldVerificationPolicy>('/evidence/policy', payload);
  return data;
}

export async function fetchEvidenceMatches(evidenceId: string): Promise<EvidenceMatchesResponse> {
  const { data } = await apiClient.get<EvidenceMatchesResponse>(
    `/evidence/${encodeURIComponent(evidenceId)}/matches`,
  );
  return data;
}
