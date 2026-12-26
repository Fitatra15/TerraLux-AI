import { describe, it, expect } from 'vitest';
import * as director from '../director';
import {
  DEFAULT_SCENES,
  FILM_CONTRACT,
  buildTimeline,
  totalSeconds,
  loopSeconds,
  locateBeat,
} from '../director';

describe('automatic film director timeline', () => {
  it('declares a control-free automatic presentation contract', () => {
    expect(FILM_CONTRACT.auto_presentation).toBe(true);
    expect(FILM_CONTRACT.visitor_controls).toBe(false);
    expect(FILM_CONTRACT.allowed_controls).toEqual([]);
  });

  it('builds ten beats with sequential positive durations and indices', () => {
    const timeline = buildTimeline();
    expect(timeline).toHaveLength(DEFAULT_SCENES.length);
    timeline.forEach((beat, i) => {
      expect(beat.index).toBe(i + 1);
      expect(beat.duration_s).toBeGreaterThan(0);
      expect(beat.start_s).toBe(i === 0 ? 0 : timeline[i - 1].end_s);
      expect(beat.end_s).toBeGreaterThan(beat.start_s);
    });
  });

  it('locates the correct beat and progress and loops after the finale', () => {
    const timeline = buildTimeline();
    const total = totalSeconds(timeline);
    expect(total).toBeGreaterThan(100);
    const first = locateBeat(timeline, 0);
    expect(first.index).toBe(0);
    expect(first.progress).toBe(0);
    const mid = locateBeat(timeline, timeline[3].start_s + timeline[3].duration_s / 2);
    expect(mid.index).toBe(3);
    expect(mid.progress).toBeCloseTo(0.5, 3);
    const wrapped = locateBeat(timeline, total + 3);
    expect(wrapped.index).toBe(0);
    expect(loopSeconds(total + 3, total)).toBeCloseTo(3, 5);
  });

  it('never exposes a manual playback control symbol through the director API', () => {
    const exported = Object.keys(director);
    expect(exported.some((k) => /control|play|pause|speed|orbit/i.test(k))).toBe(false);
  });
});
