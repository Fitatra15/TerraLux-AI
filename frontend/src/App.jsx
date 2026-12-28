import React, { lazy, Suspense, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import Sidebar from './components/Sidebar';
import Topbar from './components/Topbar';
import ErrorBoundary from './components/ErrorBoundary';
import LoginPage from './pages/LoginPage';
import GuidesPage from './pages/GuidesPage';
import AboutPage from './pages/AboutPage';
import PassportVerifyPage from './pages/PassportVerifyPage';
import { PrivacyPage, TermsPage } from './pages/LegalPages';

// Protected and secondary routes are code-split so the public login shell stays
// light; each bundle loads only when the visitor opens that route.
const ParcelPortfolio = lazy(() => import('./pages/ParcelPortfolio'));
const PastEventsScreen = lazy(() => import('./pages/PastEventsScreen'));
const ReforestationPlanScreen = lazy(() => import('./pages/ReforestationPlanScreen'));
const ResiliencePassportScreen = lazy(() => import('./pages/ResiliencePassportScreen'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));
const Home = lazy(() => import('./pages/Home'));
const ParcelDetail = lazy(() => import('./pages/ParcelDetail'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const ScienceExplorerPage = lazy(() => import('./pages/ScienceExplorerPage'));

function RouteFallback() {
  return (
    <div className="min-h-[50vh] flex items-center justify-center text-xs font-mono text-slate-400" role="status">
      Loading workspace view…
    </div>
  );
}

function RequireAuth({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center text-xs font-mono text-slate-400">
        Verifying session...
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }
  return children;
}

function AuthenticatedFooter() {
  return (
    <footer className="bg-[#030805] text-slate-400 text-xs py-6 px-6 sm:px-12 border-t border-white/[0.08]">
      <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="space-y-1 text-center sm:text-left">
          <p className="font-serif text-white font-bold tracking-wide">
            TerraLux <span className="text-emerald-400 italic">AI</span> — Scientific Agricultural Intelligence
          </p>
          <p className="text-[11px] text-slate-500 font-mono">
            Advisory platform · provenance-labelled evidence; no predictive certification.
          </p>
          <div className="flex justify-center sm:justify-start gap-3 text-[11px] font-mono">
            <Link to="/privacy" className="text-slate-400 hover:text-emerald-300">Privacy</Link>
            <Link to="/terms" className="text-slate-400 hover:text-emerald-300">Terms</Link>
          </div>
        </div>
        <p className="text-[11px] text-slate-400 font-mono text-center sm:text-right">
          NASA POWER · Open-Meteo · ISRIC SoilGrids · FAO ECOCROP · NOAA IBTrACS
        </p>
      </div>
    </footer>
  );
}

function PublicFooter() {
  return (
    <footer className="bg-[#02060d] text-slate-500 text-[11px] font-mono py-5 px-6 border-t border-white/[0.06]">
      <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
        <p className="text-slate-400">
          TerraLux <span className="text-emerald-400">AI</span> · Global scientific intelligence for agriculture
        </p>
        <div className="flex items-center gap-4">
          <Link to="/about" className="hover:text-emerald-300">About</Link>
          <Link to="/privacy" className="hover:text-emerald-300">Privacy</Link>
          <Link to="/terms" className="hover:text-emerald-300">Terms</Link>
        </div>
      </div>
    </footer>
  );
}

function Shell({ mobileSidebarOpen, onOpenSidebar, onCloseSidebar }) {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const loginMode = location.pathname === '/login';

  return (
    <div className="min-h-screen bg-[#02060d] text-slate-100 flex flex-col font-sans selection:bg-emerald-500/30 selection:text-emerald-200">
      {/* Connected-space navigation only; public routes render the cinematic scene directly. */}
      {isAuthenticated && (
        <Sidebar isOpen={mobileSidebarOpen} onClose={onCloseSidebar} />
      )}

      <div className={`flex-1 flex flex-col ${isAuthenticated ? 'md:pl-64 transition-all duration-300' : ''}`}>
        {isAuthenticated && <Topbar onOpenSidebar={onOpenSidebar} />}

        <main className={loginMode ? 'relative flex-1 flex flex-col' : 'flex-1 p-2 sm:p-4'}>
          <ErrorBoundary>
            <Suspense fallback={<RouteFallback />}>
              <Routes>
            {/* Public Routes */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/journey" element={<Navigate to="/login" replace />} />
            <Route path="/guides" element={<GuidesPage />} />
            <Route path="/about" element={<AboutPage />} />
            <Route path="/passport/verify/:hash" element={<PassportVerifyPage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />

            {/* Protected SaaS Routes */}
            <Route path="/" element={<RequireAuth><ParcelPortfolio /></RequireAuth>} />
            <Route path="/portfolio" element={<RequireAuth><ParcelPortfolio /></RequireAuth>} />
            <Route path="/dashboard" element={<RequireAuth><Dashboard /></RequireAuth>} />
            <Route path="/science" element={<RequireAuth><ScienceExplorerPage /></RequireAuth>} />
            <Route path="/passport/:id" element={<RequireAuth><ResiliencePassportScreen /></RequireAuth>} />
            <Route path="/passport" element={<RequireAuth><ResiliencePassportScreen /></RequireAuth>} />
            <Route path="/settings" element={<RequireAuth><SettingsPage /></RequireAuth>} />

            {/* Protected Agronomic & Scientific Feature Routes */}
            <Route path="/events/:id" element={<RequireAuth><PastEventsScreen /></RequireAuth>} />
            <Route path="/events" element={<RequireAuth><PastEventsScreen /></RequireAuth>} />
            <Route path="/reforestation" element={<RequireAuth><ReforestationPlanScreen /></RequireAuth>} />
            <Route path="/map" element={<RequireAuth><Home /></RequireAuth>} />
            <Route path="/parcel/:id" element={<RequireAuth><ParcelDetail /></RequireAuth>} />

            {/* Fallback */}
            <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
            </Suspense>
          </ErrorBoundary>
        </main>

        {isAuthenticated ? <AuthenticatedFooter /> : (!loginMode && <PublicFooter />)}
      </div>
    </div>
  );
}

export default function App() {
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  return (
    <AuthProvider>
      <BrowserRouter>
        <Shell
          mobileSidebarOpen={mobileSidebarOpen}
          onOpenSidebar={() => setMobileSidebarOpen(true)}
          onCloseSidebar={() => setMobileSidebarOpen(false)}
        />
      </BrowserRouter>
    </AuthProvider>
  );
}
