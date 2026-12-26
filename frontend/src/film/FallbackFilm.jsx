import React, { useEffect, useRef, useState } from 'react';
import TypewriterHeadline from '../components/TypewriterHeadline';
import { DEFAULT_SCENES } from './director';
import { BEAT_SUBTITLES, FALLBACK_BEAT_NOTE } from './subtitles';

/**
 * WebGL-unavailable fallback: an automatic 2D cinematic sequence that keeps
 * the Earth → Luxembourg → field → market progression and the scientific
 * captions. No playback controls are introduced; the timeline runs internally.
 */
const GLYPHS = {
  planet: (ctx, w, h, t) => {
    const cx = w / 2, cy = h / 2, r = Math.min(w, h) * 0.26;
    const grad = ctx.createRadialGradient(cx - r * 0.3, cy - r * 0.3, r * 0.1, cx, cy, r);
    grad.addColorStop(0, '#2f7fc4');
    grad.addColorStop(1, '#0b2f55');
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = 'rgba(126,231,183,0.5)';
    ctx.lineWidth = 1.5;
    for (let i = 0; i < 3; i += 1) {
      ctx.beginPath();
      ctx.ellipse(cx, cy, r * (1.1 + i * 0.22), r * (0.34 + i * 0.14), 0.4, 0, Math.PI * 2);
      ctx.stroke();
    }
  },
  approach: (ctx, w, h, t) => {
    const cx = w * 0.62, cy = h * 0.44;
    ctx.fillStyle = '#3f7d46';
    ctx.beginPath(); ctx.ellipse(cx, cy, w * 0.18, h * 0.16, -0.2, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#6ee7b7';
    ctx.beginPath(); ctx.arc(cx + Math.sin(t) * 4, cy, 6, 0, Math.PI * 2); ctx.fill();
  },
  parcel: (ctx, w, h) => {
    ctx.fillStyle = '#33502a';
    ctx.fillRect(w * 0.2, h * 0.42, w * 0.6, h * 0.3);
    ctx.strokeStyle = '#9fffd2';
    ctx.strokeRect(w * 0.38, h * 0.46, w * 0.24, h * 0.22);
  },
  weather: (ctx, w, h, t) => {
    ctx.fillStyle = 'rgba(159,208,255,0.6)';
    for (let i = 0; i < 26; i += 1) {
      const x = (i * 53 + t * 60) % w;
      const y = (i * 37 + t * 160) % h;
      ctx.fillRect(x, y, 2, 9);
    }
  },
  soil: (ctx, w, h) => {
    ['#6b4f30', '#5d4529', '#4c3823'].forEach((c, i) => {
      ctx.fillStyle = c;
      ctx.fillRect(w * 0.3, h * (0.36 + i * 0.13), w * 0.4, h * 0.12);
    });
  },
  recommendation: (ctx, w, h) => {
    ['#b8a24a', '#f2c938', '#9aa65a'].forEach((c, i) => {
      ctx.fillStyle = c;
      ctx.fillRect(w * (0.28 + i * 0.16), h * 0.42, w * 0.08, h * 0.26);
    });
  },
  farm: (ctx, w, h) => {
    ctx.fillStyle = '#4c7a34';
    ctx.fillRect(w * 0.18, h * 0.46, w * 0.26, h * 0.2);
    ctx.fillStyle = '#8a7a44';
    ctx.fillRect(w * 0.56, h * 0.46, w * 0.26, h * 0.2);
  },
  growth: (ctx, w, h, t) => {
    const grow = 0.35 + 0.65 * Math.abs(Math.sin(t * 0.5));
    ctx.strokeStyle = '#5ea04a';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(w / 2, h * 0.7);
    ctx.lineTo(w / 2, h * (0.7 - 0.28 * grow));
    ctx.stroke();
  },
  harvest: (ctx, w, h) => {
    ctx.fillStyle = '#c8a85a';
    for (let i = 0; i < 6; i += 1) {
      ctx.fillRect(w * (0.3 + (i % 3) * 0.07), h * (0.55 - Math.floor(i / 3) * 0.07), w * 0.06, h * 0.06);
    }
  },
  finale: (ctx, w, h) => {
    ctx.strokeStyle = 'rgba(126,231,183,0.7)';
    ctx.beginPath(); ctx.moveTo(w * 0.2, h * 0.7); ctx.lineTo(w * 0.8, h * 0.7); ctx.stroke();
    ctx.fillStyle = '#6ee7b7';
    ctx.beginPath(); ctx.arc(w / 2, h * 0.66, 5, 0, Math.PI * 2); ctx.fill();
  },
};

export default function FallbackFilm() {
  const canvasRef = useRef(null);
  const [beatIndex, setBeatIndex] = useState(0);

  useEffect(() => {
    const timers = DEFAULT_SCENES.map((scene, i) => (
      window.setTimeout(() => setBeatIndex(i), scene.duration_s * 1000 * i)
    ));
    const loop = window.setInterval(() => {
      setBeatIndex((i) => (i + 1) % DEFAULT_SCENES.length);
    }, DEFAULT_SCENES.reduce((sum, s) => sum + s.duration_s, 0) * 1000);
    return () => { timers.forEach(clearTimeout); window.clearInterval(loop); };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;
    let raf = 0;
    const draw = (ms) => {
      const t = ms / 1000;
      const { width: w, height: h } = canvas;
      ctx.fillStyle = '#02060d';
      ctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 90; i += 1) {
        ctx.fillStyle = `rgba(216,236,255,${0.25 + (i % 5) * 0.08})`;
        ctx.fillRect((i * 97) % w, (i * 53) % h, 1.5, 1.5);
      }
      const key = DEFAULT_SCENES[beatIndex].key;
      GLYPHS[key]?.(ctx, w, h, t);
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [beatIndex]);

  const beatKey = DEFAULT_SCENES[beatIndex].key;
  const phrase = BEAT_SUBTITLES[beatKey];

  return (
    <div className="absolute inset-0" data-testid="fallback-film">
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />
      <div className="pointer-events-none absolute left-4 right-4 bottom-8 sm:left-8 sm:max-w-xl z-10">
        <TypewriterHeadline key={beatKey} phrases={[phrase]} testId={`fallback-caption-${beatKey}`} className="film-caption" />
      </div>
      <p className="absolute bottom-2 right-3 text-[9px] font-mono text-slate-500 pointer-events-none">
        {FALLBACK_BEAT_NOTE}
      </p>
    </div>
  );
}
