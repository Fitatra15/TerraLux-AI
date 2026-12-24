import React, { useState, useEffect, useCallback } from 'react';
import { Satellite, Search, Cloud, AlertCircle, CheckCircle2, Loader2, RefreshCw } from 'lucide-react';
import { apiClient } from '../api/client';
import ProvenanceBadge from './ProvenanceBadge';

function formatIsoDate(date) {
  return date.toISOString().slice(0, 10);
}

export default function EarthObservationPanel({ parcelId, hasGeometry }) {
  const today = new Date();
  const sixtyDaysAgo = new Date(today.getTime() - 60 * 24 * 3600 * 1000);

  const [eoStatus, setEoStatus] = useState(null);
  const [startDate, setStartDate] = useState(formatIsoDate(sixtyDaysAgo));
  const [endDate, setEndDate] = useState(formatIsoDate(today));
  const [maxCloud, setMaxCloud] = useState(60);

  const [searching, setSearching] = useState(false);
  const [scenes, setScenes] = useState(null);
  const [searchError, setSearchError] = useState(null);

  const [acquiringSceneId, setAcquiringSceneId] = useState(null);
  const [acquireNotice, setAcquireNotice] = useState(null);

  const [observations, setObservations] = useState([]);
  const [loadingObs, setLoadingObs] = useState(false);

  const [olderObsId, setOlderObsId] = useState('');
  const [newerObsId, setNewerObsId] = useState('');
  const [comparing, setComparing] = useState(false);
  const [compareResult, setCompareResult] = useState(null);
  const [compareError, setCompareError] = useState(null);

  const loadStatusAndObservations = useCallback(async () => {
    try {
      const statusRes = await apiClient.get('/eo/status');
      setEoStatus(statusRes.data);
    } catch {
      setEoStatus(null);
    }
    if (!parcelId) return;
    setLoadingObs(true);
    try {
      const obsRes = await apiClient.get(`/parcels/${parcelId}/eo/observations`);
      const rows = Array.isArray(obsRes.data?.observations) ? obsRes.data.observations : [];
      setObservations(rows);
      const eligible = rows
        .filter((o) => o.data_status === 'REAL' && o.quality_status === 'VALID')
        .sort((a, b) => String(a.acquired_at).localeCompare(String(b.acquired_at)));
      if (eligible.length >= 2) {
        setOlderObsId(eligible[0].id);
        setNewerObsId(eligible[eligible.length - 1].id);
      }
    } catch {
      setObservations([]);
    } finally {
      setLoadingObs(false);
    }
  }, [parcelId]);

  useEffect(() => {
    loadStatusAndObservations();
  }, [loadStatusAndObservations]);

  const handleSearchScenes = async (e) => {
    e.preventDefault();
    setSearching(true);
    setSearchError(null);
    setAcquireNotice(null);
    try {
      const res = await apiClient.get(`/parcels/${parcelId}/eo/scenes`, {
        params: {
          start_date: startDate,
          end_date: endDate,
          max_cloud: maxCloud,
          limit: 10,
        },
      });
      setScenes(Array.isArray(res.data?.scenes) ? res.data.scenes : []);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setSearchError(detail || 'Unable to search Sentinel-2 scenes from Copernicus CDSE.');
      setScenes(null);
    } finally {
      setSearching(false);
    }
  };

  const handleRequestObservation = async (sceneId) => {
    setAcquiringSceneId(sceneId);
    setAcquireNotice(null);
    try {
      const res = await apiClient.post(`/parcels/${parcelId}/eo/acquisitions`, {
        scene_id: sceneId,
        indices: ['NDVI', 'NDMI', 'NDWI', 'EVI'],
      });
      if (res.data?.status === 'OK') {
        setAcquireNotice({
          type: 'success',
          text: res.data.message || `Processed Sentinel-2 scene ${sceneId}.`,
        });
        await loadStatusAndObservations();
      } else {
        setAcquireNotice({
          type: 'warning',
          text: res.data?.message || 'Scene could not be processed with sufficient valid coverage.',
        });
      }
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setAcquireNotice({
        type: 'error',
        text: detail || 'Sentinel-2 band acquisition is currently unavailable.',
      });
    } finally {
      setAcquiringSceneId(null);
    }
  };

  const handleCompareObservations = async (e) => {
    e.preventDefault();
    if (!olderObsId || !newerObsId || olderObsId === newerObsId) {
      setCompareError('Select two different valid observations of the same index.');
      setCompareResult(null);
      return;
    }
    setComparing(true);
    setCompareError(null);
    setCompareResult(null);
    try {
      const res = await apiClient.post(`/parcels/${parcelId}/eo/compare`, {
        older_observation_id: olderObsId,
        newer_observation_id: newerObsId,
      });
      setCompareResult(res.data);
    } catch (err) {
      setCompareError(err?.response?.data?.detail || 'Temporal comparison could not be computed.');
    } finally {
      setComparing(false);
    }
  };

  const acqConnected = Boolean(eoStatus?.satellite_acquisition_connected);
  const comparableObservations = observations.filter(
    (o) => o.data_status === 'REAL' && o.quality_status === 'VALID'
  );

  return (
    <section className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-gray-100 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-emerald-50 flex items-center justify-center text-emerald-700">
            <Satellite className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-forest">
              Earth Observation — Copernicus Sentinel-2 L2A
            </h2>
            <p className="text-xs text-gray-500">
              Public STAC scene discovery & parcel-masked NDVI / NDMI / NDWI / EVI processing (CDSE)
            </p>
          </div>
        </div>

        <ProvenanceBadge
          provenance={eoStatus?.provenance}
          status={acqConnected ? 'REAL' : 'UNAVAILABLE'}
          theme="light"
        />
      </div>

      {!hasGeometry && (
        <div className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <span>
            Save a parcel polygon boundary first (click <strong>Draw Boundary</strong> on the map) before searching or requesting parcel-level Sentinel-2 observations.
          </span>
        </div>
      )}

      {eoStatus && !acqConnected && (
        <div className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-slate-50 border border-slate-200 text-xs text-slate-700">
          <AlertCircle className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
          <span>
            <strong>Public scene discovery is available.</strong> Automated Sentinel-2 band acquisition is currently <strong>UNAVAILABLE</strong> until <code>CDSE_CLIENT_ID</code> and <code>CDSE_CLIENT_SECRET</code> are configured on the server. No synthetic satellite image or chart is displayed.
          </span>
        </div>
      )}

      {/* Search Form */}
      <form onSubmit={handleSearchScenes} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
        <div>
          <label className="block text-[11px] font-semibold text-gray-600 mb-1">Start date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            required
            className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs text-gray-800 bg-white focus:outline-none focus:border-emerald-600"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-gray-600 mb-1">End date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            required
            className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs text-gray-800 bg-white focus:outline-none focus:border-emerald-600"
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-gray-600 mb-1">
            Max tile cloud cover ({maxCloud}%)
          </label>
          <input
            type="range"
            min="0"
            max="100"
            value={maxCloud}
            onChange={(e) => setMaxCloud(Number(e.target.value))}
            className="w-full accent-emerald-600"
          />
        </div>
        <button
          type="submit"
          disabled={!hasGeometry || searching}
          className="px-4 py-2.5 rounded-xl bg-forest hover:bg-forest-dark disabled:opacity-50 text-sand text-xs font-bold flex items-center justify-center gap-1.5 transition-colors"
        >
          {searching ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
          <span>{searching ? 'Searching...' : 'Search Scenes'}</span>
        </button>
      </form>

      {searchError && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-800">
          {searchError}
        </div>
      )}

      {acquireNotice && (
        <div
          className={`p-3 rounded-xl text-xs border flex items-start gap-2 ${
            acquireNotice.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
              : acquireNotice.type === 'warning'
              ? 'bg-amber-50 border-amber-200 text-amber-900'
              : 'bg-red-50 border-red-200 text-red-800'
          }`}
        >
          {acquireNotice.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          )}
          <span>{acquireNotice.text}</span>
        </div>
      )}

      {/* Discovered STAC Scenes */}
      {scenes !== null && (
        <div className="space-y-2">
          <div className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
            Discovered Sentinel-2 L2A Scenes ({scenes.length}) — metadata only until acquired
          </div>
          {scenes.length === 0 ? (
            <p className="text-xs text-gray-500 bg-gray-50 border border-gray-200 rounded-xl p-3">
              No Sentinel-2 L2A scenes matched the selected date range and tile cloud-cover threshold.
            </p>
          ) : (
            <div className="divide-y divide-gray-100 border border-gray-200 rounded-2xl overflow-hidden">
              {scenes.map((scene) => (
                <div
                  key={scene.scene_id}
                  className="p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-white hover:bg-gray-50"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="font-mono text-[11px] font-bold text-gray-800 truncate">
                      {scene.scene_id}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-gray-500">
                      <span>{scene.acquired_at?.slice(0, 19).replace('T', ' ')} UTC</span>
                      <span>•</span>
                      <span className="inline-flex items-center gap-1">
                        <Cloud className="w-3 h-3" />
                        Tile cloud: <b>{scene.cloud_cover_pct ?? '—'}%</b>
                      </span>
                      {scene.processing_baseline && (
                        <>
                          <span>•</span>
                          <span>PB {scene.processing_baseline}</span>
                        </>
                      )}
                      <span>•</span>
                      <span className="uppercase font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                        {scene.scene_status}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={acquiringSceneId === scene.scene_id || !scene.required_bands_present}
                    onClick={() => handleRequestObservation(scene.scene_id)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-[11px] font-semibold shrink-0 inline-flex items-center gap-1"
                  >
                    {acquiringSceneId === scene.scene_id ? (
                      <>
                        <Loader2 className="w-3 h-3 animate-spin" />
                        <span>Acquiring...</span>
                      </>
                    ) : (
                      <span>Request Observation</span>
                    )}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Persisted Observations */}
      <div className="space-y-2 pt-2 border-t border-gray-100">
        <div className="flex items-center justify-between">
          <div className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
            Persisted Parcel Observations ({observations.length})
          </div>
          <button
            type="button"
            onClick={loadStatusAndObservations}
            className="text-[11px] text-gray-500 hover:text-forest inline-flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${loadingObs ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>

        {observations.length === 0 ? (
          <p className="text-xs text-gray-500 bg-gray-50 border border-dashed border-gray-200 rounded-xl p-3">
            No real Sentinel-2 observations have been acquired for this parcel yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {observations.map((obs) => (
              <div
                key={obs.id}
                className="p-3.5 rounded-2xl border border-gray-200 bg-gray-50 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <span className="text-sm font-black text-forest font-mono">{obs.index_name}</span>
                    <span className="ml-2 text-[10px] font-mono text-gray-500">
                      {obs.acquired_at?.slice(0, 10)} • {obs.resolution_m} m
                    </span>
                  </div>
                  <ProvenanceBadge
                    provenance={obs.provenance}
                    status={obs.data_status}
                    theme="light"
                  />
                </div>
                <div className="grid grid-cols-3 gap-2 text-[11px] font-mono text-gray-700">
                  <div>Mean: <b>{obs.stats?.mean ?? '—'}</b></div>
                  <div>Median: <b>{obs.stats?.median ?? '—'}</b></div>
                  <div>Std: <b>{obs.stats?.std ?? '—'}</b></div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-gray-500 pt-1 border-t border-gray-200">
                  <span>
                    Valid px: <b>{obs.valid_pixel_ratio != null ? `${(obs.valid_pixel_ratio * 100).toFixed(1)}%` : '—'}</b>
                  </span>
                  <span>
                    Parcel cloud/shadow: <b>{obs.parcel_cloud_shadow_ratio != null ? `${(obs.parcel_cloud_shadow_ratio * 100).toFixed(1)}%` : '—'}</b>
                  </span>
                  <span className="font-mono uppercase">{obs.quality_status}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
      {/* Mission 1.1-E: Scalar temporal comparison */}
      <div className="space-y-2 pt-2 border-t border-gray-100">
        <div className="text-[11px] font-bold uppercase tracking-wider text-gray-500">
          Temporal Comparison (scalar indices; pixel differencing not available)
        </div>
        {comparableObservations.length < 2 ? (
          <p className="text-xs text-gray-500 bg-gray-50 border border-dashed border-gray-200 rounded-xl p-3">
            At least two REAL, VALID observations of the same index are required before a temporal
            comparison can be computed. No synthetic change signal is displayed.
          </p>
        ) : (
          <form onSubmit={handleCompareObservations} className="grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
            <div>
              <label className="block text-[11px] font-semibold text-gray-600 mb-1">Earlier observation</label>
              <select
                value={olderObsId}
                onChange={(e) => setOlderObsId(e.target.value)}
                className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs bg-white"
              >
                {comparableObservations.map((o) => (
                  <option key={`old-${o.id}`} value={o.id}>
                    {o.index_name} • {o.acquired_at?.slice(0, 10)} • mean {o.stats?.mean ?? '—'}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-gray-600 mb-1">Later observation</label>
              <select
                value={newerObsId}
                onChange={(e) => setNewerObsId(e.target.value)}
                className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs bg-white"
              >
                {comparableObservations.map((o) => (
                  <option key={`new-${o.id}`} value={o.id}>
                    {o.index_name} • {o.acquired_at?.slice(0, 10)} • mean {o.stats?.mean ?? '—'}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              disabled={comparing || !olderObsId || !newerObsId}
              className="px-4 py-2.5 rounded-xl bg-forest hover:bg-forest-dark disabled:opacity-50 text-sand text-xs font-bold inline-flex items-center gap-1.5"
            >
              {comparing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              <span>Compare</span>
            </button>
          </form>
        )}

        {compareError && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-800">{compareError}</div>
        )}

        {compareResult && (
          <div className="p-3.5 rounded-2xl border border-gray-200 bg-gray-50 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono font-bold text-forest">
                {compareResult.index_name || 'INDEX'} • {compareResult.comparison_status}
              </span>
              <ProvenanceBadge
                provenance={compareResult.provenance}
                status={compareResult.eligible ? 'REAL' : 'UNAVAILABLE'}
                theme="light"
              />
            </div>
            {compareResult.eligible ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono text-gray-700">
                <div>Δ mean: <b>{compareResult.delta_mean?.toFixed(3) ?? '—'}</b></div>
                <div>Δ median: <b>{compareResult.delta_median?.toFixed(3) ?? '—'}</b></div>
                <div>Gap (days): <b>{compareResult.gap_days ?? '—'}</b></div>
                <div>Alert candidate: <b>{compareResult.alert_candidate ? 'YES' : 'no'}</b></div>
              </div>
            ) : (
              <ul className="list-disc pl-5 text-gray-600 space-y-0.5">
                {(compareResult.reasons || []).map((reason) => <li key={reason}>{reason}</li>)}
              </ul>
            )}
            <p className="text-[10px] text-gray-500">
              Scalar mean/median deltas only. Pixel-level vegetation change requires acquired rasters and
              external field inspection before any agronomic alert.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
