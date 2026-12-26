import { groundPlane, pin, createSkyDome, disposeGroup, noise2 } from './common';
import { createCropField } from '../three/crops.js';
import { createTree } from '../three/structures.js';

/**
 * Beat 10 — Aerial pull-back over the Luxembourg parcel. The camera rises
 * above the real-coordinate landscape; brand typography stays in the DOM.
 * The parcel marker and surrounding fields close the scientific journey.
 */
export function buildFinale(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};

  group.add(createSkyDome(THREE, { top: 0x1a2740, horizon: 0xd89a6a }));
  const ground = groundPlane(THREE, 70, 0x2f4a28, {
    segmentsX: 56,
    segmentsZ: 56,
    terrain: ctx.shared.terrain,
    heightFunc: (x, z) => noise2(x * 0.12, z * 0.12) * 0.9,
  });
  group.add(ground);

  // Surrounding field mosaic.
  const strips = [
    { x: -11, z: -7, kind: 'wheat', m: 0.9 },
    { x: 2, z: -9, kind: 'rapeseed', m: 0.85 },
    { x: -10, z: 6, kind: 'barley', m: 0.82 },
    { x: 4, z: 7, kind: 'wheat', m: 0.7 },
    { x: 14, z: -2, kind: 'rapeseed', m: 0.75 },
  ];
  strips.forEach((s, i) => {
    const field = createCropField(THREE, s.kind, { width: 9, depth: 5.4, cols: 22, rows: 10, maturity: s.m, seed: 500 + i });
    field.group.position.set(s.x, 0.14 + noise2(s.x * 0.12, s.z * 0.12) * 0.8, s.z);
    group.add(field.group);
  });

  // Rural lane.
  const lane = new THREE.Mesh(
    new THREE.PlaneGeometry(26, 1.1),
    new THREE.MeshStandardMaterial({ color: 0x8a7a5e, roughness: 1 }),
  );
  lane.rotation.x = -Math.PI / 2;
  lane.rotation.z = 0.34;
  lane.position.set(-2, 0.16, 1);
  group.add(lane);

  const marker = pin(THREE, 0x6ee7b7, 1.5);
  marker.position.set(0, 0.6, 0);
  group.add(marker);

  for (let i = 0; i < 14; i += 1) {
    const tree = createTree(THREE, 0.7 + (i % 4) * 0.16, i + 700);
    tree.group.position.set(-24 + i * 3.7, 0.1, 18 - (i % 3) * 2.4);
    group.add(tree.group);
  }

  let t = 0;
  return {
    group,
    bg: 0x1a2740,
    fog: 0x1a2740,
    cam: { pos: [0, 13.5, 21], look: [0, 0, 0] },
    update(dt) {
      t += dt;
      if (marker.userData.ring) marker.userData.ring.scale.setScalar(1 + Math.sin(t * 2) * 0.12);
    },
    driftCamera(camera, progress) {
      camera.position.y = 13.5 + progress * 6.5;
      camera.position.z = 21 + progress * 7;
      camera.position.x = Math.sin(progress * Math.PI) * 3.5;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
