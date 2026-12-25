import React from 'react';
import { Menu, Globe, Map, Trees, Activity, LogOut, LogIn } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import Logo from './Logo';

export default function Topbar({ onOpenSidebar }) {
  const { isAuthenticated, user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <header className="sticky top-0 z-30 h-20 backdrop-blur-xl bg-[#06120D]/85 border-b border-white/10 px-4 sm:px-8 flex items-center justify-between">
      {/* Left : Hamburger for mobile + Logo */}
      <div className="flex items-center gap-4">
        <button
          onClick={onOpenSidebar}
          className="md:hidden p-2.5 rounded-xl bg-white/5 border border-white/10 text-white hover:bg-white/10 transition-colors"
          aria-label="Open Navigation Menu"
        >
          <Menu className="w-5 h-5 text-emerald-400" />
        </button>

        {/* Logo shown on mobile when sidebar is hidden */}
        <div className="md:hidden">
          <Logo variant="dark" size="sm" />
        </div>

        {/* Quick shortcut pills for desktop */}
        <div className="hidden sm:flex items-center gap-2">
          <Link
            to="/map"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs font-mono text-slate-300 border border-white/10 transition-colors"
          >
            <Map className="w-3.5 h-3.5 text-emerald-400" />
            <span>Map</span>
          </Link>
          <Link
            to="/reforestation"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs font-mono text-slate-300 border border-white/10 transition-colors"
          >
            <Trees className="w-3.5 h-3.5 text-emerald-300" />
            <span>Restoration Plan</span>
          </Link>
          <Link
            to="/portfolio"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs font-mono text-slate-300 border border-white/10 transition-colors"
          >
            <Activity className="w-3.5 h-3.5 text-amber-300" />
            <span>Parcels</span>
          </Link>
        </div>
      </div>

      {/* Right : Platform Status Badge (Forced English, no language selector) */}
      <div className="flex items-center gap-4">
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/[0.04] border border-white/10 text-[11px] font-mono text-slate-300">
          <Globe className="w-3.5 h-3.5 text-emerald-400" />
          <span>English (Global)</span>
        </div>

        {/* Platform status (neutral, English-only) */}
        <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-xs font-mono text-emerald-300">
          <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-glow-mint animate-pulse" />
          <span>Science platform online</span>
        </div>

        {isAuthenticated ? (
          <button
            onClick={handleLogout}
            title={user?.email}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/[0.05] hover:bg-white/[0.12] border border-white/15 text-xs font-mono text-slate-200 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5 text-emerald-400" />
            <span className="hidden sm:inline">Sign Out</span>
          </button>
        ) : (
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black text-xs font-mono font-bold transition-colors"
          >
            <LogIn className="w-3.5 h-3.5" />
            <span>Sign In</span>
          </Link>
        )}
      </div>
    </header>
  );
}
