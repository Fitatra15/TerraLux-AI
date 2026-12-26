import { createEarthSystem, createStarfield, disposeEarthObject } from '../three/earthAssets';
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
 * Single-renderer automatic film engine.
 *
 * One WebGL context, one camera, lazy per-beat groups, internal camera flights
 * and an rAF loop driven by the director timeline. There are no orbit controls,
 * no playback controls and no public state setters for pacing.
 */
export function createFilmEngine(THREE, mount, opts = {}) {
  const onBeat = opts.onBeat || (() => {});
  let film = opts.film || null;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02060d);
  scene.fog = new THREE.FogExp2(0x02060d, 0.0085);

  const camera = new THREE.PerspectiveCamera(55, mount.clientWidth / Math.max(1, mount.clientHeight), 0.1, 600);
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));
  renderer.setSize(mount.clientWidth, mount.clientHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  mount.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0x8fb8d8, 0.36));
  scene.add(new THREE.HemisphereLight(0x9fd8ff, 0x0a140c, 0.44));
  const key = new THREE.DirectionalLight(0xfff2dc, 2.2);
  key.position.set(10, 14, 8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x3f7d9c, 0.5);
  fill.position.set(-8, 4, -6);
  scene.add(fill);

  // Shared planetary assets; built once and owned by the engine.
  const shared = {
    earth: createEarthSystem(THREE, { radius: 3, lightweight: false }),
    stars: createStarfield(THREE, { lightweight: false }),
  };

  let timeline = buildTimeline(film?.scenes);
  const instances = {};
  let current = -1;
  let flight = null;
  let raf = 0;
  let elapsed = 0;
  const clock = new THREE.Clock();
  const lookTarget = new THREE.Vector3(0, 0, 0);

  const slices = () => film?.slices || {};
  const buildContext = (key) => ({ film, data: slices(), shared, scene });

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
      if (key === 'planet') visible = i <= 2;
      if (key === 'approach') visible = i === 1 || i === 2;
      item.group.visible = visible;
    });
    if (inst) applyCamera(inst, instant);
    current = i;
    onBeat(i);
  }

  function tick() {
    raf = requestAnimationFrame(tick);
    const dt = Math.min(clock.getDelta(), 0.05);
    elapsed += dt;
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
    if (inst) inst.update(dt, { progress: loc.progress, data: slices(), camera });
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
      Object.values(instances).forEach((inst) => {
        inst.dispose?.();
        scene.remove(inst.group);
      });
      Object.keys(instances).forEach((k) => delete instances[k]);
      timeline = buildTimeline(nextFilm?.scenes);
      film = nextFilm;
      current = -1;
      flight = null;
      setBeat(0, true);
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
