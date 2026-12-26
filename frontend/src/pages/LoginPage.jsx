import CinematicFilm from '../film/CinematicFilm';
import AuthDock from '../film/AuthDock';

/**
 * Public homepage: the automatic cinematic 3D film fills the viewport and the
 * compact authentication dock floats over a corner without blocking the scene.
 * Sign-in / registration logic lives in AuthDock and the shared AuthContext.
 */
export default function LoginPage() {
  return (
    <div className="relative h-screen w-full overflow-hidden bg-[#02060d]" data-testid="login-page">
      <div className="absolute inset-0">
        <CinematicFilm />
      </div>
      <AuthDock />
    </div>
  );
}
