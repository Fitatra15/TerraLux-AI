import { stdMat, labelSprite, disposeGroup } from '../helpers';

/**
 * Stage 6 — Crop growth simulation.
 * Seven lifecycle phases on one soil profile: seed → germination → roots →
 * vegetative → flowering → grain → harvest. Above-ground parts visible; roots
 * drawn below the soil cut. Timeline and yields are SIMULATED digital-twin
 * outputs driven by the existing growth engine payload.
 */
export const GROWTH_PHASES = [
  'Seed',
  'Germination',
  'Root development',
  'Vegetative growth',
  'Flowering',
  'Grain development',
  'Harvest',
];

export function buildGrowth(THREE, { data, engineState }) {
  const group = new THREE.Group();
  group.position.x = 2.2; // keep subjects clear of the auth panel on desktop

  // Soil profile box; top surface y = 0.
  const soil = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.7, 5.2), stdMat(THREE, 0x5a4028, { roughness: 1 }));
  soil.position.y = -0.35;
  group.add(soil);

  const phases = GROWTH_PHASES.map(() => new THREE.Group());
  group.add(...phases);

  const stemMat = stdMat(THREE, 0x4e8a3f, { roughness: 0.9 });
  const leafMat = stdMat(THREE, 0x5ea04a, { roughness: 0.85 });

  // 0 seed
  const seed = new THREE.Mesh(new THREE.SphereGeometry(0.22, 12, 10), stdMat(THREE, 0x8a6a3a, { roughness: 0.8 }));
  seed.position.set(0, 0.14, 0);
  phases[0].add(seed);

  // 1 germination: pale shoots breaking the surface.
  for (let i = 0; i < 3; i += 1) {
    const shoot = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.035, 0.34, 6), stdMat(THREE, 0xd8e6b0));
    shoot.position.set(-0.2 + i * 0.2, 0.17, 0);
    shoot.rotation.z = (i - 1) * 0.25;
    phases[1].add(shoot);
  }

  // 2 roots below the cut plane.
  for (let i = 0; i < 6; i += 1) {
    const pts = [
      new THREE.Vector3(0, -0.02, 0),
      new THREE.Vector3((i - 2.5) * 0.16, -0.3, (Math.random() - 0.5) * 0.24),
      new THREE.Vector3((i - 2.5) * 0.22, -0.68, (Math.random() - 0.5) * 0.4),
    ];
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: 0xc9a877, transparent: true, opacity: 0.9 }),
    );
    phases[2].add(line);
  }

  // 3 vegetative: stems + leaves.
  for (let i = 0; i < 4; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.045, 0.85, 7), stemMat);
    stem.position.set(-0.28 + i * 0.19, 0.42, 0);
    phases[3].add(stem);
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.16, 8, 6), leafMat);
    leaf.scale.set(1.6, 0.35, 0.7);
    leaf.position.set(-0.28 + i * 0.19 + 0.16, 0.62, 0.05);
    phases[3].add(leaf);
  }

  // 4 flowering.
  for (let i = 0; i < 5; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.04, 1.05, 7), stemMat);
    stem.position.set(-0.3 + i * 0.15, 0.52, 0);
    phases[4].add(stem);
    const bloom = new THREE.Mesh(new THREE.IcosahedronGeometry(0.12, 0), stdMat(THREE, 0xf4d35e, { emissive: 0x6b5310, emissiveIntensity: 0.2 }));
    bloom.position.set(-0.3 + i * 0.15, 1.12, 0);
    phases[4].add(bloom);
  }

  // 5 grain heads.
  for (let i = 0; i < 5; i += 1) {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.04, 1.2, 7), stdMat(THREE, 0x9aa65a));
    stem.position.set(-0.3 + i * 0.15, 0.6, 0);
    phases[5].add(stem);
    const head = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.3, 3, 8), stdMat(THREE, 0xd8c884));
    head.position.set(-0.3 + i * 0.15, 1.32, 0);
    phases[5].add(head);
  }

  // 6 harvest: bundled stalks + crate.
  for (let i = 0; i < 6; i += 1) {
    const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.024, 1.0, 6), stdMat(THREE, 0xc8b46a));
    stalk.position.set(-0.12 + (i % 3) * 0.12, 0.5, (i - 2.5) * 0.08);
    stalk.rotation.z = (i - 2.5) * 0.07;
    phases[6].add(stalk);
  }
  const basket = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.4, 0.34, 12, 1, true), stdMat(THREE, 0x9a7448, { roughness: 0.9 }));
  basket.position.set(0.95, 0.17, 0.3);
  phases[6].add(basket);

  // Soil moisture points below surface.
  const moistureCount = engineState.growthIrrigated ? 90 : 42;
  const mPos = new Float32Array(moistureCount * 3);
  for (let i = 0; i < moistureCount; i += 1) {
    mPos[i * 3] = (Math.random() - 0.5) * 6.4;
    mPos[i * 3 + 1] = -0.12 - Math.random() * 0.58;
    mPos[i * 3 + 2] = (Math.random() - 0.5) * 6.4;
  }
  const moistureGeo = new THREE.BufferGeometry();
  moistureGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
  const moisture = new THREE.Points(moistureGeo, new THREE.PointsMaterial({ color: 0x6fb6ff, size: 0.08, transparent: true, opacity: 0.55 }));
  group.add(moisture);

  let phaseLabel = labelSprite(THREE, GROWTH_PHASES[0], { size: 0.7 });
  phaseLabel.position.set(0, 2.1, 0);
  group.add(phaseLabel);

  const baseline = data?.growth?.baseline || {};
  const steps = baseline.timeline || [];
  const yieldLabel = labelSprite(THREE, steps.length ? `Timeline ${steps.length} steps · yield SIMULATED` : 'Growth model · SIMULATED', { size: 0.56, color: '#ffe9b8' });
  yieldLabel.position.set(0, -1.1, 3.6);
  group.add(yieldLabel);

  let phase = 0;
  const applyPhase = (p) => {
    phase = p;
    phases.forEach((g, i) => { g.visible = i === p; });
    const old = phaseLabel;
    const fresh = labelSprite(THREE, GROWTH_PHASES[p], { size: 0.7 });
    fresh.position.copy(old.position);
    group.add(fresh);
    group.remove(old);
    if (old.material?.map) old.material.map.dispose();
    old.material?.dispose();
    phaseLabel = fresh;
  };
  applyPhase(0);

  return {
    group,
    cam: { pos: [2.2, 3.8, 9.6], look: [2.2, 0.25, 0], min: 2.4, max: 22 },
    setState(key, value) {
      if (key === 'phase') applyPhase(Math.max(0, Math.min(GROWTH_PHASES.length - 1, value)));
      if (key === 'growthIrrigated') engineState.growthIrrigated = value;
    },
    update(dt, active) {
      if (active) {
        const target = phases[phase];
        target.children.forEach((c, i) => {
          if (c.scale) c.scale.y = 1 + Math.sin(performance.now() * 0.0016 + i) * 0.03;
        });
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
