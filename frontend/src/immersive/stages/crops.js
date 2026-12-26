import { stdMat, labelSprite, disposeGroup } from '../helpers';

/**
 * Stage 4 — Intelligent crop recommendation.
 * Three procedural crop models on soil plots; ranking comes from the existing
 * recommendation engine (ESTIMATED scores). Models are SIMULATED geometry used
 * to compare suitability, not botanical scans.
 */

function stalk(THREE, x, z, height, stemMat, headFactory, spread) {
  const g = new THREE.Group();
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.026, height, 6), stemMat);
  stem.position.y = height / 2;
  stem.rotation.z = (Math.random() - 0.5) * 0.16;
  g.add(stem);
  const head = headFactory();
  head.position.y = height + 0.14;
  head.rotation.z = (Math.random() - 0.5) * 0.3;
  g.add(head);
  g.position.set(x + (Math.random() - 0.5) * spread, 0.18, z + (Math.random() - 0.5) * spread);
  return g;
}

function buildWheat(THREE, count = 16) {
  const g = new THREE.Group();
  const stemMat = stdMat(THREE, 0xb8a24a, { roughness: 0.9 });
  const headMat = stdMat(THREE, 0xe3c862, { emissive: 0x6b5310, emissiveIntensity: 0.18 });
  for (let i = 0; i < count; i += 1) {
    const h = 0.55 + Math.random() * 0.4;
    g.add(stalk(THREE, 0, 0, h, stemMat, () => {
      const head = new THREE.Mesh(new THREE.CapsuleGeometry(0.055, 0.3, 3, 8), headMat);
      return head;
    }, 1.7));
  }
  return g;
}

function buildRapeseed(THREE, count = 12) {
  const g = new THREE.Group();
  const stemMat = stdMat(THREE, 0x4f7d3a, { roughness: 0.9 });
  const flowerMat = stdMat(THREE, 0xf2c938, { emissive: 0x6b5310, emissiveIntensity: 0.25 });
  for (let i = 0; i < count; i += 1) {
    const h = 0.5 + Math.random() * 0.35;
    g.add(stalk(THREE, 0, 0, h, stemMat, () => {
      const cluster = new THREE.Group();
      for (let k = 0; k < 5; k += 1) {
        const petal = new THREE.Mesh(new THREE.IcosahedronGeometry(0.07, 0), flowerMat);
        petal.position.set((Math.random() - 0.5) * 0.18, Math.random() * 0.12, (Math.random() - 0.5) * 0.18);
        cluster.add(petal);
      }
      return cluster;
    }, 1.6));
  }
  return g;
}

function buildBarley(THREE, count = 16) {
  const g = new THREE.Group();
  const stemMat = stdMat(THREE, 0x9aa65a, { roughness: 0.9 });
  const headMat = stdMat(THREE, 0xd8c884, { roughness: 0.85 });
  for (let i = 0; i < count; i += 1) {
    const h = 0.6 + Math.random() * 0.4;
    g.add(stalk(THREE, 0, 0, h, stemMat, () => {
      const head = new THREE.Group();
      const kernel = new THREE.Mesh(new THREE.CapsuleGeometry(0.04, 0.24, 3, 8), headMat);
      head.add(kernel);
      for (let k = 0; k < 3; k += 1) {
        const awn = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.34, 4), headMat);
        awn.position.set((k - 1) * 0.035, 0.26, 0);
        awn.rotation.z = (k - 1) * 0.22;
        head.add(awn);
      }
      return head;
    }, 1.7));
  }
  return g;
}

const BUILDERS = {
  wheat: buildWheat,
  rapeseed: buildRapeseed,
  barley: buildBarley,
};

function classify(name = '') {
  const n = name.toLowerCase();
  if (n.includes('rape') || n.includes('canola')) return 'rapeseed';
  if (n.includes('barley')) return 'barley';
  if (n.includes('wheat') || n.includes('grain')) return 'wheat';
  return ['wheat', 'rapeseed', 'barley'][Math.floor(Math.random() * 3)];
}

export function buildCrops(THREE, { data }) {
  const group = new THREE.Group();
  group.position.x = 2.8; // keep subjects clear of the auth panel on desktop
  const recs = data?.recommendation?.top || [];
  const slots = [-4.2, 0, 4.2];
  const names = ['Winter wheat', 'Winter rapeseed', 'Winter barley'];

  slots.forEach((x, i) => {
    const soil = new THREE.Mesh(new THREE.BoxGeometry(3.1, 0.18, 2.8), stdMat(THREE, 0x5a4630, { roughness: 1 }));
    soil.position.set(x, 0.09, 0);
    group.add(soil);

    const rec = recs[i];
    const kind = rec ? classify(rec.name) : ['wheat', 'rapeseed', 'barley'][i];
    const crop = BUILDERS[kind](THREE);
    crop.position.set(x, 0.18, 0);
    if (i === 0 && rec) crop.scale.setScalar(1.12);
    group.add(crop);

    const score = rec ? Math.round(rec.score ?? 0) : null;
    const label = labelSprite(THREE, `${rec?.name || names[i]}${score !== null ? ` · ${score}` : ''}`, { size: 0.62 });
    label.position.set(x, 1.75, 0);
    group.add(label);

    if (i === 0 && rec) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(1.5, 1.66, 40),
        new THREE.MeshBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: 0.5, side: THREE.DoubleSide }),
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(x, 0.2, 0);
      group.add(ring);
    }
  });

  const provenance = labelSprite(THREE, 'Suitability scoring · ESTIMATED engine output', { size: 0.6, color: '#ffe9b8' });
  provenance.position.set(0, 2.9, -2.2);
  group.add(provenance);

  return {
    group,
    cam: { pos: [2.8, 4.6, 11.8], look: [2.8, 0.8, 0], min: 3.5, max: 30 },
    update() {},
    dispose() { disposeGroup(THREE, group); },
  };
}
