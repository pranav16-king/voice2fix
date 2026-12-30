import type { ResolvedThemeColors } from '../theme/useThemeColors';

/** Coordinates must come from an actual device location or an approved backend geocoder. */
export function resolveNandedCoords(
  lat: number | null | undefined,
  lng: number | null | undefined,
  _locationText: string,
): [number, number] | null {
  if (
    typeof lat === 'number' &&
    typeof lng === 'number' &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    (lat !== 0 || lng !== 0) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  ) {
    return [lat, lng];
  }
  return null;
}

/**
 * Priority indicator color resolved strictly from sandboxX theme semantic tokens
 * (`--block` critical, `--ask` high, `--accent` medium, `--allow` low).
 */
export function getPriorityMapColor(
  score: number,
  colors?: Pick<ResolvedThemeColors, 'block' | 'ask' | 'accent' | 'allow'>,
): string {
  if (score >= 80) return colors?.block ?? 'rgb(var(--block))';
  if (score >= 60) return colors?.ask ?? 'rgb(var(--ask))';
  if (score >= 35) return colors?.accent ?? 'rgb(var(--accent))';
  return colors?.allow ?? 'rgb(var(--allow))';
}
