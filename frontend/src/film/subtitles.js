/**
 * Short cinematic subtitles, one per beat. Typed by the shared
 * TypewriterHeadline, positioned away from the main 3D subject, and replaced
 * automatically when the beat changes. Each caption pairs the visual scene with
 * a short statement of the platform's scientific purpose; no permanent stage
 * titles or manual labels are shown.
 */
export const BEAT_SUBTITLES = {
  planet: {
    text: 'TerraLux-AI turns planetary observation into field-level agronomic decisions.',
    highlights: ['TerraLux-AI', 'decisions'],
  },
  approach: {
    text: 'It moves from regional climate patterns down to one managed parcel.',
    highlights: ['climate patterns', 'parcel'],
  },
  parcel: {
    text: 'A parcel anchors soil, climate and crop evidence in one recorded place.',
    highlights: ['soil', 'climate', 'crop evidence'],
  },
  weather: {
    text: 'Rain, warmth and moisture define the seasonal risk and planting windows.',
    highlights: ['Rain', 'planting windows'],
  },
  soil: {
    text: 'Subsurface layers and organic carbon explain what a crop can expect here.',
    highlights: ['Subsurface layers', 'organic carbon'],
  },
  recommendation: {
    text: 'Rules and climate evidence rank the crops suited to this parcel.',
    highlights: ['rank', 'suited'],
  },
  farm: {
    text: 'A digital twin compares a normal season with water-limited conditions.',
    highlights: ['digital twin', 'water-limited'],
  },
  growth: {
    text: 'Roots, canopy and phenology evolve through the simulated growing cycle.',
    highlights: ['Roots', 'growing cycle'],
  },
  harvest: {
    text: 'Indicative yields and reference markets close the advisory chain.',
    highlights: ['reference markets'],
  },
  finale: {
    text: 'Observe, understand, predict, decide, evaluate, learn — reviewed every season.',
    highlights: ['Observe', 'learn'],
  },
};

export const FALLBACK_BEAT_NOTE =
  'WebGL unavailable: automatic data sequence fallback — scientific statuses preserved.';
