import React, { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Settings, Moon, Bell, ShieldCheck,
  User, CheckCircle2, Lock, CloudRain, Wind, Cpu, Play, Pause, Feather
} from 'lucide-react';
import { apiClient } from '../api/client';
import { getMotionPrefs, setMotionPrefs } from '../three/motionPrefs';

export default function SettingsPage() {
  const { t } = useTranslation();
  const [role, setRole] = useState('farmer');
  const [jurisdiction, setJurisdiction] = useState('MDG');
  const [cycloneAlerts, setCycloneAlerts] = useState(true);
  const [droughtAlerts, setDroughtAlerts] = useState(true);
  const [savedNotice, setSavedNotice] = useState(false);
  const [llm, setLlm] = useState(null);
  const [motion, setMotion] = useState(getMotionPrefs);

  const updateMotion = (patch) => {
    const next = setMotionPrefs({ ...motion, ...patch });
    setMotion(next);
  };

  useEffect(() => {
    apiClient.get('/system/llm-status')
      .then((res) => setLlm(res.data))
      .catch(() => setLlm(null));
  }, []);

  const handleSave = () => {
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2500);
  };

  return (
    <div className="min-h-screen bg-[#06120D] text-slate-100 py-10 px-4 sm:px-6 lg:px-12 selection:bg-emerald-500/30">
      <div className="max-w-4xl mx-auto space-y-10">

        {/* Header */}
        <div className="space-y-3 pb-6 border-b border-white/10">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-mono">
            <Settings className="w-3.5 h-3.5" />
            <span>Platform Configuration</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-serif text-white tracking-tight">
            Settings & System Preferences
          </h1>
          <p className="text-slate-400 text-sm max-w-2xl font-light">
            Manage your spatial mapping parameters, early warning thresholds, and sovereign security configurations.
          </p>
        </div>

        {/* Settings Sections */}
        <div className="space-y-6">

          {/* 1. Visual Theme */}
          <div className="p-6 sm:p-8 rounded-3xl glass-card space-y-4 border border-white/10">
            <div className="flex items-center gap-3">
              <Moon className="w-5 h-5 text-emerald-400" />
              <div>
                <h2 className="text-lg font-serif font-bold text-white">Visual Experience</h2>
                <p className="text-xs text-slate-400 font-mono">High-contrast Dark Matter theme calibrated for satellite Earth observation</p>
              </div>
            </div>

            <div className="p-4 rounded-2xl bg-white/[0.04] border border-emerald-500/30 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-4 h-4 rounded-full bg-emerald-400 shadow-glow-mint" />
                <span className="text-xs font-mono font-bold text-emerald-300">Dark Matter GIS Pro</span>
              </div>
              <span className="text-[10px] font-mono text-slate-400 uppercase tracking-wider px-2.5 py-1 rounded-full bg-white/5">
                Active
              </span>
            </div>
          </div>

          {/* Axis 4 — 3D motion & performance controls */}
          <div className="p-6 sm:p-8 rounded-3xl glass-card space-y-4 border border-white/10">
            <div className="flex items-center gap-3">
              {motion.animations ? <Play className="w-5 h-5 text-emerald-400" /> : <Pause className="w-5 h-5 text-emerald-400" />}
              <div>
                <h2 className="text-lg font-serif font-bold text-white">3D Motion & Performance</h2>
                <p className="text-xs text-slate-400 font-mono">Animations enabled by default; pause, reduce motion or switch to lightweight rendering.</p>
              </div>
            </div>
            {[
              { key: 'animations', label: 'Enable animations', desc: 'Rotating Earth, stars and crop growth animations (default on).' },
              { key: 'reducedMotion', label: 'Reduced motion', desc: 'Dramatically slow camera drift and scene transitions.' },
              { key: 'lightweight', label: 'Lightweight mode', desc: 'Lower detail, fewer particles and progressive loading for constrained devices.' },
            ].map((row) => (
              <label key={row.key} className="flex items-start gap-3 p-3 rounded-2xl bg-white/[0.04] border border-white/10 cursor-pointer">
                <input
                  type="checkbox"
                  checked={!!motion[row.key]}
                  onChange={(e) => updateMotion({ [row.key]: e.target.checked })}
                  className="mt-1 accent-emerald-400"
                />
                <span>
                  <span className="block text-xs font-bold text-white">{row.label}</span>
                  <span className="block text-[11px] text-slate-400 font-mono">{row.desc}</span>
                </span>
              </label>
            ))}
            <p className="text-[10px] font-mono text-slate-500 flex items-center gap-1.5">
              <Feather className="w-3 h-3" /> Preferences are stored locally per device and applied to every 3D scene.
            </p>
          </div>

          {/* 2. Climate Feeds & Alerts */}
          <div className="p-6 sm:p-8 rounded-3xl glass-card space-y-4 border border-white/10">
            <div className="flex items-center gap-3">
              <Bell className="w-5 h-5 text-emerald-400" />
              <div>
                <h2 className="text-lg font-serif font-bold text-white">Meteorological Alert Subscriptions</h2>
                <p className="text-xs text-slate-400 font-mono">Real-time alerts triggered by NOAA IBTrACS & NASA POWER anomalies</p>
              </div>
            </div>

            <div className="space-y-3 pt-2">
              <label className="flex items-center justify-between p-4 rounded-2xl bg-white/5 hover:bg-white/[0.08] border border-white/10 cursor-pointer transition-colors">
                <div className="flex items-center gap-3">
                  <Wind className="w-4 h-4 text-cyan-400" />
                  <span className="text-xs font-mono text-white">Tropical Cyclone Warnings (NOAA IBTrACS)</span>
                </div>
                <input
                  type="checkbox"
                  checked={cycloneAlerts}
                  onChange={(e) => setCycloneAlerts(e.target.checked)}
                  className="w-4 h-4 accent-emerald-400 rounded cursor-pointer"
                />
              </label>

              <label className="flex items-center justify-between p-4 rounded-2xl bg-white/5 hover:bg-white/[0.08] border border-white/10 cursor-pointer transition-colors">
                <div className="flex items-center gap-3">
                  <CloudRain className="w-4 h-4 text-amber-400" />
                  <span className="text-xs font-mono text-white">Drought & Soil Moisture Deficits (ISRIC & Open-Meteo)</span>
                </div>
                <input
                  type="checkbox"
                  checked={droughtAlerts}
                  onChange={(e) => setDroughtAlerts(e.target.checked)}
                  className="w-4 h-4 accent-emerald-400 rounded cursor-pointer"
                />
              </label>
            </div>
          </div>

          {/* 2b. Assistant engine status */}
          <div className="p-6 sm:p-8 rounded-3xl glass-card space-y-4 border border-white/10">
            <div className="flex items-center gap-3">
              <Cpu className="w-5 h-5 text-emerald-400" />
              <div>
                <h2 className="text-lg font-serif font-bold text-white">Agronomic Assistant Engine</h2>
                <p className="text-xs text-slate-400 font-mono">Live provider configuration reported by the backend</p>
              </div>
            </div>
            <div className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-2">
              <div className="flex items-center justify-between text-xs font-mono">
                <span className="text-slate-300">Active provider</span>
                <span className="text-emerald-300 font-bold">{llm?.active_provider || 'checking…'}</span>
              </div>
              <div className="text-[11px] text-slate-400 leading-relaxed">
                {llm?.mode || 'Connecting to system status…'}
              </div>
              {llm?.active_model && (
                <div className="text-[10px] font-mono text-slate-500">
                  Active model: <span className="text-slate-300">{llm.active_model}</span>
                </div>
              )}
              <div className="grid grid-cols-3 gap-2 pt-1">
                {[
                  ['Groq', llm?.providers?.groq?.configured],
                  ['OpenAI', llm?.providers?.openai?.configured],
                  ['Ollama', llm?.providers?.ollama?.configured],
                ].map(([name, configured]) => (
                  <div key={name} className="p-2 rounded-xl bg-white/5 border border-white/10 text-center">
                    <div className="text-[10px] font-mono text-slate-400">{name}</div>
                    <div className={`text-[11px] font-bold mt-0.5 ${configured ? 'text-emerald-300' : 'text-slate-500'}`}>
                      {configured ? 'Configured' : 'Not set'}
                    </div>
                  </div>
                ))}
              </div>
              {!llm?.providers?.groq?.configured && !llm?.providers?.openai?.configured && !llm?.providers?.ollama?.configured && (
                <p className="text-[11px] text-amber-300/90">
                  No external LLM key configured: the assistant currently uses the deterministic agronomic rule engine.
                  Add GROQ_API_KEY to enable natural-language answers.
                </p>
              )}
            </div>
          </div>

          {/* 3. Sovereign Security & Audits */}
          <div className="p-6 sm:p-8 rounded-3xl glass-card space-y-4 border border-white/10">
            <div className="flex items-center gap-3">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              <div>
                <h2 className="text-lg font-serif font-bold text-white">Sovereignty & GDPR Art. 30 Compliance</h2>
                <p className="text-xs text-slate-400 font-mono">Immutable SHA-256 telemetry ledger & zero third-party commercial trackers</p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              <div className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-1">
                <span className="text-[10px] font-mono text-slate-400 uppercase">Audit Trail Ledger</span>
                <div className="text-xs font-mono text-emerald-300 font-bold">SHA-256 internal integrity seal</div>
              </div>
              <div className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-1">
                <span className="text-[10px] font-mono text-slate-400 uppercase">Data Sovereignty Target</span>
                <div className="text-xs font-mono text-cyan-300 font-bold">Deployment environment follows active host configuration</div>
                <p className="text-[10px] text-slate-500">Hosting region, access logs and transfer controls must be verified before any compliance claim.</p>
              </div>
            </div>
          </div>

          {/* Save Button */}
          <div className="pt-4 flex items-center justify-between">
            {savedNotice ? (
              <span className="inline-flex items-center gap-1.5 text-xs font-mono text-emerald-400 animate-in fade-in">
                <CheckCircle2 className="w-4 h-4" />
                <span>Preferences updated successfully!</span>
              </span>
            ) : <div />}

            <button
              onClick={handleSave}
              className="px-8 py-3.5 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black font-semibold text-xs font-mono shadow-glow-mint transition-all duration-300 hover:scale-105 active:scale-95"
            >
              Save System Preferences
            </button>
          </div>

        </div>

      </div>
    </div>
  );
}
