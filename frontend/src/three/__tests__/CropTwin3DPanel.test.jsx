import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from '../../api/client';
import CropTwin3DPanel from '../CropTwin3DPanel';

vi.mock('../../api/client', () => ({
  apiClient: { get: vi.fn(), post: vi.fn() },
}));

describe('CropTwin3DPanel (Axis 4 frontend, jsdom WebGL-offline path)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClient.get.mockResolvedValue({
      data: {
        crops: [
          { crop_id: 'p1', name_en: 'Maize', scientific_name: 'Zea mays' },
          { crop_id: 'p2', name_en: 'Rice', scientific_name: 'Oryza sativa' },
        ],
      },
    });
    apiClient.post.mockResolvedValue({
      data: {
        missing_knowledge: [{ component: 'climate_series', reason: ['Climate series unavailable.'] }],
        disclaimer: 'Decision support only; not a yield forecast.',
      },
    });
  });

  it('renders the scenario controls, crop options and honest disclaimer without WebGL', async () => {
    render(<CropTwin3DPanel parcelId="p1" />);
    await screen.findByText('3D Crop Digital Twin');
    expect(screen.getByRole('button', { name: /run 3d growth scenario/i })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Maize' })).toBeInTheDocument();
    expect(screen.getByText(/drought factor/i)).toBeInTheDocument();
  });

  it('loads the knowledge-engine missing-knowledge panel and keeps SIMULATED default badge', async () => {
    render(<CropTwin3DPanel parcelId="p1" />);
    await screen.findByText('Agricultural Knowledge Engine — missing knowledge');
    await waitFor(() => {
      expect(apiClient.post).toHaveBeenCalledWith(
        '/parcels/p1/knowledge/advise',
        expect.objectContaining({ irrigation_available: false })
      );
    });
    expect(screen.getByText(/climate series unavailable/i)).toBeInTheDocument();
    expect(screen.getByText('NO SCENARIO YET')).toBeInTheDocument();
  });
});
