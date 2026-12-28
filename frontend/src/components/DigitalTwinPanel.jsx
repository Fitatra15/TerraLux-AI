import React, { useEffect, useState } from 'react';
import { FlaskConical, Plus, GitCompareArrows, Loader2, AlertTriangle } from 'lucide-react';
import { apiClient } from '../api/client';
import ProvenanceBadge from './ProvenanceBadge';

/**
 * Mission 1.7 — Digital Twin panel.
 * Runs owner-scoped what-if scenarios (baseline, drought, cyclone, crop swap, price shock).
 * Every output carries a SIMULATED badge; inputs show their own provenance status
 * (REAL / ESTIMATED / UNAVAILABLE). No carbon-credit or certified-yield language.
 */
const SCENARIO_TYPES = [
  { value: 'baseline', label: 'Baseline season' },
  { value: 'drought', label: 'Drought stress' },
  { value: 'cyclone', label: 'Cyclone / storm' },
  { value: 'crop_swap', label: 'Crop swap' },
  { value: 'price_shock', label: 'Price shock' },
];

export default function DigitalTwinPanel({ parcelId }) {
  const [scenarios, setScenarios] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [scenarioType, setScenarioType] = useState('baseline');
  const [name, setName] = useState('');
  const [compareIds, setCompareIds] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get(`/parcels/${parcelId}/twin/scenarios`);
      setScenarios(res.data.scenarios || []);
    } catch (e) {
      setError(e.response?.data?.detail || 'Unable to load twin scenarios.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (parcelId) load();
  }, [parcelId]);

  const createScenario = async (event) => {
    event.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const res = await apiClient.post(`/parcels/${parcelId}/twin/scenarios`, {
        scenario_type: scenarioType,
        name: name.trim() || SCENARIO_TYPES.find((s) => s.value === scenarioType)?.label,
      });
      setName('');
      await load();
      setDetail(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || 'Scenario creation failed.');
    } finally {
      setCreating(false);
    }
  };

  const openDetail = async (id) => {
    try {
      const res = await apiClient.get(`/twin/scenarios/${id}`);
      setDetail(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || 'Unable to load scenario detail.');
    }
  };

  const toggleCompare = (id) => {
    setCompareIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2)
    );
  };

  const runCompare = async () => {
    if (compareIds.length !== 2) return;
    setError(null);
    try {
      const res = await apiClient.post(`/parcels/${parcelId}/twin/compare`, { scenario_ids: compareIds });
      setComparison(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || 'Comparison failed.');
    }
  };

  const metricRows = comparison?.rows || [];

  return (
    <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
          <FlaskConical className="w-4 h-4 text-accent" /> Digital Twin — scenario simulations
        </h3>
        <ProvenanceBadge status="SIMULATED" theme="light" />
      </div>

      <p className="text-[11px] text-gray-600 bg-amber-50 border border-amber-100 rounded-xl p-3 flex gap-2">
        <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0 mt-0.5" />
        All projections below are SIMULATED what-if outcomes with explicit uncertainty bands.
        They are not measured yields, certified results, or carbon-credit claims.
      </p>

      <form onSubmit={createScenario} className="flex flex-wrap gap-2 items-end">
        <label className="text-[11px] text-gray-500 flex flex-col gap-1">
          Scenario
          <select
            value={scenarioType}
            onChange={(e) => setScenarioType(e.target.value)}
            className="text-sm border border-gray-200 rounded-xl px-3 py-2 bg-white"
          >
            {SCENARIO_TYPES.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
          </select>
        </label>
        <label className="text-[11px] text-gray-500 flex flex-col gap-1">
          Label
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Dry-season 2027"
            className="text-sm border border-gray-200 rounded-xl px-3 py-2 w-44"
          />
        </label>
        <button
          type="submit"
          disabled={creating}
          className="flex items-center gap-1.5 text-sm bg-forest text-white rounded-xl px-4 py-2 hover:opacity-90 disabled:opacity-50"
        >
          {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
          Run scenario
        </button>
      </form>

      {error && <p className="text-xs text-red-600">{error}</p>}

      {loading && (
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading scenarios…
        </div>
      )}

      {!loading && scenarios.length === 0 && (
        <p className="text-[11px] text-gray-500 bg-gray-50 border border-dashed border-gray-200 rounded-xl p-3">
          No saved scenarios yet. Run a baseline scenario first, then compare drought, cyclone or
          price-shock alternatives.
        </p>
      )}

      {scenarios.length > 0 && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2 text-[11px] text-gray-500">
            <GitCompareArrows className="w-3.5 h-3.5" />
            Select two saved scenarios to compare; then press Compare.
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-100">
                  <th className="py-2">
                    <span className="sr-only">Select</span>
                  </th>
                  <th className="py-2">Scenario</th>
                  <th className="py-2">Yield (t/ha)</th>
                  <th className="py-2">Yield band</th>
                  <th className="py-2">Stress</th>
                  <th className="py-2">Deficit (mm)</th>
                  <th className="py-2">Margin (EUR)</th>
                  <th className="py-2"></th>
                </tr>
              </thead>
              <tbody>
                {scenarios.map((s) => (
                  <tr key={s.id} className="border-b border-gray-50">
                    <td>
                      <input
                        type="checkbox"
                        checked={compareIds.includes(s.id)}
                        onChange={() => toggleCompare(s.id)}
                      />
                    </td>
                    <td className="py-2">
                      <span className="font-medium">{s.name}</span>
                      <span className="block text-[10px] text-gray-400">{s.scenario_type}</span>
                    </td>
                    <td className="py-2">{s.summary?.yield_t_ha}</td>
                    <td className="py-2">
                      {s.summary?.yield_low_t_ha} – {s.summary?.yield_high_t_ha}
                    </td>
                    <td className="py-2">{s.summary?.stress_index}</td>
                    <td className="py-2">{s.summary?.cumulative_deficit_mm}</td>
                    <td className="py-2">{s.summary?.margin_eur}</td>
                    <td>
                      <button
                        onClick={() => openDetail(s.id)}
                        className="text-[11px] text-accent hover:underline"
                      >
                        Assumptions
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            onClick={runCompare}
            disabled={compareIds.length !== 2}
            className="text-xs bg-accent text-white rounded-xl px-4 py-2 disabled:opacity-40"
          >
            Compare selected
          </button>
        </div>
      )}

      {comparison && (
        <div className="space-y-2">
          <h4 className="text-xs font-bold text-forest">Side-by-side comparison (SIMULATED)</h4>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-100">
                  <th className="py-2">Metric</th>
                  {metricRows.map((row) => (
                    <th key={row.scenario_id} className="py-2">{row.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[
                  ['Yield (t/ha)', 'yield_t_ha'],
                  ['Stress index', 'stress_index'],
                  ['Water deficit (mm)', 'cumulative_deficit_mm'],
                  ['Margin (EUR)', 'margin_eur'],
                ].map(([label, key]) => (
                  <tr key={key} className="border-b border-gray-50">
                    <td className="py-2 text-gray-600">{label}</td>
                    {metricRows.map((row) => {
                      const delta = row.deltas_vs_baseline?.[key]?.relative_pct;
                      return (
                        <td key={row.scenario_id} className="py-2">
                          {row.metrics[key]}
                          {delta != null && (
                            <span className={`ml-1 text-[10px] ${delta <= 0 ? 'text-red-500' : 'text-green-600'}`}>
                              ({delta > 0 ? '+' : ''}{delta}%)
                            </span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[10px] text-gray-500">{comparison.disclaimer}</p>
        </div>
      )}

      {detail && (
        <div className="space-y-2 border-t border-gray-100 pt-3">
          <h4 className="text-xs font-bold text-forest">
            Assumption manifest — {detail.name}
          </h4>
          <ul className="text-[11px] space-y-1">
            {detail.assumptions?.map((a) => (
              <li key={a.key} className="flex flex-wrap gap-2 items-center">
                <span className="font-medium w-56">{a.label}</span>
                <span className="text-gray-500">{String(a.value)} {a.unit}</span>
                {a.source && <span className="text-[10px] text-gray-400">· {a.source}</span>}
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                    a.data_status === 'REAL'
                      ? 'bg-green-50 text-green-700'
                      : a.data_status === 'ESTIMATED'
                      ? 'bg-blue-50 text-blue-700'
                      : a.data_status === 'SIMULATED'
                      ? 'bg-amber-50 text-amber-700'
                      : 'bg-gray-100 text-gray-500'
                  }`}
                >
                  {a.data_status}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
