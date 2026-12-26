/**
 * Premium texture library for the cinematic film.
 *
 * Two provenance families:
 *  1. REMOTE REAL basemaps — Esri World Imagery satellite tiles fetched
 *     client-side; used as a visual basemap for the Luxembourg landscape.
 *     These are reference imagery, NOT Sentinel-2 analysis-ready pixels; the
 *     backend keeps the CDSE Sentinel-2 gate UNAVAILABLE independently.
 *  2. PROCEDURAL canvas textures — grass, furrows, soil layers, wood, grain;
 *     deterministic, offline, labelled SIMULATED where the visual is illustrative.
 *
 * Pure helpers (tile math, RNG) are exported separately so they run in node
 * tests without a DOM.
 */

/** Deterministic seeded RNG (mulberry32). */
export function rng(seed = 1) {
  let a = seed >>> 0;
  return () => {
    a += 0x6d2b79f5;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** WGS84 → Web Mercator tile coordinates (pure; testable in node). */
export function esriTileXY(lat, lon, z) {
  const n = 2 ** z;
  const x = Math.floor(((lon + 180) / 360) * n);
  const latRad = (lat * Math.PI) / 180;
  const y = Math.floor(
    ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n,
  );
  return { x, y, n };
}

export const ESRI_TILE_URL = (z, x, y) =>
  `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${y}/${x}`;

async function loadImageBitmap(url) {
  const response = await fetch(url, { mode: 'cors' });
  if (!response.ok) throw new Error(`tile HTTP ${response.status}`);
  const blob = await response.blob();
  return createImageBitmap(blob);
}

/**
 * Compose a (span×span) satellite tile mosaic around the WGS84 point.
 * Resolves null when the tile network is unavailable; callers fall back to
 * the procedural ground texture — never to a fabricated claim of imagery.
 */
export async function loadEsriMosaic(THREE, lat, lon, { z = 15, span = 3, tile = 256 } = {}) {
  const { x: cx, y: cy } = esriTileXY(lat, lon, z);
  const size = span * tile;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#1a2418';
  ctx.fillRect(0, 0, size, size);

  const jobs = [];
  for (let dy = 0; dy < span; dy += 1) {
    for (let dx = 0; dx < span; dx += 1) {
      const tx = cx + dx - Math.floor(span / 2);
      const ty = cy + dy - Math.floor(span / 2);
      jobs.push(
        loadImageBitmap(ESRI_TILE_URL(z, tx, ty))
          .then((img) => ({ img, dx, dy }))
          .catch(() => null),
      );
    }
  }
  const settled = await Promise.all(jobs);
  let ok = 0;
  settled.forEach((item) => {
    if (!item) return;
    ctx.drawImage(item.img, item.dx * tile, item.dy * tile, tile, tile);
    ok += 1;
  });
  if (ok === 0) return null;

  // Gentle colour grading so the basemap blends with the cinematic palette.
  ctx.globalCompositeOperation = 'multiply';
  ctx.fillStyle = 'rgba(214,226,196,0.35)';
  ctx.fillRect(0, 0, size, size);
  ctx.globalCompositeOperation = 'source-over';

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  texture.wrapS = THREE.ClampToEdgeWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  return { texture, tilesLoaded: ok, tilesTotal: span * span };
}

/* ------------------------------------------------------------------ */
/* Procedural canvas textures                                          */
/* ------------------------------------------------------------------ */

function canvasTexture(THREE, width, height, painter, { srgb = true } = {}) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  painter(ctx, width, height);
  const texture = new THREE.CanvasTexture(canvas);
  if (srgb) texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.anisotropy = 4;
  return texture;
}

/** Patchy pasture/arable ground with furrow stripes and moisture variation. */
export function makeGroundCanvas(THREE, { dry = 0 } = {}) {
  return canvasTexture(THREE, 512, 512, (ctx, w, h) => {
    const rand = rng(42);
    const base = dry > 0.5 ? [138, 118, 66] : [74, 108, 56];
    ctx.fillStyle = `rgb(${base[0]},${base[1]},${base[2]})`;
    ctx.fillRect(0, 0, w, h);
    // Field blotches.
    for (let i = 0; i < 90; i += 1) {
      const x = rand() * w;
      const y = rand() * h;
      const r = 18 + rand() * 70;
      const tone = rand();
      const c = dry > 0.5
        ? [150 - tone * 30, 128 - tone * 26, 72 + tone * 20]
        : [60 + tone * 40, 96 + tone * 42, 44 + tone * 26];
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},0.55)`);
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    }
    // Ploughed furrow stripes.
    ctx.strokeStyle = 'rgba(40,32,20,0.22)';
    ctx.lineWidth = 3;
    for (let y = 0; y < h; y += 22) {
      ctx.beginPath();
      ctx.moveTo(0, y + rand() * 4);
      ctx.lineTo(w, y + rand() * 4);
      ctx.stroke();
    }
    // Fine speckle (vegetation / soil grains).
    for (let i = 0; i < 2600; i += 1) {
      const shade = rand();
      ctx.fillStyle = shade > 0.5 ? 'rgba(38,66,30,0.35)' : 'rgba(96,78,46,0.28)';
      ctx.fillRect(rand() * w, rand() * h, 1.6, 1.6);
    }
  });
}

/** A single soil cutaway band: layered loam with speckles and pore marks. */
export function makeSoilBandCanvas(THREE, { base = [96, 68, 40], speckle = [58, 40, 24], wet = 0.3 } = {}) {
  return canvasTexture(THREE, 512, 160, (ctx, w, h) => {
    const rand = rng(base[0] * 7 + base[1]);
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    const dark = wet > 0.5 ? 0.55 : 0.8;
    grad.addColorStop(0, `rgb(${base[0] * dark | 0},${base[1] * dark | 0},${base[2] * dark | 0})`);
    grad.addColorStop(1, `rgb(${base[0] * 0.7 | 0},${base[1] * 0.7 | 0},${base[2] * 0.7 | 0})`);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
    // Aggregates / stones.
    for (let i = 0; i < 240; i += 1) {
      const r = 1 + rand() * 4.5;
      const c = rand();
      ctx.fillStyle = c > 0.7
        ? 'rgba(205,196,178,0.5)'
        : `rgba(${speckle[0]},${speckle[1]},${speckle[2]},${0.35 + rand() * 0.4})`;
      ctx.beginPath();
      ctx.ellipse(rand() * w, rand() * h, r, r * 0.7, rand() * Math.PI, 0, Math.PI * 2);
      ctx.fill();
    }
    // Organic streaks (top band richer).
    for (let i = 0; i < 40; i += 1) {
      ctx.strokeStyle = `rgba(36,26,14,${0.12 + rand() * 0.22})`;
      ctx.lineWidth = 1 + rand() * 2;
      const y = rand() * h;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.bezierCurveTo(w * 0.3, y + rand() * 14 - 7, w * 0.7, y + rand() * 14 - 7, w, y);
      ctx.stroke();
    }
    // Wet glisten.
    if (wet > 0.4) {
      for (let i = 0; i < 26; i += 1) {
        const x = rand() * w;
        const y = rand() * h;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 4 + rand() * 8);
        g.addColorStop(0, 'rgba(120,170,220,0.35)');
        g.addColorStop(1, 'rgba(120,170,220,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, 12, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  });
}

/** Cumulus billboard: several soft lobes with a lit top and shaded base. */
export function makeCloudCanvas(THREE, { dark = 0 } = {}) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 160;
  const ctx = canvas.getContext('2d');
  const rand = rng(dark ? 91 : 12);
  const lobes = [
    [70, 104, 42], [118, 84, 52], [168, 100, 40], [100, 112, 38], [150, 116, 34],
  ];
  lobes.forEach(([cx, cy, r]) => {
    const g = ctx.createRadialGradient(cx - r * 0.25, cy - r * 0.3, r * 0.1, cx, cy, r);
    const lift = dark > 0.5 ? 150 : 255;
    g.addColorStop(0, `rgba(${lift},${lift - 8},${lift - 18},0.85)`);
    g.addColorStop(0.7, `rgba(${lift - 30},${lift - 38},${lift - 46},0.45)`);
    g.addColorStop(1, 'rgba(180,190,200,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy + rand() * 4, r, 0, Math.PI * 2);
    ctx.fill();
  });
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Weathered wood planks for barn and crates. */
export function makeWoodCanvas(THREE, base = [146, 112, 74]) {
  return canvasTexture(THREE, 256, 256, (ctx, w, h) => {
    const rand = rng(77);
    ctx.fillStyle = `rgb(${base[0]},${base[1]},${base[2]})`;
    ctx.fillRect(0, 0, w, h);
    for (let y = 0; y < h; y += 32) {
      ctx.fillStyle = 'rgba(60,40,22,0.35)';
      ctx.fillRect(0, y, w, 2);
      for (let i = 0; i < 26; i += 1) {
        ctx.strokeStyle = `rgba(70,48,26,${0.12 + rand() * 0.2})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        const yy = y + rand() * 30;
        ctx.moveTo(0, yy);
        ctx.bezierCurveTo(w * 0.4, yy + rand() * 6 - 3, w * 0.7, yy + rand() * 6 - 3, w, yy);
        ctx.stroke();
      }
    }
  });
}

/** Golden grain close texture for silo fill and straw bales. */
export function makeGrainCanvas(THREE) {
  return canvasTexture(THREE, 256, 256, (ctx, w, h) => {
    const rand = rng(5);
    ctx.fillStyle = '#c8a24e';
    ctx.fillRect(0, 0, w, h);
    for (let i = 0; i < 1800; i += 1) {
      const x = rand() * w;
      const y = rand() * h;
      ctx.fillStyle = rand() > 0.5 ? 'rgba(232,204,120,0.5)' : 'rgba(122,92,40,0.45)';
      ctx.beginPath();
      ctx.ellipse(x, y, 1.8, 0.8, rand() * Math.PI, 0, Math.PI * 2);
      ctx.fill();
    }
  });
}

/** Remote image loader with honest null resolution (no fabricated texture). */
export async function loadRemoteTexture(THREE, url, { srgb = true } = {}) {
  try {
    const img = await loadImageBitmap(url);
    const texture = new THREE.Texture(img);
    if (srgb) texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 8;
    texture.needsUpdate = true;
    return texture;
  } catch {
    return null;
  }
}
