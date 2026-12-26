import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { motionActive } from '../three/motionPrefs';
import { buildEarth } from './stages/earth';
import { buildTerrain } from './stages/terrain';
import { buildClimate } from './stages/climate';
import { buildCrops } from './stages/crops';
import { buildFarm } from './stages/farm';
import { buildGrowth } from './stages/growth';
import { buildMarket } from './stages/market';

const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

/**
 * Single renderer / camera serving all seven stages. Stage groups toggle
 * visibility; the camera flies between per-stage keyframes, then hands control
 * back to orbit/zoom. Motion preferences freeze animation time but keep camera
 * interaction available.
 */
export function createEngine(THREE, mount, opts = {}) {
  const { data = {}, readPrefs = () => ({}), onStage } = opts;
  const engineState = {};

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02060d);
  scene.fog = new THREE.FogExp2(0x02060d, 0.011);

  const camera = new THREE.PerspectiveCamera(55, mount.clientWidth / mount.clientHeight, 0.1, 500);
  const prefs = readPrefs();
  const renderer = new THREE.WebGLRenderer({ antialias: !prefs.lightweight, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, prefs.lightweight ? 1 : 1.8));
  renderer.setSize(mount.clientWidth, mount.clientHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  mount.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0x8fb8d8, 0.34));
  scene.add(new THREE.HemisphereLight(0x9fd8ff, 0x0a140c, 0.42));
  const key = new THREE.DirectionalLight(0xfff2dc, 2.2);
  key.position.set(10, 14, 8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x3f7d9c, 0.5);
  fill.position.set(-8, 4, -6);
  scene.add(fill);

  const builders = [buildEarth, buildTerrain, buildClimate, buildCrops, buildFarm, buildGrowth, buildMarket];
  const stages = builders.map((build) => {
    const stage = build(THREE, { data, engineState });
    stage.group.visible = false;
    scene.add(stage.group);
    return stage;
  });

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.maxPolarAngle = Math.PI * 0.495;

  let current = -1;
  let flight = null;
  let raf = 0;
  const clock = new THREE.Clock();

  function applyCamera(stage, instant) {
    const cam = stage.cam;
    const p1 = new THREE.Vector3(...cam.pos);
    const l1 = new THREE.Vector3(...cam.look);
    controls.minDistance = cam.min ?? 3;
    controls.maxDistance = cam.max ?? 40;
    if (instant) {
      camera.position.copy(p1);
      controls.target.copy(l1);
      controls.update();
      return;
    }
    flight = {
      p0: camera.position.clone(),
      l0: controls.target.clone(),
      p1,
      l1,
      t: 0,
      dur: 1.5,
    };
    controls.enabled = false;
  }

  function setStage(i, instant = false) {
    current = i;
    stages.forEach((stage, k) => { stage.group.visible = k === i; });
    applyCamera(stages[i], instant);
    onStage?.(i);
  }

  function setState(key, value) {
    stages[current]?.setState?.(key, value);
  }

  function tick() {
    raf = requestAnimationFrame(tick);
    const dt = Math.min(clock.getDelta(), 0.05);
    const active = motionActive(readPrefs());

    if (flight) {
      flight.t += dt / flight.dur;
      const e = easeInOutCubic(Math.min(1, flight.t));
      camera.position.lerpVectors(flight.p0, flight.p1, e);
      controls.target.lerpVectors(flight.l0, flight.l1, e);
      if (flight.t >= 1) {
        flight = null;
        controls.enabled = true;
      }
    }

    const stage = stages[current];
    if (stage) stage.update?.(active ? dt : 0, active, engineState);
    controls.update();
    renderer.render(scene, camera);
  }
  tick();

  const resize = () => {
    if (!mount.clientWidth || !mount.clientHeight) return;
    camera.aspect = mount.clientWidth / mount.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(mount.clientWidth, mount.clientHeight);
  };
  const observer = new ResizeObserver(resize);
  observer.observe(mount);

  return {
    setStage,
    setState,
    dispose() {
      cancelAnimationFrame(raf);
      observer.disconnect();
      controls.dispose();
      stages.forEach((stage) => stage.dispose?.());
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement);
    },
  };
}
