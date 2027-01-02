import React, { useState } from 'react';
import { PoissonLayer } from '../types';

interface PoissonHeatmapProps {
  globalLayer: PoissonLayer;
  splitLayer: PoissonLayer | null;
  homeName: string;
  awayName: string;
}

export const PoissonHeatmap: React.FC<PoissonHeatmapProps> = ({
  globalLayer,
  splitLayer,
  homeName,
  awayName,
}) => {
  const [mode, setMode] = useState<'global' | 'split'>('global');
  const active = mode === 'split' && splitLayer ? splitLayer : globalLayer;

  const maxProb = Math.max(...active.matrix_6x6.flat(), 0.01);

  const cellStyle = (p: number): React.CSSProperties => {
    const intensity = Math.min(1, p / maxProb);
    const alpha = 0.08 + intensity * 0.78;
    return {
      backgroundColor: `rgba(39, 169, 149, ${alpha.toFixed(2)})`,
    };
  };

  return (
    <div className="rounded-xl border border-[#243240] bg-[#0F171E] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200 flex items-center gap-2">
            Matriz de Probabilidad de Marcadores (6×6)
            <span className="px-1.5 py-0.5 rounded bg-[#27A995]/15 border border-[#2DD4BF]/35 text-[9px] font-semibold text-[#5EEAD4]">
              Modelo calibrado
            </span>
          </h4>
          <p className="text-[11px] text-slate-400 tabular-nums mt-0.5">
            Goles esperados {homeName}: <span className="text-[#2DD4BF] font-semibold">{active.lambda_local.toFixed(2)}</span> · {awayName}: <span className="text-emerald-300 font-semibold">{active.lambda_visita.toFixed(2)}</span>
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-[#16202A] border border-[#243240] p-0.5">
          <button
            onClick={() => setMode('global')}
            className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer ${
              mode === 'global' ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Capa 1: Global
          </button>
          <button
            onClick={() => setMode('split')}
            disabled={!splitLayer}
            title={!splitLayer ? 'Splits de sede no disponibles en el origen' : 'Ver capa diferenciada local/visita'}
            className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer disabled:opacity-40 ${
              mode === 'split' ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {splitLayer ? 'Capa 2: Splits Sede' : 'Capa 2: N/D (usando Global)'}
          </button>
        </div>
      </div>

      {/* Top Scores Pills */}
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <span className="text-[10px] uppercase tracking-wider text-slate-500 font-semibold">
          Marcadores más probables:
        </span>
        {active.top_scores.slice(0, 5).map((sc) => (
          <span
            key={sc.marcador}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#16202A] border border-[#243240] text-xs font-bold text-white tabular-nums"
          >
            {sc.marcador}
            <span className="text-[10px] font-semibold text-[#2DD4BF]">
              {(sc.probabilidad * 100).toFixed(1)}%
            </span>
          </span>
        ))}
      </div>

      {/* Heatmap Grid */}
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-1 text-center text-[11px] tabular-nums">
          <thead>
            <tr>
              <th className="w-10 text-[10px] text-slate-500 font-medium">{homeName.slice(0, 3)} \ {awayName.slice(0, 3)}</th>
              {active.matrix_labels.map((lbl) => (
                <th key={lbl} className="text-slate-400 font-semibold py-1">
                  {lbl}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {active.matrix_6x6.map((row, ri) => (
              <tr key={ri}>
                <td className="text-slate-400 font-semibold pr-1">{active.matrix_labels[ri]}</td>
                {row.map((prob, ci) => (
                  <td
                    key={ci}
                    style={cellStyle(prob)}
                    className={`rounded-md py-2 px-1 border border-white/[0.04] font-semibold ${
                      prob / maxProb > 0.55 ? 'text-white' : 'text-slate-200'
                    }`}
                  >
                    {(prob * 100).toFixed(1)}%
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
