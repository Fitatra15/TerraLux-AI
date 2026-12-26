import React, { useState } from 'react';
import { Sprout, FlaskConical } from 'lucide-react';
import { Card, Metric, ProvenancePill, Disclaimer, Bar } from '../shared';

/**
 * Stage 6 — Crop growth simulation.
 * Seven-phase phenology narrative over the 12-step twin timeline; all visual
 * metrics are SIMULATED proxies. Baseline vs irrigated comparison uses the
 * growth twin compare module.
 */
const PHASES = [
  { key: 'seed', label: 'Seed', note: 'Sown into prepared seedbed' },
  { key: 'germination', label: 'Germination', note: 'Radicle and coleoptile emerge' },
  { key: 'roots', label: 'Root development', note: 'Root zone expands downward' },
  { key: 'vegetative', label: 'Vegetative growth', note: 'Leaf area and canopy build' },
  { key: 'flowering', label: 'Flowering', note: 'Reproductive transition' },
  { key: 'grain', label: 'Grain development', note: 'Filling and maturation' },
  { key: 'harvest', label: 'Harvest', note: 'Mature crop and estimated yield' },
];

function phaseIndexFor(step) {
  if (step <= 0) return 0;
  if (step <= 1) return 1;
  if (step <= 3) return 2;
  if (step <= 6) return 3;
  if (step <= 8) return 4;
  if (step <= 10) return 5;
  return 6;
}

export default function StageGrowth({ growth }) {
  const baseline = growth?.baseline || {};
  const irrigated = growth?.irrigated || {};
  const timeline = baseline.timeline || [];
  const compareRows = growth?.comparison?.rows || [];
  const [step, setStep] = useState(Math.max(0, timeline.length - 1));
  const row = timeline[Math.min(step, timeline.length - 1)] || {};
  const phase = PHASES[phaseIndexFor(step)];
  const canopy = row.canopy_proxy ?? 0;
  const rootDepth = row.root_depth_cm ?? 0;
  const layers = row.layers || [];

  return (
    <div className="space-y-4" data-testid="stage-growth">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 text-xs font-mono text-slate-300">
          <Sprout className="w-4 h-4 text-emerald-300" aria-hidden="true" />
          Phenology timeline · select a month to inspect the crop state
        </div>
        <ProvenancePill entry={baseline.provenance || { status: 'SIMULATED' }} />
      </div>

      <ol className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
        {PHASES.map((p, i) => (
          <li key={p.key}>
            <button
              type="button"
              onClick={() => setStep(Math.min(timeline.length - 1, Math.round(i * (timeline.length - 1) / 6)))}
              className={`w-full text-left rounded-xl border p-2.5 transition-colors ${
                i === PHASES.indexOf(phase)
                  ? 'border-emerald-300/50 bg-emerald-400/10'
                  : 'border-white/10 bg-black/25 hover:border-white/25'
              }`}
            >
              <p className="text-[10px] font-mono text-emerald-300/80">0{i + 1}</p>
              <p className="text-[11px] font-semibold text-white leading-tight">{p.label}</p>
              <p className="text-[9px] text-slate-400 leading-snug mt-1">{p.note}</p>
            </button>
          </li>
        ))}
      </ol>

      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card title="Above-ground / below-ground state" status={{ status: 'SIMULATED' }}>
          <div className="flex items-end justify-around h-44 rounded-xl bg-black/20 border border-white/10 px-6">
            <svg viewBox="0 0 120 160" className="h-full" role="img" aria-label="Schematic plant with roots">
              <line x1="60" y1="120" x2="60" y2={120 - canopy * 95} stroke="#34d399" strokeWidth="3" />
              <path d={`M60 ${120 - canopy * 95} q-22 -14 -34 -6`} stroke="#34d399" strokeWidth="2" fill="none" />
              <path d={`M60 ${120 - canopy * 95} q22 -14 34 -6`} stroke="#34d399" strokeWidth="2" fill="none" />
              <line x1="60" y1="120" x2="60" y2={120 + rootDepth * 0.55} stroke="#b45309" strokeWidth="2" />
              {[0.4, 0.7, 1].map((k) => (
                <path key={k} d={`M60 ${120 + rootDepth * 0.3 * k} l-${6 * k} 4 M60 ${120 + rootDepth * 0.3 * k} l${6 * k} 4`} stroke="#b45309" strokeWidth="1.4" fill="none" />
              ))}
            </svg>
          </div>
          <Bar value={canopy} max={1} label="Canopy proxy (visual)" />
          <Bar value={rootDepth} max={60} label="Root depth proxy (cm)" />
          <div className="grid grid-cols-2 gap-2">
            <Metric label="GDD cumulative" value={row.gdd_cumulative_cd ?? '—'} unit="°C·d" status={{ status: 'SIMULATED' }} />
            <Metric label="Water flag" value={row.health_flag ?? '—'} status={{ status: 'SIMULATED' }} />
          </div>
          <div className="space-y-1.5">
            {layers.map((layer) => (
              <div key={layer.key} className="grid grid-cols-[120px_1fr_60px] items-center gap-2 text-[10px] font-mono text-slate-300">
                <span>{layer.name}</span>
                <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
                  <div className="h-full bg-sky-400/80" style={{ width: `${Math.min(100, (layer.fill_fraction || 0) * 100)}%` }} />
                </div>
                <span className="text-right">{layer.moisture_mm ?? 0} mm</span>
              </div>
            ))}
          </div>
        </Card>

        <div className="space-y-4">
          <Card title="Rainfed baseline vs irrigated support" status={{ status: 'SIMULATED' }}>
            <table className="w-full text-[11px] font-mono text-slate-200">
              <thead>
                <tr className="text-slate-400 text-left border-b border-white/10">
                  <th className="py-1.5 font-normal">Metric</th>
                  {compareRows.map((r) => <th key={r.scenario_name} className="py-1.5 font-normal text-right">{r.scenario_name}</th>)}
                </tr>
              </thead>
              <tbody>
                {[
                  ['Simulated yield (t/ha)', 'simulated_yield_t_ha'],
                  ['Total water (mm)', 'water_total_mm'],
                  ['Irrigation (mm)', 'irrigation_total_mm'],
                  ['Irrigation cost (EUR/ha)', 'irrigation_cost_eur_ha'],
                  ['Indicative profit (EUR/ha)', 'simulated_profit_eur_ha'],
                  ['Stress months', 'stress_months'],
                  ['Risk level', 'risk_level'],
                ].map(([label, key]) => (
                  <tr key={key} className="border-b border-white/5">
                    <td className="py-1.5 text-slate-400">{label}</td>
                    {compareRows.map((r) => (
                      <td key={`${r.scenario_name}-${key}`} className="py-1.5 text-right">{r[key] ?? '—'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card title="Model assumptions" status={{ status: 'ESTIMATED' }}>
            <ul className="space-y-1.5 text-[11px] text-slate-300">
              {(baseline.assumptions || []).map((a) => (
                <li key={a.key} className="flex gap-2">
                  <FlaskConical className="w-3 h-3 shrink-0 mt-0.5 text-slate-500" aria-hidden="true" />
                  <span>
                    <span className="font-mono text-slate-400">{a.key}:</span>{' '}
                    {a.note || String(a.value)}
                    <span className="ml-1.5 text-[10px] font-mono text-slate-500">[{a.data_status}]</span>
                  </span>
                </li>
              ))}
            </ul>
            <Disclaimer>
              {baseline.disclaimer || 'SIMULATED scenario for exploration; not a validated yield prediction.'}
            </Disclaimer>
          </Card>
        </div>
      </div>
    </div>
  );
}
