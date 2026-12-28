import { useState } from 'react';
import CinematicFilm from '../film/CinematicFilm';
import AuthDock from '../film/AuthDock';
import PublicScienceSections from '../film/PublicScienceSections';

/**
 * Public homepage (/login).
 *
 * First viewport: the automatic, data-driven cinematic 3D film with the discreet
 * authentication dock floating over a corner. Below it: a substantial scientific
 * section explaining the advisory cycle, the four intelligence domains and the
 * REAL / ESTIMATED / SIMULATED / UNAVAILABLE provenance policy.
 *
 * The film stays on this route; no separate landing page and no playback
 * controls. Sign-in state is lifted here so both the dock and the section CTA
 * open the same compact authentication panel.
 */
export default function LoginPage() {
  const [authOpen, setAuthOpen] = useState(false);

  return (
    <div className="min-h-screen w-full bg-[#02060d]" data-testid="login-page">
      <section
        className="relative h-screen w-full overflow-hidden"
        aria-label="Automatic scientific film: Earth, parcel, climate, crops and markets"
      >
        <div className="absolute inset-0">
          <CinematicFilm />
        </div>
        <AuthDock open={authOpen} onOpenChange={setAuthOpen} />
      </section>
      <PublicScienceSections onSignIn={() => setAuthOpen(true)} />
    </div>
  );
}
