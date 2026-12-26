/**
 * Deterministic backend-field → 3D-property mappings for the cinematic film.
 *
 * Pure functions with no Three.js dependency so the mapping contract can be
 * unit-tested in jsdom/node. Every transform mirrors a binding published by
 * the backend `/api/journey/film` payload (app/journey/film.py FIELD_BINDINGS).
 * Scientific values keep their original units; this module only converts
 * numeric ranges into visual parameters.
 */

export const DATA_STATUSES = ['REAL', 'ESTIMATED', 'SIMULATED', 'UNAVAILABLE'];

/** WGS84 → point on a sphere (three.js Y-up). Matches three/earthTexture.js. */
export function latLonToVector(lat, lon, radius) {
  const phi = ((90 - lat) * Math.PI) / 180;
  const theta = ((lon + 180) * Math.PI) / 180;
  return [
    -radius * Math.sin(phi) * Math.cos(theta),
    radius * Math.cos(phi),
    radius * Math.sin(phi) * Math.sin(theta),
  ];
}

/** Normalize a recommendation crop name to a supported 3D crop model key. */
export function classifyCrop(name = '') {
  const n = String(name).toLowerCase();
  if (n.includes('rape') || n.includes('canola') || n.includes('colza')) return 'rapeseed';
  if (n.includes('barley') || n.includes('orge') || n.includes('avoine')) return 'barley';
  if (n.includes('wheat') || n.includes('blé') || n.includes('ble ') || n.includes('wheat')) return 'wheat';
  if (n.includes('rice') || n.includes('riz')) return 'rice';
  return 'other';
}

/** Rainfall mm/day (or mm/month proxy) → visible particle count (bounded). */
export function rainToParticleCount(rainMm, { cap = 520, floor = 60, perMm = 13 } = {}) {
  const mm = Number.isFinite(rainMm) ? Math.max(0, rainMm) : 0;
  return Math.max(floor, Math.round(Math.min(cap, floor + mm * perMm)));
}

/** Wind km/h → sway amplitude in [0, 1]. */
export function windToSway(kmh) {
  const w = Number.isFinite(kmh) ? Math.max(0, kmh) : 0;
  return Math.min(1, w / 28);
}

/** Relative humidity % → cloud deck opacity in [0.18, 0.72]. */
export function humidityToCloudOpacity(rhPct) {
  const h = Number.isFinite(rhPct) ? Math.min(100, Math.max(0, rhPct)) : 60;
  return 0.18 + (h / 100) * 0.54;
}

/** Mean temperature °C → warm/cool light factor in [-1, 1] (11 °C neutral). */
export function temperatureToLightWarmth(tempC) {
  const t = Number.isFinite(tempC) ? tempC : 11;
  return Math.max(-1, Math.min(1, (t - 11) / 14));
}

/** Suitability score 0–100 → emphasis factor [0.55, 1]. */
export function scoreToEmphasis(score) {
  const s = Number.isFinite(score) ? Math.min(100, Math.max(0, score)) : 0;
  return 0.55 + (s / 100) * 0.45;
}

/** Digital-twin phenology stage key → growth phase group index (0 seed … 6 harvest). */
export const GROWTH_PHASES = [
  'Seed placement',
  'Germination',
  'Root development',
  'Vegetative growth',
  'Flowering',
  'Grain development',
  'Harvest',
];

export function phaseIndexFromStage(stage) {
  switch (stage) {
    case 'germination': return 1;
    case 'vegetative': return 3;
    case 'flowering': return 4;
    case 'maturity': return 5;
    default: return 0;
  }
}

/** Root depth cm → underground root line length in scene units. */
export function rootDepthToSceneLength(cm, { maxCm = 60, maxLen = 1.7 } = {}) {
  const c = Number.isFinite(cm) ? Math.min(maxCm, Math.max(0, cm)) : 0;
  return (c / maxCm) * maxLen;
}

/** Canopy proxy 0–1 → above-ground plant scale factor. */
export function canopyToScale(proxy) {
  const p = Number.isFinite(proxy) ? Math.min(1, Math.max(0, proxy)) : 0;
  return 0.28 + p * 1.05;
}

/** Simulated yield t/ha → harvested bundle/crate count around a reference band. */
export function yieldToBundleCount(yieldTHa, { reference = 6.4, base = 7 } = {}) {
  const y = Number.isFinite(yieldTHa) ? Math.max(0, yieldTHa) : 0;
  return Math.max(1, Math.round(base * (y / reference)));
}

/** Net margin EUR → silo/store fill fraction in [0, 1]. */
export function marginToFill(marginEur, maxEur = 4600) {
  const m = Number.isFinite(marginEur) ? Math.max(0, marginEur) : 0;
  return Math.min(1, m / maxEur);
}

/** Risk class label → tone key used by scene material selection. */
export function riskTone(level = '') {
  const l = String(level).toLowerCase();
  if (l.includes('high')) return 'red';
  if (l.includes('medium') || l.includes('med') || l.includes('moderate')) return 'amber';
  return 'green';
}

/** Moisture fill fraction (0–1) → dry/wet soil RGB triple (0–1 channels). */
export function moistureSoilColor(fill) {
  const dry = [0.55, 0.44, 0.27];
  const wet = [0.23, 0.42, 0.29];
  const f = Math.min(1, Math.max(0, Number.isFinite(fill) ? fill : 0.3));
  return dry.map((channel, i) => Number((channel + (wet[i] - channel) * f).toFixed(3)));
}

/** Area ha → schematic plot side length in scene units (sqrt scaling). */
export function parcelPlotSide(areaHa) {
  const a = Number.isFinite(areaHa) && areaHa > 0 ? areaHa : 3.5;
  return Math.sqrt(a) * 2.15;
}

/** Clay weight % → soil band texture density in [0, 1]. */
export function clayTextureDensity(clayPct) {
  const c = Number.isFinite(clayPct) ? Math.min(100, Math.max(0, clayPct)) : 30;
  return Math.min(1, c / 45);
}

/** EUR formatting with thousands separator; null-safe. */
export function formatEur(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(n)} €`;
}

/** FX caption only when the adapter status is REAL; otherwise hidden. */
export function formatFxCaption(rate, status) {
  if (status !== 'REAL' || !Number.isFinite(rate)) return null;
  return `1 EUR ≈ ${Number(rate).toFixed(2)} MGA`;
}

/** Elevation metres → gentle terrain elevation offset in scene units. */
export function elevationToOffset(elevationM) {
  const e = Number.isFinite(elevationM) ? elevationM : 290;
  return Math.max(0, (e - 250) / 900);
}

/** Defensive pick of the top recommendation record. */
export function topRecommendation(recommendationSlice = {}) {
  const top = recommendationSlice?.top || [];
  return top[0] || null;
}

/** Forecast row with the heaviest rain (drives rain intensity). */
export function wettestForecastDay(forecastDays = []) {
  return forecastDays.reduce((best, day) => {
    const rain = Number(day?.rain_mm) || 0;
    return rain > (Number(best?.rain_mm) || 0) ? day : best;
  }, null);
}
