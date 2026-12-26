import { pin, labelSprite, glowSprite } from './common';
import { latLonToVector } from '../mappings';

/**
 * Beat 2 — Continuous orbital descent toward Europe and Luxembourg.
 * The globe remains on stage; a luminous trajectory arc leads to the real
 * parcel coordinates (WGS84 → sphere surface) and the camera closes in.
 */
export function buildApproach(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};
  const lat = Number(parcel.latitude ?? 49.4958);
  const lon = Number(parcel.longitude ?? 5.9806);

  const [mx, my, mz] = latLonToVector(lat, lon, 3.72);
  const marker = pin(THREE, 0x6ee7b7, 1.1);
  marker.position.set(mx, my, mz);
  group.add(marker);

  const beacon = glowSprite(THREE, 0x9fffd2, 1.7, 0.55);
  beacon.position.set(mx, my, mz);
  group.add(beacon);

  const label = labelSprite(THREE, `Luxembourg · ${lat.toFixed(3)}°N, ${lon.toFixed(3)}°E`, { size: 0.56 });
  label.position.set(mx * 1.18, my * 1.18 + 0.5, mz * 1.18);
  group.add(label);

  // Descent trajectory arc (space → marker).
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-7.5, 9.5, 13.5),
    new THREE.Vector3(mx * 0.35 + 1.5, my * 0.35 + 5.5, mz * 0.35 + 8),
    new THREE.Vector3(mx * 0.8, my * 0.8, mz * 0.8),
    new THREE.Vector3(mx, my, mz),
  ]);
  const trajectory = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 40, 0.018, 6, false),
    new THREE.MeshBasicMaterial({ color: 0x8fffd0, transparent: true, opacity: 0.4, blending: THREE.AdditiveBlending, depthWrite: false }),
  );
  group.add(trajectory);

  const rings = [];
  for (let i = 0; i < 3; i += 1) {
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.2 + i * 0.14, 0.24 + i * 0.14, 40),
      new THREE.MeshBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: 0.4 - i * 0.1, side: THREE.DoubleSide, depthWrite: false }),
    );
    ring.position.set(mx, my, mz);
    ring.lookAt(0, 0, 0);
    group.add(ring);
    rings.push(ring);
  }

  let t = 0;
  const target = new THREE.Vector3(mx * 0.86, my * 0.86, mz * 0.86);
  return {
    group,
    bg: 0x02060d,
    fog: 0x02060d,
    cam: { pos: [5.6, 4.2, 13.6], look: [mx * 0.62, my * 0.62, mz * 0.62] },
    update(dt) {
      t += dt;
      const s = 1 + Math.sin(t * 2.4) * 0.12;
      if (marker.userData.ring) marker.userData.ring.scale.setScalar(s);
      rings.forEach((ring, i) => {
        ring.material.opacity = Math.max(0.06, 0.34 + Math.sin(t * 2 + i * 0.9) * 0.16 - i * 0.08);
      });
      trajectory.material.opacity = 0.28 + Math.sin(t * 1.6) * 0.14;
    },
    driftCamera(camera, progress) {
      // Continue the descent: from the overview camera toward the marker.
      camera.position.lerpVectors(new THREE.Vector3(5.2, 4.0, 13.2), target.clone().multiplyScalar(2.35), progress);
    },
    dispose() {
      group.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          mats.forEach((m) => m.dispose());
        }
      });
    },
  };
}
