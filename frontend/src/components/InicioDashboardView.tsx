import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import { DashboardAnalytics, DaySummaryResponse, MatchSummaryItem } from '../types';
import { KpiCardsRow, QualityDonutCard } from './DashboardWidgets';

interface InicioDashboardViewProps {
  selectedDate: string;
  todayDate: string;
  tomorrowDate: string;
  matches: MatchSummaryItem[];
  summary: DaySummaryResponse['summary'];
  analytics: DashboardAnalytics | null;
  onDateChange: (d: string) => void;
  onJumpTomorrowAndFetch: () => void;
  onFetchCalendar: () => void;
  onJumpToHistorial: (date: string) => void;
  onJumpToExcepciones: () => void;
  onJumpToResumen: () => void;
  onDaysChange: (days: number) => void;
}

export const InicioDashboardView: React.FC<InicioDashboardViewProps> = ({
  selectedDate,
  todayDate,
  tomorrowDate,
  matches,
  summary,
  analytics,
  onDateChange,
  onJumpTomorrowAndFetch,
  onFetchCalendar,
  onJumpToHistorial,
  onJumpToExcepciones,
  onJumpToResumen,
  onDaysChange,
}) => {
  const [windowDays, setWindowDays] = useState<7 | 30>(30);

  const formattedDate = (() => {
    try {
      const d = new Date(`${selectedDate}T12:00:00`);
      return d.toLocaleDateString('es-ES', {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      });
    } catch {
      return selectedDate;
    }
  })();

  const handleToggleDays = (d: 7 | 30) => {
    setWindowDays(d);
    onDaysChange(d);
  };

  const ld = analytics?.latest_day;
  const esc = analytics?.escalera;
  const sup = analytics?.superlibre;
  const trend = analytics?.trend || [];
  const maxTotal = Math.max(...trend.map((t) => t.total), 1);

  return (
    <div className="space-y-4">
      {/* Encabezado de Acción (Hoy) */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="text-[15px] font-semibold text-white capitalize">
            {formattedDate}
          </div>
          {summary.total === 0 ? (
            <span className="px-2.5 py-0.5 rounded-full bg-[#0F171E] border border-[#243240] text-[11px] text-slate-400">
              {selectedDate === todayDate ? 'Sin partidos cargados para hoy' : 'Sin partidos cargados'}
            </span>
          ) : (
            <span className="px-2.5 py-0.5 rounded-full bg-[#27A995]/15 border border-[#2DD4BF]/35 text-[11px] font-semibold text-[#5EEAD4]">
              {summary.en_cache} partidos en caché local
            </span>
          )}
          {selectedDate > todayDate && (
            <span className="px-2.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/40 text-[11px] font-semibold text-amber-200">
              Viendo jornada adelantada
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg bg-[#0F171E] border border-[#243240] p-0.5 text-[11px] font-semibold">
            <button
              onClick={() => onDateChange(todayDate)}
              className={`px-2.5 py-1 rounded-md cursor-pointer ${
                selectedDate === todayDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Hoy
            </button>
            <button
              onClick={() => onDateChange(tomorrowDate)}
              className={`px-2.5 py-1 rounded-md cursor-pointer ${
                selectedDate === tomorrowDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Mañana
            </button>
          </div>
          <button
            onClick={onJumpToResumen}
            className="px-3 py-1.5 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer"
          >
            Ir a Resumen del Día
          </button>
          <button
            onClick={onFetchCalendar}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors cursor-pointer"
          >
            <Calendar className="w-3.5 h-3.5" />
            Calendario / Agenda
          </button>
        </div>
      </div>

      {/* Estado Vacío Inteligente en Dashboard si Hoy = 0 partidos */}
      {summary.total === 0 && selectedDate === todayDate && (
        <div className="rounded-xl bg-[#16202A] border border-[#2DD4BF]/35 p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="text-sm font-bold text-white">
              No hay partidos de tus ligas para hoy ({formattedDate}).
            </div>
            <p className="text-xs text-slate-400">
              Pulsa el botón para cargar y adelantar la auditoría de mañana; todo quedará guardado bajo la fecha de jornada de mañana.
            </p>
          </div>
          <button
            onClick={onJumpTomorrowAndFetch}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors cursor-pointer shrink-0"
          >
            Ver cartelera de mañana ({tomorrowDate}) <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Banners de Alertas de Arrastre (Condicional) */}
      {analytics && (analytics.carry_over.prev_pending_settle > 0 || analytics.carry_over.exceptions_count > 0) && (
        <div className="flex flex-col gap-2">
          {analytics.carry_over.prev_pending_settle > 0 && (
            <div className="rounded-lg bg-amber-500/10 border border-amber-500/35 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-200">
              <span className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                Existen <strong>{analytics.carry_over.prev_pending_settle}</strong> partidos de fechas anteriores pendientes de validación.
              </span>
              <button
                onClick={() => onJumpToHistorial(selectedDate)}
                className="inline-flex items-center gap-1 text-amber-300 font-semibold hover:underline cursor-pointer"
              >
                Ir a Historial y Balance <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
          {analytics.carry_over.exceptions_count > 0 && (
            <div className="rounded-lg bg-rose-500/10 border border-rose-500/35 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-200">
              <span className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                Hay <strong>{analytics.carry_over.exceptions_count}</strong> excepción(es) pendiente(s) (<code>REVISAR_MATCH</code> o revisión de datos).
              </span>
              <button
                onClick={onJumpToExcepciones}
                className="inline-flex items-center gap-1 text-rose-300 font-semibold hover:underline cursor-pointer"
              >
                Abrir Excepciones / Revisión <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      )}

      {/* 5 SportAudit KPI Cards */}
      <KpiCardsRow matches={matches} summary={summary} />

      {/* Tarjeta de la Última Jornada */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#2DD4BF]" />
            <h3 className="text-sm font-bold text-white">Resumen de la Última Jornada</h3>
          </div>
          <button
            onClick={() => onJumpToHistorial(selectedDate)}
            className="text-xs font-semibold text-[#2DD4BF] hover:underline inline-flex items-center gap-1 cursor-pointer"
          >
            Ver jornada completa en Historial <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-center">
          <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
            <div className="text-[10px] uppercase text-slate-400 font-semibold">Partidos Auditados</div>
            <div className="text-2xl font-bold text-white tabular-nums mt-0.5">{ld?.total ?? summary.total}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
            <div className="text-[10px] uppercase text-slate-400 font-semibold">Picks Sellados</div>
            <div className="text-2xl font-bold text-[#2DD4BF] tabular-nums mt-0.5">{ld?.sealed ?? 0}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
            <div className="text-[10px] uppercase text-slate-400 font-semibold mb-1.5">Distribución Liquidación</div>
            <div className="flex flex-wrap gap-1.5 text-[10px] font-bold tabular-nums">
              <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">{ld?.verde ?? 0} VERDE</span>
              <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/35">{ld?.rojo ?? 0} ROJO</span>
              <span className="px-1.5 py-0.5 rounded bg-slate-600/30 text-slate-300 border border-slate-500/35">{ld?.nulo ?? 0} NULO</span>
              <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/35">{ld?.pendiente ?? 0} PEND.</span>
            </div>
          </div>
          <div className="p-3 rounded-lg bg-[#0F171E] border border-[#243240] text-center">
            <div className="text-[10px] uppercase text-slate-400 font-semibold">Rendimiento (% Acierto)</div>
            <div className="text-[26px] font-bold text-emerald-400 tabular-nums leading-tight mt-0.5">
              {(ld?.hit_rate_pct ?? 0).toFixed(1)}%
            </div>
          </div>
        </div>
      </div>

      {/* Dos Columnas Independientes: Escalera vs Superlibre + Semáforos */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Columna A: Bloque 7 Escalera */}
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-emerald-400">
              Bloque 7 · Estrategia Escalera
            </span>
            <div className="inline-flex rounded-md bg-[#0F171E] border border-[#243240] p-0.5 text-[10px]">
              {([7, 30] as const).map((d) => (
                <button
                  key={d}
                  onClick={() => handleToggleDays(d)}
                  className={`px-2 py-0.5 rounded font-semibold cursor-pointer ${
                    windowDays === d ? 'bg-[#27A995] text-white' : 'text-slate-400'
                  }`}
                >
                  {d}d
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] text-slate-400">Tasa de Acierto</div>
              <div className="text-xl font-bold text-white tabular-nums">{(esc?.hit_rate_pct ?? 0).toFixed(1)}%</div>
            </div>
            <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] text-slate-400">Racha Activa</div>
              <div className="text-xl font-bold text-emerald-400 tabular-nums">{esc?.active_streak ?? 0}</div>
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex justify-between text-[11px] tabular-nums">
              <span className="text-slate-400">Disciplina operativa (¿Cumplió Reglas?)</span>
              <span className="text-emerald-300 font-bold">{(esc?.rules_compliance_pct ?? 100).toFixed(1)}%</span>
            </div>
            <div className="h-2 rounded-full bg-[#243240] overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-[#27A995] to-[#34D399]"
                style={{ width: `${esc?.rules_compliance_pct ?? 100}%` }}
              />
            </div>
          </div>
        </div>

        {/* Columna B: Bloque 8 Superlibre */}
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-[#2DD4BF]">
              Bloque 8 · Estrategia Superlibre
            </span>
            <span className="text-[10px] text-slate-400">Últimos {windowDays} días</span>
          </div>
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] text-slate-400">Tasa de Acierto</div>
              <div className="text-xl font-bold text-white tabular-nums">{(sup?.hit_rate_pct ?? 0).toFixed(1)}%</div>
            </div>
            <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
              <div className="text-[10px] text-slate-400">Yield Estimado</div>
              <div className={`text-xl font-bold tabular-nums ${(sup?.yield_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {(sup?.yield_pct ?? 0) >= 0 ? '+' : ''}{(sup?.yield_pct ?? 0).toFixed(1)}%
              </div>
            </div>
          </div>
          <div className="text-[11px] text-slate-300 flex justify-between px-1 tabular-nums">
            <span>Recomendados: <strong className="text-white">{sup?.recommended ?? 0}</strong></span>
            <span>Ejecutados: <strong className="text-[#2DD4BF]">{sup?.executed ?? 0}</strong></span>
          </div>
        </div>

        {/* Micro-tabla Comparativa de Semáforos A vs B */}
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
            Comparativo Semáforos (A vs B)
          </span>
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className="text-[10px] text-slate-500 border-b border-[#243240]">
                <th className="py-1.5 text-left">Etiqueta</th>
                <th className="py-1.5 text-right">Picks</th>
                <th className="py-1.5 text-right">V-R</th>
                <th className="py-1.5 text-right">% Acierto</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {(analytics?.semaforos_cmp || [
                { calidad: 'CALIDAD A', total: summary.calidad_a, won: 0, lost: 0, hit_rate_pct: 0 },
                { calidad: 'CALIDAD B', total: summary.calidad_b, won: 0, lost: 0, hit_rate_pct: 0 },
              ]).map((row) => (
                <tr key={row.calidad}>
                  <td className="py-2.5 font-semibold">
                    <span className={row.calidad === 'CALIDAD A' ? 'text-emerald-300' : 'text-amber-300'}>
                      {row.calidad}
                    </span>
                  </td>
                  <td className="py-2.5 text-right text-white font-bold">{row.total}</td>
                  <td className="py-2.5 text-right text-slate-400">{row.won}-{row.lost}</td>
                  <td className="py-2.5 text-right text-white font-bold">{row.hit_rate_pct.toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Tendencia + Clasificación por Ligas + Donut */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Mini-gráfico de barras puras */}
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-col justify-between">
          <div className="flex items-center gap-2 mb-3">
            <TrendingUp className="w-4 h-4 text-[#2DD4BF]" />
            <h3 className="text-sm font-bold text-white">Tendencia ({windowDays} días)</h3>
          </div>
          {trend.length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">Sin datos históricos suficientes aún.</p>
          ) : (
            <div className="flex items-end gap-2 h-[110px] pt-4 px-1">
              {trend.map((t) => {
                const h = Math.max(12, Math.round((t.total / maxTotal) * 100));
                return (
                  <div
                    key={t.date}
                    title={`${t.date}: ${t.total} partidos · ${t.verde}V/${t.rojo}R (${t.hit_rate_pct}%)`}
                    className="flex-1 flex flex-col items-center gap-1 group"
                  >
                    <div
                      className="w-full rounded-t-md bg-gradient-to-t from-[#27A995] to-[#34D399] opacity-85 group-hover:opacity-100 transition-opacity"
                      style={{ height: `${h}%` }}
                    />
                    <span className="text-[9px] text-slate-500 tabular-nums">{t.date.slice(5)}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Clasificación Rápida por Ligas */}
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-2.5">
          <h3 className="text-sm font-bold text-white">Rendimiento por Competición</h3>
          <div className="space-y-2 text-xs">
            {(analytics?.top_leagues || []).map((lg) => (
              <div
                key={lg.league_tag}
                className="px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] flex items-center justify-between"
              >
                <span className="flex items-center gap-2">
                  <span className="px-1.5 py-0.5 rounded bg-[#27A995]/20 text-[#5EEAD4] text-[10px] font-bold">
                    {lg.league_tag}
                  </span>
                  <span className="text-slate-300">{lg.matches} partido(s)</span>
                </span>
                <span className={`font-bold tabular-nums ${lg.avg_ev_pct >= 0 ? 'text-emerald-400' : 'text-amber-300'}`}>
                  EV {lg.avg_ev_pct >= 0 ? '+' : ''}{lg.avg_ev_pct.toFixed(1)}%
                </span>
              </div>
            ))}
            {!(analytics?.top_leagues || []).length && (
              <p className="text-xs text-slate-500">Sin ligas evaluadas aún.</p>
            )}
          </div>
        </div>

        {/* Donut de Semáforo */}
        <QualityDonutCard summary={summary} />
      </div>
    </div>
  );
};
