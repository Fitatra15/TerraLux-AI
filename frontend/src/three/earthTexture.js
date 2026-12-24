/** Shared procedural Earth texture (stylized; licence-clean, no external imagery). */
export function makeEarthTexture(THREE) {
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');

  const ocean = ctx.createLinearGradient(0, 0, 0, 512);
  ocean.addColorStop(0, '#0a2a4a');
  ocean.addColorStop(0.5, '#0e3f6b');
  ocean.addColorStop(1, '#08243f');
  ctx.fillStyle = ocean;
  ctx.fillRect(0, 0, 1024, 512);

  let seed = 7;
  const rand = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };
  for (let i = 0; i < 26; i += 1) {
    const cx = rand() * 1024;
    const cy = 90 + rand() * 330;
    const rx = 30 + rand() * 95;
    const ry = 16 + rand() * 42;
    const shade = rand();
    ctx.fillStyle = shade > 0.6 ? '#3f7d4a' : shade > 0.3 ? '#5d8a4f' : '#7a8a55';
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, rand() * Math.PI, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = 'rgba(230,244,250,0.85)';
  ctx.fillRect(0, 0, 1024, 26);
  ctx.fillRect(0, 486, 1024, 26);

  ctx.strokeStyle = 'rgba(255,255,255,0.07)';
  ctx.lineWidth = 1;
  for (let lon = 0; lon <= 1024; lon += 128) {
    ctx.beginPath(); ctx.moveTo(lon, 0); ctx.lineTo(lon, 512); ctx.stroke();
  }
  for (let lat = 64; lat < 512; lat += 96) {
    ctx.beginPath(); ctx.moveTo(0, lat); ctx.lineTo(1024, lat); ctx.stroke();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Convert WGS84 coordinates to a point on a sphere of given radius (three.js Y-up). */
export function latLngToVector3(THREE, lat, lng, radius) {
  const phi = (90 - lat) * (Math.PI / 180);
  const theta = (lng + 180) * (Math.PI / 180);
  return new THREE.Vector3(
    -radius * Math.sin(phi) * Math.cos(theta),
    radius * Math.cos(phi),
    radius * Math.sin(phi) * Math.sin(theta),
  );
}
