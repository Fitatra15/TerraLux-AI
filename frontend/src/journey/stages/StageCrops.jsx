import React from 'react';
import { ThumbsUp, ThumbsDown, RotateCw, FlaskConical } from 'lucide-react';
import { Card, Metric, ProvenancePill, SourceList, Disclaimer, Bar } from '../shared';

/**
 * Stage 4 — Intelligent crop recommendation.
 * Engine output is ESTIMATED (rule scoring); evidence inputs carry their own
 * REAL labels where observed data exists.
 */
export default function StageCrops({ recommendation }) {
  const top = recommendation?.top || [];
  const soil = recommendation?.soil_snapshot || {};
  const climateSnap = recommendation?.climate_snapshot || {};
  const current = climateSnap.current || {};

  return (
    <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr] items-start" data-testid="stage-crops">
      <div className="space-y-3">
        {top.length === 0 && (
          <Card title="Recommendation engine" status="UNAVAILABLE">
            <p className="text-xs text-slate-400">No ranked crop returned in this degraded run.</p>
          </Card>
        )}
        {top.map((crop, idx) => (
          <Card
            key={crop.plant_id || crop.name}
            title={`#${idx + 1} · ${crop.name}${crop.scientific_name ? ` — ${crop.scientific_name}` : ''}`}
            status={{ status: 'ESTIMATED', source: `Engine ${recommendation?.engine_version || 'rules-v2'}` }}
            accent={idx === 0}
          >
            <div className="flex items-center gap-3">
              <span className="text-2xl font-serif font-bold text-emerald-300">{crop.score}</span>
              <div className="flex-1"><Bar value={crop.score} max={100} label="Weighted suitability (climate 40% · soil 30% · rotation 30%)" /></div>
            </div>
            <div className="grid sm:grid-cols-3 gap-2">
              <Metric label="Reference yield" value={crop.yield_t_ha ?? '—'} unit="t/ha" status={{ status: 'ESTIMATED' }} />
              <Metric label="Reference price" value={crop.price_eur_t ?? '—'} unit="EUR/t" status={{ status: 'ESTIMATED' }} />
              <Metric label="Market risk" value={crop.market_risk ?? '—'} status={{ status: 'ESTIMATED' }} />
            </div>
            <div className="grid sm:grid-cols-2 gap-3 text-[11px]">
              <ul className="space-y-1">
                {(crop.reasons?.positive || []).map((r, i) => (
                  <li key={i} className="flex gap-1.5 text-emerald-200/90">
                    <ThumbsUp className="w-3 h-3 shrink-0 mt-0.5" aria-hidden="true" />{r}
                  </li>
                ))}
              </ul>
              <ul className="space-y-1">
                {(crop.reasons?.negative || []).map((r, i) => (
                  <li key={i} className="flex gap-1.5 text-amber-200/90">
                    <ThumbsDown className="w-3 h-3 shrink-0 mt-0.5" aria-hidden="true" />{r}
                  </li>
                ))}
                {crop.reasons?.rotation ? (
                  <li className="flex gap-1.5 text-slate-300">
                    <RotateCw className="w-3 h-3 shrink-0 mt-0.5" aria-hidden="true" />{crop.reasons.rotation}
                  </li>
                ) : null}
              </ul>
            </div>
          </Card>
        ))}
        <Disclaimer>
          Scores are agronomic suitability estimates, not yields, contracts or subsidies. Validate
          with local variety trials, soil analysis and official extension advice before sowing.
        </Disclaimer>
      </div>

      <div className="space-y-4">
        <Card title="Evidence behind the score" status="mixed">
          <div className="space-y-2 text-[11px]">
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Current temperature</span>
              <span className="font-mono text-slate-200">{current.temperature_c ?? '—'} °C</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Topsoil pH</span>
              <span className="font-mono text-slate-200">{soil.profile_rows?.[0]?.ph ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Clay content</span>
              <span className="font-mono text-slate-200">{soil.profile_rows?.[0]?.clay_pct ?? '—'} %</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Soil records</span>
              <span className="font-mono text-slate-200">{soil.profile_rows?.length || 0} depth layers</span>
            </div>
          </div>
          <SourceList provenance={recommendation?.provenance} />
        </Card>

        <Card title="Uncertainty and limits">
          <ul className="space-y-1.5 text-[11px] text-slate-300 list-disc list-inside">
            <li>Reference crop climate ranges come from FAO ECOCROP-type bands.</li>
            <li>No field trial, pest pressure or input-price optimisation is included.</li>
            <li>Rotation component reads parcel history; the demo parcel has limited history.</li>
          </ul>
          <p className="flex items-center gap-1.5 text-[10px] font-mono text-slate-500 pt-2">
            <FlaskConical className="w-3 h-3" aria-hidden="true" /> Rule-engine output · ESTIMATED
          </p>
        </Card>
      </div>
    </div>
  );
}
