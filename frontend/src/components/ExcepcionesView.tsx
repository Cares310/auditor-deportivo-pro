import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink, Link2, RotateCw, ShieldAlert } from 'lucide-react';
import { ExceptionsResponse, SystemStatus } from '../types';

interface ExcepcionesViewProps {
  exceptions: ExceptionsResponse | null;
  onResolve: (id: string, sofascoreName: string, operatorName: string) => void;
  onRetryMatch: (id: string) => void;
  onOpenBrowser: () => void;
  busyId: string | null;
  systemStatus?: SystemStatus | null;
  onResumeSystem?: () => void;
}

export const ExcepcionesView: React.FC<ExcepcionesViewProps> = ({
  exceptions,
  onResolve,
  onRetryMatch,
  onOpenBrowser,
  busyId,
  systemStatus,
  onResumeSystem,
}) => {
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const isAntibot = systemStatus?.state === 'PAUSADO_ANTIBOT';
  const isAuthPause = systemStatus?.state === 'PAUSADO_AUTENTICACION';

  const antibotPanel = (isAntibot || isAuthPause) ? (
    <section className={`rounded-xl border p-5 flex flex-wrap items-center justify-between gap-3 ${
      isAuthPause
        ? 'bg-sky-500/10 border-sky-500/40'
        : 'bg-amber-500/10 border-amber-500/40'
    }`}>
      <div className="flex items-start gap-3">
        <ShieldAlert className={`w-5 h-5 shrink-0 mt-0.5 ${isAuthPause ? 'text-sky-400' : 'text-amber-400'}`} />
        <div>
          <h3 className={`text-sm font-bold ${isAuthPause ? 'text-sky-200' : 'text-amber-200'}`}>
            {isAuthPause
              ? 'PAUSADO_AUTENTICACION — Verifica tu sesión SofaScore PRO'
              : 'PAUSADO_ANTIBOT — Intervención Requerida'}
          </h3>
          <p className={`text-xs mt-0.5 ${isAuthPause ? 'text-sky-100/80' : 'text-amber-100/80'}`}>
            {systemStatus?.pause_reason ||
              (isAuthPause
                ? 'Inicia sesión en tu cuenta PRO de SofaScore en la ventana aislada antes de reanudar.'
                : 'Se detectó un reto CAPTCHA/Cloudflare o límite HTTP 429.')}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={onOpenBrowser}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-[#2DD4BF] cursor-pointer"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Resolver en Navegador
        </button>
        {onResumeSystem && (
          <button
            onClick={onResumeSystem}
            className={`px-3.5 py-2 rounded-lg text-slate-950 text-xs font-bold cursor-pointer ${
              isAuthPause ? 'bg-sky-400 hover:bg-sky-300' : 'bg-amber-500 hover:bg-amber-400'
            }`}
          >
            Reanudar lote
          </button>
        )}
      </div>
    </section>
  ) : null;

  if (!exceptions || exceptions.total === 0) {
    return (
      <div className="space-y-4">
        {antibotPanel}
        <div className="rounded-xl bg-[#16202A] border border-emerald-500/30 p-10 text-center space-y-2">
          <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
          <h3 className="text-base font-bold text-white">Sistema en Orden</h3>
          <p className="text-xs text-slate-400">
            No hay conflictos de nombres (<code>REVISAR_MATCH</code>) ni retenciones de datos pendientes.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {antibotPanel}
      {/* Subsección 1: Conflictos de Nombres */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Link2 className="w-4 h-4 text-rose-400" />
          <h3 className="text-sm font-bold text-white">
            Conflictos de Nombres (REVISAR_MATCH)
          </h3>
          <span className="px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-300 text-[10px] font-bold">
            {exceptions.name_conflicts.length}
          </span>
        </div>

        {exceptions.name_conflicts.length === 0 ? (
          <p className="text-xs text-slate-400">Sin ambigüedades léxicas pendientes.</p>
        ) : (
          <div className="space-y-2.5">
            {exceptions.name_conflicts.map((m) => {
              const opVal = inputs[m.id] ?? m.operator_match_name ?? '';
              return (
                <div
                  key={m.id}
                  className="grid grid-cols-1 md:grid-cols-[1fr_1fr_auto] gap-3 items-center p-3.5 rounded-lg bg-[#0F171E] border border-[#243240]"
                >
                  <div>
                    <div className="text-[10px] uppercase text-slate-500 font-semibold">Oficial SofaScore</div>
                    <div className="text-sm font-bold text-white mt-0.5">{m.partido}</div>
                    <div className="text-[10px] text-slate-400">{m.league_tag} · {m.kickoff_hhmm}</div>
                  </div>
                  <div>
                    <label className="text-[10px] uppercase text-slate-500 font-semibold block">
                      Nombre en Casa de Apuestas
                    </label>
                    <input
                      value={opVal}
                      onChange={(e) => setInputs({ ...inputs, [m.id]: e.target.value })}
                      className="mt-1 w-full px-3 py-1.5 rounded-lg bg-[#16202A] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
                    />
                  </div>
                  <button
                    onClick={() => onResolve(m.id, m.partido, opVal)}
                    className="px-3.5 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors cursor-pointer whitespace-nowrap"
                  >
                    Vincular y Guardar
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Subsección 2: Fallos de Datos y Retenciones */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            <h3 className="text-sm font-bold text-white">
              Fallos de Datos y Retenciones (REAUDITAR / PAUSADO_ANTIBOT)
            </h3>
          </div>
          <button
            onClick={onOpenBrowser}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer"
          >
            <ExternalLink className="w-3.5 h-3.5 text-[#2DD4BF]" />
            Resolver en Navegador
          </button>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#243240]">
          <table className="w-full text-left border-collapse text-xs min-w-[680px]">
            <thead>
              <tr className="bg-[#141D26] border-b border-[#243240] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-3">Partido</th>
                <th className="py-2.5 px-3">Código de Error</th>
                <th className="py-2.5 px-3">Detalle</th>
                <th className="py-2.5 px-3">Último Intento</th>
                <th className="py-2.5 px-3 text-right">Acción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {exceptions.data_failures.map((f) => (
                <tr key={f.id}>
                  <td className="py-2.5 px-3 font-semibold text-white">
                    {f.partido} <span className="text-[10px] text-slate-400 ml-1">{f.league_tag}</span>
                  </td>
                  <td className="py-2.5 px-3">
                    <span className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/35 text-amber-300 text-[10px] font-mono font-bold">
                      {f.error_code}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-slate-300 max-w-xs truncate">{f.detalle}</td>
                  <td className="py-2.5 px-3 text-slate-400 tabular-nums">{f.updated_at.replace('T', ' ')}</td>
                  <td className="py-2.5 px-3 text-right">
                    <button
                      disabled={busyId === f.id}
                      onClick={() => onRetryMatch(f.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#1B2733] hover:bg-[#243240] border border-[#2E4052] text-[11px] font-semibold text-slate-200 cursor-pointer disabled:opacity-40"
                    >
                      <RotateCw className={`w-3 h-3 ${busyId === f.id ? 'animate-spin' : ''}`} />
                      Reintentar
                    </button>
                  </td>
                </tr>
              ))}
              {!exceptions.data_failures.length && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    Sin fallos técnicos registrados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
