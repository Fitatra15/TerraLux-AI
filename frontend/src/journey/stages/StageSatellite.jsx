import React, { useState } from 'react';
import { Layers, Crop, MapPinned } from 'lucide-react';
import { Card, Metric, ProvenancePill, SourceList, Disclaimer, Bar } from '../shared';

/**
 * Stage 2 — Satellite intelligence (illustrative parcel layer).
 * Boundaries and the vegetation signature are schematic SIMULATED overlays;
 * REAL soil evidence comes from the SoilGrids-backed parcel record. Live EO
 * acquisition would require tasking and is never presented here as REAL.
 */
const FIELDS = [
  { id: 'F1', name: 'North meadow', ndvi: 0.62, x: 14, y: 16, w: 118, h: 78, crop: 'Permanent grass' },
  { id: 'F2', name: 'Rapeseed block', ndvi: 0.74, x: 142, y: 16, w: 112, h: 78, crop: 'Winter rapeseed' },
  { id: 'F3', name: 'Cereal terrace', ndvi: 0.55, x: 268, y: 16, w: 118, h: 78, crop: 'Winter wheat' },
  { id: 'F4', name: 'Root-crop plot', ndvi: 0.48, x: 14, y: 112, w: 118, h: 96, crop: 'Sugar beet' },
  { id: 'F5', name: 'Legume strip', ndvi: 0.68, x: 142, y: 112, w: 112, h: 96, crop: 'Winter barley' },
  { id: 'F6', name: 'Hedgerow margin', ndvi: 0.58, x: 268, y: 112, w: 118, h: 96, crop: 'Agroforestry edge' },
];

function ndviTint(value) {
  if (value >= 0.66) return '#1f7a4d';
  if (value >= 0.55) return '#3f9d58';
  return '#8a9a4a';
}

export default function StageSatellite({ soil }) {
  const [selectedId, setSelectedId] = useState('F2');
  const field = FIELDS.find((f) => f.id === selectedId) || FIELDS[0];
  const topSoil = soil?.profile_rows?.[0] || {};

  return (
    <div className="grid gap-4 lg:grid-cols-[1.25fr_1fr] items-start" data-testid="stage-satellite">
      <Card
        title="Illustrative parcel layer — Luxembourg demonstration site"
        status={{ status: 'SIMULATED', source: 'Schematic field boundaries and vegetation tint' }}
      >
        <svg viewBox="0 0 400 228" className="w-full rounded-xl bg-[#041019] border border-white/10" role="img" aria-label="Schematic parcel map with six fields">
          <rect x="0" y="0" width="400" height="228" fill="#061522" />
          {FIELDS.map((f) => (
            <g key={f.id} onClick={() => setSelectedId(f.id)} className="cursor-pointer">
              <rect
                x={f.x} y={f.y} width={f.w} height={f.h} rx={8}
                fill={ndviTint(f.ndvi)}
                opacity={selectedId === f.id ? 0.95 : 0.55}
                stroke={selectedId === f.id ? '#6ee7b7' : 'rgba(255,255,255,0.18)'}
                strokeWidth={selectedId === f.id ? 2 : 1}
              />
              <text x={f.x + 10} y={f.y + 20} fill="#e7f6ee" fontSize="10" fontFamily="monospace">{f.id}</text>
              <text x={f.x + 10} y={f.y + f.h - 10} fill="#cfe9d8" fontSize="9" fontFamily="monospace">NDVI {f.ndvi.toFixed(2)}</text>
            </g>
          ))}
          <circle cx="200" cy="114" r="3" fill="#fbbf24" />
          <text x="208" y="118" fill="#fde68a" fontSize="9" fontFamily="monospace">farmstead</text>
        </svg>

        <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
          <span>Low vegetation</span>
          <div className="flex items-center gap-1">
            <span className="w-3 h-2 rounded-sm" style={{ background: '#8a9a4a' }} />
            <span className="w-3 h-2 rounded-sm" style={{ background: '#3f9d58' }} />
            <span className="w-3 h-2 rounded-sm" style={{ background: '#1f7a4d' }} />
          </div>
          <span>Dense vegetation</span>
        </div>
        <Disclaimer>
          Field polygons and NDVI tint are illustrative screen geometry. A genuine vegetation
          index requires Sentinel-2 / Landsat surface-reflectance acquisition with cloud masking.
        </Disclaimer>
      </Card>

      <div className="space-y-4">
        <Card title={`Selected parcel — ${field.name}`} status={{ status: 'SIMULATED' }} accent>
          <div className="flex items-center gap-2 text-xs text-slate-300">
            <MapPinned className="w-3.5 h-3.5 text-emerald-300" aria-hidden="true" />
            {field.crop} · sample parcel {field.id}
          </div>
          <Metric label="Vegetation index (illustrative NDVI)" value={field.ndvi.toFixed(2)} status={{ status: 'SIMULATED' }} note="Colour-coded biomass proxy only." />
          <Bar value={field.ndvi} max={0.9} label="Relative canopy vigour" />
          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              onClick={() => setSelectedId(field.id === 'F1' ? 'F2' : 'F1')}
              className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 hover:border-emerald-300/40 transition-colors"
            >
              Toggle sample parcel
            </button>
          </div>
        </Card>

        <Card title="Real soil evidence for this location" status={soil?.data_status || 'UNAVAILABLE'}>
          <div className="grid grid-cols-2 gap-2">
            <Metric label="Topsoil pH" value={topSoil.ph ?? '—'} status={{ status: 'REAL' }} />
            <Metric label="Clay" value={topSoil.clay_pct ?? '—'} unit="%" status={{ status: 'REAL' }} />
            <Metric label="SOC" value={topSoil.soc_pct ?? '—'} unit="%" status={{ status: 'REAL' }} />
            <Metric label="WRB class" value={topSoil.wrb_class ?? '—'} status={{ status: 'REAL' }} />
          </div>
          <SourceList provenance={soil?.provenance} />
          <p className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5" aria-hidden="true" />
            ISRIC SoilGrids point extraction + seeded soil profile rows.
          </p>
          <p className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Crop className="w-3.5 h-3.5" aria-hidden="true" />
            Crop zoning uses these soils together with the climate stage below.
          </p>
        </Card>
      </div>
    </div>
  );
}
