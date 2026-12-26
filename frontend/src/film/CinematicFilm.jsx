import React, { useEffect, useRef, useState } from 'react';
import { webGLAvailable, loadThree } from '../three/loadThree';
import { useFilmData } from './useFilmData';
import { buildTimeline } from './director';
import { BEAT_SUBTITLES } from './subtitles';
import TypewriterHeadline from '../components/TypewriterHeadline';
import FallbackFilm from './FallbackFilm';
import { createFilmEngine } from './engine';

/**
 * Automatic cinematic homepage.
 *
 * The WebGL canvas fills the viewport; an internal director advances beats with
 * no visible playback, stage, speed or camera controls. A single short caption
 * types per beat and moves on automatically. Authentication lives in a separate
 * discreet dock and never replaces the scene.
 */
export default function CinematicFilm() {
  const { film, loading } = useFilmData();
  const mountRef = useRef(null);
  const engineRef = useRef(null);
  const [beat, setBeat] = useState(0);
  const [webgl] = useState(() => webGLAvailable());
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!webgl || loading) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const THREE = await loadThree();
        if (cancelled || !mountRef.current) return;
        const engine = createFilmEngine(THREE, mountRef.current, { film, onBeat: setBeat });
        engineRef.current = engine;
      } catch (error) {
        console.warn('[CinematicFilm] 3D renderer unavailable:', error);
        if (!cancelled) setFailed(true);
      }
    })();
    return () => {
      cancelled = true;
      engineRef.current?.dispose();
      engineRef.current = null;
    };
  }, [webgl, loading, film?.contract_version]);

  const timeline = buildTimeline(film?.scenes);
  const beatKey = timeline[beat]?.key || 'planet';
  const phrase = BEAT_SUBTITLES[beatKey] || BEAT_SUBTITLES.planet;
  const showFallback = !webgl || failed;

  return (
    <div className="absolute inset-0 overflow-hidden" data-testid="cinematic-film">
      {!showFallback && (
        <div
          ref={mountRef}
          className="absolute inset-0"
          role="img"
          aria-label="Automatic three-dimensional scientific film over the Luxembourg agricultural parcel"
        />
      )}
      {showFallback && <FallbackFilm />}

      {loading && !showFallback && (
        <div className="absolute inset-0 z-10 flex items-center justify-center pointer-events-none">
          <p className="text-[11px] font-mono text-emerald-200/70 tracking-wide">Preparing scientific scenes…</p>
        </div>
      )}

      {/* Short automatic subtitle; secondary, non-interactive, off the subject centre. */}
      <div className="pointer-events-none absolute left-4 right-4 bottom-6 sm:left-8 sm:right-auto sm:bottom-9 sm:max-w-xl z-10">
        <TypewriterHeadline
          key={beatKey}
          phrases={[phrase]}
          testId={`film-caption-${beatKey}`}
          className="film-caption font-serif font-bold text-lg leading-snug sm:text-xl text-glow-mint"
        />
      </div>

      {/* Static brand mark; no navigation controls attached. */}
      <div className="pointer-events-none absolute left-4 top-4 z-10 flex items-center gap-2">
        <span className="font-serif text-white font-bold leading-none text-sm sm:text-base">
          TerraLux <span className="text-emerald-400">AI</span>
        </span>
        <span className="hidden sm:inline text-[9px] font-mono text-emerald-300/70 tracking-[0.22em] uppercase">
          Earth → field → market
        </span>
      </div>
    </div>
  );
}
