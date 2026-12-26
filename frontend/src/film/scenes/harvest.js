import { stdMat, groundPlane, labelSprite, disposeGroup } from './common';
import { yieldToBundleCount, marginToFill, formatEur, formatFxCaption, riskTone } from '../mappings';

/**
 * Beat 9 — Harvest and market intelligence.
 * Storage, crates, transport and captions derive from the economics slice:
 * ESTIMATED reference prices/margins; FX caption appears only when the adapter
 * returns REAL; risk class tints a small indicator. No live price is invented.
 */
export function buildHarvest(THREE, ctx) {
  const group = new THREE.Group();
  const market = ctx.data?.market || {};
  const economics = market.economics || {};
  const crops = economics.crops_economics || [];
  const top = crops[0] || {};
  const risk = market.risk || {};
  const fx = market.fx || {};

  group.add(groundPlane(THREE, 36, 0x2c3527));

  // Silos with fill driven by net margin.
  const fill = marginToFill(top.net_margin_eur);
  [0, 1, 2].forEach((i) => {
    const silo = new THREE.Mesh(
      new THREE.CylinderGeometry(1.05, 1.05, 4.4, 20),
      stdMat(THREE, 0xd8cfb8, { metalness: 0.15, roughness: 0.6, transparent: true, opacity: 0.28 }),
    );
    silo.position.set(-8 + i * 2.6, 2.2, -6);
    group.add(silo);
    const grain = new THREE.Mesh(
      new THREE.CylinderGeometry(1.0, 1.0, Math.max(0.2, 4.0 * fill), 20),
      stdMat(THREE, 0xc8a85a, { roughness: 0.85 }),
    );
    grain.position.set(-8 + i * 2.6, Math.max(0.1, 2.0 * fill), -6);
    group.add(grain);
    const cap = new THREE.Mesh(new THREE.ConeGeometry(1.05, 0.8, 20), stdMat(THREE, 0x8a7a5c));
    cap.position.set(-8 + i * 2.6, 4.8, -6);
    group.add(cap);
  });

  // Crate stacks scaled by expected production tonnes.
  const crateMat = stdMat(THREE, 0x9a7448, { roughness: 0.9 });
  const crateAlt = stdMat(THREE, 0x7f6238, { roughness: 0.9 });
  const crateCount = yieldToBundleCount(top.expected_yield_t ?? top.yield_t_ha);
  for (let i = 0; i < Math.min(18, crateCount); i += 1) {
    const crate = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.55, 0.85), i % 2 ? crateMat : crateAlt);
    crate.position.set(-2 + (i % 3) * 1.0, 0.28 + Math.floor(i / 3) * 0.58, -4.6 + (i % 3) * 0.25);
    crate.rotation.y = (i % 2) * 0.12;
    group.add(crate);
  }

  // Conveyor with moving crates.
  const belt = new THREE.Mesh(new THREE.BoxGeometry(8.4, 0.16, 1.1), stdMat(THREE, 0x3a3f42, { metalness: 0.3, roughness: 0.6 }));
  belt.position.set(2.5, 0.62, 2.4);
  group.add(belt);
  const movers = [];
  for (let i = 0; i < 4; i += 1) {
    const crate = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.42, 0.6), crateAlt);
    crate.position.set(-1 + i * 2.1, 0.95, 2.4);
    group.add(crate);
    movers.push(crate);
  }

  // Delivery truck on a loop.
  const truck = new THREE.Group();
  const trailer = new THREE.Mesh(new THREE.BoxGeometry(2.6, 1.25, 1.3), stdMat(THREE, 0xdfe6ea, { metalness: 0.1, roughness: 0.55 }));
  trailer.position.set(-0.3, 0.95, 0);
  truck.add(trailer);
  const cab = new THREE.Mesh(new THREE.BoxGeometry(1.05, 1.05, 1.25), stdMat(THREE, 0x4f9e6a, { metalness: 0.15, roughness: 0.5 }));
  cab.position.set(1.55, 0.88, 0);
  truck.add(cab);
  const wheelMat = stdMat(THREE, 0x1c1f22, { roughness: 0.8 });
  [[-1.1, 0.35], [0.5, 0.35], [1.6, 0.35], [-1.1, -0.35], [0.5, -0.35], [1.6, -0.35]].forEach(([x, z]) => {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.18, 14), wheelMat);
    wheel.rotation.x = Math.PI / 2;
    wheel.position.set(x, 0.32, z);
    truck.add(wheel);
  });
  truck.position.set(8, 0, 8);
  group.add(truck);

  // Sparse economic captions (secondary; never a dashboard panel).
  if (top.crop_name) {
    const price = labelSprite(THREE, `${top.crop_name} · ${top.price_eur_t ?? '—'} €/t · margin ${formatEur(top.net_margin_eur)}`, { size: 0.52 });
    price.position.set(0, 3.4, -2.6);
    group.add(price);
  }
  const fxText = formatFxCaption(fx.rate, fx.data_status);
  if (fxText) {
    const fxLabel = labelSprite(THREE, fxText, { size: 0.46, color: '#c8f7d8' });
    fxLabel.position.set(0, 2.7, -2.6);
    group.add(fxLabel);
  }
  const tone = riskTone(risk.risk_level);
  const riskColor = tone === 'red' ? 0xf08a8a : tone === 'amber' ? 0xf2c979 : 0x9fe6a8;
  const riskDot = new THREE.Mesh(new THREE.SphereGeometry(0.14, 12, 8), new THREE.MeshBasicMaterial({ color: riskColor }));
  riskDot.position.set(8.2, 2.0, 8.2);
  group.add(riskDot);

  let angle = 0;
  return {
    group,
    bg: 0x18200f,
    fog: 0x18200f,
    cam: { pos: [12.3, 7.5, 13.5], look: [1.8, 0.8, 0] },
    update(dt) {
      angle += dt * 0.22;
      truck.position.set(Math.cos(angle) * 9, 0, 4.5 + Math.sin(angle) * 6.5);
      truck.rotation.y = -angle + Math.PI / 2;
      movers.forEach((crate, i) => {
        crate.position.x = -1 + ((i * 2.1 + angle * 2.4) % 8.4);
      });
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
