import React, { useMemo, useState } from 'react';
import { Droplets, Tractor, Waves } from 'lucide-react';
import { Card, Metric, ProvenancePill, Disclaimer } from '../shared';

/**
 * Stage 5 — Digital agricultural farm.
 * Scenario projections are SIMULATED by the monthly water-balance twin; the
 * parcel layout below is a schematic management board, not a surveyed map.
 */
const PLOTS = [
  { id: 'P1', label: 'Rapeseed' }, { id: 'P2', label: 'Wheat' },
  { id: 'P3', label: 'Barley' }, { id: 'P4', label: 'Grass' },
  { id: 'P5', label: 'Beet' }, { id: 'P6', label: 'Agroforestry' },
];

export default function StageFarm({ farm }) {
  const [scenarioKey, setScenarioKey] = useState('baseline');
  const rows = farm?.comparison?.rows || [];
  const activeRow = rows.find((r) => r.scenario_type === scenarioKey) || rows[0];
  const activeRun = scenarioKey === 'drought' ? farm?.drought : farm?.baseline;
  const timeline = activeRun?.timeline || [];
  const manifest = activeRun?.assumptions || [];

  const metrics = activeRow?.metrics || {};
  const stress = metrics.stress_index ?? 0;
  const plotFill = useMemo(() => PLOTS.map((plot, i) => ({
    ...plot,
    stressed: scenarioKey === 'drought' && i % 3 !== 0,
  })), [scenarioKey]);

  return (
    <div className="space-y-4" data-testid="stage-farm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-mono text-slate-400">Scenario:</span>
        {rows.map((row) => (
          <button
            key={row.scenario_type}
            type="button"
            onClick={() => setScenarioKey(row.scenario_type)}
            className={`px-3 py-1.5 rounded-full border text-[11px] font-mono transition-colors ${
              scenarioKey === row.scenario_type
                ? 'bg-emerald-400/20 border-emerald-300/40 text-emerald-200'
                : 'border-white/15 text-slate-300 hover:border-white/30'
            }`}
          >
            {row.name || row.scenario_type}
          </button>
        ))}
        <ProvenancePill entry={{ status: 'SIMULATED', source: 'Monthly water-balance twin' }} />
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
        <Card title="Schematic parcel board" status={{ status: 'SIMULATED' }}>
          <svg viewBox="0 0 360 200" className="w-full rounded-xl bg-[#041019] border border-white/10" role="img" aria-label="Schematic farm plots and irrigation nodes">
            {plotFill.map((plot, i) => {
              const col = i % 3;
              const row = Math.floor(i / 3);
              const x = 16 + col * 116;
              const y = 16 + row * 88;
              return (
                <g key={plot.id}>
                  <rect x={x} y={y} width={104} height={74} rx={8}
                    fill={plot.stressed ? 'rgba(217,119,6,0.35)' : 'rgba(16,185,129,0.28)'}
                    stroke={plot.stressed ? 'rgba(251,191,36,0.5)' : 'rgba(110,231,183,0.35)'} strokeWidth="1" />
                  <text x={x + 8} y={y + 18} fill="#e2f5ea" fontSize="9" fontFamily="monospace">{plot.id}</text>
                  <text x={x + 8} y={y + 32} fill="#b8d8c5" fontSize="9" fontFamily="monospace">{plot.label}</text>
                  <circle cx={x + 88} cy={y + 58} r={4} fill={scenarioKey === 'drought' ? '#78716c' : '#38bdf8'} />
                  <text x={x + 18} y={y + 62} fill="#9fb8c9" fontSize="8" fontFamily="monospace">
                    {plot.stressed ? 'water deficit' : 'irrigated / drained'}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="flex items-center gap-4 text-[10px] font-mono text-slate-400">
            <span className="flex items-center gap-1"><Waves className="w-3 h-3" /> irrigation nodes</span>
            <span className="flex items-center gap-1"><Droplets className="w-3 h-3" /> soil buckets</span>
            <span className="flex items-center gap-1"><Tractor className="w-3 h-3" /> management plots</span>
          </div>
        </Card>

        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-2">
            <Metric label="Simulated yield" value={metrics.yield_t_ha ?? '—'} unit="t/ha" status={{ status: 'SIMULATED' }} />
            <Metric label="Stress index" value={stress ?? '—'} status={{ status: 'SIMULATED' }} />
            <Metric label="Cumulative deficit" value={metrics.cumulative_deficit_mm ?? '—'} unit="mm" status={{ status: 'SIMULATED' }} />
            <Metric label="Indicative margin" value={metrics.margin_eur ?? '—'} unit="EUR" status={{ status: 'SIMULATED' }} />
          </div>
          <Card title="Root-zone water balance — selected scenario">
            {timeline.length ? (
              <div className="space-y-1.5">
                {timeline.map((m) => (
                  <div key={m.month} className="grid grid-cols-[34px_1fr_56px] items-center gap-2 text-[10px] font-mono text-slate-300">
                    <span>M{m.month}</span>
                    <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
                      <div className="h-full bg-sky-400/80" style={{ width: `${Math.min(100, (m.storage_mm || 0) * 1.4)}%` }} />
                    </div>
                    <span className="text-right">{m.storage_mm ?? 0} mm</span>
                  </div>
                ))}
              </div>
            ) : <p className="text-xs text-slate-400">Timeline unavailable.</p>}
          </Card>
        </div>
      </div>

      <Card title="Assumption manifest" status={{ status: 'SIMULATED' }}>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {manifest.map((a) => (
            <div key={a.key} className="rounded-xl border border-white/10 bg-black/25 p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] text-slate-200">{a.label || a.key}</p>
                <ProvenancePill entry={{ status: a.data_status, source: a.source }} />
              </div>
              <p className="text-[10px] font-mono text-slate-400">
                {typeof a.value === 'object' ? JSON.stringify(a.value) : String(a.value ?? '—')}
                {a.unit ? ` ${a.unit}` : ''}
              </p>
              {a.rationale ? <p className="text-[10px] text-slate-500 leading-snug">{a.rationale}</p> : null}
            </div>
          ))}
        </div>
        <Disclaimer>
          Scenario figures are what-if projections from a transparent bucket model; they are not
          measured yields, certified outcomes, or insurance/revenue guarantees.
        </Disclaimer>
      </Card>
    </div>
  );
}
