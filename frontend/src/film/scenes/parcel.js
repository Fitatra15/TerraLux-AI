import { stdMat, groundPlane, pin, labelSprite, cloudSprite, disposeGroup, noise2 } from './common';
import { parcelPlotSide, elevationToOffset } from '../mappings';

/**
 * Beat 3 — Discovery of the real Luxembourg agricultural parcel.
 * Coordinates, area, elevation and slope come from the parcel identity slice.
 * Visual fields are schematic SIMULATED geometry; real observations are soil
 * profiles and NASA POWER climatology (see beats 4–5). No satellite raster is
 * claimed when the CDSE source is unavailable.
 */
export function buildParcel(THREE, ctx) {
  const group = new THREE.Group();
  const parcel = ctx.film?.parcel_identity || {};
  const side = parcelPlotSide(parcel.area_ha);
  const lift = elevationToOffset(parcel.elevation_m);

  const ground = groundPlane(THREE, 46, 0x33502a, {
    segmentsX: 56,
    segmentsZ: 56,
    heightFunc: (x, z) => noise2(x * 0.18, z * 0.18) * 1.05 + lift,
  });
  group.add(ground);

  // Selected parcel plot with a glowing boundary frame.
  const plot = new THREE.Mesh(
    new THREE.BoxGeometry(side, 0.34, side * 0.78),
    stdMat(THREE, 0x4d7a35, { roughness: 1 }),
  );
  plot.position.set(0, 0.28 + lift, 0);
  group.add(plot);

  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(side, 0.36, side * 0.78)),
    new THREE.LineBasicMaterial({ color: 0x9fffd2, transparent: true, opacity: 0.95 }),
  );
  edges.position.copy(plot.position);
  group.add(edges);

  // Surrounding schematic fields (SIMULATED layout).
  const others = [
    [-8.5, -6, 6.4, 4.4, 0x678a3a], [0, -6.6, 6.4, 4.4, 0x8a7f38], [8.5, -6, 6.4, 4.4, 0x3f6d33],
    [-8.5, 5.5, 6.4, 4.4, 0x58863c], [8.5, 5.5, 6.4, 4.4, 0x7c7334],
  ];
  others.forEach(([x, z, w, d, color]) => {
    const f = new THREE.Mesh(new THREE.BoxGeometry(w, 0.26, d), stdMat(THREE, color, { roughness: 1 }));
    f.position.set(x, 0.2 + noise2(x * 0.18, z * 0.18) * 0.8 + lift, z);
    group.add(f);
  });

  const marker = pin(THREE, 0x6ee7b7, 1.2);
  marker.position.set(0, 0.55 + lift, 0);
  group.add(marker);

  const coords = labelSprite(
    THREE,
    `${parcel.name || 'Esch-sur-Alzette parcel'} · ${Number(parcel.latitude ?? 49.4958).toFixed(4)}°N ${Number(parcel.longitude ?? 5.9806).toFixed(4)}°E · ${parcel.area_ha ?? '—'} ha`,
    { size: 0.56, color: '#d8f5e6' },
  );
  coords.position.set(0, 2.7 + lift, 0);
  group.add(coords);

  const clouds = new THREE.Group();
  for (let i = 0; i < 4; i += 1) {
    const puff = cloudSprite(THREE, 0.3);
    puff.position.set(-16 + i * 8.5, 6.6 + Math.random() * 1.4, -9 + (i % 3) * 7);
    clouds.add(puff);
  }
  group.add(clouds);

  let t = 0;
  return {
    group,
    bg: 0x0d1a10,
    fog: 0x0d1a10,
    cam: { pos: [12.5, 9.5, 14.5], look: [0, 0.6 + lift, 0] },
    update(dt) {
      t += dt;
      clouds.children.forEach((c, i) => {
        c.position.x += dt * (0.22 + i * 0.04);
        if (c.position.x > 22) c.position.x = -22;
      });
      edges.material.opacity = 0.65 + Math.sin(t * 3) * 0.3;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
