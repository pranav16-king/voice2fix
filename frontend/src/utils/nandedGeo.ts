export const NANDED_CENTER: [number, number] = [19.1602, 77.3103];

export const TALUKA_COORDS: Record<string, [number, number]> = {
  nanded: [19.1602, 77.3103],
  vazirani: [19.1662, 77.3045],
  wazira: [19.167, 77.3085],
  vishnupuri: [19.1045, 77.2912],
  cidco: [19.1755, 77.3264],
  shivaji: [19.1628, 77.3145],
  taroda: [19.1815, 77.2948],
  mukhed: [18.7042, 77.3678],
  deglo: [18.5494, 77.5792],
  degloor: [18.5494, 77.5792],
  biloli: [18.7712, 77.7267],
  kinwat: [19.6335, 78.1981],
  hadgaon: [19.4932, 77.6694],
  bhokar: [19.2189, 77.6691],
  ardhapur: [19.2882, 77.3724],
  mudkhed: [19.1672, 77.5153],
  loha: [18.9519, 77.1103],
  kandhar: [18.8825, 77.2022],
  naigaon: [18.8562, 77.4934],
  dharmabad: [18.9022, 77.8483],
  umri: [19.0487, 77.6974],
  mahur: [19.8321, 77.9129],
  himayatnagar: [19.4139, 77.8781],
};

/**
 * Resolve map coordinates strictly from real backend GPS coordinates or known
 * Nanded district locality/taluka centroids. Returns null when unlocated instead
 * of inventing synthetic coordinate offsets.
 */
export function resolveNandedCoords(
  lat: number | null | undefined,
  lng: number | null | undefined,
  locationText: string,
): [number, number] | null {
  if (
    typeof lat === 'number' &&
    typeof lng === 'number' &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    (lat !== 0 || lng !== 0)
  ) {
    return [lat, lng];
  }
  const lower = (locationText || '').toLowerCase();
  for (const [key, coords] of Object.entries(TALUKA_COORDS)) {
    if (lower.includes(key)) {
      return coords;
    }
  }
  return null;
}

export function getPriorityMapColor(score: number): string {
  if (score >= 80) return '#EF4444';
  if (score >= 60) return '#F59E0B';
  if (score >= 35) return '#0EA5E9';
  return '#10B981';
}
