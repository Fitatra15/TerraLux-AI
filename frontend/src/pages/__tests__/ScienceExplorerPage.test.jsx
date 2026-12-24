import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from '../../api/client';
import ScienceExplorerPage from '../ScienceExplorerPage';

vi.mock('../../api/client', () => ({
  apiClient: { get: vi.fn(), post: vi.fn() },
}));

describe('ScienceExplorerPage (Axis 3 frontend)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClient.get.mockImplementation((url) => {
      if (url === '/science/status') {
        return Promise.resolve({
          data: {
            record_counts: { total: 42 },
            domains: [{ id: 'agriculture', label: 'Agriculture' }],
          },
        });
      }
      if (url === '/science/sources') {
        return Promise.resolve({
          data: {
            sources: [
              {
                source_id: 'openalex',
                name: 'OpenAlex',
                provider: 'OpenAlex',
                kind: 'literature',
                access: 'https',
                license: 'CC BY 4.0',
                description: 'Open scholarly index (metadata and permitted abstracts).',
                domains: ['agriculture'],
                health: { last_status: 'CONFIGURED' },
                honesty_note: 'Metadata layer only.',
              },
            ],
          },
        });
      }
      if (url === '/science/graph/summary') {
        return Promise.resolve({ data: { total_nodes: 10, total_edges: 22 } });
      }
      if (url === '/science/search') {
        return Promise.resolve({
          data: {
            results: [
              {
                id: 'r1',
                title: 'Maize under drought: a review',
                provider: 'openalex',
                year: 2021,
                venue: 'Agronomy Journal',
                data_status: 'ESTIMATED',
                abstract: 'Permitted abstract describing drought response.',
                license: { spdx: 'cc-by-4.0', access_status: 'open' },
                fulltext_policy: 'metadata_only',
                doi: '10.5555/maize.2021',
                url: 'https://example.org/10.5555/maize.2021',
              },
            ],
          },
        });
      }
      return Promise.reject(new Error(`unexpected GET ${url}`));
    });
    apiClient.post.mockResolvedValue({
      data: {
        totals: { records: 42 },
        record_status_totals: { ESTIMATED: 42 },
        disclaimer: 'Metadata layer; no full text reproduced.',
      },
    });
  });

  it('renders the Axis 3 header, catalogue card and graph overview counts', async () => {
    render(<ScienceExplorerPage />);
    expect(screen.getByText('Scientific Intelligence Explorer')).toBeInTheDocument();
    await screen.findByRole('heading', { name: 'OpenAlex' });
    await waitFor(() => {
      expect(screen.getByText('10')).toBeInTheDocument();
    });
  });

  it('runs a local metadata search and shows licence, DOI and access badges', async () => {
    render(<ScienceExplorerPage />);
    await screen.findByRole('heading', { name: 'OpenAlex' });

    await userEvent.type(screen.getByPlaceholderText(/search indexed scientific records/i), 'maize drought');
    await userEvent.click(screen.getByRole('button', { name: /search/i }));

    await screen.findByText('Maize under drought: a review');
    expect(screen.getByText(/cc-by-4\.0/i)).toBeInTheDocument();
    expect(screen.getByText(/10\.5555/i)).toBeInTheDocument();
    expect(screen.getByText('metadata_only')).toBeInTheDocument();
    const link = screen.getByRole('link', { name: /open source record/i });
    expect(link).toHaveAttribute('href', 'https://example.org/10.5555/maize.2021');
  });

  it('posts an offline local-catalogue ingestion request', async () => {
    render(<ScienceExplorerPage />);
    await screen.findByRole('heading', { name: 'OpenAlex' });
    await userEvent.click(screen.getByRole('button', { name: /refresh local catalogue/i }));
    await waitFor(() => {
      expect(apiClient.post).toHaveBeenCalledWith('/science/ingest', { live: false });
    });
    await screen.findByText(/metadata layer; no full text reproduced/i);
  });
});
