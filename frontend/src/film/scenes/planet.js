import { labelSprite } from './common';

/**
 * Beat 1 — Realistic Earth in deep space.
 * The shared Earth system (NASA Blue Marble CDN texture with procedural
 * fallback) and layered starfield are owned by the engine; this beat animates
 * rotation and reports the cinematic provenance note internally.
 */
export function buildPlanet(THREE, ctx) {
  const group = new THREE.Group();
  const { earth, stars } = ctx.shared;
  group.add(earth.group);
  group.add(stars.group);

  const parcel = ctx.film?.parcel_identity || {};
  const caption = labelSprite(
    THREE,
    `${parcel.name || 'Luxembourg demonstration site'} · ${Number(parcel.latitude ?? 49.4958).toFixed(2)}°N ${Number(parcel.longitude ?? 5.9806).toFixed(2)}°E`,
    { size: 0.62, color: '#bff3dc' },
  );
  caption.position.set(0, 3.9, 0);
  group.add(caption);

  let t = 0;
  return {
    group,
    bg: 0x02060d,
    fog: 0x02060d,
    cam: { pos: [0, 5.2, 24], look: [0, 0, 0] },
    update(dt) {
      t += dt;
      earth.earth.rotation.y += dt * 0.045;
      earth.clouds.rotation.y += dt * 0.06;
      stars.group.rotation.y += dt * 0.0018;
    },
    dispose() {
      // Shared assets are disposed by the engine.
    },
  };
}
