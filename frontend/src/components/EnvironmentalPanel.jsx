import React, { useEffect, useState } from 'react';
import { Leaf, ShieldAlert, Sprout, Info } from 'lucide-react';
import { apiClient } from '../api/client';
import ProvenanceBadge from './ProvenanceBadge';

/**
 * Mission 1.8 — Environmental dossier panel.
 * REAL Sentinel-2 NDVI evidence is separated from ESTIMATED biomass and cover-class rules.
 * The panel explicitly shows UNAVAILABLE external registries and refuses carbon-credit claims.
 */
export default function EnvironmentalPanel({ parcelId }) {
  const [dossier, setDossier] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const res = await apiClient.get(`/parcels/${parcelId}/environmental/dossier`);
        if (!cancelled) setDossier(res.data);
      } catch (e) {
        if (!cancelled) setError(e.response?.data?.detail || 'Unable to load environmental dossier.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    if (parcelId) load();
    return () => { cancelled = true; };
  }, [parcelId]);

  if (loading) {
    return (
      <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm text-xs text-gray-500">
        Loading environmental dossier…
      </div>
    );
  }
  if (error) {
    return (
      <div className="bg-white rounded-3xl p-5 border border-red-100 shadow-sm text-xs text-red-600">
        {error}
      </div>
    );
  }
  if (!dossier) return null;

  const cover = dossier.land_cover || {};
  const changes = dossier.ndvi_changes || {};
  const biomass = dossier.biomass || {};
  const species = dossier.species || {};

  return (
    <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
          <Leaf className="w-4 h-4 text-accent" /> Environmental monitoring dossier
        </h3>
        <ProvenanceBadge status={dossier.conclusion_status} theme="light" />
      </div>

      <div className="grid md:grid-cols-3 gap-3 text-xs">
        <div className="bg-gray-50 rounded-2xl p-3 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-gray-700">Land-cover baseline</span>
            <ProvenanceBadge status={cover.data_status} theme="light" />
          </div>
          {cover.latest ? (
            <>
              <div>Latest NDVI: <strong>{cover.latest.ndvi_mean}</strong></div>
              <div className="text-gray-500">Scene {cover.latest.scene_id}</div>
              <div className="text-gray-600">{cover.cover_class}</div>
            </>
          ) : (
            <p className="text-gray-500">No REAL NDVI acquisition persisted; baseline withheld.</p>
          )}
        </div>

        <div className="bg-gray-50 rounded-2xl p-3 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-gray-700">Temporal NDVI change</span>
            <ProvenanceBadge status={changes.data_status} theme="light" />
          </div>
          {changes.alerts?.length ? (
            changes.alerts.map((a) => (
              <div key={a.type} className="flex items-start gap-1 text-amber-700">
                <ShieldAlert className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                <span>{a.type} ({a.delta_ndvi}); inspect and verify with cloud-free scenes.</span>
              </div>
            ))
          ) : (
            <p className="text-gray-500">
              {changes.note || 'No decline alert between the available acquisitions.'}
            </p>
          )}
        </div>

        <div className="bg-gray-50 rounded-2xl p-3 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-gray-700">Indicative biomass proxy</span>
            <ProvenanceBadge status={biomass.data_status} theme="light" />
          </div>
          <div>AGB: <strong>{biomass.above_ground_biomass_t_ha} t/ha</strong></div>
          <div className="text-gray-500">
            CO₂e estimate {biomass.co2e_tonnes_equivalent_estimate} t (±{biomass.uncertainty_band_pct}%)
          </div>
        </div>
      </div>

      <div className="flex items-start gap-2 text-[11px] text-gray-600 bg-blue-50 border border-blue-100 rounded-xl p-3">
        <Sprout className="w-3.5 h-3.5 text-blue-500 shrink-0 mt-0.5" />
        <span>
          {species.invasive_species?.length || 0} curated invasive species for {species.country};
          legal protected-area and CITES checks remain <strong>external-registry UNAVAILABLE</strong>.
        </span>
      </div>

      <div className="flex items-start gap-2 text-[11px] text-gray-600 bg-amber-50 border border-amber-100 rounded-xl p-3">
        <Info className="w-3.5 h-3.5 text-amber-500 shrink-0 mt-0.5" />
        <span>{biomass.disclaimer}</span>
      </div>
    </div>
  );
}
