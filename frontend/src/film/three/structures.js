/**
 * Agricultural and landscape structures for the cinematic farm / harvest
 * beats: barn, silos, centre-pivot irrigation, combine harvester, truck,
 * trees, fence line and a distant market-port skyline.
 *
 * Models are assembled from detailed primitives with PBR materials; no
 * external proprietary asset pack. Every model exposes a small `update(t, dt)`
 * hook where it animates (wheels, pivot, water).
 */

import { makeWoodCanvas, makeGrainCanvas } from './textures.js';

function mat(THREE, color, opts = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: opts.roughness ?? 0.8,
    metalness: opts.metalness ?? 0.05,
    emissive: opts.emissive ?? 0x000000,
    emissiveIntensity: opts.emissiveIntensity ?? 1,
    transparent: opts.transparent ?? false,
    opacity: opts.opacity ?? 1,
    side: opts.side ?? THREE.FrontSide,
  });
}

/** Traditional Luxembourgish barn: cream walls, red gable roof, doors. */
export function createBarn(THREE) {
  const g = new THREE.Group();
  const wood = makeWoodCanvas(THREE, [176, 158, 128]);
  const wall = new THREE.MeshStandardMaterial({ map: wood, roughness: 0.9 });
  const walls = new THREE.Mesh(new THREE.BoxGeometry(3.6, 1.7, 2.4), wall);
  walls.position.y = 0.85;
  g.add(walls);

  // Gabled roof: two sloped slabs + ridge.
  const roofMat = mat(THREE, 0x9c3f30, { roughness: 0.75 });
  const roofL = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.09, 2.7), roofMat);
  roofL.position.set(-0.92, 1.95, 0);
  roofL.rotation.z = 0.55;
  const roofR = roofL.clone();
  roofR.position.x = 0.92;
  roofR.rotation.z = -0.55;
  g.add(roofL, roofR);
  const ridge = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.12, 2.72), mat(THREE, 0x7c2f24, { roughness: 0.8 }));
  ridge.position.y = 2.18;
  g.add(ridge);

  const door = new THREE.Mesh(new THREE.BoxGeometry(1.1, 1.05, 0.06), mat(THREE, 0x5a3a22, { roughness: 0.95 }));
  door.position.set(0, 0.53, 1.22);
  g.add(door);
  for (let i = -1; i <= 1; i += 1) {
    const window = new THREE.Mesh(
      new THREE.BoxGeometry(0.34, 0.28, 0.05),
      mat(THREE, 0xfff2c8, { emissive: 0xffe6a0, emissiveIntensity: 0.55 }),
    );
    window.position.set(i * 1.05, 1.25, 1.22);
    g.add(window);
  }
  walls.castShadow = true;
  return { group: g };
}

/** Grain silo with a real fill level driven by an economics ratio. */
export function createSilo(THREE, { r = 0.72, h = 3.1, fill = 0.6 } = {}) {
  const g = new THREE.Group();
  const shell = new THREE.Mesh(
    new THREE.CylinderGeometry(r, r, h, 24, 1, true),
    mat(THREE, 0xcfd6d8, { metalness: 0.35, roughness: 0.45, transparent: true, opacity: 0.32, side: THREE.DoubleSide }),
  );
  shell.position.y = h / 2;
  g.add(shell);
  const grainTex = makeGrainCanvas(THREE);
  const grain = new THREE.Mesh(
    new THREE.CylinderGeometry(r * 0.92, r * 0.92, h * fill, 22),
    new THREE.MeshStandardMaterial({ map: grainTex, roughness: 0.95 }),
  );
  grain.position.y = (h * fill) / 2 + 0.04;
  g.add(grain);
  const cap = new THREE.Mesh(new THREE.ConeGeometry(r * 1.02, 0.62, 24), mat(THREE, 0x8a9aa0, { metalness: 0.3, roughness: 0.5 }));
  cap.position.y = h + 0.31;
  g.add(cap);
  const ladder = new THREE.Mesh(new THREE.BoxGeometry(0.06, h * 0.9, 0.06), mat(THREE, 0x6b7478, { metalness: 0.4, roughness: 0.5 }));
  ladder.position.set(r * 0.98, h * 0.45, 0);
  g.add(ladder);
  return { group: g, setFill(f) { grain.scale.y = Math.max(0.02, f); grain.position.y = (h * Math.max(0.02, f)) / 2 + 0.04; } };
}

/** Centre-pivot irrigation rig with sprinkler droplets. */
export function createPivot(THREE, len = 6.4) {
  const g = new THREE.Group();
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.14, 2.5, 10), mat(THREE, 0xb9c2c6, { metalness: 0.45, roughness: 0.45 }));
  tower.position.y = 1.25;
  g.add(tower);
  const arm = new THREE.Mesh(new THREE.BoxGeometry(len, 0.09, 0.14), mat(THREE, 0x9fc3d8, { metalness: 0.3, roughness: 0.5 }));
  arm.position.set(len / 2, 2.35, 0);
  g.add(arm);
  for (let i = 1; i <= 4; i += 1) {
    const support = new THREE.Mesh(new THREE.BoxGeometry(0.06, 2.1, 0.06), mat(THREE, 0x8aa0aa, { metalness: 0.4, roughness: 0.55 }));
    support.position.set((len * i) / 4.5, 1.1, 0);
    g.add(support);
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.08, 12), mat(THREE, 0x2a2d30, { roughness: 0.8 }));
    wheel.rotation.x = Math.PI / 2;
    wheel.position.set((len * i) / 4.5, 0.16, 0);
    g.add(wheel);
  }
  const dropCount = 140;
  const pos = new Float32Array(dropCount * 3);
  for (let i = 0; i < dropCount; i += 1) {
    pos[i * 3] = 0.4 + Math.random() * len;
    pos[i * 3 + 1] = 0.2 + Math.random() * 2.1;
    pos[i * 3 + 2] = (Math.random() - 0.5) * 1.1;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const drops = new THREE.Points(geo, new THREE.PointsMaterial({ color: 0x9fd0ff, size: 0.06, transparent: true, opacity: 0.65 }));
  g.add(drops);
  return {
    group: g,
    update(dt, active) {
      if (active) g.rotation.y += dt * 0.3;
      const attr = geo.attributes.position;
      for (let i = 0; i < dropCount; i += 1) {
        let y = attr.getY(i) - dt * 2.4;
        if (y < 0.08) y = 2.2;
        attr.setY(i, y);
      }
      attr.needsUpdate = true;
    },
  };
}

/** Combine harvester with header, reel, body and cab. */
export function createCombine(THREE) {
  const g = new THREE.Group();
  const yellow = mat(THREE, 0xe0a818, { roughness: 0.55, metalness: 0.12 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.85, 1.15), yellow);
  body.position.set(0, 0.85, 0);
  g.add(body);
  const tank = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.5, 1.0), yellow);
  tank.position.set(-0.25, 1.5, 0);
  g.add(tank);
  const cab = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.72, 1.0), mat(THREE, 0x9fc8d8, { roughness: 0.25, metalness: 0.1, transparent: true, opacity: 0.85 }));
  cab.position.set(0.78, 1.32, 0);
  g.add(cab);
  const header = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.26, 2.7), mat(THREE, 0x7a5a20, { roughness: 0.8 }));
  header.position.set(1.35, 0.5, 0);
  g.add(header);
  const reel = new THREE.Group();
  for (let k = 0; k < 4; k += 1) {
    const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 2.6, 6), mat(THREE, 0xb08428, { roughness: 0.7 }));
    bar.rotation.x = Math.PI / 2;
    bar.rotation.z = (k * Math.PI) / 4;
    reel.add(bar);
  }
  reel.position.set(1.55, 0.62, 0);
  g.add(reel);
  const auger = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 2.5, 10), mat(THREE, 0x8a6a28, { roughness: 0.7 }));
  auger.rotation.x = Math.PI / 2;
  auger.position.set(1.28, 0.66, 0);
  g.add(auger);
  const wheels = [];
  [[-0.55, 0.42], [0.55, 0.42], [-0.55, -0.42], [0.55, -0.42]].forEach(([x, z]) => {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.24, 16), mat(THREE, 0x1d2023, { roughness: 0.85 }));
    wheel.rotation.x = Math.PI / 2;
    wheel.position.set(x, 0.34, z);
    g.add(wheel);
    wheels.push(wheel);
  });
  const exhaust = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.05, 0.5, 8), mat(THREE, 0x44484c, { metalness: 0.5, roughness: 0.5 }));
  exhaust.position.set(0.35, 1.95, -0.35);
  g.add(exhaust);
  return { group: g, update(dt) { reel.rotation.z += dt * 3.2; wheels.forEach((w) => { w.rotation.z -= dt * 2.2; }); } };
}

/** Grain / produce delivery truck. */
export function createTruck(THREE, cabColor = 0x4f9e6a) {
  const g = new THREE.Group();
  const trailer = new THREE.Mesh(new THREE.BoxGeometry(2.5, 1.15, 1.3), mat(THREE, 0xdfe6ea, { metalness: 0.1, roughness: 0.55 }));
  trailer.position.set(-0.35, 1.0, 0);
  g.add(trailer);
  const load = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.4, 1.1), mat(THREE, 0xc8a85a, { roughness: 0.9 }));
  load.position.set(-0.35, 1.78, 0);
  g.add(load);
  const cab = new THREE.Mesh(new THREE.BoxGeometry(1.0, 1.0, 1.25), mat(THREE, cabColor, { metalness: 0.15, roughness: 0.5 }));
  cab.position.set(1.45, 0.92, 0);
  g.add(cab);
  const windshield = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.5, 1.1), mat(THREE, 0x9fc8d8, { roughness: 0.2, transparent: true, opacity: 0.8 }));
  windshield.position.set(1.98, 1.1, 0);
  g.add(windshield);
  const wheels = [];
  [[-1.2, 0.38], [-0.4, 0.38], [1.45, 0.38], [-1.2, -0.38], [-0.4, -0.38], [1.45, -0.38]].forEach(([x, z]) => {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.18, 14), mat(THREE, 0x1c1f22, { roughness: 0.8 }));
    wheel.rotation.x = Math.PI / 2;
    wheel.position.set(x, 0.3, z);
    g.add(wheel);
    wheels.push(wheel);
  });
  return { group: g, update(dt) { wheels.forEach((w) => { w.rotation.z -= dt * 3; }); } };
}

/** Deciduous tree with clustered foliage. */
export function createTree(THREE, scale = 1, seed = 1) {
  const g = new THREE.Group();
  const trunk = new THREE.Mesh(
    new THREE.CylinderGeometry(0.07 * scale, 0.12 * scale, 0.9 * scale, 8),
    mat(THREE, 0x5a4028, { roughness: 1 }),
  );
  trunk.position.y = 0.45 * scale;
  g.add(trunk);
  const greens = [0x2f6b34, 0x3a7d3a, 0x4c8a3f];
  for (let i = 0; i < 4; i += 1) {
    const foliage = new THREE.Mesh(
      new THREE.IcosahedronGeometry((0.5 - i * 0.06) * scale, 1),
      mat(THREE, greens[(seed + i) % greens.length], { roughness: 0.95 }),
    );
    foliage.position.set(
      (Math.sin(seed * 3.1 + i) * 0.28) * scale,
      (1.0 + i * 0.22) * scale,
      (Math.cos(seed * 2.3 + i) * 0.24) * scale,
    );
    foliage.scale.y = 0.82;
    g.add(foliage);
  }
  return { group: g };
}

/** Low fence line along the farmyard edge. */
export function createFence(THREE, length = 12) {
  const g = new THREE.Group();
  const postMat = mat(THREE, 0x6b4a2c, { roughness: 0.95 });
  const railMat = mat(THREE, 0x7a5636, { roughness: 0.95 });
  const posts = Math.floor(length / 0.9);
  for (let i = 0; i <= posts; i += 1) {
    const post = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.55, 0.08), postMat);
    post.position.set(-length / 2 + i * 0.9, 0.27, 0);
    g.add(post);
  }
  [0.24, 0.45].forEach((y) => {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(length, 0.06, 0.05), railMat);
    rail.position.y = y;
    g.add(rail);
  });
  return { group: g };
}

/** Distant port / distribution skyline for the market beat. */
export function createPortSkyline(THREE) {
  const g = new THREE.Group();
  const craneMat = mat(THREE, 0xb04432, { roughness: 0.6, metalness: 0.2 });
  for (let i = 0; i < 3; i += 1) {
    const crane = new THREE.Group();
    const mast = new THREE.Mesh(new THREE.BoxGeometry(0.14, 3.4, 0.14), craneMat);
    mast.position.y = 1.7;
    crane.add(mast);
    const boom = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.08, 0.08), craneMat);
    boom.position.set(1.1, 3.25, 0);
    crane.add(boom);
    const cable = new THREE.Mesh(new THREE.BoxGeometry(0.02, 1.1, 0.02), mat(THREE, 0x333333, { roughness: 0.8 }));
    cable.position.set(2.1, 2.7, 0);
    crane.add(cable);
    crane.position.set(-6 + i * 4.2, 0, -9 - i * 0.8);
    crane.rotation.y = (i - 1) * 0.12;
    g.add(crane);
  }
  const hull = new THREE.Mesh(new THREE.BoxGeometry(6.4, 0.7, 1.4), mat(THREE, 0x37424c, { roughness: 0.7, metalness: 0.2 }));
  hull.position.set(2.5, 0.35, -11.5);
  g.add(hull);
  const superstructure = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.1, 1.1), mat(THREE, 0xd8dde0, { roughness: 0.6 }));
  superstructure.position.set(0.4, 1.15, -11.5);
  g.add(superstructure);
  return { group: g };
}

/** Irrigation ditch with animated shimmering water strip. */
export function createDitch(THREE, length = 14) {
  const g = new THREE.Group();
  const water = new THREE.Mesh(
    new THREE.PlaneGeometry(length, 0.7),
    new THREE.MeshStandardMaterial({
      color: 0x3f7fa8, roughness: 0.25, metalness: 0.1, transparent: true, opacity: 0.82,
    }),
  );
  water.rotation.x = -Math.PI / 2;
  g.add(water);
  return { group: g, update(t) { water.material.opacity = 0.74 + Math.sin(t * 1.6) * 0.08; } };
}
