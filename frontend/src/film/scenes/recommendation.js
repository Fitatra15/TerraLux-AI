import { stdMat, labelSprite, createSkyDome, groundPlane, disposeGroup } from './common';
import { classifyCrop, scoreToEmphasis } from '../mappings';
import { createCropField, createGrassTufts } from '../three/crops.js';
import { createTree } from '../three/structures.js';
import { makeWoodCanvas } from '../three/textures.js';

/**
 * Beat 6 — AI crop recommendations.
 * The backend ranking drives which botanical model appears in each slot; the
 * top recommendation carries the emphasis ring and maturity scale. No crop
 * identity is hardcoded on the frontend.
 */
export function buildRecommendation(THREE, ctx) {
  const group = new THREE.Group();
  const recs = ctx.data?.recommendation?.top || [];
  group.add(createSkyDome(THREE, { top: 0x14281c, horizon: 0x55785a }));
  group.add(groundPlane(THREE, 44, 0x39552c, { segmentsX: 32, segmentsZ: 32, terrain: ctx.shared.terrain }));

  const slots = [-5.6, 0, 5.6];
  const fallbackKinds = ['barley', 'rapeseed', 'wheat'];

  slots.forEach((x, i) => {
    const bed = new THREE.Mesh(
      new THREE.BoxGeometry(4.6, 0.22, 3.8),
      stdMat(THREE, 0xffffff, { roughness: 1, map: makeWoodCanvas(THREE, [96, 74, 44]) }),
    );
    bed.position.set(x, 0.11, 0);
    bed.receiveShadow = true;
    group.add(bed);

    const rec = recs[i];
    const kind = rec ? classifyCrop(rec.name) : fallbackKinds[i];
    const maturity = rec ? 0.45 + (Number(rec.score) / 100) * 0.55 : 0.6;
    const crop = createCropField(THREE, kind === 'other' ? 'wheat' : kind, {
      width: 4.0, depth: 3.2, cols: 16, rows: 9, maturity, seed: 100 + i,
    });
    crop.group.position.set(x, 0.24, 0);
    group.add(crop.group);

    const emphasis = rec ? scoreToEmphasis(rec.score) : 0.7;
    crop.group.scale.setScalar(0.9 + emphasis * 0.12);

    if (i === 0 && rec) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(2.3, 2.48, 48),
        new THREE.MeshBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false }),
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(x, 0.26, 0);
      group.add(ring);
      group.userData.ring = ring;
    }

    const score = rec ? Math.round(rec.score ?? 0) : null;
    const caption = labelSprite(
      THREE,
      `${rec?.name || 'Candidate crop'}${score !== null ? ` · suitability ${score}` : ''}`,
      { size: 0.5, color: i === 0 ? '#d8ffe8' : '#cfe0d2' },
    );
    caption.position.set(x, 2.9, 0);
    group.add(caption);
  });

  const tufts = createGrassTufts(THREE, { count: 140, area: { x: 38, z: 20 }, seed: 21 });
  group.add(tufts.group);
  for (let i = 0; i < 6; i += 1) {
    const tree = createTree(THREE, 0.9 + (i % 2) * 0.25, i + 60);
    tree.group.position.set(-16 + i * 6.4, 0, -9.5);
    group.add(tree.group);
  }

  let t = 0;
  return {
    group,
    bg: 0x14281c,
    fog: 0x14281c,
    cam: { pos: [0, 4.6, 13.4], look: [0, 0.9, 0] },
    update(dt) {
      t += dt;
      if (group.userData.ring) group.userData.ring.material.opacity = 0.4 + Math.sin(t * 2.4) * 0.18;
      tufts.update(t, 0.16);
    },
    driftCamera(camera, progress) {
      camera.position.x = Math.sin(progress * Math.PI) * 2.2;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
