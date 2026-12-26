/**
 * Shared construction helpers for cinematic scenes. Pure Three.js building
 * blocks; no React, no controls. Procedural materials are explicitly labelled
 * SIMULATED in the backend provenance; real data drives numeric parameters.
 */

export function stdMat(THREE, color, opts = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: opts.roughness ?? 0.85,
    metalness: opts.metalness ?? 0.05,
    transparent: opts.transparent ?? false,
    opacity: opts.opacity ?? 1,
    emissive: opts.emissive ?? 0x000000,
    emissiveIntensity: opts.emissiveIntensity ?? 1,
    side: opts.side ?? THREE.FrontSide,
  });
}

/** Deterministic smooth pseudo-noise for terrain relief. */
export function noise2(x, z) {
  const n = Math.sin(x * 0.31 + z * 0.17) * Math.cos(x * 0.13 - z * 0.29);
  const n2 = Math.sin(x * 0.71 + 4.2) * Math.cos(z * 0.63 - 1.7);
  return n * 0.55 + n2 * 0.18;
}

/** Small floating caption sprite used sparingly for scientific values. */
export function labelSprite(THREE, text, { color = '#d7f5e6', bg = 'rgba(4,16,22,0.55)', size = 0.62 } = {}) {
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  const fontSize = 40;
  ctx.font = `600 ${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`;
  const width = Math.ceil(ctx.measureText(text).width) + 48;
  canvas.width = width;
  canvas.height = 64;
  const c2 = canvas.getContext('2d');
  c2.fillStyle = bg;
  if (typeof c2.roundRect === 'function') {
    c2.beginPath();
    c2.roundRect(0, 0, width, 64, 16);
    c2.fill();
  } else {
    c2.fillRect(0, 0, width, 64);
  }
  c2.fillStyle = color;
  c2.font = `600 ${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`;
  c2.textBaseline = 'middle';
  c2.textAlign = 'center';
  c2.fillText(text, width / 2, 34);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 2;
  const material = new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false });
  const sprite = new THREE.Sprite(material);
  const scale = size * 0.011;
  sprite.scale.set(width * scale, 64 * scale, 1);
  sprite.userData.texture = texture;
  return sprite;
}

/** Soft glowing location pin. */
export function pin(THREE, color = 0x6ee7b7, height = 1.0) {
  const group = new THREE.Group();
  const cone = new THREE.Mesh(
    new THREE.ConeGeometry(0.15, height, 12),
    stdMat(THREE, color, { emissive: color, emissiveIntensity: 0.5 }),
  );
  cone.position.y = height / 2;
  group.add(cone);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.2, 0.28, 24),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55, side: THREE.DoubleSide }),
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = 0.02;
  group.add(ring);
  group.userData.ring = ring;
  return group;
}

/** Terrain plane with optional deterministic height function. */
export function groundPlane(THREE, size, color, opts = {}) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size, opts.segmentsX ?? 1, opts.segmentsZ ?? 1),
    stdMat(THREE, color, { roughness: 1 }),
  );
  mesh.rotation.x = -Math.PI / 2;
  if (opts.heightFunc) {
    const pos = mesh.geometry.attributes.position;
    for (let i = 0; i < pos.count; i += 1) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      pos.setZ(i, opts.heightFunc(x, y));
    }
    mesh.geometry.computeVertexNormals();
  }
  return mesh;
}

/** Soft additive cloud billboard. */
export function cloudSprite(THREE, opacity = 0.4) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  const blobs = [[68, 72, 46], [122, 58, 58], [178, 74, 42], [112, 82, 60]];
  blobs.forEach(([cx, cy, r]) => {
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    g.addColorStop(0, 'rgba(215,232,255,0.8)');
    g.addColorStop(1, 'rgba(215,232,255,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
  });
  const texture = new THREE.CanvasTexture(canvas);
  const material = new THREE.SpriteMaterial({
    map: texture, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(7.5, 3.2, 1);
  sprite.userData.texture = texture;
  return sprite;
}

/** Traverse and dispose geometries/materials/textures. */
export function disposeGroup(THREE, root) {
  if (!root) return;
  root.traverse((obj) => {
    if (obj.geometry) obj.geometry.dispose();
    if (obj.material) {
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach((m) => {
        ['map', 'bumpMap', 'roughnessMap', 'emissiveMap', 'alphaMap'].forEach((slot) => {
          if (m[slot] && m[slot].dispose) m[slot].dispose();
        });
        m.dispose();
      });
    }
  });
}
