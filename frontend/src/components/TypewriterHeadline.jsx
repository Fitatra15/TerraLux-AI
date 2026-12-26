import React, { useEffect, useState } from 'react';
import { useTypewriter } from '../hooks/useTypewriter';
import { getMotionPrefs, subscribeMotionPrefs, motionActive } from '../three/motionPrefs';

/**
 * Cinematic rotating headline: typed letter by letter, held with a softly
 * pulsing highlighted phrase, erased progressively, then replaced with the
 * next sentence through a short fade/slide transition.
 *
 * Motion policy:
 *  - App "Pause motion" toggle or OS prefers-reduced-motion -> full static
 *    phrase, no cursor blink, no deletion, no rotation.
 *  - Screen readers receive the complete phrase via aria-label; the animated
 *    glyph stream is hidden from the accessibility tree.
 */

function useOsReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const query = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReduced(query.matches);
    const handler = (event) => setReduced(event.matches);
    if (typeof query.addEventListener === 'function') {
      query.addEventListener('change', handler);
      return () => query.removeEventListener('change', handler);
    }
    query.addListener(handler);
    return () => query.removeListener(handler);
  }, []);
  return reduced;
}

/** Split a phrase into plain/highlighted segments from declared words. */
function buildSegments(text, highlights = []) {
  const spans = [];
  highlights.forEach((item) => {
    const word = typeof item === 'string' ? item : item.word;
    if (!word) return;
    const lower = text.toLowerCase();
    const needle = word.toLowerCase();
    let at = lower.indexOf(needle);
    while (at !== -1) {
      spans.push([at, at + word.length]);
      at = lower.indexOf(needle, at + 1);
    }
  });
  spans.sort((a, b) => a[0] - b[0]);
  const merged = [];
  spans.forEach(([start, end]) => {
    const last = merged[merged.length - 1];
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  });

  const segments = [];
  let cursor = 0;
  merged.forEach(([start, end]) => {
    if (start > cursor) segments.push({ text: text.slice(cursor, start), highlight: false });
    segments.push({ text: text.slice(start, end), highlight: true });
    cursor = end;
  });
  if (cursor < text.length) segments.push({ text: text.slice(cursor), highlight: false });
  return segments;
}

export default function TypewriterHeadline({
  phrases,
  eyebrow,
  className = '',
  testId = 'typewriter-headline',
}) {
  const [prefs, setPrefs] = useState(getMotionPrefs());
  useEffect(() => subscribeMotionPrefs(setPrefs), []);
  const osReduced = useOsReducedMotion();
  const enabled = motionActive(prefs) && !osReduced;

  const tw = useTypewriter(phrases, enabled);
  const segments = buildSegments(tw.phrase.text, tw.phrase.highlights);

  const renderSegments = () => {
    let offset = 0;
    return segments.map((segment, i) => {
      const start = offset;
      offset += segment.text.length;
      const visibleLen = Math.max(0, Math.min(segment.text.length, tw.chars - start));
      const shown = segment.text.slice(0, visibleLen);
      if (!shown) return null;
      const classes = [
        'tw-segment',
        segment.highlight ? 'tw-highlight' : 'tw-plain',
        segment.highlight && tw.holding ? 'is-pulsing' : '',
        segment.highlight && !enabled ? 'is-static-highlight' : '',
      ].filter(Boolean).join(' ');
      return (
        <span key={`${tw.index}-${i}`} className={classes}>
          {shown}
        </span>
      );
    });
  };

  const lineState = [
    'tw-line',
    tw.deleting ? 'is-leaving' : '',
    tw.switching ? 'is-leaving' : '',
    !enabled ? 'is-static' : '',
  ].filter(Boolean).join(' ');

  return (
    <div className={`tw-block ${className}`} data-testid={testId} aria-label={tw.phrase.text}>
      <div className="tw-meta">
        {eyebrow ? <p className="tw-eyebrow">{eyebrow}</p> : null}
        <p className="tw-status" aria-hidden="true">
          {enabled ? `Sequence ${tw.index + 1} / ${phrases.length}` : 'Static caption'}
        </p>
      </div>
      <div className={lineState}>
        <span key={tw.index} className="tw-line-inner">
          {renderSegments()}
          {tw.cursorVisible ? <span className="tw-cursor" aria-hidden="true" /> : null}
        </span>
      </div>
    </div>
  );
}
