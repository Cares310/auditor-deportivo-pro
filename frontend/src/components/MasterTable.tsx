import React from 'react';
import { AlertTriangle, CalendarArrowUp, ChevronRight, ClipboardList, Link2, Lock, RefreshCw, RotateCw } from 'lucide-react';
import { MatchSummaryItem } from '../types';
import { MatchStateBadge, QualityBadge, SettlementBadge } from './Badges';
import { TeamLogo } from './MediaBadges';

interface MasterTableProps {
  title?: string;
  matches: MatchSummaryItem[];
  emptyMessage: string | null;
  selectedDate?: string;
  todayDate?: string;
  tomorrowDate?: string;
  onJumpTomorrow?: () => void;
  onSelectMatch: (id: string) => void;
  onReaudit: (id: string) => void;
  onPickChange: (match: MatchSummaryItem, label: string) => void;
  onOpenResolve: (match: MatchSummaryItem) => void;
  onFetchCalendar?: () => void;
  busyId: string | null;
}

const fmtShortSpanish = (iso: string) => {
  try {
    return new Date(`${iso}T12:00:00`).toLocaleDateString('es-ES', {
      day: 'numeric',
      month: 'long',
    });
  } catch {
    return iso;
  }
};

export const MasterTable: React.FC<MasterTableProps> = ({
  title = 'Auditorías Recientes / Jornada',
  matches,
  emptyMessage,
  selectedDate,
  todayDate,
  tomorrowDate,
  onJumpTomorrow,
  onSelectMatch,
  onReaudit,
  onPickChange,
  onOpenResolve,
  onFetchCalendar,
  busyId,
}) => {
  const isToday = !!selectedDate && !!todayDate && selectedDate === todayDate;
  const isFuture = !!selectedDate && !!todayDate && selectedDate > todayDate;
  return (
    <div className="rounded-xl border border-[#243240] bg-[#16202A] overflow-hidden">
      {/* Header strip matching executive mockup */}
      <div className="px-4 py-3 border-b border-[#243240] flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ClipboardList className="w-4 h-4 text-[#2DD4BF]" />
          <h3 className="text-sm font-bold text-white">{title}</h3>
          <span className="px-2 py-0.5 rounded-full bg-[#0F171E] border border-[#243240] text-[10px] font-semibold text-slate-400 tabular-nums">
            {matches.length}
          </span>
          {selectedDate && (
            <span
              className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
                isFuture
                  ? 'bg-amber-500/15 border-amber-400/40 text-amber-200'
                  : 'bg-[#27A995]/15 border-[#2DD4BF]/35 text-[#5EEAD4]'
              }`}
            >
              {isFuture
                ? `Viendo jornada: ${selectedDate} (Adelantada)`
                : `Jornada: ${selectedDate}`}
            </span>
          )}
        </div>

        {onFetchCalendar && (
          <button
            onClick={onFetchCalendar}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-[11px] font-medium text-slate-200 transition-colors cursor-pointer"
          >
            <RefreshCw className="w-3 h-3 text-[#2DD4BF]" />
            Actualizar Agenda
          </button>
        )}
      </div>

      {!matches.length ? (
        <div className="p-10 text-center space-y-3">
          {isToday && tomorrowDate && onJumpTomorrow ? (
            <>
              <p className="text-sm font-semibold text-slate-200">
                No hay partidos de tus ligas para hoy ({fmtShortSpanish(selectedDate!)}).
              </p>
              <p className="text-xs text-slate-400">
                Puedes adelantar la auditoría consultando la cartelera y cuotas disponibles de mañana.
              </p>
              <button
                onClick={onJumpTomorrow}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors cursor-pointer shadow-sm"
              >
                <CalendarArrowUp className="w-4 h-4" />
                Ver cartelera de mañana ({fmtShortSpanish(tomorrowDate)})
              </button>
            </>
          ) : (
            <>
              <p className="text-sm font-medium text-slate-300">
                {emptyMessage || 'Sin eventos para las ligas seleccionadas'}
              </p>
              <p className="text-xs text-slate-500">
                Pulsa &ldquo;Calendario / Agenda&rdquo; para descargar los partidos reales o &ldquo;+ Nueva Auditoría&rdquo;.
              </p>
            </>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[820px]">
            <thead>
              <tr className="border-b border-[#243240] bg-[#141D26] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-4">Hora / Liga</th>
                <th className="py-2.5 px-4">Encuentro</th>
                <th className="py-2.5 px-3">Estado</th>
                <th className="py-2.5 px-3">Semáforo</th>
                <th className="py-2.5 px-3">Alertas</th>
                <th className="py-2.5 px-3">Selector de Pick</th>
                <th className="py-2.5 px-3">Liquidación</th>
                <th className="py-2.5 px-4 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {matches.map((m) => {
                const isLive = m.estado_partido === 'EN VIVO';
                const isFinished = m.estado_partido === 'FINALIZADO';
                const blockReaudit = isLive || isFinished;
                const needsResolve = m.estado_emparejamiento === 'REVISAR_MATCH';
                const pickLocked = blockReaudit || !!m.pick_usuario;
                return (
                  <tr
                    key={m.id}
                    onClick={() => onSelectMatch(m.id)}
                    className="hover:bg-[#1B2733]/80 transition-colors cursor-pointer group"
                  >
                    <td className="py-3 px-4 whitespace-nowrap">
                      <div className="text-xs font-bold text-white tabular-nums">{m.kickoff_hhmm}</div>
                      <div className="mt-0.5 inline-flex items-center px-1.5 py-0.2 rounded bg-[#0F171E] border border-[#243240] text-[10px] font-semibold text-slate-400">
                        {m.league_tag}
                      </div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2 flex-wrap">
                        <TeamLogo src={m.logo_local} name={m.equipo_local} size={20} />
                        <span className="text-[13px] font-semibold text-slate-100 group-hover:text-[#2DD4BF] transition-colors">
                          {m.equipo_local}
                        </span>
                        <span className="text-[11px] text-slate-500">vs</span>
                        <TeamLogo src={m.logo_visita} name={m.equipo_visita} size={20} />
                        <span className="text-[13px] font-semibold text-slate-100 group-hover:text-[#2DD4BF] transition-colors">
                          {m.equipo_visita}
                        </span>
                        {m.marcador_final && (
                          <span className="px-1.5 py-0.5 rounded bg-[#0F171E] border border-[#243240] text-[11px] font-bold text-white tabular-nums">
                            {m.marcador_final}
                          </span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400 tabular-nums">
                        {m.logo_liga && <TeamLogo src={m.logo_liga} name={m.liga} size={14} />}
                        <span>{m.liga}</span>
                        {m.overround_1x2 != null && (
                          <span>· Margen {(m.overround_1x2 * 100).toFixed(2)}%</span>
                        )}
                        {m.mejor_ev != null && (
                          <span className={m.mejor_ev >= 0 ? 'text-emerald-400 font-medium' : 'text-amber-400'}>
                            · EV {m.mejor_ev >= 0 ? '+' : ''}{(m.mejor_ev * 100).toFixed(2)}%
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-3 whitespace-nowrap">
                      <MatchStateBadge value={m.estado_partido} />
                      <div className="mt-1 text-[10px] text-slate-500">
                        Alin.: {m.estado_alineacion}
                      </div>
                    </td>

                    <td className="py-3 px-3 whitespace-nowrap">
                      <QualityBadge value={m.semaforo_calidad} />
                    </td>

                    <td className="py-3 px-3 whitespace-nowrap">
                      <div className="flex flex-col gap-1 items-start">
                        {m.cambio_detectado && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/40 text-amber-200 text-[10px] font-semibold">
                            <AlertTriangle className="w-3 h-3 text-amber-400" />
                            CAMBIO
                          </span>
                        )}
                        {needsResolve && (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              onOpenResolve(m);
                            }}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-500/15 hover:bg-rose-500/25 border border-rose-400/40 text-rose-200 text-[10px] font-semibold cursor-pointer"
                          >
                            <Link2 className="w-3 h-3" />
                            REVISAR_MATCH
                          </button>
                        )}
                        {!m.cambio_detectado && !needsResolve && (
                          <span className="text-[11px] text-slate-500">—</span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-3" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center gap-1.5">
                        <select
                          value={m.pick_usuario || ''}
                          disabled={pickLocked}
                          onChange={(e) => onPickChange(m, e.target.value)}
                          title={m.pick_usuario ? 'Pick congelado para integridad de auditoría' : 'Seleccionar pick'}
                          className="w-[185px] px-2 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-[11px] text-slate-100 focus:outline-none focus:border-[#2DD4BF] disabled:opacity-60"
                        >
                          <option value="">Seleccionar pick…</option>
                          {m.available_picks.map((p) => (
                            <option key={p.key + p.label} value={p.label} className="bg-[#141D26]">
                              {p.label} {p.ev != null ? `(EV ${p.ev >= 0 ? '+' : ''}${(p.ev * 100).toFixed(1)}%)` : ''}
                            </option>
                          ))}
                        </select>
                        {m.pick_usuario && (
                          <span title="Pick congelado por el usuario">
                            <Lock className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-3 whitespace-nowrap">
                      <SettlementBadge value={m.estado_liquidacion} />
                    </td>

                    <td className="py-3 px-4 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1">
                        <button
                          disabled={blockReaudit || busyId === m.id}
                          onClick={() => onReaudit(m.id)}
                          title={
                            isLive
                              ? 'Desactivado: Partido en juego'
                              : isFinished
                              ? 'Desactivado: Partido finalizado'
                              : 'Re-auditar este partido'
                          }
                          className="p-1.5 rounded-lg hover:bg-[#243240] text-slate-300 hover:text-[#2DD4BF] transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                        >
                          <RotateCw className={`w-3.5 h-3.5 ${busyId === m.id ? 'animate-spin' : ''}`} />
                        </button>
                        <button
                          onClick={() => onSelectMatch(m.id)}
                          className="p-1.5 rounded-lg hover:bg-[#243240] text-slate-400 hover:text-white cursor-pointer"
                          title="Abrir ficha de 8 bloques"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
