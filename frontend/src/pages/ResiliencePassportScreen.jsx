import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { 
  ArrowLeft, Download, Award, ShieldCheck, CheckCircle2, 
  QrCode, FileText, Share2, Sparkles, Lock, ExternalLink, RefreshCw
} from 'lucide-react';
import { cachedGet, apiClient, downloadAuthenticatedFile } from '../api/client';
import RadialProgress from '../components/RadialProgress';
import ProvenanceBadge from '../components/ProvenanceBadge';

export default function ResiliencePassportScreen() {
  const { id } = useParams();
  const [passport, setPassport] = useState(null);
  const [parcel, setParcel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [downloading, setDownloading] = useState(false);
  const [copiedHash, setCopiedHash] = useState(false);

  const fetchPassport = async () => {
    if (!id) {
      setPassport(null);
      setParcel(null);
      setError(null);
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      setError(null);

      const pData = await cachedGet(`/parcels/${id}`);
      setParcel(pData);

      const res = await apiClient.post(`/passport/${id}`);
      setPassport(res.data);
    } catch (e) {
      console.error("Failed to load resilience passport:", e);
      setPassport(null);
      setParcel(null);
      setError(
        e?.response?.data?.detail ||
        "Passport data is unavailable or access is not authorized."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPassport();
  }, [id]);

  const handleDownloadPdf = async () => {
    if (!id && !passport?.parcel_id) return;
    setDownloading(true);
    const targetId = id || passport.parcel_id;
    try {
      await downloadAuthenticatedFile(`/passport/${targetId}/pdf`, `passport_${String(targetId).slice(0, 8)}.pdf`);
    } catch (e) {
      alert("Error opening the internal PDF.");
    } finally {
      setDownloading(false);
    }
  };

  const handleCopyHash = () => {
    if (passport?.content_hash) {
      navigator.clipboard.writeText(passport.content_hash);
      setCopiedHash(true);
      setTimeout(() => setCopiedHash(false), 2000);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#06120D] text-slate-100 py-20 px-4 flex items-center justify-center">
        <div className="flex items-center gap-3 text-sm font-mono text-slate-300">
          <RefreshCw className="w-4 h-4 animate-spin text-emerald-400" />
          <span>Loading resilience passport...</span>
        </div>
      </div>
    );
  }

  if (!id) {
    return (
      <div className="min-h-screen bg-[#06120D] text-slate-100 py-16 px-4 sm:px-6 lg:px-12">
        <div className="max-w-2xl mx-auto glass-card rounded-3xl p-10 text-center space-y-5 border border-white/10">
          <ShieldCheck className="w-10 h-10 text-emerald-400 mx-auto" />
          <h1 className="text-2xl font-serif text-white">Select a parcel</h1>
          <p className="text-sm text-slate-400">
            No parcel is selected. Choose one of your parcels from the portfolio to view its internal resilience passport.
          </p>
          <Link
            to="/portfolio"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black font-semibold text-xs font-mono transition-all"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Open Portfolio</span>
          </Link>
        </div>
      </div>
    );
  }

  if (error || !passport) {
    return (
      <div className="min-h-screen bg-[#06120D] text-slate-100 py-16 px-4 sm:px-6 lg:px-12">
        <div className="max-w-2xl mx-auto glass-card rounded-3xl p-10 text-center space-y-5 border border-amber-500/30">
          <Award className="w-10 h-10 text-amber-400 mx-auto" />
          <h1 className="text-2xl font-serif text-white">Data unavailable</h1>
          <p className="text-sm text-slate-300">
            {error || "Unable to load this resilience passport right now."}
          </p>
          <div className="flex items-center justify-center gap-3">
            <button
              onClick={fetchPassport}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-white/10 hover:bg-white/20 text-white text-xs font-mono transition-all"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry</span>
            </button>
            <Link
              to="/portfolio"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black font-semibold text-xs font-mono transition-all"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Back to Portfolio</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const score = passport.global_score ?? 0;
  const grade = passport.grade || 'N/A';
  const hash = passport.content_hash || '';
  const parcelName = parcel?.name || 'Selected parcel';
  const country = parcel?.country || 'LUX';

  // Sub-scores
  const soilScore = Math.round(passport.components?.richness_index ?? 0);
  const climateScore = Math.round(passport.components?.climate_resilience ?? 0);
  const waterScore = Math.round(100 - (passport.components?.water_stress_risk ?? 0));
  const healthScore = Math.round(100 - (passport.components?.disease_risk_score ?? 0));

  const validUntilFormatted = passport.valid_until
    ? new Date(passport.valid_until).toLocaleDateString('en-US', { day: 'numeric', month: 'long', year: 'numeric' })
    : 'N/A';

  return (
    <div className="min-h-screen bg-[#06120D] text-slate-100 py-10 px-4 sm:px-6 lg:px-12 selection:bg-emerald-500/30">
      <div className="max-w-5xl mx-auto space-y-10">

        {/* Top Header : Back + Title + Grade Pill */}
        <div className="space-y-4">
          <Link
            to="/portfolio"
            className="inline-flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-emerald-300 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Asset Portfolio</span>
          </Link>

          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-6 pb-6 border-b border-white/[0.08]">
            <div className="space-y-2">
              <div className="inline-flex flex-wrap items-center gap-2">
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-mono">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  <span>Innovation I1 • Internal Resilience Assessment</span>
                </div>
                <ProvenanceBadge
                  provenance={passport.provenance}
                  status="ESTIMATED"
                  theme="dark"
                />
              </div>
              <h1 className="text-3xl sm:text-5xl font-serif text-white tracking-tight">
                Internal Resilience Passport
              </h1>
              <p className="text-slate-400 text-xs sm:text-sm font-light">
                Internal 4-pillar agro-ecological assessment with SHA-256 integrity seal (not an external bank, insurance, or carbon certificate).
              </p>
            </div>

            <div className="flex items-center gap-3">
              <div className="px-5 py-3 rounded-2xl bg-white/5 border border-white/10 backdrop-blur-xl flex items-center gap-3">
                <div className="w-3 h-3 rounded-full bg-emerald-400 shadow-glow-mint animate-pulse" />
                <div>
                  <div className="text-[10px] font-mono uppercase text-slate-400">Internal score class</div>
                  <div className="text-xl font-bold font-serif text-emerald-300">Grade {grade}</div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* ======================================================== */}
        {/* 3D PASSPORT CARD (Apple Meets Private Bank)             */}
        {/* ======================================================== */}
        <div className="perspective-1000 flex justify-center">
          <div className="w-full max-w-3xl rounded-3xl overflow-hidden bg-gradient-to-br from-white/[0.09] via-emerald-950/30 to-[#030a06] border border-white/20 shadow-2xl p-8 sm:p-12 relative transition-all duration-500 hover:border-emerald-400/40 hover:shadow-glow-emerald group">
            
            {/* Watermark TerraLux AI */}
            <div className="absolute right-6 -bottom-10 pointer-events-none opacity-5 text-9xl font-serif font-black select-none text-white">
              TERRALUX
            </div>

            {/* Passport Header */}
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-6 pb-8 border-b border-white/10 relative z-10">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono font-bold tracking-widest text-emerald-400 uppercase">
                    INTERNAL RESILIENCE ASSESSMENT
                  </span>
                  <span className="text-white/30">•</span>
                  <span className="text-xs font-mono text-slate-400">
                    Internal evaluation record
                  </span>
                </div>
                <h2 className="text-2xl sm:text-3xl font-serif text-white font-bold tracking-tight">
                  {parcelName}
                </h2>
                <p className="text-xs font-mono text-slate-400">
                  Jurisdiction: {country === 'LUX' ? 'Grand Duchy of Luxembourg 🇱🇺' : 'Republic of Madagascar (Diana Region) 🇲🇬'}
                </p>
              </div>

              {/* Bank Grade Badge */}
              <div className="flex flex-col items-end">
                <div className="w-20 h-20 rounded-2xl bg-gradient-to-br from-emerald-400 to-emerald-600 text-black flex flex-col items-center justify-center shadow-glow-mint font-serif">
                  <span className="text-2xl font-black">{grade}</span>
                  <span className="text-[9px] font-mono uppercase font-bold tracking-tight">Internal Tier</span>
                </div>
                <span className="text-[10px] font-mono text-emerald-400/90 mt-1.5 font-bold">
                  Internal score only — no financing guarantee
                </span>
              </div>
            </div>

            {/* Passport Middle : Global Score + QR Code + SHA-256 Sceau */}
            <div className="py-8 grid grid-cols-1 md:grid-cols-3 gap-8 items-center border-b border-white/10 relative z-10">
              
              {/* Radial Global Score */}
              <div className="flex flex-col items-center justify-center p-4 rounded-2xl bg-white/[0.02] border border-white/5">
                <RadialProgress
                  value={Math.round(score)}
                  size={110}
                  strokeWidth={9}
                  color={score >= 80 ? '#4ADE80' : '#FBBF24'}
                  label="Global Resilience Index"
                  subtitle="4-Pillar agronomic score"
                />
              </div>

              {/* QR Code & Seal */}
              <div className="md:col-span-2 space-y-4">
                <div className="flex items-start gap-4">
                  {/* Generated QR Code representation */}
                  <div className="w-24 h-24 rounded-2xl bg-white p-2 flex items-center justify-center shadow-xl shrink-0">
                    <img
                      src={`https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=${encodeURIComponent(`${window.location.origin}/passport/verify/${hash}`)}`}
                      alt="Verification QR Code"
                      className="w-full h-full object-contain"
                    />
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center gap-1.5 text-xs font-mono font-bold text-emerald-300">
                      <Lock className="w-3.5 h-3.5 text-emerald-400" />
                      <span>SHA-256 integrity seal (self-issued)</span>
                    </div>
                    <p className="text-xs text-slate-300 font-light">
                      Scan verifies document integrity only; it is not an external certification.
                    </p>
                    <div className="text-[11px] font-mono text-slate-400">
                      Assessment ID: <span className="text-white font-bold">{passport.passport_id ? `${passport.passport_id.slice(0, 18)}...` : 'N/A'}</span>
                    </div>
                  </div>
                </div>

                {/* SHA-256 Seal Banner */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                    <span>SHA-256 Integrity Seal:</span>
                    <button
                      onClick={handleCopyHash}
                      className="text-emerald-400 hover:underline flex items-center gap-1"
                    >
                      {copiedHash ? '✓ Copied!' : 'Copy hash'}
                    </button>
                  </div>
                  <div 
                    onClick={handleCopyHash}
                    className="p-2.5 rounded-xl bg-black/60 border border-white/10 font-mono text-[11px] text-emerald-400 break-all cursor-pointer hover:border-emerald-400/40 transition-colors select-all"
                  >
                    {hash}
                  </div>
                </div>
              </div>

            </div>

            {/* Passport Bottom : 4 Sub-scores Semi-gauges */}
            <div className="pt-8 grid grid-cols-2 sm:grid-cols-4 gap-4 relative z-10">
              <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5 flex flex-col items-center">
                <RadialProgress value={soilScore} size={64} strokeWidth={6} color="#4ADE80" />
                <span className="text-xs font-mono text-slate-300 mt-2 text-center">Soil Wealth</span>
                <span className="text-[10px] text-slate-500 font-mono">Weight 35%</span>
              </div>

              <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5 flex flex-col items-center">
                <RadialProgress value={climateScore} size={64} strokeWidth={6} color="#60A5FA" />
                <span className="text-xs font-mono text-slate-300 mt-2 text-center">30-Yr Climate</span>
                <span className="text-[10px] text-slate-500 font-mono">Weight 30%</span>
              </div>

              <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5 flex flex-col items-center">
                <RadialProgress value={waterScore} size={64} strokeWidth={6} color="#34D399" />
                <span className="text-xs font-mono text-slate-300 mt-2 text-center">Water Resource</span>
                <span className="text-[10px] text-slate-500 font-mono">Weight 20%</span>
              </div>

              <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5 flex flex-col items-center">
                <RadialProgress value={healthScore} size={64} strokeWidth={6} color="#FBBF24" />
                <span className="text-xs font-mono text-slate-300 mt-2 text-center">Foliar Health</span>
                <span className="text-[10px] text-slate-500 font-mono">Weight 15%</span>
              </div>
            </div>

            {/* Internal integrity notice */}
            <div className="mt-8 pt-6 border-t border-white/10 text-center relative z-10">
              <p className="text-[11px] font-mono text-slate-400">
                Internal SHA-256 integrity record • external expert validation required before financing use • Valid until {validUntilFormatted}
              </p>
            </div>

          </div>
        </div>

        {/* ======================================================== */}
        {/* ACTION : PDF Download Button                             */}
        {/* ======================================================== */}
        <div className="flex flex-col items-center space-y-4">
          <button
            onClick={handleDownloadPdf}
            disabled={downloading}
            className="w-full max-w-xl py-5 px-8 rounded-full bg-white hover:bg-emerald-100 text-black font-serif font-bold text-base sm:text-lg shadow-2xl shadow-emerald-500/20 hover:shadow-emerald-400/40 transition-all duration-300 hover:scale-102 active:scale-98 flex items-center justify-center gap-3 group"
          >
            <Download className="w-5 h-5 text-emerald-800 group-hover:translate-y-0.5 transition-transform" />
            <span>{downloading ? 'Generating internal PDF...' : 'Download Internal PDF (SHA-256 seal)'}</span>
          </button>

          <p className="text-xs font-mono text-slate-400 flex items-center gap-2">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>Internal vector PDF with SHA-256 integrity seal and QR check; it is not an external government, bank, or carbon certificate.</span>
          </p>
        </div>

      </div>
    </div>
  );
}
