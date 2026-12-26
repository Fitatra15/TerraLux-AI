import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import JourneyPage from '../../journey/JourneyPage';

// Mock the API layer; each journey slice degrades independently.
vi.mock('../../api/client', () => ({
  default: {
    get: vi.fn((url) => {
      const slices = {
        context: {
          parcel: { name: 'Esch-sur-Alzette', latitude: 49.4958, longitude: 5.9806, area_ha: 3.5 },
          provenance: [],
        },
        climate: {
          current: { temperature_c: 12.4, relative_humidity_pct: 78 },
          forecast_days: [],
          reference_12m: { data_mode: 'degraded' },
          days_observed: 0,
          provenance: [],
        },
        soil: {
          data_status: 'REAL',
          profile_rows: [{ ph: 6.2, clay_pct: 24, soc_pct: 2.1, wrb_class: 'Luvisol haplique' }],
          provenance: [],
        },
        recommendation: {
          engine_version: 'rules-v2',
          top: [{
            plant_id: 'p1', name: 'Winter rapeseed', scientific_name: 'Brassica napus',
            score: 100, reasons: { positive: ['Cool climate match'], negative: [], rotation: 'Break crop' },
            yield_t_ha: 3.9, price_eur_t: 320, market_risk: 'Medium',
          }],
          soil_snapshot: { profile_rows: [] },
          climate_snapshot: { current: {} },
          provenance: [],
        },
        farm: {
          data_status: 'SIMULATED',
          baseline: { timeline: [], assumptions: [{ key: 'rainfall', label: 'Rainfall', value: 800, data_status: 'ESTIMATED', note: 'n' }], provenance: {}, disclaimer: 'd' },
          drought: { timeline: [] },
          comparison: { rows: [
            { name: 'Baseline', scenario_type: 'baseline', metrics: { yield_t_ha: 2.8, stress_index: 0.1, margin_eur: 2300 } },
            { name: 'Drought', scenario_type: 'drought', metrics: { yield_t_ha: 2.4, stress_index: 0.2, margin_eur: 2050 } },
          ] },
        },
        growth: {
          baseline: { timeline: [], assumptions: [{ key: 'rainfall', note: 'n', data_status: 'ESTIMATED' }], provenance: {}, disclaimer: 'd' },
          irrigated: {},
          comparison: { rows: [
            { scenario_name: 'Rainfed baseline', simulated_yield_t_ha: 2.8, water_total_mm: 600, irrigation_total_mm: 0, irrigation_cost_eur_ha: 0, simulated_profit_eur_ha: 240, risk_level: 'Low', stress_months: 0 },
            { scenario_name: 'Irrigated support', simulated_yield_t_ha: 3.0, water_total_mm: 700, irrigation_total_mm: 120, irrigation_cost_eur_ha: 480, simulated_profit_eur_ha: 300, risk_level: 'Low', stress_months: 0 },
          ] },
        },
        market: {
          data_status: 'ESTIMATED',
          economics: { area_ha: 3.5, crops_economics: [{
            crop_name: 'Winter rapeseed', yield_t_ha: 3.9, expected_yield_t: 13.65,
            price_eur_t: 320, price_low_eur_t: 288, price_high_eur_t: 352,
            gross_revenue_eur: 4368, input_cost_total_eur: 2100, net_margin_eur: 2268,
            market_risk: 'Medium', market_quote: null, price_reference_date: '2026-01-01',
          }] },
          risk: { risk_level: 'Medium', market_justification: 'j', safer_alternative: 'Wheat', data_status: 'ESTIMATED' },
          fx: { data_status: 'ESTIMATED', rate: 4939.7, provider: 'static_internal_reference_table' },
          provenance: [],
        },
      };
      const key = String(url).replace('/journey/', '');
      return Promise.resolve({ data: slices[key] || { data_status: 'UNAVAILABLE', provenance: [] } });
    }),
  },
}));

// Heavy three.js scene is mocked; the tour shell and data stages are under test.
vi.mock('../../three/UniverseScene', () => ({
  default: () => <div data-testid="mock-universe-scene" />,
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <JourneyPage />
    </MemoryRouter>,
  );
}

describe('Public science journey shell', () => {
  it('renders the seven-stage rail, controls and a persistent sign-in link', () => {
    renderPage();
    expect(screen.getByRole('link', { name: /sign in/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /pause tour/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /replay/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /next/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /prev/i })).toBeDisabled();
  });

  it('navigates through stages and renders satellite soil evidence', async () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: /next/i }));
    await waitFor(() => expect(screen.getByTestId('stage-satellite')).toBeInTheDocument());
    await waitFor(() => expect(screen.getByText(/Real soil evidence/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /next/i }));
    await waitFor(() => expect(screen.getByTestId('stage-climate')).toBeInTheDocument());
  });

  it('replay returns to the Earth stage', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: /next/i }));
    fireEvent.click(screen.getByRole('button', { name: /replay/i }));
    expect(screen.getByTestId('mock-universe-scene')).toBeInTheDocument();
  });

  it('reaches the market stage with economics cards', async () => {
    renderPage();
    for (let i = 0; i < 7; i += 1) {
      fireEvent.click(screen.getByRole('button', { name: /next/i }));
    }
    await waitFor(() => expect(screen.getByTestId('stage-market')).toBeInTheDocument());
    await waitFor(() => expect(screen.getByText(/Crop economics summary/i)).toBeInTheDocument());
  });
});
