import React, { useEffect, useState } from 'react';
import { TrendingUp, Droplets, Thermometer, ShieldAlert, Loader2 } from 'lucide-react';
import { apiClient } from '../api/client';
import ProvenanceBadge from '../components/ProvenanceBadge';

/**
 * Mission 1.3 — Climate Intelligence panel.
 * Consumes observed-history NASA POWER indices only: GDD, FAO-56 Hargreaves water
 * balance, recent anomalies and rule alerts. Every card carries its provenance status;
 * a fully unavailable upstream renders an honest empty state instead of fake values.
 */
export default function ClimatePanel({ parcelId }) {
  const [gdd, setGdd] = useState(null);
  const [balance, setBalance] = useState(null);
  const [anomaly, setAnomaly] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const [g, b, a, al] = await Promise.allSettled([
          apiClient.get(`/parcels/${parcelId}/climate/gdd`),
          apiClient.get(`/parcels/${parcelId}/climate/water-balance`),
          apiClient.get(`/parcels/${parcelId}/climate/anomalies`),
          apiClient.get(`/parcels/${parcelId}/climate/alerts`),
        ]);
        if (cancelled) return;
        setGdd(g.status === 'fulfilled' ? g.value.data : null);
        setBalance(b.status === 'fulfilled' ? b.value.data : null);
        setAnomaly(a.status === 'fulfilled' ? a.value.data : null);
        setAlerts(al.status === 'fulfilled' ? al.value.data?.alerts || [] : []);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    if (parcelId) load();
    return () => { cancelled = true; };
  }, [parcelId]);

  const anyReal =
    gdd?.data_status === 'REAL' ||
    balance?.data_status === 'REAL' ||
    anomaly?.status === 'REAL';
  const badgeStatus = anyReal ? 'REAL' : 'UNAVAILABLE';

  return (
    <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
          <Thermometer className="w-4 h-4 text-accent" /> Climate Intelligence (observed history)
        </h3>
        <ProvenanceBadge status={badgeStatus} theme="light" />
      </div>

      {loading && (
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading observed climate indices…
        </div>
      )}

      {!loading && !anyReal && (
        <p className="text-[11px] text-gray-500 bg-gray-50 border border-dashed border-gray-200 rounded-xl p-3">
          NASA POWER observed climate series is currently unavailable for this parcel. GDD,
          water balance and alerts are hidden rather than estimated.
        </p>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <div className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-100 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-bold text-emerald-800 flex items-center gap-1">
              <TrendingUp className="w-3.5 h-3.5" /> Growing Degree Days
            </span>
            <ProvenanceBadge status={gdd?.data_status || 'UNAVAILABLE'} theme="light" />
          </div>
          <div className="text-lg font-bold text-emerald-900 font-mono">
            {gdd?.data_status === 'REAL' ? gdd.cumulative_gdd : '—'}
          </div>
          <div className="text-[10px] text-emerald-700">
            Base {gdd?.base_temp_c ?? '—'} °C{gdd?.crop ? ` · ${gdd.crop}` : ''} · {gdd?.days_observed ?? 0} observed days
          </div>
        </div>

        <div className="p-3 rounded-xl bg-sky-50/60 border border-sky-100 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-bold text-sky-800 flex items-center gap-1">
              <Droplets className="w-3.5 h-3.5" /> Water balance (ET0)
            </span>
            <ProvenanceBadge status={balance?.data_status || 'UNAVAILABLE'} theme="light" />
          </div>
          {balance?.data_status === 'REAL' ? (
            <>
              <div className="flex justify-between"><span className="text-sky-700">Storage</span><b className="font-mono">{balance.final_storage_mm} mm</b></div>
              <div className="flex justify-between"><span className="text-sky-700">Cumulative deficit</span><b className="font-mono">{balance.cumulative_deficit_mm} mm</b></div>
              <div className="flex justify-between"><span className="text-sky-700">Surplus</span><b className="font-mono">{balance.cumulative_surplus_mm} mm</b></div>
            </>
          ) : (
            <div className="text-[10px] text-sky-700">Observed rainfall / ET0 series unavailable.</div>
          )}
        </div>

        <div className="p-3 rounded-xl bg-amber-50/60 border border-amber-100 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-bold text-amber-800 flex items-center gap-1">
              <Thermometer className="w-3.5 h-3.5" /> Recent anomaly
            </span>
            <ProvenanceBadge status={anomaly?.status || 'UNAVAILABLE'} theme="light" />
          </div>
          {anomaly?.status === 'REAL' ? (
            <>
              <div className="text-lg font-bold text-amber-900 font-mono">{anomaly.label}</div>
              <div className="text-[10px] text-amber-700">
                z = {anomaly.z_score ?? 'n/a'} · Δ {anomaly.deviation_c ?? '—'} °C vs record month
              </div>
            </>
          ) : (
            <div className="text-[10px] text-amber-700">Not enough observed history for an anomaly score.</div>
          )}
        </div>
      </div>

      {alerts.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-[10px] font-bold text-gray-500 uppercase flex items-center gap-1">
            <ShieldAlert className="w-3.5 h-3.5" /> Observed-history alerts
          </div>
          {alerts.map((a, i) => (
            <div
              key={i}
              className={`text-[11px] rounded-lg px-2 py-1.5 border ${
                a.severity === 'critical'
                  ? 'bg-red-50 border-red-100 text-red-800'
                  : 'bg-amber-50 border-amber-100 text-amber-800'
              }`}
            >
              <b>{a.title}</b> — {a.evidence}
              <span className="ml-2 text-[10px] opacity-70">[{a.status}]</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
