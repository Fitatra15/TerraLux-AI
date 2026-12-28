import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Eye,
  Layers,
  TrendingUp,
  Target,
  ClipboardCheck,
  GraduationCap,
  Satellite,
  CloudRainWind,
  Sprout,
  BookOpen,
  ShieldCheck,
  ArrowRight,
} from 'lucide-react';
import apiClient from '../api/client';

/**
 * Second public homepage section (below the automatic cinematic film on
 * /login). It explains TerraLux-AI in plain scientific terms, presents the
 * observe → learn advisory cycle, the four intelligence domains, the provenance
 * status taxonomy, and honest live platform/film status chips.
 *
 * Scientific policy: no fabricated measurements, prices or accuracies here.
 * Every capability cites the real backend module or data source; statuses use
 * REAL / ESTIMATED / SIMULATED / UNAVAILABLE. No navigation or playback
 * controls are introduced.
 */

const PIPELINE = [
  {
    key: 'observe',
    label: 'OBSERVE',
    icon: Eye,
    title: 'Capture field signals',
    text: 'Gridded climate, rainfall, soil and satellite-derived signals attached to a parcel record.',
    sources: 'NASA POWER · Open-Meteo · ISRIC SoilGrids · Sentinel alerts',
    status: 'REAL / UNAVAILABLE',
  },
  {
    key: 'understand',
    label: 'UNDERSTAND',
    icon: Layers,
    title: 'Profile the land',
    text: 'Soil horizons, organic carbon, texture and water-holding capacity read from mapping models.',
    sources: 'ISRIC SoilGrids · soil moisture heuristic',
    status: 'ESTIMATED',
  },
  {
    key: 'predict',
    label: 'PREDICT',
    icon: TrendingUp,
    title: 'Rank crop options',
    text: 'Rule-based suitability against climate windows and soils; season runs are simulated in the twin.',
    sources: 'FAO ECOCROP · engine rules v2 · digital twin',
    status: 'ESTIMATED / SIMULATED',
  },
  {
    key: 'decide',
    label: 'DECIDE',
    icon: Target,
    title: 'Form advisory plans',
    text: 'Crop shortlists, planting calendars, species mixes and restoration actions for the parcel.',
    sources: 'Agronomy service · restoration service',
    status: 'ESTIMATED',
  },
  {
    key: 'evaluate',
    label: 'EVALUATE',
    icon: ClipboardCheck,
    title: 'Compare outcomes',
    text: 'Yield, water use, gross margin and environmental indicators compared under simulated conditions.',
    sources: 'Twin scenarios · indicative reference prices',
    status: 'SIMULATED / ESTIMATED',
  },
  {
    key: 'learn',
    label: 'LEARN',
    icon: GraduationCap,
    title: 'Ground in literature',
    text: 'Retrieval over scientific metadata with citations; records feed the next season’s review.',
    sources: 'OpenAlex · Crossref · RAG service',
    status: 'REAL / ESTIMATED',
  },
];

const DOMAINS = [
  {
    key: 'eo',
    testId: 'domain-eo',
    icon: Satellite,
    title: 'Earth Observation Intelligence',
    summary: 'Climatology and remote-sensing evidence for each parcel.',
    points: [
      'NASA POWER gridded solar, temperature and rainfall climatology with retrieval timestamps.',
      'Open-Meteo current conditions when reachable; explicit UNAVAILABLE payload during degradation.',
      'Sentinel-2 change-alert framework; imagery needs CDSE credentials and stays unavailable without them.',
    ],
    chips: ['NASA POWER', 'Open-Meteo', 'Sentinel-2 (CDSE)', 'Reference basemap'],
  },
  {
    key: 'environment',
    testId: 'domain-environment',
    icon: CloudRainWind,
    title: 'Environmental Intelligence',
    summary: 'Water, climate risk and restoration ecology.',
    points: [
      'Rainfall, evapotranspiration and soil-moisture proxies with units and uncertainty notes.',
      'Multi-use reforestation species for Madagascar, with indicative biomass clearly non-certified.',
      'Degraded external providers are reported as UNAVAILABLE instead of being filled with assumptions.',
    ],
    chips: ['Open-Meteo', 'Soil moisture heuristic', 'FAO species reference'],
  },
  {
    key: 'agronomy',
    testId: 'domain-agri',
    icon: Sprout,
    title: 'Agricultural Intelligence',
    summary: 'From parcel geometry to ranked crop recommendations.',
    points: [
      'Parcel geometry validation, soil-layer summary and ECOCROP suitability ranking with reasons.',
      'Internal resilience assessment; the SHA-256 seal proves document integrity, not external certification.',
      'Leaf-scouting support module; diagnosis stays UNAVAILABLE while its model artifact is absent.',
    ],
    chips: ['ISRIC SoilGrids', 'FAO ECOCROP', 'Engine rules v2'],
  },
  {
    key: 'market',
    testId: 'domain-market',
    icon: BookOpen,
    title: 'Scientific and Market Intelligence',
    summary: 'Literature grounding and honest economics.',
    points: [
      'Retrieval over OpenAlex and Crossref metadata; CORE results appear only when its key is configured.',
      'Indicative reference price bands and FX context labelled ESTIMATED; live quotes require a provider.',
      'Digital-twin economics show simulated yield, water and gross-margin scenarios, never measured output claims.',
    ],
    chips: ['OpenAlex', 'Crossref', 'RAG citations', 'Simulated economics'],
  },
];

const STATUS_LEGEND = [
  { label: 'REAL', tone: 'real', text: 'Observed or retrieved from a named source with a timestamp.' },
  { label: 'ESTIMATED', tone: 'estimated', text: 'Derived by a rule or model from source data; not a direct measurement.' },
  { label: 'SIMULATED', tone: 'simulated', text: 'Digital-twin scenario output used for comparison, not a recorded harvest.' },
  { label: 'UNAVAILABLE', tone: 'unavailable', text: 'Provider missing, degraded or unconfigured; reported transparently.' },
];

function usePublicStatus() {
  const [status, setStatus] = useState({ health: 'loading', film: 'loading' });
  useEffect(() => {
    let alive = true;
    const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
    (async () => {
      // Health: one retry after a transient aborted/degraded response; a real
      // failure still renders the honest "offline" chip instead of guessing.
      for (let attempt = 0; attempt < 2 && alive; attempt += 1) {
        try {
          const res = await apiClient.get('/health', { timeout: 8000 });
          if (alive) {
            setStatus((s) => ({
              ...s,
              health: { ok: res.data?.status === 'ok', revision: res.data?.revision || null },
            }));
          }
          break;
        } catch {
          if (attempt === 1 && alive) setStatus((s) => ({ ...s, health: { ok: false } }));
          else await wait(1200);
        }
      }
      for (let attempt = 0; attempt < 2 && alive; attempt += 1) {
        try {
          const res = await apiClient.get('/journey/film', { timeout: 10000 });
          if (alive) {
            setStatus((s) => ({
              ...s,
              film: {
                ok: Boolean(res.data?.auto_presentation),
                scenes: Array.isArray(res.data?.scenes) ? res.data.scenes.length : 0,
              },
            }));
          }
          break;
        } catch {
          if (attempt === 1 && alive) setStatus((s) => ({ ...s, film: { ok: false } }));
          else await wait(1500);
        }
      }
    })();
    return () => { alive = false; };
  }, []);
  return status;
}

export default function PublicScienceSections({ onSignIn }) {
  const status = usePublicStatus();

  return (
    <main className="science-sections relative z-10 bg-[#04100b] text-slate-100">
      {/* Mission band */}
      <section className="mx-auto max-w-6xl px-5 sm:px-8 pt-14 pb-10" aria-labelledby="mission-heading">
        <p className="font-mono text-[10px] sm:text-[11px] tracking-[0.28em] uppercase text-emerald-300/80">
          TerraLux-AI · Agricultural intelligence platform
        </p>
        <h1
          id="mission-heading"
          className="mt-4 font-serif text-3xl sm:text-4xl lg:text-5xl font-bold leading-tight text-white max-w-3xl"
        >
          From Earth observation to field-level agronomic decisions
        </h1>
        <p className="mt-5 max-w-3xl text-sm sm:text-base leading-relaxed text-slate-300">
          TerraLux-AI combines gridded climate data, soil profiles, crop-suitability rules, scientific
          literature and a simulation digital twin into one advisory workflow. Every result carries a
          provenance label so a researcher can tell an observed signal from a model estimate, a
          simulation, or a missing provider — a simulated crop growth result is never presented as a
          measured harvest.
        </p>

        <div className="mt-8 flex flex-wrap items-center gap-3">
          <button
            type="button"
            data-testid="section-signin"
            onClick={onSignIn}
            className="inline-flex items-center gap-2 rounded-full bg-emerald-400 px-5 py-2.5 text-xs sm:text-sm font-semibold font-mono text-black hover:bg-emerald-300 transition-colors"
          >
            <ArrowRight className="w-4 h-4" aria-hidden="true" />
            Sign in to open your parcels
          </button>
          <Link
            to="/about"
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-5 py-2.5 text-xs sm:text-sm font-mono text-slate-200 hover:bg-white/10 transition-colors"
          >
            About the platform
          </Link>
          <Link
            to="/guides"
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-5 py-2.5 text-xs sm:text-sm font-mono text-slate-200 hover:bg-white/10 transition-colors"
          >
            Field guides
          </Link>
        </div>

        {/* Live public status strip */}
        <div className="mt-8 grid gap-3 sm:grid-cols-2" data-testid="public-status-strip">
          <div className="glass-card rounded-2xl p-4" aria-label="Platform API status">
            <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-slate-400">Platform API</p>
            <p className="mt-2 text-sm font-semibold text-white">
              {status.health === 'loading' && 'Checking health endpoint…'}
              {status.health !== 'loading' && status.health.ok && (
                <span className="text-emerald-300">
                  Online
                  {status.health.revision ? (
                    <span className="ml-2 font-mono text-[10px] text-slate-400">
                      revision {status.health.revision.slice(0, 7)}
                    </span>
                  ) : null}
                </span>
              )}
              {status.health !== 'loading' && !status.health.ok && (
                <span className="text-slate-300">Unreachable right now — shown offline honestly</span>
              )}
            </p>
          </div>
          <div className="glass-card rounded-2xl p-4" aria-label="Automatic film status">
            <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-slate-400">Automatic 3D overview</p>
            <p className="mt-2 text-sm font-semibold text-white">
              {status.film === 'loading' && 'Loading film contract…'}
              {status.film !== 'loading' && status.film.ok && (
                <span className="text-emerald-300">
                  Automatic sequence enabled
                  <span className="ml-2 font-mono text-[10px] text-slate-400">
                    {status.film.scenes > 0 ? `${status.film.scenes} beats` : 'data-driven'} · no playback controls
                  </span>
                </span>
              )}
              {status.film !== 'loading' && !status.film.ok && (
                <span className="text-slate-300">Degraded fallback sequence with preserved status labels</span>
              )}
            </p>
          </div>
        </div>
      </section>

      {/* Advisory cycle */}
      <section className="mx-auto max-w-6xl px-5 sm:px-8 py-10" aria-labelledby="cycle-heading">
        <h2 id="cycle-heading" className="font-serif text-2xl sm:text-3xl font-bold text-white">
          Observe → Understand → Predict → Decide → Evaluate → Learn
        </h2>
        <p className="mt-3 max-w-3xl text-sm text-slate-300">
          Six consecutive analytical steps move from raw observation to a reviewed, evidence-backed
          recommendation. Each step keeps its inputs, method and status label visible.
        </p>
        <ol className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          {PIPELINE.map((step, index) => (
            <li
              key={step.key}
              data-testid={`pipeline-${step.key}`}
              className="glass-card glass-card-hover rounded-2xl p-4 flex flex-col"
            >
              <div className="flex items-center gap-2">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-400/10 border border-emerald-300/25">
                  <step.icon className="h-4 w-4 text-emerald-300" aria-hidden="true" />
                </span>
                <span className="font-mono text-[10px] tracking-[0.18em] text-emerald-300/90">
                  {String(index + 1).padStart(2, '0')} · {step.label}
                </span>
              </div>
              <h3 className="mt-3 text-sm font-semibold text-white">{step.title}</h3>
              <p className="mt-2 text-xs leading-relaxed text-slate-300 flex-1">{step.text}</p>
              <p className="mt-3 font-mono text-[10px] text-slate-400">{step.sources}</p>
              <p className="mt-1 font-mono text-[10px] text-emerald-300/80">{step.status}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Four intelligence domains */}
      <section className="mx-auto max-w-6xl px-5 sm:px-8 py-10" aria-labelledby="domains-heading">
        <h2 id="domains-heading" className="font-serif text-2xl sm:text-3xl font-bold text-white">
          Four scientific intelligence domains
        </h2>
        <p className="mt-3 max-w-3xl text-sm text-slate-300">
          Each domain maps to an existing backend service; cards summarize what the platform computes
          and which sources support it, without reproducing figures that belong to the live records.
        </p>
        <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-5">
          {DOMAINS.map((domain) => (
            <article key={domain.key} data-testid={domain.testId} className="glass-card rounded-2xl p-5 sm:p-6">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-400/10 border border-emerald-300/25">
                  <domain.icon className="h-5 w-5 text-emerald-300" aria-hidden="true" />
                </span>
                <div>
                  <h3 className="text-base sm:text-lg font-semibold text-white">{domain.title}</h3>
                  <p className="text-xs text-slate-400">{domain.summary}</p>
                </div>
              </div>
              <ul className="mt-4 space-y-2.5">
                {domain.points.map((point) => (
                  <li key={point} className="flex gap-2.5 text-xs sm:text-sm leading-relaxed text-slate-300">
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400/80" aria-hidden="true" />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-4 flex flex-wrap gap-2">
                {domain.chips.map((chip) => (
                  <span
                    key={chip}
                    className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 font-mono text-[10px] text-slate-300"
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Provenance legend */}
      <section className="mx-auto max-w-6xl px-5 sm:px-8 py-10" aria-labelledby="provenance-heading">
        <h2 id="provenance-heading" className="font-serif text-2xl sm:text-3xl font-bold text-white">
          Every result carries a status label
        </h2>
        <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {STATUS_LEGEND.map((item) => (
            <div key={item.label} className="glass-card rounded-2xl p-4" data-testid={`status-${item.tone}`}>
              <span className={`status-badge status-badge-${item.tone}`}>{item.label}</span>
              <p className="mt-3 text-xs leading-relaxed text-slate-300">{item.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Footer navigation and honesty note */}
      <footer className="border-t border-white/10">
        <div className="mx-auto max-w-6xl px-5 sm:px-8 py-8 flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap gap-x-6 gap-y-2 text-xs font-mono text-slate-300">
            <Link to="/about" className="hover:text-emerald-300 transition-colors">About</Link>
            <Link to="/guides" className="hover:text-emerald-300 transition-colors">Field guides</Link>
            <Link to="/privacy" className="hover:text-emerald-300 transition-colors">Privacy notice</Link>
            <Link to="/terms" className="hover:text-emerald-300 transition-colors">Terms of use</Link>
          </div>
          <p className="max-w-xl text-[11px] leading-relaxed text-slate-400">
            Research advisory tool: not a bankable certification, not a phytosanitary certificate, and
            biomass or carbon figures remain indicative estimates. Missing scientific providers are
            reported as UNAVAILABLE rather than replaced with assumed values.
          </p>
        </div>
      </footer>
    </main>
  );
}
