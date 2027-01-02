import React, { useState } from 'react';
import { Link2, Play, X } from 'lucide-react';
import { MatchSummaryItem } from '../types';

export const AuditConfirmModal: React.FC<{
  open: boolean;
  pendingCount: number;
  cachedCount: number;
  onClose: () => void;
  onConfirm: (force: boolean) => void;
}> = ({ open, pendingCount, cachedCount, onClose, onConfirm }) => {
  const [force, setForce] = useState(false);
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-[#243240] bg-[#16202A] p-5 shadow-2xl space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Confirmar Auditoría por Lote Serial</h3>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-white cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 rounded-xl bg-[#0F141F] border border-[#242D42] text-xs text-slate-200 space-y-1">
          <div>
            Estado de la jornada: <strong className="text-sky-300">{pendingCount} pendientes</strong> /{' '}
            <strong className="text-emerald-300">{cachedCount} ya en caché</strong>
          </div>
          <div className="text-[11px] text-slate-400">
            Ejecución estrictamente serial (N=1) respetando orden cronológico y omitiendo partidos EN VIVO.
          </div>
        </div>

        <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={force}
            onChange={(e) => setForce(e.target.checked)}
            className="rounded border-slate-600 accent-[#2997FF]"
          />
          Forzar re-auditoría global (sobreescribir filas marcadas como LISTO)
        </label>

        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="px-3.5 py-1.5 rounded-lg bg-[#1B2232] text-xs font-semibold text-slate-300 cursor-pointer">
            Cancelar
          </button>
          <button
            onClick={() => {
              onConfirm(force);
              onClose();
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer transition-colors"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            Ejecutar Lote
          </button>
        </div>
      </div>
    </div>
  );
};

export const ResolveMatchModal: React.FC<{
  match: MatchSummaryItem | null;
  onClose: () => void;
  onResolve: (id: string, sofascoreName: string, operatorName: string) => void;
}> = ({ match, onClose, onResolve }) => {
  const [sofaName, setSofaName] = useState(match?.partido || '');
  const [opName, setOpName] = useState(match?.operator_match_name || '');

  React.useEffect(() => {
    setSofaName(match?.partido || '');
    setOpName(match?.operator_match_name || '');
  }, [match]);

  if (!match) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-rose-500/40 bg-[#16202A] p-5 shadow-2xl space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-orange-300 font-bold text-sm">
            <Link2 className="w-4 h-4" /> Resolver Emparejamiento (REVISAR_MATCH)
          </div>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-white cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs text-slate-400">
          {match.emparejamiento_detalle || 'Se detectó ambigüedad entre SofaScore y la casa de apuestas.'}
        </p>

        <div className="space-y-3">
          <label className="block text-xs">
            <span className="text-slate-400">Nombre oficial SofaScore:</span>
            <input
              value={sofaName}
              onChange={(e) => setSofaName(e.target.value)}
              className="mt-1 w-full px-3 py-1.5 rounded-lg bg-[#0F141F] border border-[#2A354D] text-white"
            />
          </label>
          <label className="block text-xs">
            <span className="text-slate-400">Nombre alternativo / Referencia:</span>
            <input
              value={opName}
              onChange={(e) => setOpName(e.target.value)}
              className="mt-1 w-full px-3 py-1.5 rounded-lg bg-[#0F141F] border border-[#2A354D] text-white"
            />
          </label>
        </div>

        <p className="text-[11px] text-emerald-300/90">
          Al confirmar, la equivalencia se guardará en <code className="text-emerald-200">aliases.json</code> para futuros emparejamientos automáticos.
        </p>

        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="px-3.5 py-1.5 rounded-lg bg-[#1B2232] text-xs font-semibold text-slate-300 cursor-pointer">
            Cancelar
          </button>
          <button
            onClick={() => {
              onResolve(match.id, sofaName, opName);
              onClose();
            }}
            className="px-3.5 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-400 text-slate-950 text-xs font-bold cursor-pointer"
          >
            Confirmar y guardar alias
          </button>
        </div>
      </div>
    </div>
  );
};
