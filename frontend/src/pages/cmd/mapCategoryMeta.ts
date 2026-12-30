import {
  AlertTriangle,
  Building2,
  Bus,
  Droplets,
  Flame,
  HeartPulse,
  Landmark,
  Lightbulb,
  Route,
  ShieldAlert,
  Tag,
  Trash2,
  Trees,
  Waves,
  Wrench,
  Zap,
  type LucideIcon,
} from 'lucide-react';
import type { ReviewQueueItem } from '../../api/types';

export interface CategoryVisual {
  Icon: LucideIcon;
  color: string;
}

// Distinct, high-contrast urban-monitoring hues (safe on both dark and light surfaces).
const FALLBACK_PALETTE = [
  '#38bdf8', // sky
  '#fb923c', // orange
  '#a78bfa', // violet
  '#4ade80', // emerald
  '#facc15', // amber-yellow
  '#f472b6', // pink
  '#2dd4bf', // teal
  '#f87171', // coral red
  '#60a5fa', // royal blue
  '#c084fc', // purple
];

const KEYWORD_RULES: Array<{ match: RegExp; visual: CategoryVisual }> = [
  { match: /water|pipe|leak|drinking|borewell|tanker|supply/i, visual: { Icon: Droplets, color: '#38bdf8' } },
  { match: /drain|sewer|flood|storm|clog|overflow|monsoon/i, visual: { Icon: Waves, color: '#22d3ee' } },
  { match: /electric|power|wire|transformer|shock|voltage|outage/i, visual: { Icon: Zap, color: '#facc15' } },
  { match: /light|lamp|pole|dark|street\s*light/i, visual: { Icon: Lightbulb, color: '#fde047' } },
  { match: /waste|sanit|garbage|trash|dump|clean|toilet|hygien/i, visual: { Icon: Trash2, color: '#4ade80' } },
  { match: /road|pothole|footpath|bridge|pave|highway|asphalt|traffic/i, visual: { Icon: Route, color: '#fb923c' } },
  { match: /fire|burn|smoke|gas/i, visual: { Icon: Flame, color: '#f97316' } },
  { match: /health|hospital|clinic|medical|ambulance|disease|mosquito/i, visual: { Icon: HeartPulse, color: '#f472b6' } },
  { match: /safety|women|harass|crime|police|security|violence|danger/i, visual: { Icon: ShieldAlert, color: '#f87171' } },
  { match: /tree|park|garden|forest|green|animal|stray/i, visual: { Icon: Trees, color: '#34d399' } },
  { match: /transport|bus|auto|railway|transit/i, visual: { Icon: Bus, color: '#60a5fa' } },
  { match: /building|encroach|construct|illegal|collapse|house|housing/i, visual: { Icon: Building2, color: '#c084fc' } },
  { match: /civic|tax|certificate|ration|pension|scheme|office|govt|document/i, visual: { Icon: Landmark, color: '#a78bfa' } },
  { match: /repair|maint|public\s*work|infra/i, visual: { Icon: Wrench, color: '#2dd4bf' } },
  { match: /hazard|emergency|alert|urgent|accident/i, visual: { Icon: AlertTriangle, color: '#ef4444' } },
];

function hashString(input: string): number {
  let h = 2166136261;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

/**
 * Resolves a cohesive icon & color for any real backend category name.
 * Never defines or assumes a hardcoded list of categories.
 */
export function getCategoryVisual(category: string): CategoryVisual {
  const clean = (category || '').trim();
  for (const rule of KEYWORD_RULES) {
    if (rule.match.test(clean)) return rule.visual;
  }
  const idx = hashString(clean.toLowerCase()) % FALLBACK_PALETTE.length;
  return { Icon: Tag, color: FALLBACK_PALETTE[idx] };
}

/**
 * Checks whether a ticket's coordinates are explicitly approximate/locality-level
 * based strictly on real backend metadata.
 */
export function isApproximateLocation(
  ticket: Pick<ReviewQueueItem, 'location_precision' | 'location_source'>,
  hasExactGpsCoords: boolean,
): boolean {
  if (!hasExactGpsCoords) return true;
  const prec = (ticket.location_precision ?? '').trim().toLowerCase();
  if (!prec) return false;
  return ['approx', 'approximate', 'locality', 'taluka', 'area', 'ward', 'district', 'centroid'].some(
    (token) => prec.includes(token),
  );
}

/** Maps priority score (0-100) to normalized heat weight, excluding report count per Rule 02. */
export function priorityHeatWeight(priorityScore: number | null | undefined, approximate = false): number {
  const score = typeof priorityScore === 'number' && Number.isFinite(priorityScore) ? priorityScore : 25;
  const clamped = Math.max(10, Math.min(100, score));
  const base = 0.25 + (clamped / 100) * 0.75;
  // Approximate taluka-level records cast a softer, wider area wash instead of sharp hotspots.
  return approximate ? base * 0.42 : base;
}

export function priorityBadgeColor(band: string | null | undefined): string {
  const up = (band ?? '').toUpperCase();
  if (up === 'CRITICAL') return '#ef4444';
  if (up === 'HIGH') return '#f97316';
  if (up === 'MEDIUM') return '#eab308';
  if (up === 'LOW') return '#22c55e';
  return '#64748b';
}
