/**
 * Short cinematic subtitles, one per beat. Typed by the shared
 * TypewriterHeadline, positioned away from the main 3D subject, and replaced
 * automatically when the beat changes. No permanent stage titles are shown.
 */
export const BEAT_SUBTITLES = {
  planet: {
    text: 'TerraLux-AI watches the living planet.',
    highlights: ['planet'],
  },
  approach: {
    text: 'The camera descends toward Europe and Luxembourg.',
    highlights: ['Luxembourg'],
  },
  parcel: {
    text: 'One real agricultural parcel anchors the analysis.',
    highlights: ['real', 'parcel'],
  },
  weather: {
    text: 'Rain, wind, warmth and soil moisture guide the season.',
    highlights: ['Rain', 'soil moisture'],
  },
  soil: {
    text: 'Layers, texture and organic carbon read beneath the field.',
    highlights: ['Layers'],
  },
  recommendation: {
    text: 'The engine ranks crops against soil and climate evidence.',
    highlights: ['ranks', 'evidence'],
  },
  farm: {
    text: 'The digital twin compares a season with a dry scenario.',
    highlights: ['digital twin', 'dry'],
  },
  growth: {
    text: 'Roots, canopy and phenology unfold through the growing cycle.',
    highlights: ['Roots', 'canopy'],
  },
  harvest: {
    text: 'Yield, storage and indicative markets close the chain.',
    highlights: ['Yield', 'markets'],
  },
  finale: {
    text: 'TerraLux-AI — earth observation into farm decisions.',
    highlights: ['TerraLux-AI', 'decisions'],
  },
};

export const FALLBACK_BEAT_NOTE =
  'WebGL unavailable: automatic data sequence fallback — scientific statuses preserved.';
