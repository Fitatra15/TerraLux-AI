import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { Card, Metric, SourceList, Disclaimer, Bar } from '../shared';

/**
 * Stage 3 — Climate intelligence.
 * REAL: Open-Meteo current/16-day forecast and NASA POWER observed series when
 * the upstream responds; otherwise each tile degrades to an explicit label.
 */
function statusOf(mode) {
  return mode === 'live' ? 'REAL' : 'UNAVAILABLE';
}

export default function StageClimate({ climate }) {
  const current = climate?.current || {};
  const forecast = (climate?.forecast_days || []).slice(0, 8);
  const reference = climate?.reference_12m || {};
  const gdd = climate?.gdd || {};
  const balance = climate?.water_balance || {};
  const anomalies = climate?.anomalies || {};
  const alerts = climate?.alerts?.alerts || climate?.short_term_alerts || [];

  const liveStatus = statusOf(climate?.current && climate?.forecast_days?.length ? 'live' : 'degraded');
  const refStatus = statusOf(reference.data_mode);

  return (
    <div className="space-y-4" data-testid="stage-climate">
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Metric label="Temperature" value={current.temperature_c ?? '—'} unit="°C" status={{ status: liveStatus, source: 'Open-Meteo current' }} note={current.observed_at ? `Observed ${current.observed_at}` : 'No current reading'} />
        <Metric label="Relative humidity" value={current.relative_humidity_pct ?? '—'} unit="%" status={{ status: liveStatus, source: 'Open-Meteo current' }} />
        <Metric label="Precipitation now" value={current.precipitation_mm ?? '—'} unit="mm" status={{ status: liveStatus, source: 'Open-Meteo current' }} />
        <Metric label="Wind" value={current.wind_speed_kmh ?? '—'} unit="km/h" status={{ status: liveStatus, source: 'Open-Meteo current' }} />
        <Metric label="Reference ET0" value={current.et0_mm ?? '—'} unit="mm" status={{ status: liveStatus, source: 'FAO ET0 from Open-Meteo' }} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Forecast horizon (Open-Meteo, capped at 16 days)" status={{ status: liveStatus, source: 'Open-Meteo daily forecast' }}>
          {forecast.length ? (
            <div className="space-y-2">
              {forecast.map((day) => (
                <div key={day.date} className="grid grid-cols-[64px_1fr_70px] items-center gap-2 text-[11px] font-mono text-slate-300">
                  <span>{day.date?.slice(5)}</span>
                  <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                    <div className="h-full bg-sky-400/80" style={{ width: `${Math.min(100, (day.rain_mm || 0) * 6)}%` }} />
                  </div>
                  <span className="text-right">{day.temp_min_c ?? '—'}° / {day.temp_max_c ?? '—'}° · {day.rain_mm ?? 0} mm</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400">Forecast unavailable in degraded mode.</p>
          )}
          <Disclaimer>Beyond 16 days the platform uses stage scenarios, never deterministic weather claims.</Disclaimer>
        </Card>

        <Card title="NASA POWER 12-month reference (D-4 lag)" status={{ status: refStatus, source: reference.source }}>
          <div className="grid grid-cols-2 gap-2">
            <Metric label="Total rainfall" value={reference.total_rain_mm ?? '—'} unit="mm" status={{ status: refStatus }} />
            <Metric label="Mean temperature" value={reference.mean_temperature_c ?? '—'} unit="°C" status={{ status: refStatus }} />
            <Metric label="Mean humidity" value={reference.mean_relative_humidity_pct ?? '—'} unit="%" status={{ status: refStatus }} />
            <Metric label="Wet days ≥10 mm" value={reference.wet_days_ge_10mm ?? '—'} status={{ status: refStatus }} />
          </div>
          <p className="text-[10px] font-mono text-slate-500">
            {reference.period ? `${reference.period.start} → ${reference.period.end}` : 'Period unavailable'}
            {reference.days_observed ? ` · ${reference.days_observed} observed days` : ''}
          </p>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Growing degree days (base 10 °C)" status={climate?.days_observed ? { status: 'REAL', source: 'NASA POWER daily series' } : { status: 'UNAVAILABLE' }}>
          <Metric label="Cumulative GDD" value={gdd.cumulative_gdd ?? '—'} unit="°C·d" />
          <Bar value={Math.min(1000, gdd.cumulative_gdd || 0)} max={1000} label="Season heat accumulation" />
        </Card>

        <Card title="Soil water balance (FAO-style bucket)" status={climate?.days_observed ? { status: 'REAL' } : { status: 'UNAVAILABLE' }}>
          <Metric label="Final storage" value={balance.final_storage_mm ?? '—'} unit="mm" />
          <Metric label="Cumulative deficit" value={balance.cumulative_deficit_mm ?? '—'} unit="mm" />
          <p className="text-[10px] text-slate-500">{anomalies.label ? `Recent anomaly: ${anomalies.label} (z ${anomalies.z_score ?? '—'})` : 'Anomaly statistics unavailable.'}</p>
        </Card>

        <Card title="Observed stress alerts" status={{ status: climate?.days_observed ? 'REAL' : 'UNAVAILABLE' }}>
          {alerts.length ? (
            <ul className="space-y-2">
              {alerts.slice(0, 4).map((alert, i) => (
                <li key={i} className="flex gap-2 text-[11px] text-slate-300">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-300 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{alert.title || alert.message || alert.evidence}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-slate-400">No rule-based alerts in the available series.</p>
          )}
          <SourceList provenance={climate?.provenance} />
        </Card>
      </div>
    </div>
  );
}
