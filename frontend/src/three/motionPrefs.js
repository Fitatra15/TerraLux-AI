/**
 * Shared animation / 3D preferences (localStorage, English UI, no account data).
 * Defaults: animations enabled; users can pause all motion or enable lightweight mode.
 */
const STORAGE_KEY = 'terralux_motion_prefs';
const DEFAULTS = { animations: true, reducedMotion: false, lightweight: false };

export function getMotionPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULTS };
    return { ...DEFAULTS, ...JSON.parse(raw) };
  } catch {
    return { ...DEFAULTS };
  }
}

export function setMotionPrefs(patch = {}) {
  const next = { ...getMotionPrefs(), ...patch };
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Storage unavailable (private mode): in-memory defaults still apply.
  }
  window.dispatchEvent(new CustomEvent('terralux:motion-prefs', { detail: next }));
  return next;
}

export function subscribeMotionPrefs(callback) {
  const handler = () => callback(getMotionPrefs());
  window.addEventListener('terralux:motion-prefs', handler);
  window.addEventListener('storage', handler);
  return () => {
    window.removeEventListener('terralux:motion-prefs', handler);
    window.removeEventListener('storage', handler);
  };
}

export function motionActive(prefs = getMotionPrefs()) {
  return Boolean(prefs.animations && !prefs.reducedMotion);
}
