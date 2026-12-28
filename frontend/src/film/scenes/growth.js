import { labelSprite, disposeGroup, createSkyDome } from './common';
import {
  GROWTH_PHASES, rootDepthToSceneLength, canopyToScale, phaseIndexFromStage, classifyCrop,
} from '../mappings';
import { createHeroPlant, createCropField } from '../three/crops.js';
import { makeSoilBandCanvas } from '../three/textures.js';

/**
 * Beat 8 — Crop growth lifecycle.
 * The 12-month digital-twin timeline (SIMULATED) drives the hero plant:
 * phenology stage, canopy proxy and root depth. A realistic cutaway soil block
 * shows root expansion; the background field provides scale. No growth slider
 * exists; the lifecycle advances automatically with the timeline.
 */
export function buildGrowth(THREE, ctx) {
  const group = new THREE.Group();
  const growth = ctx.data?.growth || {};
  const baseline = growth.baseline || {};
  const timeline = baseline.timeline || [];
  const recs = ctx.data?.recommendation?.top || [];
  const kind = classifyCrop(recs[0]?.name) === 'other' ? 'barley' : classifyCrop(recs[0]?.name);

  group.add(createSkyDome(THREE, { top: 0x122416, horizon: 0x55704c }));

  // Cutaway soil block: three textured bands under a grassy sod.
  const bandHeights = [0.5, 0.62, 0.72];
  let cursor = 0;
  bandHeights.forEach((h, i) => {
    const texture = makeSoilBandCanvas(THREE, {
      base: [[104, 78, 46], [90, 64, 38], [78, 58, 42]][i],
      speckle: [60, 42, 24][i] ? [60, 42, 24] : [60, 42, 24],
      wet: 0.4,
    });
    const band = new THREE.Mesh(
      new THREE.BoxGeometry(6.4, h, 4.2),
      new THREE.MeshStandardMaterial({ map: texture, roughness: 1 }),
    );
    band.position.set(0, cursor - h / 2, 0);
    band.receiveShadow = true;
    group.add(band);
    cursor -= h;
  });
  const sod = new THREE.Mesh(
    new THREE.BoxGeometry(6.5, 0.14, 4.3),
    new THREE.MeshStandardMaterial({ color: 0x4f8a3c, roughness: 1 }),
  );
  sod.position.y = 0.07;
  group.add(sod);

  // Hero plant.
  const plant = createHeroPlant(THREE, kind);
  plant.group.position.set(0.4, 0.14, 0.5);
  plant.group.scale.setScalar(1.28);
  group.add(plant.group);

  // Background young field for depth.
  const backdrop = createCropField(THREE, kind === 'rapeseed' ? 'rapeseed' : 'wheat', {
    width: 16, depth: 7, cols: 30, rows: 10, maturity: 0.5, seed: 300,
  });
  backdrop.group.position.set(0, -0.1, -7.4);
  group.add(backdrop.group);

  // Moisture beads along the profile.
  const beadGeo = new THREE.SphereGeometry(0.032, 6, 5);
  const beadMat = new THREE.MeshStandardMaterial({ color: 0x6fb6ff, emissive: 0x2c5f9e, emissiveIntensity: 0.3, roughness: 0.3, transparent: true, opacity: 0.8 });
  for (let i = 0; i < 34; i += 1) {
    const bead = new THREE.Mesh(beadGeo, beadMat);
    bead.position.set((Math.random() - 0.5) * 5.8, -0.2 - Math.random() * 1.6, 1.95);
    group.add(bead);
  }

  const metrics = baseline.metrics || {};
  const yieldCaption = labelSprite(
    THREE,
    metrics.simulated_yield_t_ha
      ? `Simulated yield ${metrics.simulated_yield_t_ha} t/ha · ${metrics.risk_level || 'Low'} risk · SIMULATED timeline`
      : 'Growth model · SIMULATED 12-month timeline',
    { size: 0.44, color: '#ffe9b8' },
  );
  yieldCaption.position.set(0, -1.95, 2.6);
  group.add(yieldCaption);

  let activePhase = -1;
  // Smoothed visual targets so canopy and roots grow progressively between
  // backend timeline steps instead of jumping on each month transition.
  const smooth = { canopy: 0.3, root: 0.4 };
  return {
    group,
    bg: 0x122416,
    fog: 0x122416,
    cam: { pos: [0, 3.4, 8.8], look: [0, 0.2, 0] },
    update(dt, ctx2 = {}) {
      const progress = ctx2.progress ?? 0;
      const step = timeline[Math.min(timeline.length - 1, Math.floor(progress * timeline.length))] || {};
      const visualPhase = Math.min(GROWTH_PHASES.length - 1, Math.floor(progress * GROWTH_PHASES.length));
      const backendPhase = phaseIndexFromStage(step.stage);
      const phase = Math.max(visualPhase, backendPhase);
      if (phase !== activePhase) activePhase = phase;

      const canopyTarget = canopyToScale(step.canopy_proxy ?? (visualPhase >= 3 ? 0.6 : 0.2));
      const rootTarget = 0.35 + rootDepthToSceneLength(step.root_depth_cm ?? 10);
      const blend = Math.min(1, dt * 3.2);
      smooth.canopy += (canopyTarget - smooth.canopy) * blend;
      smooth.root += (rootTarget - smooth.root) * blend;
      const stress = step.water_stress ? 1 : 0;
      plant.setLife({ phase, canopy: smooth.canopy, rootLen: smooth.root, stress });
      backdrop.update(performance.now() / 1000, 0.15);
    },
    driftCamera(camera, progress) {
      camera.position.z = 8.8 - progress * 1.9;
      camera.position.y = 3.4 - progress * 0.5;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
