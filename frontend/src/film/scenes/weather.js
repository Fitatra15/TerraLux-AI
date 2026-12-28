import { groundPlane, createSkyDome, cloudSprite, glowSprite, disposeGroup } from './common';
import {
  humidityToCloudOpacity, rainToParticleCount, windToSway,
  temperatureToLightWarmth, wettestForecastDay,
} from '../mappings';
import { createGrassTufts } from '../three/crops.js';
import { createTree } from '../three/structures.js';

/** Procedural streak texture for the distant rain curtain (illustrative, SIMULATED). */
function makeRainCurtainTexture(THREE) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, 256, 256);
  for (let i = 0; i < 90; i += 1) {
    const x = Math.random() * 256;
    const len = 28 + Math.random() * 70;
    ctx.strokeStyle = `rgba(178,214,244,${0.05 + Math.random() * 0.12})`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, Math.random() * 256);
    ctx.lineTo(x - 3, Math.random() * 256 + len);
    ctx.stroke();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(4, 1);
  return texture;
}

/**
 * Beat 4 — Real weather and climate visualization.
 * NASA POWER reference climatology (REAL) sets the moisture baseline; live
 * Open-Meteo current/forecast drive rain density, wind drift and light warmth
 * when REAL. When the live feed is UNAVAILABLE the scene keeps conservative
 * reference values and never invents a storm.
 */
export function buildWeather(THREE, ctx) {
  const group = new THREE.Group();
  const lightweight = Boolean(ctx.lightweight);
  const climate = ctx.data?.climate || {};
  const current = climate.current || {};
  const forecast = climate.forecast_days || [];
  const reference = climate.reference_12m || {};

  group.add(createSkyDome(THREE, { top: 0x2a3d4d, horizon: 0x6d7f86 }));

  const ground = groundPlane(THREE, 46, 0x4a6a3a, { segmentsX: 40, segmentsZ: 40, dry: 0.25 });
  group.add(ground);

  // Sun glow tinted by current/reference warmth.
  const currentTemp = current.temperature_2m ?? current.temperature_c;
  const warmth = temperatureToLightWarmth(currentTemp ?? reference.mean_temperature_c);
  const sunColor = warmth >= 0 ? 0xffe0a0 : 0xbcd6f0;
  const sun = glowSprite(THREE, sunColor, 7.5, 0.75);
  sun.position.set(-10, 10.5, 4);
  group.add(sun);

  // Layered cloud deck; humidity reference controls opacity and darkness.
  const cloudOpacity = humidityToCloudOpacity(reference.mean_relative_humidity_pct);
  const cloudCount = lightweight ? 6 : 9;
  const clouds = new THREE.Group();
  for (let i = 0; i < cloudCount; i += 1) {
    const puff = cloudSprite(THREE, cloudOpacity * (0.6 + (i % 3) * 0.16), cloudOpacity > 0.55 ? 1 : 0);
    puff.scale.set(13 + (i % 3) * 3, 5.2, 1);
    puff.position.set(-24 + i * 6.2, 9.2 + (i % 4) * 1.3, -13 + (i % 4) * 6.5);
    clouds.add(puff);
  }
  group.add(clouds);

  // Distant rain curtain: translucent streak wall behind the field when the
  // reference forecast carries meaningful rain density.
  const curtain = new THREE.Group();
  const curtainTex = makeRainCurtainTexture(THREE);
  const curtainMat = new THREE.MeshBasicMaterial({
    map: curtainTex, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide, fog: true,
  });
  for (let i = 0; i < 2; i += 1) {
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(34, 9), curtainMat);
    panel.position.set(i * 4 - 2, 5.4, -14 - i * 4);
    panel.rotation.y = i === 0 ? 0.12 : -0.1;
    curtain.add(panel);
  }
  group.add(curtain);

  // Low drifting mist near the soil when humidity is high.
  const mist = new THREE.Group();
  for (let i = 0; i < (lightweight ? 3 : 5); i += 1) {
    const puff = cloudSprite(THREE, 0.1, 0);
    puff.scale.set(8 + i, 1.8, 1);
    puff.position.set(-16 + i * 7, 0.7 + (i % 2) * 0.5, -4 + (i % 3) * 4);
    mist.add(puff);
  }
  group.add(mist);

  // Rain as slanted streak segments; density follows rainfall.
  const wettest = wettestForecastDay(forecast);
  const forecastRain = Number(wettest?.rain_mm) || 0;
  const referenceMonthlyRain = (Number(reference.total_rain_mm) || 638) / 12;
  const rainMm = forecastRain > 0 ? forecastRain : referenceMonthlyRain;
  const rainTarget = rainToParticleCount(rainMm);
  const rainMax = lightweight ? 260 : 420;
  const rainPos = new Float32Array(rainMax * 6);
  const rainVel = new Float32Array(rainMax);
  const windKmh = Number(wettest?.wind_max_kmh) || 9;
  const sway = windToSway(windKmh);
  const slant = 0.14 + sway * 0.32;
  for (let i = 0; i < rainMax; i += 1) {
    const x = (Math.random() - 0.5) * 36;
    const y = Math.random() * 13;
    const z = (Math.random() - 0.5) * 32;
    rainPos[i * 6] = x;
    rainPos[i * 6 + 1] = y;
    rainPos[i * 6 + 2] = z;
    rainPos[i * 6 + 3] = x + slant * 0.5;
    rainPos[i * 6 + 4] = y - 0.55;
    rainPos[i * 6 + 5] = z;
    rainVel[i] = 6.5 + Math.random() * 4.5;
  }
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3));
  rainGeo.setDrawRange(0, rainTarget * 2);
  const rain = new THREE.LineSegments(
    rainGeo,
    new THREE.LineBasicMaterial({ color: 0xa8d4ff, transparent: true, opacity: 0.55 }),
  );
  group.add(rain);

  // Wind-driven grass and drifting leaves.
  const tufts = createGrassTufts(THREE, { count: lightweight ? 220 : 360, area: { x: 40, z: 30 }, seed: 19 });
  group.add(tufts.group);

  const leafCount = lightweight ? 28 : 46;
  const leafPos = new Float32Array(leafCount * 3);
  for (let i = 0; i < leafCount; i += 1) {
    leafPos[i * 3] = (Math.random() - 0.5) * 36;
    leafPos[i * 3 + 1] = 0.4 + Math.random() * 3.4;
    leafPos[i * 3 + 2] = (Math.random() - 0.5) * 30;
  }
  const leafGeo = new THREE.BufferGeometry();
  leafGeo.setAttribute('position', new THREE.BufferAttribute(leafPos, 3));
  const leaves = new THREE.Points(leafGeo, new THREE.PointsMaterial({ color: 0x9fc86a, size: 0.09, transparent: true, opacity: 0.7 }));
  group.add(leaves);

  // Tree line on the horizon.
  for (let i = 0; i < 10; i += 1) {
    const tree = createTree(THREE, 0.7 + (i % 3) * 0.18, i + 40);
    tree.group.position.set(-24 + i * 5.2, 0, -16 + (i % 2) * 2.4);
    group.add(tree.group);
  }

  // Soil moisture tint from climatology rainfall.
  const dryColor = new THREE.Color(0x8a7444);
  const wetColor = new THREE.Color(0x4a6a3a);
  const wetness = Math.min(1, Math.max(0, rainMm / 30));
  ground.material.color.lerpColors(dryColor, wetColor, wetness);

  let t = 0;
  return {
    group,
    bg: 0x2a3d4d,
    fog: 0x2a3d4d,
    cam: { pos: [2.5, 9.2, 17.5], look: [0, 0.8, 0] },
    update(dt) {
      t += dt;
      const attr = rainGeo.attributes.position;
      const count = rainGeo.drawRange.count;
      for (let i = 0; i < count / 2; i += 1) {
        let y = attr.getY(i * 2) - rainVel[i] * dt;
        if (y < 0.15) {
          y = 12.5 + Math.random() * 1.5;
          const x = (Math.random() - 0.5) * 36;
          const z = (Math.random() - 0.5) * 32;
          attr.setXYZ(i * 2, x, y, z);
          attr.setXYZ(i * 2 + 1, x + slant * 0.5, y - 0.55, z);
          continue;
        }
        attr.setY(i * 2, y);
        attr.setY(i * 2 + 1, y - 0.55);
        attr.setX(i * 2, attr.getX(i * 2) + sway * dt * 0.8);
        attr.setX(i * 2 + 1, attr.getX(i * 2 + 1) + sway * dt * 0.8);
      }
      attr.needsUpdate = true;

      const la = leafGeo.attributes.position;
      for (let i = 0; i < leafCount; i += 1) {
        la.setX(i, la.getX(i) + (0.5 + sway * 1.6) * dt);
        la.setY(i, la.getY(i) + Math.sin(t * 3 + i) * dt * 0.22);
        if (la.getX(i) > 19) la.setX(i, -19);
      }
      la.needsUpdate = true;

      tufts.update(t, sway);
      curtainMat.opacity = Math.min(0.55, (rainTarget / rainMax) * 0.6) * (0.78 + Math.sin(t * 0.6) * 0.12);
      mist.children.forEach((c, i) => {
        c.position.x += dt * (0.1 + i * 0.045);
        if (c.position.x > 20) c.position.x = -20;
      });
      clouds.children.forEach((c, i) => {
        c.position.x += dt * (0.14 + i * 0.025 + sway * 0.22);
        if (c.position.x > 28) c.position.x = -28;
      });
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
