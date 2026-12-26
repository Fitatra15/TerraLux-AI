import { pin, labelSprite } from './common';
import { latLonToVector } from '../mappings';

/**
 * Beat 2 — Continuous orbital descent toward Europe and Luxembourg.
 * The Earth keeps rotating; the camera closes on the real parcel coordinates.
 * No scene jump: the globe from beat 1 remains behind the marker group.
 */
export function buildApproach(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};
  const lat = Number(parcel.latitude ?? 49.4958);
  const lon = Number(parcel.longitude ?? 5.9806);

  const [mx, my, mz] = latLonToVector(lat, lon, 3.12);
  const marker = pin(THREE, 0x6ee7b7, 1.15);
  marker.position.set(mx, my, mz);
  group.add(marker);

  const label = labelSprite(THREE, `Luxembourg · ${lat.toFixed(3)}°N, ${lon.toFixed(3)}°E`, { size: 0.58 });
  label.position.set(mx * 1.12, my * 1.12 + 0.45, mz * 1.12);
  group.add(label);

  // Soft concentric guide rings around the location.
  const rings = [];
  for (let i = 0; i < 2; i += 1) {
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.22 + i * 0.16, 0.26 + i * 0.16, 40),
      new THREE.MeshBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: 0.35 - i * 0.12, side: THREE.DoubleSide, depthWrite: false }),
    );
    ring.position.set(mx, my, mz);
    ring.lookAt(0, 0, 0);
    group.add(ring);
    rings.push(ring);
  }

  let t = 0;
  return {
    group,
    bg: 0x02060d,
    fog: 0x02060d,
    cam: { pos: [4.6, 2.6, 9.5], look: [mx * 0.7, my * 0.7, mz * 0.7] },
    update(dt) {
      t += dt;
      const s = 1 + Math.sin(t * 2.4) * 0.1;
      if (marker.userData.ring) marker.userData.ring.scale.setScalar(s);
      rings.forEach((ring, i) => {
        ring.material.opacity = 0.22 + Math.max(0, Math.sin(t * 2 + i)) * 0.18;
      });
    },
    dispose() {
      group.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) obj.material.dispose();
      });
    },
  };
}
