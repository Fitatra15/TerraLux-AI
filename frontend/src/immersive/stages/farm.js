import { stdMat, labelSprite, groundPlane, disposeGroup } from '../helpers';

/**
 * Stage 5 — Digital agricultural farm.
 * Interactive 3D exploitation: parcels, shed, water tank, centre-pivot
 * irrigation and trees. Scenario toggle (rainfed vs drought) recolours fields;
 * figures are SIMULATED digital-twin scenarios.
 */
export function buildFarm(THREE, { data, engineState }) {
  const group = new THREE.Group();
  group.position.x = 2.2; // keep subjects clear of the auth panel on desktop
  engineState.drought = engineState.drought ?? false;

  const ground = groundPlane(THREE, 34, 0x3c4a2c);
  group.add(ground);

  // Six parcels around the yard.
  const fieldMatNormal = [0x4c7a34, 0x5c8438, 0x6e8a3a, 0x467030, 0x5d7f36, 0x747a36];
  const fieldMatDry = [0x8a7a44, 0x93834a, 0x9c8c55, 0x867846, 0x8f8050, 0x9a8a58];
  const fields = [];
  const positions = [[-8, -6], [0, -6], [8, -6], [-8, 2], [0, 2], [8, 2]];
  positions.forEach(([x, z], i) => {
    const mat = stdMat(THREE, fieldMatNormal[i], { roughness: 1 });
    const field = new THREE.Mesh(new THREE.BoxGeometry(6.2, 0.16, 4.2), mat);
    field.position.set(x, 0.08, z);
    field.userData.normal = new THREE.Color(fieldMatNormal[i]);
    field.userData.dry = new THREE.Color(fieldMatDry[i]);
    group.add(field);
    fields.push(field);
  });

  // Shed with pitched roof.
  const shed = new THREE.Group();
  const walls = new THREE.Mesh(new THREE.BoxGeometry(3.2, 1.5, 2.2), stdMat(THREE, 0x8a7a5c, { roughness: 0.9 }));
  walls.position.y = 0.75;
  shed.add(walls);
  const roof = new THREE.Mesh(new THREE.ConeGeometry(2.4, 1.1, 4), stdMat(THREE, 0x6e4a35, { roughness: 0.85 }));
  roof.position.y = 2.05;
  roof.rotation.y = Math.PI / 4;
  shed.add(roof);
  shed.position.set(12.5, 0, 8.5);
  group.add(shed);

  // Water tank.
  const tank = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, 1.7, 18), stdMat(THREE, 0x3d78a8, { roughness: 0.5, metalness: 0.25 }));
  tank.position.set(9.5, 0.85, 8.5);
  group.add(tank);

  // Centre-pivot irrigation: tower + rotating arm + droplets.
  const pivot = new THREE.Group();
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.16, 2.4, 10), stdMat(THREE, 0xb8b8b8, { metalness: 0.4, roughness: 0.5 }));
  tower.position.y = 1.2;
  pivot.add(tower);
  const arm = new THREE.Mesh(new THREE.BoxGeometry(6.4, 0.08, 0.16), stdMat(THREE, 0x9fc3d8, { metalness: 0.25, roughness: 0.55 }));
  arm.position.set(3.2, 2.35, 0);
  pivot.add(arm);
  const drops = new THREE.BufferGeometry();
  const n = 120;
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i += 1) {
    pos[i * 3] = 0.4 + Math.random() * 6;
    pos[i * 3 + 1] = 0.2 + Math.random() * 2.1;
    pos[i * 3 + 2] = (Math.random() - 0.5) * 0.9;
  }
  drops.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const droplets = new THREE.Points(drops, new THREE.PointsMaterial({ color: 0x9fd0ff, size: 0.07, transparent: true, opacity: 0.7 }));
  pivot.add(droplets);
  pivot.position.set(-3, 0, 8.5);
  group.add(pivot);

  // Trees.
  for (let i = 0; i < 5; i += 1) {
    const tree = new THREE.Group();
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.12, 0.7, 8), stdMat(THREE, 0x5a4028));
    trunk.position.y = 0.35;
    const crown = new THREE.Mesh(new THREE.ConeGeometry(0.55, 1.2, 9), stdMat(THREE, 0x2f6b34));
    crown.position.y = 1.25;
    tree.add(trunk, crown);
    tree.position.set(14 + (i % 2) * 1.4, 0, 2 + i * 2.4);
    group.add(tree);
  }

  const label = labelSprite(THREE, 'Digital twin · SIMULATED scenario (baseline vs drought)', { size: 0.62 });
  label.position.set(0, 3.4, -8.6);
  group.add(label);

  let pivotAngle = 0;
  return {
    group,
    cam: { pos: [15, 9.5, 15], look: [2.2, 0.6, 1], min: 4, max: 40 },
    setState(key, value) {
      if (key === 'drought') engineState.drought = value;
    },
    update(dt, active) {
      fields.forEach((f) => {
        f.material.color.lerp(engineState.drought ? f.userData.dry : f.userData.normal, Math.min(1, dt * 1.4));
      });
      if (active && !engineState.drought) {
        pivotAngle += dt * 0.35;
        pivot.rotation.y = pivotAngle;
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
