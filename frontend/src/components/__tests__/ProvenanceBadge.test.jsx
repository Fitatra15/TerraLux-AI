import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import ProvenanceBadge from '../ProvenanceBadge.jsx';

describe('ProvenanceBadge', () => {
  it('renders a REAL label and reveals source and method details on click', async () => {
    render(
      <ProvenanceBadge
        provenance={{
          status: 'REAL',
          source: 'Sentinel-2 STAC public catalog',
          method: 'STAC item search + SCL mask',
        }}
      />
    );

    const button = screen.getByRole('button', { name: /data provenance: real/i });
    expect(button).toHaveTextContent('REAL');

    await userEvent.click(button);
    expect(screen.getByText('Sentinel-2 STAC public catalog')).toBeInTheDocument();
    expect(screen.getByText('STAC item search + SCL mask')).toBeInTheDocument();
  });

  it('defaults to UNAVAILABLE when no provenance status is supplied', () => {
    render(<ProvenanceBadge />);
    expect(
      screen.getByRole('button', { name: /data provenance: unavailable/i })
    ).toHaveTextContent('UNAVAILABLE');
  });
});
