import React, { useEffect, useRef, useState } from 'react';
import { Play, Pause, Waves, Sparkles } from 'lucide-react';
import { loadThree, webGLAvailable, disposeScene } from './loadThree';
import { getMotionPrefs, setMotionPrefs, subscribeMotionPrefs, motionActive } from './motionPrefs';

/**
 * Pre-login cinematic 3D universe: procedural star field + rotating stylized Earth.
 * Honesty: this is an illustrative Three.js scene, never labelled as satellite data.
 * Procedural texture (no external imagery) keeps the scene offline and licence-clean.
 */

function makeEarthTexture(THREE) {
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

  // Deterministic pseudo-random continents (stylized, not real coastlines).
  let seed = 42;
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

  // Polar ice caps
  ctx.fillStyle = 'rgba(230,244,250,0.85)';
  ctx.fillRect(0, 0, 1024, 26);
  ctx.fillRect(0, 486, 1024, 26);

  // Graticule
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

const CAM_VIEWS = {
  idle: { pos: [0, 6, 15], look: [0, -3.2, 0] },
  flying: { pos: [0, 4.2, 10], look: [0, -3.6, 0] },
  arrived: { pos: [0, 3.4, 9], look: [0, -3.8, 0] },
};

export default function UniverseScene({ showControls = true, className = '' }) {
  const mountRef = useRef(null);
  const rendererRef = useRef(null);
  const journeyRef = useRef('idle');
  const startedRef = useRef(false);
  const [journey, setJourney] = useState('idle');
  const [failed, setFailed] = useState(false);
  const [prefs, setPrefs] = useState(getMotionPrefs());
  const prefsRef = useRef(prefs);

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  useEffect(() => { prefsRef.current = prefs; }, [prefs]);

  // Cinematic idle -> flying -> arrived camera journey starts once, shortly after mount.
  useEffect(() => {
    if (startedRef.current) return undefined;
    startedRef.current = true;
    const timer = window.setTimeout(() => {
      journeyRef.current = 'flying';
      setJourney('flying');
      window.setTimeout(() => {
        journeyRef.current = 'arrived';
        setJourney('arrived');
      }, 2600);
    }, 1200);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let cleaned = false;
    let rafId = null;
    let renderer = null;
    let earth = null;
    let clouds = null;
    let azimuth = 0;

    if (!webGLAvailable()) {
      setFailed(true);
      return undefined;
    }

    loadThree()
      .then((THREE) => {
        if (cleaned || !mountRef.current) return;
        const mount = mountRef.current;
        const scene = new THREE.Scene();
        scene.background = new THREE.Color(0x02070c);
        const camera = new THREE.PerspectiveCamera(55, mount.clientWidth / mount.clientHeight, 0.1, 500);
        camera.position.set(...CAM_VIEWS.idle.pos);

        renderer = new THREE.WebGLRenderer({ antialias: !prefs.lightweight, powerPreference: 'low-power' });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, prefs.lightweight ? 1 : 1.8));
        renderer.setSize(mount.clientWidth, mount.clientHeight);
        mount.appendChild(renderer.domElement);
        rendererRef.current = renderer;

        // Star field (two point clouds: white stars + faint galactic dust)
        const starCount = prefs.lightweight ? 700 : 2200;
        const positions = new Float32Array(starCount * 3);
        for (let i = 0; i < starCount; i += 1) {
          const r = 70 + Math.random() * 130;
          const theta = Math.random() * Math.PI * 2;
          const phi = Math.acos(2 * Math.random() - 1);
          positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
          positions[i * 3 + 1] = r * Math.cos(phi) * 0.7;
          positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
        }
        const starGeo = new THREE.BufferGeometry();
        starGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
        const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xcfe8ff, size: 0.55, sizeAttenuation: true }));
        scene.add(stars);

        const dustCount = prefs.lightweight ? 120 : 420;
        const dustPos = new Float32Array(dustCount * 3);
        for (let i = 0; i < dustCount; i += 1) {
          dustPos[i * 3] = (Math.random() - 0.5) * 220;
          dustPos[i * 3 + 1] = (Math.random() - 0.5) * 40;
          dustPos[i * 3 + 2] = (Math.random() - 0.5) * 220;
        }
        const dustGeo = new THREE.BufferGeometry();
        dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPos, 3));
        const dust = new THREE.Points(dustGeo, new THREE.PointsMaterial({ color: 0x6ee7b7, size: 0.4, transparent: true, opacity: 0.35 }));
        scene.add(dust);

        // Earth
        const earthTexture = makeEarthTexture(THREE);
        earth = new THREE.Mesh(
          new THREE.SphereGeometry(5.2, 64, 40),
          new THREE.MeshStandardMaterial({ map: earthTexture, roughness: 0.85, metalness: 0.0, emissive: 0x0d3550, emissiveIntensity: 0.55 }),
        );
        earth.position.y = -5.4;
        scene.add(earth);

        clouds = new THREE.Mesh(
          new THREE.SphereGeometry(5.28, 40, 28),
          new THREE.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: 0.13, depthWrite: false }),
        );
        clouds.position.y = -5.4;
        scene.add(clouds);

        const atmosphere = new THREE.Mesh(
          new THREE.SphereGeometry(5.72, 64, 40),
          new THREE.MeshBasicMaterial({
            color: 0x4fb6e6,
            transparent: true,
            opacity: 0.28,
            side: THREE.BackSide,
            blending: THREE.AdditiveBlending,
            depthWrite: false,
          }),
        );
        atmosphere.position.y = -5.4;
        scene.add(atmosphere);

        scene.add(new THREE.AmbientLight(0x9fc8e8, 0.75));
        const sun = new THREE.DirectionalLight(0xffffff, 1.55);
        sun.position.set(5, 3, 6);
        scene.add(sun);

        const target = new THREE.Vector3();
        const desired = new THREE.Vector3();

        const resize = () => {
          if (!mount || !renderer) return;
          camera.aspect = mount.clientWidth / mount.clientHeight;
          camera.updateProjectionMatrix();
          renderer.setSize(mount.clientWidth, mount.clientHeight);
        };
        const observer = new ResizeObserver(resize);
        observer.observe(mount);

        const animate = () => {
          rafId = requestAnimationFrame(animate);
          const active = motionActive(prefsRef.current);
          if (active) {
            earth.rotation.y += 0.0006;
            clouds.rotation.y += 0.00085;
            if (journeyRef.current === 'arrived') azimuth += 0.0009;
          }
          const view = CAM_VIEWS[journeyRef.current] || CAM_VIEWS.idle;
          desired.set(...view.pos);
          if (journeyRef.current === 'arrived') {
            desired.x = Math.sin(azimuth) * 4.9;
            desired.z = Math.cos(azimuth) * 4.9;
          }
          camera.position.lerp(desired, 0.035);
          target.set(...view.look);
          camera.lookAt(target);
          renderer.render(scene, camera);
        };
        animate();

        renderer.__cleanup = () => {
          observer.disconnect();
          cancelAnimationFrame(rafId);
          disposeScene(renderer, scene);
        };
      })
      .catch(() => setFailed(true));

    return () => {
      cleaned = true;
      if (rendererRef.current?.__cleanup) rendererRef.current.__cleanup();
      if (rendererRef.current?.domElement?.parentNode === mountRef.current) {
        mountRef.current.removeChild(rendererRef.current.domElement);
      }
      rendererRef.current = null;
    };
    // Rebuild on lightweight toggle to change LOD counts/antialias.
  }, [prefs.lightweight]);

  const beginJourney = () => {
    journeyRef.current = 'flying';
    setJourney('flying');
    window.setTimeout(() => {
      journeyRef.current = 'arrived';
      setJourney('arrived');
    }, 2600);
  };

  const toggleAnimations = () => setMotionPrefs({ animations: !prefs.animations });
  const toggleReduced = () => setMotionPrefs({ reducedMotion: !prefs.reducedMotion });
  const toggleLightweight = () => setMotionPrefs({ lightweight: !prefs.lightweight });

  return (
    <div className={`relative overflow-hidden w-full h-full min-h-[420px] ${className}`} data-testid="universe-scene">
      <div ref={mountRef} className="absolute inset-0" aria-label="Illustrative 3D Earth scene" />
      {failed && (
        <div className="absolute inset-0 flex items-center justify-center bg-[#02070c]">
          <div className="text-center space-y-2 p-6">
            <div className="text-5xl">🌍</div>
            <p className="text-xs font-mono text-slate-400">WebGL 3D preview unavailable in this browser.</p>
            <p className="text-[10px] font-mono text-slate-500">Scientific data layers remain available in the dashboard.</p>
          </div>
        </div>
      )}

      {showControls && !failed && (
        <div className="absolute top-3 right-3 z-10 flex flex-col gap-2">
          {journey === 'idle' && (
            <button
              onClick={beginJourney}
              className="px-3 py-2 rounded-full bg-emerald-400/90 text-black text-[11px] font-mono font-bold flex items-center gap-1.5 hover:bg-emerald-300 transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" /> Begin space-to-Earth journey
            </button>
          )}
          <button
            onClick={toggleAnimations}
            className="px-3 py-1.5 rounded-full bg-white/10 border border-white/20 text-slate-200 text-[10px] font-mono flex items-center gap-1.5 hover:bg-white/20 transition-colors"
          >
            {prefs.animations ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            {prefs.animations ? 'Pause motion' : 'Play motion'}
          </button>
          <button
            onClick={toggleReduced}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.reducedMotion ? 'bg-amber-400/20 border-amber-300/40 text-amber-200' : 'bg-white/10 border-white/20 text-slate-200'}`}
          >
            <Waves className="w-3 h-3 inline mr-1" /> Reduce motion: {prefs.reducedMotion ? 'On' : 'Off'}
          </button>
          <button
            onClick={toggleLightweight}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.lightweight ? 'bg-cyan-400/20 border-cyan-300/40 text-cyan-200' : 'bg-white/10 border-white/20 text-slate-200'}`}
          >
            Lightweight mode: {prefs.lightweight ? 'On' : 'Off'}
          </button>
        </div>
      )}

      <div className="absolute bottom-3 left-3 z-10 max-w-xs px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-[10px] font-mono text-slate-300">
        Illustrative 3D environment only — not a scientific observation or satellite photograph.
      </div>
    </div>
  );
}
