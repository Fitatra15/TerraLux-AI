import { stdMat, labelSprite, disposeGroup } from './common';
import { classifyCrop, scoreToEmphasis } from '../mappings';

/** Procedural botanical models for the three supported Luxembourg crops. */
function stalk(THREE, height, stemMat, headFactory, spread) {
  const g = new THREE.Group();
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.026, height, 6), stemMat);
  stem.position.y = height / 2;
  stem.rotation.z = (Math.random() - 0.5) * 0.16;
  g.add(stem);
  const head = headFactory();
  head.position.y = height + 0.14;
  head.rotation.z = (Math.random() - 0.5) * 0.3;
  g.add(head);
  g.position.x += (Math.random() - 0.5) * spread;
  g.position.z += (Math.random() - 0.5) * spread;
  return g;
}

function buildWheat(THREE, count = 16) {
  const g = new THREE.Group();
  const stemMat = stdMat(THREE, 0xb8a24a, { roughness: 0.9 });
  const headMat = stdMat(THREE, 0xe3c862, { emissive: 0x6b5310, emissiveIntensity: 0.18 });
  for (let i = 0; i < count; i += 1) {
    g.add(stalk(THREE, 0.55 + Math.random() * 0.4, stemMat, () =>
      new THREE.Mesh(new THREE.CapsuleGeometry(0.055, 0.3, 3, 8), headMat), 1.7));
  }
  return g;
}

function buildRapeseed(THREE, count = 12) {
  const g = new THREE.Group();
  const stemMat = stdMat(THREE, 0x4f7d3a, { roughness: 0.9 });
  const flowerMat = stdMat(THREE, 0xf2c938, { emissive: 0x6b5310, emissiveIntensity: 0.25 });
  for (let i = 0; i < count; i += 1) {
    g.add(stalk(THREE, 0.5 + Math.random() * 0.35, stemMat, () => {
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
    g.add(stalk(THREE, 0.6 + Math.random() * 0.4, stemMat, () => {
      const head = new THREE.Group();
      head.add(new THREE.Mesh(new THREE.CapsuleGeometry(0.04, 0.24, 3, 8), headMat));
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

const BUILDERS = { wheat: buildWheat, barley: buildBarley, rapeseed: buildRapeseed };

/**
 * Beat 6 — AI crop recommendations. Models follow the backend ranking; the top
 * engine recommendation drives the highlighted crop (never hardcoded).
 */
export function buildRecommendation(THREE, ctx) {
  const group = new THREE.Group();
  const recs = ctx.data?.recommendation?.top || [];
  const slots = [-4.4, 0, 4.4];
  const fallbackKinds = ['barley', 'rapeseed', 'wheat'];

  slots.forEach((x, i) => {
    const soil = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.18, 2.9), stdMat(THREE, 0x5a4630, { roughness: 1 }));
    soil.position.set(x, 0.09, 0);
    group.add(soil);

    const rec = recs[i];
    const kind = rec ? classifyCrop(rec.name) : fallbackKinds[i];
    const builder = BUILDERS[kind] || buildWheat;
    const crop = builder(THREE);
    const emphasis = rec ? scoreToEmphasis(rec.score) : 0.7;
    crop.scale.setScalar(i === 0 ? emphasis : 0.85);
    crop.position.set(x, 0.18, 0);
    group.add(crop);

    if (i === 0 && rec) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(1.55, 1.72, 40),
        new THREE.MeshBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: 0.5, side: THREE.DoubleSide }),
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(x, 0.2, 0);
      group.add(ring);
    }

    const score = rec ? Math.round(rec.score ?? 0) : null;
    const caption = labelSprite(THREE, `${rec?.name || 'Candidate crop'}${score !== null ? ` · ${score}` : ''}`, { size: 0.52 });
    caption.position.set(x, 1.95, 0);
    group.add(caption);
  });

  return {
    group,
    bg: 0x0f2016,
    fog: 0x0f2016,
    cam: { pos: [0, 4.6, 12.2], look: [0, 0.8, 0] },
    update() {},
    dispose() { disposeGroup(THREE, group); },
  };
}
