"""Extension 04: versioned verification policy, viewpoint geometry, checklists and explainable scoring.

Pure, deterministic helpers with zero hardcoded evidence or fabricated defaults.
Missing measurements stay UNAVAILABLE / None and are excluded from max_available_points.
AI never auto-closes a grievance; human review is always server-enforced.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from app.core import image_forensics as forensics
from app.core.config import get_settings
from app.core.mongo_orm import desc

logger = logging.getLogger(__name__)

SCORING_NOTE = (
    "Two decimal places provide calculation transparency, not measurement precision. "
    "Missing measurements are excluded from scoring and shown via evidence coverage."
)

DEFAULT_FIELD_VERIFICATION_POLICY: dict[str, Any] = {
    "require_before_after_photos": True,
    "enable_duplicate_detection": True,
    "enable_crop_detection": True,
    "enable_location_verification": True,
    "enable_timestamp_verification": True,
    "enable_ai_visual_assessment": True,
    "require_human_review_for_doubtful": True,
    "auto_close_by_ai": False,
    "location_match_m": 100,
    "location_tolerance_m": 300,
    "plausible_score_threshold": 85.0,
    "heading_similar_deg": 25.0,
    "pitch_similar_deg": 15.0,
    "roll_similar_deg": 15.0,
    "phash_max_distance": 6,
    "copy_correlation_min": 0.9,
    "policy_version": "V1",
}

_BOOL_KEYS = (
    "require_before_after_photos",
    "enable_duplicate_detection",
    "enable_crop_detection",
    "enable_location_verification",
    "enable_timestamp_verification",
    "enable_ai_visual_assessment",
)

_STRONG_REUSE_TYPES = {forensics.EXACT, forensics.HIGH}


def _finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return out if math.isfinite(out) else None


def _clamp_int(value: Any, lo: int, hi: int, fallback: int) -> int:
    parsed = _finite_float(value)
    if parsed is None:
        return fallback
    return max(lo, min(hi, int(round(parsed))))


def _clamp_float(value: Any, lo: float, hi: float, fallback: float, digits: int = 2) -> float:
    parsed = _finite_float(value)
    if parsed is None:
        return fallback
    return round(max(lo, min(hi, parsed)), digits)


def sanitize_policy_update(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and bound a field verification policy update, locking human-review invariants."""
    src = payload if isinstance(payload, dict) else {}
    out: dict[str, Any] = {}
    for key in _BOOL_KEYS:
        if key in src and isinstance(src[key], bool):
            out[key] = src[key]

    if "location_match_m" in src:
        out["location_match_m"] = _clamp_int(
            src["location_match_m"], 10, 5000, DEFAULT_FIELD_VERIFICATION_POLICY["location_match_m"]
        )
    if "location_tolerance_m" in src:
        min_tol = out.get("location_match_m", DEFAULT_FIELD_VERIFICATION_POLICY["location_match_m"])
        out["location_tolerance_m"] = _clamp_int(
            src["location_tolerance_m"], max(10, min_tol), 10_000,
            max(DEFAULT_FIELD_VERIFICATION_POLICY["location_tolerance_m"], min_tol),
        )
    elif "location_match_m" in out:
        if out["location_match_m"] > DEFAULT_FIELD_VERIFICATION_POLICY["location_tolerance_m"]:
            out["location_tolerance_m"] = out["location_match_m"]

    if "plausible_score_threshold" in src:
        out["plausible_score_threshold"] = _clamp_float(
            src["plausible_score_threshold"], 50.0, 99.0,
            DEFAULT_FIELD_VERIFICATION_POLICY["plausible_score_threshold"], 2,
        )
    if "heading_similar_deg" in src:
        out["heading_similar_deg"] = _clamp_float(
            src["heading_similar_deg"], 5.0, 90.0,
            DEFAULT_FIELD_VERIFICATION_POLICY["heading_similar_deg"], 1,
        )
    if "pitch_similar_deg" in src:
        out["pitch_similar_deg"] = _clamp_float(
            src["pitch_similar_deg"], 5.0, 45.0,
            DEFAULT_FIELD_VERIFICATION_POLICY["pitch_similar_deg"], 1,
        )
    if "roll_similar_deg" in src:
        out["roll_similar_deg"] = _clamp_float(
            src["roll_similar_deg"], 5.0, 45.0,
            DEFAULT_FIELD_VERIFICATION_POLICY["roll_similar_deg"], 1,
        )
    if "phash_max_distance" in src:
        out["phash_max_distance"] = _clamp_int(
            src["phash_max_distance"], 0, 32, DEFAULT_FIELD_VERIFICATION_POLICY["phash_max_distance"]
        )
    if "copy_correlation_min" in src:
        out["copy_correlation_min"] = _clamp_float(
            src["copy_correlation_min"], 0.5, 1.0,
            DEFAULT_FIELD_VERIFICATION_POLICY["copy_correlation_min"], 3,
        )

    # Server-side safety locks: cannot be disabled by stored config or admin payload.
    out["require_human_review_for_doubtful"] = True
    out["auto_close_by_ai"] = False
    return out


def _settings_baseline() -> dict[str, Any]:
    settings = get_settings()
    match_m = int(settings.evidence_location_match_m)
    tol_m = max(int(settings.evidence_location_approx_m), match_m)
    return {
        **DEFAULT_FIELD_VERIFICATION_POLICY,
        "location_match_m": match_m,
        "location_tolerance_m": tol_m,
        "phash_max_distance": int(settings.evidence_phash_max_distance),
        "copy_correlation_min": round(float(settings.evidence_copy_correlation), 3),
        "policy_version": "V1",
    }


def load_field_verification_policy(db: Any = None) -> dict[str, Any]:
    """Load latest PolicyConfig.config_json['field_verification'] over settings defaults."""
    policy = _settings_baseline()
    if db is not None:
        try:
            from app.db.models import PolicyConfig

            cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
            if cfg is not None:
                if getattr(cfg, "version", None) is not None:
                    policy["policy_version"] = f"V{cfg.version}"
                cfg_json = getattr(cfg, "config_json", None)
                if isinstance(cfg_json, dict) and isinstance(cfg_json.get("field_verification"), dict):
                    overlay = sanitize_policy_update(cfg_json["field_verification"])
                    policy.update(overlay)
                    if policy["location_tolerance_m"] < policy["location_match_m"]:
                        policy["location_tolerance_m"] = policy["location_match_m"]
        except Exception as exc:
            logger.warning("Failed to load field_verification PolicyConfig (%s)", type(exc).__name__)

    policy["require_human_review_for_doubtful"] = True
    policy["auto_close_by_ai"] = False
    return policy


def _extract_angle(data: dict[str, Any] | None, keys: tuple[str, ...], lo: float, hi: float) -> float | None:
    if not isinstance(data, dict):
        return None
    for key in keys:
        val = _finite_float(data.get(key))
        if val is not None and lo <= val <= hi:
            return val
    return None


def _extract_lat_lon(loc: dict[str, Any] | None) -> tuple[float, float] | None:
    if not isinstance(loc, dict):
        return None
    lat = _finite_float(loc.get("latitude"))
    lon = _finite_float(loc.get("longitude"))
    if lat is None or lon is None:
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon


def compare_camera_viewpoints(
    before_orient: dict[str, Any] | None,
    after_orient: dict[str, Any] | None,
    *,
    before_loc: dict[str, Any] | None = None,
    after_loc: dict[str, Any] | None = None,
    scene_pair: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare capture orientation, camera position and homography overlap honestly."""
    pol = policy or DEFAULT_FIELD_VERIFICATION_POLICY
    h_thr = float(pol.get("heading_similar_deg", 25.0))
    p_thr = float(pol.get("pitch_similar_deg", 15.0))
    r_thr = float(pol.get("roll_similar_deg", 15.0))

    b_heading = _extract_angle(before_orient, ("heading_deg", "heading", "azimuth_deg"), 0.0, 360.0)
    a_heading = _extract_angle(after_orient, ("heading_deg", "heading", "azimuth_deg"), 0.0, 360.0)
    b_pitch = _extract_angle(before_orient, ("pitch_deg", "pitch"), -90.0, 90.0)
    a_pitch = _extract_angle(after_orient, ("pitch_deg", "pitch"), -90.0, 90.0)
    b_roll = _extract_angle(before_orient, ("roll_deg", "roll"), -180.0, 180.0)
    a_roll = _extract_angle(after_orient, ("roll_deg", "roll"), -180.0, 180.0)

    heading_diff: float | None = None
    if b_heading is not None and a_heading is not None:
        raw_diff = abs(b_heading - a_heading) % 360.0
        heading_diff = round(min(raw_diff, 360.0 - raw_diff), 2)
    pitch_diff = round(abs(b_pitch - a_pitch), 2) if (b_pitch is not None and a_pitch is not None) else None
    roll_diff = round(abs(b_roll - a_roll), 2) if (b_roll is not None and a_roll is not None) else None

    b_pt = _extract_lat_lon(before_loc)
    a_pt = _extract_lat_lon(after_loc)
    cam_dist_m = (
        round(forensics.haversine_meters(b_pt[0], b_pt[1], a_pt[0], a_pt[1]), 2)
        if (b_pt is not None and a_pt is not None) else None
    )

    pair = scene_pair if isinstance(scene_pair, dict) else {}
    inliers_raw = _finite_float(pair.get("inliers"))
    homography_inliers = int(inliers_raw) if inliers_raw is not None else None
    inlier_ratio_raw = _finite_float(pair.get("inlier_ratio"))
    inlier_ratio = round(inlier_ratio_raw, 4) if inlier_ratio_raw is not None else None
    overlap_raw = _finite_float(pair.get("overlap_ratio"))
    homography_overlap_pct = round(overlap_raw * 100.0, 2) if overlap_raw is not None else None
    match_type = pair.get("match_type")

    if match_type in {None, forensics.UNKNOWN} or homography_inliers is None:
        perspective = "UNAVAILABLE"
    elif homography_inliers >= 25 and (
        (overlap_raw is not None and overlap_raw >= 0.35)
        or (inlier_ratio is not None and inlier_ratio >= 0.45)
    ):
        perspective = "CONSISTENT"
    elif homography_inliers >= 12 and (overlap_raw is None or overlap_raw >= 0.15):
        perspective = "MODERATE_SHIFT"
    else:
        perspective = "DIFFERENT_ANGLE"

    severities: list[int] = []
    for diff, thr in ((heading_diff, h_thr), (pitch_diff, p_thr), (roll_diff, r_thr)):
        if diff is None:
            continue
        if diff <= thr:
            severities.append(0)
        elif diff <= thr * 2.0:
            severities.append(1)
        else:
            severities.append(2)

    if not severities:
        assessment = "UNAVAILABLE"
        note = (
            "Camera orientation metadata is unavailable for one or both photos. "
            "Missing angles are excluded from scoring and are not treated as fraud."
        )
    else:
        worst = max(severities)
        assessment = ("SIMILAR_VIEWPOINT", "MODERATE_ANGLE_DIFF", "DIFFERENT_ANGLE")[worst]
        note = (
            "Viewpoint comparison uses device orientation sensors and/or homography overlap. "
            "Angle differences alone do not prove or disprove repair validity."
        )

    return {
        "before_orientation": {"heading_deg": b_heading, "pitch_deg": b_pitch, "roll_deg": b_roll},
        "after_orientation": {"heading_deg": a_heading, "pitch_deg": a_pitch, "roll_deg": a_roll},
        "heading_diff_deg": heading_diff,
        "pitch_diff_deg": pitch_diff,
        "roll_diff_deg": roll_diff,
        "camera_position_distance_m": cam_dist_m,
        "homography_inliers": homography_inliers,
        "inlier_ratio": inlier_ratio,
        "homography_overlap_pct": homography_overlap_pct,
        "perspective_consistency": perspective,
        "assessment": assessment,
        "thresholds": {
            "heading_similar_deg": h_thr,
            "pitch_similar_deg": p_thr,
            "roll_similar_deg": r_thr,
        },
        "note": note,
    }


def repair_checklist_for(
    category: str | None,
    subcategory: str | None,
    department: str | None,
) -> dict[str, Any]:
    """Return deterministic, domain-appropriate visual verification guidance."""
    text = " ".join(str(part or "") for part in (category, subcategory, department)).lower()

    if any(k in text for k in ("drain", "sewer", "sewage", "manhole", "gutter", "flood", "waterlog", "blockage", "stormwater", "clog")):
        return {
            "domain": "Drainage & Sewage",
            "visual_checks": [
                "Channel or inlet opening appears cleared of silt, plastic, or debris",
                "Standing sewage or stagnant water level visibly reduced",
                "Manhole cover or grating is seated flush and undamaged",
                "Adjacent road edge shows dry or draining flow path",
            ],
            "stable_landmarks": [
                "Curb line and pavement joint geometry",
                "Nearby building frontage, compound wall, or shop signage",
                "Utility poles, trees, or culvert parapet edges",
            ],
            "supporting_evidence_requested": [
                "Wide-angle shot covering the inlet and downstream flow path",
                "Close-up of the cleared grate or replaced manhole cover",
                "Optional short field note on desilting depth or disposal",
            ],
            "non_penalized_changes": [
                "Residual dampness or wet concrete after flushing",
                "Differences in ambient sunlight, shadows, or rain state",
                "Temporary barricades or safety cones during curing",
            ],
            "photographic_limits": [
                "Still images cannot confirm underground pipe clearance or structural integrity",
                "Flow adequacy during peak monsoon load cannot be proven visually",
            ],
        }

    if any(k in text for k in ("light", "streetlight", "lamp", "electric", "power", "transformer", "wire", "cable", "illuminat")):
        return {
            "domain": "Electrical & Streetlight",
            "visual_checks": [
                "Fixture head, arm, or pole appears mounted upright and intact",
                "Exposed or hanging wires are secured, insulated, or removed",
                "Lamp illumination is visibly active if photographed after dusk",
                "Junction box door is closed and latched safely",
            ],
            "stable_landmarks": [
                "Pole number stencil, bracket silhouette, and base plinth",
                "Nearby roofline, tree canopy, or road divider alignment",
                "Adjacent shops, signage, or overhead line geometry",
            ],
            "supporting_evidence_requested": [
                "Night or dusk photo confirming lamp output where daytime shots cannot show light",
                "Pole-level close-up showing repaired fixture or secured wiring",
                "Wide shot matching the street segment",
            ],
            "non_penalized_changes": [
                "Day vs night exposure differences when verifying illumination",
                "Camera lens flare around an active LED fixture",
                "Minor angle tilt required to capture an overhead lamp",
            ],
            "photographic_limits": [
                "Daytime photos cannot prove electrical continuity or automatic timer operation",
                "Voltage stability, earthing safety, and internal ballast quality require meter checks",
            ],
        }

    if any(k in text for k in ("water", "pipeline", "pipe", "leak", "burst", "valve", "tanker", "tap")):
        return {
            "domain": "Water Supply",
            "visual_checks": [
                "Active water jet, seepage, or pooling around the reported joint has stopped",
                "Exposed pipe section shows replaced collar, clamp, or sealed joint",
                "Valve chamber cover or pit backfill appears compacted and safe",
                "Surface around the leak site is drying or cleared of mud",
            ],
            "stable_landmarks": [
                "Compound walls, property gates, or curb edges",
                "Valve chamber frame and adjacent road surface markings",
                "Nearby utility poles or trees",
            ],
            "supporting_evidence_requested": [
                "Close-up of the sealed joint or replaced fitting before backfilling (when safe)",
                "Wide shot showing the repaired stretch without active water loss",
                "Optional supply-pressure restoration confirmation",
            ],
            "non_penalized_changes": [
                "Damp soil or dark concrete left after the leak stopped",
                "Excavated trench appearance pending final road resurfacing",
                "Different light conditions across repair shift",
            ],
            "photographic_limits": [
                "Surface photos cannot verify pressurized line tightness during peak supply hours",
                "Water quality, chlorination, and subsurface bedding cannot be assessed from images",
            ],
        }

    if any(k in text for k in ("garbage", "waste", "sanitation", "trash", "dump", "rubbish", "litter", "sweep", "bin", "debris")):
        return {
            "domain": "Sanitation & Waste",
            "visual_checks": [
                "Accumulated garbage heap or scattered litter is visibly cleared",
                "Waste bin area or transfer corner appears swept and accessible",
                "No overflowing containers or blocked pedestrian passage remain",
                "Drain openings immediately next to the spot are free of dumped waste",
            ],
            "stable_landmarks": [
                "Building wall paint, gate pillars, or compound fencing",
                "Road curb, pavement tiles, or permanent waste bin plinth",
                "Shop boards, trees, or electrical poles",
            ],
            "supporting_evidence_requested": [
                "Wide-angle shot capturing the full cleared footprint",
                "Follow-up photo if site is prone to repeat dumping",
            ],
            "non_penalized_changes": [
                "Residual sweep marks, light moisture, or disinfectant dusting",
                "Parked vehicles shifting positions between visits",
                "Time-of-day shadow and color-temperature shifts",
            ],
            "photographic_limits": [
                "Single photographs show point-in-time cleanliness, not sustained collection frequency",
                "Off-frame dumping or odor issues cannot be evaluated visually",
            ],
        }

    if any(k in text for k in ("road", "pothole", "asphalt", "pavement", "footpath", "public works", "bridge", "culvert", "highway", "street")):
        return {
            "domain": "Roads & Public Works",
            "visual_checks": [
                "Pothole cavity or broken surface appears filled and compacted",
                "Patch surface is reasonably level with surrounding carriageway",
                "Loose gravel, broken slab shards, or sharp edges are cleared",
                "Adjacent road markings or curb edges remain unobstructed",
            ],
            "stable_landmarks": [
                "Road curb, median, divider, or lane markings",
                "Nearby shopfronts, compound walls, trees, or utility poles",
                "Stormwater grates or concrete expansion joints",
            ],
            "supporting_evidence_requested": [
                "Wide shot framing the repaired patch alongside fixed roadside landmarks",
                "Close-up of compaction edge and surface finish",
                "Note whether patch is temporary cold-mix or permanent hot-mix resurfacing",
            ],
            "non_penalized_changes": [
                "Darker fresh asphalt contrasting with weathered surrounding road",
                "Dust, roller marks, or temporary barricades around curing work",
                "Parked vehicles, shadows, or wet surface sheen",
            ],
            "photographic_limits": [
                "Photos cannot measure sub-base compaction depth, asphalt mix grade, or durability",
                "Load-bearing performance under heavy traffic requires field inspection or time tracking",
            ],
        }

    return {
        "domain": "General Civic",
        "visual_checks": [
            "Specific defect reported in the complaint appears visibly addressed",
            "Immediate work site is cleared of debris and obvious hazards",
            "Repaired fixture or surface appears intact from a clear viewing distance",
        ],
        "stable_landmarks": [
            "Permanent walls, poles, curbs, or signage in the background",
            "Fixed street furniture and building entrance geometry",
        ],
        "supporting_evidence_requested": [
            "Wide-angle contextual shot linking the repair to surrounding landmarks",
            "Clear close-up showing the completed work in adequate lighting",
        ],
        "non_penalized_changes": [
            "Differences in lighting, weather, shadows, or camera angle",
            "Normal movement of vehicles or pedestrians between photos",
        ],
        "photographic_limits": [
            "Photographs capture surface appearance at one moment and cannot prove structural durability",
            "Human review remains required before grievance closure",
        ],
    }


def _component(
    *,
    key: str,
    label: str,
    status: str,
    max_points: float,
    earned_points: float | None,
    measured_value: Any,
    rule: str,
    threshold: str,
    reason: str,
    evidence_ref: str,
    policy_version: str,
    sub_measurements: list[dict[str, Any]] | None = None,
    measurable_max_points: float | None = None,
) -> dict[str, Any]:
    if status == "UNAVAILABLE":
        earned_out: float | None = None
        deduction_out: float | None = None
        meas_max: float | None = 0.0 if measurable_max_points is not None else None
    else:
        cap = float(measurable_max_points if measurable_max_points is not None else max_points)
        earned_out = round(max(0.0, min(cap, float(earned_points or 0.0))), 2)
        deduction_out = round(max(0.0, cap - earned_out), 2)
        meas_max = round(cap, 2) if measurable_max_points is not None else None

    out: dict[str, Any] = {
        "key": key,
        "label": label,
        "status": status,
        "max_points": round(float(max_points), 2),
        "earned_points": earned_out,
        "deduction": deduction_out,
        "measured_value": measured_value,
        "rule": rule,
        "threshold": threshold,
        "reason": reason,
        "evidence_ref": evidence_ref,
        "policy_version": policy_version,
        "sub_measurements": sub_measurements or [],
    }
    if meas_max is not None:
        out["measurable_max_points"] = meas_max
    return out


def _score_ai_field(
    *,
    key: str,
    label: str,
    max_points: float,
    ai: dict[str, Any],
    field_name: str,
    policy: dict[str, Any],
    policy_version: str,
) -> dict[str, Any]:
    if policy.get("enable_ai_visual_assessment") is False:
        return _component(
            key=key, label=label, status="UNAVAILABLE", max_points=max_points, earned_points=None,
            measured_value=None, rule="ai_visual_assessment", threshold="enabled in policy",
            reason="AI visual assessment is disabled by active policy.",
            evidence_ref=f"ai.{field_name}", policy_version=policy_version,
        )
    answer = str(ai.get(field_name) or "").strip().lower() if ai.get("available") else ""
    if not ai.get("available") or answer not in {"yes", "no", "unclear"}:
        reason_code = ai.get("reason") or "unavailable"
        return _component(
            key=key, label=label, status="UNAVAILABLE", max_points=max_points, earned_points=None,
            measured_value=None, rule="vision_model_observation", threshold="yes/unclear/no",
            reason=f"Vision assessment unavailable ({reason_code}); excluded from scoring.",
            evidence_ref=f"ai.{field_name}", policy_version=policy_version,
        )
    low_conf = str(ai.get("confidence") or "").strip().lower() == "low"
    disagreed = field_name in (ai.get("disagreements") or [])
    if answer == "yes":
        if low_conf or disagreed:
            note = "models disagreed" if disagreed else "low model confidence"
            return _component(
                key=key, label=label, status="PARTIAL", max_points=max_points,
                earned_points=round(max_points * 0.7, 2), measured_value=answer,
                rule="vision_model_observation", threshold="yes with normal agreement & confidence",
                reason=f"AI observed '{answer}', reduced to 70% because {note}.",
                evidence_ref=f"ai.{field_name}", policy_version=policy_version,
            )
        return _component(
            key=key, label=label, status="PASS", max_points=max_points, earned_points=max_points,
            measured_value=answer, rule="vision_model_observation", threshold="yes",
            reason=f"AI visual assessment reported '{answer}'.",
            evidence_ref=f"ai.{field_name}", policy_version=policy_version,
        )
    if answer == "unclear":
        return _component(
            key=key, label=label, status="PARTIAL", max_points=max_points,
            earned_points=round(max_points * 0.5, 2), measured_value=answer,
            rule="vision_model_observation", threshold="yes",
            reason="AI visual assessment was unclear; human comparison required.",
            evidence_ref=f"ai.{field_name}", policy_version=policy_version,
        )
    return _component(
        key=key, label=label, status="FAIL", max_points=max_points, earned_points=0.0,
        measured_value=answer, rule="vision_model_observation", threshold="yes",
        reason="AI visual assessment reported 'no'; human inspection required.",
        evidence_ref=f"ai.{field_name}", policy_version=policy_version,
    )


def _score_angle_sub(
    *,
    key: str,
    label: str,
    max_points: float,
    diff: float | None,
    similar_thr: float,
    policy_version: str,
) -> dict[str, Any]:
    if diff is None:
        return _component(
            key=key, label=label, status="UNAVAILABLE", max_points=max_points, earned_points=None,
            measured_value=None, rule=f"abs_diff<={similar_thr:g} deg",
            threshold=f"<={similar_thr:g} deg similar, <={similar_thr * 2:g} deg moderate",
            reason=f"{label} metadata is unavailable; excluded from scoring.",
            evidence_ref=f"viewpoint.{key}_diff_deg", policy_version=policy_version,
        )
    if diff <= similar_thr:
        status, earned, reason = "PASS", max_points, f"{label} difference is {diff:.2f} deg (within {similar_thr:g} deg)."
    elif diff <= similar_thr * 2.0:
        status, earned, reason = (
            "PARTIAL", round(max_points * 0.5, 2),
            f"{label} difference is {diff:.2f} deg (moderate shift, <= {similar_thr * 2:g} deg).",
        )
    else:
        status, earned, reason = (
            "FAIL", 0.0,
            f"{label} difference is {diff:.2f} deg (exceeds {similar_thr * 2:g} deg).",
        )
    return _component(
        key=key, label=label, status=status, max_points=max_points, earned_points=earned,
        measured_value=round(diff, 2), rule=f"abs_diff<={similar_thr:g} deg",
        threshold=f"<={similar_thr:g} deg similar, <={similar_thr * 2:g} deg moderate",
        reason=reason, evidence_ref=f"viewpoint.{key}_diff_deg", policy_version=policy_version,
    )


def compute_verification_score(
    *,
    ai: dict[str, Any],
    matches: list[dict[str, Any]],
    location: dict[str, Any],
    timestamps: dict[str, Any],
    viewpoint: dict[str, Any],
    photos: list[dict[str, Any]],
    metadata_records: list[dict[str, Any]],
    scene_pair: dict[str, Any] | None,
    capture_session_id: str | None,
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Compute the 9-component 100.00-point explainable consistency score."""
    pol = policy or DEFAULT_FIELD_VERIFICATION_POLICY
    version = str(pol.get("policy_version") or "V1")
    threshold = float(pol.get("plausible_score_threshold", 85.0))
    ai_dict = ai if isinstance(ai, dict) else {}
    loc_dict = location if isinstance(location, dict) else {}
    ts_dict = timestamps if isinstance(timestamps, dict) else {}
    vp_dict = viewpoint if isinstance(viewpoint, dict) else {}
    match_list = matches if isinstance(matches, list) else []
    photo_list = photos if isinstance(photos, list) else []
    meta_list = metadata_records if isinstance(metadata_records, list) else []
    pair_dict = scene_pair if isinstance(scene_pair, dict) else {}

    # 1. Complaint Relevance (10.00)
    c_relevance = _score_ai_field(
        key="complaint_relevance", label="Complaint Relevance", max_points=10.0,
        ai=ai_dict, field_name="before_matches_complaint", policy=pol, policy_version=version,
    )

    # 2. Visible Repair Improvement (20.00)
    c_improvement = _score_ai_field(
        key="visible_repair_improvement", label="Visible Repair Improvement", max_points=20.0,
        ai=ai_dict, field_name="improvement", policy=pol, policy_version=version,
    )

    # 3. Evidence Originality (20.00)
    if pol.get("enable_duplicate_detection") is False:
        c_originality = _component(
            key="evidence_originality", label="Evidence Originality", status="UNAVAILABLE",
            max_points=20.0, earned_points=None, measured_value=None,
            rule="duplicate_and_copy_detection", threshold="enabled in policy",
            reason="Duplicate detection is disabled by active policy.",
            evidence_ref="forensics.reuse_and_scene", policy_version=version,
        )
    else:
        pair_type = pair_dict.get("match_type")
        match_types = [str(m.get("match_type") or "") for m in match_list]
        edited_any = any(bool(m.get("edited_hint")) for m in meta_list)
        if forensics.EXACT in match_types or pair_type == forensics.EXACT:
            reason = (
                "Before and after files are byte-identical."
                if pair_type == forensics.EXACT else "Exact duplicate found in prior evidence."
            )
            c_originality = _component(
                key="evidence_originality", label="Evidence Originality", status="FAIL",
                max_points=20.0, earned_points=0.0, measured_value=forensics.EXACT,
                rule="sha256+perceptual+feature_copy_check", threshold="no EXACT_MATCH/HIGH_SIMILARITY",
                reason=reason, evidence_ref="forensics.reuse_and_scene", policy_version=version,
            )
        elif forensics.HIGH in match_types or pair_type == forensics.HIGH:
            reason = (
                "Before and after photos appear to be edited/cropped copies of one image."
                if pair_type == forensics.HIGH else "High-similarity copy match found in prior evidence."
            )
            earned = 4.0 if pair_type == forensics.HIGH and forensics.HIGH not in match_types else 2.0
            c_originality = _component(
                key="evidence_originality", label="Evidence Originality", status="FAIL",
                max_points=20.0, earned_points=earned, measured_value=forensics.HIGH,
                rule="sha256+perceptual+feature_copy_check", threshold="no EXACT_MATCH/HIGH_SIMILARITY",
                reason=reason, evidence_ref="forensics.reuse_and_scene", policy_version=version,
            )
        elif forensics.POSSIBLE in match_types:
            earned = 9.0 if edited_any else 12.0
            extra = " Editing software tag noted." if edited_any else ""
            c_originality = _component(
                key="evidence_originality", label="Evidence Originality", status="PARTIAL",
                max_points=20.0, earned_points=earned, measured_value=forensics.POSSIBLE,
                rule="sha256+perceptual+feature_copy_check", threshold="no strong duplicate match",
                reason=f"Possible visual similarity with stored evidence; may be same location.{extra}",
                evidence_ref="forensics.reuse_and_scene", policy_version=version,
            )
        elif match_types and all(t == forensics.UNKNOWN for t in match_types):
            c_originality = _component(
                key="evidence_originality", label="Evidence Originality", status="UNAVAILABLE",
                max_points=20.0, earned_points=None, measured_value=forensics.UNKNOWN,
                rule="sha256+perceptual+feature_copy_check", threshold="sufficient visual texture",
                reason="Duplicate comparison could not determine similarity due to low image texture.",
                evidence_ref="forensics.reuse_and_scene", policy_version=version,
            )
        else:
            earned = 17.0 if edited_any else 20.0
            status = "PARTIAL" if edited_any else "PASS"
            reason = (
                "No duplicate match found, but editing software metadata was detected (review hint only)."
                if edited_any else "No exact or high-similarity reuse detected."
            )
            c_originality = _component(
                key="evidence_originality", label="Evidence Originality", status=status,
                max_points=20.0, earned_points=earned, measured_value="NO_STRONG_MATCH",
                rule="sha256+perceptual+feature_copy_check", threshold="no EXACT_MATCH/HIGH_SIMILARITY",
                reason=reason, evidence_ref="forensics.reuse_and_scene", policy_version=version,
            )

    # 4. Location Consistency (15.00)
    loc_status = str(loc_dict.get("status") or "").strip().upper()
    dist_m = _finite_float(loc_dict.get("distance_m"))
    near_m = int(pol.get("location_match_m", 100))
    tol_m = int(pol.get("location_tolerance_m", 300))
    if pol.get("enable_location_verification") is False or loc_status in {"", "GPS_NOT_AVAILABLE", "UNABLE_TO_VERIFY"}:
        reason = (
            "Location verification is disabled by active policy."
            if pol.get("enable_location_verification") is False
            else "Coordinates unavailable or insufficient to verify distance; excluded from scoring."
        )
        c_location = _component(
            key="location_consistency", label="Location Consistency", status="UNAVAILABLE",
            max_points=15.0, earned_points=None, measured_value=dist_m,
            rule=f"distance<={near_m}m match, <={tol_m}m approximate",
            threshold=f"<={tol_m}m", reason=reason,
            evidence_ref="location.status", policy_version=version,
        )
    elif loc_status == "LOCATION_MATCH":
        c_location = _component(
            key="location_consistency", label="Location Consistency", status="PASS",
            max_points=15.0, earned_points=15.0, measured_value=dist_m,
            rule=f"distance<={near_m}m match, <={tol_m}m approximate",
            threshold=f"<={near_m}m",
            reason=f"Location matched within {dist_m:.1f} m." if dist_m is not None else "Location matched.",
            evidence_ref="location.status", policy_version=version,
        )
    elif loc_status == "APPROXIMATE_MATCH":
        c_location = _component(
            key="location_consistency", label="Location Consistency", status="PARTIAL",
            max_points=15.0, earned_points=11.0, measured_value=dist_m,
            rule=f"distance<={near_m}m match, <={tol_m}m approximate",
            threshold=f"<={tol_m}m",
            reason=(f"Approximate location match ({dist_m:.1f} m from complaint)."
                    if dist_m is not None else "Approximate location match."),
            evidence_ref="location.status", policy_version=version,
        )
    else:
        c_location = _component(
            key="location_consistency", label="Location Consistency", status="FAIL",
            max_points=15.0, earned_points=0.0, measured_value=dist_m,
            rule=f"distance<={near_m}m match, <={tol_m}m approximate",
            threshold=f"<={tol_m}m",
            reason=(f"Location mismatch ({dist_m:.1f} m from complaint)."
                    if dist_m is not None else "Location mismatch."),
            evidence_ref="location.status", policy_version=version,
        )

    # 5. Camera Angle Consistency (10.00) with 4 sub-measurements: 3 + 3 + 2 + 2
    sub_heading = _score_angle_sub(
        key="heading", label="Heading", max_points=3.0,
        diff=_finite_float(vp_dict.get("heading_diff_deg")),
        similar_thr=float(pol.get("heading_similar_deg", 25.0)), policy_version=version,
    )
    sub_pitch = _score_angle_sub(
        key="pitch", label="Pitch", max_points=3.0,
        diff=_finite_float(vp_dict.get("pitch_diff_deg")),
        similar_thr=float(pol.get("pitch_similar_deg", 15.0)), policy_version=version,
    )
    sub_roll = _score_angle_sub(
        key="roll", label="Roll", max_points=2.0,
        diff=_finite_float(vp_dict.get("roll_diff_deg")),
        similar_thr=float(pol.get("roll_similar_deg", 15.0)), policy_version=version,
    )
    persp = str(vp_dict.get("perspective_consistency") or "UNAVAILABLE").upper()
    if persp == "UNAVAILABLE":
        sub_scene = _component(
            key="scene_alignment", label="Scene Alignment", status="UNAVAILABLE",
            max_points=2.0, earned_points=None, measured_value=vp_dict.get("homography_overlap_pct"),
            rule="homography_inliers_and_overlap", threshold="CONSISTENT or MODERATE_SHIFT",
            reason="Homography scene alignment unavailable; excluded from scoring.",
            evidence_ref="viewpoint.perspective_consistency", policy_version=version,
        )
    elif persp == "CONSISTENT":
        sub_scene = _component(
            key="scene_alignment", label="Scene Alignment", status="PASS",
            max_points=2.0, earned_points=2.0, measured_value=vp_dict.get("homography_overlap_pct"),
            rule="homography_inliers_and_overlap", threshold="CONSISTENT",
            reason="Homography alignment confirms consistent perspective overlap.",
            evidence_ref="viewpoint.perspective_consistency", policy_version=version,
        )
    elif persp == "MODERATE_SHIFT":
        sub_scene = _component(
            key="scene_alignment", label="Scene Alignment", status="PARTIAL",
            max_points=2.0, earned_points=1.0, measured_value=vp_dict.get("homography_overlap_pct"),
            rule="homography_inliers_and_overlap", threshold="CONSISTENT",
            reason="Moderate perspective shift detected between before and after images.",
            evidence_ref="viewpoint.perspective_consistency", policy_version=version,
        )
    else:
        sub_scene = _component(
            key="scene_alignment", label="Scene Alignment", status="FAIL",
            max_points=2.0, earned_points=0.0, measured_value=vp_dict.get("homography_overlap_pct"),
            rule="homography_inliers_and_overlap", threshold="CONSISTENT or MODERATE_SHIFT",
            reason="Homography could not align overlapping viewpoints.",
            evidence_ref="viewpoint.perspective_consistency", policy_version=version,
        )

    angle_subs = [sub_heading, sub_pitch, sub_roll, sub_scene]
    avail_subs = [s for s in angle_subs if s["status"] != "UNAVAILABLE"]
    if not avail_subs:
        c_angle = _component(
            key="camera_angle_consistency", label="Camera Angle Consistency", status="UNAVAILABLE",
            max_points=10.0, earned_points=None, measured_value=None,
            rule="heading(3)+pitch(3)+roll(2)+scene_alignment(2)",
            threshold="within policy angle thresholds",
            reason="No camera angle or homography measurements available; excluded from scoring.",
            evidence_ref="viewpoint", policy_version=version,
            sub_measurements=angle_subs, measurable_max_points=0.0,
        )
    else:
        meas_max = round(sum(float(s["max_points"]) for s in avail_subs), 2)
        meas_earned = round(sum(float(s["earned_points"] or 0.0) for s in avail_subs), 2)
        excluded = round(10.0 - meas_max, 2)
        status = "PASS" if meas_earned >= meas_max else ("FAIL" if meas_earned == 0.0 else "PARTIAL")
        excluded_note = f" ({excluded:.2f} unmeasured points excluded.)" if excluded > 0 else ""
        c_angle = _component(
            key="camera_angle_consistency", label="Camera Angle Consistency", status=status,
            max_points=10.0, earned_points=meas_earned,
            measured_value=vp_dict.get("assessment"),
            rule="heading(3)+pitch(3)+roll(2)+scene_alignment(2)",
            threshold="within policy angle thresholds",
            reason=f"Scored {meas_earned:.2f}/{meas_max:.2f} on measured angle signals.{excluded_note}",
            evidence_ref="viewpoint", policy_version=version,
            sub_measurements=angle_subs, measurable_max_points=meas_max,
        )

    # 6. Environmental Matching (10.00)
    c_env = _score_ai_field(
        key="environmental_matching", label="Environmental Matching", max_points=10.0,
        ai=ai_dict, field_name="same_location", policy=pol, policy_version=version,
    )

    # 7. Timestamp Consistency (5.00)
    ts_status = str(ts_dict.get("status") or "").strip().upper()
    if pol.get("enable_timestamp_verification") is False or ts_status in {"", "MISSING", "UNABLE_TO_VERIFY"}:
        reason = (
            "Timestamp verification is disabled by active policy."
            if pol.get("enable_timestamp_verification") is False
            else "EXIF capture timestamps are missing or incomplete; excluded from scoring."
        )
        c_time = _component(
            key="timestamp_consistency", label="Timestamp Consistency", status="UNAVAILABLE",
            max_points=5.0, earned_points=None, measured_value=ts_status or None,
            rule="chronological_exif_and_completion_check", threshold="CONSISTENT",
            reason=reason, evidence_ref="timestamps.status", policy_version=version,
        )
    elif ts_status == "CONSISTENT":
        c_time = _component(
            key="timestamp_consistency", label="Timestamp Consistency", status="PASS",
            max_points=5.0, earned_points=5.0, measured_value=ts_status,
            rule="chronological_exif_and_completion_check", threshold="CONSISTENT",
            reason="Available capture times agree with complaint registration and repair date.",
            evidence_ref="timestamps.status", policy_version=version,
        )
    else:
        c_time = _component(
            key="timestamp_consistency", label="Timestamp Consistency", status="FAIL",
            max_points=5.0, earned_points=0.0, measured_value=ts_status,
            rule="chronological_exif_and_completion_check", threshold="CONSISTENT",
            reason="Capture time or completion date inconsistency detected.",
            evidence_ref="timestamps.status", policy_version=version,
        )

    # 8. Image Quality (5.00)
    if not photo_list:
        c_quality = _component(
            key="image_quality", label="Image Quality", status="UNAVAILABLE",
            max_points=5.0, earned_points=None, measured_value=None,
            rule="blur_brightness_resolution_visibility_occlusion", threshold="no quality issues",
            reason="No photo quality records supplied; excluded from scoring.",
            evidence_ref="photos.quality", policy_version=version,
        )
    else:
        deduction = 0.0
        notes: list[str] = []
        for p in photo_list:
            role = str(p.get("role") or "photo")
            q_issues = list(p.get("quality_issues") or [])
            vis = str(p.get("target_visibility") or "").upper()
            occ = str(p.get("occlusion_estimate") or "").upper()
            if q_issues:
                deduction += 2.5
                notes.append(f"{role}: {', '.join(q_issues)}")
            else:
                if vis == "LOW" or occ == "HIGH":
                    deduction += 2.5
                    notes.append(f"{role}: low visibility/high occlusion")
                elif vis == "MEDIUM" or occ == "MEDIUM":
                    deduction += 1.0
                    notes.append(f"{role}: moderate visibility/occlusion")
        earned = round(max(0.0, 5.0 - deduction), 2)
        status = "PASS" if earned >= 5.0 else ("FAIL" if earned == 0.0 else "PARTIAL")
        reason = "; ".join(notes) if notes else "Images meet sharpness, exposure and visibility checks."
        c_quality = _component(
            key="image_quality", label="Image Quality", status=status,
            max_points=5.0, earned_points=earned, measured_value=f"{len(photo_list)} photo(s)",
            rule="blur_brightness_resolution_visibility_occlusion", threshold="no quality issues",
            reason=reason, evidence_ref="photos.quality", policy_version=version,
        )

    # 9. Evidence Provenance (5.00)
    if not photo_list and not meta_list:
        c_prov = _component(
            key="evidence_provenance", label="Evidence Provenance", status="UNAVAILABLE",
            max_points=5.0, earned_points=None, measured_value=None,
            rule="sha256_integrity+capture_session+metadata_completeness",
            threshold="hashes + capture session + EXIF PRESENT",
            reason="No provenance or metadata records available; excluded from scoring.",
            evidence_ref="metadata_records+capture_session", policy_version=version,
        )
    else:
        earned = 0.0
        parts: list[str] = []
        if photo_list and all(bool(p.get("sha256")) for p in photo_list):
            earned += 2.0
            parts.append("SHA-256 original hashes recorded")
        else:
            parts.append("SHA-256 hash missing on one or more photos")

        if capture_session_id:
            earned += 1.5
            parts.append("capture session ID linked")
        else:
            parts.append("no capture session ID")

        avail_states = [str(m.get("metadata_availability") or "").upper() for m in meta_list]
        if avail_states and all(s == "PRESENT" for s in avail_states):
            earned += 1.5
            parts.append("EXIF metadata PRESENT")
        elif any(s in {"PRESENT", "PARTIAL"} for s in avail_states):
            earned += 0.75
            parts.append("EXIF metadata PARTIAL")
        else:
            parts.append("EXIF metadata missing (common on shared uploads; not proof of fraud)")

        earned = round(min(5.0, earned), 2)
        status = "PASS" if earned >= 4.0 else ("FAIL" if earned == 0.0 else "PARTIAL")
        c_prov = _component(
            key="evidence_provenance", label="Evidence Provenance", status=status,
            max_points=5.0, earned_points=earned,
            measured_value={"has_capture_session": bool(capture_session_id), "metadata_states": avail_states},
            rule="sha256_integrity+capture_session+metadata_completeness",
            threshold="hashes + capture session + EXIF PRESENT",
            reason="; ".join(parts) + ".",
            evidence_ref="metadata_records+capture_session", policy_version=version,
        )

    components = [
        c_relevance, c_improvement, c_originality, c_location,
        c_angle, c_env, c_time, c_quality, c_prov,
    ]

    earned_score = 0.0
    max_available = 0.0
    for comp in components:
        if comp["status"] == "UNAVAILABLE":
            continue
        cap = float(comp.get("measurable_max_points", comp["max_points"]))
        max_available += cap
        earned_score += float(comp["earned_points"] or 0.0)

    earned_score = round(earned_score, 2)
    max_available = round(max_available, 2)
    normalized_score = round((earned_score / max_available) * 100.0, 2) if max_available > 0 else None
    evidence_coverage_pct = round((max_available / 100.0) * 100.0, 2)
    total_deduction = round(max(0.0, max_available - earned_score), 2)

    dup_enabled = pol.get("enable_duplicate_detection") is not False
    strong_reuse = dup_enabled and (
        any(str(m.get("match_type") or "") in _STRONG_REUSE_TYPES for m in match_list)
        or str(pair_dict.get("match_type") or "") in _STRONG_REUSE_TYPES
    )
    ai_no = bool(ai_dict.get("available")) and any(
        str(ai_dict.get(k) or "").strip().lower() == "no"
        for k in ("before_matches_complaint", "same_location", "improvement")
    )
    suspicious_signal = (
        strong_reuse
        or loc_status == "LOCATION_MISMATCH"
        or ts_status == "INCONSISTENT"
        or ai_no
    )
    unreadable_quality = any(bool(p.get("quality_issues")) for p in photo_list)
    missing_essential = (
        evidence_coverage_pct < 50.0
        or not ai_dict.get("available")
        or ts_status in {"", "MISSING", "UNABLE_TO_VERIFY"}
        or loc_status in {"", "GPS_NOT_AVAILABLE", "UNABLE_TO_VERIFY"}
    )

    if suspicious_signal:
        assessment = "REQUIRES_HUMAN_REVIEW"
    elif unreadable_quality:
        assessment = "INSUFFICIENT_EVIDENCE"
    elif missing_essential:
        assessment = "NEEDS_ADDITIONAL_EVIDENCE"
    elif normalized_score is not None and normalized_score >= threshold:
        assessment = "PLAUSIBLE_REPAIR"
    else:
        assessment = "REQUIRES_HUMAN_REVIEW"

    reasons: list[str] = []
    for comp in components:
        if comp["status"] in {"FAIL", "PARTIAL"}:
            reasons.append(f"{comp['label']}: {comp['reason']}")
        elif comp["status"] == "UNAVAILABLE":
            reasons.append(f"{comp['label']} excluded (unavailable)")

    return {
        "earned_score": earned_score,
        "max_available_points": max_available,
        "total_possible_points": 100.0,
        "normalized_score": normalized_score,
        "evidence_coverage_pct": evidence_coverage_pct,
        "total_deduction": total_deduction,
        "assessment": assessment,
        "plausible_score_threshold": threshold,
        "human_review_required": True,
        "auto_close_allowed": False,
        "policy_version": version,
        "components": components,
        "reasons": reasons,
        "note": SCORING_NOTE,
    }
