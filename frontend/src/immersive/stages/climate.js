import { stdMat, labelSprite, groundPlane, cloudSprite, disposeGroup } from '../helpers';

/**
 * Stage 3 — Climate intelligence.
 * Sun, cloud deck, rain particles, wind arrows and a soil-moisture ground that
 * shifts between humid and drought scenarios. NASA POWER reference tiles are
 * REAL; live Open-Meteo tiles degrade to explicit UNAVAILABLE when unreachable.
 */
export function buildClimate(THREE, { data, engineState }) {
  const group = new THREE.Group();
  group.position.x = 2.0; // keep subjects clear of the auth panel on desktop
  engineState.drought = engineState.drought ?? false;

  const ground = groundPlane(THREE, 42, 0x4a6a3a, { segmentsX: 32, segmentsZ: 32 });
  group.add(ground);

  // Sun sphere + warm key glow.
  const sun = new THREE.Mesh(
    new THREE.SphereGeometry(1.5, 20, 14),
    new THREE.MeshBasicMaterial({ color: 0xffe9b0 }),
  );
  sun.position.set(-14, 12, -12);
  group.add(sun);

  // Cloud deck.
  const clouds = new THREE.Group();
  for (let i = 0; i < 7; i += 1) {
    const puff = cloudSprite(THREE, 0.4);
    puff.position.set(-20 + i * 6.4, 8.4 + Math.random() * 2.2, -12 + (i % 4) * 6);
    clouds.add(puff);
  }
  group.add(clouds);

  // Rain particles (visible when not drought).
  const rainCount = 360;
  const rainPos = new Float32Array(rainCount * 3);
  const rainVel = new Float32Array(rainCount);
  for (let i = 0; i < rainCount; i += 1) {
    rainPos[i * 3] = (Math.random() - 0.5) * 34;
    rainPos[i * 3 + 1] = Math.random() * 12;
    rainPos[i * 3 + 2] = (Math.random() - 0.5) * 30;
    rainVel[i] = 5 + Math.random() * 4;
  }
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3));
  const rain = new THREE.Points(rainGeo, new THREE.PointsMaterial({ color: 0x9fd0ff, size: 0.12, transparent: true, opacity: 0.7 }));
  group.add(rain);

  // Wind arrows drifting across the field.
  const wind = new THREE.Group();
  for (let i = 0; i < 8; i += 1) {
    const arrow = new THREE.Mesh(
      new THREE.ConeGeometry(0.16, 0.7, 8),
      new THREE.MeshBasicMaterial({ color: 0xbfe6ff, transparent: true, opacity: 0.5 }),
    );
    arrow.rotation.z = -Math.PI / 2;
    arrow.position.set(-16 + i * 4.2, 1.6 + (i % 3) * 0.9, -8 + (i % 4) * 4.5);
    arrow.userData.speed = 1.1 + (i % 3) * 0.35;
    wind.add(arrow);
  }
  group.add(wind);

  // Moisture / drought provenance labels.
  const ref = data?.climate?.reference_12m || {};
  const refLabel = labelSprite(THREE, ref.total_rain_mm ? `NASA POWER REAL · ${Math.round(ref.total_rain_mm)} mm rain / 12 mo` : 'NASA POWER reference · REAL', { size: 0.72 });
  refLabel.position.set(-9, 3.4, 6);
  group.add(refLabel);
  const liveUnavailable = !(data?.climate?.current && Object.keys(data.climate.current).length);
  const liveLabel = labelSprite(THREE, liveUnavailable ? 'Open-Meteo live · UNAVAILABLE in this deployment' : 'Open-Meteo live · REAL', {
    size: 0.66,
    color: liveUnavailable ? '#fcd9a8' : '#c8f7d8',
  });
  liveLabel.position.set(9, 3.4, 6);
  group.add(liveLabel);

  const normalColor = new THREE.Color(0x4a6a3a);
  const droughtColor = new THREE.Color(0x8a7444);

  return {
    group,
    cam: { pos: [2.5, 9.5, 18], look: [2.0, 0.6, 0], min: 5, max: 44 },
    setState(key, value) {
      if (key === 'drought') engineState.drought = value;
    },
    update(dt, active) {
      const target = engineState.drought ? droughtColor : normalColor;
      ground.material.color.lerp(target, Math.min(1, dt * 1.6));
      rain.visible = !engineState.drought;
      if (active) {
        if (!engineState.drought) {
          const pos = rain.geometry.attributes.position;
          for (let i = 0; i < rainCount; i += 1) {
            let y = pos.getY(i) - rainVel[i] * dt;
            if (y < 0.1) y = 12;
            pos.setY(i, y);
          }
          pos.needsUpdate = true;
        }
        wind.children.forEach((a) => {
          a.position.x += a.userData.speed * dt;
          if (a.position.x > 18) a.position.x = -18;
        });
        clouds.children.forEach((c, i) => {
          c.position.x += dt * (0.18 + i * 0.03);
          if (c.position.x > 22) c.position.x = -22;
        });
      }
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
