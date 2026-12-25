import { useEffect, useRef, useState } from 'react';

/**
 * Elegant typewriter state machine for rotating scientific headlines.
 *
 * Phases:
 *  typing    — characters appear one by one; cursor blinks while typing.
 *  holding   — full phrase on screen; highlighted phrase pulses softly.
 *  deleting  — characters are removed progressively, letter by letter.
 *  switching — short cinematic crossfade/slide before the next phrase types.
 *
 * When `enabled` is false (reduced motion / animations paused) the hook
 * returns the first phrase in full, statically, with no timers running.
 */

export const PHASE = {
  typing: 'typing',
  holding: 'holding',
  deleting: 'deleting',
  switching: 'switching',
  static: 'static',
};

const HOLD_MS = 2100;
const SWITCH_MS = 420;
const TYPE_BASE_MS = 58;
const TYPE_SPACE_MS = 30;
const TYPE_VARIANCE_MS = 42;
const DELETE_BASE_MS = 30;
const DELETE_VARIANCE_MS = 20;

function typeDelay(char) {
  if (char === ' ') return TYPE_SPACE_MS + Math.random() * 14;
  return TYPE_BASE_MS + Math.random() * TYPE_VARIANCE_MS;
}

function deleteDelay() {
  return DELETE_BASE_MS + Math.random() * DELETE_VARIANCE_MS;
}

export function useTypewriter(phrases, enabled = true) {
  const list = Array.isArray(phrases) && phrases.length ? phrases : [{ text: '' }];
  const [index, setIndex] = useState(0);
  const [chars, setChars] = useState(0);
  const [phase, setPhase] = useState(enabled ? PHASE.typing : PHASE.static);
  const timersRef = useRef([]);

  const clearTimers = () => {
    timersRef.current.forEach((id) => window.clearTimeout(id));
    timersRef.current = [];
  };

  const later = (fn, ms) => {
    const id = window.setTimeout(fn, ms);
    timersRef.current.push(id);
  };

  useEffect(() => clearTimers, []);

  useEffect(() => {
    clearTimers();

    if (!enabled) {
      setPhase(PHASE.static);
      setIndex(0);
      setChars(list[0].text.length);
      return undefined;
    }

    const current = list[index];
    const text = current.text;

    if (phase === PHASE.typing) {
      if (chars < text.length) {
        later(() => setChars((c) => c + 1), typeDelay(text[chars]));
      } else {
        later(() => setPhase(PHASE.holding), 260);
      }
    } else if (phase === PHASE.holding) {
      later(() => setPhase(PHASE.deleting), HOLD_MS);
    } else if (phase === PHASE.deleting) {
      if (chars > 0) {
        later(() => setChars((c) => c - 1), deleteDelay());
      } else {
        later(() => setPhase(PHASE.switching), 90);
      }
    } else if (phase === PHASE.switching) {
      later(() => {
        setIndex((i) => (i + 1) % list.length);
        setChars(0);
        setPhase(PHASE.typing);
      }, SWITCH_MS);
    }

    return clearTimers;
  }, [enabled, phase, chars, index, list]);

  const phrase = list[Math.min(index, list.length - 1)];
  const visibleText = phrase.text.slice(0, chars);

  return {
    phase,
    index,
    chars,
    phrase,
    visibleText,
    cursorVisible: enabled && (phase === PHASE.typing || phase === PHASE.holding),
    holding: enabled && phase === PHASE.holding,
    deleting: enabled && phase === PHASE.deleting,
    switching: enabled && phase === PHASE.switching,
  };
}
