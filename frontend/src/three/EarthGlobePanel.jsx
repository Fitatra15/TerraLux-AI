import React, { useEffect, useRef, useState } from 'react';
import { Globe, MousePointerClick, Layers3 } from 'lucide-react';
import { loadThree, webGLAvailable } from './loadThree';
import { createEarthSystem, createStarfield, disposeEarthObject } from './earthAssets';
import { latLngToVector3 } from './earthTexture';
import { getMotionPrefs, subscribeMotionPrefs, motionActive } from './motionPrefs';
import { cachedGet, apiClient } from '../api/client';

const LAYER_COLORS = {
  climate: 0x67e8f9,
  soil: 0xd9a441,
  eo: 0x34d399,
  market: 0xf472b6,
};

/**
 * Post-login interactive 3D globe: user parcels as markers with layer filters.
 * Marker geometry uses parcel coordinates; panel data comes from existing Mission 1–2 APIs.
 */
export default function EarthGlobePanel({ className = '' }) {
  const mountRef = useRef(null);
  const rendererRef = useRef(null);
  const markerRef = useRef(new Map());
  const [parcels, setParcels] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [failed, setFailed] = useState(false);
  const [layers, setLayers] = useState({ climate: true, soil: true, eo: false, market: false });
  const [prefs, setPrefs] = useState(getMotionPrefs());
  const prefsRef = useRef(prefs);
  let earthSystem = null;
  let starfield = null;

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  useEffect(() => { prefsRef.current = prefs; }, [prefs]);

  useEffect(() => {
    let alive = true;
    cachedGet('/parcels')
      .then((data) => {
        if (alive && Array.isArray(data)) setParcels(data);
      })
      .catch(() => setParcels([]));
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!selected) { setDetail(null); return undefined; }
    let cancelled = false;
    Promise.allSettled([
      apiClient.get(`/parcels/${selected.id}`),
      apiClient.get(`/parcels/${selected.id}/recommendation`).catch(() => null),
    ]).then(([pRec, recRec]) => {
      if (cancelled) return;
      setDetail({
        parcel: pRec.status === 'fulfilled' ? pRec.value.data : selected,
        recommendation: recRec && recRec.status === 'fulfilled' ? recRec.value.data : null,
      });
    });
    return () => { cancelled = true; };
  }, [selected]);

  useEffect(() => {
    if (!webGLAvailable()) { setFailed(true); return undefined; }
    let cancelled = false;
    let detach = null;

    loadThree().then(async (THREE) => {
      if (cancelled || !mountRef.current) return;
      const mount = mountRef.current;
      let controlsModule;
      try {
        controlsModule = await import('three/examples/jsm/controls/OrbitControls.js');
      } catch {
        if (!cancelled) setFailed(true);
        return;
      }
      if (cancelled || mountRef.current !== mount) return;
      const { OrbitControls } = controlsModule;
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0x031019);
      const camera = new THREE.PerspectiveCamera(45, mount.clientWidth / mount.clientHeight, 0.1, 200);
      camera.position.set(0, 2.4, 6.4);

      const renderer = new THREE.WebGLRenderer({ antialias: !prefs.lightweight, powerPreference: 'low-power' });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, prefs.lightweight ? 1 : 1.7));
      renderer.setSize(mount.clientWidth, mount.clientHeight);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      mount.appendChild(renderer.domElement);
      rendererRef.current = renderer;

      earthSystem = createEarthSystem(THREE, { radius: 2, lightweight: prefs.lightweight });
      scene.add(earthSystem.group);
      starfield = createStarfield(THREE, { lightweight: true });
      scene.add(starfield.group);

      scene.add(new THREE.AmbientLight(0x9fc6e8, 0.45));
      const sun = new THREE.DirectionalLight(0xfff2dc, 1.85);
      sun.position.set(4, 3, 5);
      scene.add(sun);

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
      controls.minDistance = 3.2;
      controls.maxDistance = 12;
      controls.autoRotate = motionActive(prefs);
      controls.autoRotateSpeed = 0.55;

      const markerGroup = new THREE.Group();
      scene.add(markerGroup);
      markerRef.current = markerGroup;

      const raycaster = new THREE.Raycaster();
      const pointer = new THREE.Vector2();
      const onClick = (event) => {
        if (cancelled) return;
        const rect = renderer.domElement.getBoundingClientRect();
        pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(markerGroup.children, false);
        if (hits.length) {
          const parcelId = hits[0].object.userData.parcelId;
          const found = parcels.find((p) => p.id === parcelId);
          if (found && !cancelled) setSelected(found);
        }
      };
      renderer.domElement.addEventListener('click', onClick);

      let rafId = 0;
      const animate = () => {
        rafId = requestAnimationFrame(animate);
        controls.autoRotate = motionActive(prefsRef.current);
        controls.update();
        renderer.render(scene, camera);
      };
      animate();

      const resize = () => {
        if (cancelled || !renderer.domElement.isConnected) return;
        camera.aspect = mount.clientWidth / mount.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(mount.clientWidth, mount.clientHeight);
      };
      const observer = new ResizeObserver(resize);
      observer.observe(mount);

      // Idempotent disposal: guards against duplicate removeChild and a stale
      // renderer reference when StrictMode remounts or the parcel list arrives.
      const cleanup = () => {
        if (renderer.__disposed) return;
        renderer.__disposed = true;
        observer.disconnect();
        cancelAnimationFrame(rafId);
        renderer.domElement.removeEventListener('click', onClick);
        controls.dispose();
        earthSystem.cancelTexture();
        disposeEarthObject(earthSystem.group);
        disposeEarthObject(starfield.group);
        renderer.dispose();
        const el = renderer.domElement;
        if (el.parentNode) el.parentNode.removeChild(el);
        if (markerRef.current === markerGroup) {
          markerGroup.__stale = true;
          markerRef.current = null;
        }
      };
      renderer.__cleanup = cleanup;
      detach = cleanup;
    }).catch(() => { if (!cancelled) setFailed(true); });

    return () => {
      cancelled = true;
      if (detach) detach();
      else if (rendererRef.current?.__cleanup) rendererRef.current.__cleanup();
      rendererRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefs.lightweight]);

  // Rebuild marker meshes when parcels/layers change; the scene itself is not rebuilt.
  useEffect(() => {
    if (failed || !parcels.length || !markerRef.current) return undefined;
    let cancelled = false;
    loadThree().then((THREE) => {
      if (cancelled || !markerRef.current) return;
      const group = markerRef.current;
      if (group.__stale) return;
      group.children.slice().forEach((c) => {
        c.geometry?.dispose();
        const mats = Array.isArray(c.material) ? c.material : [c.material];
        mats.forEach((m) => m?.dispose?.());
      });
      group.clear();
      const activeLayers = Object.keys(layers).filter((k) => layers[k]);
      parcels.forEach((parcel) => {
        const lat = Number(parcel.latitude);
        const lng = Number(parcel.longitude);
        if (Number.isNaN(lat) || Number.isNaN(lng)) return;
        activeLayers.forEach((layerKey, idx) => {
          const point = latLngToVector3(THREE, lat, lng, 2.02 + idx * 0.035);
          const marker = new THREE.Mesh(
            new THREE.SphereGeometry(0.045, 12, 10),
            new THREE.MeshBasicMaterial({ color: LAYER_COLORS[layerKey] }),
          );
          marker.position.copy(point);
          marker.userData.parcelId = parcel.id;
          group.add(marker);
        });
      });
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [parcels, layers, failed]);

  const toggleLayer = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  return (
    <section className={`rounded-3xl border border-emerald-400/15 bg-[#05101a]/80 p-5 space-y-4 ${className}`} data-testid="earth-globe-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Globe className="w-4 h-4 text-emerald-300" />
          <h2 className="text-sm font-serif font-bold text-white">Interactive Global Globe</h2>
          <span className="text-[10px] font-mono text-slate-400">3D geographic overview</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {Object.keys(LAYER_COLORS).map((key) => (
            <button
              key={key}
              onClick={() => toggleLayer(key)}
              className={`px-2.5 py-1 rounded-full text-[10px] font-mono border transition-colors ${layers[key] ? 'bg-white/10 text-white border-white/25' : 'bg-transparent text-slate-500 border-white/10'}`}
            >
              <span className="inline-block w-2 h-2 rounded-full mr-1" style={{ background: `#${LAYER_COLORS[key].toString(16).padStart(6, '0')}` }} />
              {key}
            </button>
          ))}
        </div>
      </div>

      <div ref={mountRef} className="relative h-[360px] sm:h-[420px] rounded-2xl overflow-hidden bg-[#031019]" />
      {failed && (
        <div className="h-[320px] rounded-2xl bg-white/5 flex items-center justify-center text-xs font-mono text-slate-400">
          WebGL unavailable; parcel list and data panels remain active below.
        </div>
      )}

      <div className="flex items-start gap-2 text-[10px] font-mono text-slate-400">
        <MousePointerClick className="w-3.5 h-3.5 shrink-0 text-emerald-300" />
        Click a marker to inspect the parcel. Marker positions use stored coordinates; the globe itself is illustrative, not imagery.
      </div>

      {selected && (
        <div className="p-4 rounded-2xl bg-black/30 border border-emerald-400/20 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-white">{selected.name || 'Parcel'}</span>
            <button onClick={() => setSelected(null)} className="text-[10px] font-mono text-slate-400 hover:text-white">Close</button>
          </div>
          <p className="text-[11px] font-mono text-slate-300">
            {selected.country || 'country n/a'} · {Number(selected.latitude).toFixed(3)}, {Number(selected.longitude).toFixed(3)} · {selected.area_ha ?? 'n/a'} ha
          </p>
          {detail?.recommendation?.recommendations?.length > 0 && (
            <ul className="text-[11px] text-slate-300 space-y-1">
              {detail.recommendation.recommendations.slice(0, 3).map((r) => (
                <li key={r.plant_id || r.name}>• {r.crop_name || r.name} — {r.justification || 'reference candidate'}</li>
              ))}
            </ul>
          )}
          <p className="text-[10px] font-mono text-slate-500">
            <Layers3 className="w-3 h-3 inline mr-1" />
            Recommendation status: {detail?.recommendation?.data_status || 'UNAVAILABLE'} (ESTIMATED advisory).
          </p>
        </div>
      )}
    </section>
  );
}
