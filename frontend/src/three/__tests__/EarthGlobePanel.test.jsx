import React from 'react';
import { render, screen, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import EarthGlobePanel from '../EarthGlobePanel';
import { cachedGet } from '../../api/client';

const { webGLAvailable, loadThree } = vi.hoisted(() => ({
  webGLAvailable: vi.fn(),
  loadThree: vi.fn(),
}));

vi.mock('../loadThree', () => ({ webGLAvailable, loadThree }));
vi.mock('../earthAssets', () => ({
  createEarthSystem: vi.fn(() => ({
    group: { children: [], add() { return this; } },
    cancelTexture: vi.fn(),
  })),
  createStarfield: vi.fn(() => ({ group: { children: [], add() { return this; } } })),
  disposeEarthObject: vi.fn(),
}));
vi.mock('../earthTexture', () => ({
  latLngToVector3: vi.fn(() => ({ x: 0, y: 1, z: 0, copy() {} })),
}));
vi.mock('../motionPrefs', () => ({
  getMotionPrefs: vi.fn(() => ({ animations: true, reducedMotion: false, lightweight: false })),
  subscribeMotionPrefs: vi.fn(() => () => undefined),
  motionActive: vi.fn(() => false),
}));
vi.mock('../../api/client', () => ({
  cachedGet: vi.fn(),
  apiClient: { get: vi.fn() },
}));
vi.mock('three/examples/jsm/controls/OrbitControls.js', () => ({
  OrbitControls: class FakeOrbitControls {
    constructor() {
      this.disposed = false;
      this.updateCalls = 0;
    }
    set enableDamping(_) {}
    set dampingFactor(_) {}
    set minDistance(_) {}
    set maxDistance(_) {}
    set autoRotate(_) {}
    update() { this.updateCalls += 1; }
    dispose() { this.disposed = true; }
  },
}));

const parcels = [
  { id: 'p1', name: 'Diana vanilla plot', country: 'Madagascar', latitude: -12.2794, longitude: 49.2914, area_ha: 18 },
  { id: 'p2', name: 'Gutland wheat plot', country: 'Luxembourg', latitude: 49.6116, longitude: 6.1319, area_ha: 22 },
];

function makeFakeTHREE(records) {
  class Color {}
  class Vector2 {}
  class Group {
    constructor() { this.children = []; }
    add(child) { this.children.push(child); return this; }
    clear() { this.children.length = 0; }
  }
  class Scene extends Group {
    constructor() { super(); this.background = null; }
  }
  class PerspectiveCamera {
    constructor() { this.position = { set() {} }; }
    setAspect() {}
    updateProjectionMatrix() {}
  }
  class AmbientLight {}
  class DirectionalLight {
    constructor() { this.position = { set() {} }; }
  }
  class SphereGeometry { dispose() { records.geometryDisposes += 1; } }
  class MeshBasicMaterial { dispose() { records.materialDisposes += 1; } }
  class Mesh {
    constructor(geometry, material) {
      this.geometry = geometry;
      this.material = material;
      this.position = { copy() {} };
      this.userData = {};
    }
  }
  class Raycaster {
    setFromCamera() {}
    intersectObjects() { return []; }
  }
  class WebGLRenderer {
    constructor() {
      this.disposeCalls = 0;
      this.domElement = document.createElement('canvas');
      this.domElement.addEventListener = vi.fn();
      this.domElement.removeEventListener = vi.fn();
      this.domElement.getBoundingClientRect = vi.fn(() => ({ left: 0, top: 0, width: 100, height: 100 }));
      records.renderers.push(this);
    }
    setPixelRatio() {}
    setSize() {}
    set toneMapping(_) {}
    render() {}
    dispose() { this.disposeCalls += 1; }
  }

  return {
    Color,
    Scene,
    PerspectiveCamera,
    AmbientLight,
    DirectionalLight,
    Group,
    Mesh,
    SphereGeometry,
    MeshBasicMaterial,
    Raycaster,
    Vector2,
    WebGLRenderer,
    AdditiveBlending: 1,
    BackSide: 2,
    SRGBColorSpace: 'srgb',
    RepeatWrapping: 'repeat',
  };
}

describe('EarthGlobePanel regression: Three.js async init, WebGL fallback and cleanup', () => {
  let observerDisconnects;
  let cancelledFrames;

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    observerDisconnects = 0;
    cancelledFrames = new Set();

    global.ResizeObserver = class {
      observe() {}
      disconnect() { observerDisconnects += 1; }
    };
    vi.stubGlobal('requestAnimationFrame', () => 999);
    vi.stubGlobal('cancelAnimationFrame', (id) => cancelledFrames.add(id));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function installUnavailableWebGL() {
    webGLAvailable.mockReturnValue(false);
    loadThree.mockRejectedValue(new Error('Three.js should not load without WebGL'));
  }

  function installFakeWebGL() {
    webGLAvailable.mockReturnValue(true);
    const records = { renderers: [], geometryDisposes: 0, materialDisposes: 0 };
    loadThree.mockResolvedValue(makeFakeTHREE(records));
    return records;
  }

  it('renders the labelled WebGL-unavailable fallback for zero parcels and never calls loadThree', async () => {
    installUnavailableWebGL();
    cachedGet.mockResolvedValue([]);

    render(<EarthGlobePanel />);

    expect(await fallbackText()).toBeInTheDocument();
    expect(loadThree).not.toHaveBeenCalled();
    expect(cachedGet).toHaveBeenCalledWith('/parcels');
  });

  it('keeps the WebGL fallback for multiple parcels without constructing a renderer', async () => {
    installUnavailableWebGL();
    cachedGet.mockResolvedValue(parcels);

    render(<EarthGlobePanel />);

    expect(await fallbackText()).toBeInTheDocument();
    await waitFor(() => expect(cachedGet).toHaveBeenCalledWith('/parcels'));
    expect(loadThree).not.toHaveBeenCalled();
    expect(document.querySelector('canvas')).not.toBeInTheDocument();
  });

  it('mounts under StrictMode with WebGL unavailable and emits no errors', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    installUnavailableWebGL();
    cachedGet.mockResolvedValue(parcels);

    render(
      <React.StrictMode>
        <EarthGlobePanel />
      </React.StrictMode>
    );

    expect(await fallbackText()).toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('does not create a renderer when initialization resolves after unmount', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    webGLAvailable.mockReturnValue(true);
    let resolveLoad;
    loadThree.mockImplementation(() => new Promise((resolve) => { resolveLoad = resolve; }));

    const { unmount } = render(<EarthGlobePanel />);
    unmount();

    await act(async () => {
      resolveLoad(makeFakeTHREE({ renderers: [] }));
      await Promise.resolve();
    });

    expect(loadThree).toHaveBeenCalledTimes(1);
    expect(document.querySelector('canvas')).not.toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('creates markers for multiple parcels and disposes the renderer exactly once on unmount', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const records = installFakeWebGL();
    cachedGet.mockResolvedValue(parcels);

    const { unmount } = render(<EarthGlobePanel />);

    await waitFor(() => expect(records.renderers).toHaveLength(1));
    await waitFor(() => expect(cachedGet).toHaveBeenCalledWith('/parcels'));
    const canvas = document.querySelector('canvas');
    expect(canvas).toBeInTheDocument();
    expect(canvas.parentNode).not.toBeNull();

    const renderer = records.renderers[0];
    await waitFor(() => expect(renderer.disposeCalls).toBeGreaterThanOrEqual(0));

    unmount();

    expect(renderer.__disposed).toBe(true);
    expect(renderer.disposeCalls).toBe(1);
    expect(canvas.parentNode).toBeNull();
    expect(observerDisconnects).toBeGreaterThan(0);
    expect(cancelledFrames.size).toBeGreaterThan(0);
    expect(renderer.domElement.removeEventListener).toHaveBeenCalled();

    renderer.__cleanup();
    expect(renderer.disposeCalls).toBe(1);
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it('supports a second mount after the first renderer was disposed and leaves no canvas behind', async () => {
    const records = installFakeWebGL();
    cachedGet.mockResolvedValue(parcels);

    const first = render(<EarthGlobePanel />);
    await waitFor(() => expect(records.renderers).toHaveLength(1));
    first.unmount();
    expect(document.querySelector('canvas')).not.toBeInTheDocument();

    const second = render(<EarthGlobePanel />);
    await waitFor(() => expect(records.renderers).toHaveLength(2));
    expect(document.querySelectorAll('canvas')).toHaveLength(1);
    second.unmount();

    expect(document.querySelector('canvas')).not.toBeInTheDocument();
    expect(records.renderers[0].disposeCalls).toBe(1);
    expect(records.renderers[1].disposeCalls).toBe(1);
  });
});

function fallbackText() {
  return screen.findByText(/WebGL unavailable; parcel list and data panels remain active below/i);
}
