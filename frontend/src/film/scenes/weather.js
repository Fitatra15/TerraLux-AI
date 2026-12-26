import { stdMat, groundPlane, cloudSprite, disposeGroup } from './common';
import {
  humidityToCloudOpacity, rainToParticleCount, windToSway,
  temperatureToLightWarmth, wettestForecastDay,
} from '../mappings';

/**
 * Beat 4 — Real weather and climate visualization.
 * Open-Meteo current/forecast values drive rain, wind and light when REAL;
 * NASA POWER 12-month reference (REAL) drives the climatology baseline. Missing
 * live readings leave particles at conservative reference levels — never an
 * invented storm.
 */
export function buildWeather(THREE, ctx) {
  const group = new THREE.Group();
  const climate = ctx.data?.climate || {};
  const current = climate.current || {};
  const forecast = climate.forecast_days || [];
  const reference = climate.reference_12m || {};

  const ground = groundPlane(THREE, 42, 0x4a6a3a, { segmentsX: 32, segmentsZ: 32 });
  group.add(ground);

  // Sun sphere + warmth tint from current temperature (neutral when missing).
  const sun = new THREE.Mesh(new THREE.SphereGeometry(1.35, 20, 14), new THREE.MeshBasicMaterial({ color: 0xffe9b0, transparent: true, opacity: 0.95 }));
  sun.position.set(-9, 10.5, 5);
  group.add(sun);
  const currentTemp = current.temperature_2m ?? current.temperature_c;
  const warmth = temperatureToLightWarmth(currentTemp ?? reference.mean_temperature_c);
  const sunMat = sun.material;
  sunMat.color.setHSL(warmth > 0 ? 0.11 : 0.58, 0.7, warmth > 0 ? 0.72 : 0.62);

  // Cloud deck: humidity reference controls opacity.
  const cloudOpacity = humidityToCloudOpacity(reference.mean_relative_humidity_pct);
  const clouds = new THREE.Group();
  for (let i = 0; i < 7; i += 1) {
    const puff = cloudSprite(THREE, cloudOpacity * (0.7 + (i % 3) * 0.12));
    puff.position.set(-20 + i * 6.4, 8.4 + Math.random() * 2.2, -12 + (i % 4) * 6);
    clouds.add(puff);
  }
  group.add(clouds);

  // Rain particles driven by the wettest forecast day; reference annual rain
  // normalized to a monthly proxy when live forecast is UNAVAILABLE.
  const wettest = wettestForecastDay(forecast);
  const forecastRain = Number(wettest?.rain_mm) || 0;
  const referenceMonthlyRain = (Number(reference.total_rain_mm) || 638) / 12;
  const rainMm = forecastRain > 0 ? forecastRain : referenceMonthlyRain;
  const rainTarget = rainToParticleCount(rainMm);
  const rainMax = 520;
  const rainPos = new Float32Array(rainMax * 3);
  const rainVel = new Float32Array(rainMax);
  for (let i = 0; i < rainMax; i += 1) {
    rainPos[i * 3] = (Math.random() - 0.5) * 34;
    rainPos[i * 3 + 1] = Math.random() * 12;
    rainPos[i * 3 + 2] = (Math.random() - 0.5) * 30;
    rainVel[i] = 5 + Math.random() * 4;
  }
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3));
  const rain = new THREE.Points(rainGeo, new THREE.PointsMaterial({ color: 0x9fd0ff, size: 0.12, transparent: true, opacity: 0.7 }));
  rainGeo.setDrawRange(0, rainTarget);
  group.add(rain);

  // Wind arrows; speed from forecast wind max, otherwise a calm reference.
  const windKmh = Number(wettest?.wind_max_kmh) || 9;
  const sway = windToSway(windKmh);
  const wind = new THREE.Group();
  for (let i = 0; i < 8; i += 1) {
    const arrow = new THREE.Mesh(
      new THREE.ConeGeometry(0.16, 0.7, 8),
      new THREE.MeshBasicMaterial({ color: 0xbfe6ff, transparent: true, opacity: 0.5 }),
    );
    arrow.rotation.z = -Math.PI / 2;
    arrow.position.set(-16 + i * 4.2, 1.6 + (i % 3) * 0.9, -8 + (i % 4) * 4.5);
    arrow.userData.speed = (1.1 + (i % 3) * 0.35) * (0.6 + sway);
    wind.add(arrow);
  }
  group.add(wind);

  // Soil moisture tint from climatology rainfall.
  const dryColor = new THREE.Color(0x8a7444);
  const wetColor = new THREE.Color(0x4a6a3a);
  const wetness = Math.min(1, Math.max(0, rainMm / 30));
  ground.material.color.lerpColors(dryColor, wetColor, wetness);

  let t = 0;
  return {
    group,
    bg: 0x26394a,
    fog: 0x26394a,
    cam: { pos: [2.5, 9.5, 18], look: [0, 0.6, 0] },
    update(dt) {
      t += dt;
      const pos = rain.geometry.attributes.position;
      const count = rainGeo.drawRange.count;
      for (let i = 0; i < count; i += 1) {
        let y = pos.getY(i) - rainVel[i] * dt;
        if (y < 0.1) y = 12;
        pos.setY(i, y);
      }
      pos.needsUpdate = true;
      wind.children.forEach((a) => {
        a.position.x += a.userData.speed * dt;
        if (a.position.x > 18) a.position.x = -18;
      });
      clouds.children.forEach((c, i) => {
        c.position.x += dt * (0.16 + i * 0.03 + sway * 0.2);
        if (c.position.x > 22) c.position.x = -22;
      });
    },
    dispose() { disposeGroup(THREE, group); },
  };
}
