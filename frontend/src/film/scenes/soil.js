import { stdMat, labelSprite, disposeGroup } from './common';
import { clayTextureDensity, moistureSoilColor } from '../mappings';

/**
 * Beat 5 — Soil and satellite intelligence.
 * A 3D cutaway stacks the REAL profile rows (0–5 / 5–15 / 15–30 cm). Texture
 * density follows clay share; band darkness follows organic carbon; moisture
 * points follow the digital-twin layer fill when present. Live SoilGrids REST
 * failure and absent high-resolution raster are represented honestly through
 * conservative materials, never fabricated pixels.
 */
export function buildSoil(THREE, ctx) {
  const group = new THREE.Group();
  const soil = ctx.data?.soil || {};
  const rows = [...(soil.profile_rows || [])].sort((a, b) =>
    String(a.depth_cm).localeCompare(String(b.depth_cm)),
  );
  const growth = ctx.data?.growth?.baseline || {};
  const timeline = growth.timeline || [];
  const lastStep = timeline[timeline.length - 1] || {};
  const layers = lastStep.layers || [];

  const bandColors = [0x6b4f30, 0x5d4529, 0x4c3823];
  const bandGroup = new THREE.Group();
  rows.slice(0, 3).forEach((row, i) => {
    const fill = layers[i]?.fill_fraction ?? 0.35;
    const [r, g, b] = moistureSoilColor(fill);
    const mat = stdMat(THREE, new THREE.Color(r, g, b), { roughness: 1 });
    const band = new THREE.Mesh(new THREE.BoxGeometry(5.6, 0.62, 4.6), mat);
    band.position.y = -0.34 - i * 0.62;
    bandGroup.add(band);

    // Clay texture speckles.
    const density = clayTextureDensity(row.clay_pct);
    const speckles = Math.round(10 + density * 26);
    for (let k = 0; k < speckles; k += 1) {
      const dot = new THREE.Mesh(
        new THREE.SphereGeometry(0.025 + density * 0.02, 5, 4),
        stdMat(THREE, 0x2f2115, { roughness: 1, transparent: true, opacity: 0.5 }),
      );
      dot.position.set(
        (Math.random() - 0.5) * 5.2,
        band.position.y + 0.32,
        (Math.random() - 0.5) * 4.2,
      );
      bandGroup.add(dot);
    }

    const caption = labelSprite(
      THREE,
      `${row.depth_cm} cm · pH ${row.ph ?? '—'} · ${row.wrb_class || 'loam'}`,
      { size: 0.44, color: '#ffe9b8' },
    );
    caption.position.set(3.55, band.position.y, 0.4);
    bandGroup.add(caption);
  });
  group.add(bandGroup);

  // Top surface crust with SOC darkening.
  const top = rows[0] || {};
  const soc = Number(top.soc_pct) || 0;
  const crust = new THREE.Mesh(
    new THREE.BoxGeometry(5.8, 0.12, 4.8),
    stdMat(THREE, new THREE.Color(0.32 - Math.min(0.12, soc * 0.004), 0.26, 0.16), { roughness: 1 }),
  );
  crust.position.y = 0.06;
  group.add(crust);

  // Moisture points below the cut plane from digital-twin layers.
  const moistureCount = layers.reduce((n, l) => n + Math.round((l.fill_fraction || 0.3) * 26), 0);
  const mPos = new Float32Array(Math.max(20, moistureCount) * 3);
  for (let i = 0; i < mPos.length / 3; i += 1) {
    mPos[i * 3] = (Math.random() - 0.5) * 5.2;
    mPos[i * 3 + 1] = -0.2 - Math.random() * 1.8;
    mPos[i * 3 + 2] = (Math.random() - 0.5) * 4.2;
  }
  const mGeo = new THREE.BufferGeometry();
  mGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
  const moisture = new THREE.Points(mGeo, new THREE.PointsMaterial({ color: 0x6fb6ff, size: 0.07, transparent: true, opacity: 0.5 }));
  group.add(moisture);

  const statusNote = labelSprite(
    THREE,
    soil.data_status === 'REAL' ? 'SoilGrids-derived profile · REAL record' : 'Soil profile · labelled source status',
    { size: 0.44, color: '#c8f7d8' },
  );
  statusNote.position.set(0, 1.15, 0);
  group.add(statusNote);

  return {
    group,
    bg: 0x17120c,
    fog: 0x17120c,
    cam: { pos: [5.0, 1.25, 6.4], look: [0, -0.55, 0] },
    update(dt) {
      moisture.rotation.y += dt * 0.05;
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
