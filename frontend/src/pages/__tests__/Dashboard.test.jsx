import React from 'react';
import { render, screen, waitFor, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter, Routes, Route, useNavigate } from 'react-router-dom';
import Dashboard from '../Dashboard';
import { apiClient, cachedGet } from '../../api/client';

vi.mock('react-leaflet', async () => {
  const React = await import('react');
  const MapContainer = ({ children }) => (
    React.createElement('div', { 'data-testid': 'leaflet-map', 'data-component': 'MapContainer' }, children)
  );
  const TileLayer = () => React.createElement('div', { 'data-testid': 'leaflet-tile-layer' });
  const Marker = ({ children }) => (
    React.createElement('div', { 'data-testid': 'leaflet-marker' }, children)
  );
  const Popup = ({ children }) => (
    React.createElement('div', { 'data-testid': 'leaflet-popup' }, children)
  );
  const Circle = () => React.createElement('div', { 'data-testid': 'leaflet-circle' });
  return { MapContainer, TileLayer, Marker, Popup, Circle };
});

vi.mock('../../api/client', () => ({
  apiClient: { get: vi.fn() },
  cachedGet: vi.fn(),
}));

const zeroStats = {
  total_parcels: 0,
  total_area_ha: 0,
  active_farmers: 0,
  data_mode: 'demo',
  regions: [],
};

const multiStats = {
  total_parcels: 4,
  total_area_ha: 128.5,
  active_farmers: 3,
  average_soil_health: 72,
  data_mode: 'demo',
  regions: [
    {
      region: 'Diana',
      country: 'Madagascar',
      parcels_count: 2,
      avg_soil_richness: 68,
      top_recommended_crop: 'Vanilla',
      cyclone_risk: 'High',
      drought_risk: 'Low',
    },
    {
      region: 'Gutland',
      country: 'Luxembourg',
      parcels_count: 2,
      avg_soil_richness: 76,
      top_recommended_crop: 'Wheat',
      cyclone_risk: 'Low',
      drought_risk: 'Medium',
    },
  ],
};

const summary = {
  executive_summary: 'Reference synthesis covering soil, climate and parcel risk.',
  total_parcels: 4,
  total_area_ha: 128.5,
  active_farmers: 3,
  average_soil_health: 72,
  engine_source: 'reference_catalog',
  data_mode: 'demo',
  live_web_insights: ['No live web feed configured.'],
};

const zones = [
  {
    name: 'Ankarana restoration corridor',
    risk_type: 'erosion control',
    area_ha: 42,
    species_proposed: ['Moringa', 'Native hardwoods'],
  },
];

function installSuccessfulApi(overrides = {}) {
  cachedGet.mockImplementation(async (url) => {
    if (url === '/stats/overview') return overrides.stats ?? zeroStats;
    if (url === '/reforestation/zones') return overrides.zones ?? zones;
    if (url === '/parcels') return overrides.parcels ?? [];
    throw new Error(`Unexpected cachedGet URL: ${url}`);
  });
  apiClient.get.mockResolvedValue({ data: overrides.summary ?? summary });
}

describe('Dashboard regression: mount, cleanup, repeated navigation and Leaflet lifecycle', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('mounts once, resolves all dashboard feeds, and renders the zero-parcel state without exceptions', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    installSuccessfulApi();

    render(<Dashboard />);

    expect(screen.getByText(/Institutional & Territorial Dashboard/i)).toBeInTheDocument();
    await waitFor(() => expect(cachedGet).toHaveBeenCalledWith('/stats/overview'));
    await waitFor(() => expect(cachedGet).toHaveBeenCalledWith('/reforestation/zones'));
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/dashboard/dynamic-summary'));

    expect(await screen.findByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.getAllByTestId('leaflet-marker')).toHaveLength(2);
    expect(screen.getAllByTestId('leaflet-circle')).toHaveLength(2);
    expect(screen.getByText(/No live web feed configured/i)).toBeInTheDocument();
    expect(screen.queryByRole('row', { name: /Diana/i })).not.toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('renders multiple parcel/region records and keeps both Leaflet popups and globe fallback available', async () => {
    installSuccessfulApi({ stats: multiStats });

    render(<Dashboard />);

    expect(await screen.findByRole('row', { name: /Diana/i })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: /Gutland/i })).toBeInTheDocument();
    expect(screen.getAllByTestId('leaflet-popup')).toHaveLength(2);
    expect(screen.getByText(/WebGL unavailable; parcel list and data panels remain active below/i)).toBeInTheDocument();
    expect(screen.getByText('Ankarana restoration corridor')).toBeInTheDocument();
  });

  it('survives React StrictMode double-effect mounting without stale API state updates', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    installSuccessfulApi();

    render(
      <React.StrictMode>
        <Dashboard />
      </React.StrictMode>
    );

    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/dashboard/dynamic-summary'));
    expect(await screen.findByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.getByText(/Reference synthesis covering soil/i)).toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('cancels async fetch state updates when Dashboard unmounts before a response arrives', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    let resolveStats;
    cachedGet.mockImplementation((url) => {
      if (url === '/stats/overview') return new Promise((resolve) => { resolveStats = resolve; });
      if (url === '/reforestation/zones') return Promise.resolve(zones);
      if (url === '/parcels') return Promise.resolve([]);
      return Promise.reject(new Error(`Unexpected ${url}`));
    });
    apiClient.get.mockResolvedValue({ data: summary });

    const { unmount } = render(<Dashboard />);
    unmount();

    await act(async () => {
      resolveStats(zeroStats);
      await Promise.resolve();
    });

    expect(document.body.textContent).not.toContain('Institutional & Territorial Dashboard');
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('mounts and unmounts repeatedly while removing Leaflet and globe DOM nodes each time', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    installSuccessfulApi();

    for (let cycle = 0; cycle < 5; cycle += 1) {
      const { unmount } = render(<Dashboard key={cycle} />);
      expect(screen.getAllByTestId('leaflet-map')).toHaveLength(1);
      unmount();
      expect(screen.queryByTestId('leaflet-map')).not.toBeInTheDocument();
    }

    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('repeatedly navigates between Dashboard and another route without leaked Leaflet containers', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    installSuccessfulApi();

    function Harness() {
      const navigate = useNavigate();
      return (
        <>
          <button type="button" onClick={() => navigate('/dashboard')}>Open dashboard</button>
          <button type="button" onClick={() => navigate('/other')}>Open other route</button>
          <Routes>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/other" element={<div>Other route content</div>} />
          </Routes>
        </>
      );
    }

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <Harness />
      </MemoryRouter>
    );

    await screen.findByTestId('leaflet-map');
    for (let cycle = 0; cycle < 4; cycle += 1) {
      await userEvent.click(screen.getByRole('button', { name: /open other route/i }));
      await screen.findByText('Other route content');
      expect(screen.queryByTestId('leaflet-map')).not.toBeInTheDocument();

      await userEvent.click(screen.getByRole('button', { name: /open dashboard/i }));
      await screen.findByTestId('leaflet-map');
    }

    expect(screen.getAllByTestId('leaflet-map')).toHaveLength(1);
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });
});
