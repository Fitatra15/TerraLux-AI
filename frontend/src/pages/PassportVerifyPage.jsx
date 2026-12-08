import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ShieldCheck, ShieldX, ArrowLeft, Hash, MapPin, Calendar, Award } from 'lucide-react';
import { cachedGet } from '../api/client';

/**
 * Public passport verification page.
 * Reads the SHA-256 hash from the URL and validates it against
 * GET /api/passport/verify/{hash}. This page is the target of the QR code.
 */
export default function PassportVerifyPage() {
  const { hash } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const verify = async () => {
      try {
        setLoading(true);
        const res = await cachedGet(`/passport/verify/${encodeURIComponent(hash)}`);
        if (!cancelled) setData(res);
      } catch (e) {
        if (!cancelled) setError(e?.response?.data?.detail || 'Passport not found or invalid hash.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    verify();
    return () => { cancelled = true; };
  }, [hash]);

  return (
    <div className="min-h-screen bg-[#06120D] text-slate-100 py-12 px-4 sm:px-6">
      <div className="max-w-2xl mx-auto space-y-6">
        <Link to="/portfolio" className="inline-flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-emerald-300">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Asset Portfolio
        </Link>

        <div className="bg-white/[0.03] border border-white/10 rounded-3xl p-8 space-y-6">
          <div className="flex items-center gap-3">
            {loading ? (
              <div className="w-10 h-10 rounded-full border-2 border-emerald-400 border-t-transparent animate-spin" />
            ) : data?.verified ? (
              <ShieldCheck className="w-10 h-10 text-emerald-400" />
            ) : (
              <ShieldX className="w-10 h-10 text-rose-400" />
            )}
            <div>
              <h1 className="text-2xl font-serif text-white">Resilience Passport Verification</h1>
              <p className="text-xs font-mono text-slate-400">SHA-256 integrity check against the TerraLux ledger</p>
            </div>
          </div>

          {loading && <p className="text-sm text-slate-300">Verifying hash…</p>}

          {!loading && error && (
            <div className="p-4 rounded-2xl bg-rose-500/10 border border-rose-400/30 text-rose-200 text-sm">
              {error}
            </div>
          )}

          {!loading && data && (
            <div className="space-y-4 text-sm">
              <div className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-mono border ${
                data.verified
                  ? 'bg-emerald-500/10 border-emerald-400/30 text-emerald-300'
                  : 'bg-rose-500/10 border-rose-400/30 text-rose-200'
              }`}>
                {data.verified ? <ShieldCheck className="w-3.5 h-3.5" /> : <ShieldX className="w-3.5 h-3.5" />}
                {data.certification_status || (data.verified ? 'VERIFIED' : 'NOT FOUND')}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3 rounded-xl bg-white/[0.04] border border-white/5">
                  <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1"><Award className="w-3 h-3" /> Parcel</div>
                  <div className="text-white font-semibold mt-1">{data.parcel_name || '—'}</div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.04] border border-white/5">
                  <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1"><MapPin className="w-3 h-3" /> Jurisdiction</div>
                  <div className="text-white font-semibold mt-1">{data.country || '—'} {data.region ? `• ${data.region}` : ''}</div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.04] border border-white/5">
                  <div className="text-[11px] font-mono text-slate-400">Global resilience index</div>
                  <div className="text-emerald-300 font-bold text-lg mt-1">{data.global_score ?? '—'} {data.grade ? `• Grade ${data.grade}` : ''}</div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.04] border border-white/5">
                  <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1"><Calendar className="w-3 h-3" /> Valid until</div>
                  <div className="text-white font-semibold mt-1">
                    {data.valid_until ? new Date(data.valid_until).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '—'}
                  </div>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-black/40 border border-white/10">
                <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1 mb-1"><Hash className="w-3 h-3" /> SHA-256 hash</div>
                <div className="font-mono text-[11px] text-emerald-300 break-all">{data.cryptographic_hash || hash}</div>
              </div>

              {Array.isArray(data.data_sources) && data.data_sources.length > 0 && (
                <div className="text-[11px] font-mono text-slate-400">
                  Sources: {data.data_sources.join(' • ')}
                </div>
              )}

              <p className="text-[11px] text-slate-500 leading-relaxed">
                This seal proves the passport record was not altered after issuance. It is an internal integrity check,
                not a third-party banking or insurance certification.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
