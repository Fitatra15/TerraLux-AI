import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import LoginPage from '../LoginPage';

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn().mockResolvedValue({}), register: vi.fn().mockResolvedValue({}), isAuthenticated: false, loading: false }),
}));

vi.mock('../../api/client', () => ({
  default: { get: vi.fn().mockResolvedValue({ data: { contract_version: 'cinematic-film-v1', scenes: [], slices: {} } }) },
}));

const FORBIDDEN_CONTROL = /next|previous|prev|replay|pause|play tour|reduce motion|lightweight|speed|stage [0-9]|scenario/i;

describe('LoginPage public cinematic homepage', () => {
  it('mounts the film stage with a discreet sign-in entry', async () => {
    render(<MemoryRouter><LoginPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('cinematic-film')).toBeInTheDocument());
    expect(screen.getByTestId('auth-open')).toBeInTheDocument();
  });

  it('keeps sign-in and registration reachable inside the compact panel', async () => {
    render(<MemoryRouter><LoginPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('auth-open')).toBeInTheDocument());
    fireEvent.click(screen.getByTestId('auth-open'));
    const panel = await screen.findByTestId('auth-panel');
    expect(within(panel).getAllByRole('button', { name: /sign in/i }).length).toBeGreaterThan(0);
    expect(within(panel).getByRole('button', { name: /register/i })).toBeInTheDocument();
  });

  it('does not render legacy navigation, playback or scenario controls', async () => {
    render(<MemoryRouter><LoginPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('cinematic-film')).toBeInTheDocument());
    const buttons = screen.queryAllByRole('button');
    expect(buttons.filter((b) => FORBIDDEN_CONTROL.test(b.textContent || ''))).toHaveLength(0);
    expect(document.querySelector('nav[aria-label*="Journey" i]')).toBeNull();
    expect(document.querySelector('input[type="range"]')).toBeNull();
  });
});
