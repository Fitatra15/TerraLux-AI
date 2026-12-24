/**
 * Dynamic three.js loader. The library is code-split so the default bundle stays
 * light; scenes mount only after the module resolves. Returns null in non-WebGL
 * environments (jsdom / old browsers) so components render a labelled fallback.
 */
let cachedPromise = null;

export function webGLAvailable() {
  try {
    if (typeof window === 'undefined' || !window.WebGLRenderingContext) return false;
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

export function loadThree() {
  if (!cachedPromise) {
    cachedPromise = import('three')
      .then((mod) => mod)
      .catch((err) => {
        cachedPromise = null;
        throw err;
      });
  }
  return cachedPromise;
}

export function disposeScene(renderer, scene) {
  if (!renderer) return;
  try {
    if (scene) {
      scene.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          mats.forEach((m) => {
            if (m.map) m.map.dispose();
            m.dispose();
          });
        }
      });
    }
    renderer.dispose();
  } catch {
    // Disposal best-effort on unmount.
  }
}
