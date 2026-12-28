import React, { useEffect, useRef, useState, useCallback } from 'react';
import { Play, Pause, Droplets, Wheat, AlertTriangle, FlaskConical, Info } from 'lucide-react';
import { loadThree, webGLAvailable, disposeScene } from './loadThree';
import { getMotionPrefs, subscribeMotionPrefs, motionActive } from './motionPrefs';
import { makeSoilBandCanvas } from '../film/three/textures';
import { apiClient } from '../api/client';

const STATUS_STYLES = {
  REAL: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
  ESTIMATED: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
  SIMULATED: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/30',
  UNAVAILABLE: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
};

function StatusBadge({ status = 'UNAVAILABLE', label }) {
  const cls = STATUS_STYLES[status] || STATUS_STYLES.UNAVAILABLE;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-mono font-bold ${cls}`}>
      {label || status}
    </span>
  );
}

/**
 * Axis 4 — Interactive 3D crop digital twin.
 * Three.js scene: three soil-water layers, root progression, growing plant and water stress state.
 * All numeric outputs come from the backend SIMULATED growth model; the scene visualizes them.
 */
export default function CropTwin3DPanel({ parcelId }) {
  const mountRef = useRef(null);
  const rendererRef = useRef(null);
  const sceneRef = useRef(null);
  const animRef = useRef(null);

  const [crops, setCrops] = useState([]);
  const [form, setForm] = useState({ plant_id: '', planting_month: 4, irrigation_enabled: false, drought_factor: 1.0 });
  const [result, setResult] = useState(null);
  const [compareRows, setCompareRows] = useState([]);
  const [advice, setAdvice] = useState(null);
  const [monthIndex, setMonthIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [prefs, setPrefs] = useState(getMotionPrefs());
  const prefsRef = useRef(prefs);

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  useEffect(() => { prefsRef.current = prefs; }, [prefs]);

  useEffect(() => {
    apiClient.get('/knowledge/crops')
      .then((res) => setCrops(res.data.crops || []))
      .catch(() => setCrops([]));
    apiClient.post(`/parcels/${parcelId}/knowledge/advise`, { irrigation_available: form.irrigation_enabled })
      .then((res) => setAdvice(res.data))
      .catch(() => setAdvice(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parcelId]);

  const runScenario = useCallback(async (overrides = {}) => {
    setLoading(true);
    setError(null);
    try {
      const body = { ...form, ...overrides };
      const res = await apiClient.post(`/parcels/${parcelId}/twin/growth`, body);
      setResult(res.data);
      setMonthIndex(0);
      const cmp = await apiClient.post(`/parcels/${parcelId}/twin/growth/compare`, {
        scenarios: [
          { scenario_name: 'Rainfed baseline', irrigation_enabled: false, planting_month: body.planting_month },
          { scenario_name: body.scenario_name || 'Current scenario', ...body },
        ],
      });
      setCompareRows(cmp.data.rows || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Simulation request failed.');
    } finally {
      setLoading(false);
    }
  }, [form, parcelId]);

  // Month autoplay
  useEffect(() => {
    if (!playing || !result) return undefined;
    const timer = setInterval(() => {
      setMonthIndex((i) => (i + 1) % result.timeline.length);
    }, 900);
    return () => clearInterval(timer);
  }, [playing, result]);

  // Three.js scene setup
  useEffect(() => {
    if (!webGLAvailable()) { setFailed(true); return undefined; }
    let cleaned = false;
    let renderer;
    loadThree().then(async (THREE) => {
      if (cleaned || !mountRef.current) return;
      const mount = mountRef.current;
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0x06120d);
      const camera = new THREE.PerspectiveCamera(42, mount.clientWidth / mount.clientHeight, 0.1, 60);
      camera.position.set(3.4, 2.6, 5.2);
      camera.lookAt(0, 0.4, 0);

      renderer = new THREE.WebGLRenderer({ antialias: !prefs.lightweight, powerPreference: 'low-power' });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, prefs.lightweight ? 1 : 1.6));
      renderer.setSize(mount.clientWidth, mount.clientHeight);
      mount.appendChild(renderer.domElement);
      rendererRef.current = renderer;
      sceneRef.current = { THREE, scene, camera, groups: { layers: null, roots: null, plant: null, water: null } };

      scene.add(new THREE.AmbientLight(0xb8d8c8, 0.7));
      const sun = new THREE.DirectionalLight(0xffffff, 1.1);
      sun.position.set(4, 6, 3);
      scene.add(sun);

      const layersGroup = new THREE.Group();
      const rootsGroup = new THREE.Group();
      const plantGroup = new THREE.Group();
      const waterGroup = new THREE.Group();
      scene.add(layersGroup, rootsGroup, plantGroup, waterGroup);
      sceneRef.current.groups = { layers: layersGroup, roots: rootsGroup, plant: plantGroup, water: waterGroup };

      // Three soil layers (visual boxes; depths from backend model). Procedural
      // band texture gives aggregates and moisture streaks without fabricating
      // a measured soil survey; numeric moisture still comes from the backend.
      const layerDefs = [
        { name: 'Topsoil 0–10 cm', base: [138, 90, 52], y: 0.55 },
        { name: 'Root zone 10–30 cm', base: [111, 70, 40], y: 0.18 },
        { name: 'Subsoil 30–60 cm', base: [85, 52, 30], y: -0.19 },
      ];
      layerDefs.forEach((def, idx) => {
        const texture = makeSoilBandCanvas(THREE, { base: def.base, speckle: [60, 42, 24], wet: 0.35 });
        const box = new THREE.Mesh(
          new THREE.BoxGeometry(3.2, 0.32, 2.0),
          new THREE.MeshStandardMaterial({ map: texture, transparent: true, opacity: 0.88 }),
        );
        box.position.y = def.y;
        box.userData.layerName = def.name;
        layersGroup.add(box);
      });

      // Persistent botanical model: stem, tilted leaves and grain ear; scaled
      // from the backend timeline in the sync effect below.
      const plantDetail = new THREE.Group();
      const stemGeo = new THREE.CylinderGeometry(0.022, 0.034, 1, 8);
      stemGeo.translate(0, 0.5, 0);
      const stemMat = new THREE.MeshStandardMaterial({ color: 0x3f7d3a, roughness: 0.85 });
      const stem = new THREE.Mesh(stemGeo, stemMat);
      plantDetail.add(stem);
      const leafMat = new THREE.MeshStandardMaterial({ color: 0x46a758, side: THREE.DoubleSide, roughness: 0.8 });
      const leafGeo = new THREE.PlaneGeometry(0.18, 0.36);
      leafGeo.translate(0, 0.18, 0);
      const leaves = [];
      for (let i = 0; i < 3; i += 1) {
        const leaf = new THREE.Mesh(leafGeo, leafMat);
        leaf.position.y = 0.34 + i * 0.17;
        leaf.rotation.set(0.55, i * 2.09, 0.28 * (i - 1));
        plantDetail.add(leaf);
        leaves.push(leaf);
      }
      const ear = new THREE.Mesh(
        new THREE.CapsuleGeometry(0.032, 0.2, 3, 8),
        new THREE.MeshStandardMaterial({ color: 0xd8b45a, roughness: 0.7 }),
      );
      ear.position.y = 1.08;
      plantDetail.add(ear);
      plantDetail.position.y = 0.32;
      plantGroup.add(plantDetail);
      sceneRef.current.plantDetail = { group: plantDetail, stem, leaves, ear };

      let rafId;
      const animate = () => {
        rafId = requestAnimationFrame(animate);
        if (motionActive(prefsRef.current) && plantGroup.children.length) {
          plantGroup.rotation.y += 0.003;
        }
        renderer.render(scene, camera);
      };
      animate();
      animRef.current = rafId;

      const resize = () => {
        camera.aspect = mount.clientWidth / mount.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(mount.clientWidth, mount.clientHeight);
      };
      const observer = new ResizeObserver(resize);
      observer.observe(mount);

      renderer.__cleanup = () => {
        if (renderer.__disposed) return;
        renderer.__disposed = true;
        observer.disconnect();
        cancelAnimationFrame(animRef.current);
        disposeScene(renderer, scene);
        const el = renderer.domElement;
        if (el.parentNode) el.parentNode.removeChild(el);
      };
    }).catch(() => setFailed(true));

    return () => {
      cleaned = true;
      if (rendererRef.current?.__cleanup) rendererRef.current.__cleanup();
      rendererRef.current = null;
      sceneRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefs.lightweight]);

  // Sync scene with current timeline step
  useEffect(() => {
    if (!result || failed || !sceneRef.current) return undefined;
    const { THREE, groups } = sceneRef.current;
    const step = result.timeline[Math.min(monthIndex, result.timeline.length - 1)];

    // Layer moisture colors
    groups.layers.children.forEach((box, idx) => {
      const layer = step.layers[idx];
      const fill = layer ? layer.fill_fraction : 0.3;
      box.material.opacity = 0.55 + fill * 0.4;
      box.material.color.setHSL(0.08 + fill * 0.08, 0.5, 0.22 + fill * 0.18);
    });

    // Roots: tapered main lines with lateral branchlets down to root depth.
    groups.roots.clear();
    const rootDepth = (step.root_depth_cm || 10) / 60;
    const mat = new THREE.LineBasicMaterial({ color: 0xd9b382, transparent: true, opacity: 0.85 });
    for (let b = 0; b < 5; b += 1) {
      const angle = (b / 5) * Math.PI * 2;
      const points = [];
      for (let s = 0; s <= 4; s += 1) {
        const t = s / 4;
        points.push(new THREE.Vector3(
          Math.cos(angle) * 0.12 * t,
          0.35 - rootDepth * t,
          Math.sin(angle) * 0.12 * t,
        ));
      }
      const geo = new THREE.BufferGeometry().setFromPoints(points);
      groups.roots.add(new THREE.Line(geo, mat));
      [2, 3].forEach((s, k) => {
        const t = s / 4;
        const origin = points[s];
        const side = angle + (k === 0 ? 0.55 : -0.55);
        const tip = new THREE.Vector3(
          origin.x + Math.cos(side) * 0.09,
          origin.y - rootDepth * 0.12,
          origin.z + Math.sin(side) * 0.09,
        );
        const branchGeo = new THREE.BufferGeometry().setFromPoints([origin, tip]);
        groups.roots.add(new THREE.Line(branchGeo, mat));
      });
    }

    // Plant: persistent botanical model scaled by the backend canopy proxy;
    // stressed health changes foliage color. No measured yield geometry here.
    const detail = sceneRef.current.plantDetail;
    if (detail) {
      const canopy = step.canopy_proxy || 0;
      const stemH = 0.35 + canopy * 0.85;
      detail.group.scale.set(0.75 + stemH * 0.42, 0.55 + stemH * 0.85, 0.75 + stemH * 0.42);
      const healthColor = step.health_flag === 'water_stressed' ? 0xd9a441 : 0x46a758;
      detail.stem.material.color.setHex(healthColor);
      detail.leaves.forEach((leaf) => leaf.material.color.setHex(healthColor));
      detail.ear.visible = canopy > 0.55;
    }

    // Water droplets on layers
    groups.water.clear();
    step.layers.forEach((layer, idx) => {
      const count = Math.round(layer.fill_fraction * 8);
      for (let d = 0; d < count; d += 1) {
        const drop = new THREE.Mesh(
          new THREE.SphereGeometry(0.018, 6, 5),
          new THREE.MeshBasicMaterial({ color: 0x67e8f9, transparent: true, opacity: 0.75 }),
        );
        drop.position.set(
          (Math.sin(d * 12.9898 + idx) * 0.5) * 1.4,
          0.55 - idx * 0.37,
          (Math.cos(d * 78.233 + idx) * 0.5) * 0.8,
        );
        groups.water.add(drop);
      }
    });
    return undefined;
  }, [result, monthIndex, failed]);

  const step = result ? result.timeline[Math.min(monthIndex, result.timeline.length - 1)] : null;

  return (
    <section className="rounded-3xl border border-emerald-400/15 bg-[#05101a]/80 p-5 space-y-4" data-testid="crop-twin-3d">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Wheat className="w-4 h-4 text-emerald-300" />
          <h2 className="text-sm font-serif font-bold text-white">3D Crop Digital Twin</h2>
          <StatusBadge status={result?.data_status || 'UNAVAILABLE'} label={result?.data_status || 'NO SCENARIO YET'} />
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setPlaying((p) => !p)}
            disabled={!result}
            className="px-3 py-1.5 rounded-full bg-white/10 border border-white/20 text-[10px] font-mono text-slate-200 disabled:opacity-40 flex items-center gap-1.5 hover:bg-white/20"
          >
            {playing ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            {playing ? 'Pause season' : 'Play season'}
          </button>
        </div>
      </div>

      {/* Scenario controls */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 p-4 rounded-2xl bg-black/25 border border-white/10">
        <label className="space-y-1">
          <span className="text-[10px] font-mono text-slate-400">Crop profile</span>
          <select
            value={form.plant_id}
            onChange={(e) => setForm({ ...form, plant_id: e.target.value })}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5 text-xs text-white"
          >
            <option value="">Reference crop (first catalog entry)</option>
            {crops.map((c) => (
              <option key={c.crop_id} value={c.crop_id}>{c.name_en || c.scientific_name}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-[10px] font-mono text-slate-400">Planting month: {form.planting_month}</span>
          <input
            type="range" min="1" max="12" value={form.planting_month}
            onChange={(e) => setForm({ ...form, planting_month: Number(e.target.value) })}
            className="w-full accent-emerald-400"
          />
        </label>
        <label className="space-y-1 flex items-end gap-2 pb-1.5">
          <input
            type="checkbox" checked={form.irrigation_enabled}
            onChange={(e) => setForm({ ...form, irrigation_enabled: e.target.checked })}
            className="w-4 h-4 accent-emerald-400"
          />
          <span className="text-[11px] font-mono text-slate-200 flex items-center gap-1"><Droplets className="w-3 h-3" /> Irrigation on</span>
        </label>
        <label className="space-y-1">
          <span className="text-[10px] font-mono text-slate-400">Drought factor: {form.drought_factor.toFixed(2)}</span>
          <input
            type="range" min="0.4" max="1.2" step="0.05" value={form.drought_factor}
            onChange={(e) => setForm({ ...form, drought_factor: Number(e.target.value) })}
            className="w-full accent-amber-400"
          />
        </label>
      </div>
      <div className="flex items-center gap-3">
        <button
          onClick={() => runScenario()}
          disabled={loading}
          className="px-4 py-2 rounded-full bg-emerald-400 text-black text-xs font-mono font-bold hover:bg-emerald-300 disabled:opacity-50"
        >
          {loading ? 'Running simulation…' : 'Run 3D growth scenario'}
        </button>
        {error && <span className="text-[11px] font-mono text-red-300">{error}</span>}
      </div>

      {/* 3D viewport */}
      <div ref={mountRef} className="relative h-[300px] rounded-2xl overflow-hidden bg-[#031019] border border-emerald-400/10" />
      {failed && (
        <div className="h-[300px] rounded-2xl bg-white/5 flex items-center justify-center text-xs font-mono text-slate-400">
          WebGL unavailable; scenario metrics and assumptions remain available below.
        </div>
      )}

      {step && (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-[11px] font-mono text-slate-300">
            <span>Month {step.month} · {step.stage_label}</span>
            <StatusBadge status={step.data_status} />
          </div>
          <input
            type="range" min="0" max={result.timeline.length - 1} value={monthIndex}
            onChange={(e) => setMonthIndex(Number(e.target.value))}
            className="w-full accent-emerald-400"
          />
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] font-mono">
            {step.layers.map((layer) => (
              <div key={layer.key} className="p-2 rounded-xl bg-black/25 border border-white/10">
                <div className="text-slate-400">{layer.name}</div>
                <div className="text-cyan-200">{layer.moisture_mm} mm / {layer.capacity_mm} mm</div>
                <div className="h-1.5 mt-1 rounded bg-white/10 overflow-hidden">
                  <div className="h-full bg-cyan-400" style={{ width: `${Math.round(layer.fill_fraction * 100)}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Metrics + compare */}
      {result && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px] font-mono">
            {[
              ['Simulated yield', `${result.metrics.simulated_yield_t_ha} t/ha`, 'SIMULATED'],
              ['Reference band', `${result.metrics.reference_yield_t_ha} t/ha`, 'ESTIMATED'],
              ['Water total', `${result.metrics.water_total_mm} mm`, 'SIMULATED'],
              ['Irrigation cost', `${result.metrics.irrigation_cost_eur_ha} €/ha`, 'ESTIMATED'],
              ['Simulated profit', `${result.metrics.simulated_profit_eur_ha} €/ha`, 'SIMULATED'],
              ['Risk level', result.metrics.risk_level, 'SIMULATED'],
            ].map(([label, value, status]) => (
              <div key={label} className="p-3 rounded-xl bg-black/25 border border-white/10 space-y-1">
                <div className="text-slate-400">{label}</div>
                <div className="text-sm text-white font-bold">{value}</div>
                <StatusBadge status={status} />
              </div>
            ))}
          </div>

          {compareRows.length > 1 && (
            <div className="overflow-x-auto rounded-xl border border-white/10">
              <table className="w-full text-[11px] font-mono text-slate-200">
                <thead>
                  <tr className="bg-white/5 text-left">
                    <th className="p-2">Scenario</th>
                    <th className="p-2">Yield t/ha</th>
                    <th className="p-2">Water mm</th>
                    <th className="p-2">Profit €/ha</th>
                    <th className="p-2">Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {compareRows.map((row) => (
                    <tr key={row.scenario_name} className="border-t border-white/5">
                      <td className="p-2">{row.scenario_name}</td>
                      <td className="p-2">{row.simulated_yield_t_ha}</td>
                      <td className="p-2">{row.water_total_mm}</td>
                      <td className="p-2">{row.simulated_profit_eur_ha}</td>
                      <td className="p-2">{row.risk_level} ({row.stress_months} stressed months)</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Assumptions and missing knowledge */}
      {result && (
        <div className="p-4 rounded-2xl bg-black/25 border border-white/10 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <FlaskConical className="w-4 h-4 text-amber-300" /> Model assumptions (labelled, not validated)
          </div>
          <ul className="text-[11px] font-mono text-slate-300 space-y-1">
            {result.assumptions.map((a, i) => (
              <li key={i} className="flex items-start gap-2">
                <StatusBadge status={a.data_status} />
                <span>{a.key}: {Array.isArray(a.value) ? a.value.join(' · ') : a.value} {a.unit || ''} — {a.note}</span>
              </li>
            ))}
          </ul>
          <p className="text-[10px] font-mono text-slate-500">{result.disclaimer}</p>
        </div>
      )}

      {advice && (
        <div className="p-4 rounded-2xl bg-black/25 border border-white/10 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <Info className="w-4 h-4 text-emerald-300" /> Agricultural Knowledge Engine — missing knowledge
          </div>
          {advice.missing_knowledge.length > 0 ? (
            <ul className="text-[11px] font-mono text-amber-200/90 space-y-1">
              {advice.missing_knowledge.map((m, i) => (
                <li key={i} className="flex gap-2"><AlertTriangle className="w-3 h-3 shrink-0" /> {m.component || m.field}: {m.reason}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[11px] font-mono text-slate-400">No missing components reported for this parcel snapshot.</p>
          )}
          <p className="text-[10px] font-mono text-slate-500">{advice.disclaimer}</p>
        </div>
      )}
    </section>
  );
}
