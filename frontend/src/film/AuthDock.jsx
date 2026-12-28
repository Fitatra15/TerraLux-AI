import React, { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Lock, Mail, LogIn, UserPlus, X, Globe2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

/**
 * Discreet authentication dock over the cinematic homepage.
 * Collapsed by default to a small "Sign in" entry; the expanded panel stays
 * compact so the 3D scene remains visible around it. Existing sign-in / register
 * logic and validation are preserved; no large opaque cover is rendered.
 *
 * Open state may be controlled by the parent homepage (CTA button below the
 * film); standalone usage keeps its own internal state unchanged.
 */
export default function AuthDock({ open: controlledOpen, onOpenChange }) {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || '/';

  const [innerOpen, setInnerOpen] = useState(false);
  const open = controlledOpen !== undefined ? controlledOpen : innerOpen;
  const setOpen = (value) => {
    if (onOpenChange) onOpenChange(value);
    else setInnerOpen(value);
  };
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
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
      setBusy(false);
    }
  };

  return (
    <div className="absolute z-20 top-3 right-3 sm:top-5 sm:right-5 flex flex-col items-end gap-2">
      {!open ? (
        <button
          type="button"
          data-testid="auth-open"
          onClick={() => setOpen(true)}
          className="px-3 py-1.5 rounded-full border border-emerald-300/30 bg-black/40 backdrop-blur-md text-emerald-100 text-[11px] font-mono hover:bg-black/60 transition-colors flex items-center gap-1.5"
        >
          <LogIn className="w-3.5 h-3.5" aria-hidden="true" />
          Sign in
        </button>
      ) : (
        <div
          data-testid="auth-panel"
          className="w-[278px] sm:w-[300px] rounded-2xl border border-emerald-300/25 bg-[#05101a]/80 backdrop-blur-xl p-4 space-y-3 shadow-[0_24px_60px_rgba(0,0,0,0.55)]"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="flex items-center gap-1.5 text-[10px] font-mono text-emerald-300/90">
                <Globe2 className="w-3 h-3" aria-hidden="true" />
                Crop · Climate · Soil · Markets
              </p>
              <h1 className="font-serif text-white font-bold text-base leading-tight mt-1">
                {mode === 'login' ? 'Welcome back' : 'Researcher account'}
              </h1>
            </div>
            <button
              type="button"
              aria-label="Close sign-in panel"
              onClick={() => setOpen(false)}
              className="p-1 rounded-full text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex bg-white/5 p-1 rounded-xl border border-white/10">
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null); }}
              className={`flex-1 py-1.5 rounded-lg text-[11px] font-mono font-bold transition-all ${
                mode === 'login' ? 'bg-emerald-400 text-black' : 'text-slate-300 hover:text-white'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => { setMode('register'); setError(null); }}
              className={`flex-1 py-1.5 rounded-lg text-[11px] font-mono font-bold transition-all ${
                mode === 'register' ? 'bg-emerald-400 text-black' : 'text-slate-300 hover:text-white'
              }`}
            >
              Register
            </button>
          </div>

          {error && (
            <p className="p-2 rounded-lg bg-red-500/10 border border-red-500/30 text-red-200 text-[10px] leading-snug">
              {error}
            </p>
          )}

          <form onSubmit={handleSubmit} className="space-y-2.5">
            <label className="block space-y-1">
              <span className="block text-[10px] font-mono text-slate-300">Email</span>
              <span className="relative block">
                <Mail className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
                <input
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full bg-black/30 border border-white/15 rounded-xl pl-8 pr-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                />
              </span>
            </label>

            <label className="block space-y-1">
              <span className="block text-[10px] font-mono text-slate-300">Password</span>
              <span className="relative block">
                <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
                <input
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-black/30 border border-white/15 rounded-xl pl-8 pr-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                />
              </span>
            </label>

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 rounded-full bg-emerald-400 hover:bg-emerald-300 disabled:opacity-50 text-black font-semibold text-[11px] font-mono flex items-center justify-center gap-1.5 transition-colors"
            >
              {mode === 'login' ? <LogIn className="w-3.5 h-3.5" /> : <UserPlus className="w-3.5 h-3.5" />}
              {busy ? 'Please wait…' : mode === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>

          <p className="text-[9px] font-mono text-slate-500 leading-snug">
            NASA POWER · Open-Meteo · ISRIC SoilGrids · FAO ECOCROP — provenance-labelled advisory science.
          </p>
        </div>
      )}
    </div>
  );
}
