"""Extension 04: measurable image facts - hashes, local features, quality and EXIF.

Nothing here judges whether a repair happened. EXIF is read from the untouched upload and
is only ever treated as a claim made by the file, never as proof.
"""

from __future__ import annotations

import base64
import hashlib
import io
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.fft import dctn

EXACT, HIGH, POSSIBLE, NONE, UNKNOWN = (
    "EXACT_MATCH", "HIGH_SIMILARITY", "POSSIBLE_SIMILARITY", "NO_STRONG_MATCH", "UNABLE_TO_DETERMINE")
_MAX_SIDE = 640
_IST = timezone(timedelta(hours=5, minutes=30))
_EDITORS = ("photoshop", "gimp", "snapseed", "lightroom", "picsart", "canva", "pixlr")
_MIN_MATCH_INLIERS = 12
_POSSIBLE_INLIERS = 25
_MIN_OVERLAP_RATIO = 0.08
_SIFT_MAX_FEATURES = 500


class ImageReadError(ValueError):
    """The upload cannot be decoded as a supported image."""


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS-84 coordinates in meters."""
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _clean_str(value: Any, max_len: int = 80) -> str | None:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        text = value.decode("utf-8", errors="ignore")
    else:
        text = str(value)
    text = text.strip("\x00 ").strip()
    return text[:max_len] if text else None


def _safe_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (tuple, list)) and len(value) == 2:
            num, den = float(value[0]), float(value[1])
            if den == 0:
                return None
            out = num / den
        else:
            out = float(value)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None
    return out if math.isfinite(out) else None


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (tuple, list)):
        return _safe_int(value[0]) if value else None
    try:
        num = int(round(float(value)))
    except (ValueError, TypeError, OverflowError):
        return None
    return num


def _format_exposure_time(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num: int | None = None
        den: int | None = None
        if hasattr(value, "numerator") and hasattr(value, "denominator"):
            num, den = int(value.numerator), int(value.denominator)
        elif isinstance(value, (tuple, list)) and len(value) == 2:
            num, den = int(value[0]), int(value[1])
        if num is not None and den is not None:
            if den <= 0 or num <= 0:
                return None
            g = math.gcd(num, den)
            num, den = num // g, den // g
            if num < den:
                if num == 1 or den <= 10_000:
                    return f"{num}/{den}"
                val = num / den
                return f"{val:.6f}".rstrip("0").rstrip(".") or None
            val = num / den
            return str(int(val)) if val.is_integer() else f"{val:.4g}"
        val_f = _safe_float(value)
        if val_f is None or val_f <= 0:
            return None
        if val_f.is_integer():
            return str(int(val_f))
        return f"{val_f:.6f}".rstrip("0").rstrip(".") or None
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None


def _orientation_label(width: int, height: int) -> str | None:
    if width <= 0 or height <= 0:
        return None
    if width > height:
        return "LANDSCAPE"
    if height > width:
        return "PORTRAIT"
    return "SQUARE"


def _open(raw: bytes) -> Image.Image:
    if not raw:
        raise ImageReadError("The uploaded image is empty.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(raw))
        if (image.format or "").upper() not in {"JPEG", "PNG", "WEBP"}:
            raise ImageReadError("Only JPEG, PNG and WEBP photographs are supported.")
        image.load()
        return image
    except ImageReadError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageReadError(f"The image is corrupted or unsupported: {exc}") from exc


def _gray(image: Image.Image) -> np.ndarray:
    gray = ImageOps.exif_transpose(image).convert("L")
    gray.thumbnail((_MAX_SIDE, _MAX_SIDE), Image.Resampling.LANCZOS)
    return np.asarray(gray, dtype=np.uint8)


def _bits_to_hex(bits: np.ndarray) -> str:
    return f"{int(''.join('1' if b else '0' for b in bits.flatten()), 2):016x}"


def _phash(gray: np.ndarray) -> str:
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float64)
    low = dctn(small, norm="ortho")[:8, :8]
    return _bits_to_hex(low > np.median(low.flatten()[1:]))


def _dhash(gray: np.ndarray) -> str:
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA).astype(np.int16)
    return _bits_to_hex(small[:, 1:] > small[:, :-1])


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _features(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    keypoints, descriptors = cv2.ORB_create(nfeatures=800).detectAndCompute(gray, None)
    if descriptors is None:
        return np.zeros((0, 2), np.float32), np.zeros((0, 32), np.uint8)
    return np.array([k.pt for k in keypoints], np.float32), descriptors


def _exif(image: Image.Image, display_size: tuple[int, int] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "captured_at": None,
        "captured_at_assumed_ist": False,
        "latitude": None,
        "longitude": None,
        "software": None,
        "edited_hint": False,
        "exif_orientation": None,
        "camera_make": None,
        "camera_model": None,
        "focal_length_mm": None,
        "iso": None,
        "exposure_time": None,
        "aperture": None,
        "timezone_offset": None,
        "altitude_m": None,
        "image_orientation_label": None,
        "metadata_availability": "MISSING",
    }
    exif = None
    detail: Any = {}
    gps: Any = {}
    try:
        exif = image.getexif()
    except (ValueError, TypeError, OSError, AttributeError):
        exif = None

    if exif:
        try:
            detail = exif.get_ifd(0x8769) or {}
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            detail = {}
        try:
            gps = exif.get_ifd(0x8825) or {}
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            gps = {}

        try:
            raw_orient = _safe_int(exif.get(274))
            if raw_orient is not None and 1 <= raw_orient <= 8:
                out["exif_orientation"] = raw_orient
        except (ValueError, TypeError, KeyError, OSError):
            pass

        try:
            out["camera_make"] = _clean_str(exif.get(271), 80)
        except (ValueError, TypeError, KeyError, OSError):
            pass

        try:
            out["camera_model"] = _clean_str(exif.get(272), 80)
        except (ValueError, TypeError, KeyError, OSError):
            pass

        try:
            software = _clean_str(exif.get(305), 80)
            if software:
                out["software"] = software
                out["edited_hint"] = any(name in software.lower() for name in _EDITORS)
        except (ValueError, TypeError, KeyError, OSError):
            pass

        try:
            offset = _clean_str(detail.get(36881), 16)
            if offset:
                out["timezone_offset"] = offset
        except (ValueError, TypeError, KeyError, OSError):
            offset = None

        try:
            stamp = detail.get(36867) or exif.get(306)
            if stamp:
                when = datetime.strptime(str(stamp).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
                if out["timezone_offset"]:
                    when = datetime.fromisoformat(when.isoformat() + out["timezone_offset"])
                else:
                    when, out["captured_at_assumed_ist"] = when.replace(tzinfo=_IST), True
                out["captured_at"] = when.astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError, KeyError, IndexError, OSError):
            out["captured_at"] = None
            out["captured_at_assumed_ist"] = False

        try:
            focal = _safe_float(detail.get(37386))
            if focal is not None and focal > 0:
                out["focal_length_mm"] = round(focal, 2)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, OSError):
            pass

        try:
            iso_val = _safe_int(detail.get(34855))
            if iso_val is None or iso_val <= 0:
                iso_val = _safe_int(detail.get(34866))
            if iso_val is not None and iso_val > 0:
                out["iso"] = iso_val
        except (ValueError, TypeError, KeyError, OSError):
            pass

        try:
            out["exposure_time"] = _format_exposure_time(detail.get(33434))
        except (ValueError, TypeError, ZeroDivisionError, KeyError, OSError):
            pass

        try:
            aperture = _safe_float(detail.get(33437))
            if aperture is not None and aperture > 0:
                out["aperture"] = round(aperture, 2)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, OSError):
            pass

        try:
            if gps and 2 in gps and 4 in gps:
                def degrees(values: Any, ref: str, negative: str) -> float:
                    value = float(values[0]) + float(values[1]) / 60 + float(values[2]) / 3600
                    return -value if str(ref).upper().startswith(negative) else value

                lat = degrees(gps[2], gps.get(1, "N"), "S")
                lon = degrees(gps[4], gps.get(3, "E"), "W")
                if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0.0, 0.0):
                    out["latitude"], out["longitude"] = round(lat, 6), round(lon, 6)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, OSError):
            pass

        try:
            if gps and 6 in gps:
                alt = _safe_float(gps.get(6))
                if alt is not None:
                    ref = gps.get(5, 0)
                    below_sea = (
                        ref in (1, b"\x01", "1")
                        or (isinstance(ref, (bytes, bytearray)) and len(ref) > 0 and ref[0] == 1)
                    )
                    if below_sea:
                        alt = -abs(alt)
                    out["altitude_m"] = round(alt, 2)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, OSError):
            pass

    if display_size is not None:
        w, h = int(display_size[0]), int(display_size[1])
    else:
        w, h = int(image.size[0]), int(image.size[1])
        if out["exif_orientation"] in {5, 6, 7, 8}:
            w, h = h, w
    out["image_orientation_label"] = _orientation_label(w, h)

    has_ts = out["captured_at"] is not None
    has_gps = out["latitude"] is not None and out["longitude"] is not None
    has_cam = out["camera_model"] is not None
    present_count = sum((has_ts, has_gps, has_cam))
    if present_count == 3:
        out["metadata_availability"] = "PRESENT"
    elif present_count >= 1:
        out["metadata_availability"] = "PARTIAL"
    else:
        out["metadata_availability"] = "MISSING"
    return out


def _target_visibility(blur: float, brightness: float, contrast: float) -> str:
    if blur < 40 or brightness < 45 or brightness > 215 or contrast < 18:
        return "LOW"
    if blur < 100 or brightness < 70 or brightness > 195 or contrast < 35:
        return "MEDIUM"
    return "HIGH"


def _occlusion_estimate(gray: np.ndarray) -> str:
    if gray.size == 0:
        return "UNAVAILABLE"
    clipped_ratio = float(np.mean((gray < 15) | (gray > 240)))
    if clipped_ratio >= 0.35:
        return "HIGH"
    if clipped_ratio >= 0.15:
        return "MEDIUM"
    return "LOW"


def fingerprint(raw: bytes) -> dict[str, Any]:
    image = _open(raw)
    raw_size = list(image.size)
    img_format = (image.format or "").upper()
    exif = _exif(image)
    transposed = ImageOps.exif_transpose(image)
    display_w, display_h = int(transposed.size[0]), int(transposed.size[1])
    exif["image_orientation_label"] = _orientation_label(display_w, display_h)
    gray_img = transposed.convert("L")
    gray_img.thumbnail((_MAX_SIDE, _MAX_SIDE), Image.Resampling.LANCZOS)
    gray = np.asarray(gray_img, dtype=np.uint8)
    points, descriptors = _features(gray)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = float(gray.std())
    issues = []
    if min(raw_size) < 200:
        issues.append("very low resolution")
    if blur < 40:
        issues.append("blurred or featureless")
    if brightness < 45:
        issues.append("very dark")
    elif brightness > 215:
        issues.append("overexposed")
    sha256 = hashlib.sha256(raw).hexdigest()
    return {
        "sha256": sha256,
        "phash": _phash(gray),
        "dhash": _dhash(gray),
        "points": base64.b64encode(points.tobytes()).decode("ascii"),
        "descriptors": base64.b64encode(descriptors.tobytes()).decode("ascii"),
        "size": raw_size,
        "format": img_format,
        "file_size_bytes": len(raw),
        "width": display_w,
        "height": display_h,
        "keypoints_count": int(len(points)),
        "feature_descriptor_id": f"FD-{sha256[:12].upper()}",
        "target_visibility": _target_visibility(blur, brightness, contrast),
        "occlusion_estimate": _occlusion_estimate(gray),
        "blur": round(blur, 1),
        "brightness": round(brightness, 1),
        "quality_issues": issues,
        "exif": exif,
        "gray_png": base64.b64encode(cv2.imencode(".png", gray)[1].tobytes()).decode("ascii"),
    }


def _decode(record: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    points = np.frombuffer(base64.b64decode(record["points"]), np.float32).reshape(-1, 2)
    descriptors = np.frombuffer(base64.b64decode(record["descriptors"]), np.uint8).reshape(-1, 32)
    gray = cv2.imdecode(np.frombuffer(base64.b64decode(record["gray_png"]), np.uint8), cv2.IMREAD_GRAYSCALE)
    return points, descriptors, gray


def _has_texture(gray: np.ndarray | None) -> bool:
    if gray is None or gray.ndim != 2 or min(gray.shape) < 32:
        return False
    if float(gray.std()) < 5.0:
        return False
    return float(cv2.Laplacian(gray, cv2.CV_64F).var()) >= 20.0


def _empty_alignment() -> dict[str, Any]:
    return {
        "inliers": None,
        "matched_features": None,
        "inlier_ratio": None,
        "overlap_ratio": None,
        "correlation": None,
    }


def _match_and_align(
    ga: np.ndarray | None,
    gb: np.ndarray | None,
    pa: np.ndarray,
    da: np.ndarray,
    pb: np.ndarray,
    db: np.ndarray,
    *,
    norm: int,
) -> dict[str, Any]:
    if len(da) < _MIN_MATCH_INLIERS or len(db) < _MIN_MATCH_INLIERS or ga is None or gb is None:
        return {"inliers": 0, "matched_features": 0, "inlier_ratio": None, "overlap_ratio": None, "correlation": None}
    pairs = cv2.BFMatcher(norm).knnMatch(db, da, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    matched = len(good)
    if matched < 10:
        return {"inliers": matched, "matched_features": matched, "inlier_ratio": None,
                "overlap_ratio": None, "correlation": None}
    source = np.float32([pb[m.queryIdx] for m in good]).reshape(-1, 1, 2)
    target = np.float32([pa[m.trainIdx] for m in good]).reshape(-1, 1, 2)
    cv2.setRNGSeed(0)
    matrix, mask = cv2.findHomography(source, target, cv2.RANSAC, 3.0)
    if matrix is None or mask is None:
        return {"inliers": 0, "matched_features": matched, "inlier_ratio": 0.0,
                "overlap_ratio": None, "correlation": None}
    inliers = int(mask.sum())
    inlier_ratio = round(inliers / matched, 4) if matched > 0 else None
    height, width = ga.shape
    warped = cv2.warpPerspective(gb, matrix, (width, height))
    covered = cv2.warpPerspective(np.full(gb.shape, 255, np.uint8), matrix, (width, height))
    covered = cv2.erode(covered, np.ones((5, 5), np.uint8)) > 0
    total_pixels = float(width * height)
    overlap_ratio = round(float(covered.sum()) / total_pixels, 4) if total_pixels > 0 else None
    if covered.sum() < _MIN_OVERLAP_RATIO * total_pixels:
        return {"inliers": inliers, "matched_features": matched, "inlier_ratio": inlier_ratio,
                "overlap_ratio": overlap_ratio, "correlation": None}
    x = cv2.GaussianBlur(ga, (5, 5), 0)[covered].astype(np.float64)
    y = cv2.GaussianBlur(warped, (5, 5), 0)[covered].astype(np.float64)
    if x.std() < 1 or y.std() < 1:
        return {"inliers": inliers, "matched_features": matched, "inlier_ratio": inlier_ratio,
                "overlap_ratio": overlap_ratio, "correlation": None}
    corr = float(np.corrcoef(x, y)[0, 1])
    if not math.isfinite(corr):
        return {"inliers": inliers, "matched_features": matched, "inlier_ratio": inlier_ratio,
                "overlap_ratio": overlap_ratio, "correlation": None}
    return {
        "inliers": inliers,
        "matched_features": matched,
        "inlier_ratio": inlier_ratio,
        "overlap_ratio": overlap_ratio,
        "correlation": corr,
    }


def _sift_alignment(ga: np.ndarray | None, gb: np.ndarray | None) -> dict[str, Any] | None:
    if not (_has_texture(ga) and _has_texture(gb)):
        return None
    if not hasattr(cv2, "SIFT_create"):
        return None
    sift = cv2.SIFT_create(nfeatures=_SIFT_MAX_FEATURES)
    ka, da = sift.detectAndCompute(ga, None)
    kb, db = sift.detectAndCompute(gb, None)
    if da is None or db is None or len(da) < _MIN_MATCH_INLIERS or len(db) < _MIN_MATCH_INLIERS:
        return None
    pa = np.array([k.pt for k in ka], np.float32)
    pb = np.array([k.pt for k in kb], np.float32)
    return _match_and_align(ga, gb, pa, da, pb, db, norm=cv2.NORM_L2)


def _aligned_correlation(a: dict[str, Any], b: dict[str, Any]) -> tuple[int, float | None]:
    """Line b up with a using local features, then compare the overlapping pixels.

    A crop, resize or recompression of one photograph lines up and correlates almost
    perfectly. Two different photographs of the same place do not.
    """
    pa, da, ga = _decode(a)
    pb, db, gb = _decode(b)
    orb = _match_and_align(ga, gb, pa, da, pb, db, norm=cv2.NORM_HAMMING)
    return int(orb["inliers"] or 0), orb["correlation"]


def _geometry(
    *,
    phash_distance: int | None,
    dhash_distance: int | None,
    align: dict[str, Any],
) -> dict[str, Any]:
    corr = align.get("correlation")
    return {
        "phash_distance": phash_distance,
        "dhash_distance": dhash_distance,
        "inliers": align.get("inliers"),
        "matched_features": align.get("matched_features"),
        "inlier_ratio": align.get("inlier_ratio"),
        "overlap_ratio": align.get("overlap_ratio"),
        "correlation": round(float(corr), 4) if corr is not None and math.isfinite(float(corr)) else None,
    }


def compare(a: dict[str, Any], b: dict[str, Any], *, phash_max: int, correlation_min: float) -> dict[str, Any]:
    """How alike two fingerprints are. The score is a similarity, not a probability of misuse."""
    if a["sha256"] == b["sha256"]:
        exact_align = {**_empty_alignment(), "overlap_ratio": 1.0, "correlation": 1.0}
        return {
            "match_type": EXACT,
            "score": 1.0,
            "method": "sha256",
            "threshold": "identical bytes",
            **_geometry(phash_distance=0, dhash_distance=0, align=exact_align),
        }
    p, d = hamming(a["phash"], b["phash"]), hamming(a["dhash"], b["dhash"])
    pa, da, ga = _decode(a)
    pb, db, gb = _decode(b)
    align = _match_and_align(ga, gb, pa, da, pb, db, norm=cv2.NORM_HAMMING)
    matcher = "orb"
    if (align["inliers"] or 0) < _MIN_MATCH_INLIERS and a.get("gray_png") and b.get("gray_png"):
        sift = _sift_alignment(ga, gb)
        if sift is not None:
            sift_better_corr = (
                sift["correlation"] is not None
                and (sift["inliers"] or 0) >= _MIN_MATCH_INLIERS
                and (
                    align["correlation"] is None
                    or (sift["correlation"] >= correlation_min and align["correlation"] < correlation_min)
                    or (sift["inliers"] or 0) > (align["inliers"] or 0)
                )
            )
            sift_better_inliers = (
                align["correlation"] is None
                and (sift["inliers"] or 0) > (align["inliers"] or 0)
            )
            if sift_better_corr or sift_better_inliers:
                align = sift
                matcher = "sift"

    inliers = int(align["inliers"] or 0)
    correlation = align["correlation"]
    geom = _geometry(phash_distance=p, dhash_distance=d, align=align)
    if correlation is not None and inliers >= _MIN_MATCH_INLIERS and correlation >= correlation_min:
        return {
            "match_type": HIGH,
            "score": round(correlation, 3),
            "method": f"{matcher}-alignment+correlation",
            "threshold": f"correlation>={correlation_min}, inliers>={_MIN_MATCH_INLIERS} (got {inliers})",
            **geom,
        }
    if p <= phash_max and d <= phash_max + 4 and (correlation is None or correlation >= correlation_min - 0.05):
        return {
            "match_type": HIGH,
            "score": round(1 - p / 64, 3),
            "method": "phash+dhash",
            "threshold": f"phash<={phash_max}, dhash<={phash_max + 4} (got {p}, {d})",
            **geom,
        }
    if inliers >= _POSSIBLE_INLIERS:
        return {
            "match_type": POSSIBLE,
            "score": round(correlation or 0.0, 3),
            "method": f"{matcher}-local-features",
            "threshold": f"inliers>={_POSSIBLE_INLIERS} (got {inliers})",
            **geom,
        }
    method_tag = "sha256+phash+dhash+orb+sift" if matcher == "sift" else "sha256+phash+dhash+orb"
    method = {"method": method_tag, "threshold": f"phash distance {p}, inliers {inliers}"}
    if min(len(da), len(db)) < _MIN_MATCH_INLIERS and inliers < _MIN_MATCH_INLIERS:
        return {"match_type": UNKNOWN, "score": 0.0, **method, **geom}
    return {"match_type": NONE, "score": round(1 - p / 64, 3), **method, **geom}
