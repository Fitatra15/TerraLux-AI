import { stdMat, groundPlane, pin, disposeGroup } from './common';

/**
 * Beat 10 — Aerial pull-back over the Luxembourg parcel. The brand statement
 * itself is rendered as unobtrusive DOM typography; this scene keeps the
 * landscape and the parcel marker in view while the camera rises.
 */
export function buildFinale(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};

  const ground = groundPlane(THREE, 60, 0x2f4a28, { segmentsX: 48, segmentsZ: 48 });
  group.add(ground);

  // Field strips around the marker.
  const strips = [[-9, -5, 9, 5, 0x4c7a34], [2, -6, 9, 5, 0x5c8438], [-8, 5, 8, 4, 0x58863c], [3, 5, 8, 4, 0x6e8a3a]];
  strips.forEach(([x, z, w, d, color]) => {
    const strip = new THREE.Mesh(new THREE.BoxGeometry(w, 0.14, d), stdMat(THREE, color, { roughness: 1 }));
    strip.position.set(x, 0.12, z);
    group.add(strip);
  });

  const marker = pin(THREE, 0x6ee7b7, 1.4);
  marker.position.set(0, 0.5, 0);
  group.add(marker);

  // Sparse tree line.
  for (let i = 0; i < 9; i += 1) {
    const tree = new THREE.Group();
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 0.6, 8), stdMat(THREE, 0x5a4028));
    trunk.position.y = 0.3;
    const crown = new THREE.Mesh(new THREE.ConeGeometry(0.5, 1.1, 9), stdMat(THREE, 0x2f6b34));
    crown.position.y = 1.1;
    tree.add(trunk, crown);
    tree.position.set(-16 + i * 4, 0, 12 - (i % 2) * 2);
    group.add(tree);
  }

  let t = 0;
  return {
    group,
    bg: 0x0e1c14,
    fog: 0x0e1c14,
    cam: { pos: [0, 15.5, 20], look: [0, 0, 0] },
    update(dt) {
      t += dt;
      if (marker.userData.ring) marker.userData.ring.scale.setScalar(1 + Math.sin(t * 2) * 0.12);
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
