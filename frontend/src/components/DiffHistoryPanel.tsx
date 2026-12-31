import React, { useEffect, useState } from 'react';
import { ArrowRight, GitCompare, History } from 'lucide-react';
import { AuditPassRecord } from '../types';
import { QualityBadge } from './Badges';

interface DiffHistoryPanelProps {
  passes: AuditPassRecord[];
}

export const DiffHistoryPanel: React.FC<DiffHistoryPanelProps> = ({ passes }) => {
  const [selectedIdx, setSelectedIdx] = useState(Math.max(0, passes.length - 1));

  useEffect(() => {
    setSelectedIdx(Math.max(0, passes.length - 1));
  }, [passes.length]);

  if (!passes.length) return null;
  const active = passes[selectedIdx] || passes[passes.length - 1];
  const diff = active.diff;

  return (
    <section className="rounded-xl border border-[#243240] bg-[#16202A] p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <History className="w-4 h-4 text-[#2DD4BF]" />
          <h3 className="text-sm font-bold text-white">
            Historial y Análisis Diferencial (Diff por Pasada)
          </h3>
        </div>
        <span className="text-[11px] text-slate-400">
          {passes.length} pasada(s) registradas · sin apilamiento vertical
        </span>
      </div>

      {/* Horizontal Pass Selector Pills */}
      <div className="flex flex-wrap gap-2 mb-4 pb-3 border-b border-[#243240]">
        {passes.map((p, idx) => (
          <button
            key={p.id}
            onClick={() => setSelectedIdx(idx)}
            className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer ${
              idx === selectedIdx
                ? 'bg-[#27A995]/20 border-[#2DD4BF] text-[#5EEAD4]'
                : 'bg-[#0F171E] border-[#243240] text-slate-400 hover:text-slate-200'
            }`}
          >
            <span>{p.label}</span>
            {p.diff?.critical_change && (
              <span className="w-2 h-2 rounded-full bg-amber-400" title="Cambio crítico detectado" />
            )}
          </button>
        ))}
      </div>

      {/* Diff Content */}
      <div className="rounded-xl border border-[#243240] bg-[#0F171E] p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs text-slate-200 flex-wrap">
            <GitCompare className="w-4 h-4 text-[#2DD4BF]" />
            <span className="font-semibold">{diff.summary}</span>
            {diff.steam_move && (
              <span className="px-2 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/45 text-rose-300 text-[10px] font-bold">
                STEAM MOVE {diff.max_imp_move_pct ? `(${diff.max_imp_move_pct}%)` : ''}
              </span>
            )}
          </div>
          <QualityBadge value={active.calidad} />
        </div>

        {diff.is_baseline ? (
          <div className="text-xs text-slate-400">
            Esta es la Línea de Base inicial ({active.estado_alineacion}). Cuando se ejecute una re-auditoría con alineaciones confirmadas o movimiento de cuotas, aquí aparecerán únicamente las variaciones detectadas.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {/* Odds Deltas */}
            <div className="rounded-lg bg-[#16202A] border border-[#243240] p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
                Variación de Cuotas 1X2
              </div>
              <div className="space-y-1.5 text-xs tabular-nums">
                {Object.entries(diff.odds_deltas || {}).map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between">
                    <span className="text-slate-400 font-semibold">{k}</span>
                    <span className="inline-flex items-center gap-1.5 text-slate-200">
                      {v.anterior.toFixed(2)} <ArrowRight className="w-3 h-3 text-slate-500" /> {v.actual.toFixed(2)}
                      <span
                        className={`font-bold ${
                          Math.abs(v.delta) >= 0.08
                            ? 'text-amber-300'
                            : v.delta > 0
                            ? 'text-emerald-400'
                            : v.delta < 0
                            ? 'text-rose-400'
                            : 'text-slate-500'
                        }`}
                      >
                        ({v.delta >= 0 ? '+' : ''}{v.delta.toFixed(2)})
                      </span>
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* EV & No-Vig Impact */}
            <div className="rounded-lg bg-[#16202A] border border-[#243240] p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
                Impacto en No-Vig y EV
              </div>
              <div className="text-xs space-y-1.5 tabular-nums">
                {diff.ev_delta != null && (
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Delta EV:</span>
                    <span className={`font-bold ${diff.ev_delta >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {diff.ev_delta >= 0 ? '+' : ''}{(diff.ev_delta * 100).toFixed(2)}%
                    </span>
                  </div>
                )}
                {Object.entries(diff.novig_deltas || {}).map(([k, d]) => (
                  <div key={k} className="flex items-center justify-between">
                    <span className="text-slate-400">No-Vig {k}:</span>
                    <span className="text-slate-200">
                      {d >= 0 ? '+' : ''}{(d * 100).toFixed(2)}%
                    </span>
                  </div>
                ))}
                <div className="pt-1 border-t border-[#242D42] text-[11px] text-slate-300">
                  {diff.verdict_change}
                </div>
              </div>
            </div>

            {/* Lineup Changes */}
            <div className="rounded-lg bg-[#16202A] border border-[#243240] p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
                Estado de Plantilla
              </div>
              {diff.lineup_changes?.length ? (
                <ul className="space-y-1 text-xs text-amber-200">
                  {diff.lineup_changes.map((c, i) => (
                    <li key={i}>• {c}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">Sin cambios nominales respecto a la pasada anterior.</p>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
};
