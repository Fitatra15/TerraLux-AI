import React from 'react';
import ProvenanceBadge from '../components/ProvenanceBadge';
import TypewriterHeadline from '../components/TypewriterHeadline';

/**
 * Shared presentational primitives for the public science journey.
 * Visual language matches the login experience: deep space navy, mint accents,
 * mono metadata, provenance pills (REAL / ESTIMATED / SIMULATED / UNAVAILABLE).
 */

export function ProvenancePill({ entry, fallback = 'UNAVAILABLE', className = '' }) {
  const status = entry?.status || entry?.data_status || fallback;
  return (
    <ProvenanceBadge
      provenance={entry && typeof entry === 'object' ? entry : { status }}
      status={status}
      className={className}
    />
  );
}

export function StageHeadline({ phrases, eyebrow, testId = 'journey-headline' }) {
  return (
    <TypewriterHeadline
      phrases={phrases}
      eyebrow={eyebrow}
      testId={testId}
      className="font-serif font-bold text-xl leading-snug sm:text-2xl lg:text-[1.9rem] lg:leading-[1.3] text-glow-mint"
    />
  );
}

export function Card({ title, status, children, className = '', accent = false }) {
  return (
    <div
      className={`rounded-2xl border bg-[#06131f]/80 backdrop-blur-xl p-4 space-y-3 ${
        accent ? 'border-emerald-400/25' : 'border-white/10'
      } ${className}`}
    >
      {(title || status) && (
        <div className="flex items-start justify-between gap-3">
          {title ? (
            <h3 className="text-sm font-serif font-bold text-white leading-snug">{title}</h3>
          ) : <span />}
          {status ? <ProvenancePill entry={status} /> : null}
        </div>
      )}
      {children}
    </div>
  );
}

export function Metric({ label, value, unit, note, status }) {
  return (
    <div className="rounded-xl border border-white/10 bg-black/25 p-3 space-y-1">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-mono uppercase tracking-wider text-slate-400">{label}</p>
        {status ? <ProvenancePill entry={status} /> : null}
      </div>
      <p className="text-lg font-semibold text-white leading-tight">
        {value ?? '—'}
        {unit ? <span className="ml-1 text-xs font-normal text-slate-400">{unit}</span> : null}
      </p>
      {note ? <p className="text-[10px] text-slate-400 leading-snug">{note}</p> : null}
    </div>
  );
}

export function SourceList({ sources, provenance }) {
  const items = Array.isArray(sources) && sources.length
    ? sources
    : (Array.isArray(provenance) ? provenance.map((p) => p.source).filter(Boolean) : []);
  if (!items.length) return null;
  return (
    <div className="space-y-1">
      <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Data sources</p>
      <ul className="space-y-0.5">
        {items.map((source, i) => (
          <li key={i} className="text-[11px] text-slate-400 leading-snug">· {source}</li>
        ))}
      </ul>
    </div>
  );
}

export function Disclaimer({ children }) {
  return (
    <p className="text-[10px] font-mono text-slate-500 leading-relaxed border-l-2 border-amber-400/40 pl-2">
      {children}
    </p>
  );
}

export function Bar({ value, max, color = 'bg-emerald-400', label }) {
  const pct = Math.max(0, Math.min(100, (Number(value) || 0) / Math.max(1, max) * 100));
  return (
    <div className="space-y-1">
      {label ? <p className="text-[10px] font-mono text-slate-400">{label}</p> : null}
      <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
