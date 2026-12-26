import React, { Suspense, lazy } from 'react';
import { MapPin, Satellite } from 'lucide-react';
import { ProvenancePill, Disclaimer } from '../shared';

// Heavy three.js scene stays code-split; only mounted on the first journey stage.
const UniverseScene = lazy(() => import('../../three/UniverseScene'));

/**
 * Stage 1 — Earth observation.
 * Reuses the production cinematic globe; the overlay only adds geographic
 * context for Luxembourg. The globe remains an illustrative render.
 */
export default function StageEarth({ context }) {
  const parcel = context?.parcel || {};
  const lat = parcel.latitude ?? 49.6116;
  const lon = parcel.longitude ?? 6.1319;

  return (
    <div className="relative h-full min-h-[460px]" data-testid="stage-earth">
      <Suspense
        fallback={(
          <div className="absolute inset-0 flex items-center justify-center">
            <p className="text-xs font-mono text-slate-400">Loading 3D environment…</p>
          </div>
        )}
      >
        <UniverseScene showControls={false} />
      </Suspense>

      <div className="absolute left-4 bottom-24 lg:bottom-8 z-10 max-w-xs space-y-2 pointer-events-none">
        <ProvenancePill
          entry={{
            status: 'SIMULATED',
            source: 'Illustrative planet render · public imagery texture or procedural fallback',
            method: 'three.js globe scene',
            limitations: ['Not a live satellite observation of Luxembourg.'],
          }}
        />
        <div className="rounded-xl border border-white/10 bg-black/45 backdrop-blur-md p-3 space-y-1.5">
          <p className="flex items-center gap-1.5 text-xs font-mono text-emerald-300">
            <MapPin className="w-3.5 h-3.5" aria-hidden="true" />
            Luxembourg · Gutland demonstration parcel
          </p>
          <p className="text-[11px] text-slate-300 font-mono">
            {lat.toFixed(4)}° N · {lon.toFixed(4)}° E
          </p>
          <p className="text-[11px] text-slate-400 leading-snug">
            {parcel.name || 'Luxembourg-ville'} · {parcel.area_ha ? `${parcel.area_ha} ha · ` : ''}
            {parcel.elevation_m ? `${parcel.elevation_m} m elevation` : ''}
          </p>
        </div>
        <Disclaimer>
          Camera flight narrative; the globe texture is a scientific visualization aid,
          not Earth-observation imagery of this parcel.
        </Disclaimer>
      </div>

      <div className="absolute right-4 top-20 z-10 hidden lg:flex items-center gap-1.5 text-[10px] font-mono text-slate-400 pointer-events-none">
        <Satellite className="w-3 h-3" aria-hidden="true" />
        Stage 1 → 2: zoom from planetary view to parcel scale
      </div>
    </div>
  );
}
