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

  it.each([
    ['ESTIMATED', 'rule engines, models, or reference catalogs'],
    ['SIMULATED', 'hypothetical scenario model'],
    ['UNAVAILABLE', 'currently unavailable'],
  ])('renders the honest %s label and English methodological description', async (status, descriptionFragment) => {
    render(<ProvenanceBadge provenance={{ status }} />);
    const button = screen.getByRole('button', { name: new RegExp(`data provenance: ${status.toLowerCase()}`, 'i') });
    expect(button).toHaveTextContent(status);
    await userEvent.click(button);
    expect(screen.getByText(new RegExp(descriptionFragment, 'i'))).toBeInTheDocument();
  });

  it('renders explicit limitations in the expanded provenance panel', async () => {
    render(
      <ProvenanceBadge
        provenance={{
          status: 'ESTIMATED',
          source: 'Rule-based proxy',
          limitations: ['Not a field measurement.', 'No carbon-credit certification.'],
        }}
      />
    );
    await userEvent.click(screen.getByRole('button', { name: /data provenance: estimated/i }));
    expect(screen.getByText('Not a field measurement.')).toBeInTheDocument();
    expect(screen.getByText('No carbon-credit certification.')).toBeInTheDocument();
  });

  it('falls back to UNAVAILABLE for an unrecognized status string', () => {
    render(<ProvenanceBadge provenance={{ status: 'MAYBE' }} />);
    expect(
      screen.getByRole('button', { name: /data provenance: unavailable/i })
    ).toHaveTextContent('UNAVAILABLE');
  });
});
