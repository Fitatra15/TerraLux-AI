/**
 * Automatic presentation director (pure timing logic).
 *
 * The film loops continuously; the visitor never advances, pauses or selects
 * a beat. Durations come from the backend `/api/journey/film` payload when
 * available; the defaults below keep the sequence working if that slice fails.
 * No playback-control metadata exists in this module by design.
 */

/** Public presentation contract: automatic, no visitor playback controls. */
export const FILM_CONTRACT = {
  auto_presentation: true,
  visitor_controls: false,
  allowed_controls: [],
};

export const DEFAULT_SCENES = [
  { key: 'planet', title: 'Earth in space', slice: 'context', duration_s: 14 },
  { key: 'approach', title: 'Europe to Luxembourg', slice: 'context', duration_s: 12 },
  { key: 'parcel', title: 'A real Luxembourg agricultural parcel', slice: 'context', duration_s: 14 },
  { key: 'weather', title: 'Weather and climate intelligence', slice: 'climate', duration_s: 14 },
  { key: 'soil', title: 'Soil and satellite intelligence', slice: 'soil', duration_s: 14 },
  { key: 'recommendation', title: 'AI crop recommendations', slice: 'recommendation', duration_s: 13 },
  { key: 'farm', title: 'Digital agricultural farm', slice: 'farm', duration_s: 15 },
  { key: 'growth', title: 'Crop growth lifecycle', slice: 'growth', duration_s: 16 },
  { key: 'harvest', title: 'Harvest and market intelligence', slice: 'market', duration_s: 15 },
  { key: 'finale', title: 'Aerial return and TerraLux-AI identity', slice: 'context', duration_s: 12 },
];

export function buildTimeline(scenes = DEFAULT_SCENES) {
  let cursor = 0;
  return scenes.map((scene) => {
    const entry = {
      ...scene,
      index: cursor === 0 ? 1 : undefined,
      start_s: cursor,
      end_s: cursor + scene.duration_s,
    };
    cursor += scene.duration_s;
    return entry;
  }).map((entry, i) => ({ ...entry, index: i + 1 }));
}

export function totalSeconds(timeline) {
  return timeline.length ? timeline[timeline.length - 1].end_s : 0;
}

export function loopSeconds(seconds, total) {
  if (total <= 0) return 0;
  return ((seconds % total) + total) % total;
}

/** Locate the active beat and its 0..1 progress within the beat. */
export function locateBeat(timeline, seconds) {
  const total = totalSeconds(timeline);
  const t = loopSeconds(seconds, total);
  for (let i = 0; i < timeline.length; i += 1) {
    const beat = timeline[i];
    if (t < beat.end_s || i === timeline.length - 1) {
      const progress = Math.min(1, Math.max(0, (t - beat.start_s) / (beat.end_s - beat.start_s)));
      return { index: i, key: beat.key, progress, elapsed_s: t };
    }
  }
  return { index: 0, key: timeline[0]?.key, progress: 0, elapsed_s: 0 };
}

/** Camera transition windows (seconds). Applied internally; never exposed. */
export const TRANSITION_S = 1.8;
