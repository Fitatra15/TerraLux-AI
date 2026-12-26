import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Play, Pause, Waves, Sparkles, ChevronLeft, ChevronRight, RotateCcw, Lock, FlaskConical,
} from 'lucide-react';
import Logo from '../components/Logo';
import { getMotionPrefs, setMotionPrefs, subscribeMotionPrefs, motionActive } from '../three/motionPrefs';
import { useJourneyData } from './useJourneyData';
import { StageHeadline, ProvenancePill } from './shared';
import StageEarth from './stages/StageEarth';
import StageSatellite from './stages/StageSatellite';
import StageClimate from './stages/StageClimate';
import StageCrops from './stages/StageCrops';
import StageFarm from './stages/StageFarm';
import StageGrowth from './stages/StageGrowth';
import StageMarket from './stages/StageMarket';

/**
 * Public cinematic journey: Earth → Luxembourg parcel → satellite context →
 * climate → crop recommendation → digital farm → growth → market.
 *
 * The tour complements (never replaces) the authentication flow: a Sign in
 * link stays in the header and /login remains the entry point to the app.
 */
const STAGES = [
  {
    key: 'earth', eyebrow: 'Stage 1 · Planetary baseline', title: 'Earth observation',
    phrases: [
      { text: 'We start on the living planet.', highlights: [{ word: 'planet' }] },
      { text: 'One globe, seven scientific steps.', highlights: [{ word: 'seven' }] },
      { text: 'Camera descent toward Luxembourg.', highlights: [{ word: 'Luxembourg' }] },
    ],
  },
  {
    key: 'satellite', eyebrow: 'Stage 2 · Parcels and vegetation', title: 'Satellite intelligence',
    phrases: [
      { text: 'Fields first appear as parcels.', highlights: [{ word: 'parcels' }] },
      { text: 'Vegetation health read from spectral light.', highlights: [{ word: 'Vegetation' }] },
      { text: 'Real soils beneath the imagery.', highlights: [{ word: 'soils' }] },
    ],
  },
  {
    key: 'climate', eyebrow: 'Stage 3 · Local climate', title: 'Climate intelligence',
    phrases: [
      { text: 'Temperature, rain and wind shape every sowing.', highlights: [{ word: 'rain' }] },
      { text: 'NASA POWER holds the observed climate record.', highlights: [{ word: 'NASA POWER' }] },
      { text: 'Fourteen days of forecast; seasons beyond are scenarios.', highlights: [{ word: 'scenarios' }] },
    ],
  },
  {
    key: 'crops', eyebrow: 'Stage 4 · Suitability scoring', title: 'Crop recommendation',
    phrases: [
      { text: 'The engine ranks crops against soil and climate.', highlights: [{ word: 'ranks' }] },
      { text: 'Science explains each score, not just a number.', highlights: [{ word: 'explains' }] },
      { text: 'Uncertainty stays visible beside every recommendation.', highlights: [{ word: 'visible' }] },
    ],
  },
  {
    key: 'farm', eyebrow: 'Stage 5 · Virtual exploitation', title: 'Digital agricultural farm',
    phrases: [
      { text: 'A digital farm lays out parcels and water.', highlights: [{ word: 'water' }] },
      { text: 'Scenarios compare rainfed fields with irrigation.', highlights: [{ word: 'Scenarios' }] },
      { text: 'Every bucket of soil water is accounted for.', highlights: [{ word: 'soil water' }] },
    ],
  },
  {
    key: 'growth', eyebrow: 'Stage 6 · Phenology model', title: 'Crop growth simulation',
    phrases: [
      { text: 'Seed to harvest, month by month.', highlights: [{ word: 'harvest' }] },
      { text: 'Roots follow water; canopy follows warmth.', highlights: [{ word: 'Roots' }] },
      { text: 'Water stress appears before yield does.', highlights: [{ word: 'stress' }] },
    ],
  },
  {
    key: 'market', eyebrow: 'Stage 7 · Economic outcome', title: 'Market intelligence',
    phrases: [
      { text: 'Yield becomes production; production becomes a price.', highlights: [{ word: 'price' }] },
      { text: 'Margins stay labelled: estimated, simulated or live.', highlights: [{ word: 'labelled' }] },
      { text: 'Good science ends with a transparent decision.', highlights: [{ word: 'transparent' }] },
    ],
  },
];

const AUTO_ADVANCE_MS = 12000;

export default function JourneyPage() {
  const [stage, setStage] = useState(0);
  const [autoPlaying, setAutoPlaying] = useState(true);
  const [prefs, setPrefs] = useState(getMotionPrefs());
  const { data, loading, failed } = useJourneyData();

  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  const motionOn = motionActive(prefs);

  useEffect(() => {
    if (!autoPlaying || !motionOn) return undefined;
    const timer = window.setInterval(() => {
      setStage((s) => (s < STAGES.length - 1 ? s + 1 : s));
    }, AUTO_ADVANCE_MS);
    return () => window.clearInterval(timer);
  }, [autoPlaying, motionOn]);

  const toggleAnimations = () => setMotionPrefs({ animations: !prefs.animations });
  const toggleReduced = () => setMotionPrefs({ reducedMotion: !prefs.reducedMotion });
  const toggleLightweight = () => setMotionPrefs({ lightweight: !prefs.lightweight });

  const go = (next) => setStage(Math.max(0, Math.min(STAGES.length - 1, next)));
  const replay = () => { setStage(0); setAutoPlaying(true); };

  const active = STAGES[stage];
  const slice = {
    context: data.context || {},
    climate: data.climate || {},
    soil: data.soil || {},
    recommendation: data.recommendation || {},
    farm: data.farm || {},
    growth: data.growth || {},
    market: data.market || {},
  };

  return (
    <div className="min-h-screen bg-[#02060d] text-slate-100 flex flex-col" data-testid="journey-page">
      {/* Header */}
      <header className="relative z-20 flex items-center justify-between gap-3 px-4 sm:px-6 py-3 border-b border-white/[0.06]">
        <Link to="/login" className="flex items-center gap-3 group">
          <Logo variant="dark" size="sm" withText={false} />
          <div className="space-y-0.5">
            <p className="font-serif text-white font-bold leading-none text-sm">
              TerraLux <span className="text-emerald-400">AI</span>
            </p>
            <p className="text-[9px] font-mono text-emerald-300/80 tracking-[0.18em] uppercase">
              Science journey · Earth to market
            </p>
          </div>
        </Link>

        <div className="flex items-center gap-2 flex-wrap justify-end">
          <button
            type="button"
            onClick={toggleAnimations}
            className="px-3 py-1.5 rounded-full bg-white/10 border border-white/20 text-slate-200 text-[10px] font-mono flex items-center gap-1.5 hover:bg-white/20 transition-colors"
          >
            {prefs.animations ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            {prefs.animations ? 'Pause motion' : 'Play motion'}
          </button>
          <button
            type="button"
            onClick={toggleReduced}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.reducedMotion ? 'bg-amber-400/20 border-amber-300/40 text-amber-200' : 'bg-white/10 border-white/20 text-slate-200'}`}
          >
            <Waves className="w-3 h-3 inline mr-1" /> Reduce motion: {prefs.reducedMotion ? 'On' : 'Off'}
          </button>
          <button
            type="button"
            onClick={toggleLightweight}
            className={`px-3 py-1.5 rounded-full border text-[10px] font-mono transition-colors ${prefs.lightweight ? 'bg-cyan-400/20 border-cyan-300/40 text-cyan-200' : 'bg-white/10 border-white/20 text-slate-200'}`}
          >
            Lightweight mode: {prefs.lightweight ? 'On' : 'Off'}
          </button>
          <Link
            to="/login"
            className="px-3 py-1.5 rounded-full bg-emerald-400 text-black text-[10px] font-mono font-bold flex items-center gap-1.5 hover:bg-emerald-300 transition-colors"
          >
            <Lock className="w-3 h-3" /> Sign in
          </Link>
        </div>
      </header>

      {/* Progress rail (desktop) + chips (mobile) */}
      <nav aria-label="Journey progress" className="relative z-10 px-4 sm:px-6 pt-4">
        <ol className="hidden lg:grid lg:grid-cols-7 gap-2">
          {STAGES.map((s, i) => (
            <li key={s.key}>
              <button
                type="button"
                onClick={() => go(i)}
                aria-current={i === stage ? 'step' : undefined}
                className={`w-full text-left rounded-xl border p-2.5 transition-colors ${
                  i === stage
                    ? 'border-emerald-300/50 bg-emerald-400/10'
                    : i < stage
                      ? 'border-white/15 bg-white/5 text-slate-300'
                      : 'border-white/10 bg-black/20 text-slate-400 hover:border-white/25'
                }`}
              >
                <p className="text-[9px] font-mono tracking-wider uppercase opacity-80">0{i + 1}</p>
                <p className="text-[11px] font-semibold leading-tight">{s.title}</p>
              </button>
            </li>
          ))}
        </ol>
        <div className="lg:hidden -mx-1 overflow-x-auto pb-1">
          <ol className="flex gap-2 min-w-max px-1">
            {STAGES.map((s, i) => (
              <li key={s.key}>
                <button
                  type="button"
                  onClick={() => go(i)}
                  aria-current={i === stage ? 'step' : undefined}
                  className={`px-3 py-1.5 rounded-full border text-[10px] font-mono whitespace-nowrap ${
                    i === stage ? 'border-emerald-300/50 bg-emerald-400/15 text-emerald-200' : 'border-white/10 text-slate-400'
                  }`}
                >
                  {i + 1} · {s.title}
                </button>
              </li>
            ))}
          </ol>
        </div>
        <div className="h-1 mt-3 rounded-full bg-white/10 overflow-hidden">
          <div
            className="h-full bg-emerald-400 transition-all duration-500"
            style={{ width: `${((stage + 1) / STAGES.length) * 100}%` }}
          />
        </div>
      </nav>

      {/* Headline */}
      <div className="px-4 sm:px-6 pt-4">
        <StageHeadline
          key={`${stage}-headline`}
          phrases={active.phrases}
          eyebrow={active.eyebrow}
          testId={`journey-headline-${active.key}`}
        />
      </div>

      {/* Stage body */}
      <main className="relative flex-1 px-4 sm:px-6 py-4 min-h-[460px]">
        {loading && (
          <p className="absolute top-1 right-4 z-20 text-[10px] font-mono text-slate-400">
            Loading scientific slices…
          </p>
        )}
        <div key={stage} className="jr-stage">
          {stage === 0 && <StageEarth context={slice.context} />}
          {stage === 1 && <StageSatellite soil={slice.soil} />}
          {stage === 2 && <StageClimate climate={slice.climate} />}
          {stage === 3 && <StageCrops recommendation={slice.recommendation} />}
          {stage === 4 && <StageFarm farm={slice.farm} />}
          {stage === 5 && <StageGrowth growth={slice.growth} />}
          {stage === 6 && <StageMarket market={slice.market} />}
        </div>
      </main>

      {/* Controls */}
      <footer className="relative z-20 border-t border-white/[0.06] px-4 sm:px-6 py-3">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => go(stage - 1)} disabled={stage === 0}
              className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 disabled:opacity-40 hover:border-white/30 transition-colors flex items-center gap-1">
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <button
              type="button"
              onClick={() => setAutoPlaying((v) => !v)}
              aria-pressed={autoPlaying}
              className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 hover:border-white/30 transition-colors flex items-center gap-1.5"
            >
              {autoPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              {autoPlaying ? 'Pause tour' : 'Play tour'}
            </button>
            <button type="button" onClick={replay}
              className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 hover:border-white/30 transition-colors flex items-center gap-1.5">
              <RotateCcw className="w-3.5 h-3.5" /> Replay
            </button>
            <button type="button" onClick={() => go(stage + 1)} disabled={stage === STAGES.length - 1}
              className="px-3 py-1.5 rounded-full border border-white/15 text-[11px] font-mono text-slate-200 disabled:opacity-40 hover:border-white/30 transition-colors flex items-center gap-1">
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="flex items-center gap-3 text-[10px] font-mono text-slate-400">
            <span>Stage {stage + 1} / {STAGES.length} · {active.title}</span>
            <ProvenancePill entry={{ status: 'ESTIMATED', source: 'Mixed REAL observations, ESTIMATED models and SIMULATED scenarios' }} />
          </div>
        </div>
        <p className="mt-2 text-[10px] font-mono text-slate-500 flex items-center gap-1.5 flex-wrap">
          <FlaskConical className="w-3 h-3" aria-hidden="true" />
          REAL = observed upstream data · ESTIMATED = engine/reference output · SIMULATED = scenario projection · UNAVAILABLE = source missing.
          {Object.keys(failed).length > 0 && (
            <span className="text-amber-300/80"> · Degraded slices: {Object.keys(failed).join(', ')}</span>
          )}
        </p>
      </footer>
    </div>
  );
}
