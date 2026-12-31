import React, { useEffect, useState } from 'react';
import { Calendar, Check, Copy, FileSpreadsheet, Lock } from 'lucide-react';
import { api } from '../api';
import { HistoryBalanceResponse } from '../types';
import { QualityBadge, SettlementBadge } from './Badges';
import { TeamLogo } from './MediaBadges';

interface HistorialBalanceViewProps {
  initialDate: string;
  availableDates: string[];
  onSelectMatch: (id: string) => void;
  onNotify: (msg: string, type?: 'ok' | 'info' | 'error') => void;
}

export const HistorialBalanceView: React.FC<HistorialBalanceViewProps> = ({
  initialDate,
  availableDates,
  onSelectMatch,
  onNotify,
}) => {
  const [date, setDate] = useState(initialDate);
  const [data, setData] = useState<HistoryBalanceResponse | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setDate(initialDate);
  }, [initialDate]);

  useEffect(() => {
    let active = true;
    api
      .getHistoryBalance(date)
      .then((res) => {
        if (active) setData(res);
      })
      .catch((e: any) => onNotify(e.message || 'Error cargando historial.', 'error'));
    return () => {
      active = false;
    };
  }, [date, onNotify]);

  const handleCopyTsv = async () => {
    if (!data?.tsv_text) return;
    try {
      await navigator.clipboard.writeText(data.tsv_text);
      setCopied(true);
      onNotify('Tabla TSV copiada al portapapeles (lista para pegar en Excel / Google Sheets).', 'ok');
      setTimeout(() => setCopied(false), 2500);
    } catch {
      onNotify('No se pudo acceder al portapapeles.', 'error');
    }
  };

  const b = data?.balance;

  return (
    <div className="space-y-4">
      {/* Header + Controls */}
      <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240]">
            <Calendar className="w-3.5 h-3.5 text-[#2DD4BF]" />
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              list="hist-dates"
              className="bg-transparent text-xs font-semibold text-white tabular-nums focus:outline-none"
            />
            <datalist id="hist-dates">
              {availableDates.map((d) => (
                <option key={d} value={d} />
              ))}
            </datalist>
          </div>
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-700/30 border border-slate-600/40 text-[11px] text-slate-300">
            <Lock className="w-3 h-3" /> Modo Solo Lectura
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleCopyTsv}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-100 cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-[#2DD4BF]" />}
            {copied ? 'Copiado TSV' : 'Copiar al Portapapeles (TSV)'}
          </button>
          <a
            href={api.excelDownloadUrl(date)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            Exportar a Plantilla Excel
          </a>
        </div>
      </div>

      {/* Alerta Stop-Loss Diario */}
      {b?.stop_loss_triggered && (
        <div className="rounded-lg bg-rose-500/15 border border-rose-500/45 px-4 py-2.5 text-xs text-rose-200 font-medium">
          <strong>STOP-LOSS DIARIO ALCANZADO:</strong> El balance neto ({b.net_units.toFixed(2)}u) alcanzó el límite configurado ({b.stop_loss_u?.toFixed(2)}u). Se recomienda frenar por hoy y no perseguir pérdidas.
        </div>
      )}

      {/* Balance KPI Cards */}
      {b && (
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-3.5">
          {[
            { label: 'Picks Jugados', val: b.total_picks, cls: 'text-white' },
            { label: 'Unidades Arriesgadas', val: b.units_staked.toFixed(2), cls: 'text-slate-200' },
            { label: 'Unidades Retornadas', val: b.units_returned.toFixed(2), cls: 'text-[#2DD4BF]' },
            { label: 'Balance Neto', val: `${b.net_units >= 0 ? '+' : ''}${b.net_units.toFixed(2)}`, cls: b.net_units >= 0 ? 'text-emerald-400' : 'text-rose-400' },
            { label: 'ROI Diario', val: `${b.roi_pct >= 0 ? '+' : ''}${b.roi_pct.toFixed(1)}%`, cls: b.roi_pct >= 0 ? 'text-emerald-400' : 'text-rose-400' },
            { label: 'CLV Promedio', val: `${(b.avg_clv_pct ?? 0) >= 0 ? '+' : ''}${(b.avg_clv_pct ?? 0).toFixed(2)}%`, cls: (b.avg_clv_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-amber-300' },
          ].map((k) => (
            <div key={k.label} className="rounded-xl bg-[#16202A] border border-[#243240] p-4">
              <div className="text-[11px] text-slate-400">{k.label}</div>
              <div className={`text-xl font-bold tabular-nums mt-1 ${k.cls}`}>{k.val}</div>
            </div>
          ))}
        </div>
      )}

      {/* Calibración por Mercado */}
      {data?.calibracion_mercados && (
        <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
            Calibración y Rendimiento por Mercado
          </div>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs tabular-nums">
            {data.calibracion_mercados.map((cm) => (
              <div key={cm.mercado} className="p-3 rounded-lg bg-[#0F171E] border border-[#243240]">
                <div className="text-[11px] font-semibold text-white">{cm.mercado}</div>
                <div className="mt-1 flex justify-between text-[11px] text-slate-400">
                  <span>{cm.verde}V-{cm.rojo}R ({cm.total})</span>
                  <span className={cm.net_units >= 0 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                    {cm.net_units >= 0 ? '+' : ''}{cm.net_units.toFixed(2)}u
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Strategy Split: Escalera vs Superlibre */}
      {data && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl bg-[#16202A] border border-emerald-500/30 p-4 space-y-2">
            <div className="text-xs font-bold uppercase tracking-wider text-emerald-400">
              Rendimiento Estrategia Escalera (Bloque 7)
            </div>
            <div className="flex flex-wrap gap-4 text-xs tabular-nums text-slate-300">
              <span>Total: <strong className="text-white">{data.escalera.total}</strong></span>
              <span>V/R: <strong className="text-emerald-300">{data.escalera.verde}</strong> / <strong className="text-rose-300">{data.escalera.rojo}</strong></span>
              <span>Acierto: <strong className="text-white">{data.escalera.hit_rate_pct.toFixed(1)}%</strong></span>
              <span>Neto: <strong className={data.escalera.net_units >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{data.escalera.net_units >= 0 ? '+' : ''}{data.escalera.net_units.toFixed(2)}u</strong></span>
            </div>
          </div>

          <div className="rounded-xl bg-[#16202A] border border-[#2DD4BF]/35 p-4 space-y-2">
            <div className="text-xs font-bold uppercase tracking-wider text-[#2DD4BF]">
              Rendimiento Estrategia Superlibre (Bloque 8)
            </div>
            <div className="flex flex-wrap gap-4 text-xs tabular-nums text-slate-300">
              <span>Total: <strong className="text-white">{data.superlibre.total}</strong></span>
              <span>V/R: <strong className="text-emerald-300">{data.superlibre.verde}</strong> / <strong className="text-rose-300">{data.superlibre.rojo}</strong></span>
              <span>Acierto: <strong className="text-white">{data.superlibre.hit_rate_pct.toFixed(1)}%</strong></span>
              <span>Yield: <strong className={data.superlibre.yield_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{data.superlibre.yield_pct >= 0 ? '+' : ''}{data.superlibre.yield_pct.toFixed(1)}%</strong></span>
            </div>
          </div>
        </div>
      )}

      {/* Read-only table */}
      <div className="rounded-xl border border-[#243240] bg-[#16202A] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs min-w-[740px]">
            <thead>
              <tr className="bg-[#141D26] border-b border-[#243240] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-4">Hora / Liga</th>
                <th className="py-2.5 px-4">Partido</th>
                <th className="py-2.5 px-3">Semáforo</th>
                <th className="py-2.5 px-3">Pick Congelado</th>
                <th className="py-2.5 px-3">Estrategia</th>
                <th className="py-2.5 px-3 text-right">Cuota</th>
                <th className="py-2.5 px-4 text-center">Resultado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {(data?.matches || []).map((m) => (
                <tr
                  key={m.id}
                  onClick={() => onSelectMatch(m.id)}
                  className="hover:bg-[#1B2733]/80 cursor-pointer"
                >
                  <td className="py-2.5 px-4 tabular-nums">
                    <span className="font-bold text-white">{m.kickoff_hhmm}</span>{' '}
                    <span className="text-[10px] text-slate-400 ml-1">{m.league_tag}</span>
                  </td>
                  <td className="py-2.5 px-4 font-semibold text-slate-100">
                    <span className="inline-flex items-center gap-2">
                      <TeamLogo src={m.logo_local} name={m.equipo_local} size={18} />
                      <span>{m.equipo_local}</span>
                      <span className="text-slate-500 text-[10px]">vs</span>
                      <TeamLogo src={m.logo_visita} name={m.equipo_visita} size={18} />
                      <span>{m.equipo_visita}</span>
                    </span>
                  </td>
                  <td className="py-2.5 px-3"><QualityBadge value={m.semaforo_calidad} /></td>
                  <td className="py-2.5 px-3 text-slate-300">{m.pick_usuario || '—'}</td>
                  <td className="py-2.5 px-3 text-slate-400">{m.pick_bloque || '—'}</td>
                  <td className="py-2.5 px-3 text-right font-bold text-white tabular-nums">
                    {m.pick_cuota?.toFixed(2) || m.cuota_actual?.toFixed(2) || '—'}
                  </td>
                  <td className="py-2.5 px-4 text-center"><SettlementBadge value={m.estado_liquidacion} /></td>
                </tr>
              ))}
              {!(data?.matches || []).length && (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-500">
                    Sin registros históricos para {date}.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
