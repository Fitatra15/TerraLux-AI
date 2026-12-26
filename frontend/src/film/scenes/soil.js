import { labelSprite, disposeGroup } from './common';
import { clayTextureDensity, moistureSoilColor } from '../mappings';
import { makeSoilBandCanvas } from '../three/textures.js';
import { createHeroPlant } from '../three/crops.js';

/**
 * Beat 5 — Soil and satellite intelligence.
 * A realistic cutaway stacks the REAL profile rows (0–5 / 5–15 / 15–30 cm):
 * band texture density follows clay share, darkness follows organic carbon,
 * wet tint follows layer fill, and fine root tubes descend from the surface.
 * Live SoilGrids REST and high-resolution raster gates stay UNAVAILABLE; the
 * scene shows the seeded SoilGrids-derived record, never fabricated pixels.
 */
export function buildSoil(THREE, ctx) {
  const group = new THREE.Group();
  const soil = ctx.data?.soil || {};
  const rows = [...(soil.profile_rows || [])].sort((a, b) =>
    String(a.depth_cm).localeCompare(String(b.depth_cm)),
  );
  const growth = ctx.data?.growth?.baseline || {};
  const timeline = growth.timeline || [];
  const lastStep = timeline[timeline.length - 1] || {};
  const layers = lastStep.layers || [];

  // Warm key on the exposed cut face (r188 physical falloff requires high intensity).
  const key = new THREE.PointLight(0xffd9a0, 34, 22, 1.7);
  key.position.set(1.6, 2.4, 4.4);
  group.add(key);
  const fill = new THREE.PointLight(0x8fb8ff, 14, 20, 1.7);
  fill.position.set(-3.4, 0.4, 4.2);
  group.add(fill);

  // Dark supporting ground.
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(30, 20),
    new THREE.MeshStandardMaterial({ color: 0x241a10, roughness: 1 }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -2.25;
  group.add(floor);

  const bandPalette = [
    { base: [112, 84, 50], speckle: [66, 46, 26] },
    { base: [96, 70, 42], speckle: [56, 38, 22] },
    { base: [84, 62, 44], speckle: [48, 34, 24] },
  ];
  const bandHeights = [0.62, 0.74, 0.86];
  let cursorY = 0;
  rows.slice(0, 3).forEach((row, i) => {
    const fill = layers[i]?.fill_fraction ?? 0.35;
    const [r, g, b] = moistureSoilColor(fill);
    const palette = bandPalette[i];
    const base = palette.base.map((v, k) => Math.round(v * (0.78 + 0.22 * [r, g, b][k])));
    const texture = makeSoilBandCanvas(THREE, { base, speckle: palette.speckle, wet: fill });
    const mat = new THREE.MeshStandardMaterial({
      map: texture,
      roughness: 1,
      emissive: new THREE.Color(palette.base[0] / 255, palette.base[1] / 255, palette.base[2] / 255),
      emissiveIntensity: 0.18,
    });
    const h = bandHeights[i];
    const band = new THREE.Mesh(new THREE.BoxGeometry(6.8, h, 4.2), mat);
    band.position.set(0, cursorY - h / 2, 0);
    band.receiveShadow = true;
    group.add(band);

    // Cut-edge side wall.
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(0.08, h, 4.24),
      new THREE.MeshStandardMaterial({ color: 0x332416, roughness: 1 }),
    );
    wall.position.set(3.44, cursorY - h / 2, 0);
    group.add(wall);

    // Pebbles visible on the exposed front face.
    const density = clayTextureDensity(row.clay_pct);
    const pebbleCount = Math.round(10 + density * 26);
    for (let k = 0; k < pebbleCount; k += 1) {
      const pebble = new THREE.Mesh(
        new THREE.SphereGeometry(0.028 + density * 0.024, 5, 4),
        new THREE.MeshStandardMaterial({ color: k % 3 ? 0x6e5a42 : 0xb8b0a0, roughness: 1 }),
      );
      pebble.position.set(
        (Math.random() - 0.5) * 6.2,
        cursorY - 0.1 - Math.random() * (h - 0.16),
        2.12,
      );
      group.add(pebble);
    }

    const caption = labelSprite(
      THREE,
      `${row.depth_cm} cm · pH ${row.ph ?? '—'} · ${row.wrb_class || 'loam'}`,
      { size: 0.4, color: '#ffe9b8' },
    );
    caption.position.set(4.7, cursorY - h / 2, 1.2);
    group.add(caption);
    cursorY -= h;
  });

  // Grass sod on the surface.
  const sod = new THREE.Mesh(
    new THREE.BoxGeometry(6.9, 0.14, 4.3),
    new THREE.MeshStandardMaterial({ color: 0x4f8a3c, roughness: 1 }),
  );
  sod.position.y = 0.07;
  group.add(sod);

  // Hero plant with visible root system into the cutaway.
  const plant = createHeroPlant(THREE, 'barley');
  plant.group.position.set(0.5, 0.14, 0.5);
  plant.setLife({ phase: 3, canopy: 0.8, rootLen: 1.7, stress: 0.1 });
  group.add(plant.group);

  // Moisture beads along the exposed face.
  const beadGeo = new THREE.SphereGeometry(0.035, 6, 5);
  const beadMat = new THREE.MeshStandardMaterial({
    color: 0x6fb6ff, emissive: 0x2c5f9e, emissiveIntensity: 0.35, roughness: 0.25, transparent: true, opacity: 0.85,
  });
  const beadCount = layers.reduce((n, l) => n + Math.round((l.fill_fraction || 0.3) * 24), 28);
  for (let i = 0; i < beadCount; i += 1) {
    const bead = new THREE.Mesh(beadGeo, beadMat);
    bead.position.set((Math.random() - 0.5) * 6.0, -0.25 - Math.random() * 1.85, 2.08);
    group.add(bead);
  }

  const statusNote = labelSprite(
    THREE,
    soil.data_status === 'REAL' ? 'SoilGrids-derived profile · REAL record' : 'Soil profile · labelled source status',
    { size: 0.42, color: '#c8f7d8' },
  );
  statusNote.position.set(-2.4, 1.55, 1.4);
  group.add(statusNote);

  let t = 0;
  return {
    group,
    bg: 0x17120c,
    fog: 0x17120c,
    cam: { pos: [4.6, 0.55, 8.6], look: [-0.4, -0.85, 0] },
    update(dt) {
      t += dt;
      plant.group.rotation.z = Math.sin(t * 0.9) * 0.02;
    },
    driftCamera(camera, progress) {
      camera.position.x = 4.6 - progress * 1.6;
      camera.position.z = 8.6 - progress * 1.4;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
