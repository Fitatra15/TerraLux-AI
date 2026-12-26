import { stdMat, labelSprite, disposeGroup } from './common';
import {
  GROWTH_PHASES, rootDepthToSceneLength, canopyToScale, phaseIndexFromStage,
} from '../mappings';

/**
 * Beat 8 — Crop growth simulation.
 * The 12-month digital-twin timeline (SIMULATED) drives the lifecycle visuals:
 * phenology stage, canopy proxy and root depth. Above-ground phase groups and
 * below-ground roots animate automatically; the lifecycle slider exists nowhere.
 */
export function buildGrowth(THREE, ctx) {
  const group = new THREE.Group();
  const growth = ctx.data?.growth || {};
  const baseline = growth.baseline || {};
  const timeline = baseline.timeline || [];

  // Soil cutaway box; top surface y = 0.
  const soil = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.7, 5.2), stdMat(THREE, 0x5a4028, { roughness: 1 }));
  soil.position.y = -0.35;
  group.add(soil);

  const phases = GROWTH_PHASES.map(() => new THREE.Group());
  group.add(...phases);

  const stemMat = stdMat(THREE, 0x4e8a3f, { roughness: 0.9 });
  const leafMat = stdMat(THREE, 0x5ea04a, { roughness: 0.85 });

  // 0 Seed.
  const seed = new THREE.Mesh(new THREE.SphereGeometry(0.22, 12, 10), stdMat(THREE, 0x8a6a3a, { roughness: 0.8 }));
  seed.position.set(0, 0.14, 0);
  phases[0].add(seed);

  // 1 Germination shoots.
  for (let i = 0; i < 3; i += 1) {
    const shoot = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.035, 0.34, 6), stdMat(THREE, 0xd8e6b0));
    shoot.position.set(-0.2 + i * 0.2, 0.17, 0);
    shoot.rotation.z = (i - 1) * 0.25;
    phases[1].add(shoot);
  }

  // 2 Roots (built below the cut plane; length driven by backend root depth).
  const rootsGroup = new THREE.Group();
  for (let i = 0; i < 7; i += 1) {
    const pts = [
      new THREE.Vector3(0, -0.02, 0),
      new THREE.Vector3((i - 3) * 0.14, -0.3, (Math.random() - 0.5) * 0.24),
      new THREE.Vector3((i - 3) * 0.2, -0.68, (Math.random() - 0.5) * 0.4),
    ];
    rootsGroup.add(new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: 0xc9a877, transparent: true, opacity: 0.9 }),
    ));
  }
  phases[2].add(rootsGroup);

  // 3 Vegetative stems + leaves.
  for (let i = 0; i < 4; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.045, 0.85, 7), stemMat);
    stem.position.set(-0.28 + i * 0.19, 0.42, 0);
    phases[3].add(stem);
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.16, 8, 6), leafMat);
    leaf.scale.set(1.6, 0.35, 0.7);
    leaf.position.set(-0.28 + i * 0.19 + 0.16, 0.62, 0.05);
    phases[3].add(leaf);
  }

  // 4 Flowering.
  for (let i = 0; i < 5; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.04, 1.05, 7), stemMat);
    stem.position.set(-0.3 + i * 0.15, 0.52, 0);
    phases[4].add(stem);
    const bloom = new THREE.Mesh(new THREE.IcosahedronGeometry(0.12, 0), stdMat(THREE, 0xf4d35e, { emissive: 0x6b5310, emissiveIntensity: 0.2 }));
    bloom.position.set(-0.3 + i * 0.15, 1.12, 0);
    phases[4].add(bloom);
  }

  // 5 Grain heads.
  for (let i = 0; i < 5; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.04, 1.2, 7), stdMat(THREE, 0x9aa65a));
    stem.position.set(-0.3 + i * 0.15, 0.6, 0);
    phases[5].add(stem);
    const head = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.3, 3, 8), stdMat(THREE, 0xd8c884));
    head.position.set(-0.3 + i * 0.15, 1.32, 0);
    phases[5].add(head);
  }

  // 6 Harvest: bundled stalks + basket.
  for (let i = 0; i < 6; i += 1) {
    const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.024, 1.0, 6), stdMat(THREE, 0xc8b46a));
    stalk.position.set(-0.12 + (i % 3) * 0.12, 0.5, (i - 2.5) * 0.08);
    stalk.rotation.z = (i - 2.5) * 0.07;
    phases[6].add(stalk);
  }
  const basket = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.4, 0.34, 12, 1, true), stdMat(THREE, 0x9a7448, { roughness: 0.9 }));
  basket.position.set(0.95, 0.17, 0.3);
  phases[6].add(basket);

  // Soil moisture particles from digital-twin layer fill fractions.
  const moistureTotal = timeline.length
    ? timeline[timeline.length - 1].layers?.reduce((n, l) => n + Math.round((l.fill_fraction || 0.3) * 18), 0) || 42
    : 42;
  const mPos = new Float32Array(moistureTotal * 3);
  for (let i = 0; i < moistureTotal; i += 1) {
    mPos[i * 3] = (Math.random() - 0.5) * 6.4;
    mPos[i * 3 + 1] = -0.12 - Math.random() * 0.58;
    mPos[i * 3 + 2] = (Math.random() - 0.5) * 6.4;
  }
  const mGeo = new THREE.BufferGeometry();
  mGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
  group.add(new THREE.Points(mGeo, new THREE.PointsMaterial({ color: 0x6fb6ff, size: 0.08, transparent: true, opacity: 0.55 })));

  const metrics = baseline.metrics || {};
  const yieldCaption = labelSprite(
    THREE,
    metrics.simulated_yield_t_ha ? `Simulated yield ${metrics.simulated_yield_t_ha} t/ha · ${metrics.risk_level || 'Low'} risk` : 'Growth model · SIMULATED timeline',
    { size: 0.46, color: '#ffe9b8' },
  );
  yieldCaption.position.set(0, -1.15, 3.4);
  group.add(yieldCaption);

  let activePhase = -1;
  const applyPhase = (p) => {
    activePhase = p;
    phases.forEach((g, i) => { g.visible = i === p; });
  };
  applyPhase(0);

  return {
    group,
    bg: 0x101d12,
    fog: 0x101d12,
    cam: { pos: [0, 3.8, 9.6], look: [0, 0.25, 0] },
    update(dt, ctx2 = {}) {
      const progress = ctx2.progress ?? 0;
      const step = timeline[Math.min(timeline.length - 1, Math.floor(progress * timeline.length))] || {};
      const visualPhase = Math.min(GROWTH_PHASES.length - 1, Math.floor(progress * GROWTH_PHASES.length));
      const backendPhase = phaseIndexFromStage(step.stage);
      applyPhase(Math.max(visualPhase, backendPhase));

      const canopyScale = canopyToScale(step.canopy_proxy ?? (visualPhase >= 3 ? 0.6 : 0.2));
      phases[3].scale.setScalar(canopyScale);
      phases[4].scale.setScalar(canopyScale);
      phases[5].scale.setScalar(canopyScale);

      const rootLen = rootDepthToSceneLength(step.root_depth_cm ?? 10);
      rootsGroup.children.forEach((line, i) => {
        const attr = line.geometry.attributes.position;
        attr.setY(2, -0.2 - (rootLen * (0.6 + (i % 3) * 0.18)));
        attr.needsUpdate = true;
      });

      // Slight wind sway on active above-ground stems only.
      if (activePhase >= 3 && phases[activePhase]) {
        phases[activePhase].rotation.z = Math.sin(performance.now() * 0.0012) * 0.015;
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
