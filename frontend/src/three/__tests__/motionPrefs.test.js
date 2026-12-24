import { describe, it, expect, beforeEach, vi } from 'vitest';
import {
  getMotionPrefs,
  setMotionPrefs,
  subscribeMotionPrefs,
  motionActive,
} from '../motionPrefs';

describe('motionPrefs (Axis 4 animation controls)', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('defaults to animations enabled, reduced motion and lightweight off', () => {
    const prefs = getMotionPrefs();
    expect(prefs.animations).toBe(true);
    expect(prefs.reducedMotion).toBe(false);
    expect(prefs.lightweight).toBe(false);
    expect(motionActive(prefs)).toBe(true);
  });

  it('setMotionPrefs merges values and persists to localStorage', () => {
    const next = setMotionPrefs({ animations: false, lightweight: true });
    expect(next.animations).toBe(false);
    expect(next.lightweight).toBe(true);
    expect(next.reducedMotion).toBe(false);
    const stored = JSON.parse(localStorage.getItem('terralux_motion_prefs'));
    expect(stored.animations).toBe(false);
  });

  it('pauses motion when animations are off or reduced motion is on', () => {
    expect(motionActive(setMotionPrefs({ animations: false }))).toBe(false);
    expect(motionActive(setMotionPrefs({ reducedMotion: true }))).toBe(false);
  });

  it('notifies subscribers when preferences change', () => {
    const callback = vi.fn();
    const unsubscribe = subscribeMotionPrefs(callback);
    setMotionPrefs({ reducedMotion: true });
    expect(callback).toHaveBeenCalled();
    expect(callback.mock.calls[0][0].reducedMotion).toBe(true);
    unsubscribe();
  });

  it('returns safe defaults when localStorage content is corrupt', () => {
    localStorage.setItem('terralux_motion_prefs', '{broken-json');
    const prefs = getMotionPrefs();
    expect(prefs.animations).toBe(true);
  });
});
