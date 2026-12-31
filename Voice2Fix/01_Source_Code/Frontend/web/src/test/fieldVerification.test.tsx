import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import FieldVerificationPage from '../pages/FieldVerificationPage';
import { apiClient } from '../api/client';
import type { EvidenceCase } from '../api/evidence';
import { TranslatorProvider } from '../i18n/TranslatorProvider';

const row = {
  evidence_id: 'EVD-1', ticket_id: 'GRV-DEMO-002', version: 1, department: 'Electricity', officer_name: 'Power',
  category: 'Streetlight', created_at: '2026-12-30T10:00:00Z', review_status: 'PENDING_REVIEW', overall: 'SUSPICIOUS',
  priority: 'HIGH', duplicate_warning: true, location_status: 'GPS_NOT_AVAILABLE', timestamp_status: 'MISSING',
};
const detail = {
  grievance: { ticket_id: 'GRV-DEMO-002', description: 'Broken streetlight', category: 'Streetlight', location: 'Hospital', department: 'Electricity', status: 'ASSIGNED' },
  complaint_photos: [], blocked_reason: null,
  submissions: [{
    ...row, description: 'Fixed', completion_date: '2026-12-30', remarks: '', recommended_action: 'Inspect', caveat: 'Not proof.',
    can_review: true, photos: [], matches: [], ai: { available: false },
    findings: [{ category: 'SUSPICIOUS', check: 'reuse:after', message: 'Exact image match.' }],
    location: { status: 'GPS_NOT_AVAILABLE', distance_m: null, tolerance_m: 300 },
    timestamps: { status: 'MISSING', uploaded_at: '2026-12-30T10:00:00Z', claimed_completion: '2026-12-30', photos: [] },
    history: [],
  }],
};

const extendedCase: EvidenceCase = {
  evidence_id: 'EVD-2026-EXT04',
  ticket_id: 'GRV-EXT-04',
  version: 2,
  review_status: 'PENDING_REVIEW',
  overall: 'MATCHED',
  department: 'Roads',
  category: 'Pothole',
  officer_name: 'A. Patil',
  created_at: '2026-12-30T10:00:00Z',
  description: 'Filled pothole with hot-mix asphalt',
  completion_date: '2026-12-30',
  remarks: 'Compact rolled',
  repair_type: 'PERMANENT',
  recommended_action: 'Approve after checking before/after photos.',
  caveat: 'Automated checks are decision support only.',
  can_review: false,
  capture_session_id: 'SESS-001',
  photos: [{ att_id: 'ATT-A1', role: 'after', file_uri: '/api/media/a1.jpg', sha256: 'a'.repeat(64) }],
  complaint_photos: [{ att_id: 'ATT-C1', role: 'complaint', file_uri: '/api/media/c1.jpg' }],
  findings: [
    { category: 'MATCHED', check: 'location', message: 'Submitted GPS is within 18 m.' },
    { category: 'UNCERTAIN', check: 'reuse:after', message: 'Shares partial features with earlier repair.' },
  ],
  matches: [{
    role: 'after',
    match_type: 'POSSIBLE_MATCH',
    score: 0.42,
    method: 'orb-alignment+correlation',
    threshold: '>= 0.35',
    matched_evidence_id: 'EVD-OLD-1',
    matched_ticket_id: 'GRV-OLD-9',
    matched_at: '2026-12-10T09:00:00Z',
  }],
  location: {
    status: 'LOCATION_MATCH',
    distance_m: 18.4,
    tolerance_m: 300,
    submitted: { latitude: 19.076, longitude: 72.8777, accuracy_m: 12.5 },
    photo_gps: [{ role: 'after', latitude: 19.0761, longitude: 72.8778 }],
  },
  timestamps: {
    status: 'CONSISTENT',
    uploaded_at: '2026-12-30T10:05:00Z',
    registered_at: '2026-12-29T08:00:00Z',
    claimed_completion: '2026-12-30',
    photos: [{ role: 'after', captured_at: '2026-12-30T10:00:00Z', assumed_ist: false, software: null }],
  },
  ai: {
    available: true,
    model: 'vision-test-v1',
    observations: 'Road patch appears filled.',
    limitations: 'Shadows obscure far edge.',
    before_matches_complaint: 'yes',
    same_location: 'yes',
    improvement: 'yes',
  },
  metadata_records: [{
    evidence_id: 'EVD-2026-EXT04',
    case_id: 'GRV-EXT-04',
    work_order_id: 'WO-EXT-04',
    evidence_type: 'AFTER',
    capture_source: 'LIVE_CAMERA',
    officer: { officer_id: 'USR-1', department_id: 'D021', department: 'Roads' },
    location: { latitude: 19.076, longitude: 72.8777, accuracy_meters: 12.5, altitude_meters: null, source: 'DEVICE_GPS', distance_from_complaint_meters: 18.4 },
    camera_orientation: { heading_degrees: 120.5, pitch_degrees: -10.2, roll_degrees: 1.5, heading_reference: 'UNSPECIFIED', source: 'DEVICE_SENSOR', calibration_status: 'UNAVAILABLE' },
    timestamps: { captured_at: '2026-12-30T10:00:00Z', uploaded_at: '2026-12-30T10:05:00Z', capture_time_source: 'DEVICE_CLOCK', exif_datetime_original: null, timezone: 'Asia/Kolkata' },
    image: { format: 'JPEG', width: 1280, height: 720, file_size_bytes: 204800, exif_orientation: 1, image_orientation_label: 'LANDSCAPE', camera_make: null, camera_model: null, focal_length_mm: null, iso: null, exposure_time: null, aperture: null, software: 'Snapseed', edited_hint: true },
    fingerprints: { sha256: '1234567890abcdef1234567890abcdef12345678', phash: 'abcd1234', dhash: 'efgh5678', keypoints_count: 500, feature_descriptor_id: 'FD-1234567890AB', embedding_id: null },
    quality: { blur_measurement: 145.2, brightness_mean: 118.6, target_visibility: 'HIGH', occlusion: 'LOW', quality_issues: [] },
    edited_hint: true,
    metadata_availability: 'PARTIAL',
    provenance: { capture_session_id: 'SESS-001', original_file_preserved: true, server_hash_verified: true, device_attestation: 'UNAVAILABLE' },
  }],
  camera_viewpoint: {
    before_orientation: { heading_deg: 112.3, pitch_deg: -5.7, roll_deg: -0.6 },
    after_orientation: { heading_deg: 120.5, pitch_deg: -10.2, roll_deg: 1.5 },
    heading_diff_deg: 8.2,
    pitch_diff_deg: 4.5,
    roll_diff_deg: 2.1,
    camera_position_distance_m: 2.4,
    homography_inliers: 42,
    inlier_ratio: 0.62,
    homography_overlap_pct: 58.5,
    perspective_consistency: 'CONSISTENT',
    assessment: 'SIMILAR_VIEWPOINT',
    thresholds: { heading_similar_deg: 25, pitch_similar_deg: 15, roll_similar_deg: 15 },
    note: 'Viewpoint closely matches the before photo.',
  },
  environmental_matching: {
    stable_feature_assessment: 'CONSISTENT',
    inliers: 42,
    inlier_ratio: 0.62,
    overlap_ratio: 0.585,
    method: 'orb-alignment+correlation',
    features_to_compare: ['curbstone', 'shopfront'],
    non_penalized_changes: ['vehicles', 'lighting'],
  },
  department_checklist: {
    domain: 'Roads & Public Works',
    visual_checks: ['Surface leveled'],
    stable_landmarks: ['curbstone'],
    supporting_evidence_requested: ['Wide angle photo'],
    non_penalized_changes: ['traffic'],
    photographic_limits: ['Cannot verify asphalt thickness'],
  },
  scoring: {
    policy_version: 'v2.1',
    assessment: 'PLAUSIBLE_REPAIR',
    earned_score: 66,
    max_available_points: 80,
    normalized_score: 82.5,
    evidence_coverage_pct: 75,
    total_deduction: 14,
    human_review_required: true,
    auto_close_allowed: false,
    note: 'Score normalizes over measurable components only.',
    components: [
      {
        key: 'camera_angle_consistency',
        label: 'Camera angle consistency',
        status: 'PASS',
        earned_points: 8,
        max_points: 10,
        deduction: 2,
        rule: 'circular_angle_diff',
        threshold: 'H<=25 P<=15 R<=15',
        reason: 'Small pitch offset.',
        sub_measurements: [
          { key: 'heading', label: 'Heading delta', status: 'PASS', max_points: 3, earned_points: 2.8, deduction: 0.2, measured_value: 8.2, rule: 'heading_diff', threshold: '<= 25 deg', reason: 'Aligned' },
          { key: 'pitch', label: 'Pitch delta', status: 'PASS', max_points: 3, earned_points: 2.6, deduction: 0.4, measured_value: 4.5, rule: 'pitch_diff', threshold: '<= 15 deg', reason: 'Minor tilt' },
          { key: 'roll', label: 'Roll delta', status: 'PASS', max_points: 2, earned_points: 1.9, deduction: 0.1, measured_value: 2.1, rule: 'roll_diff', threshold: '<= 15 deg', reason: 'Level' },
          { key: 'scene_alignment', label: 'Scene alignment', status: 'PASS', max_points: 2, earned_points: 0.7, deduction: 1.3, measured_value: 42, rule: 'homography_inliers', threshold: '>= 20', reason: 'Stable curb' },
        ],
      },
    ],
  },
  history: [{ at: '2026-12-30T10:05:00Z', action: 'SUBMITTED', by: 'U-1', role: 'department', remarks: 'Uploaded from site' }],
};

beforeEach(() => {
  vi.restoreAllMocks();
});

afterEach(() => {
  cleanup();
});

describe('Field verification', () => {
  it('lists a suspicious case and sends the reviewer decision', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => ({
      data: url.startsWith('/evidence') ? { counts: { suspicious: 1 }, cases: [row] } : detail,
    }) as never);
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} } as never);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <FieldVerificationPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Duplicate warning')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Review' }));
    expect(await screen.findByText('Exact image match.')).toBeTruthy();
    expect(screen.getByText(/no vision model answered/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Reviewer remarks/), { target: { value: 'Send a fresh photo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Request more evidence' }));
    await vi.waitFor(() => expect(post).toHaveBeenCalledWith('/evidence/EVD-1/review', { action: 'request_more', remarks: 'Send a fresh photo' }));
  });

  it('renders Extension 04 summary score, 9 collapsed-by-default sections, expand/collapse all, and prefills SubmitEvidenceForm', async () => {
    const extRow = {
      evidence_id: extendedCase.evidence_id,
      ticket_id: extendedCase.ticket_id,
      version: 2,
      department: 'Roads',
      officer_name: 'A. Patil',
      category: 'Pothole',
      created_at: '2026-12-30T10:00:00Z',
      review_status: 'PENDING_REVIEW',
      overall: 'MATCHED',
      priority: 'MEDIUM',
      duplicate_warning: false,
      location_status: 'LOCATION_MATCH',
      timestamp_status: 'CONSISTENT',
      normalized_score: 82.5,
      evidence_coverage_pct: 75,
      assessment: 'PLAUSIBLE_REPAIR',
      viewpoint_assessment: 'SIMILAR',
      policy_version: 'v2.1',
    };
    const galleryItem = {
      ticket_id: extendedCase.ticket_id,
      summary_en: 'Deep pothole near bus stop',
      category: 'Pothole',
      subcategory: 'Surface damage',
      department_id: 'roads',
      department: 'Roads',
      location: 'Main Rd',
      status: 'ASSIGNED',
      priority_band: 'MEDIUM',
      priority_score: 60,
      before_images: [{ url: '/api/media/c1.jpg', source: 'citizen_upload' }],
      after_images: [{ url: '/api/media/a1.jpg', source: 'field_evidence_after' }],
      total_images: 2,
      has_before: true,
      has_after: true,
      has_pair: true,
      has_analyzer: true,
      work_orders: [],
      ai_verifications: [],
      vision_notes: [],
      formal_evidence: {
        evidence_id: extendedCase.evidence_id,
        version: 2,
        review_status: 'PENDING_REVIEW',
        overall: 'MATCHED',
        repair_type: 'PERMANENT',
        matched_count: 1,
        suspicious_count: 0,
        uncertain_count: 1,
        findings_count: 2,
        duplicate_warning: false,
        normalized_score: 82.5,
        evidence_coverage_pct: 75,
        assessment: 'PLAUSIBLE_REPAIR',
        viewpoint_assessment: 'SIMILAR',
        policy_version: 'v2.1',
      },
    };

    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.startsWith('/evidence/gallery')) {
        return { data: { counts: { all: 1, both: 1 }, items: [galleryItem] } } as never;
      }
      if (url.startsWith('/evidence?')) {
        return { data: { counts: { all: 1 }, cases: [extRow] } } as never;
      }
      return {
        data: {
          grievance: {
            ticket_id: extendedCase.ticket_id,
            description: 'Deep pothole near bus stop',
            category: 'Pothole',
            location: 'Main Rd',
            department: 'Roads',
            status: 'ASSIGNED',
          },
          complaint_photos: extendedCase.complaint_photos ?? [],
          submissions: [extendedCase],
          blocked_reason: null,
        },
      } as never;
    });

    const { container } = render(
      <MemoryRouter>
        <TranslatorProvider>
          <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
            <FieldVerificationPage />
          </QueryClientProvider>
        </TranslatorProvider>
      </MemoryRouter>,
    );

    // Gallery card + queue table show normalized score & coverage separately
    expect((await screen.findAllByText(/82\.50 \/ 100/)).length).toBeGreaterThanOrEqual(2);
    expect((await screen.findAllByText(/75\.00%/)).length).toBeGreaterThanOrEqual(2);
    expect((await screen.findAllByText('Plausible repair')).length).toBeGreaterThanOrEqual(2);
    expect((await screen.findAllByText('Viewpoint: Similar')).length).toBeGreaterThanOrEqual(2);

    // Open EvidenceDetail via the formal queue Review button
    const reviewButtons = screen.getAllByRole('button', { name: 'Review' });
    fireEvent.click(reviewButtons[reviewButtons.length - 1]);

    expect(await screen.findByText('Human review required — AI cannot close this grievance.')).toBeTruthy();
    expect(screen.getByText(/Not uploaded separately/)).toBeTruthy();
    expect(screen.getAllByText('UNAVAILABLE').length).toBeGreaterThanOrEqual(1);

    // All 9 technical <details> groups start collapsed
    const detailsEls = Array.from(container.querySelectorAll('details'));
    expect(detailsEls).toHaveLength(9);
    expect(detailsEls.every((d) => !d.open)).toBe(true);

    // Expand all -> open all 9
    fireEvent.click(screen.getByRole('button', { name: 'Expand all' }));
    expect(detailsEls.every((d) => d.open)).toBe(true);
    expect(screen.getAllByText('Heading delta')).toHaveLength(2);
    expect(screen.getAllByText('Scene alignment')).toHaveLength(2);
    expect(screen.getAllByText('orb-alignment+correlation').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Snapseed/)).toHaveLength(2);

    // Collapse all -> close all 9
    fireEvent.click(screen.getByRole('button', { name: 'Collapse all' }));
    expect(detailsEls.every((d) => !d.open)).toBe(true);

    // Submit field evidence button on card prefills defaultTicketId
    const submitBtns = screen.getAllByRole('button', { name: 'Submit field evidence' });
    fireEvent.click(submitBtns[submitBtns.length - 1]);
    const ticketInput = await screen.findByLabelText('Grievance ID', { selector: 'input[name="ticket_id"]' });
    expect((ticketInput as HTMLInputElement).value).toBe('GRV-EXT-04');
  });

  it('shows Unscored and Unavailable when scoring is null and optional metadata is absent', async () => {
    const nullScoreCase: EvidenceCase = {
      ...extendedCase,
      evidence_id: 'EVD-NULL-1',
      scoring: {
        ...extendedCase.scoring!,
        normalized_score: null,
        evidence_coverage_pct: 0,
        assessment: 'INSUFFICIENT_EVIDENCE',
        components: [],
      },
      camera_viewpoint: null,
      environmental_matching: null,
      department_checklist: null,
      metadata_records: [],
    };

    vi.spyOn(apiClient, 'get').mockImplementation(async (url: string) => {
      if (url.startsWith('/evidence?')) {
        return { data: { counts: { all: 1 }, cases: [{ ...row, evidence_id: 'EVD-NULL-1', ticket_id: 'GRV-NULL' }] } } as never;
      }
      if (url.startsWith('/evidence/gallery')) {
        return { data: { counts: { all: 0 }, items: [] } } as never;
      }
      return {
        data: {
          grievance: { ticket_id: 'GRV-NULL', description: 'Missing data test', category: 'Water', location: '', department: 'Water', status: 'ASSIGNED' },
          complaint_photos: [],
          submissions: [nullScoreCase],
          blocked_reason: null,
        },
      } as never;
    });

    render(
      <MemoryRouter>
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
          <FieldVerificationPage />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/Score: Unscored/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Review' }));
    expect((await screen.findAllByText('Unscored')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('0.00%')).toHaveLength(2);
  });
});
