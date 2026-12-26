/**
 * Shared premium Earth assets for the public space scene and the dashboard globe.
 *
 * Policy: the planet render is ILLUSTRATIVE. Remote imagery is loaded client-side
 * from a public CDN (NASA Blue Marble derivatives in the MIT-licensed three-globe
 * package); if the request fails, a deterministic procedural texture is used and
 * the UI reports the fallback. No canvas here represents live satellite data.
 *
 * The module receives the dynamically imported THREE namespace so the heavy
 * three.js bundle remains code-split and never enters the initial route chunk.
 */

export const EARTH_TEXTURE_URLS = {
  day: 'https://cdn.jsdelivr.net/npm/three-globe@2.31.0/example/img/earth-blue-marble.jpg',
  bump: 'https://cdn.jsdelivr.net/npm/three-globe@2.31.0/example/img/earth-topology.png',
  water: 'https://cdn.jsdelivr.net/npm/three-globe@2.31.0/example/img/earth-water.png',
};

function lonLatToCanvas(lon, lat, width, height) {
  return [((lon + 180) / 360) * width, ((90 - lat) / 180) * height];
}

/**
 * Deterministic fallback texture: stylized continents placed on recognizable
 * equatorial bands. Proportions are illustrative, never used as geographic data.
 */
export function makeProceduralEarthTexture(THREE) {
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');

  const ocean = ctx.createLinearGradient(0, 0, 0, 512);
  ocean.addColorStop(0, '#0b2f55');
  ocean.addColorStop(0.45, '#10548a');
  ocean.addColorStop(0.55, '#0e4a7e');
  ocean.addColorStop(1, '#08243f');
  ctx.fillStyle = ocean;
  ctx.fillRect(0, 0, 1024, 512);

  const clusters = [
    // lon, lat, spread, tone
    { lon: -106, lat: 48, spread: 72, tone: '#47784a' }, // North America
    { lon: -62, lat: -14, spread: 58, tone: '#3f7d46' }, // South America
    { lon: 14, lat: 50, spread: 48, tone: '#5b8450' }, // Europe
    { lon: 22, lat: 6, spread: 55, tone: '#6b8a48' }, // Africa
    { lon: 82, lat: 46, spread: 92, tone: '#7a8150' }, // Asia
    { lon: 134, lat: -26, spread: 38, tone: '#8a7c4c' }, // Australia
  ];

  let seed = 11;
  const rand = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };

  clusters.forEach((c) => {
    for (let i = 0; i < 16; i += 1) {
      const [cx, cy] = lonLatToCanvas(c.lon + (rand() - 0.5) * c.spread, c.lat + (rand() - 0.5) * c.spread * 0.55, 1024, 512);
      const rx = 14 + rand() * 42;
      const ry = 8 + rand() * 24;
      ctx.fillStyle = i % 5 === 0 ? '#9a8a55' : c.tone;
      ctx.globalAlpha = 0.85;
      ctx.beginPath();
      ctx.ellipse(cx, cy, rx, ry, rand() * Math.PI, 0, Math.PI * 2);
      ctx.fill();
    }
  });
  ctx.globalAlpha = 1;

  // Polar ice
  const iceTop = ctx.createLinearGradient(0, 0, 0, 54);
  iceTop.addColorStop(0, 'rgba(238,248,252,0.95)');
  iceTop.addColorStop(1, 'rgba(238,248,252,0.15)');
  ctx.fillStyle = iceTop;
  ctx.fillRect(0, 0, 1024, 54);
  const iceBottom = ctx.createLinearGradient(0, 458, 0, 512);
  iceBottom.addColorStop(0, 'rgba(238,248,252,0.15)');
  iceBottom.addColorStop(1, 'rgba(238,248,252,0.95)');
  ctx.fillStyle = iceBottom;
  ctx.fillRect(0, 458, 1024, 54);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  return texture;
}

/** Soft transparent cloud cover; procedural so the scene never blocks on a CDN. */
export function makeCloudsTexture(THREE) {
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, 1024, 512);

  let seed = 29;
  const rand = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };

  for (let i = 0; i < 110; i += 1) {
    const x = rand() * 1024;
    const y = 70 + rand() * 372;
    const rx = 18 + rand() * 70;
    const ry = 5 + rand() * 18;
    const alpha = 0.05 + rand() * 0.16;
    const grad = ctx.createRadialGradient(x, y, 0, x, y, rx);
    grad.addColorStop(0, `rgba(255,255,255,${alpha})`);
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  return texture;
}

/** Dual-shell Fresnel atmosphere: sharp inner rim + wide outer halo. */
export function makeAtmosphere(THREE, radius, color = 0x4fc3f0) {
  const group = new THREE.Group();

  const shell = (shellRadius, glowColor, power, intensity) => {
    const geometry = new THREE.SphereGeometry(shellRadius, 64, 40);
    const material = new THREE.ShaderMaterial({
      uniforms: {
        glowColor: { value: new THREE.Color(glowColor) },
        intensity: { value: intensity },
      },
      vertexShader: `
        varying vec3 vNormal;
        void main() {
          vNormal = normalize(normalMatrix * normal);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 glowColor;
        uniform float intensity;
        varying vec3 vNormal;
        void main() {
          float rim = pow(max(0.0, 0.62 - dot(vNormal, vec3(0.0, 0.0, 1.0))), ${power.toFixed(2)});
          gl_FragColor = vec4(glowColor, 1.0) * rim * intensity;
        }
      `,
      side: THREE.BackSide,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    return new THREE.Mesh(geometry, material);
  };

  group.add(shell(radius * 1.14, color, 2.6, 1.0));
  group.add(shell(radius * 1.36, 0x2f7fc4, 1.55, 0.5));
  return group;
}

/** Faint tilted orbit-trajectory ring for cinematic depth around the planet. */
function createOrbitRing(THREE, radius) {
  const count = 240;
  const positions = new Float32Array(count * 3);
  for (let i = 0; i < count; i += 1) {
    const angle = (i / count) * Math.PI * 2;
    positions[i * 3] = Math.cos(angle) * radius;
    positions[i * 3 + 1] = 0;
    positions[i * 3 + 2] = Math.sin(angle) * radius;
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  const material = new THREE.PointsMaterial({
    color: 0x7dd3fc,
    size: 0.05,
    transparent: true,
    opacity: 0.3,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const ring = new THREE.Points(geometry, material);
  ring.rotation.x = Math.PI / 2.35;
  ring.rotation.z = 0.18;
  return ring;
}

/** Promise-based texture loader: fetch -> ImageBitmap -> CanvasTexture.
 *  Avoids ImageLoader/CORS quirks and falls back to an <img> texture when the
 *  bitmap decoder is unavailable. Resolves only after a usable image exists. */
async function loadImageTexture(THREE, url, srgb = true) {
  try {
    const response = await fetch(url, { mode: 'cors' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const blob = await response.blob();
    const bitmap = await createImageBitmap(blob);
    const texture = new THREE.Texture(bitmap);
    texture.needsUpdate = true;
    if (srgb) texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    return texture;
  } catch (fetchError) {
    const image = new Image();
    image.crossOrigin = 'anonymous';
    await new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = () => reject(fetchError);
      image.src = url;
    });
    const texture = new THREE.Texture(image);
    if (srgb) texture.colorSpace = THREE.SRGBColorSpace;
    texture.needsUpdate = true;
    return texture;
  }
}

/**
 * Earth group with ocean/day map, procedural clouds and rim atmosphere.
 * `status.map` reports 'remote' (public CDN texture) or 'procedural' (honest fallback).
 */
export function createEarthSystem(THREE, { radius = 3, lightweight = false } = {}) {
  let cancelled = false;
  const group = new THREE.Group();
  group.rotation.z = 0.18; // gentle axial tilt for a cinematic globe silhouette
  const maps = { status: lightweight ? 'procedural' : 'pending' };

  const material = new THREE.MeshStandardMaterial({
    map: makeProceduralEarthTexture(THREE),
    roughness: 0.88,
    metalness: 0.06,
    emissive: 0x2c4d6e,
    emissiveIntensity: 0.34,
  });
  const earth = new THREE.Mesh(new THREE.SphereGeometry(radius, 64, 40), material);
  earth.rotation.y = Math.PI * 0.6;
  group.add(earth);

  const clouds = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 1.018, 48, 32),
    new THREE.MeshStandardMaterial({
      map: makeCloudsTexture(THREE),
      transparent: true,
      opacity: lightweight ? 0.16 : 0.42,
      depthWrite: false,
      roughness: 1,
      metalness: 0,
    }),
  );
  group.add(clouds);

  const atmosphere = makeAtmosphere(THREE, radius, 0x4fc3f0);
  group.add(atmosphere);

  const ring = createOrbitRing(THREE, radius * 1.55);
  group.add(ring);

  if (!lightweight) {
    loadImageTexture(THREE, EARTH_TEXTURE_URLS.day, true)
      .then((texture) => {
        if (cancelled) { texture.dispose(); return; }
        const old = material.map;
        material.map = texture;
        material.needsUpdate = true;
        if (old && old.dispose) old.dispose();
        maps.status = 'remote';
      })
      .catch((error) => {
        if (cancelled) return;
        maps.status = 'procedural';
        maps.error = error?.message || String(error);
        console.warn('[TerraLux] Remote Earth texture unavailable; using procedural fallback.', error);
      });

    loadImageTexture(THREE, EARTH_TEXTURE_URLS.bump, false)
      .then((texture) => {
        if (cancelled) { texture.dispose(); return; }
        material.bumpMap = texture;
        material.bumpScale = 0.022;
        material.needsUpdate = true;
      })
      .catch(() => undefined);

    // Ocean specular sheen: water mask drives roughness while land stays matte.
    loadImageTexture(THREE, EARTH_TEXTURE_URLS.water, false)
      .then((texture) => {
        if (cancelled) { texture.dispose(); return; }
        material.roughnessMap = texture;
        material.roughness = 0.92;
        material.metalness = 0.08;
        material.needsUpdate = true;
      })
      .catch(() => undefined);
  }

  return {
    group,
    earth,
    clouds,
    atmosphere,
    ring,
    maps,
    cancelTexture: () => { cancelled = true; },
  };
}

/** Multi-layer point starfield with slow parallax drift. */
export function createStarfield(THREE, { lightweight = false } = {}) {
  const group = new THREE.Group();
  const layers = [];

  const build = (count, rMin, rMax, size, color, opacity) => {
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i += 1) {
      const r = rMin + Math.random() * (rMax - rMin);
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.cos(phi);
      positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const material = new THREE.PointsMaterial({
      color, size, sizeAttenuation: true, transparent: true, opacity, depthWrite: false, fog: false,
    });
    const points = new THREE.Points(geometry, material);
    group.add(points);
    layers.push(points);
  };

  build(lightweight ? 600 : 2400, 60, 180, 0.55, 0xd8ecff, 0.9);
  build(lightweight ? 180 : 700, 45, 140, 0.9, 0x9ee8c8, 0.55);
  build(lightweight ? 80 : 260, 90, 220, 1.25, 0xffd9a8, 0.4);
  // Near-field dust drifting between the camera and the planet for parallax depth.
  build(lightweight ? 140 : 520, 9, 30, 0.32, 0xbfe6ff, 0.32);

  return { group, layers, twinkle: layers[0], dust: layers[3] };
}

/** Dispose geometries, materials and every texture slot used above. */
export function disposeEarthObject(root) {
  if (!root) return;
  root.traverse((obj) => {
    if (obj.geometry) obj.geometry.dispose();
    if (obj.material) {
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach((mat) => {
        ['map', 'bumpMap', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap', 'alphaMap', 'specularMap'].forEach((slot) => {
          if (mat[slot] && mat[slot].dispose) mat[slot].dispose();
        });
        mat.dispose();
      });
    }
  });
}
