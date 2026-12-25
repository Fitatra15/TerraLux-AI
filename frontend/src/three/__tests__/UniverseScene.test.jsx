import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import UniverseScene from '../UniverseScene';

describe('UniverseScene layout contract', () => {
  it('owns a non-zero box and never merges conflicting position utilities', () => {
    render(<UniverseScene />);
    const root = screen.getByTestId('universe-scene');
    const classes = root.className;
    expect(classes).toContain('relative');
    expect(classes).toContain('h-full');
    expect(classes).toContain('min-h-[420px]');
    // Caller supplies the absolute layer; the component itself must not carry
    // `absolute` (Tailwind orders .relative after .absolute and would collapse it).
    expect(classes).not.toContain('absolute');
  });

  it('renders the labelled WebGL-offline fallback when no GL context exists', () => {
    render(<UniverseScene showControls />);
    expect(screen.getByText(/WebGL 3D preview unavailable in this browser/i)).toBeInTheDocument();
    expect(screen.getByText(/illustrative 3D environment only/i)).toBeInTheDocument();
  });
});
