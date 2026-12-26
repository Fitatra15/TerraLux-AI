import { createEarthSystem, createStarfield, disposeEarthObject } from '../../three/earthAssets';
import { labelSprite, pin } from '../helpers';

/**
 * Stage 1 — Planetary baseline.
 * Reuses the production globe + starfield; adds a geographic pin for the
 * Luxembourg demonstration parcel. The globe itself remains a SIMULATED
 * illustrative render, never presented as a live observation.
 */
export function buildEarth(THREE, { data }) {
  const group = new THREE.Group();

  const earth = createEarthSystem(THREE, { radius: 3 });
  group.add(earth.group);
  const stars = createStarfield(THREE, { lightweight: false });
  group.add(stars.group);

  const parcel = data?.context?.parcel || {};
  const lat = ((parcel.latitude ?? 49.6116) * Math.PI) / 180;
  const lon = ((parcel.longitude ?? 6.1319) * Math.PI) / 180;
  const r = 3.06;
  const markerPos = new THREE.Vector3(
    r * Math.cos(lat) * Math.sin(lon),
    r * Math.sin(lat),
    r * Math.cos(lat) * Math.cos(lon),
  );

  const marker = pin(THREE, 0x6ee7b7, 1.0);
  marker.position.copy(markerPos);
  group.add(marker);

  const label = labelSprite(THREE, `Luxembourg · ${(parcel.latitude ?? 49.6116).toFixed(2)}°N ${(parcel.longitude ?? 6.1319).toFixed(2)}°E`, { size: 0.85 });
  label.position.copy(markerPos).add(new THREE.Vector3(0, 0.55, 0));
  group.add(label);

  let t = 0;
  return {
    group,
    cam: { pos: [0, 4.6, 25], look: [0, 0, 0], min: 5.5, max: 70 },
    update(dt, active) {
      t += dt;
      if (active) {
        earth.earth.rotation.y += 0.0016;
        earth.clouds.rotation.y += 0.0022;
        stars.group.rotation.y += 0.00012;
      }
      if (marker.userData.ring) {
        const s = 1 + Math.sin(t * 2.2) * 0.09;
        marker.userData.ring.scale.setScalar(s);
      }
    },
    dispose() {
      earth.cancelTexture();
      disposeEarthObject(group);
    },
  };
}
