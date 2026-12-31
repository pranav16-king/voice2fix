import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Compass,
  Grid3x3,
  Layers,
  MapPin,
  X,
} from 'lucide-react';
import { apiClient, API_BASE_URL } from '../../api/client';
import { buttonClass, ErrorNote } from './shared';

export interface CapturedSensorMeta {
  file: File;
  captureSource: 'LIVE_CAMERA';
  capturedAt: string;
  timezone: string;
  latitude: number | null;
  longitude: number | null;
  accuracyM: number | null;
  altitudeM: number | null;
  headingDeg: number | null;
  pitchDeg: number | null;
  rollDeg: number | null;
  blurVariance: number | null;
  brightnessMean: number | null;
  captureSessionId: string;
}

export interface GuidedCameraCaptureProps {
  role: 'before' | 'after';
  captureSessionId: string;
  referencePhotoUrl?: string | null;
  referenceOrientation?: {
    headingDeg?: number | null;
    pitchDeg?: number | null;
    rollDeg?: number | null;
  } | null;
  onCapture: (meta: CapturedSensorMeta) => void;
  onClose: () => void;
}

interface GpsReading {
  latitude: number;
  longitude: number;
  accuracyM: number | null;
  altitudeM: number | null;
}

interface OrientationReading {
  headingDeg: number | null;
  pitchDeg: number | null;
  rollDeg: number | null;
}

type SensorStatus =
  | 'waiting'
  | 'active'
  | 'unavailable'
  | 'denied'
  | 'needs-permission'
  | 'unsupported';

interface FrameMetrics {
  blurVariance: number;
  brightnessMean: number;
  label: 'Acceptable' | 'Blurry' | 'Dark' | 'Overexposed';
}

interface DeviceOrientationEventWithCompass extends DeviceOrientationEvent {
  webkitCompassHeading?: number;
}

type DeviceOrientationCtor = typeof DeviceOrientationEvent & {
  requestPermission?: () => Promise<'granted' | 'denied'>;
};

const ANALYSIS_WIDTH = 160;
const ANALYSIS_HEIGHT = 120;
const ANALYSIS_INTERVAL_MS = 500;
const ORIENTATION_TIMEOUT_MS = 1500;

function normalizeHeading(deg: number): number {
  return ((deg % 360) + 360) % 360;
}

function circularDiffDeg(current: number, reference: number): number {
  return ((current - reference + 540) % 360) - 180;
}

function formatSignedDeg(diff: number): string {
  const rounded = Math.round(diff);
  if (rounded === 0) return '0°';
  return `${rounded > 0 ? '+' : ''}${rounded}°`;
}

function roundOne(value: number): number {
  return Math.round(value * 10) / 10;
}

function getCameraErrorMessage(err: unknown): string {
  const name = err instanceof DOMException || err instanceof Error ? err.name : '';
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return 'Camera permission was denied. Allow camera access or close this view to upload a photo manually.';
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return 'No camera was found on this device. Close this view to upload a photo manually.';
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return 'Camera is currently in use by another app. Close it or upload a photo manually.';
  }
  return 'Camera preview could not be started. Close this view to upload a photo manually.';
}

function getQualityLabel(
  blurVariance: number,
  brightnessMean: number,
): FrameMetrics['label'] {
  if (brightnessMean < 45) return 'Dark';
  if (brightnessMean > 220) return 'Overexposed';
  if (blurVariance < 60) return 'Blurry';
  return 'Acceptable';
}

function analyzeFrame(
  source: HTMLVideoElement,
  canvas: HTMLCanvasElement,
): FrameMetrics | null {
  if (source.readyState < 2 || source.videoWidth === 0 || source.videoHeight === 0) {
    return null;
  }
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;

  ctx.drawImage(source, 0, 0, ANALYSIS_WIDTH, ANALYSIS_HEIGHT);
  let imageData: ImageData;
  try {
    imageData = ctx.getImageData(0, 0, ANALYSIS_WIDTH, ANALYSIS_HEIGHT);
  } catch {
    return null;
  }

  const pixels = imageData.data;
  const total = ANALYSIS_WIDTH * ANALYSIS_HEIGHT;
  const gray = new Float32Array(total);
  let sumLuma = 0;

  for (let i = 0; i < total; i += 1) {
    const offset = i * 4;
    const luma = 0.299 * pixels[offset] + 0.587 * pixels[offset + 1] + 0.114 * pixels[offset + 2];
    gray[i] = luma;
    sumLuma += luma;
  }

  const brightnessMean = sumLuma / total;

  // Discrete 4-neighbor Laplacian variance across interior pixels.
  const innerW = ANALYSIS_WIDTH - 2;
  const innerH = ANALYSIS_HEIGHT - 2;
  const innerCount = innerW * innerH;
  const lapValues = new Float32Array(innerCount);
  let lapSum = 0;
  let k = 0;

  for (let y = 1; y < ANALYSIS_HEIGHT - 1; y += 1) {
    const row = y * ANALYSIS_WIDTH;
    for (let x = 1; x < ANALYSIS_WIDTH - 1; x += 1) {
      const idx = row + x;
      const lap =
        gray[idx - ANALYSIS_WIDTH] +
        gray[idx + ANALYSIS_WIDTH] +
        gray[idx - 1] +
        gray[idx + 1] -
        4 * gray[idx];
      lapValues[k] = lap;
      lapSum += lap;
      k += 1;
    }
  }

  const lapMean = lapSum / innerCount;
  let varianceSum = 0;
  for (let i = 0; i < innerCount; i += 1) {
    const delta = lapValues[i] - lapMean;
    varianceSum += delta * delta;
  }
  const blurVariance = varianceSum / innerCount;

  if (!Number.isFinite(blurVariance) || !Number.isFinite(brightnessMean)) {
    return null;
  }

  return {
    blurVariance: roundOne(blurVariance),
    brightnessMean: roundOne(brightnessMean),
    label: getQualityLabel(blurVariance, brightnessMean),
  };
}

function getOrientationCtor(): DeviceOrientationCtor | null {
  if (typeof window === 'undefined' || !('DeviceOrientationEvent' in window)) {
    return null;
  }
  return window.DeviceOrientationEvent as DeviceOrientationCtor;
}

export const GuidedCameraCapture: React.FC<GuidedCameraCaptureProps> = ({
  role,
  captureSessionId,
  referencePhotoUrl,
  referenceOrientation,
  onCapture,
  onClose,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const analysisCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const mountedRef = useRef(true);
  const gpsRef = useRef<GpsReading | null>(null);
  const orientationRef = useRef<OrientationReading | null>(null);
  const orientationTimeoutRef = useRef<number | null>(null);
  const orientationListenerRef = useRef<((ev: Event) => void) | null>(null);

  const [cameraState, setCameraState] = useState<'starting' | 'ready' | 'error'>('starting');
  const [cameraError, setCameraError] = useState('');
  const [videoReady, setVideoReady] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [captureError, setCaptureError] = useState('');

  const [overlaySrc, setOverlaySrc] = useState('');
  const [overlayFailed, setOverlayFailed] = useState(false);
  const [overlayOpacity, setOverlayOpacity] = useState(35);
  const [showGuides, setShowGuides] = useState(true);

  const [gpsStatus, setGpsStatus] = useState<SensorStatus>('waiting');
  const [gps, setGps] = useState<GpsReading | null>(null);

  const [orientationStatus, setOrientationStatus] = useState<SensorStatus>('waiting');
  const [orientation, setOrientation] = useState<OrientationReading | null>(null);

  const [metrics, setMetrics] = useState<FrameMetrics | null>(null);

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const detachOrientation = useCallback(() => {
    if (orientationTimeoutRef.current !== null) {
      window.clearTimeout(orientationTimeoutRef.current);
      orientationTimeoutRef.current = null;
    }
    if (orientationListenerRef.current) {
      window.removeEventListener('deviceorientation', orientationListenerRef.current);
      orientationListenerRef.current = null;
    }
  }, []);

  const attachOrientationListener = useCallback(() => {
    detachOrientation();
    setOrientationStatus('waiting');

    const handleOrientation = (rawEvent: Event) => {
      if (!mountedRef.current) return;
      const ev = rawEvent as DeviceOrientationEventWithCompass;
      const rawHeading =
        typeof ev.webkitCompassHeading === 'number' && Number.isFinite(ev.webkitCompassHeading)
          ? normalizeHeading(ev.webkitCompassHeading)
          : typeof ev.alpha === 'number' && Number.isFinite(ev.alpha)
            ? normalizeHeading(ev.alpha)
            : null;
      const pitchDeg =
        typeof ev.beta === 'number' && Number.isFinite(ev.beta) ? roundOne(ev.beta) : null;
      const rollDeg =
        typeof ev.gamma === 'number' && Number.isFinite(ev.gamma) ? roundOne(ev.gamma) : null;

      if (rawHeading === null && pitchDeg === null && rollDeg === null) {
        orientationRef.current = null;
        setOrientation(null);
        setOrientationStatus('unavailable');
        return;
      }

      if (orientationTimeoutRef.current !== null) {
        window.clearTimeout(orientationTimeoutRef.current);
        orientationTimeoutRef.current = null;
      }

      const reading: OrientationReading = {
        headingDeg: rawHeading === null ? null : roundOne(rawHeading),
        pitchDeg,
        rollDeg,
      };
      orientationRef.current = reading;
      setOrientation(reading);
      setOrientationStatus('active');
    };

    orientationListenerRef.current = handleOrientation;
    window.addEventListener('deviceorientation', handleOrientation);
    orientationTimeoutRef.current = window.setTimeout(() => {
      orientationTimeoutRef.current = null;
      if (mountedRef.current && orientationRef.current === null) {
        setOrientationStatus('unavailable');
      }
    }, ORIENTATION_TIMEOUT_MS);
  }, [detachOrientation]);

  const requestOrientationPermission = useCallback(async () => {
    const ctor = getOrientationCtor();
    if (!ctor || typeof ctor.requestPermission !== 'function') {
      setOrientationStatus('unsupported');
      return;
    }
    try {
      const result = await ctor.requestPermission();
      if (!mountedRef.current) return;
      if (result === 'granted') {
        attachOrientationListener();
      } else {
        orientationRef.current = null;
        setOrientation(null);
        setOrientationStatus('denied');
      }
    } catch {
      if (mountedRef.current) {
        orientationRef.current = null;
        setOrientation(null);
        setOrientationStatus('denied');
      }
    }
  }, [attachOrientationListener]);

  // Mount lifecycle & Escape key handler.
  useEffect(() => {
    mountedRef.current = true;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      mountedRef.current = false;
      window.removeEventListener('keydown', onKeyDown);
      stopCamera();
      detachOrientation();
    };
  }, [detachOrientation, onClose, stopCamera]);

  // Camera stream initialization.
  useEffect(() => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraState('error');
      const secureHint =
        typeof window !== 'undefined' && window.isSecureContext === false
          ? ' Live camera requires HTTPS or localhost.'
          : '';
      setCameraError(
        `Live camera is unavailable in this browser.${secureHint} Close this view and use manual file upload.`,
      );
      return undefined;
    }

    let cancelled = false;
    setCameraState('starting');
    setCameraError('');
    setVideoReady(false);

    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: 'environment' }, audio: false })
      .then((stream) => {
        if (cancelled || !mountedRef.current) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          void videoRef.current.play().catch(() => {
            // Browser may resolve play after loadedmetadata; handled cleanly.
          });
        }
        setCameraState('ready');
      })
      .catch((err: unknown) => {
        if (cancelled || !mountedRef.current) return;
        setCameraState('error');
        setCameraError(getCameraErrorMessage(err));
      });

    return () => {
      cancelled = true;
      stopCamera();
    };
  }, [stopCamera]);

  // Reference overlay image (uses authenticated fetch for relative /api/... paths).
  useEffect(() => {
    setOverlayFailed(false);
    if (!referencePhotoUrl) {
      setOverlaySrc('');
      return undefined;
    }
    if (/^(https?:|blob:|data:)/i.test(referencePhotoUrl)) {
      setOverlaySrc(referencePhotoUrl);
      return undefined;
    }

    let createdUrl = '';
    let active = true;
    const path = API_BASE_URL.endsWith('/api')
      ? referencePhotoUrl.replace(/^\/api/, '')
      : referencePhotoUrl;

    apiClient
      .get(path, { responseType: 'blob' })
      .then((res) => {
        if (!active) return;
        createdUrl = URL.createObjectURL(res.data as Blob);
        setOverlaySrc(createdUrl);
      })
      .catch(() => {
        if (active) {
          setOverlaySrc('');
          setOverlayFailed(true);
        }
      });

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [referencePhotoUrl]);

  // Live GPS via watchPosition.
  useEffect(() => {
    if (!navigator.geolocation) {
      setGpsStatus('unsupported');
      return undefined;
    }
    setGpsStatus('waiting');
    const watchId = navigator.geolocation.watchPosition(
      ({ coords }) => {
        if (!mountedRef.current) return;
        if (!Number.isFinite(coords.latitude) || !Number.isFinite(coords.longitude)) {
          gpsRef.current = null;
          setGps(null);
          setGpsStatus('unavailable');
          return;
        }
        const reading: GpsReading = {
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracyM: Number.isFinite(coords.accuracy) ? Math.round(coords.accuracy) : null,
          altitudeM:
            coords.altitude !== null && Number.isFinite(coords.altitude)
              ? roundOne(coords.altitude)
              : null,
        };
        gpsRef.current = reading;
        setGps(reading);
        setGpsStatus('active');
      },
      (err) => {
        if (!mountedRef.current) return;
        if (err.code === err.PERMISSION_DENIED) {
          gpsRef.current = null;
          setGps(null);
          setGpsStatus('denied');
        } else if (gpsRef.current === null) {
          setGpsStatus('unavailable');
        }
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 15_000 },
    );

    return () => {
      navigator.geolocation.clearWatch(watchId);
    };
  }, []);

  // Live DeviceOrientationEvent.
  useEffect(() => {
    const ctor = getOrientationCtor();
    if (!ctor) {
      setOrientationStatus('unsupported');
      return undefined;
    }
    if (typeof ctor.requestPermission === 'function') {
      setOrientationStatus('needs-permission');
      return undefined;
    }
    attachOrientationListener();
    return () => {
      detachOrientation();
    };
  }, [attachOrientationListener, detachOrientation]);

  // Periodic live frame quality analysis (~500ms).
  useEffect(() => {
    if (cameraState !== 'ready' || !videoReady) {
      setMetrics(null);
      return undefined;
    }

    if (!analysisCanvasRef.current) {
      const offscreen = document.createElement('canvas');
      offscreen.width = ANALYSIS_WIDTH;
      offscreen.height = ANALYSIS_HEIGHT;
      analysisCanvasRef.current = offscreen;
    }

    const sample = () => {
      if (!mountedRef.current || !videoRef.current || !analysisCanvasRef.current) return;
      const result = analyzeFrame(videoRef.current, analysisCanvasRef.current);
      if (result) setMetrics(result);
    };

    sample();
    const timer = window.setInterval(sample, ANALYSIS_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [cameraState, videoReady]);

  const handleCapture = () => {
    const video = videoRef.current;
    if (!video || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) {
      setCaptureError('Camera frame is not ready yet. Please wait a moment and try again.');
      return;
    }

    setCaptureError('');
    setCapturing(true);

    if (!analysisCanvasRef.current) {
      const offscreen = document.createElement('canvas');
      offscreen.width = ANALYSIS_WIDTH;
      offscreen.height = ANALYSIS_HEIGHT;
      analysisCanvasRef.current = offscreen;
    }
    const frameMetrics = analyzeFrame(video, analysisCanvasRef.current);

    const captureCanvas = document.createElement('canvas');
    captureCanvas.width = video.videoWidth;
    captureCanvas.height = video.videoHeight;
    const ctx = captureCanvas.getContext('2d');
    if (!ctx) {
      setCapturing(false);
      setCaptureError('Could not read the camera frame. Close this view and upload a photo manually.');
      return;
    }

    ctx.drawImage(video, 0, 0, captureCanvas.width, captureCanvas.height);

    captureCanvas.toBlob(
      (blob) => {
        if (!mountedRef.current) return;
        setCapturing(false);
        if (!blob) {
          setCaptureError('Photo capture failed. Please try again or use manual file upload.');
          return;
        }
        const timestamp = Date.now();
        const file = new File([blob], `${role}-live-${timestamp}.jpg`, {
          type: 'image/jpeg',
          lastModified: timestamp,
        });
        let timezone = '';
        try {
          timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
        } catch {
          timezone = '';
        }

        const currentGps = gpsRef.current;
        const currentOrientation = orientationRef.current;

        onCapture({
          file,
          captureSource: 'LIVE_CAMERA',
          capturedAt: new Date().toISOString(),
          timezone,
          latitude: currentGps?.latitude ?? null,
          longitude: currentGps?.longitude ?? null,
          accuracyM: currentGps?.accuracyM ?? null,
          altitudeM: currentGps?.altitudeM ?? null,
          headingDeg: currentOrientation?.headingDeg ?? null,
          pitchDeg: currentOrientation?.pitchDeg ?? null,
          rollDeg: currentOrientation?.rollDeg ?? null,
          blurVariance: frameMetrics?.blurVariance ?? null,
          brightnessMean: frameMetrics?.brightnessMean ?? null,
          captureSessionId,
        });
      },
      'image/jpeg',
      0.92,
    );
  };

  const headingDiff =
    orientation?.headingDeg !== null &&
    orientation?.headingDeg !== undefined &&
    referenceOrientation?.headingDeg !== null &&
    referenceOrientation?.headingDeg !== undefined
      ? circularDiffDeg(orientation.headingDeg, referenceOrientation.headingDeg)
      : null;

  const pitchDiff =
    orientation?.pitchDeg !== null &&
    orientation?.pitchDeg !== undefined &&
    referenceOrientation?.pitchDeg !== null &&
    referenceOrientation?.pitchDeg !== undefined
      ? roundOne(orientation.pitchDeg - referenceOrientation.pitchDeg)
      : null;

  const rollDiff =
    orientation?.rollDeg !== null &&
    orientation?.rollDeg !== undefined &&
    referenceOrientation?.rollDeg !== null &&
    referenceOrientation?.rollDeg !== undefined
      ? roundOne(orientation.rollDeg - referenceOrientation.rollDeg)
      : null;

  const qualityTone =
    metrics?.label === 'Acceptable'
      ? 'bg-allow-bg text-allow border-allow/30'
      : metrics
        ? 'bg-ask-bg text-ask border-ask/30'
        : 'bg-raised text-muted border-line';

  const title = role === 'before' ? 'Guided camera: Before repair' : 'Guided camera: After repair';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-2 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="guided-camera-title"
    >
      <div className="flex max-h-[95vh] w-full max-w-2xl flex-col overflow-hidden rounded-[12px] border border-line bg-surface text-ink shadow-xl">
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <div className="flex items-center gap-2">
            <Camera className="h-4 w-4 shrink-0" aria-hidden="true" />
            <h2 id="guided-camera-title" className="text-sm font-semibold sm:text-base">
              {title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close guided camera"
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-line bg-surface hover:bg-raised"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </header>

        <div className="flex flex-col gap-3 overflow-y-auto p-3 sm:p-4">
          <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[8px] border border-line bg-black">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              onLoadedMetadata={() => setVideoReady(true)}
              onPlaying={() => setVideoReady(true)}
              className="h-full w-full object-cover"
            />

            {overlaySrc && cameraState === 'ready' && (
              <img
                src={overlaySrc}
                alt="Before repair alignment overlay"
                className="pointer-events-none absolute inset-0 h-full w-full object-cover"
                style={{ opacity: overlayOpacity / 100 }}
              />
            )}

            {showGuides && cameraState === 'ready' && (
              <div className="pointer-events-none absolute inset-0" aria-hidden="true">
                {/* Rule-of-thirds guides */}
                <div className="absolute inset-y-0 left-1/3 w-px bg-white/35" />
                <div className="absolute inset-y-0 left-2/3 w-px bg-white/35" />
                <div className="absolute inset-x-0 top-1/3 h-px bg-white/35" />
                <div className="absolute inset-x-0 top-2/3 h-px bg-white/35" />
                {/* Center alignment crosshair */}
                <div className="absolute left-1/2 top-1/2 h-7 w-px -translate-x-1/2 -translate-y-1/2 bg-white/80" />
                <div className="absolute left-1/2 top-1/2 h-px w-7 -translate-x-1/2 -translate-y-1/2 bg-white/80" />
              </div>
            )}

            {cameraState === 'starting' && (
              <div className="absolute inset-0 flex items-center justify-center bg-black/80 px-4 text-center text-sm text-white">
                Starting live camera…
              </div>
            )}

            {cameraState === 'error' && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/90 px-4 text-center text-sm text-white">
                <AlertTriangle className="h-6 w-6 text-amber-400" aria-hidden="true" />
                <p>{cameraError}</p>
              </div>
            )}

            {metrics && cameraState === 'ready' && (
              <div className="pointer-events-none absolute left-2 top-2">
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${qualityTone}`}
                >
                  {metrics.label === 'Acceptable' ? (
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {metrics.label}
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <button
              type="button"
              className={`${buttonClass} inline-flex items-center gap-1.5 py-1.5 text-xs`}
              aria-pressed={showGuides}
              onClick={() => setShowGuides((prev) => !prev)}
            >
              <Grid3x3 className="h-3.5 w-3.5" aria-hidden="true" />
              {showGuides ? 'Hide guides' : 'Show guides'}
            </button>

            {referencePhotoUrl && overlaySrc && (
              <label className="flex min-w-[180px] flex-1 items-center gap-2">
                <Layers className="h-3.5 w-3.5 shrink-0 text-muted" aria-hidden="true" />
                <span className="shrink-0 text-muted">Overlay {overlayOpacity}%</span>
                <input
                  type="range"
                  min={0}
                  max={80}
                  step={1}
                  value={overlayOpacity}
                  onChange={(e) => setOverlayOpacity(Number(e.target.value))}
                  aria-label="Before photo overlay opacity"
                  className="w-full"
                />
              </label>
            )}

            {overlayFailed && (
              <span className="text-muted">Before-photo overlay could not be loaded.</span>
            )}
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            {/* Live GPS */}
            <div className="rounded-[8px] border border-line bg-raised/40 p-2.5 text-xs">
              <div className="mb-1 flex items-center gap-1.5 font-semibold">
                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Location (GPS)</span>
              </div>
              {gpsStatus === 'active' && gps ? (
                <div className="flex flex-col gap-0.5 text-muted">
                  <span className="font-mono text-ink">
                    {gps.latitude.toFixed(6)}, {gps.longitude.toFixed(6)}
                  </span>
                  <span>
                    {gps.accuracyM !== null ? `±${gps.accuracyM} m` : 'Accuracy unavailable'}
                    {gps.altitudeM !== null ? ` · Alt ${gps.altitudeM} m` : ''}
                  </span>
                </div>
              ) : gpsStatus === 'denied' ? (
                <span className="text-block">Location permission denied</span>
              ) : gpsStatus === 'waiting' ? (
                <span className="text-muted">Waiting for GPS fix…</span>
              ) : (
                <span className="text-muted">Location unavailable</span>
              )}
            </div>

            {/* Live Orientation */}
            <div className="rounded-[8px] border border-line bg-raised/40 p-2.5 text-xs">
              <div className="mb-1 flex items-center justify-between gap-2 font-semibold">
                <span className="flex items-center gap-1.5">
                  <Compass className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Orientation</span>
                </span>
                {orientationStatus === 'needs-permission' && (
                  <button
                    type="button"
                    className="rounded border border-line bg-surface px-2 py-0.5 text-[11px] font-medium"
                    onClick={() => void requestOrientationPermission()}
                  >
                    Enable motion sensor
                  </button>
                )}
              </div>
              {orientationStatus === 'active' && orientation ? (
                <div className="flex flex-col gap-0.5 text-muted">
                  <span className="text-ink">
                    Heading {orientation.headingDeg !== null ? `${orientation.headingDeg}°` : 'Unavailable'} ·
                    Pitch {orientation.pitchDeg !== null ? `${orientation.pitchDeg}°` : 'Unavailable'} ·
                    Roll {orientation.rollDeg !== null ? `${orientation.rollDeg}°` : 'Unavailable'}
                  </span>
                  {(headingDiff !== null || pitchDiff !== null || rollDiff !== null) && (
                    <span>
                      vs before:
                      {headingDiff !== null ? ` Heading Δ ${formatSignedDeg(headingDiff)}` : ''}
                      {pitchDiff !== null ? ` · Pitch Δ ${formatSignedDeg(pitchDiff)}` : ''}
                      {rollDiff !== null ? ` · Roll Δ ${formatSignedDeg(rollDiff)}` : ''}
                    </span>
                  )}
                </div>
              ) : orientationStatus === 'needs-permission' ? (
                <span className="text-muted">Tap “Enable motion sensor” to read heading, pitch, and roll.</span>
              ) : orientationStatus === 'denied' ? (
                <span className="text-block">Orientation permission denied</span>
              ) : orientationStatus === 'waiting' ? (
                <span className="text-muted">Waiting for orientation sensor…</span>
              ) : (
                <span className="text-muted">Orientation sensor unavailable</span>
              )}
            </div>
          </div>

          <div className="rounded-[8px] border border-line bg-raised/40 px-2.5 py-2 text-xs text-muted">
            {metrics ? (
              <span>
                Live frame quality: <strong className="text-ink">{metrics.label}</strong> · Sharpness
                (Laplacian variance) {metrics.blurVariance} · Mean brightness {metrics.brightnessMean}/255
              </span>
            ) : (
              <span>Live frame quality unavailable until video frames start streaming.</span>
            )}
          </div>

          {captureError && <ErrorNote message={captureError} />}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            <button type="button" className={buttonClass} onClick={onClose}>
              Cancel / upload instead
            </button>
            <button
              type="button"
              onClick={handleCapture}
              disabled={cameraState !== 'ready' || !videoReady || capturing}
              className={`${buttonClass} inline-flex items-center gap-1.5 border-blue-500 bg-blue-500/10`}
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              {capturing ? 'Capturing…' : `Capture ${role} photo`}
            </button>
          </div>

          <p className="text-xs text-muted">
            If HTTPS, camera, or sensor permissions are unavailable on this device, close this view and use
            the manual file upload option instead. Missing sensors are left blank and never estimated.
          </p>
        </div>
      </div>
    </div>
  );
};
