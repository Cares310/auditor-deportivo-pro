import React from 'react';

export const QualityBadge: React.FC<{ value: string }> = ({ value }) => {
  const raw = (value || '').toUpperCase();
  const v = raw.startsWith('CALIDAD A') ? 'CALIDAD A' : raw.startsWith('CALIDAD B') ? 'CALIDAD B' : raw;
  const label =
    v === 'CALIDAD A' ? 'CALIDAD A · LA BUENA' : v === 'CALIDAD B' ? 'CALIDAD B · LA MENOS MALA' : value;
  const cls =
    v === 'CALIDAD A'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
      : v === 'CALIDAD B'
      ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
      : v === 'SIN PICK'
      ? 'bg-rose-500/15 text-rose-300 border-rose-500/40'
      : v === 'REVISAR' || v === 'REAUDITAR'
      ? 'bg-orange-500/15 text-orange-300 border-orange-500/40'
      : 'bg-slate-700/40 text-slate-300 border-slate-600/40';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold tracking-wide whitespace-nowrap ${cls}`}>
      {label}
    </span>
  );
};

export const MatchStateBadge: React.FC<{ value: string }> = ({ value }) => {
  const v = (value || '').toUpperCase();
  const cls =
    v === 'EN VIVO'
      ? 'bg-sky-500/20 text-sky-300 border-sky-400/40'
      : v === 'FINALIZADO'
      ? 'bg-slate-700/60 text-slate-200 border-slate-500/40'
      : 'bg-slate-800/80 text-slate-400 border-slate-700/60';
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-[10px] font-semibold tracking-wider uppercase whitespace-nowrap ${cls}`}>
      {v === 'EN VIVO' && <span className="w-1.5 h-1.5 rounded-full bg-sky-400 animate-pulse" />}
      {value}
    </span>
  );
};

export const SettlementBadge: React.FC<{ value: string }> = ({ value }) => {
  const v = (value || '').toUpperCase();
  const cls =
    v === 'VERDE'
      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
      : v === 'ROJO'
      ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
      : v === 'NULO'
      ? 'bg-slate-600/30 text-slate-300 border-slate-500/40'
      : v === 'LISTO_PARA_SELLAR'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
      : v === 'SIN_CAMBIOS'
      ? 'bg-[#27A995]/15 text-[#5EEAD4] border-[#2DD4BF]/40'
      : 'bg-slate-800/70 text-slate-400 border-slate-700/50';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[10px] font-semibold tracking-wider uppercase whitespace-nowrap ${cls}`}>
      {value}
    </span>
  );
};

export const MarginPill: React.FC<{ pct: number; estado: string }> = ({ pct, estado }) => {
  const cls =
    estado === 'LIMPIO'
      ? 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30'
      : estado === 'ACEPTABLE'
      ? 'text-amber-300 bg-amber-500/10 border-amber-500/30'
      : estado === 'CRITICO'
      ? 'text-rose-300 bg-rose-500/10 border-rose-500/30'
      : 'text-slate-400 bg-slate-800 border-slate-700';
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] font-medium tabular-nums ${cls}`}>
      {(pct * 100).toFixed(2)}% · {estado}
    </span>
  );
};
