import { createEarthSystem, createStarfield, disposeEarthObject } from '../three/earthAssets';
import { createTerrainAsset } from './three/terrain';
import { buildTimeline, locateBeat, TRANSITION_S } from './director';
import { buildPlanet } from './scenes/planet';
import { buildApproach } from './scenes/approach';
import { buildParcel } from './scenes/parcel';
import { buildWeather } from './scenes/weather';
import { buildSoil } from './scenes/soil';
import { buildRecommendation } from './scenes/recommendation';
import { buildFarm } from './scenes/farm';
import { buildGrowth } from './scenes/growth';
import { buildHarvest } from './scenes/harvest';
import { buildFinale } from './scenes/finale';

const BUILDERS = {
  planet: buildPlanet,
  approach: buildApproach,
  parcel: buildParcel,
  weather: buildWeather,
  soil: buildSoil,
  recommendation: buildRecommendation,
  farm: buildFarm,
  growth: buildGrowth,
  harvest: buildHarvest,
  finale: buildFinale,
};

const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

/**
 * Mobile / low-power profile: small screens and weak CPU/memory devices get a
 * lower pixel ratio, smaller shadow map and lighter shared assets; scene
 * builders also receive the flag to trim particle counts. Visual architecture
 * and data-driven behaviour stay identical.
 */
function detectLightweight() {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return false;
  const cores = navigator.hardwareConcurrency || 8;
  const memory = navigator.deviceMemory || 8;
  return cores <= 4 || memory <= 4 || window.innerWidth < 760;
}

/**
 * Single-renderer automatic film engine.
 *
 * One WebGL context, one camera, lazy per-beat groups, internal camera flights
 * and an rAF loop driven by the director timeline. There are no orbit controls,
 * no playback controls and no public state setters for pacing.
 */
export function createFilmEngine(THREE, mount, opts = {}) {
  const onBeat = opts.onBeat || (() => {});
  const film = opts.film || null;
  const lightweight = detectLightweight();

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02060d);
  scene.fog = new THREE.FogExp2(0x02060d, 0.0085);

  const camera = new THREE.PerspectiveCamera(55, mount.clientWidth / Math.max(1, mount.clientHeight), 0.1, 600);
  const renderer = new THREE.WebGLRenderer({ antialias: !lightweight, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, lightweight ? 1.4 : 1.8));
  renderer.setSize(mount.clientWidth, mount.clientHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  mount.appendChild(renderer.domElement);
  if (typeof window !== 'undefined') window.__terraluxWebGL = true;

  scene.add(new THREE.AmbientLight(0x8fb8d8, 0.34));
  scene.add(new THREE.HemisphereLight(0x9fd8ff, 0x1a140c, 0.5));
  const key = new THREE.DirectionalLight(0xfff2dc, 1.95);
  key.position.set(12, 18, 10);
  key.castShadow = true;
  const shadowSize = lightweight ? 512 : 1024;
  key.shadow.mapSize.set(shadowSize, shadowSize);
  key.shadow.camera.left = -24;
  key.shadow.camera.right = 24;
  key.shadow.camera.top = 24;
  key.shadow.camera.bottom = -24;
  key.shadow.camera.near = 2;
  key.shadow.camera.far = 70;
  key.shadow.bias = -0.0004;
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x3f7d9c, 0.55);
  fill.position.set(-10, 6, -8);
  scene.add(fill);

  // Shared planetary assets; built once and owned by the engine.
  const shared = {
    earth: createEarthSystem(THREE, { radius: 3.55, lightweight }),
    stars: createStarfield(THREE, { lightweight }),
    terrain: createTerrainAsset(THREE, 49.4958, 5.9806),
  };

  const state = { film };
  let timeline = buildTimeline(state.film?.scenes);
  const instances = {};
  let current = -1;
  let flight = null;
  let raf = 0;
  // Wall-clock timeline: beat pacing stays exact even if the GPU drops frames.
  const startMs = performance.now();
  let lastMs = startMs;
  const lookTarget = new THREE.Vector3(0, 0, 0);

  const slices = () => state.film?.slices || {};
  const buildContext = (key) => ({ film: state.film, data: slices(), shared, scene, lightweight });

  function ensure(key) {
    if (instances[key]) return instances[key];
    const builder = BUILDERS[key];
    if (!builder) return null;
    const inst = builder(THREE, buildContext(key));
    inst.group.visible = false;
    scene.add(inst.group);
    instances[key] = inst;
    return inst;
  }

  function applyCamera(inst, instant) {
    const cam = inst.cam;
    const p1 = new THREE.Vector3(...cam.pos);
    const l1 = new THREE.Vector3(...cam.look);
    if (instant) {
      camera.position.copy(p1);
      lookTarget.copy(l1);
      camera.lookAt(lookTarget);
      return;
    }
    flight = {
      p0: camera.position.clone(),
      l0: lookTarget.clone(),
      p1,
      l1,
      t: 0,
      dur: TRANSITION_S,
    };
  }

  function setBeat(i, instant = false) {
    const beat = timeline[i];
    if (!beat) return;
    const inst = ensure(beat.key);
    Object.entries(instances).forEach(([key, item]) => {
      let visible = key === beat.key;
      if (key === 'planet') visible = i <= 1;
      if (key === 'approach') visible = i === 1;
      item.group.visible = visible;
    });
    if (inst?.bg) {
      scene.background.set(inst.bg);
      if (inst.fog) scene.fog.color.set(inst.fog);
    }
    if (inst) applyCamera(inst, instant);
    current = i;
    onBeat(i);
  }

  function tick() {
    raf = requestAnimationFrame(tick);
    const nowMs = performance.now();
    const dt = Math.min(0.05, (nowMs - lastMs) / 1000);
    lastMs = nowMs;
    const elapsed = (nowMs - startMs) / 1000;
    const loc = locateBeat(timeline, elapsed);
    if (loc.index !== current) setBeat(loc.index, false);

    if (flight) {
      flight.t += dt / flight.dur;
      const e = easeInOutCubic(Math.min(1, flight.t));
      camera.position.lerpVectors(flight.p0, flight.p1, e);
      lookTarget.lerpVectors(flight.l0, flight.l1, e);
      if (flight.t >= 1) flight = null;
    }

    const inst = instances[timeline[current]?.key];
    if (inst) {
      inst.update(dt, { progress: loc.progress, data: slices(), camera });
      if (typeof inst.driftCamera === 'function') inst.driftCamera(camera, loc.progress, dt, lookTarget);
    }
    camera.lookAt(lookTarget);
    renderer.render(scene, camera);
  }
  tick();
  setBeat(0, true);

  const resize = () => {
    if (!mount.clientWidth || !mount.clientHeight) return;
    const aspect = mount.clientWidth / mount.clientHeight;
    camera.aspect = aspect;
    camera.fov = aspect < 0.75 ? 72 : 55;
    camera.updateProjectionMatrix();
    renderer.setSize(mount.clientWidth, mount.clientHeight);
  };
  const observer = new ResizeObserver(resize);
  observer.observe(mount);

  return {
    setBeat,
    setFilm(nextFilm) {
      state.film = nextFilm;
      timeline = buildTimeline(nextFilm?.scenes);
      const data = slices();
      Object.values(instances).forEach((inst) => {
        if (typeof inst.onData === 'function') inst.onData(data);
      });
    },
    dispose() {
      cancelAnimationFrame(raf);
      observer.disconnect();
      Object.values(instances).forEach((inst) => inst.dispose?.());
      shared.earth.cancelTexture();
      disposeEarthObject(shared.earth.group);
      disposeEarthObject(shared.stars.group);
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement);
    },
  };
}
