import React, { useEffect, useRef, useState } from 'react';
import { Play, Pause, Waves, Sparkles, Satellite } from 'lucide-react';
import { loadThree, webGLAvailable } from './loadThree';
import { createEarthSystem, createStarfield, disposeEarthObject } from './earthAssets';
import { getMotionPrefs, setMotionPrefs, subscribeMotionPrefs, motionActive } from './motionPrefs';

/**
 * Pre-login cinematic space experience.
 * Honesty label: illustrative render only — never a live satellite observation.
 * Remote public imagery loads when network permits; a procedural fallback takes
 * over otherwise and the texture status badge reports which path was used.
 */

const CAM_VIEWS = {
  idle: { pos: [0, 6.5, 30], look: [0, 0, 0] },
  flying: { pos: [0, 3.8, 16], look: [0, 0, 0] },
  arrived: { pos: [0, 2.6, 9.2], look: [0, 0, 0] },
};

export default function UniverseScene({ showControls = true, className = '' }) {
  const mountRef = useRef(null);
  const rendererRef = useRef(null);
  const journeyRef = useRef('idle');
  const startedRef = useRef(false);
  const [journey, setJourney] = useState('idle');
  const [failed, setFailed] = useState(false);
  const [textureStatus, setTextureStatus] = useState('pending');
  const [prefs, setPrefs] = useState(getMotionPrefs());
  const prefsRef = useRef(prefs);

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  useEffect(() => { prefsRef.current = prefs; }, [prefs]);

  // Cinematic deep-space -> approach -> arrived orbit, once shortly after mount.
  useEffect(() => {
    if (startedRef.current) return undefined;
    startedRef.current = true;
    const timer = window.setTimeout(() => {
      journeyRef.current = 'flying';
      setJourney('flying');
      window.setTimeout(() => {
        journeyRef.current = 'arrived';
        setJourney('arrived');
      }, 2800);
    }, 1100);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let cleaned = false;
    let rafId = null;
    let observer = null;
    let earthSystem = null;
    let starfield = null;
    let renderer = null;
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
        scene.background = new THREE.Color(0x02060d);
        scene.fog = new THREE.FogExp2(0x02060d, 0.004);

        const camera = new THREE.PerspectiveCamera(55, mount.clientWidth / mount.clientHeight, 0.1, 600);
        camera.position.set(...CAM_VIEWS.idle.pos);

        renderer = new THREE.WebGLRenderer({ antialias: !prefs.lightweight, powerPreference: 'low-power' });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, prefs.lightweight ? 1 : 1.8));
        renderer.setSize(mount.clientWidth, mount.clientHeight);
        renderer.toneMapping = THREE.ACESFilmicToneMapping;
        renderer.toneMappingExposure = 1.06;
        mount.appendChild(renderer.domElement);
        rendererRef.current = renderer;

        earthSystem = createEarthSystem(THREE, { radius: 3, lightweight: prefs.lightweight });
        scene.add(earthSystem.group);

        starfield = createStarfield(THREE, { lightweight: prefs.lightweight });
        scene.add(starfield.group);

        // Lighting: warm key sun, cool ambient fill; night side falls naturally dark.
        scene.add(new THREE.AmbientLight(0x8fb8d8, 0.3));
        const hemi = new THREE.HemisphereLight(0x9fd8ff, 0x08140f, 0.35);
        scene.add(hemi);
        const sun = new THREE.DirectionalLight(0xfff2dc, 2.35);
        sun.position.set(10, 5, 8);
        scene.add(sun);
        const fill = new THREE.DirectionalLight(0x3f7d9c, 0.55);
        fill.position.set(-8, -3, -6);
        scene.add(fill);
        const back = new THREE.DirectionalLight(0x6fb6ff, 0.35);
        back.position.set(-6, 2, -10);
        scene.add(back);

        const target = new THREE.Vector3();
        const desired = new THREE.Vector3();

        const resize = () => {
          if (!mount || !renderer) return;
          camera.aspect = mount.clientWidth / mount.clientHeight;
          camera.updateProjectionMatrix();
          renderer.setSize(mount.clientWidth, mount.clientHeight);
        };
        observer = new ResizeObserver(resize);
        observer.observe(mount);

        const animate = (time = 0) => {
          rafId = requestAnimationFrame(animate);
          const active = motionActive(prefsRef.current);

          const textureStatusValue = earthSystem.maps.status;
          if (textureStatusValue !== 'pending') {
            setTextureStatus(textureStatusValue);
          }

          if (active) {
            earthSystem.earth.rotation.y += 0.0016;
            earthSystem.clouds.rotation.y += 0.0022;
            starfield.group.rotation.y += 0.00012;
            if (earthSystem.ring) earthSystem.ring.rotation.z += 0.00045;
            if (starfield.dust) starfield.dust.rotation.y += 0.00035;
            if (journeyRef.current === 'arrived') azimuth += 0.0011;
          }

          // Subtle star twinkle on the primary layer; paused with all motion.
          if (starfield.twinkle) {
            starfield.twinkle.material.opacity = active && !prefsRef.current.lightweight
              ? 0.74 + Math.sin(time * 0.0016) * 0.16
              : 0.9;
          }

          const view = CAM_VIEWS[journeyRef.current] || CAM_VIEWS.idle;
          desired.set(...view.pos);
          if (journeyRef.current === 'arrived') {
            desired.x = Math.sin(azimuth) * 8.9;
            desired.z = Math.cos(azimuth) * 8.9;
            desired.y = 2.6 + Math.sin(time * 0.00025) * 0.25;
          }
          camera.position.lerp(desired, 0.032);
          target.set(...view.look);
          camera.lookAt(target);
          renderer.render(scene, camera);
        };
        animate();

        renderer.__cleanup = () => {
          if (observer) observer.disconnect();
          cancelAnimationFrame(rafId);
          earthSystem.cancelTexture();
          disposeEarthObject(earthSystem.group);
          disposeEarthObject(starfield.group);
          renderer.dispose();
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
  }, [prefs.lightweight]);

  const beginJourney = () => {
    journeyRef.current = 'flying';
    setJourney('flying');
    window.setTimeout(() => {
      journeyRef.current = 'arrived';
      setJourney('arrived');
    }, 2800);
  };

  const toggleAnimations = () => setMotionPrefs({ animations: !prefs.animations });
  const toggleReduced = () => setMotionPrefs({ reducedMotion: !prefs.reducedMotion });
  const toggleLightweight = () => setMotionPrefs({ lightweight: !prefs.lightweight });

  return (
    <div className={`relative overflow-hidden w-full h-full min-h-[420px] ${className}`} data-testid="universe-scene">
      <div ref={mountRef} className="absolute inset-0" aria-label="Illustrative 3D Earth scene" />

      {failed && (
        <div className="absolute inset-0 flex items-center justify-center bg-[#02060d]">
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

      <div className="absolute bottom-3 left-3 z-10 max-w-xs px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-[10px] font-mono text-slate-300 space-y-1">
        <p>Illustrative 3D environment only — not a scientific observation or satellite photograph.</p>
        {textureStatus !== 'pending' && (
          <p className={textureStatus === 'remote' ? 'text-emerald-300/90' : 'text-amber-300/90'}>
            <Satellite className="w-3 h-3 inline mr-1" />
            {textureStatus === 'remote' ? 'Illustrative Earth render · public imagery texture' : 'Procedural Earth fallback · offline texture'}
          </p>
        )}
      </div>
    </div>
  );
}
