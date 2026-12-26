/**
 * Shared construction helpers for cinematic scenes. Pure Three.js building
 * blocks; no React, no controls. Procedural materials are labelled SIMULATED
 * in the backend provenance; real data drives numeric parameters and the
 * satellite basemap binds through the shared terrain asset when available.
 */

import { makeGroundCanvas, makeCloudCanvas, rng } from '../three/textures.js';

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
    map: opts.map ?? null,
  });
}

/** Deterministic smooth pseudo-noise for gentle terrain relief. */
export function noise2(x, z) {
  const n = Math.sin(x * 0.31 + z * 0.17) * Math.cos(x * 0.13 - z * 0.29);
  const n2 = Math.sin(x * 0.71 + 4.2) * Math.cos(z * 0.63 - 1.7);
  return n * 0.55 + n2 * 0.18;
}

/** Gradient sky dome so landscape beats feel like an open atmosphere. */
export function createSkyDome(THREE, { top = 0x0c2233, horizon = 0x33556a } = {}) {
  const geometry = new THREE.SphereGeometry(380, 24, 16);
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {
      top: { value: new THREE.Color(top) },
      horizon: { value: new THREE.Color(horizon) },
    },
    vertexShader: `
      varying vec3 vPos;
      void main() {
        vPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 top;
      uniform vec3 horizon;
      varying vec3 vPos;
      void main() {
        float h = clamp(normalize(vPos).y * 0.5 + 0.5, 0.0, 1.0);
        vec3 col = mix(horizon, top, smoothstep(0.05, 0.75, h));
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  });
  return new THREE.Mesh(geometry, material);
}

/** Additive radial glow sprite (sun, location beacon). */
export function glowSprite(THREE, color = 0xffe9b0, size = 6, opacity = 0.85) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
  const c = new THREE.Color(color);
  g.addColorStop(0, `rgba(${c.r * 255 | 0},${c.g * 255 | 0},${c.b * 255 | 0},0.9)`);
  g.addColorStop(0.35, `rgba(${c.r * 255 | 0},${c.g * 255 | 0},${c.b * 255 | 0},0.28)`);
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 256, 256);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({
    map: texture, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(size, size, 1);
  sprite.userData.texture = texture;
  return sprite;
}

/** Small floating caption sprite used sparingly for scientific values. */
export function labelSprite(THREE, text, { color = '#d7f5e6', bg = 'rgba(4,16,22,0.55)', size = 0.62 } = {}) {
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  const fontSize = 38;
  ctx.font = `600 ${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`;
  const width = Math.ceil(ctx.measureText(text).width) + 44;
  canvas.width = width;
  canvas.height = 60;
  const c2 = canvas.getContext('2d');
  c2.fillStyle = bg;
  if (typeof c2.roundRect === 'function') {
    c2.beginPath();
    c2.roundRect(0, 0, width, 60, 15);
    c2.fill();
  } else {
    c2.fillRect(0, 0, width, 60);
  }
  c2.fillStyle = color;
  c2.font = `600 ${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`;
  c2.textBaseline = 'middle';
  c2.textAlign = 'center';
  c2.fillText(text, width / 2, 32);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 2;
  const material = new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false });
  const sprite = new THREE.Sprite(material);
  const scale = size * 0.011;
  sprite.scale.set(width * scale, 60 * scale, 1);
  sprite.userData.texture = texture;
  return sprite;
}

/** Soft glowing location pin. */
export function pin(THREE, color = 0x6ee7b7, height = 1.0) {
  const group = new THREE.Group();
  const cone = new THREE.Mesh(
    new THREE.ConeGeometry(0.15, height, 12),
    stdMat(THREE, color, { emissive: color, emissiveIntensity: 0.55 }),
  );
  cone.position.y = height / 2;
  group.add(cone);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.2, 0.28, 40),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false }),
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = 0.02;
  group.add(ring);
  group.userData.ring = ring;
  return group;
}

/** Terrain plane with gentle relief; binds the shared satellite basemap when ready. */
export function groundPlane(THREE, size, color, opts = {}) {
  const material = stdMat(THREE, color, { roughness: 1, map: opts.fallbackMap || makeGroundCanvas(THREE, { dry: opts.dry ?? 0 }) });
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size, opts.segmentsX ?? 48, opts.segmentsZ ?? 48),
    material,
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.receiveShadow = true;
  if (opts.heightFunc) {
    const pos = mesh.geometry.attributes.position;
    for (let i = 0; i < pos.count; i += 1) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      pos.setZ(i, opts.heightFunc(x, y));
    }
    mesh.geometry.computeVertexNormals();
  }
  if (opts.terrain) opts.terrain.bind(mesh);
  return mesh;
}

/** Puffy volumetric-looking cloud billboard (layered soft lobes). */
export function cloudSprite(THREE, opacity = 0.4, dark = 0) {
  const texture = makeCloudCanvas(THREE, { dark });
  const material = new THREE.SpriteMaterial({
    map: texture, transparent: true, opacity, depthWrite: false,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(9.5, 4.2, 1);
  sprite.userData.texture = texture;
  return sprite;
}

/** Deterministic scatter helper. */
export function scatter(count, seed) {
  return rng(seed);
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
