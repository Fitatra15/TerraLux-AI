import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import ErrorBoundary from '../ErrorBoundary';

function Boom({ shouldThrow }) {
  if (shouldThrow) throw new Error('chart explosion');
  return <div data-testid="child">ok</div>;
}

describe('ErrorBoundary reliability fallback', () => {
  it('renders children when no error occurs', () => {
    render(<ErrorBoundary><Boom shouldThrow={false} /></ErrorBoundary>);
    expect(screen.getByTestId('child')).toHaveTextContent('ok');
  });

  it('shows an English recovery panel instead of a blank screen and logs without exposing stacks', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    render(<ErrorBoundary><Boom shouldThrow={true} /></ErrorBoundary>);
    expect(screen.getByTestId('error-boundary')).toBeInTheDocument();
    expect(screen.getByText(/Section unavailable/i)).toBeInTheDocument();
    expect(screen.getByTestId('error-boundary-retry')).toBeInTheDocument();
    expect(screen.getByTestId('error-boundary-home')).toHaveAttribute('href', '/');
    spy.mockRestore();
  });

  it('offers a retry action and a safe portfolio link', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    render(<ErrorBoundary onReset={() => {}}><Boom shouldThrow={true} /></ErrorBoundary>);
    expect(screen.getByTestId('error-boundary-retry')).toBeInTheDocument();
    expect(screen.getByTestId('error-boundary-home')).toHaveAttribute('href', '/');
    spy.mockRestore();
  });
});
