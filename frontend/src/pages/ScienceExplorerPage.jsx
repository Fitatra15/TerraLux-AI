import React, { useEffect, useState } from 'react';
import { Search, Database, BookOpen, Network, RefreshCw, ExternalLink, ShieldAlert } from 'lucide-react';
import { apiClient } from '../api/client';

const KIND_LABELS = {
  literature: 'Scientific literature',
  dataset: 'Dataset / indicator',
  api_observational: 'Observational API',
  local_catalog: 'Local curated catalogue',
};

function StatusBadge({ status }) {
  const map = {
    REAL: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
    ESTIMATED: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
    UNAVAILABLE: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
    CONFIGURED: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/30',
    UNKNOWN: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
  };
  return (
    <span className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-mono font-bold ${map[status] || map.UNKNOWN}`}>
      {status || 'UNKNOWN'}
    </span>
  );
}

/**
 * Axis 3 — Scientific Intelligence dashboard: source catalogue, literature search,
 * knowledge-graph summary and honest licence/access presentation.
 */
export default function ScienceExplorerPage() {
  const [status, setStatus] = useState(null);
  const [sources, setSources] = useState([]);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [graph, setGraph] = useState(null);
  const [report, setReport] = useState(null);
  const [domain, setDomain] = useState('');
  const [error, setError] = useState(null);

  const loadStatus = () => {
    apiClient.get('/science/status').then((res) => setStatus(res.data)).catch(() => setStatus(null));
    apiClient.get('/science/sources').then((res) => setSources(res.data.sources || [])).catch(() => setSources([]));
    apiClient.get('/science/graph/summary').then((res) => setGraph(res.data)).catch(() => setGraph(null));
  };

  useEffect(() => { loadStatus(); }, []);

  const runSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await apiClient.get('/science/search', {
        params: { q: query.trim(), allow_live: false, top_k: 8 },
      });
      setResults(res.data.results || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Search request failed.');
      setResults([]);
    } finally {
      setSearching(false);
    }
  };

  const runOfflineIngest = async () => {
    try {
      const res = await apiClient.post('/science/ingest', { live: false });
      setReport(res.data);
      loadStatus();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Ingestion request failed.');
    }
  };

  const filteredSources = domain ? sources.filter((s) => (s.domains || []).includes(domain)) : sources;

  return (
    <div className="min-h-screen p-4 sm:p-6 lg:p-10 max-w-6xl mx-auto space-y-6" data-testid="science-explorer">
      <header className="space-y-2">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs font-mono">
          <Network className="w-3.5 h-3.5" /> Axis 3 · Global Scientific Knowledge Infrastructure
        </div>
        <h1 className="text-3xl sm:text-4xl font-serif text-white">Scientific Intelligence Explorer</h1>
        <p className="text-sm text-slate-400 max-w-3xl">
          Modular scientific sources, literature metadata, datasets and knowledge-graph links.
          Literature records store metadata and permitted abstracts only; full text remains governed by publisher licences.
        </p>
      </header>

      {/* Overview cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: 'Indexed records', value: status?.record_counts?.total ?? '—', icon: Database },
          { label: 'Connected catalogue entries', value: sources.length || '—', icon: BookOpen },
          { label: 'Graph nodes', value: graph?.total_nodes ?? '—', icon: Network },
          { label: 'Graph edges', value: graph?.total_edges ?? '—', icon: Network },
        ].map((card) => (
          <div key={card.label} className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 space-y-1">
            <card.icon className="w-4 h-4 text-emerald-300" />
            <div className="text-2xl font-bold text-white">{card.value}</div>
            <div className="text-[10px] font-mono text-slate-400 uppercase tracking-wide">{card.label}</div>
          </div>
        ))}
      </div>

      {/* Search */}
      <form onSubmit={runSearch} className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 space-y-3">
        <div className="flex items-center gap-2">
          <Search className="w-4 h-4 text-emerald-300" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search indexed scientific records (e.g. maize drought, soil organic matter, NDVI yield)…"
            className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
          />
          <button type="submit" disabled={searching} className="px-5 py-2.5 rounded-full bg-emerald-400 text-black text-xs font-mono font-bold hover:bg-emerald-300 disabled:opacity-50">
            {searching ? 'Searching…' : 'Search'}
          </button>
        </div>
        {error && <p className="text-[11px] font-mono text-red-300">{error}</p>}
        <p className="text-[10px] font-mono text-slate-500">
          Local index search (metadata/abstracts). Live index fan-out runs from the API layer with retries and quotas.
        </p>
      </form>

      {/* Results */}
      {results.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-serif font-bold text-white">Results ({results.length})</h2>
          <div className="space-y-3">
            {results.map((r) => (
              <article key={r.id || r.fingerprint} className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <h3 className="text-sm font-bold text-white leading-snug">{r.title || 'Untitled record'}</h3>
                    <p className="text-[11px] font-mono text-slate-400">
                      {r.provider || r.source_id} · {r.year || 'year n/a'} · {r.venue || 'venue n/a'}
                    </p>
                  </div>
                  <div className="flex gap-1.5"><StatusBadge status={r.data_status} /></div>
                </div>
                {r.abstract && <p className="text-xs text-slate-300 line-clamp-3">{r.abstract}</p>}
                <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
                  <span className="px-2 py-0.5 rounded bg-white/5 text-slate-300">
                    Licence: {r.license?.spdx || r.license?.access_status || 'unknown'}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-white/5 text-slate-300">
                    Access: {r.license?.access_status || 'unknown'}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-white/5 text-slate-400">{r.fulltext_policy}</span>
                  {r.doi && <span className="px-2 py-0.5 rounded bg-white/5 text-cyan-300">DOI: {r.doi}</span>}
                  {r.url && (
                    <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-emerald-300 hover:text-emerald-200">
                      Open source record <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </article>
            ))}
          </div>
        </div>
      )}

      {/* Catalogue */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-serif font-bold text-white flex items-center gap-2"><Database className="w-4 h-4 text-emerald-300" /> Data-source catalogue</h2>
          <select value={domain} onChange={(e) => setDomain(e.target.value)} className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white">
            <option value="">All domains</option>
            {(status?.domains || []).map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filteredSources.map((s) => (
            <div key={s.source_id} className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-xs font-bold text-white">{s.name}</h3>
                  <p className="text-[10px] font-mono text-slate-400">{s.provider}</p>
                </div>
                <StatusBadge status={s.health?.last_status || 'UNKNOWN'} />
              </div>
              <p className="text-[11px] text-slate-300">{s.description}</p>
              <div className="flex flex-wrap gap-1.5 text-[10px] font-mono">
                <span className="px-2 py-0.5 rounded bg-white/5 text-slate-300">{KIND_LABELS[s.kind] || s.kind}</span>
                <span className="px-2 py-0.5 rounded bg-white/5 text-slate-300">Access: {s.access}</span>
                <span className="px-2 py-0.5 rounded bg-white/5 text-slate-400 break-all">Licence: {s.license}</span>
              </div>
              {s.honesty_note && <p className="text-[10px] font-mono text-amber-200/80">{s.honesty_note}</p>}
            </div>
          ))}
        </div>
      </section>

      {/* Ingestion */}
      <section className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <RefreshCw className="w-4 h-4 text-emerald-300" /> Incremental ingestion (local curated layer)
        </div>
        <p className="text-[11px] font-mono text-slate-400">
          Registers the local ECOCROP catalogue without network calls. Live literature connectors run through authenticated
          retried endpoints with caching and quotas; unreachable sources are reported UNAVAILABLE.
        </p>
        <button onClick={runOfflineIngest} className="px-4 py-2 rounded-full bg-emerald-400 text-black text-xs font-mono font-bold hover:bg-emerald-300">
          Refresh local catalogue
        </button>
        {report && (
          <pre className="text-[10px] font-mono text-slate-300 bg-black/30 rounded-xl p-3 overflow-x-auto">
{JSON.stringify({ totals: report.totals, record_status: report.record_status_totals, disclaimer: report.disclaimer }, null, 2)}
          </pre>
        )}
      </section>

      <div className="flex items-start gap-2 p-3 rounded-xl bg-amber-500/10 border border-amber-400/20 text-[11px] font-mono text-amber-200/90">
        <ShieldAlert className="w-4 h-4 shrink-0" />
        Scientific credibility policy: every record keeps its licence and access status; no full-text reproduction,
        no fabricated papers, and no model performance claims without validated evidence.
      </div>
    </div>
  );
}
