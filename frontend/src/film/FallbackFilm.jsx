import React, { useEffect, useRef, useState } from 'react';
import TypewriterHeadline from '../components/TypewriterHeadline';
import { DEFAULT_SCENES } from './director';
import { BEAT_SUBTITLES, FALLBACK_BEAT_NOTE } from './subtitles';

/**
 * WebGL-unavailable fallback: an automatic 2D cinematic sequence that keeps
 * the Earth → Luxembourg → field → market progression and the scientific
 * captions. No playback controls are introduced; the timeline runs internally.
 * Palettes and silhouettes mirror the WebGL beats; scientific values still come
 * from the backend payload, never from decorative imagery.
 */
const PALETTES = {
  planet: ['#02060d', '#0b2740'],
  approach: ['#030913', '#10334f'],
  parcel: ['#0f2417', '#3c6b38'],
  weather: ['#1c2c38', '#5d7480'],
  soil: ['#16100a', '#3a2a18'],
  recommendation: ['#0e1f14', '#3f6b3a'],
  farm: ['#122417', '#58783a'],
  growth: ['#0d1a10', '#3d5c2e'],
  harvest: ['#1d1710', '#8a6a30'],
  finale: ['#141c30', '#c9855a'],
};

function sky(ctx, w, h, key) {
  const [top, bottom] = PALETTES[key] || PALETTES.planet;
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, top);
  g.addColorStop(1, bottom);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
}

function stars(ctx, w, h, t, n = 70) {
  for (let i = 0; i < n; i += 1) {
    const x = (i * 137.5) % w;
    const y = (i * 89.3) % (h * 0.7);
    const tw = 0.35 + 0.35 * Math.sin(t * 2 + i);
    ctx.fillStyle = `rgba(216,236,255,${tw})`;
    ctx.fillRect(x, y, 1.6, 1.6);
  }
}

function hills(ctx, w, h, color, base = 0.72, amp = 0.12) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(0, h);
  for (let x = 0; x <= w; x += 8) {
    ctx.lineTo(x, h * base + Math.sin(x * 0.012) * h * amp);
  }
  ctx.lineTo(w, h);
  ctx.closePath();
  ctx.fill();
}

const GLYPHS = {
  planet: (ctx, w, h, t) => {
    stars(ctx, w, h, t);
    const cx = w / 2, cy = h * 0.52, r = Math.min(w, h) * 0.27;
    const g = ctx.createRadialGradient(cx - r * 0.35, cy - r * 0.35, r * 0.1, cx, cy, r);
    g.addColorStop(0, '#3f8fd0');
    g.addColorStop(0.55, '#1d5d96');
    g.addColorStop(1, '#0b2f55');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(96,146,82,0.85)';
    [[-0.3, -0.2, 0.22], [0.18, 0.12, 0.16], [0.05, -0.28, 0.13]].forEach(([dx, dy, rr]) => {
      ctx.beginPath(); ctx.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.7, 0.4, 0, Math.PI * 2); ctx.fill();
    });
    ctx.strokeStyle = 'rgba(126,211,255,0.5)';
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(cx, cy, r * 1.08, 0, Math.PI * 2); ctx.stroke();
  },
  approach: (ctx, w, h, t) => {
    stars(ctx, w, h, t, 50);
    const cx = w * 0.66, cy = h * 0.42;
    ctx.strokeStyle = 'rgba(143,255,210,0.55)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(w * 0.15, h * 0.85);
    ctx.quadraticCurveTo(w * 0.4, h * 0.2, cx, cy);
    ctx.stroke();
    ctx.fillStyle = '#6ee7b7';
    ctx.beginPath(); ctx.arc(cx, cy, 6 + Math.sin(t * 3) * 1.5, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(120,180,120,0.35)';
    ctx.beginPath(); ctx.ellipse(cx, cy, 70, 46, -0.2, 0, Math.PI * 2); ctx.fill();
  },
  parcel: (ctx, w, h, t) => {
    hills(ctx, w, h, '#2c5228', 0.78, 0.08);
    hills(ctx, w, h, '#3a6b33', 0.86, 0.05);
    ctx.strokeStyle = '#9fffd2';
    ctx.lineWidth = 2;
    ctx.strokeRect(w * 0.36, h * 0.48, w * 0.28, h * 0.2);
    for (let i = 0; i < 24; i += 1) {
      const x = w * 0.37 + (i % 8) * w * 0.032;
      const y = h * 0.5 + Math.floor(i / 8) * h * 0.055;
      ctx.strokeStyle = 'rgba(222,196,110,0.8)';
      ctx.beginPath(); ctx.moveTo(x, y + 14); ctx.lineTo(x, y); ctx.stroke();
    }
  },
  weather: (ctx, w, h, t) => {
    for (let i = 0; i < 5; i += 1) {
      const x = ((i * 180 + t * 24) % (w + 160)) - 80;
      ctx.fillStyle = 'rgba(200,214,224,0.32)';
      ctx.beginPath(); ctx.ellipse(x, h * 0.22 + (i % 2) * 30, 70, 22, 0, 0, Math.PI * 2); ctx.fill();
    }
    hills(ctx, w, h, '#3d5536', 0.8, 0.05);
    ctx.strokeStyle = 'rgba(160,208,255,0.55)';
    ctx.lineWidth = 1.4;
    for (let i = 0; i < 34; i += 1) {
      const x = (i * 53 + t * 70) % w;
      const y = (i * 41 + t * 190) % (h * 0.6);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - 4, y + 14); ctx.stroke();
    }
  },
  soil: (ctx, w, h) => {
    const layers = ['#6f5230', '#5b4126', '#463220'];
    layers.forEach((c, i) => {
      ctx.fillStyle = c;
      ctx.fillRect(w * 0.28, h * (0.36 + i * 0.15), w * 0.44, h * 0.15);
    });
    ctx.strokeStyle = '#c9a877';
    ctx.lineWidth = 1.6;
    for (let i = 0; i < 7; i += 1) {
      ctx.beginPath();
      ctx.moveTo(w * 0.5, h * 0.36);
      ctx.quadraticCurveTo(w * 0.5 + (i - 3) * 12, h * 0.5, w * 0.5 + (i - 3) * 22, h * 0.72);
      ctx.stroke();
    }
    ctx.fillStyle = '#58a048';
    ctx.fillRect(w * 0.46, h * 0.28, 8, h * 0.1);
  },
  recommendation: (ctx, w, h) => {
    hills(ctx, w, h, '#2c4a28', 0.8, 0.05);
    ['#d9b65a', '#f3c832', '#c8a85a'].forEach((c, i) => {
      const x = w * (0.24 + i * 0.26);
      ctx.fillStyle = c;
      for (let k = 0; k < 14; k += 1) {
        ctx.beginPath();
        ctx.arc(x + (k % 5) * 10 - 20, h * 0.52 + Math.floor(k / 5) * 16, 4, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  },
  farm: (ctx, w, h, t) => {
    hills(ctx, w, h, '#3c6630', 0.78, 0.07);
    ctx.fillStyle = '#8a7a5c';
    ctx.fillRect(w * 0.7, h * 0.5, 60, 36);
    ctx.fillStyle = '#9c3f30';
    ctx.beginPath(); ctx.moveTo(w * 0.7 - 6, h * 0.5); ctx.lineTo(w * 0.7 + 30, h * 0.42); ctx.lineTo(w * 0.7 + 66, h * 0.5); ctx.fill();
    ctx.fillStyle = '#cfd6d8';
    [0.78, 0.84].forEach((fx) => { ctx.beginPath(); ctx.arc(w * fx, h * 0.58, 13, 0, Math.PI * 2); ctx.fill(); });
    ctx.strokeStyle = `rgba(159,208,255,${0.4 + Math.sin(t * 2) * 0.2})`;
    ctx.beginPath(); ctx.moveTo(w * 0.3, h * 0.55); ctx.lineTo(w * 0.55, h * 0.55); ctx.stroke();
  },
  growth: (ctx, w, h, t) => {
    hills(ctx, w, h, '#3a2a1a', 0.82, 0.04);
    const grow = 0.35 + 0.65 * Math.abs(Math.sin(t * 0.35));
    ctx.strokeStyle = '#c9a877';
    ctx.beginPath(); ctx.moveTo(w / 2, h * 0.82); ctx.lineTo(w / 2, h * 0.82 - 26); ctx.stroke();
    ctx.strokeStyle = '#58a048';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(w / 2, h * 0.82 - 20);
    ctx.lineTo(w / 2, h * (0.82 - 0.34 * grow));
    ctx.stroke();
    ctx.fillStyle = '#d9b65a';
    ctx.beginPath(); ctx.ellipse(w / 2, h * (0.82 - 0.36 * grow), 6, 14 * grow, 0, 0, Math.PI * 2); ctx.fill();
  },
  harvest: (ctx, w, h, t) => {
    hills(ctx, w, h, '#8a7434', 0.78, 0.05);
    ctx.fillStyle = '#e0a818';
    ctx.fillRect(w * 0.28, h * 0.56, 46, 26);
    ctx.fillStyle = '#1c1f22';
    ctx.fillRect(w * 0.3, h * 0.82, 10, 8); ctx.fillRect(w * 0.38, h * 0.82, 10, 8);
    ctx.fillStyle = '#dfe6ea';
    ctx.fillRect(w * 0.58 + Math.sin(t * 0.6) * 30, h * 0.6, 56, 22);
    ctx.fillStyle = '#c8a85a';
    for (let i = 0; i < 10; i += 1) { ctx.fillRect(w * 0.6 + (i % 5) * 10, h * 0.5 + Math.floor(i / 5) * 10, 8, 7); }
  },
  finale: (ctx, w, h, t) => {
    stars(ctx, w, h, t, 26);
    hills(ctx, w, h, '#2c4430', 0.7, 0.1);
    hills(ctx, w, h, '#223526', 0.82, 0.06);
    ctx.fillStyle = '#6ee7b7';
    ctx.beginPath(); ctx.arc(w / 2, h * 0.62, 4, 0, Math.PI * 2); ctx.fill();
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
      const key = DEFAULT_SCENES[beatIndex].key;
      sky(ctx, w, h, key);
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
