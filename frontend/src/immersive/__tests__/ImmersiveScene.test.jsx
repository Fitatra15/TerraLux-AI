import { render, screen, fireEvent, within } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import ImmersiveScene, { IMMERSIVE_STAGES } from '../ImmersiveScene';

vi.mock('../../api/client', () => ({
  default: { get: vi.fn().mockResolvedValue({ data: { data_status: 'REAL', provenance: [] } }) },
}));

/**
 * jsdom does not evaluate Tailwind `lg:` breakpoints, so the mobile toolbar and
 * desktop rail both exist in the DOM; assertions use plural queries and the
 * visible-stage contract rather than a single-button lookup.
 */
describe('ImmersiveScene public composition (WebGL-off jsdom fallback)', () => {
  it('renders seven stage chips per toolbar, motion controls and the offline 3D fallback', () => {
    const { container } = render(<ImmersiveScene />);
    const chipButtons = container.querySelectorAll('ol[aria-label="Journey stages"] button');
    expect(chipButtons.length).toBeGreaterThanOrEqual(IMMERSIVE_STAGES.length);
    IMMERSIVE_STAGES.forEach((s) => {
      expect(screen.getAllByRole('button', { name: new RegExp(s.title, 'i') }).length).toBeGreaterThan(0);
    });
    expect(screen.getAllByRole('button', { name: /pause motion|play motion/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('button', { name: /reduce motion/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('button', { name: /lightweight mode/i }).length).toBeGreaterThan(0);
    expect(screen.getByText(/WebGL 3D journey unavailable/i)).toBeInTheDocument();
  });

  it('navigates stages with Next/Prev/Replay and exposes scenario controls on the right stages', () => {
    render(<ImmersiveScene />);
    const next = () => screen.getAllByRole('button', { name: /^Next/i })[0];
    const prev = () => screen.getAllByRole('button', { name: /^Prev/i })[0];
    expect(prev()).toBeDisabled();

    fireEvent.click(next());
    expect(screen.getByTestId('immersive-headline-satellite')).toBeInTheDocument();

    // Stage 3 climate carries the drought toggle.
    fireEvent.click(next());
    expect(screen.getAllByRole('button', { name: /drought scenario/i }).length).toBeGreaterThan(0);

    // Stage 6 growth carries the lifecycle slider.
    for (let i = 0; i < 3; i += 1) fireEvent.click(next());
    expect(screen.getByLabelText(/crop growth lifecycle phase/i)).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: /replay/i })[0]);
    expect(screen.getByTestId('immersive-headline-earth')).toBeInTheDocument();
    expect(prev()).toBeDisabled();
  });

  it('keeps a small provenance legend and per-stage status chip', () => {
    render(<ImmersiveScene />);
    expect(screen.getByText(/REAL = observed upstream data/i)).toBeInTheDocument();
    expect(screen.getByText(/SIMULATED = scenario projection/i)).toBeInTheDocument();
    expect(within(document.body).queryAllByText(/REAL|ESTIMATED|SIMULATED|UNAVAILABLE/).length).toBeGreaterThan(0);
  });
});
