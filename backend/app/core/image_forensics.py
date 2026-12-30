"""Extension 04: measurable image facts - hashes, local features, quality and EXIF.

Nothing here judges whether a repair happened. EXIF is read from the untouched upload and
is only ever treated as a claim made by the file, never as proof.
"""

from __future__ import annotations

import base64
import hashlib
import io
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


class ImageReadError(ValueError):
    """The upload cannot be decoded as a supported image."""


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


def _exif(image: Image.Image) -> dict[str, Any]:
    out: dict[str, Any] = {"captured_at": None, "captured_at_assumed_ist": False, "latitude": None,
                           "longitude": None, "software": None, "edited_hint": False}
    try:
        exif = image.getexif()
        detail = exif.get_ifd(0x8769)
        stamp = detail.get(36867) or exif.get(306)
        if stamp:
            when = datetime.strptime(str(stamp).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
            offset = str(detail.get(36881) or "").strip("\x00 ")
            if offset:
                when = datetime.fromisoformat(when.isoformat() + offset)
            else:
                when, out["captured_at_assumed_ist"] = when.replace(tzinfo=_IST), True
            out["captured_at"] = when.astimezone(timezone.utc).isoformat()
        software = str(exif.get(305) or "").strip("\x00 ")
        if software:
            out["software"] = software[:80]
            out["edited_hint"] = any(name in software.lower() for name in _EDITORS)
        gps = exif.get_ifd(0x8825)
        if gps and 2 in gps and 4 in gps:
            def degrees(values: Any, ref: str, negative: str) -> float:
                value = float(values[0]) + float(values[1]) / 60 + float(values[2]) / 3600
                return -value if str(ref).upper().startswith(negative) else value

            lat, lon = degrees(gps[2], gps.get(1, "N"), "S"), degrees(gps[4], gps.get(3, "E"), "W")
            if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0.0, 0.0):
                out["latitude"], out["longitude"] = round(lat, 6), round(lon, 6)
    except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, OSError):
        pass  # damaged metadata is reported as missing, never as an error
    return out


def fingerprint(raw: bytes) -> dict[str, Any]:
    image = _open(raw)
    gray = _gray(image)
    points, descriptors = _features(gray)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    issues = []
    if min(image.size) < 200:
        issues.append("very low resolution")
    if blur < 40:
        issues.append("blurred or featureless")
    if brightness < 45:
        issues.append("very dark")
    elif brightness > 215:
        issues.append("overexposed")
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "phash": _phash(gray),
        "dhash": _dhash(gray),
        "points": base64.b64encode(points.tobytes()).decode("ascii"),
        "descriptors": base64.b64encode(descriptors.tobytes()).decode("ascii"),
        "size": list(image.size),
        "blur": round(blur, 1),
        "brightness": round(brightness, 1),
        "quality_issues": issues,
        "exif": _exif(image),
        "gray_png": base64.b64encode(cv2.imencode(".png", gray)[1].tobytes()).decode("ascii"),
    }


def _decode(record: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    points = np.frombuffer(base64.b64decode(record["points"]), np.float32).reshape(-1, 2)
    descriptors = np.frombuffer(base64.b64decode(record["descriptors"]), np.uint8).reshape(-1, 32)
    gray = cv2.imdecode(np.frombuffer(base64.b64decode(record["gray_png"]), np.uint8), cv2.IMREAD_GRAYSCALE)
    return points, descriptors, gray


def _aligned_correlation(a: dict[str, Any], b: dict[str, Any]) -> tuple[int, float | None]:
    """Line b up with a using local features, then compare the overlapping pixels.

    A crop, resize or recompression of one photograph lines up and correlates almost
    perfectly. Two different photographs of the same place do not.
    """
    pa, da, ga = _decode(a)
    pb, db, gb = _decode(b)
    if len(da) < 12 or len(db) < 12:
        return 0, None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(db, da, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 10:
        return len(good), None
    source = np.float32([pb[m.queryIdx] for m in good]).reshape(-1, 1, 2)
    target = np.float32([pa[m.trainIdx] for m in good]).reshape(-1, 1, 2)
    cv2.setRNGSeed(0)
    matrix, mask = cv2.findHomography(source, target, cv2.RANSAC, 3.0)
    if matrix is None:
        return 0, None
    inliers = int(mask.sum())
    height, width = ga.shape
    warped = cv2.warpPerspective(gb, matrix, (width, height))
    covered = cv2.warpPerspective(np.full(gb.shape, 255, np.uint8), matrix, (width, height))
    covered = cv2.erode(covered, np.ones((5, 5), np.uint8)) > 0
    if covered.sum() < 0.08 * width * height:
        return inliers, None
    x = cv2.GaussianBlur(ga, (5, 5), 0)[covered].astype(np.float64)
    y = cv2.GaussianBlur(warped, (5, 5), 0)[covered].astype(np.float64)
    if x.std() < 1 or y.std() < 1:
        return inliers, None
    return inliers, float(np.corrcoef(x, y)[0, 1])


def compare(a: dict[str, Any], b: dict[str, Any], *, phash_max: int, correlation_min: float) -> dict[str, Any]:
    """How alike two fingerprints are. The score is a similarity, not a probability of misuse."""
    if a["sha256"] == b["sha256"]:
        return {"match_type": EXACT, "score": 1.0, "method": "sha256", "threshold": "identical bytes"}
    p, d = hamming(a["phash"], b["phash"]), hamming(a["dhash"], b["dhash"])
    inliers, correlation = _aligned_correlation(a, b)
    if correlation is not None and inliers >= 12 and correlation >= correlation_min:
        return {"match_type": HIGH, "score": round(correlation, 3), "method": "orb-alignment+correlation",
                "threshold": f"correlation>={correlation_min}, inliers>=12 (got {inliers})"}
    if p <= phash_max and d <= phash_max + 4 and (correlation is None or correlation >= correlation_min - 0.05):
        return {"match_type": HIGH, "score": round(1 - p / 64, 3), "method": "phash+dhash",
                "threshold": f"phash<={phash_max}, dhash<={phash_max + 4} (got {p}, {d})"}
    if inliers >= 25:
        return {"match_type": POSSIBLE, "score": round(correlation or 0.0, 3), "method": "orb-local-features",
                "threshold": f"inliers>=25 (got {inliers})"}
    method = {"method": "sha256+phash+dhash+orb", "threshold": f"phash distance {p}, inliers {inliers}"}
    if min(len(base64.b64decode(a["descriptors"])), len(base64.b64decode(b["descriptors"]))) < 32 * 12:
        return {"match_type": UNKNOWN, "score": 0.0, **method}
    return {"match_type": NONE, "score": round(1 - p / 64, 3), **method}
