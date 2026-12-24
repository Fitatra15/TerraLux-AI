import React, { useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate, Link, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import Sidebar from './components/Sidebar';
import Topbar from './components/Topbar';
import ParcelPortfolio from './pages/ParcelPortfolio';
import PastEventsScreen from './pages/PastEventsScreen';
import ReforestationPlanScreen from './pages/ReforestationPlanScreen';
import ResiliencePassportScreen from './pages/ResiliencePassportScreen';
import PassportVerifyPage from './pages/PassportVerifyPage';
import GuidesPage from './pages/GuidesPage';
import SettingsPage from './pages/SettingsPage';
import AboutPage from './pages/AboutPage';
import Home from './pages/Home';
import ParcelDetail from './pages/ParcelDetail';
import Dashboard from './pages/Dashboard';
import LoginPage from './pages/LoginPage';
import ScienceExplorerPage from './pages/ScienceExplorerPage';
import { PrivacyPage, TermsPage } from './pages/LegalPages';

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

export default function App() {
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="min-h-screen bg-[#06120D] text-slate-100 flex flex-col font-sans selection:bg-emerald-500/30 selection:text-emerald-200">

          {/* Desktop Fixed Sidebar & Mobile Drawer */}
          <Sidebar
            isOpen={mobileSidebarOpen}
            onClose={() => setMobileSidebarOpen(false)}
          />

          {/* Main Application Container (Offset by sidebar width on desktop) */}
          <div className="flex-1 flex flex-col md:pl-64 transition-all duration-300">

            {/* Topbar (English-only, Auth Controls, Honest Hosting Badge) */}
            <Topbar onOpenSidebar={() => setMobileSidebarOpen(true)} />

            {/* Page Content */}
            <main className="flex-1 p-2 sm:p-4">
              <Routes>
                {/* Public Routes */}
                <Route path="/login" element={<LoginPage />} />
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
            </main>

            {/* Footer */}
            <footer className="bg-[#030805] text-slate-400 text-xs py-8 px-6 sm:px-12 border-t border-white/[0.08]">
              <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
                <div className="space-y-1 text-center sm:text-left">
                  <p className="font-serif text-white font-bold tracking-wide">
                    TerraLux <span className="text-emerald-400 italic">AI</span> — Agronomic Decision Intelligence
                  </p>
                  <p className="text-[11px] text-slate-500 font-mono">
                    The TerraLux Team • GDPR Art. 30 registry • EU hosting target (verify actual deployment)
                  </p>
                  <div className="flex justify-center sm:justify-start gap-3 text-[11px] font-mono">
                    <Link to="/privacy" className="text-slate-400 hover:text-emerald-300">Privacy</Link>
                    <Link to="/terms" className="text-slate-400 hover:text-emerald-300">Terms</Link>
                  </div>
                </div>
                <p className="text-[11px] text-slate-400 font-mono text-center sm:text-right">
                  NASA POWER • ISRIC SoilGrids v2 • FAO ECOCROP • NOAA IBTrACS
                </p>
              </div>
            </footer>

          </div>

        </div>
      </BrowserRouter>
    </AuthProvider>
  );
}
