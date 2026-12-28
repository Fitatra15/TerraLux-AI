import { groundPlane, labelSprite, createSkyDome, disposeGroup, cloudSprite } from './common';
import {
  yieldToBundleCount, marginToFill, formatEur, formatFxCaption, riskTone,
} from '../mappings';
import { createCropField, createGrassTufts } from '../three/crops.js';
import { createSilo, createCombine, createTruck, createPortSkyline } from '../three/structures.js';

/**
 * Beat 9 — Harvest and market intelligence.
 * Combine, truck, silos and crates derive scale from the economics slice:
 * expected yield, indicative price band, margin and risk class. FX caption
 * appears only when the adapter status is REAL. No live quote is invented.
 */
export function buildHarvest(THREE, ctx) {
  const group = new THREE.Group();
  const market = ctx.data?.market || {};
  const economics = market.economics || {};
  const crops = economics.crops_economics || [];
  const top = crops[0] || {};
  const risk = market.risk || {};
  const fx = market.fx || {};

  group.add(createSkyDome(THREE, { top: 0x2a2118, horizon: 0xc98d55 }));
  const ground = groundPlane(THREE, 42, 0x8a7434, { segmentsX: 36, segmentsZ: 36, dry: 0.8 });
  group.add(ground);

  // Ripe wheat stand being harvested; cut stubble strip behind the header.
  const wheat = createCropField(THREE, 'wheat', { width: 15, depth: 8, cols: 42, rows: 18, maturity: 1, dry: 0.2, seed: 400 });
  wheat.group.position.set(-3.5, 0.05, 0.6);
  group.add(wheat.group);
  const stubble = createCropField(THREE, 'wheat', { width: 15, depth: 3.2, cols: 36, rows: 6, maturity: 0.12, dry: 0.92, seed: 401 });
  stubble.group.position.set(-3.5, 0.04, 5.6);
  group.add(stubble.group);
  const tufts = createGrassTufts(THREE, { count: 140, area: { x: 38, z: 26 }, dry: 0.7, seed: 14 });
  group.add(tufts.group);

  // Grain heap beside the delivery yard (indicative yield visual, not a measurement).
  const heap = new THREE.Mesh(
    new THREE.ConeGeometry(1.15, 0.85, 18),
    new THREE.MeshStandardMaterial({ color: 0xc8a24e, roughness: 0.95 }),
  );
  heap.position.set(7.6, 0.42, 4.4);
  heap.castShadow = true;
  group.add(heap);

  // Soft dust puff trailing the combine header.
  const dust = cloudSprite(THREE, 0.14, 1);
  dust.scale.set(2.6, 1.25, 1);
  group.add(dust);

  // Combine traversing the field.
  const combine = createCombine(THREE);
  combine.group.position.set(-8, 0.1, -1.6);
  combine.group.rotation.y = 0.12;
  group.add(combine.group);

  // Silos filled from economics.
  const fill = marginToFill(top.net_margin_eur);
  [-8.6, -6.2, -3.8].forEach((x, i) => {
    const silo = createSilo(THREE, { r: 0.72, h: 3.1, fill: i === 0 ? fill : fill * 0.82 });
    silo.group.position.set(x, 0, -7.2);
    group.add(silo.group);
  });

  // Crates scaled by expected production tonnes.
  const crateCount = yieldToBundleCount(top.expected_yield_t ?? top.yield_t_ha);
  const crateMat = new THREE.MeshStandardMaterial({ color: 0x9a7448, roughness: 0.9 });
  const crateAlt = new THREE.MeshStandardMaterial({ color: 0x7f6238, roughness: 0.9 });
  for (let i = 0; i < Math.min(22, crateCount); i += 1) {
    const crate = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.5, 0.8), i % 2 ? crateMat : crateAlt);
    crate.position.set(0.6 + (i % 4) * 0.92, 0.28 + Math.floor(i / 4) * 0.52, -5.4 + (i % 3) * 0.3);
    crate.rotation.y = (i % 2) * 0.14;
    crate.castShadow = true;
    group.add(crate);
  }

  // Delivery truck on a loop along the yard.
  const truck = createTruck(THREE);
  truck.group.position.set(9, 0, 6.4);
  group.add(truck.group);

  // Distant distribution port (market environment).
  const port = createPortSkyline(THREE);
  group.add(port.group);

  // Sparse economic captions (secondary overlay; never a dashboard panel).
  if (top.crop_name) {
    const price = labelSprite(
      THREE,
      `${top.crop_name} · ${top.price_eur_t ?? '—'} €/t · margin ${formatEur(top.net_margin_eur)}`,
      { size: 0.5, color: '#ffe9c8' },
    );
    price.position.set(-2.2, 4.1, -4.2);
    group.add(price);
  }
  const fxText = formatFxCaption(fx.rate, fx.data_status);
  if (fxText) {
    const fxLabel = labelSprite(THREE, fxText, { size: 0.44, color: '#c8f7d8' });
    fxLabel.position.set(-2.2, 3.4, -4.2);
    group.add(fxLabel);
  }
  const tone = riskTone(risk.risk_level);
  const riskColor = tone === 'red' ? 0xf08a8a : tone === 'amber' ? 0xf2c979 : 0x9fe6a8;
  const riskDot = new THREE.Mesh(
    new THREE.SphereGeometry(0.16, 12, 8),
    new THREE.MeshBasicMaterial({ color: riskColor }),
  );
  riskDot.position.set(11.5, 2.1, 6.8);
  group.add(riskDot);

  let angle = 0;
  return {
    group,
    bg: 0x2a2118,
    fog: 0x2a2118,
    cam: { pos: [13.2, 7.6, 13.6], look: [0.6, 1.0, -1.6] },
    update(dt) {
      angle += dt * 0.24;
      // Combine drives back and forth across the ripe strip.
      combine.group.position.x = -8 + ((angle * 2.6) % 16);
      combine.group.position.z = -1.6 + Math.sin(angle * 0.7) * 0.5;
      combine.group.rotation.y = Math.cos(angle * 0.7) * 0.08;
      combine.update(dt);
      truck.group.position.set(Math.cos(angle) * 10.5, 0, 6.4 + Math.sin(angle) * 3.4);
      truck.group.rotation.y = -angle + Math.PI / 2;
      truck.update(dt);
      wheat.update(performance.now() / 1000, 0.28);
      stubble.update(performance.now() / 1000, 0.12);
      dust.position.set(combine.group.position.x - 1.5, 0.55, combine.group.position.z + 0.85);
      dust.material.opacity = 0.1 + Math.sin(angle * 3.1) * 0.045;
    },
    driftCamera(camera, progress) {
      camera.position.y = 7.6 + progress * 1.2;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
