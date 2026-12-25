import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi } from 'vitest';
import LoginPage from '../LoginPage';

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), register: vi.fn() }),
}));

describe('LoginPage public composition', () => {
  it('keeps Sign In and Register actions and scientific source labels', () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    expect(screen.getAllByRole('button', { name: /sign in/i }).length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: /^register$/i })).toBeInTheDocument();
    expect(screen.getByText(/crop · climate · soil · markets/i)).toBeInTheDocument();
    expect(screen.getByText(/NASA POWER/i)).toBeInTheDocument();
  });

  it('never exposes internal hosting labels on the public page', () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    expect(screen.queryByText(/EU hosting/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sovereign data design/i)).not.toBeInTheDocument();
  });

  it('switches to the register mode without submitting credentials', () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole('button', { name: /^register$/i }));
    expect(screen.getByRole('button', { name: /create account/i })).toBeInTheDocument();
  });
});
