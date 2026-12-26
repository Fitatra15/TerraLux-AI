import { glowSprite } from './common';

/**
 * Beat 1 — Earth in deep space.
 * Shared Earth system: NASA Blue Marble CDN day texture with bump and ocean
 * roughness masks (procedural fallback if the CDN is unreachable), cloud shell
 * and Fresnel atmosphere; layered starfield. The camera pushes slowly toward
 * the rotating planet; there is no visitor control of the movement.
 */
export function buildPlanet(THREE, ctx) {
  const group = new THREE.Group();
  const { earth, stars } = ctx.shared;
  group.add(earth.group);
  group.add(stars.group);

  // Distant solar glow for cinematic keying.
  const sun = glowSprite(THREE, 0xfff0c8, 13, 0.8);
  sun.position.set(-20, 11, -26);
  group.add(sun);

  let t = 0;
  const camBase = new THREE.Vector3(0, 3.8, 13.4);
  return {
    group,
    bg: 0x02060d,
    fog: 0x02060d,
    cam: { pos: [camBase.x, camBase.y, camBase.z], look: [0, 0, 0] },
    update(dt) {
      t += dt;
      earth.earth.rotation.y += dt * 0.045;
      earth.clouds.rotation.y += dt * 0.058;
      stars.group.rotation.y += dt * 0.0018;
    },
    driftCamera(camera, progress) {
      camera.position.set(
        camBase.x * (1 - progress * 0.12),
        camBase.y * (1 - progress * 0.22),
        camBase.z - progress * 4.2,
      );
    },
    dispose() {
      // Shared assets are disposed by the engine.
    },
  };
}
