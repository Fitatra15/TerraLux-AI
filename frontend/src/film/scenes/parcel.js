import { stdMat, groundPlane, pin, labelSprite, createSkyDome, cloudSprite, disposeGroup, noise2 } from './common';
import { parcelPlotSide, elevationToOffset } from '../mappings';
import { createCropField, createGrassTufts } from '../three/crops.js';
import { createTree } from '../three/structures.js';
import { makeGroundCanvas } from '../three/textures.js';

/**
 * Beat 3 — Discovery of the real Luxembourg agricultural parcel.
 * WGS84 coordinates, area and elevation drive position/scale; the shared Esri
 * satellite basemap binds when tiles load (REAL reference imagery), otherwise
 * the deterministic pasture texture carries the scene honestly. The glowing
 * outline is a schematic footprint: the official cadastre polygon gate stays
 * UNAVAILABLE in the backend and is never presented as a survey boundary.
 */
export function buildParcel(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};
  const side = parcelPlotSide(parcel.area_ha);
  const lift = elevationToOffset(parcel.elevation_m);

  group.add(createSkyDome(THREE, { top: 0x16324a, horizon: 0x6f8f72 }));

  const ground = groundPlane(THREE, 52, 0x33502a, {
    segmentsX: 64,
    segmentsZ: 64,
    terrain: ctx.shared.terrain,
    heightFunc: (x, z) => noise2(x * 0.16, z * 0.16) * 0.85 + lift,
  });
  group.add(ground);

  // Selected parcel bed with furrowed soil texture and a glowing outline.
  const bedMat = stdMat(THREE, 0xffffff, { roughness: 1, map: makeGroundCanvas(THREE, {}) });
  const bed = new THREE.Mesh(new THREE.BoxGeometry(side, 0.22, side * 0.78), bedMat);
  bed.position.set(0, 0.16 + lift, 0);
  bed.receiveShadow = true;
  group.add(bed);

  const outlinePts = [];
  for (let i = 0; i <= 4; i += 1) {
    const u = i / 4;
    outlinePts.push(new THREE.Vector3(-side / 2 + u * side, 0.31 + lift, -side * 0.39));
  }
  for (let i = 0; i <= 4; i += 1) {
    const u = i / 4;
    outlinePts.push(new THREE.Vector3(side / 2, 0.31 + lift, -side * 0.39 + u * side * 0.78));
  }
  for (let i = 0; i <= 4; i += 1) {
    const u = i / 4;
    outlinePts.push(new THREE.Vector3(side / 2 - u * side, 0.31 + lift, side * 0.39));
  }
  for (let i = 0; i <= 4; i += 1) {
    const u = i / 4;
    outlinePts.push(new THREE.Vector3(-side / 2, 0.31 + lift, side * 0.39 - u * side * 0.78));
  }
  const outline = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(outlinePts),
    new THREE.LineBasicMaterial({ color: 0x9fffd2, transparent: true, opacity: 0.95 }),
  );
  group.add(outline);

  // Young barley stand inside the parcel (backend top candidate visual class).
  const crop = createCropField(THREE, 'barley', { width: side * 0.82, depth: side * 0.56, cols: 22, rows: 9, maturity: 0.42, seed: 11 });
  crop.group.position.y = 0.28 + lift;
  group.add(crop.group);

  // Surrounding fields and hedgerow trees.
  const surroundings = [
    { x: -9.5, z: -6.5, kind: 'wheat', maturity: 0.7, dry: 0.05 },
    { x: 0.5, z: -8.2, kind: 'rapeseed', maturity: 0.85, dry: 0 },
    { x: 10, z: -5.5, kind: 'wheat', maturity: 0.55, dry: 0.12 },
    { x: -10, z: 6.5, kind: 'wheat', maturity: 0.8, dry: 0 },
    { x: 9.5, z: 7.2, kind: 'rapeseed', maturity: 0.6, dry: 0.08 },
  ];
  surroundings.forEach((f, i) => {
    const field = createCropField(THREE, f.kind, { width: 7.4, depth: 4.4, cols: 18, rows: 8, maturity: f.maturity, dry: f.dry, seed: 30 + i });
    field.group.position.set(f.x, 0.12 + lift + noise2(f.x * 0.16, f.z * 0.16) * 0.7, f.z);
    group.add(field.group);
  });

  const tufts = createGrassTufts(THREE, { count: 220, area: { x: 44, z: 34 }, seed: 5 });
  tufts.group.position.y = lift;
  group.add(tufts.group);

  for (let i = 0; i < 8; i += 1) {
    const tree = createTree(THREE, 0.8 + (i % 3) * 0.22, i + 2);
    tree.group.position.set(-18 + i * 5.2, lift, 15 - (i % 2) * 3);
    group.add(tree.group);
  }

  const marker = pin(THREE, 0x6ee7b7, 1.25);
  marker.position.set(0, 0.5 + lift, 0);
  group.add(marker);

  const coords = labelSprite(
    THREE,
    `${parcel.name || 'Esch-sur-Alzette parcel'} · ${Number(parcel.latitude ?? 49.4958).toFixed(4)}°N ${Number(parcel.longitude ?? 5.9806).toFixed(4)}°E · ${parcel.area_ha ?? '—'} ha`,
    { size: 0.54, color: '#d8f5e6' },
  );
  coords.position.set(0, 4.35 + lift, 0);
  group.add(coords);

  const clouds = new THREE.Group();
  for (let i = 0; i < 5; i += 1) {
    const puff = cloudSprite(THREE, 0.26);
    puff.position.set(-20 + i * 8.5, 7.4 + Math.random() * 1.6, -11 + (i % 3) * 7);
    clouds.add(puff);
  }
  group.add(clouds);

  let t = 0;
  return {
    group,
    bg: 0x16324a,
    fog: 0x16324a,
    cam: { pos: [11.5, 8.6, 13.8], look: [0, 0.7 + lift, 0] },
    update(dt) {
      t += dt;
      crop.update(t, 0.25);
      tufts.update(t, 0.3);
      clouds.children.forEach((c, i) => {
        c.position.x += dt * (0.18 + i * 0.03);
        if (c.position.x > 26) c.position.x = -26;
      });
      outline.material.opacity = 0.62 + Math.sin(t * 3) * 0.28;
      if (marker.userData.ring) marker.userData.ring.scale.setScalar(1 + Math.sin(t * 2.2) * 0.14);
    },
    driftCamera(camera, progress) {
      const angle = 0.32 + progress * 0.34;
      camera.position.set(Math.sin(angle) * 13.5, 8.4 - progress * 1.6, Math.cos(angle) * 13.5);
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
