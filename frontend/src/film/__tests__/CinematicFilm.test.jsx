import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import CinematicFilm from '../CinematicFilm';

vi.mock('../../api/client', () => ({
  default: {
    get: vi.fn().mockResolvedValue({
      data: {
        contract_version: 'cinematic-film-v1',
        auto_presentation: true,
        visitor_controls: false,
        scenes: [],
        parcel_identity: { country: 'LUX', latitude: 49.4958, longitude: 5.9806 },
        slices: {},
        bindings: [],
        sources_inventory: [],
      },
    }),
  },
}));

const FORBIDDEN_CONTROL = /next|previous|prev|replay|pause|play tour|reduce motion|lightweight|speed|stage [0-9]|scenario toggle|lifecycle phase/i;

describe('CinematicFilm public composition (WebGL-off jsdom fallback)', () => {
  it('renders the automatic fallback sequence and a typed beat caption', async () => {
    render(<CinematicFilm />);
    await waitFor(() => expect(screen.getByTestId('fallback-film')).toBeInTheDocument());
    expect(screen.getByTestId('film-caption-planet') || screen.getByTestId('fallback-caption-planet')).toBeInTheDocument();
    expect(screen.getByText(/TerraLux/i)).toBeInTheDocument();
  });

  it('exposes no playback, stage, speed or motion controls', async () => {
    render(<CinematicFilm />);
    await waitFor(() => expect(screen.getByTestId('fallback-film')).toBeInTheDocument());
    const buttons = screen.queryAllByRole('button');
    const forbidden = buttons.filter((b) => FORBIDDEN_CONTROL.test(b.textContent || ''));
    expect(forbidden).toHaveLength(0);
    expect(document.querySelector('nav[aria-label*="Journey" i]')).toBeNull();
    expect(document.querySelector('input[type="range"]')).toBeNull();
  });

  it('declares the control-free automatic contract through the data layer', async () => {
    render(<CinematicFilm />);
    await waitFor(() => expect(screen.getByTestId('fallback-film')).toBeInTheDocument());
    expect(screen.queryByText(/drought scenario/i)).toBeNull();
  });
});
