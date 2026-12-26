import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import AuthDock from '../AuthDock';

const login = vi.fn().mockResolvedValue({});
const register = vi.fn().mockResolvedValue({});

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => ({ login, register, isAuthenticated: false, loading: false }),
}));

function renderDock() {
  return render(
    <MemoryRouter>
      <AuthDock />
    </MemoryRouter>,
  );
}

describe('AuthDock discreet authentication entry', () => {
  it('starts collapsed to a small sign-in entry', () => {
    renderDock();
    expect(screen.getByTestId('auth-open')).toBeInTheDocument();
    expect(screen.queryByTestId('auth-panel')).toBeNull();
  });

  it('opens a compact panel with email and password fields', async () => {
    renderDock();
    fireEvent.click(screen.getByTestId('auth-open'));
    expect(await screen.findByTestId('auth-panel')).toBeInTheDocument();
    expect(screen.getByLabelText(/email/i) || screen.getByPlaceholderText(/@/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/••••/i)).toBeInTheDocument();
  });

  it('preserves registration mode and calls register on submit', async () => {
    renderDock();
    fireEvent.click(screen.getByTestId('auth-open'));
    const panel = await screen.findByTestId('auth-panel');
    fireEvent.click(within(panel).getByRole('button', { name: /register/i }));
    fireEvent.change(screen.getByPlaceholderText(/@/i), { target: { value: 'researcher@example.lu' } });
    fireEvent.change(screen.getByPlaceholderText(/••••/i), { target: { value: 'longpassword123' } });
    fireEvent.submit(panel.querySelector('form'));
    await waitFor(() => expect(register).toHaveBeenCalledWith('researcher@example.lu', 'longpassword123'));
  });

  it('calls login for the default sign-in mode', async () => {
    renderDock();
    fireEvent.click(screen.getByTestId('auth-open'));
    const panel = await screen.findByTestId('auth-panel');
    fireEvent.change(screen.getByPlaceholderText(/@/i), { target: { value: 'a@b.lu' } });
    fireEvent.change(screen.getByPlaceholderText(/••••/i), { target: { value: 'secret123' } });
    fireEvent.submit(panel.querySelector('form'));
    await waitFor(() => expect(login).toHaveBeenCalledWith('a@b.lu', 'secret123'));
  });
});
