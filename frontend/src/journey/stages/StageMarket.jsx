import React from 'react';
import { TrendingUp, AlertCircle, Scale } from 'lucide-react';
import { Card, Metric, ProvenancePill, SourceList, Disclaimer, Bar } from '../shared';

/**
 * Stage 7 — Agricultural market intelligence.
 * Reference economics are ESTIMATED; a live quote is shown only when a provider
 * returns one (REAL). FX follows the same REAL / ESTIMATED / UNAVAILABLE rule.
 */
export default function StageMarket({ market }) {
  const economics = market?.economics || {};
  const risk = market?.risk || {};
  const fx = market?.fx || {};
  const crops = economics.crops_economics || [];
  const top = crops[0];
  const liveQuote = top?.market_quote;
  const quoteStatus = liveQuote?.data_status || 'UNAVAILABLE';

  return (
    <div className="space-y-4" data-testid="stage-market">
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Indicative production (reference band)" status={{ status: economics.data_status || 'ESTIMATED' }} accent>
          <Metric label="Expected yield" value={top?.expected_yield_t ?? '—'} unit="t" note={`${top?.yield_t_ha ?? '—'} t/ha over ${economics.area_ha ?? '—'} ha`} />
          <Bar value={top?.profitability_score || 0} max={100} label="Profitability index" />
          <div className="grid grid-cols-2 gap-2 pt-1">
            <Metric label="Gross revenue" value={top?.gross_revenue_eur ?? '—'} unit="EUR" />
            <Metric label="Input cost" value={top?.input_cost_total_eur ?? '—'} unit="EUR" />
            <Metric label="Net margin" value={top?.net_margin_eur ?? '—'} unit="EUR" />
            <Metric label="Risk" value={top?.market_risk ?? risk.risk_level ?? '—'} />
          </div>
        </Card>

        <Card title="Price evidence" status={{ status: quoteStatus, source: liveQuote?.estimate_band?.reference_date }}>
          <Metric
            label="Reference farm-gate band"
            value={top ? `${top.price_low_eur_t}–${top.price_high_eur_t}` : '—'}
            unit="EUR/t"
            status={{ status: 'ESTIMATED' }}
            note={`Reference date ${top?.price_reference_date || 'n/a'} · not a transaction price`}
          />
          <div className="rounded-xl border border-white/10 bg-black/25 p-3 space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Live provider quote</span>
              <ProvenancePill entry={{ status: quoteStatus, source: liveQuote?.live_quote?.source_url }} />
            </div>
            {liveQuote?.live_quote ? (
              <p className="text-emerald-200">
                {liveQuote.live_quote.price} {liveQuote.live_quote.unit || 'EUR/t'} · {liveQuote.live_quote.timestamp || 'timestamp unavailable'}
              </p>
            ) : (
              <p className="text-slate-400">No configured live market feed; the ESTIMATED band above is the only price shown.</p>
            )}
            <p className="text-[10px] text-slate-500">Provider configured: {String(liveQuote?.provider_configured ?? false)}</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-black/25 p-3 space-y-1 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">FX reference EUR → MGA</span>
              <ProvenancePill entry={{ status: fx.data_status, source: fx.provider }} />
            </div>
            <p className="font-mono text-slate-200">{fx.rate ?? '—'}</p>
            <p className="text-[10px] text-slate-500">{fx.error || 'No bank fees or spreads included.'}</p>
          </div>
        </Card>

        <Card title="Market risk and alternatives" status={{ status: risk.data_status || 'ESTIMATED' }}>
          <div className="flex items-center gap-2">
            <Scale className="w-4 h-4 text-amber-300" aria-hidden="true" />
            <p className="text-sm text-white">{risk.risk_level || top?.market_risk || 'Risk not assessed'}</p>
          </div>
          <p className="text-[11px] text-slate-300 leading-relaxed">{risk.market_justification || top?.market_risk_justification || 'Indicative risk context.'}</p>
          {risk.safer_alternative ? (
            <p className="text-[11px] text-emerald-200 flex gap-1.5">
              <TrendingUp className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
              Safer alternative: {risk.safer_alternative}
            </p>
          ) : null}
          {risk.inflation_context ? (
            <p className="text-[10px] text-slate-500 leading-snug flex gap-1.5">
              <AlertCircle className="w-3 h-3 shrink-0 mt-0.5" aria-hidden="true" />
              {risk.inflation_context}
            </p>
          ) : null}
          <SourceList provenance={market?.provenance} />
        </Card>
      </div>

      <Card title="Crop economics summary" status={{ status: 'ESTIMATED' }}>
        <div className="overflow-x-auto">
          <table className="w-full text-[11px] font-mono text-slate-200 min-w-[560px]">
            <thead>
              <tr className="text-left text-slate-400 border-b border-white/10">
                <th className="py-2 font-normal">Crop</th>
                <th className="py-2 font-normal text-right">Yield t/ha</th>
                <th className="py-2 font-normal text-right">Production t</th>
                <th className="py-2 font-normal text-right">Price EUR/t</th>
                <th className="py-2 font-normal text-right">Revenue EUR</th>
                <th className="py-2 font-normal text-right">Cost EUR</th>
                <th className="py-2 font-normal text-right">Margin EUR</th>
                <th className="py-2 font-normal text-right">Risk</th>
              </tr>
            </thead>
            <tbody>
              {crops.map((c) => (
                <tr key={c.crop_name} className="border-b border-white/5">
                  <td className="py-2 text-slate-100">{c.crop_name}</td>
                  <td className="py-2 text-right">{c.yield_t_ha}</td>
                  <td className="py-2 text-right">{c.expected_yield_t}</td>
                  <td className="py-2 text-right">{c.price_eur_t}</td>
                  <td className="py-2 text-right">{c.gross_revenue_eur}</td>
                  <td className="py-2 text-right">{c.input_cost_total_eur}</td>
                  <td className="py-2 text-right">{c.net_margin_eur}</td>
                  <td className="py-2 text-right">{c.market_risk}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Disclaimer>
          These figures combine ESTIMATED reference yields and indicative price bands with SIMULATED
          production assumptions. They support teaching and planning only; confirm prices, yields and
          costs with current local market data and official advisories before any commercial decision.
        </Disclaimer>
      </Card>
    </div>
  );
}
