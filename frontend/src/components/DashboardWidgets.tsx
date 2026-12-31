import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Calendar,
  Clock,
  DollarSign,
  PieChart,
  TrendingUp,
} from 'lucide-react';
import { DaySummaryResponse, MatchSummaryItem } from '../types';

interface KpiProps {
  matches: MatchSummaryItem[];
  summary: DaySummaryResponse['summary'];
}

export const KpiCardsRow: React.FC<KpiProps> = ({ matches, summary }) => {
  const total = summary.total;
  const cached = summary.en_cache;
  const reviewCount = matches.filter((m) => m.estado_emparejamiento === 'REVISAR_MATCH').length;
  const totalAlerts = summary.cambios + reviewCount;
  const qualityIndex = total > 0 ? Math.round(((summary.calidad_a + summary.calidad_b * 0.75) / total) * 1000) / 10 : 0;
  const evValues = matches.map((m) => m.mejor_ev).filter((v): v is number => v != null);
  const bestEv = evValues.length ? Math.max(...evValues) : 0;
  const ovValues = matches.map((m) => m.overround_1x2).filter((v): v is number => v != null);
  const avgOv = ovValues.length ? ovValues.reduce((a, b) => a + b, 0) / ovValues.length : 0;

  // SVG circular gauge math
  const radius = 23;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (Math.min(100, qualityIndex) / 100) * circumference;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
      {/* 1. Partidos Auditados */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-col justify-between min-h-[122px]">
        <div className="flex items-start justify-between">
          <span className="text-xs font-medium text-slate-300">Partidos Auditados</span>
          <TrendingUp className="w-4 h-4 text-[#2DD4BF]" />
        </div>
        <div className="mt-1">
          <div className="text-[28px] font-bold tracking-tight text-white tabular-nums leading-none">
            {total}
          </div>
          <div className="text-[11px] text-emerald-400 mt-1.5 tabular-nums">
            {cached} en caché · {summary.calidad_a} Calidad A
          </div>
        </div>
        <div className="mt-2.5 h-1.5 rounded-full bg-[#243240] overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#27A995] to-[#34D399]"
            style={{ width: `${total ? Math.round((cached / total) * 100) : 0}%` }}
          />
        </div>
      </div>

      {/* 2. Índice de Calidad Global (Circular SVG Gauge) */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex items-center justify-between gap-2 min-h-[122px]">
        <div className="flex flex-col justify-between h-full">
          <span className="text-xs font-medium text-slate-300 leading-snug">
            Índice de Calidad<br />de Jornada
          </span>
          <div className="text-[28px] font-bold tracking-tight text-white tabular-nums leading-none mt-2">
            {qualityIndex.toFixed(1)}%
          </div>
        </div>
        <div className="flex flex-col items-center shrink-0">
          <svg width="58" height="58" className="-rotate-90">
            <circle cx="29" cy="29" r={radius} stroke="#243240" strokeWidth="5.5" fill="none" />
            <circle
              cx="29"
              cy="29"
              r={radius}
              stroke={qualityIndex >= 70 ? '#34D399' : qualityIndex >= 45 ? '#F59E0B' : '#F43F5E'}
              strokeWidth="5.5"
              strokeLinecap="round"
              fill="none"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
            />
          </svg>
          <span className={`text-[10px] font-semibold mt-1 ${qualityIndex >= 70 ? 'text-emerald-400' : qualityIndex >= 45 ? 'text-amber-300' : 'text-rose-400'}`}>
            {qualityIndex >= 70 ? 'Óptimo' : qualityIndex >= 45 ? 'Estable' : 'Bajo'}
          </span>
        </div>
      </div>

      {/* 3. Alertas / Cambios */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-col justify-between min-h-[122px]">
        <div className="flex items-start justify-between">
          <span className="text-xs font-medium text-slate-300">Incidencias / Alertas</span>
          <AlertTriangle className="w-4 h-4 text-amber-400" />
        </div>
        <div className="mt-1">
          <div className="text-[28px] font-bold tracking-tight text-white tabular-nums leading-none">
            {totalAlerts}
          </div>
          <div className="text-[11px] mt-1.5 flex items-center gap-2 tabular-nums">
            <span className="text-rose-400 font-medium">{reviewCount} Enlace</span>
            <span className="text-amber-300 font-medium">{summary.cambios} Cambios</span>
          </div>
        </div>
      </div>

      {/* 4. Pendientes / En Curso */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-col justify-between min-h-[122px]">
        <div className="flex items-start justify-between">
          <span className="text-xs font-medium text-slate-300">En Curso / Cierre</span>
          <Clock className="w-4 h-4 text-slate-400" />
        </div>
        <div className="mt-1">
          <div className="text-[28px] font-bold tracking-tight text-white tabular-nums leading-none">
            {summary.pendientes + summary.pendientes_cierre}
          </div>
          <div className="text-[11px] text-slate-400 mt-1.5 tabular-nums">
            <span className="text-amber-300">{summary.pendientes}</span> por auditar ·{' '}
            <span className="text-sky-300">{summary.pendientes_cierre}</span> por liquidar
          </div>
        </div>
      </div>

      {/* 5. Mejor EV+ / Margen */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-col justify-between min-h-[122px]">
        <div className="flex items-start justify-between">
          <span className="text-xs font-medium text-slate-300">Mejor EV+ Detectado</span>
          <DollarSign className="w-4 h-4 text-[#2DD4BF]" />
        </div>
        <div className="mt-1">
          <div className="text-[28px] font-bold tracking-tight text-white tabular-nums leading-none">
            {bestEv >= 0 ? `+${(bestEv * 100).toFixed(1)}%` : `${(bestEv * 100).toFixed(1)}%`}
          </div>
          <div className="text-[11px] text-slate-400 mt-1.5 tabular-nums">
            Margen 1X2 medio: {(avgOv * 100).toFixed(2)}%
          </div>
        </div>
        <div className="mt-2.5 h-1.5 rounded-full bg-[#243240] overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#27A995] to-[#34D399]"
            style={{ width: `${Math.min(100, Math.max(12, Math.round((bestEv + 0.05) * 650)))}%` }}
          />
        </div>
      </div>
    </div>
  );
};

export const BreakdownBarsCard: React.FC<{ matches: MatchSummaryItem[] }> = ({ matches }) => {
  const n = matches.length || 1;
  const rows = [
    {
      label: 'Cobertura de Auditoría (LISTO)',
      pct: matches.length ? Math.round((matches.filter((m) => m.estado_auditoria !== 'PENDIENTE').length / n) * 100) : 0,
    },
    {
      label: 'Márgenes 1X2 Controlados (< 6.5%)',
      pct: matches.length ? Math.round((matches.filter((m) => (m.overround_1x2 ?? 0) < 0.065).length / n) * 100) : 0,
    },
    {
      label: 'Emparejamiento Confirmado',
      pct: matches.length ? Math.round((matches.filter((m) => m.estado_emparejamiento === 'MATCH_CONFIRMADO').length / n) * 100) : 0,
    },
    {
      label: 'Alineaciones Confirmadas',
      pct: matches.length ? Math.round((matches.filter((m) => m.estado_alineacion === 'CONFIRMADAS').length / n) * 100) : 0,
    },
    {
      label: 'Picks Congelados por Usuario',
      pct: matches.length ? Math.round((matches.filter((m) => !!m.pick_usuario).length / n) * 100) : 0,
    },
    {
      label: 'Selecciones Calidad A / B',
      pct: matches.length ? Math.round((matches.filter((m) => m.semaforo_calidad === 'CALIDAD A' || m.semaforo_calidad === 'CALIDAD B').length / n) * 100) : 0,
    },
  ];

  return (
    <div className="rounded-xl bg-[#16202A] border border-[#243240] p-5">
      <div className="flex items-center gap-2 mb-4">
        <TrendingUp className="w-4 h-4 text-[#2DD4BF]" />
        <h3 className="text-sm font-bold text-white">Desglose de Auditoría Deportiva por Indicadores</h3>
      </div>

      <div className="space-y-3.5">
        {rows.map((r) => (
          <div key={r.label} className="grid grid-cols-[190px_1fr_42px] sm:grid-cols-[240px_1fr_44px] items-center gap-3">
            <span className="text-xs text-slate-300 truncate">{r.label}</span>
            <div className="h-2.5 rounded-full bg-[#243240] overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-[#27A995] to-[#34D399] transition-all duration-500"
                style={{ width: `${r.pct}%` }}
              />
            </div>
            <span className="text-xs font-semibold text-slate-200 tabular-nums text-right">
              {r.pct}%
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};

export const AlertsWidget: React.FC<{
  matches: MatchSummaryItem[];
  onSelectMatch: (id: string) => void;
  onOpenResolve: (m: MatchSummaryItem) => void;
}> = ({ matches, onSelectMatch, onOpenResolve }) => {
  const alerts: { id: string; text: string; tag: string; severity: 'high' | 'med'; onClick: () => void }[] = [];
  matches.forEach((m) => {
    if (m.estado_emparejamiento === 'REVISAR_MATCH') {
      alerts.push({
        id: `rm-${m.id}`,
        text: `Enlace ambiguo: ${m.partido} vs ${m.operator_match_name || 'Operador'}`,
        tag: 'Prioridad',
        severity: 'high',
        onClick: () => onOpenResolve(m),
      });
    }
    if (m.cambio_detectado) {
      alerts.push({
        id: `cd-${m.id}`,
        text: `Cambio detectado en ${m.partido} (cuotas/alineación)`,
        tag: 'Revisar',
        severity: 'med',
        onClick: () => onSelectMatch(m.id),
      });
    }
    if (m.estado_partido === 'FINALIZADO' && m.pick_usuario && m.estado_liquidacion === 'PENDIENTE_CIERRE') {
      alerts.push({
        id: `lq-${m.id}`,
        text: `Listo para liquidar: ${m.partido} (${m.marcador_final || 'Final'})`,
        tag: 'Cierre',
        severity: 'med',
        onClick: () => onSelectMatch(m.id),
      });
    }
  });

  return (
    <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
      <div className="flex items-center gap-2">
        <AlertTriangle className="w-4 h-4 text-amber-400" />
        <h3 className="text-sm font-bold text-white">Alertas de Auditoría y No Conformidades</h3>
      </div>

      {alerts.length === 0 ? (
        <p className="text-xs text-slate-400 py-2">
          Sin alertas críticas activas en la jornada seleccionada.
        </p>
      ) : (
        <div className="space-y-2">
          {alerts.slice(0, 5).map((a) => (
            <button
              key={a.id}
              onClick={a.onClick}
              className="w-full text-left flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-lg bg-[#1B2733] hover:bg-[#223140] border border-[#263544] transition-colors cursor-pointer"
            >
              <span className="flex items-center gap-2 min-w-0">
                <AlertCircle
                  className={`w-4 h-4 shrink-0 ${
                    a.severity === 'high' ? 'text-rose-400' : 'text-amber-400'
                  }`}
                />
                <span className="text-xs text-slate-200 truncate">{a.text}</span>
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold shrink-0 border ${
                  a.severity === 'high'
                    ? 'bg-rose-500/15 border-rose-500/40 text-rose-300'
                    : 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                }`}
              >
                {a.tag}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export const ScheduleWidget: React.FC<{
  matches: MatchSummaryItem[];
  onSelectMatch: (id: string) => void;
}> = ({ matches, onSelectMatch }) => {
  return (
    <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
      <div className="flex items-center gap-2">
        <Calendar className="w-4 h-4 text-[#2DD4BF]" />
        <h3 className="text-sm font-bold text-white">Cronograma de Jornada</h3>
      </div>

      {matches.length === 0 ? (
        <p className="text-xs text-slate-400 py-2">Sin partidos programados para esta fecha.</p>
      ) : (
        <div className="space-y-2">
          {matches.slice(0, 6).map((m) => (
            <button
              key={m.id}
              onClick={() => onSelectMatch(m.id)}
              className="w-full text-left flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg hover:bg-[#1B2733] transition-colors cursor-pointer text-xs"
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <span className="text-[11px] font-bold text-[#2DD4BF] tabular-nums w-11 shrink-0">
                  {m.kickoff_hhmm}
                </span>
                <span className="text-slate-200 font-medium truncate">{m.partido}</span>
              </span>
              <span className="text-[10px] text-slate-400 bg-[#0F171E] border border-[#243240] px-1.5 py-0.5 rounded shrink-0">
                {m.league_tag}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export const QualityDonutCard: React.FC<{ summary: DaySummaryResponse['summary'] }> = ({ summary }) => {
  const total = summary.total || 0;
  const others = Math.max(0, total - summary.calidad_a - summary.calidad_b - summary.sin_pick);
  const segments = [
    { label: 'Calidad A', value: summary.calidad_a, color: '#34D399' },
    { label: 'Calidad B', value: summary.calidad_b, color: '#F59E0B' },
    { label: 'Sin Pick', value: summary.sin_pick, color: '#F43F5E' },
    { label: 'Revisar / Pend.', value: others, color: '#38BDF8' },
  ];

  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  return (
    <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 space-y-3">
      <div className="flex items-center gap-2">
        <PieChart className="w-4 h-4 text-[#2DD4BF]" />
        <h3 className="text-sm font-bold text-white">Distribución por Semáforo</h3>
      </div>

      <div className="flex items-center justify-between gap-4 pt-1">
        <div className="relative w-[104px] h-[104px] shrink-0">
          <svg width="104" height="104" className="-rotate-90">
            <circle cx="52" cy="52" r={radius} stroke="#243240" strokeWidth="14" fill="none" />
            {total > 0 &&
              segments.map((seg) => {
                if (seg.value === 0) return null;
                const frac = seg.value / total;
                const dash = frac * circumference;
                const curOffset = offset;
                offset += dash;
                return (
                  <circle
                    key={seg.label}
                    cx="52"
                    cy="52"
                    r={radius}
                    stroke={seg.color}
                    strokeWidth="14"
                    fill="none"
                    strokeDasharray={`${dash} ${circumference - dash}`}
                    strokeDashoffset={-curOffset}
                  />
                );
              })}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-lg font-bold text-white tabular-nums leading-none">{total}</span>
            <span className="text-[9px] text-slate-400 uppercase mt-0.5">Total</span>
          </div>
        </div>

        <div className="flex-1 space-y-2 text-xs">
          {segments.map((seg) => {
            const pct = total > 0 ? Math.round((seg.value / total) * 100) : 0;
            return (
              <div key={seg.label} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-slate-300 truncate">
                  <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: seg.color }} />
                  <span className="truncate">{seg.label}</span>
                </span>
                <span className="font-semibold text-white tabular-nums">{pct}%</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
