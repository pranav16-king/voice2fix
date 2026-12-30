import { useEffect, useRef } from 'react';
import { useMap } from 'react-leaflet';

export interface HeatPoint {
  lat: number;
  lng: number;
  /** Normalized intensity in (0, 1] strictly derived from real priority score (Rule 02). */
  weight: number;
  /** Approximate taluka-level points render as wider, softer ambient halos. */
  approximate?: boolean;
}

interface Props {
  points: HeatPoint[];
  darkSurface: boolean;
  enabled: boolean;
}

// Precomputed 256-entry RGBA lookup matching urban monitoring aesthetic:
// deep royal blue -> electric cyan -> lime-yellow -> amber -> orange -> crimson red.
const GRADIENT_STOPS: Array<[number, number, number, number]> = [
  [0.0, 29, 78, 216], // #1d4ed8 deep blue
  [0.18, 37, 99, 235], // #2563eb royal blue
  [0.36, 6, 182, 212], // #06b6d4 cyan
  [0.54, 163, 230, 53], // #a3e635 lime-yellow
  [0.68, 250, 204, 21], // #facc15 yellow
  [0.82, 249, 115, 22], // #f97316 orange
  [0.95, 239, 68, 68], // #ef4444 crimson red
  [1.0, 255, 102, 74], // bright thermal core
];

let cachedLut: Uint8ClampedArray | null = null;
function getColorLut(): Uint8ClampedArray {
  if (cachedLut) return cachedLut;
  const lut = new Uint8ClampedArray(256 * 4);
  for (let i = 0; i < 256; i++) {
    const t = i / 255;
    let lo = GRADIENT_STOPS[0];
    let hi = GRADIENT_STOPS[GRADIENT_STOPS.length - 1];
    for (let s = 0; s < GRADIENT_STOPS.length - 1; s++) {
      if (t >= GRADIENT_STOPS[s][0] && t <= GRADIENT_STOPS[s + 1][0]) {
        lo = GRADIENT_STOPS[s];
        hi = GRADIENT_STOPS[s + 1];
        break;
      }
    }
    const span = hi[0] - lo[0] || 1;
    const f = (t - lo[0]) / span;
    lut[i * 4] = Math.round(lo[1] + (hi[1] - lo[1]) * f);
    lut[i * 4 + 1] = Math.round(lo[2] + (hi[2] - lo[2]) * f);
    lut[i * 4 + 2] = Math.round(lo[3] + (hi[3] - lo[3]) * f);
    const alpha =
      t < 0.04 ? 0 : t < 0.22 ? ((t - 0.04) / 0.18) * 185 : 185 + ((t - 0.22) / 0.78) * 70;
    lut[i * 4 + 3] = Math.round(Math.min(255, alpha));
  }
  cachedLut = lut;
  return lut;
}

const HEAT_PANE_NAME = 'v2fHeatPane';

/**
 * Dependency-free smooth canvas heatmap layer mounted in a dedicated Leaflet pane
 * strictly above tiles (200) and below polygons (400), markers (600), and controls (800).
 * Gracefully no-ops in jsdom/mocked map environments.
 */
export function GrievanceHeatLayer({ points, darkSurface, enabled }: Props) {
  const map = useMap();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (!enabled || points.length === 0) return;
    if (
      typeof map.latLngToContainerPoint !== 'function' ||
      typeof map.containerPointToLayerPoint !== 'function' ||
      typeof map.getSize !== 'function' ||
      typeof map.on !== 'function' ||
      typeof map.getPane !== 'function' ||
      typeof map.createPane !== 'function'
    ) {
      return;
    }

    let pane = map.getPane(HEAT_PANE_NAME);
    if (!pane) {
      pane = map.createPane(HEAT_PANE_NAME);
      pane.style.zIndex = '350';
      pane.style.pointerEvents = 'none';
    }

    const canvas = document.createElement('canvas');
    canvas.className = 'district-heat-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    canvas.style.position = 'absolute';
    canvas.style.top = '0';
    canvas.style.left = '0';
    canvas.style.pointerEvents = 'none';
    pane.appendChild(canvas);
    canvasRef.current = canvas;

    // Cache radial brush sprites keyed by radius so redraws stay fast during pan/zoom.
    const brushCache = new Map<number, HTMLCanvasElement>();
    const getBrush = (radius: number): HTMLCanvasElement => {
      const r = Math.max(12, Math.round(radius));
      const existing = brushCache.get(r);
      if (existing) return existing;
      const b = document.createElement('canvas');
      b.width = r * 2;
      b.height = r * 2;
      const bCtx = b.getContext('2d');
      if (bCtx) {
        const g = bCtx.createRadialGradient(r, r, r * 0.06, r, r, r);
        g.addColorStop(0, 'rgba(0,0,0,1)');
        g.addColorStop(0.3, 'rgba(0,0,0,0.7)');
        g.addColorStop(0.64, 'rgba(0,0,0,0.24)');
        g.addColorStop(1, 'rgba(0,0,0,0)');
        bCtx.fillStyle = g;
        bCtx.fillRect(0, 0, r * 2, r * 2);
      }
      brushCache.set(r, b);
      return b;
    };

    const offscreen = document.createElement('canvas');
    let rafId = 0;

    const render = () => {
      rafId = 0;
      const size = map.getSize();
      const width = Math.max(1, Math.round(size.x));
      const height = Math.max(1, Math.round(size.y));

      // Lock canvas inside the moving Leaflet pane so it aligns pixel-for-pixel with tiles.
      const topLeft = map.containerPointToLayerPoint([0, 0]);
      canvas.style.transform = `translate3d(${topLeft.x}px, ${topLeft.y}px, 0)`;

      // 0.5x internal resolution upscaled by CSS produces extra silky radial falloff at 60fps.
      const res = 0.5;
      const rw = Math.max(1, Math.round(width * res));
      const rh = Math.max(1, Math.round(height * res));

      if (canvas.width !== rw || canvas.height !== rh) {
        canvas.width = rw;
        canvas.height = rh;
        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;
      }
      if (offscreen.width !== rw || offscreen.height !== rh) {
        offscreen.width = rw;
        offscreen.height = rh;
      }

      const oCtx = offscreen.getContext('2d', { willReadFrequently: true });
      const ctx = canvas.getContext('2d');
      if (!oCtx || !ctx) return;

      oCtx.clearRect(0, 0, rw, rh);
      ctx.clearRect(0, 0, rw, rh);

      const zoom = typeof map.getZoom === 'function' ? map.getZoom() : 9;
      const exactRadius = Math.max(22, Math.min(76, 26 + (zoom - 8) * 7.5)) * res;
      const approxRadius = Math.max(34, Math.min(98, 42 + (zoom - 8) * 8.5)) * res;

      const pad = Math.max(exactRadius, approxRadius);
      for (const p of points) {
        const pt = map.latLngToContainerPoint([p.lat, p.lng]);
        const cx = pt.x * res;
        const cy = pt.y * res;
        if (cx < -pad || cy < -pad || cx > rw + pad || cy > rh + pad) continue;
        const r = p.approximate ? approxRadius : exactRadius;
        const brush = getBrush(r);
        oCtx.globalAlpha = Math.max(0.08, Math.min(0.95, p.weight * (p.approximate ? 0.56 : 0.82)));
        oCtx.drawImage(brush, cx - r, cy - r, r * 2, r * 2);
      }
      oCtx.globalAlpha = 1;

      const img = oCtx.getImageData(0, 0, rw, rh);
      const data = img.data;
      const lut = getColorLut();
      const maxOpacity = darkSurface ? 0.82 : 0.58;
      for (let i = 0; i < data.length; i += 4) {
        const a = data[i + 3];
        if (a === 0) continue;
        const idx = a * 4;
        data[i] = lut[idx];
        data[i + 1] = lut[idx + 1];
        data[i + 2] = lut[idx + 2];
        data[i + 3] = Math.round(lut[idx + 3] * maxOpacity);
      }
      ctx.putImageData(img, 0, 0);
    };

    const scheduleRender = () => {
      if (rafId) return;
      rafId = window.requestAnimationFrame(render);
    };

    render();
    map.on('move', scheduleRender);
    map.on('zoom', scheduleRender);
    map.on('moveend', scheduleRender);
    map.on('zoomend', scheduleRender);
    map.on('resize', scheduleRender);
    map.on('viewreset', scheduleRender);

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      if (typeof map.off === 'function') {
        map.off('move', scheduleRender);
        map.off('zoom', scheduleRender);
        map.off('moveend', scheduleRender);
        map.off('zoomend', scheduleRender);
        map.off('resize', scheduleRender);
        map.off('viewreset', scheduleRender);
      }
      canvas.remove();
      canvasRef.current = null;
    };
  }, [map, points, darkSurface, enabled]);

  return null;
}
