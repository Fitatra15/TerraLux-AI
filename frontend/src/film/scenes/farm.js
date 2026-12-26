import { groundPlane, createSkyDome, labelSprite, disposeGroup } from './common';
import { marginToFill } from '../mappings';
import { createCropField, createGrassTufts } from '../three/crops.js';
import { createBarn, createSilo, createPivot, createDitch, createFence, createTree } from '../three/structures.js';

/**
 * Beat 7 — Digital agricultural farm.
 * Baseline and drought digital-twin scenarios (SIMULATED) crossfade
 * automatically: living crop stands first, dry stress palette after the beat
 * midpoint. No visitor scenario toggle exists. Silo fill reflects baseline
 * margin; pivot irrigation runs during the normal half.
 */
export function buildFarm(THREE, ctx) {
  const group = new THREE.Group();
  const farm = ctx.data?.farm || {};
  const rows = farm.comparison?.rows || [];
  const baseline = rows[0]?.metrics || {};
  const drought = rows[1]?.metrics || {};

  group.add(createSkyDome(THREE, { top: 0x1c3326, horizon: 0x7d9272 }));
  const ground = groundPlane(THREE, 40, 0x3c4a2c, { segmentsX: 40, segmentsZ: 40, terrain: ctx.shared.terrain });
  group.add(ground);

  const fadeGroup = (g, opacity) => {
    g.traverse((obj) => {
      if (obj.material) {
        obj.material.transparent = true;
        obj.material.opacity = opacity;
      }
    });
  };

  const normalGroup = new THREE.Group();
  const dryGroup = new THREE.Group();
  const fieldDefs = [
    { x: -8.4, z: -3.6, kind: 'wheat', m: 0.82 },
    { x: 0, z: -3.8, kind: 'rapeseed', m: 0.9 },
    { x: 8.4, z: -3.6, kind: 'barley', m: 0.78 },
    { x: -8.4, z: 3.6, kind: 'barley', m: 0.7 },
    { x: 0, z: 3.8, kind: 'wheat', m: 0.74 },
    { x: 8.4, z: 3.6, kind: 'rapeseed', m: 0.66 },
  ];
  fieldDefs.forEach((f) => {
    const ok = createCropField(THREE, f.kind, { width: 6.6, depth: 3.8, cols: 18, rows: 8, maturity: f.m, dry: 0, seed: 200 + f.x });
    ok.group.position.set(f.x, 0.08, f.z);
    normalGroup.add(ok.group);

    const dr = createCropField(THREE, f.kind, { width: 6.6, depth: 3.8, cols: 18, rows: 8, maturity: 0.95, dry: 1, seed: 210 + f.x });
    dr.group.position.set(f.x, 0.08, f.z);
    dryGroup.add(dr.group);
  });
  group.add(normalGroup, dryGroup);
  fadeGroup(dryGroup, 0);

  const barn = createBarn(THREE);
  barn.group.position.set(13.4, 0, 9.4);
  barn.group.rotation.y = -0.5;
  group.add(barn.group);

  const fillA = marginToFill(baseline.margin_eur);
  const siloA = createSilo(THREE, { r: 0.7, h: 3.0, fill: fillA });
  siloA.group.position.set(10.6, 0, 9.6);
  group.add(siloA.group);
  const siloB = createSilo(THREE, { r: 0.58, h: 2.5, fill: marginToFill(drought.margin_eur) });
  siloB.group.position.set(12.2, 0, 10.4);
  group.add(siloB.group);

  const pivot = createPivot(THREE, 6.2);
  pivot.group.position.set(-3.4, 0, 9.2);
  group.add(pivot.group);

  const ditch = createDitch(THREE, 15);
  ditch.group.position.set(4, 0.02, 6.6);
  ditch.group.rotation.y = 0.08;
  group.add(ditch.group);

  const fence = createFence(THREE, 16);
  fence.group.position.set(0, 0, 13.4);
  group.add(fence.group);

  for (let i = 0; i < 7; i += 1) {
    const tree = createTree(THREE, 0.85 + (i % 3) * 0.2, i + 90);
    tree.group.position.set(-17 + i * 5.4, 0, -12.5 + (i % 2) * 2);
    group.add(tree.group);
  }

  const tufts = createGrassTufts(THREE, { count: 200, area: { x: 38, z: 26 }, seed: 8 });
  group.add(tufts.group);

  const scenarioLabel = labelSprite(THREE, 'Digital twin · baseline vs drought scenario', { size: 0.46, color: '#d8ffe8' });
  scenarioLabel.position.set(-6.5, 3.4, -6);
  group.add(scenarioLabel);
  group.userData.scenarioLabel = scenarioLabel;

  let angle = 0;
  return {
    group,
    bg: 0x1c3326,
    fog: 0x1c3326,
    cam: { pos: [15.5, 8.6, 15.8], look: [3.6, 0.9, 5.2] },
    update(dt, ctx2 = {}) {
      const progress = ctx2.progress ?? 0;
      const droughtMix = progress > 0.55 ? Math.min(1, (progress - 0.55) / 0.3) : 0;
      fadeGroup(normalGroup, 1 - droughtMix);
      fadeGroup(dryGroup, droughtMix);
      if (droughtMix < 0.5) pivot.update(dt, true);
      else pivot.update(dt, false);
      ditch.update(performance.now() / 1000);
      tufts.update(performance.now() / 1000, 0.2 + droughtMix * 0.2);
      angle += dt * 0.1;
    },
    driftCamera(camera, progress) {
      camera.position.y = 10.5 + progress * 1.8;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
