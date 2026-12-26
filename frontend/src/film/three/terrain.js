/**
 * Shared landscape basemap for the parcel / farm / finale aerial beats.
 *
 * Primary: Esri World Imagery satellite tiles around the real parcel WGS84
 * coordinates (visual reference imagery; backend keeps the CDSE Sentinel-2
 * analysis-ready raster gate independent and honest).
 * Fallback: deterministic procedural pasture texture when the tile network
 * is unreachable. The status field tells the scene which provenance it shows.
 */

import { loadEsriMosaic, makeGroundCanvas } from './textures.js';

export function createTerrainAsset(THREE, lat = 49.4958, lon = 5.9806) {
  const state = {
    status: 'pending', // 'remote' | 'procedural'
    texture: null,
    tilesLoaded: 0,
    tilesTotal: 9,
  };
  if (typeof window !== 'undefined') window.__terraluxTerrain = state;

  (async () => {
    try {
      const mosaic = await loadEsriMosaic(THREE, lat, lon, { z: 15, span: 3 });
      if (mosaic) {
        state.texture = mosaic.texture;
        state.status = 'remote';
        state.tilesLoaded = mosaic.tilesLoaded;
        return;
      }
    } catch (error) {
      state.error = String(error?.message || error);
    }
    state.texture = makeGroundCanvas(THREE, {});
    state.status = 'procedural';
  })();

  /** Attach the latest available texture to a ground material once ready. */
  function bind(mesh) {
    if (!mesh) return;
    const apply = () => {
      if (!state.texture || !mesh.material) return;
      mesh.material.map = state.texture;
      mesh.material.color.set(0xffffff);
      mesh.material.needsUpdate = true;
    };
    if (state.texture) {
      apply();
      return;
    }
    state.appliedTo = state.appliedTo || new Set();
    if (state.appliedTo.has(mesh)) return;
    state.appliedTo.add(mesh);
    const watch = setInterval(() => {
      if (!state.texture) return;
      clearInterval(watch);
      state.appliedTo.forEach((target) => {
        if (!target.material) return;
        target.material.map = state.texture;
        target.material.color.set(0xffffff);
        target.material.needsUpdate = true;
      });
    }, 600);
  }

  return { ...state, bind };
}
