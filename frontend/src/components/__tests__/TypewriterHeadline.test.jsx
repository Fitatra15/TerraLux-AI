import { render, screen, act, cleanup } from '@testing-library/react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import TypewriterHeadline from '../TypewriterHeadline';
import { setMotionPrefs } from '../../three/motionPrefs';

const PHRASES = [
  { text: 'We explore the unknown.', highlights: [{ word: 'unknown' }] },
  { text: 'We observe our planet.', highlights: [{ word: 'planet' }] },
];

/**
 * React flushes the state update and reschedules the next type tick in the
 * effect after each timer, so the queue must be drained in small act chunks
 * rather than one large advanceTimersByTime call.
 */
function flush(steps, ms = 120) {
  for (let i = 0; i < steps; i += 1) {
    act(() => {
      vi.advanceTimersByTime(ms);
    });
  }
}

describe('TypewriterHeadline cinematic rotation', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    cleanup();
  });

  it('renders the eyebrow label and types the first phrase with a blinking cursor', () => {
    render(<TypewriterHeadline phrases={PHRASES} eyebrow="Earth observation stream" />);
    expect(screen.getByText(/earth observation stream/i)).toBeInTheDocument();

    flush(28); // ~3.4s simulated: first phrase typed and held

    const root = screen.getByTestId('typewriter-headline');
    expect(root).toHaveTextContent('We explore the unknown.');
    expect(document.querySelector('.tw-cursor')).toBeTruthy();
    expect(root).toHaveTextContent(/Sequence 1 \/ 2/);
  });

  it('erases the first sentence and advances to the next phrase', () => {
    render(<TypewriterHeadline phrases={PHRASES} />);
    const root = screen.getByTestId('typewriter-headline');

    // Drain due ticks until the state machine rotates to the second phrase.
    let guard = 0;
    while (!/Sequence 2 \/ 2/.test(root.textContent) && guard < 600) {
      act(() => {
        vi.runOnlyPendingTimers();
      });
      guard += 1;
    }

    expect(guard).toBeLessThan(600);

    // Drain the typing ticks until the second sentence begins rendering.
    let typeGuard = 0;
    while (!root.textContent.includes('We observe') && typeGuard < 600) {
      act(() => {
        vi.runOnlyPendingTimers();
      });
      typeGuard += 1;
    }
    expect(typeGuard).toBeLessThan(600);
    expect(root.textContent).toContain('We observe');
  });

  it('shows the full static caption without a cursor when reduced motion is enabled', () => {
    setMotionPrefs({ reducedMotion: true });
    render(<TypewriterHeadline phrases={PHRASES} />);

    const root = screen.getByTestId('typewriter-headline');
    expect(root).toHaveTextContent('We explore the unknown.');
    expect(document.querySelector('.tw-cursor')).toBeNull();
    expect(root).toHaveTextContent('Static caption');
  });
});
