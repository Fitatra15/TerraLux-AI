import { groundPlane, createSkyDome, cloudSprite, glowSprite, disposeGroup } from './common';
import {
  humidityToCloudOpacity, rainToParticleCount, windToSway,
  temperatureToLightWarmth, wettestForecastDay,
} from '../mappings';
import { createGrassTufts } from '../three/crops.js';
import { createTree } from '../three/structures.js';

/**
 * Beat 4 — Real weather and climate visualization.
 * NASA POWER reference climatology (REAL) sets the moisture baseline; live
 * Open-Meteo current/forecast drive rain density, wind drift and light warmth
 * when REAL. When the live feed is UNAVAILABLE the scene keeps conservative
 * reference values and never invents a storm.
 */
export function buildWeather(THREE, ctx) {
  const group = new THREE.Group();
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
  const clouds = new THREE.Group();
  for (let i = 0; i < 9; i += 1) {
    const puff = cloudSprite(THREE, cloudOpacity * (0.6 + (i % 3) * 0.16), cloudOpacity > 0.55 ? 1 : 0);
    puff.scale.set(13 + (i % 3) * 3, 5.2, 1);
    puff.position.set(-24 + i * 6.2, 9.2 + (i % 4) * 1.3, -13 + (i % 4) * 6.5);
    clouds.add(puff);
  }
  group.add(clouds);

  // Rain as slanted streak segments; density follows rainfall.
  const wettest = wettestForecastDay(forecast);
  const forecastRain = Number(wettest?.rain_mm) || 0;
  const referenceMonthlyRain = (Number(reference.total_rain_mm) || 638) / 12;
  const rainMm = forecastRain > 0 ? forecastRain : referenceMonthlyRain;
  const rainTarget = rainToParticleCount(rainMm);
  const rainMax = 420;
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
  const tufts = createGrassTufts(THREE, { count: 360, area: { x: 40, z: 30 }, seed: 19 });
  group.add(tufts.group);

  const leafCount = 46;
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
      clouds.children.forEach((c, i) => {
        c.position.x += dt * (0.14 + i * 0.025 + sway * 0.22);
        if (c.position.x > 28) c.position.x = -28;
      });
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
