import { stdMat, labelSprite, groundPlane, disposeGroup } from '../helpers';

/**
 * Stage 7 — Agricultural market intelligence.
 * Storage silos, stacked produce crates, a conveyor and a looping delivery
 * truck. Economics are ESTIMATED reference bands; the FX quote is REAL only
 * when the upstream adapter returns one, otherwise it shows UNAVAILABLE.
 */
export function buildMarket(THREE, { data }) {
  const group = new THREE.Group();
  group.position.x = 1.8; // keep subjects clear of the auth panel on desktop

  const ground = groundPlane(THREE, 36, 0x2c3527);
  group.add(ground);

  // Silos.
  const siloColors = [0xd8cfb8, 0xc9c0a8, 0xd2c8b0];
  siloColors.forEach((color, i) => {
    const silo = new THREE.Mesh(new THREE.CylinderGeometry(1.05, 1.05, 4.4, 20), stdMat(THREE, color, { metalness: 0.15, roughness: 0.6 }));
    silo.position.set(-8 + i * 2.6, 2.2, -6);
    group.add(silo);
    const cap = new THREE.Mesh(new THREE.ConeGeometry(1.05, 0.8, 20), stdMat(THREE, 0x8a7a5c));
    cap.position.set(-8 + i * 2.6, 4.8, -6);
    group.add(cap);
  });

  // Crate stacks.
  const crateMat = stdMat(THREE, 0x9a7448, { roughness: 0.9 });
  const crateAlt = stdMat(THREE, 0x7f6238, { roughness: 0.9 });
  for (let i = 0; i < 9; i += 1) {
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

  // Delivery truck looping on an oval road.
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

  // Provenance / economics sprites.
  const econ = data?.market?.economics || {};
  const crops = econ.crops_economics || [];
  const top = crops[0] || {};
  const marginLabel = labelSprite(THREE, top.net_margin_eur ? `Net margin ${Math.round(top.net_margin_eur)} EUR · ESTIMATED` : 'Margin · ESTIMATED band', { size: 0.66 });
  marginLabel.position.set(0, 3.2, -2.6);
  group.add(marginLabel);

  const fx = data?.market?.fx || {};
  const fxLabel = labelSprite(THREE, fx.data_status === 'REAL' ? `FX EUR→MGA REAL ${Number(fx.rate).toFixed(2)}` : `FX · ${fx.data_status || 'UNAVAILABLE'}`, {
    size: 0.6,
    color: fx.data_status === 'REAL' ? '#c8f7d8' : '#fcd9a8',
  });
  fxLabel.position.set(0, 2.5, -2.6);
  group.add(fxLabel);

  const risk = data?.market?.risk || {};
  const riskLabel = labelSprite(THREE, `Market risk · ${risk.risk_level || 'n/a'} (reference table)`, { size: 0.58, color: '#ffe9b8' });
  riskLabel.position.set(8.2, 2.0, 8.2);
  group.add(riskLabel);

  let angle = 0;
  return {
    group,
    cam: { pos: [12.3, 7.5, 13.5], look: [1.8, 0.8, 0], min: 4, max: 38 },
    update(dt, active) {
      if (active) {
        angle += dt * 0.22;
        truck.position.set(Math.cos(angle) * 9, 0, 4.5 + Math.sin(angle) * 6.5);
        truck.rotation.y = -angle + Math.PI / 2;
        movers.forEach((crate, i) => {
          crate.position.x = -1 + ((i * 2.1 + angle * 2.4) % 8.4);
        });
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
