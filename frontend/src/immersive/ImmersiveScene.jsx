import React, { useEffect, useRef, useState } from 'react';
import { Play, Pause, Waves, ChevronLeft, ChevronRight, RotateCcw, FlaskConical, CloudRain, Sprout } from 'lucide-react';
import { webGLAvailable, loadThree } from '../three/loadThree';
import { getMotionPrefs, setMotionPrefs, subscribeMotionPrefs, motionActive } from '../three/motionPrefs';
import TypewriterHeadline from '../components/TypewriterHeadline';
import { useJourneyData } from './useJourneyData';

/**
 * Immersive seven-stage 3D homepage experience.
 * The WebGL canvas is the main content; DOM HUD stays minimal: a stage rail,
 * one short typewriter caption, provenance chip and necessary interaction
 * toggles. Authentication lives in the parent login panel and is untouched.
 */
export const IMMERSIVE_STAGES = [
  { key: 'earth', title: 'Earth observation', eyebrow: 'Stage 1 · Planetary baseline', statusKey: 'context',
    phrase: { text: 'We begin on the living planet.', highlights: [{ word: 'planet' }] } },
  { key: 'satellite', title: 'Satellite intelligence', eyebrow: 'Stage 2 · Parcels and vegetation', statusKey: 'soil',
    phrase: { text: 'Soil and fields read at parcel scale.', highlights: [{ word: 'Soil' }] } },
  { key: 'climate', title: 'Climate intelligence', eyebrow: 'Stage 3 · Local climate', statusKey: 'climate',
    phrase: { text: 'Rain, warmth and wind shape the sowing window.', highlights: [{ word: 'wind' }] } },
  { key: 'crops', title: 'Crop recommendation', eyebrow: 'Stage 4 · Suitability scoring', statusKey: 'recommendation',
    phrase: { text: 'The engine ranks crops against soil and climate.', highlights: [{ word: 'ranks' }] } },
  { key: 'farm', title: 'Digital agricultural farm', eyebrow: 'Stage 5 · Virtual exploitation', statusKey: 'farm',
    phrase: { text: 'Fields, irrigation and water in one scenario.', highlights: [{ word: 'irrigation' }] } },
  { key: 'growth', title: 'Crop growth simulation', eyebrow: 'Stage 6 · Phenology model', statusKey: 'growth',
    phrase: { text: 'Roots follow water; canopy follows warmth.', highlights: [{ word: 'Roots' }] } },
  { key: 'market', title: 'Market intelligence', eyebrow: 'Stage 7 · Economic outcome', statusKey: 'market',
    phrase: { text: 'Yield becomes production; production reaches the market.', highlights: [{ word: 'market' }] } },
];

const AUTO_ADVANCE_MS = 12000;

export default function ImmersiveScene() {
  const mountRef = useRef(null);
  const engineRef = useRef(null);
  const stageRef = useRef(0);

  const [prefs, setPrefs] = useState(getMotionPrefs());
  const [stage, setStage] = useState(0);
  const [failed, setFailed] = useState(false);
  const [ready, setReady] = useState(false);
  const [autoPlaying, setAutoPlaying] = useState(true);
  const [drought, setDrought] = useState(false);
  const [phase, setPhase] = useState(0);

  const { data, loading, failed: slicesFailed } = useJourneyData();
  const motionOn = motionActive(prefs);

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  stageRef.current = stage;

  // Build the single renderer once data slices have resolved; rebuild on
  // lightweight toggle so pixel ratio / antialiasing match the preference.
  useEffect(() => {
    if (!webGLAvailable()) {
      setFailed(true);
      return undefined;
    }
    let cleaned = false;
    let engine;
    (async () => {
      try {
        const THREE = await loadThree();
        const { createEngine } = await import('./engine');
        if (cleaned || !mountRef.current) return;
        engine = createEngine(THREE, mountRef.current, {
          data,
          readPrefs: getMotionPrefs,
          onStage: setStage,
        });
        engineRef.current = engine;
        engine.setStage(stageRef.current, true);
        setReady(true);
      } catch (error) {
        console.warn('[ImmersiveScene] 3D scene unavailable:', error);
        if (!cleaned) setFailed(true);
      }
    })();
    return () => {
      cleaned = true;
      if (engine) engine.dispose();
      engineRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, prefs.lightweight]);

  // Mirror React stage state into the engine whenever the rail moves.
  useEffect(() => {
    if (ready) engineRef.current?.setStage(stage);
  }, [stage, ready]);

  useEffect(() => {
    engineRef.current?.setState('drought', drought);
  }, [drought, ready]);

  useEffect(() => {
    engineRef.current?.setState('phase', phase);
  }, [phase, ready]);

  useEffect(() => {
    if (!autoPlaying || !motionOn || !ready) return undefined;
    const timer = window.setInterval(() => {
      setStage((s) => Math.min(IMMERSIVE_STAGES.length - 1, s + 1));
    }, AUTO_ADVANCE_MS);
    return () => window.clearInterval(timer);
  }, [autoPlaying, motionOn, ready]);

  const toggleAnimations = () => setMotionPrefs({ animations: !prefs.animations });
  const toggleReduced = () => setMotionPrefs({ reducedMotion: !prefs.reducedMotion });
  const toggleLightweight = () => setMotionPrefs({ lightweight: !prefs.lightweight });

  const go = (next) => setStage(Math.max(0, Math.min(IMMERSIVE_STAGES.length - 1, next)));
  const replay = () => {
    setDrought(false);
    setPhase(0);
    setStage(0);
    setAutoPlaying(true);
  };

  const active = IMMERSIVE_STAGES[stage];
  const slice = data[active.statusKey] || {};
  const sliceStatus = slice.data_status || 'UNAVAILABLE';
  const showDroughtToggle = stage === 2 || stage === 4;
  const showGrowthSlider = stage === 5;

  const chips = IMMERSIVE_STAGES.map((s, i) => (
    <li key={s.key}>
      <button type="button" onClick={() => go(i)} aria-current={i === stage ? 'step' : undefined}
        className={`whitespace-nowrap lg:whitespace-normal px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors pointer-events-auto ${i === stage ? 'border-emerald-300/50 bg-emerald-400/15 text-emerald-200' : 'border-white/10 text-slate-400 hover:border-white/25'}`}>
        {i + 1} · {s.title}
      </button>
    </li>
  ));

  const tourControls = (
    <div className="flex items-center gap-2">
      <button type="button" onClick={() => go(stage - 1)} disabled={stage === 0}
        className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 disabled:opacity-40 hover:border-white/30 transition-colors flex items-center gap-1">
        <ChevronLeft className="w-3.5 h-3.5" /> Prev
      </button>
      <button type="button" onClick={() => setAutoPlaying((v) => !v)} aria-pressed={autoPlaying}
        className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 hover:border-white/30 transition-colors flex items-center gap-1.5">
        {autoPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
        {autoPlaying ? 'Pause tour' : 'Play tour'}
      </button>
      <button type="button" onClick={replay}
        className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 hover:border-white/30 transition-colors flex items-center gap-1.5">
        <RotateCcw className="w-3.5 h-3.5" /> Replay
      </button>
      <button type="button" onClick={() => go(stage + 1)} disabled={stage === IMMERSIVE_STAGES.length - 1}
        className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 disabled:opacity-40 hover:border-white/30 transition-colors flex items-center gap-1">
        Next <ChevronRight className="w-3.5 h-3.5" />
      </button>
    </div>
  );

  const statusChip = (
    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-mono ${sliceStatus === 'REAL' ? 'border-emerald-300/40 text-emerald-200' : sliceStatus === 'SIMULATED' ? 'border-violet-300/40 text-violet-200' : sliceStatus === 'ESTIMATED' ? 'border-amber-300/40 text-amber-200' : 'border-slate-400/40 text-slate-300'}`}>
      {sliceStatus}
    </span>
  );

  return (
    <div className="absolute inset-0" data-testid="immersive-scene">
      <div ref={mountRef} className="absolute inset-0" aria-label="Interactive 3D agricultural intelligence journey" />

      {failed && (
        <div className="absolute inset-0 flex items-center justify-center bg-[#02060d] z-10">
          <div className="text-center space-y-2 p-6">
            <p className="text-4xl">🌍</p>
            <p className="text-xs font-mono text-slate-400">WebGL 3D journey unavailable in this browser.</p>
            <p className="text-[10px] font-mono text-slate-500">Scientific data layers and sign-in remain available below.</p>
          </div>
        </div>
      )}

      {loading && !failed && (
        <div className="absolute inset-0 z-10 flex items-center justify-center pointer-events-none">
          <p className="text-[11px] font-mono text-slate-400">Preparing scientific 3D scenes…</p>
        </div>
      )}

      {/* Top HUD: brand + motion controls */}
      <header className="absolute top-0 inset-x-0 z-20 flex flex-wrap items-center justify-between gap-2 px-3 sm:px-5 py-2.5 pointer-events-none">
        <div className="pointer-events-auto flex items-center gap-2.5">
          <p className="font-serif text-white font-bold leading-none text-sm">
            TerraLux <span className="text-emerald-400">AI</span>
          </p>
          <p className="text-[9px] font-mono text-emerald-300/80 tracking-[0.18em] uppercase hidden sm:block">
            Earth → field → market
          </p>
        </div>
        <div className="pointer-events-auto flex items-center gap-2 flex-wrap justify-end">
          <button type="button" onClick={toggleAnimations}
            className="px-3 py-1.5 rounded-full bg-white/10 border border-white/20 text-slate-200 text-[10px] font-mono flex items-center gap-1.5 hover:bg-white/20 transition-colors">
            {prefs.animations ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            {prefs.animations ? 'Pause motion' : 'Play motion'}
          </button>
          <button type="button" onClick={toggleReduced}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.reducedMotion ? 'bg-amber-400/20 border-amber-300/40 text-amber-200' : 'bg-white/10 border-white/20 text-slate-200'}`}>
            <Waves className="w-3 h-3 inline mr-1" /> Reduce motion: {prefs.reducedMotion ? 'On' : 'Off'}
          </button>
          <button type="button" onClick={toggleLightweight}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.lightweight ? 'bg-cyan-400/20 border-cyan-300/40 text-cyan-200' : 'bg-white/10 border-white/20 text-slate-200'}`}>
            Lightweight mode: {prefs.lightweight ? 'On' : 'Off'}
          </button>
        </div>
      </header>

      {/* Short animated caption near the stage action (non-interactive) */}
      <div className="pointer-events-none absolute z-10 left-4 right-4 top-[12.6rem] sm:left-6 sm:right-auto sm:top-[8.6rem] sm:w-[440px] lg:top-24">
        <TypewriterHeadline
          key={active.key}
          phrases={[active.phrase]}
          eyebrow={active.eyebrow}
          testId={`immersive-headline-${active.key}`}
          className="font-serif font-bold text-xl leading-snug sm:text-2xl lg:text-[1.7rem] lg:leading-[1.3] text-glow-mint"
        />
      </div>

      {/* Stage-specific scene controls */}
      {showDroughtToggle && (
        <div className="absolute z-20 right-3 top-[14rem] sm:right-4 lg:top-28">
          <button type="button" onClick={() => setDrought((v) => !v)}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono flex items-center gap-1.5 transition-colors ${drought ? 'bg-amber-400/20 border-amber-300/50 text-amber-200' : 'bg-white/10 border-white/20 text-slate-200'}`}>
            <CloudRain className="w-3 h-3" />
            {drought ? 'Drought scenario: on' : 'Drought scenario: off'}
          </button>
        </div>
      )}
      {showGrowthSlider && (
        <div className="absolute z-20 right-3 top-[14rem] sm:right-4 lg:top-28 w-40 rounded-xl bg-black/45 border border-white/10 p-3 backdrop-blur-md">
          <p className="text-[10px] font-mono text-slate-300 mb-1.5 flex items-center gap-1.5">
            <Sprout className="w-3 h-3 text-emerald-300" /> Lifecycle phase
          </p>
          <input
            type="range" min={0} max={6} step={1} value={phase}
            onChange={(e) => setPhase(Number(e.target.value))}
            className="w-full accent-emerald-400"
            aria-label="Crop growth lifecycle phase"
          />
          <p className="text-[10px] font-mono text-emerald-200 mt-1">
            {['Seed', 'Germination', 'Roots', 'Vegetative', 'Flowering', 'Grain', 'Harvest'][phase]}
          </p>
        </div>
      )}

      {/* Mobile compact toolbar above the auth sheet; desktop rail at the bottom. */}
      <nav aria-label="Journey stages" className="lg:hidden absolute top-[6.2rem] inset-x-3 z-20 pointer-events-none">
        <ol className="flex gap-1.5 overflow-x-auto pb-1.5">{chips}</ol>
        <div className="flex items-center gap-2 flex-wrap pointer-events-auto">
          {tourControls}
          <span className="text-[10px] font-mono text-slate-400 ml-auto">
            {stage + 1}/7 · {active.title} {statusChip}
          </span>
        </div>
      </nav>

      <footer className="hidden lg:block absolute bottom-0 inset-x-0 z-20 px-5 pb-2.5 pt-2 bg-gradient-to-t from-black/55 to-transparent pointer-events-none">
        <ol className="grid grid-cols-7 gap-2 pb-1.5" aria-label="Journey stages">{chips}</ol>
        <div className="flex items-center justify-between gap-2 pointer-events-auto">
          {tourControls}
          <div className="flex items-center gap-3 text-[10px] font-mono text-slate-400">
            <span>Stage {stage + 1} / {IMMERSIVE_STAGES.length} · {active.title}</span>
            {statusChip}
          </div>
        </div>
        <p className="mt-1.5 text-[9px] font-mono text-slate-500 flex items-center gap-1.5 flex-wrap">
          <FlaskConical className="w-3 h-3" aria-hidden="true" />
          REAL = observed upstream data · ESTIMATED = engine/reference output · SIMULATED = scenario projection · UNAVAILABLE = source missing.
          {Object.keys(slicesFailed).length > 0 && (
            <span className="text-amber-300/80"> · Degraded slices: {Object.keys(slicesFailed).join(', ')}</span>
          )}
        </p>
      </footer>
    </div>
  );
}
