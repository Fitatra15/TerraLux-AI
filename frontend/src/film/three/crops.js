/**
 * Realistic crop geometry for the cinematic film.
 *
 * Fields use InstancedMesh (stalks + grain ears / flower clusters) so dozens of
 * plants render in a handful of draw calls. A single hero plant drives the
 * growth-lifecycle beat with explicit root, stem, leaf, flower and grain groups.
 *
 * Crop identity always comes from the backend recommendation slice; this
 * module only builds the botanical visual class selected by `classifyCrop`.
 */

import { rng } from './textures.js';

function standard(THREE, color, opts = {}) {
  let resolved = color;
  if (Array.isArray(color)) {
    resolved = new THREE.Color(color[0] / 255, color[1] / 255, color[2] / 255);
  }
  return new THREE.MeshStandardMaterial({
    color: resolved,
    roughness: opts.roughness ?? 0.85,
    metalness: opts.metalness ?? 0.04,
    side: opts.side ?? THREE.FrontSide,
    emissive: opts.emissive ?? 0x000000,
    emissiveIntensity: opts.emissiveIntensity ?? 1,
    transparent: opts.transparent ?? false,
    opacity: opts.opacity ?? 1,
  });
}

/* ------------------------------------------------------------------ */
/* Instanced field                                                     */
/* ------------------------------------------------------------------ */

function lerpColor(a, b, t) {
  return [0, 1, 2].map((i) => Math.round(a[i] + (b[i] - a[i]) * t));
}

/**
 * A planted field of one botanical kind.
 * kind: 'wheat' | 'barley' | 'rapeseed'
 */
export function createCropField(THREE, kind, opts = {}) {
  const rand = rng(opts.seed ?? 1234);
  const width = opts.width ?? 9;
  const depth = opts.depth ?? 5;
  const cols = opts.cols ?? 26;
  const rows = opts.rows ?? 12;
  const maturity = opts.maturity ?? 1; // 0 green … 1 ripe
  const dry = opts.dry ?? 0;
  const group = new THREE.Group();

  const stalkGeo = new THREE.CylinderGeometry(0.016, 0.026, 1, 5);
  stalkGeo.translate(0, 0.5, 0);

  const positions = [];
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const x = (c / Math.max(1, cols - 1) - 0.5) * width + (rand() - 0.5) * 0.18;
      const z = (r / Math.max(1, rows - 1) - 0.5) * depth + (rand() - 0.5) * 0.18;
      positions.push({ x, z, h: 0.55 + rand() * 0.42, rot: rand() * Math.PI * 2, lean: (rand() - 0.5) * 0.14 });
    }
  }
  const count = positions.length;

  if (kind === 'rapeseed') {
    const green = [86, 128, 62];
    const dried = [150, 132, 66];
    const stemColor = lerpColor(green, dried, dry);
    const stems = new THREE.InstancedMesh(
      stalkGeo,
      standard(THREE, stemColor, { roughness: 0.9 }),
      count,
    );
    const flowerGeo = new THREE.IcosahedronGeometry(0.06, 0);
    const flowers = new THREE.InstancedMesh(
      flowerGeo,
      standard(THREE, 0xf3c832, { emissive: 0x8a6a10, emissiveIntensity: 0.22, roughness: 0.7 }),
      count * 3,
    );
    const m = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const s = new THREE.Vector3();
    const p = new THREE.Vector3();
    let fi = 0;
    positions.forEach((pos, i) => {
      const height = pos.h * (0.9 + maturity * 0.5);
      q.setFromEuler(new THREE.Euler(pos.lean, pos.rot, pos.lean * 0.6));
      s.set(1, height, 1);
      p.set(pos.x, 0, pos.z);
      m.compose(p, q, s);
      stems.setMatrixAt(i, m);
      for (let k = 0; k < 3; k += 1) {
        q.setFromEuler(new THREE.Euler((rand() - 0.5) * 0.7, rand() * Math.PI * 2, (rand() - 0.5) * 0.7));
        s.setScalar(0.8 + rand() * 0.5);
        p.set(pos.x + (rand() - 0.5) * 0.2, height + 0.08 + rand() * 0.12, pos.z + (rand() - 0.5) * 0.2);
        m.compose(p, q, s);
        flowers.setMatrixAt(fi, m);
        fi += 1;
      }
    });
    stems.instanceMatrix.needsUpdate = true;
    flowers.instanceMatrix.needsUpdate = true;

    // Slender lower leaves around each rapeseed stem.
    const leafGeo = new THREE.PlaneGeometry(0.07, 0.34, 1, 1);
    leafGeo.translate(0, 0.17, 0);
    const leaves = new THREE.InstancedMesh(
      leafGeo,
      standard(THREE, [84, 126, 58], { side: THREE.DoubleSide, roughness: 0.85 }),
      count,
    );
    positions.forEach((pos, i) => {
      q.setFromEuler(new THREE.Euler(0.42, pos.rot, 0.28));
      s.set(1, 0.75, 1);
      p.set(pos.x, 0.22, pos.z);
      m.compose(p, q, s);
      leaves.setMatrixAt(i, m);
    });
    leaves.instanceMatrix.needsUpdate = true;
    group.add(stems, flowers, leaves);
    return { group, update(t, sway = 0) {
      group.rotation.z = Math.sin(t * 1.3) * 0.01 * sway;
    } };
  }

  // Wheat / barley: green-to-gold stalks with dense grain ears.
  const greenStalk = kind === 'barley' ? [110, 138, 70] : [124, 134, 66];
  const ripeStalk = [190, 158, 74];
  const driedStalk = [168, 138, 70];
  const stalkColor = lerpColor(lerpColor(greenStalk, ripeStalk, maturity), driedStalk, dry);
  const stems = new THREE.InstancedMesh(stalkGeo, standard(THREE, stalkColor, { roughness: 0.9 }), count);

  const earGeo = kind === 'barley'
    ? new THREE.CapsuleGeometry(0.038, 0.3, 3, 7)
    : new THREE.SphereGeometry(0.05, 7, 6);
  if (kind === 'wheat') earGeo.scale(0.85, 2.6, 0.85);
  earGeo.translate(0, 0.16, 0);
  const earColor = dry > 0.45 ? [186, 146, 70] : lerpColor([122, 148, 74], [222, 180, 84], maturity);
  const ears = new THREE.InstancedMesh(
    earGeo,
    standard(THREE, earColor, { roughness: 0.72, emissive: 0x4a3608, emissiveIntensity: 0.12 }),
    count,
  );
  // Small kernel bumps along each ear for grain detail.
  const kernelGeo = new THREE.SphereGeometry(0.022, 5, 4);
  const kernels = new THREE.InstancedMesh(
    kernelGeo,
    standard(THREE, lerpColor(earColor, [246, 214, 130], 0.4), { roughness: 0.7 }),
    count * 4,
  );

  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const s = new THREE.Vector3();
  const p = new THREE.Vector3();
  let ki = 0;
  positions.forEach((pos, i) => {
    const height = pos.h * (0.6 + maturity * 0.55);
    q.setFromEuler(new THREE.Euler(pos.lean, pos.rot, pos.lean));
    s.set(1, height, 1);
    p.set(pos.x, 0, pos.z);
    m.compose(p, q, s);
    stems.setMatrixAt(i, m);

    q.setFromEuler(new THREE.Euler(0.05, pos.rot, pos.lean * 0.8));
    s.set(0.85 + maturity * 0.25, 0.75 + maturity * 0.55, 0.85);
    p.set(pos.x, height * 0.98, pos.z);
    m.compose(p, q, s);
    ears.setMatrixAt(i, m);

    for (let k = 0; k < 4; k += 1) {
      q.setFromEuler(new THREE.Euler(0, pos.rot + k, 0));
      s.setScalar(1);
      p.set(
        pos.x + (k % 2 ? 0.045 : -0.045),
        height * 0.98 + (k - 1.5) * 0.045,
        pos.z + (k > 1 ? 0.035 : -0.035),
      );
      m.compose(p, q, s);
      kernels.setMatrixAt(ki, m);
      ki += 1;
    }
  });
  stems.instanceMatrix.needsUpdate = true;
  ears.instanceMatrix.needsUpdate = true;
  kernels.instanceMatrix.needsUpdate = true;

  // Narrow blade leaves at the lower stalk, slightly tilted outward, with
  // subtle per-plant color variation so the stand reads as vegetation rather
  // than a set of identical sticks.
  const leafGeo = new THREE.PlaneGeometry(0.055, 0.36, 1, 2);
  leafGeo.translate(0, 0.18, 0);
  const leafBase = kind === 'barley' ? [96, 142, 64] : [104, 138, 60];
  const leafMat = standard(THREE, leafBase, { side: THREE.DoubleSide, roughness: 0.85 });
  const leaves = new THREE.InstancedMesh(leafGeo, leafMat, count);
  const leafColor = new THREE.Color();
  positions.forEach((pos, i) => {
    const height = pos.h * (0.6 + maturity * 0.55);
    q.setFromEuler(new THREE.Euler(0.34 + rand() * 0.22, pos.rot + rand() * 0.6, (rand() - 0.5) * 0.55));
    s.set(1, 0.72 + maturity * 0.45, 1);
    p.set(pos.x, height * 0.3, pos.z);
    m.compose(p, q, s);
    leaves.setMatrixAt(i, m);
    const shade = 0.82 + rand() * 0.34;
    leafColor.setRGB(leafBase[0] / 255 * shade, leafBase[1] / 255 * shade, leafBase[2] / 255 * shade);
    leaves.setColorAt(i, leafColor);
  });
  leaves.instanceMatrix.needsUpdate = true;
  if (leaves.instanceColor) leaves.instanceColor.needsUpdate = true;

  group.add(stems, ears, kernels, leaves);

  return {
    group,
    update(t, sway = 0) {
      group.rotation.z = Math.sin(t * 1.4 + 0.5) * 0.012 * sway;
      group.rotation.x = Math.cos(t * 1.2) * 0.007 * sway;
    },
  };
}

/** Fine grass tufts along field borders and under trees. */
export function createGrassTufts(THREE, opts = {}) {
  const count = opts.count ?? 260;
  const area = opts.area ?? { x: 24, z: 16 };
  const dry = opts.dry ?? 0;
  const rand = rng(opts.seed ?? 77);
  const group = new THREE.Group();
  const blade = new THREE.PlaneGeometry(0.1, 0.42);
  blade.translate(0, 0.21, 0);
  const mat = standard(THREE, dry > 0.5 ? 0x9aa052 : 0x4f8a3c, { side: THREE.DoubleSide, roughness: 0.95 });
  const mesh = new THREE.InstancedMesh(blade, mat, count * 2);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const s = new THREE.Vector3();
  const p = new THREE.Vector3();
  let idx = 0;
  for (let i = 0; i < count; i += 1) {
    const x = (rand() - 0.5) * area.x;
    const z = (rand() - 0.5) * area.z;
    for (let k = 0; k < 2; k += 1) {
      q.setFromEuler(new THREE.Euler(0, (k * Math.PI) / 2 + rand(), 0));
      s.set(1, 0.6 + rand() * 0.8, 1);
      p.set(x, 0, z);
      m.compose(p, q, s);
      mesh.setMatrixAt(idx, m);
      idx += 1;
    }
  }
  mesh.instanceMatrix.needsUpdate = true;
  group.add(mesh);
  return {
    group,
    update(t, sway = 0) {
      mesh.rotation.z = Math.sin(t * 1.8) * 0.04 * sway;
    },
  };
}

/* ------------------------------------------------------------------ */
/* Hero botanical model (growth beat)                                  */
/* ------------------------------------------------------------------ */

function curvedLeaf(THREE, length, width, mat) {
  const geo = new THREE.PlaneGeometry(width, length, 1, 4);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i += 1) {
    const y = pos.getY(i);
    const bend = ((y + length / 2) / length) ** 2;
    pos.setZ(i, bend * length * 0.28);
  }
  geo.translate(0, length / 2, 0);
  geo.computeVertexNormals();
  return new THREE.Mesh(geo, mat);
}

function rand0(n) {
  const v = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return v - Math.floor(v);
}

/**
 * Single detailed plant whose lifecycle phase is driven by the digital-twin
 * timeline: roots, shoot, stems, leaves, flowers, ear and grain kernels.
 */
export function createHeroPlant(THREE, kind = 'barley') {
  const group = new THREE.Group();

  const roots = new THREE.Group();
  const rootMat = standard(THREE, 0x9c7a4e, { roughness: 1 });
  for (let i = 0; i < 6; i += 1) {
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(0, -0.02, 0),
      new THREE.Vector3((i - 2.5) * 0.08, -0.28, (rand0(i) - 0.5) * 0.18),
      new THREE.Vector3((i - 2.5) * 0.2, -0.62, (rand0(i + 9) - 0.5) * 0.34),
    );
    roots.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 6, 0.014, 5), rootMat));
    for (let k = 0; k < 2; k += 1) {
      const mid = curve.getPoint(0.5);
      const sub = new THREE.QuadraticBezierCurve3(
        mid.clone(),
        new THREE.Vector3((i - 2.5) * 0.16 + (k ? 0.09 : -0.09), -0.38, (rand0(i * 3 + k) - 0.5) * 0.22),
        new THREE.Vector3((i - 2.5) * 0.28 + (k ? 0.1 : -0.1), -0.56, (rand0(i * 5 + k) - 0.5) * 0.38),
      );
      roots.add(new THREE.Mesh(new THREE.TubeGeometry(sub, 4, 0.007, 4), rootMat));
    }
  }

  const shoot = new THREE.Group();
  const coleoptile = new THREE.Mesh(
    new THREE.CylinderGeometry(0.024, 0.034, 0.3, 6),
    standard(THREE, 0xdfe8a8, { roughness: 0.9 }),
  );
  coleoptile.position.y = 0.15;
  shoot.add(coleoptile);

  const stems = new THREE.Group();
  const leafMat = standard(THREE, 0x58a048, { side: THREE.DoubleSide, roughness: 0.8 });
  for (let i = 0; i < 3; i += 1) {
    const stemCurve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3((i - 1) * 0.06, 0.5, (i % 2) * 0.05),
      new THREE.Vector3((i - 1) * 0.1, 1.05 + i * 0.1, 0),
    );
    stems.add(new THREE.Mesh(
      new THREE.TubeGeometry(stemCurve, 8, 0.022, 6),
      standard(THREE, 0x6aa24a, { roughness: 0.85 }),
    ));
    const leaf = curvedLeaf(THREE, 0.5, 0.15, leafMat);
    leaf.position.set((i - 1) * 0.06, 0.38 + i * 0.2, 0);
    leaf.rotation.z = (i - 1) * 0.9;
    leaf.rotation.y = i * 1.1;
    stems.add(leaf);
  }

  const flowering = new THREE.Group();
  if (kind === 'rapeseed') {
    for (let i = 0; i < 9; i += 1) {
      const bloom = new THREE.Mesh(
        new THREE.IcosahedronGeometry(0.05, 0),
        standard(THREE, 0xf4cf3a, { emissive: 0x7a5c08, emissiveIntensity: 0.3 }),
      );
      bloom.position.set((rand0(i) - 0.5) * 0.34, 1.1 + rand0(i + 3) * 0.3, (rand0(i + 6) - 0.5) * 0.34);
      flowering.add(bloom);
    }
  }

  const ear = new THREE.Group();
  const rachis = new THREE.Mesh(
    new THREE.CylinderGeometry(0.014, 0.018, 0.56, 6),
    standard(THREE, 0xb9a252, { roughness: 0.85 }),
  );
  rachis.position.y = 1.42;
  ear.add(rachis);
  const kernelMat = standard(THREE, 0xd8b45a, { roughness: 0.7 });
  for (let i = 0; i < 16; i += 1) {
    const kernel = new THREE.Mesh(new THREE.SphereGeometry(0.038, 6, 5), kernelMat);
    kernel.scale.set(0.8, 1.55, 0.8);
    const y = 1.16 + i * 0.034;
    kernel.position.set((i % 2 ? 0.04 : -0.04), y, (i % 3 === 0 ? 0.034 : i % 3 === 1 ? -0.034 : 0));
    ear.add(kernel);
  }

  group.add(roots, shoot, stems, flowering, ear);
  roots.visible = false;
  shoot.visible = false;
  stems.visible = false;
  flowering.visible = false;
  ear.visible = false;

  return {
    group,
    /** phase 0 seed … 6 harvest; canopy 0..1; rootLen scene units; stress 0..1. */
    setLife({ phase = 0, canopy = 0.4, rootLen = 0.6, stress = 0 } = {}) {
      roots.visible = phase >= 2;
      shoot.visible = phase === 1 || phase === 2;
      stems.visible = phase >= 3;
      flowering.visible = phase === 4;
      ear.visible = phase >= 5;
      roots.scale.y = Math.max(0.15, rootLen);
      stems.scale.setScalar(0.45 + canopy * 0.95);
      flowering.scale.setScalar(0.5 + canopy * 0.7);
      ear.scale.setScalar(0.55 + canopy * 0.85);
      const wilt = stress > 0.45;
      stems.rotation.z = wilt ? 0.16 : Math.sin(performance.now() * 0.0011) * 0.02;
      flowering.rotation.z = stems.rotation.z;
      ear.rotation.z = stems.rotation.z * 1.4;
    },
  };
}
