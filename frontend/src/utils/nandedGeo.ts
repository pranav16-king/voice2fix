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

export function getPriorityMapColor(
  score: number,
  palette?: { block: string; ask: string; muted: string; allow: string },
): string {
  if (score >= 80) return palette?.block ?? 'rgb(var(--block))';
  if (score >= 60) return palette?.ask ?? 'rgb(var(--ask))';
  if (score >= 35) return palette?.muted ?? 'rgb(var(--muted))';
  return palette?.allow ?? 'rgb(var(--allow))';
}
