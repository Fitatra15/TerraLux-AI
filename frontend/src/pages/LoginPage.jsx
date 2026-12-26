import React, { useState } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { Lock, Mail, UserPlus, LogIn, AlertTriangle, Globe2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import Logo from '../components/Logo';
import UniverseScene from '../three/UniverseScene';
import TypewriterHeadline from '../components/TypewriterHeadline';

/**
 * Rotating scientific headlines: typed letter by letter, held with a pulsing
 * highlighted phrase, erased progressively, then smoothly replaced. The block
 * sits beside the planet on desktop and above the sign-in sheet on mobile; it
 * never intercepts pointer events and never covers the Earth itself.
 */
const HERO_PHRASES = [
  { text: 'We explore the unknown.', highlights: [{ word: 'unknown' }] },
  { text: 'We observe our planet.', highlights: [{ word: 'planet' }] },
  { text: "We understand Earth's systems.", highlights: [{ word: "Earth's systems" }] },
  { text: 'We transform scientific data into decisions.', highlights: [{ word: 'decisions' }] },
];

export default function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || '/';

  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(email, password);
      }
      navigate(from, { replace: true });
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Authentication failed. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative h-screen overflow-hidden" data-testid="login-page">
      {/* Immersive space environment behind the compact sign-in panel. */}
      <div className="absolute inset-0">
        <UniverseScene showControls />
      </div>

      {/* Brand mark, top-left */}
      <div className="absolute top-5 left-5 z-20 flex items-center gap-3">
        <Logo variant="dark" size="sm" withText={false} />
        <div className="space-y-0.5">
          <p className="font-serif text-white font-bold leading-none">
            TerraLux <span className="text-emerald-400">AI</span>
          </p>
          <p className="text-[10px] font-mono text-emerald-300/80 tracking-[0.18em] uppercase">
            Global Agricultural Intelligence
          </p>
        </div>
      </div>

      {/* Cinematic rotating headline: right of the planet on desktop, above the sheet on mobile. */}
      <div className="pointer-events-none absolute z-10 inset-x-4 top-[7.5rem] lg:inset-x-auto lg:left-auto lg:right-14 lg:top-1/2 lg:-translate-y-1/2 lg:w-[430px] xl:w-[500px]">
        <TypewriterHeadline
          phrases={HERO_PHRASES}
          eyebrow="TerraLux Earth intelligence stream"
          testId="hero-typewriter"
          className="font-serif font-bold text-2xl leading-snug sm:text-3xl lg:text-[2.4rem] lg:leading-[1.25] xl:text-[2.7rem] text-glow-mint"
        />
      </div>

      {/* Compact auth panel: left column on desktop, bottom sheet on mobile */}
      <div className="absolute z-20 inset-x-4 bottom-4 lg:inset-x-auto lg:left-14 lg:top-1/2 lg:-translate-y-1/2 lg:bottom-auto lg:w-[384px]">
        <div className="rounded-3xl border border-emerald-400/20 bg-[#05101a]/75 backdrop-blur-xl shadow-[0_30px_80px_rgba(0,0,0,0.55)] p-6 space-y-5">
          <div className="space-y-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-400/10 border border-emerald-400/25 text-[10px] font-mono text-emerald-300">
              <Globe2 className="w-3 h-3" />
              Crop · Climate · Soil · Markets
            </span>
            <h1 className="text-2xl font-serif font-bold text-white leading-tight">
              {mode === 'login' ? 'Welcome to TerraLux AI' : 'Create your researcher account'}
            </h1>
            <p className="text-xs text-slate-300/90 leading-relaxed">
              Explore parcel insights, scientific literature and the interactive 3D agricultural digital twin.
            </p>
          </div>

          <div className="flex bg-white/5 p-1 rounded-2xl border border-white/10">
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null); }}
              className={`flex-1 py-2 rounded-xl text-xs font-mono font-bold transition-all ${
                mode === 'login' ? 'bg-emerald-400 text-black' : 'text-slate-300 hover:text-white'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => { setMode('register'); setError(null); }}
              className={`flex-1 py-2 rounded-xl text-xs font-mono font-bold transition-all ${
                mode === 'register' ? 'bg-emerald-400 text-black' : 'text-slate-300 hover:text-white'
              }`}
            >
              Register
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-200 text-xs flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-[11px] font-mono text-slate-300">Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full bg-black/30 border border-white/15 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400 transition-colors"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="block text-[11px] font-mono text-slate-300">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-black/30 border border-white/15 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400 transition-colors"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3 rounded-full bg-emerald-400 hover:bg-emerald-300 disabled:opacity-50 text-black font-semibold text-xs font-mono flex items-center justify-center gap-2 transition-all"
            >
              {mode === 'login' ? <LogIn className="w-4 h-4" /> : <UserPlus className="w-4 h-4" />}
              <span>{submitting ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}</span>
            </button>
          </form>

          <div className="flex items-center justify-between text-[10px] font-mono text-slate-400 pt-1">
            <span>Provenance-labelled evidence</span>
            <div className="flex gap-3 items-center">
              <Link to="/journey" className="text-emerald-300/90 hover:text-emerald-200 transition-colors">
                Explore the science journey
              </Link>
              <Link to="/privacy" className="hover:text-emerald-300">Privacy</Link>
              <Link to="/terms" className="hover:text-emerald-300">Terms</Link>
            </div>
          </div>
        </div>
      </div>

      {/* Discreet scientific source strip, bottom-right */}
      <div className="absolute bottom-4 right-4 z-10 hidden md:block text-right space-y-1 pointer-events-none">
        <p className="text-[10px] font-mono text-slate-300/80">
          NASA POWER · Open-Meteo · ISRIC SoilGrids · FAO ECOCROP
        </p>
        <p className="text-[10px] font-mono text-slate-500">
          Advisory science platform · status labels preserved on every result
        </p>
      </div>
    </div>
  );
}
