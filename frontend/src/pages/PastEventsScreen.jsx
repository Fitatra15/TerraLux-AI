import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid
} from 'recharts';
import {
  ArrowLeft, Calendar, ShieldAlert, Sun, CloudRain,
  Wind, Award, Activity, AlertTriangle, Info, Globe, ExternalLink, CloudOff
} from 'lucide-react';
import { apiClient, cachedGet } from '../api/client';
import ProvenanceBadge from '../components/ProvenanceBadge';

export default function PastEventsScreen() {
  const { id } = useParams();
  const [parcel, setParcel] = useState(null);
  const [dynamicEvents, setDynamicEvents] = useState([]);
  const [tavilySources, setTavilySources] = useState([]);
  const [eoSeries, setEoSeries] = useState([]);
  const [eoStatus, setEoStatus] = useState("UNAVAILABLE");
  const [eoMessage, setEoMessage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeEvent, setActiveEvent] = useState(null);

  // Real parcel-level Sentinel-2 scalar observations (Mission 1.1-D).
  // The curve is rendered ONLY from persisted REAL observations; when none exist the
  // UI shows an honest UNAVAILABLE state instead of an illustrative vegetation curve.
  const realNdviPoints = (eoSeries || [])
    .filter((s) => s.index_name === 'NDVI' && Array.isArray(s.points) && s.points.length > 0)
    .flatMap((s) =>
      s.points
        .filter((p) => typeof p.mean === 'number')
        .map((p) => ({
          date: (p.date || '').slice(0, 10),
          ndvi: Number(p.mean.toFixed(4)),
          quality: p.quality_status,
          cloudPct: p.scene_cloud_cover_pct,
          scene: p.scene_id,
        }))
    )
    .sort((a, b) => a.date.localeCompare(b.date));

  useEffect(() => {
    async function loadData() {
      if (!id) {
        setParcel(null);
        setDynamicEvents([]);
        setTavilySources([]);
        setEoSeries([]);
        setEoStatus('UNAVAILABLE');
        setEoMessage(null);
        setError(null);
        setLoading(false);
        return;
      }

      try {
        setLoading(true);
        setError(null);

        // 1. Fetch parcel info
        const p = await cachedGet(`/parcels/${id}`);
        setParcel(p);

        // 2. Fetch live dynamic events from Tavily + NASA fusion
        const res = await apiClient.get(`/parcels/${id}/dynamic-events`);
        if (res.data && Array.isArray(res.data.events)) {
          setDynamicEvents(res.data.events);
          setTavilySources(res.data.tavily_sources || []);
        } else {
          setDynamicEvents([]);
          setTavilySources([]);
        }

        // 3. Persistent REAL Sentinel-2 time series (Mission 1.1-D). Non-blocking:
        //    EO unavailability must not hide the reference event timeline.
        try {
          const eo = await apiClient.get(`/parcels/${id}/eo/timeseries`);
          setEoSeries(eo.data?.series || []);
          setEoStatus(eo.data?.data_status || 'UNAVAILABLE');
          setEoMessage(eo.data?.message || null);
        } catch (eoErr) {
          setEoSeries([]);
          setEoStatus('UNAVAILABLE');
          setEoMessage('Satellite time series unavailable for this parcel.');
        }
      } catch (e) {
        console.warn("Could not load dynamic events:", e);
        setParcel(null);
        setDynamicEvents([]);
        setTavilySources([]);
        setError(
          e?.response?.data?.detail ||
          "Historical event data unavailable for this parcel."
        );
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [id]);

  const pName = parcel?.name || 'Selected Field Domain';

  // Tooltip for the REAL Sentinel-2 NDVI series (Mission 1.1-D)
  const EoTooltip = ({ active, payload, label }) => {
    if (active && payload && payload.length) {
      const point = payload[0].payload;
      return (
        <div className="glass-panel p-4 rounded-2xl border border-white/20 shadow-2xl space-y-1.5 min-w-[220px]">
          <div className="text-xs font-mono font-bold text-emerald-400 uppercase tracking-wider">
            {label}
          </div>
          <div className="flex items-center justify-between text-xs text-slate-200">
            <span>NDVI (Sentinel-2 L2A):</span>
            <span className="font-mono font-bold text-emerald-300">{point.ndvi.toFixed(3)}</span>
          </div>
          <div className="flex items-center justify-between text-xs text-slate-300">
            <span>Quality:</span>
            <span className="font-mono text-cyan-300">{point.quality || 'n/a'}</span>
          </div>
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Scene cloud cover:</span>
            <span className="font-mono">{point.cloudPct != null ? `${point.cloudPct.toFixed(1)}%` : 'n/a'}</span>
          </div>
          <div className="text-[10px] text-slate-500 font-mono break-all" title={point.scene}>
            {point.scene}
          </div>
        </div>
      );
    }
    return null;
  };

  const eoReal = eoStatus === 'REAL' && realNdviPoints.length > 0;

  return (
    <div className="min-h-screen bg-[#06120D] text-slate-100 py-10 px-4 sm:px-6 lg:px-12 selection:bg-emerald-500/30">
      <div className="max-w-7xl mx-auto space-y-10">

        {/* Back Link + Header */}
        <div className="space-y-4">
          <Link
            to="/portfolio"
            className="inline-flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-emerald-300 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Asset Portfolio</span>
          </Link>

          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs font-mono mb-2">
                <Activity className="w-3.5 h-3.5" />
                <span>100% Dynamic Climate Anomalies & Stress Tests</span>
              </div>
              <h1 className="text-3xl sm:text-4xl lg:text-5xl font-serif text-white tracking-tight">
                Historical Shocks at <span className="italic font-serif text-emerald-300">{pName}</span>
              </h1>
              <p className="text-slate-400 text-xs sm:text-sm max-w-2xl mt-1">
                Zero hardcoded events. Live web intelligence crawled via Tavily and cross-referenced with NASA POWER, NOAA IBTrACS, and GDACS.
              </p>
            </div>

            <div className="flex items-center gap-2">
              {id ? (
                <Link
                  to={`/passport/${id}`}
                  className="px-5 py-2.5 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black font-semibold text-xs font-mono shadow-glow-mint transition-all flex items-center gap-1.5"
                >
                  <Award className="w-3.5 h-3.5" />
                  <span>View Resilience Passport</span>
                </Link>
              ) : (
                <Link
                  to="/portfolio"
                  className="px-5 py-2.5 rounded-full bg-white/10 hover:bg-white/20 text-white font-semibold text-xs font-mono transition-all flex items-center gap-1.5"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Select a parcel</span>
                </Link>
              )}
            </div>
          </div>
          {!loading && !id && (
            <div className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 text-xs font-mono text-slate-300">
              No parcel selected. Open a parcel from your portfolio to load its historical events.
            </div>
          )}
          {!loading && error && (
            <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs font-mono text-amber-200">
              {error}
            </div>
          )}
        </div>

        {/* ======================================================== */}
        {/* REAL Sentinel-2 NDVI time series (Mission 1.1-D)        */}
        {/* Empty honest UNAVAILABLE state when no acquisition exists */}
        {/* ======================================================== */}
        <div className="glass-card rounded-3xl p-6 sm:p-8 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-xl font-serif text-white flex flex-wrap items-center gap-2">
                <span>Parcel Vegetation Index (NDVI) — Sentinel-2 L2A</span>
                <ProvenanceBadge theme="dark" status={eoReal ? 'REAL' : 'UNAVAILABLE'} />
              </h2>
              <p className="text-xs text-slate-400 font-mono">
                {eoReal
                  ? `${realNdviPoints.length} persisted REAL acquisition(s); descriptive trend only, not a certified vegetation index health verdict.`
                  : (eoMessage || 'No REAL Sentinel-2 acquisition persisted for this parcel yet.')}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
              <span className="flex items-center gap-1.5 text-slate-300">
                <span className="w-3 h-3 rounded-full bg-emerald-400 shadow-glow-mint"></span>
                <span>Observed NDVI mean</span>
              </span>
            </div>
          </div>

          {eoReal ? (
            <div className="w-full h-80 sm:h-96">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={realNdviPoints} margin={{ top: 20, right: 20, left: -10, bottom: 0 }}>
                  <defs>
                    <linearGradient id="ndviGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#4ADE80" stopOpacity={0.6} />
                      <stop offset="95%" stopColor="#10B981" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255, 255, 255, 0.05)" />
                  <XAxis
                    dataKey="date"
                    stroke="rgba(255, 255, 255, 0.3)"
                    tick={{ fill: '#94a3b8', fontSize: 11, fontFamily: 'monospace' }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[-0.1, 1.0]}
                    stroke="rgba(255, 255, 255, 0.3)"
                    tick={{ fill: '#94a3b8', fontSize: 11, fontFamily: 'monospace' }}
                    tickLine={false}
                  />
                  <Tooltip content={<EoTooltip />} />
                  <Area
                    type="monotone"
                    dataKey="ndvi"
                    stroke="#4ADE80"
                    strokeWidth={3}
                    fillOpacity={1}
                    fill="url(#ndviGradient)"
                    dot={{ r: 3, fill: '#4ADE80' }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-white/15 p-8 text-center space-y-3">
              <CloudOff className="w-8 h-8 text-slate-500 mx-auto" />
              <p className="text-sm text-slate-300">
                Real NDVI time series is not available for this parcel yet.
              </p>
              <p className="text-xs text-slate-500 font-mono max-w-xl mx-auto">
                Configure Copernicus Data Space credentials and run a satellite acquisition;
                persisted REAL scenes replace this empty state. No illustrative vegetation curve
                is displayed in the meantime.
              </p>
            </div>
          )}
        </div>

        {/* ======================================================== */}
        {/* DYNAMIC TIMELINE & CARDS (Tavily + NASA Fused)          */}
        {/* ======================================================== */}
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-2xl font-serif text-white flex flex-wrap items-center gap-2">
                Chronicle of Climate Shocks & Anomalies
                <ProvenanceBadge theme="dark" status="ESTIMATED" />
              </h2>
              <p className="text-xs text-slate-400 font-mono">
                Reference historical events synthesized from NASA POWER, NOAA IBTrACS and open-web records; not a live forecast.
              </p>
            </div>
            {tavilySources.length > 0 && (
              <div className="flex items-center gap-2 text-xs font-mono text-cyan-300 bg-cyan-950/40 px-3 py-1.5 rounded-xl border border-cyan-500/30">
                <Globe className="w-3.5 h-3.5" />
                <span>Web Sources Verified via Tavily</span>
              </div>
            )}
          </div>

          <div className="relative">
            <div className="hidden lg:block absolute top-7 left-10 right-10 h-0.5 border-t-2 border-dashed border-emerald-500/30 z-0" />

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 relative z-10">
              {dynamicEvents.map((evt, i) => (
                <div
                  key={i}
                  onClick={() => setActiveEvent(evt)}
                  className={`cursor-pointer rounded-3xl glass-card glass-card-hover p-6 flex flex-col justify-between space-y-4 ${
                    activeEvent?.title === evt.title ? 'border-emerald-400/80 shadow-glow-mint' : ''
                  }`}
                >
                  {/* Node icon & Year Header */}
                  <div className="flex items-center justify-between">
                    <div className="w-12 h-12 rounded-2xl bg-white/10 border border-white/20 flex items-center justify-center text-2xl shadow-inner backdrop-blur-xl">
                      {evt.icon || '⚠️'}
                    </div>
                    <span className="text-xs font-mono font-bold px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-300">
                      {evt.year}
                    </span>
                  </div>

                  {/* Title & Impact */}
                  <div className="space-y-1.5">
                    <h3 className="text-base font-serif font-bold text-white leading-tight">
                      {evt.title}
                    </h3>
                    <p className="text-xs text-amber-300/90 font-mono font-medium">
                      {evt.impact}
                    </p>
                  </div>

                  {/* Source & Strategy Note */}
                  <div className="pt-3 border-t border-white/[0.08] text-[11px] text-slate-400 font-light space-y-1">
                    <div className="font-mono text-slate-500 truncate" title={evt.source}>
                      {evt.source}
                    </div>
                    <div className="text-emerald-400/90">
                      💡 Resilience strategy active for this shock profile
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
