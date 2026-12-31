import React from 'react';
import { CheckCircle2, Download, ExternalLink, RefreshCw, X } from 'lucide-react';
import { UpdateInfo } from '../types';

interface UpdateModalProps {
  open: boolean;
  info: UpdateInfo | null;
  checking: boolean;
  applying: boolean;
  statusMsg: string | null;
  onClose: () => void;
  onCheck: () => void;
  onApply: (downloadUrl: string) => void;
}

export const UpdateModal: React.FC<UpdateModalProps> = ({
  open,
  info,
  checking,
  applying,
  statusMsg,
  onClose,
  onCheck,
  onApply,
}) => {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-xl border border-[#243240] bg-[#16202A] shadow-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-[#243240] bg-[#141D26] flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white">Actualizaciones de Auditor Deportivo Pro</h3>
            <p className="text-[11px] text-slate-400">
              Sistema de actualización directa desde GitHub Releases (estilo Soni3Laws)
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-[#1B2733] text-slate-400 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] uppercase text-slate-500 font-semibold">Versión Actual</div>
              <div className="text-lg font-bold text-white tabular-nums mt-0.5">
                v{info?.current_version || '1.2.0'}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] uppercase text-slate-500 font-semibold">Última en GitHub</div>
              <div className={`text-lg font-bold tabular-nums mt-0.5 ${info?.has_update ? 'text-emerald-400' : 'text-slate-200'}`}>
                {info ? `v${info.latest_version}` : '—'}
              </div>
            </div>
          </div>

          <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240] flex items-center justify-between gap-2 text-xs">
            <div className="min-w-0">
              <div className="text-[10px] uppercase text-slate-500 font-semibold">Repositorio oficial</div>
              <div className="text-[#2DD4BF] truncate font-mono text-[11px] mt-0.5">
                {info?.repo_url || 'https://github.com/Cares310/auditor-deportivo-pro'}
              </div>
            </div>
            <a
              href={info?.release_url || 'https://github.com/Cares310/auditor-deportivo-pro/releases/latest'}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-[11px] font-semibold text-slate-200 shrink-0"
            >
              Abrir Link <ExternalLink className="w-3 h-3" />
            </a>
          </div>

          {info?.error && (
            <div className="p-2.5 rounded-lg bg-amber-500/15 border border-amber-500/35 text-xs text-amber-200">
              {info.error}
            </div>
          )}

          {info && !info.error && !info.has_update && (
            <div className="p-2.5 rounded-lg bg-emerald-500/15 border border-emerald-500/35 text-xs text-emerald-200 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              Tienes la última versión disponible instalada.
            </div>
          )}

          {info?.release_notes && (
            <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240] max-h-32 overflow-y-auto text-[11px] text-slate-300 whitespace-pre-wrap">
              {info.release_notes}
            </div>
          )}

          {statusMsg && (
            <div className="p-2.5 rounded-lg bg-[#27A995]/15 border border-[#2DD4BF]/35 text-xs text-[#5EEAD4]">
              {statusMsg}
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button
              onClick={onCheck}
              disabled={checking || applying}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${checking ? 'animate-spin' : ''}`} />
              {checking ? 'Buscando…' : 'Buscar Actualizaciones'}
            </button>

            {info?.download_url && (
              <button
                onClick={() => onApply(info.download_url!)}
                disabled={applying}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer disabled:opacity-50"
              >
                <Download className="w-3.5 h-3.5" />
                {applying
                  ? 'Descargando…'
                  : `Descargar y Actualizar${info.asset_size_mb ? ` (${info.asset_size_mb} MB)` : ''}`}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
