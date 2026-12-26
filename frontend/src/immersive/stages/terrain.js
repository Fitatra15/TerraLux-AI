import { stdMat, labelSprite, groundPlane, noise2, cloudSprite, disposeGroup } from '../helpers';

/**
 * Stage 2 — Satellite intelligence (parcel scale).
 * Procedural Luxembourg terrain with six agricultural parcels, field-boundary
 * frames and a selected demonstration parcel. Soil evidence underneath is
 * REAL (SoilGrids); the visual fields are SIMULATED schematic geometry.
 */
export function buildTerrain(THREE, { data }) {
  const group = new THREE.Group();
  group.position.x = 2.0; // keep subjects clear of the auth panel on desktop

  const ground = groundPlane(THREE, 46, 0x33502a, {
    segmentsX: 56,
    segmentsZ: 56,
    heightFunc: (x, z) => noise2(x * 0.18, z * 0.18) * 1.1,
  });
  group.add(ground);

  // Six schematic parcels on a gentle field grid.
  const layout = [
    [-7.5, -5.5, 6.2, 4.6, 0x4d7a35], [-0.5, -5.5, 6.2, 4.6, 0x678a3a],
    [6.5, -5.5, 6.2, 4.6, 0x8a7f38], [-7.5, 1.8, 6.2, 4.6, 0x3f6d33],
    [-0.5, 1.8, 6.2, 4.6, 0x58863c], [6.5, 1.8, 6.2, 4.6, 0x7c7334],
  ];
  const frames = [];
  layout.forEach(([x, z, w, d, color], i) => {
    const plot = new THREE.Mesh(new THREE.BoxGeometry(w, 0.45, d), stdMat(THREE, color, { roughness: 1 }));
    plot.position.set(x, 0.34 + noise2(x * 0.18, z * 0.18) * 0.8, z);
    plot.userData.parcelIndex = i;
    group.add(plot);

    const edges = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(w, 0.46, d)),
      new THREE.LineBasicMaterial({ color: i === 4 ? 0x9fffd2 : 0xd8e6c8, transparent: true, opacity: i === 4 ? 0.95 : 0.35 }),
    );
    edges.position.copy(plot.position);
    edges.userData.plot = plot;
    group.add(edges);
    frames.push(edges);
  });

  // Selected parcel label (Esch-sur-Alzette demo parcel).
  const sel = layout[4];
  const soilStatus = data?.soil?.data_status || 'UNAVAILABLE';
  const label = labelSprite(THREE, `Selected parcel · soil ${soilStatus} (SoilGrids profile)`, { size: 0.8 });
  label.position.set(sel[0], 2.3, sel[1]);
  group.add(label);

  const soilRows = data?.soil?.profile_rows || [];
  if (soilRows.length) {
    const top = soilRows[0];
    const soilLabel = labelSprite(
      THREE,
      `Topsoil ${top.depth_cm || 'surface'} · pH ${top.ph ?? '—'} · ${top.wrb_class || 'loam'}`,
      { size: 0.62, color: '#ffe9b8' },
    );
    soilLabel.position.set(sel[0] - 2.6, 1.25, sel[1] + 2.4);
    group.add(soilLabel);
  }

  // Drifting schematic cloud cover over the terrain.
  const clouds = new THREE.Group();
  for (let i = 0; i < 5; i += 1) {
    const puff = cloudSprite(THREE, 0.34);
    puff.position.set(-18 + i * 8.5, 6.6 + Math.random() * 1.4, -9 + (i % 3) * 7);
    clouds.add(puff);
  }
  group.add(clouds);

  let t = 0;
  return {
    group,
    cam: { pos: [15, 11.5, 16], look: [2.0, 0.4, -1], min: 5, max: 46 },
    update(dt, active) {
      t += dt;
      if (active) {
        clouds.children.forEach((c, i) => {
          c.position.x += dt * (0.25 + i * 0.04);
          if (c.position.x > 22) c.position.x = -22;
        });
        const f = frames[4];
        if (f) f.material.opacity = 0.65 + Math.sin(t * 3) * 0.3;
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
