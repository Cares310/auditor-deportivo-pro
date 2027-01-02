import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  CloudRain,
  Download,
  ExternalLink,
  Lock,
  Radar,
  RotateCw,
  ShieldAlert,
  ShieldCheck,
  UserX,
  Zap,
} from 'lucide-react';
import { MatchDetail, OddsUpdatePayload } from '../types';
import { MarginPill, MatchStateBadge, QualityBadge, SettlementBadge } from './Badges';
import { DiffHistoryPanel } from './DiffHistoryPanel';
import { PlayerAvatar, TeamLogo } from './MediaBadges';
import { PoissonHeatmap } from './PoissonHeatmap';
import { sanitizeDisplayText } from '../utils/sanitize';

interface MatchDetailViewProps {
  match: MatchDetail;
  onBack: () => void;
  onReaudit: (id: string) => void;
  onPickChange: (label: string, cuota: number | null, bloque: string) => void;
  onAckChange: (id: string) => void;
  onScanRadar: (id: string) => void;
  onApplyRadarVeto: (id: string, vetoTipo: string, motivo: string) => void;
  onUpdateOdds: (id: string, payload: OddsUpdatePayload) => void;
  radarBusy: boolean;
  busy: boolean;
}

const FormDot: React.FC<{ r: string }> = ({ r }) => {
  const up = r.toUpperCase();
  const isW = up === 'V' || up === 'W';
  const cls = isW
    ? 'bg-emerald-500 text-slate-950'
    : up === 'E'
    ? 'bg-slate-500 text-white'
    : 'bg-rose-500 text-white';
  return (
    <span className={`w-5 h-5 rounded-full inline-flex items-center justify-center text-[10px] font-black ${cls}`}>
      {up}
    </span>
  );
};

export const MatchDetailView: React.FC<MatchDetailViewProps> = ({
  match,
  onBack,
  onReaudit,
  onPickChange,
  onAckChange,
  onScanRadar,
  onApplyRadarVeto,
  onUpdateOdds,
  radarBusy,
  busy,
}) => {
  const [showNoise, setShowNoise] = useState(false);
  const [showOddsEdit, setShowOddsEdit] = useState(false);
  const r8 = match.report.reporte_8_bloques;
  const tbSnap = match.report.input_snapshot?.triunfobet || {};
  const [o1, setO1] = useState(String(tbSnap['1x2']?.['1'] || tbSnap.odds_1x2?.['1'] || ''));
  const [oX, setOX] = useState(String(tbSnap['1x2']?.X || tbSnap.odds_1x2?.X || ''));
  const [o2, setO2] = useState(String(tbSnap['1x2']?.['2'] || tbSnap.odds_1x2?.['2'] || ''));
  const [bSi, setBSi] = useState(String(tbSnap.btts?.Si || tbSnap.btts?.['Sí'] || ''));
  const [bNo, setBNo] = useState(String(tbSnap.btts?.No || ''));
  const [ov25, setOv25] = useState(String(tbSnap.goles_ou?.['2.5']?.[0] || ''));
  const [un25, setUn25] = useState(String(tbSnap.goles_ou?.['2.5']?.[1] || ''));
  const b1 = r8.bloque_1_legibilidad;
  const b2 = r8.bloque_2_contexto;
  const b3 = r8.bloque_3_coherencia;
  const b4 = r8.bloque_4_margenes;
  const b5 = r8.bloque_5_comparativa;
  const b6 = r8.bloque_6_veredicto;
  const b7 = r8.bloque_7_escalera;
  const b8 = r8.bloque_8_superlibre;
  const ia = match.report.input_snapshot?.sofascore_ia || {};
  const p1x2 = ia.prob_1x2 || { '1': 0.34, X: 0.33, '2': 0.33 };
  const isLive = match.estado_partido === 'EN VIVO';
  const isFinished = match.estado_partido === 'FINALIZADO';
  const blockReaudit = isLive || isFinished;

  return (
    <div className="space-y-4">
      {/* Navigation bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Volver a Tabla Maestra
        </button>

        <div className="flex flex-wrap items-center gap-2">
          {match.cambio_detectado && (
            <button
              onClick={() => onAckChange(match.id)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400/50 text-xs font-semibold text-amber-200 cursor-pointer"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              Marcar cambio revisado
            </button>
          )}
          <button
            disabled={blockReaudit || busy}
            onClick={() => setShowOddsEdit((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-[#2DD4BF] cursor-pointer disabled:opacity-40"
          >
            {showOddsEdit ? 'Cerrar Cuotas' : 'Ajustar Cuotas (Casa Final)'}
          </button>
          <a
            href={`/api/matches/${encodeURIComponent(match.id)}/export-pdf`}
            download
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-[#2DD4BF]" />
            Exportar PDF
          </a>
          <button
            disabled={blockReaudit || busy}
            onClick={() => onReaudit(match.id)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] text-xs font-semibold text-white cursor-pointer disabled:opacity-40"
          >
            <RotateCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
            Re-auditar partido
          </button>
        </div>
      </div>

      {showOddsEdit && (
        <div className="rounded-xl border border-[#2DD4BF]/40 bg-[#16202A] p-4 space-y-3">
          <div className="text-xs font-bold text-[#2DD4BF]">
            Ajustar Cuotas de Referencia / Casa Final (recalcula los 8 Bloques + Diff)
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 text-xs">
            {[
              { label: 'Cuota 1', val: o1, set: setO1 },
              { label: 'Cuota X', val: oX, set: setOX },
              { label: 'Cuota 2', val: o2, set: setO2 },
              { label: 'BTTS Sí', val: bSi, set: setBSi },
              { label: 'BTTS No', val: bNo, set: setBNo },
              { label: 'Over 2.5', val: ov25, set: setOv25 },
              { label: 'Under 2.5', val: un25, set: setUn25 },
            ].map((f) => (
              <label key={f.label} className="block">
                <span className="text-[10px] text-slate-400 uppercase">{f.label}</span>
                <input
                  value={f.val}
                  onChange={(e) => f.set(e.target.value)}
                  placeholder="ej. 1.85"
                  className="mt-1 w-full px-2.5 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
                />
              </label>
            ))}
          </div>
          <div className="flex justify-end gap-2">
            <button
              onClick={() => setShowOddsEdit(false)}
              className="px-3 py-1.5 rounded-lg bg-[#0F171E] text-xs text-slate-300 cursor-pointer"
            >
              Cancelar
            </button>
            <button
              onClick={() => {
                const payload: OddsUpdatePayload = {
                  fuente: 'SofaScore PRO',
                  odds_1x2: { '1': Number(o1), X: Number(oX), '2': Number(o2) },
                };
                if (Number(bSi) > 1 && Number(bNo) > 1) {
                  payload.btts = { Si: Number(bSi), No: Number(bNo) };
                }
                if (Number(ov25) > 1 && Number(un25) > 1) {
                  payload.goles_ou = { '2.5': [Number(ov25), Number(un25)] };
                }
                onUpdateOdds(match.id, payload);
                setShowOddsEdit(false);
              }}
              className="px-3.5 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer"
            >
              Guardar y Recalcular
            </button>
          </div>
        </div>
      )}

      {/* Sofascore Pro Hero Header */}
      <section className="rounded-xl border border-[#243240] bg-gradient-to-br from-[#182430] via-[#16202A] to-[#0F171E] p-5 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2">
            {match.logo_liga && <TeamLogo src={match.logo_liga} name={b1.liga} size={18} />}
            <span className="px-2 py-0.5 rounded bg-white/[0.06] border border-white/10 text-[10px] font-bold text-slate-300">
              {b1.league_tag}
            </span>
            <span className="text-xs text-slate-400">{b1.liga} · {match.kickoff_hhmm}</span>
            <MatchStateBadge value={match.estado_partido} />
            <SettlementBadge
              value={
                match.estado_liquidacion === 'VERDE' ||
                match.estado_liquidacion === 'ROJO' ||
                match.estado_liquidacion === 'NULO'
                  ? match.estado_liquidacion
                  : match.estado_auditoria === 'LISTO_PARA_SELLAR' ||
                    match.estado_auditoria === 'SIN_CAMBIOS'
                  ? match.estado_auditoria
                  : match.estado_liquidacion
              }
            />
          </div>
          <div className="flex items-center gap-2">
            <QualityBadge value={match.semaforo_calidad} />
            {match.pick_usuario && (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/40 text-[11px] font-semibold text-emerald-300">
                <Lock className="w-3 h-3" /> {match.pick_usuario}
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
          <div className="flex flex-col items-center lg:items-end gap-2">
            <TeamLogo src={match.logo_local} name={match.equipo_local} size={58} />
            <div className="text-center lg:text-right">
              <div className="text-xl font-black text-white tracking-tight">{match.equipo_local}</div>
              <div className="text-[11px] text-slate-400 mt-0.5">Local · Racha {b2.racha_local.ultimos_10}</div>
            </div>
          </div>

          <div className="text-center space-y-2">
            <div className="text-3xl font-black tracking-wider text-white tabular-nums">
              {match.marcador_final ? match.marcador_final : 'VS'}
            </div>
            {/* 1X2 Probability Bar (Sofascore style) */}
            <div>
              <div className="flex justify-between text-[11px] font-bold tabular-nums mb-1 px-0.5">
                <span className="text-[#5EEAD4]">1 · {((p1x2['1'] || 0) * 100).toFixed(0)}%</span>
                <span className="text-slate-300">X · {((p1x2['X'] || 0) * 100).toFixed(0)}%</span>
                <span className="text-emerald-300">2 · {((p1x2['2'] || 0) * 100).toFixed(0)}%</span>
              </div>
              <div className="h-2.5 rounded-full overflow-hidden flex bg-slate-800">
                <div className="bg-[#27A995]" style={{ width: `${(p1x2['1'] || 0) * 100}%` }} />
                <div className="bg-slate-400" style={{ width: `${(p1x2['X'] || 0) * 100}%` }} />
                <div className="bg-emerald-500" style={{ width: `${(p1x2['2'] || 0) * 100}%` }} />
              </div>
              <div className="text-[10px] text-slate-500 mt-1">Probabilidad de victoria SofaScore IA / Modelo</div>
            </div>
          </div>

          <div className="flex flex-col items-center lg:items-start gap-2">
            <TeamLogo src={match.logo_visita} name={match.equipo_visita} size={58} />
            <div className="text-center lg:text-left">
              <div className="text-xl font-black text-white tracking-tight">{match.equipo_visita}</div>
              <div className="text-[11px] text-slate-400 mt-0.5">Visita · Racha {b2.racha_visita.ultimos_10}</div>
            </div>
          </div>
        </div>

        {ia.resumen_ia && (
          <p className="mt-4 pt-3 border-t border-[#243240] text-xs text-slate-300 leading-relaxed">
            <span className="text-[#27A995] font-semibold mr-1.5">Previsión IA:</span>
            {sanitizeDisplayText(ia.resumen_ia)}
          </p>
        )}
      </section>

      {/* BLOQUES 6, 7 Y 8 DESTACADOS (Veredicto & Decisión Operativa) */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Bloque 6 */}
        <div className="rounded-xl border border-[#243240] bg-[#16202A] p-4 flex flex-col justify-between gap-3">
          <div>
            <div className="flex items-center justify-between gap-2 mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#2DD4BF]">
                Bloque 6 · Veredicto Consolidado
              </span>
              <QualityBadge value={b6.etiqueta_bloque_6 || b6.etiqueta_auditoria} />
            </div>
            <div className="space-y-2 text-xs">
              {b6.lineup_verdict_badge && (
                <div
                  className={`px-2.5 py-1.5 rounded-lg border text-[10px] font-bold tracking-wide ${
                    b6.lineup_verdict_badge === 'CONFIRMADO CON ONCE TITULAR'
                      ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                      : 'bg-rose-500/15 border-rose-500/40 text-rose-200'
                  }`}
                >
                  {b6.lineup_verdict_badge}
                </div>
              )}
              {b6.justificacion_logica && (
                <div className="p-2.5 rounded-lg bg-[#27A995]/10 border border-[#2DD4BF]/30">
                  <div className="text-[10px] text-[#5EEAD4] font-bold uppercase">Resumen Ejecutivo</div>
                  <div className="text-slate-200 mt-0.5 leading-relaxed">{sanitizeDisplayText(b6.justificacion_logica)}</div>
                </div>
              )}
              <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
                <div className="text-[10px] text-emerald-400 font-bold uppercase">La buena (sin concesión)</div>
                <div className="text-slate-100 font-semibold mt-0.5 leading-relaxed">{sanitizeDisplayText(b6.la_buena)}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
                <div className="text-[10px] text-amber-400 font-bold uppercase">La menos mala (concesión / escalera)</div>
                <div className="text-slate-200 mt-0.5 leading-relaxed">{sanitizeDisplayText(b6.la_menos_mala)}</div>
              </div>
              {b6.dinero_real && (
                <div className="p-2.5 rounded-lg bg-[#0F171E] border border-[#243240]">
                  <div className="text-[10px] text-[#5EEAD4] font-bold uppercase">Dinero real</div>
                  <div className="text-slate-200 mt-0.5 leading-relaxed">{sanitizeDisplayText(b6.dinero_real)}</div>
                </div>
              )}
            </div>
          </div>
          <div className="text-[11px] text-slate-400 flex flex-wrap items-center justify-between gap-2 border-t border-[#243240] pt-2">
            <span>Bankroll prueba: <strong className="text-white">{b6.bankroll_prueba}</strong></span>
            {b6.stake_kelly_sugerido?.recomendado && (
              <span className="text-[#5EEAD4] font-semibold tabular-nums">
                Kelly 1/4: {b6.stake_kelly_sugerido.pct_banca.toFixed(2)}%
              </span>
            )}
            {b6.bet_builder.activo && (
              <span className={b6.bet_builder.veto ? 'text-rose-400 font-bold' : 'text-emerald-400 font-semibold'}>
                {b6.bet_builder.veto ? 'BB VETADO' : 'BB OK'}
              </span>
            )}
          </div>
        </div>

        {/* Bloque 7 */}
        <div className="rounded-xl border border-emerald-500/30 bg-[#16202A] p-4 flex flex-col justify-between gap-3">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                Bloque 7 · Escalera (Prueba 7 días)
              </span>
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                b7.cumplio_reglas_excel === 'SÍ'
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : b7.cumplio_reglas_excel === 'NO'
                  ? 'bg-rose-500/20 text-rose-300'
                  : 'bg-slate-700 text-slate-300'
              }`}>
                ¿Cumplió Reglas? {b7.cumplio_reglas_excel}
              </span>
            </div>
            <div className="text-sm font-bold text-white mb-1">{b7.pick_b7 || b7.decision}</div>
            {b7.motivo_tecnico && (
              <p className="text-[11px] text-slate-300 leading-relaxed mb-2">{sanitizeDisplayText(b7.motivo_tecnico)}</p>
            )}
            <div className="text-[11px] text-slate-400 space-y-1">
              <div>• Cuota unitaria: <strong className="text-slate-200">{b7.piso_cuota.toFixed(2)} – {(b7.techo_cuota_unitaria ?? 1.60).toFixed(2)}</strong></div>
              <div>• Combinadas: <strong className="text-slate-200">{b7.rango_combinado}</strong></div>
              <div>• Armado máx.: <strong className="text-slate-200">{b7.max_selecciones} selecciones / {b7.max_bet_builders} combinada</strong></div>
            </div>
          </div>
          {b7.seleccion && (
            <button
              disabled={isLive}
              onClick={() =>
                onPickChange(b7.seleccion!.label, b7.seleccion!.cuota, 'Bloque 7 (Escalera)')
              }
              className="w-full py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-xs font-bold text-emerald-300 transition-colors cursor-pointer disabled:opacity-40"
            >
              Congelar Pick (Bloque 7)
            </button>
          )}
        </div>

        {/* Bloque 8 */}
        <div className="rounded-xl border border-[#2DD4BF]/35 bg-[#16202A] p-4 flex flex-col justify-between gap-3">
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#2DD4BF]">
                Bloque 8 · Superlibre
              </span>
              <span className="px-2 py-0.5 rounded bg-[#27A995]/15 text-[#5EEAD4] text-[10px] font-bold">
                {b8.tipo_excel}
              </span>
            </div>
            <div className={`text-sm font-bold mb-2 ${b8.pick_b8 === 'SIN VALOR OPERATIVO' ? 'text-rose-300' : 'text-white'}`}>
              {b8.pick_b8 || b8.decision}
            </div>
            <p className="text-[11px] text-slate-300 leading-relaxed">{sanitizeDisplayText(b8.motivo)}</p>
            {b8.alternativa_secundaria && (
              <div className="mt-2 text-[11px] text-[#5EEAD4]">
                Alt. secundaria: <strong>{b8.alternativa_secundaria}</strong>
              </div>
            )}
          </div>
          {b8.seleccion && (
            <button
              disabled={isLive}
              onClick={() =>
                onPickChange(b8.seleccion!.label, b8.seleccion!.cuota, 'Bloque 8 (Superlibre)')
              }
              className="w-full py-1.5 rounded-lg bg-[#27A995]/20 hover:bg-[#27A995]/30 border border-[#2DD4BF]/40 text-xs font-bold text-[#5EEAD4] transition-colors cursor-pointer disabled:opacity-40"
            >
              Congelar Pick (Bloque 8)
            </button>
          )}
        </div>
      </section>

      {/* BLOQUES 1, 3 y 4: Legibilidad, Coherencia y Márgenes */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Bloque 1 */}
        <div className="rounded-xl border border-[#243240] bg-[#16202A] p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            {b1.titulo}
          </div>
          <div className="text-xs space-y-1.5 text-slate-300">
            <div className="flex justify-between">
              <span className="text-slate-400">Fuente cuotas:</span>
              <span className={b1.fuente_autenticada ? 'text-emerald-300 font-bold' : 'text-rose-300 font-bold'}>
                {b1.fuente_cuotas} {b1.fuente_autenticada ? '✓' : '⚠'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Cuotas 1X2 completas:</span>
              <span>{b1.cuotas_1x2_completas ? 'Sí' : 'No'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Alineaciones:</span>
              <span className="font-semibold text-[#5EEAD4]">{b1.estado_alineacion}</span>
            </div>
            <div className="flex items-center justify-between pt-1 border-t border-[#243240]">
              <span className="inline-flex items-center gap-1 text-slate-400">
                <CloudRain className="w-3.5 h-3.5" /> Clima:
              </span>
              <span className={b1.clima.adverso ? 'text-amber-300 font-semibold' : 'text-slate-200'}>
                {b1.clima.condicion} {b1.clima.temperatura_c != null ? `· ${b1.clima.temperatura_c}°C` : ''}
              </span>
            </div>
          </div>
        </div>

        {/* Bloque 3 */}
        <div className="rounded-xl border border-[#243240] bg-[#16202A] p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <Zap className="w-4 h-4 text-amber-400" />
            {b3.titulo}
          </div>
          <div className="text-xs flex justify-between text-slate-300">
            <span className="text-slate-400">Suma Prob. IA 1X2:</span>
            <span className={`font-bold tabular-nums ${b3.alerta_ia ? 'text-rose-400' : 'text-emerald-300'}`}>
              {(b3.suma_prob_ia_1x2 * 100).toFixed(2)}%
            </span>
          </div>
          <ul className="space-y-1 text-[11px] text-slate-300">
            {b3.alertas.map((a, idx) => (
              <li key={idx} className="flex items-start gap-1.5">
                {b3.alerta_ia || b3.divergencia_modelos ? (
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                ) : (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                )}
                <span>{sanitizeDisplayText(a)}</span>
              </li>
            ))}
          </ul>
          <div className="pt-1 border-t border-[#243240] flex justify-between text-[11px] text-slate-400">
            <span>Tarjetas IA: <strong className="text-slate-200">{b3.estimados_ia.tarjetas_amarillas ?? 'N/D'}</strong></span>
            <span>
              Córners IA:{' '}
              <strong className="text-slate-200">
                {b3.estimados_ia.corners_totales != null
                  ? Number.isInteger(b3.estimados_ia.corners_totales)
                    ? b3.estimados_ia.corners_totales
                    : b3.estimados_ia.corners_totales.toFixed(1)
                  : 'N/D'}
              </strong>
            </span>
          </div>
        </div>

        {/* Bloque 4 */}
        <div className="rounded-xl border border-[#243240] bg-[#16202A] p-4 space-y-2.5">
          <div className="text-xs font-bold text-white">{b4.titulo}</div>
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Mercado 1X2</span>
              <MarginPill pct={b4['1x2'].overround} estado={b4['1x2'].clasificacion} />
            </div>
            {b4.btts.overround > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-slate-400">BTTS</span>
                <MarginPill pct={b4.btts.overround} estado={b4.btts.clasificacion} />
              </div>
            )}
            {Object.entries(b4.goles_ou).map(([line, info]) => (
              <div key={line} className="flex items-center justify-between">
                <span className="text-slate-400">Goles O/U {line}</span>
                <MarginPill pct={info.overround} estado={info.clasificacion} />
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* BLOQUE 5: Poisson Heatmap + Tabla Comparativa + Barras Temporada */}
      <section className="rounded-xl border border-[#243240] bg-[#16202A] p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">{b5.titulo}</h3>
          <span className="text-[11px] text-slate-400">
            {b5.poisson_split ? 'Capa Global y Capa Sede diferenciadas' : 'Capa Sede: N/D (usando Global)'}
          </span>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <PoissonHeatmap
            globalLayer={b5.poisson_global}
            splitLayer={b5.poisson_split}
            homeName={match.equipo_local}
            awayName={match.equipo_visita}
          />

          {/* Season comparison bars (Sofascore style) */}
          <div className="rounded-xl border border-[#243240] bg-[#0F171E] p-4">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200 mb-3">
              Estadísticas de la Temporada ({match.equipo_local} vs {match.equipo_visita})
            </h4>
            {b5.season_comparison?.length ? (
              <div className="space-y-3">
                {b5.season_comparison.map((row) => {
                  const total = row.local + row.visita || 1;
                  const lp = (row.local / total) * 100;
                  return (
                    <div key={row.metric} className="space-y-1">
                      <div className="flex justify-between text-xs tabular-nums">
                        <span className="font-bold text-[#5EEAD4]">{row.local}{row.unit || ''}</span>
                        <span className="text-slate-400 text-[11px]">{row.metric}</span>
                        <span className="font-bold text-emerald-300">{row.visita}{row.unit || ''}</span>
                      </div>
                      <div className="h-1.5 rounded-full overflow-hidden flex bg-slate-800 gap-0.5">
                        <div className="bg-[#27A995] rounded-l-full" style={{ width: `${lp}%` }} />
                        <div className="bg-emerald-500 rounded-r-full flex-1" />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-slate-500">Sin comparativa detallada cargada para este encuentro.</p>
            )}
          </div>
        </div>

        {/* Full Comparison Table */}
        <div className="overflow-x-auto rounded-xl border border-[#243240]">
          <table className="w-full text-left border-collapse min-w-[780px] text-xs tabular-nums">
            <thead>
              <tr className="bg-[#0F171E] border-b border-[#243240] text-[10px] font-bold uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-3">Mercado</th>
                <th className="py-2.5 px-3 text-right">Cuota Real</th>
                <th className="py-2.5 px-3 text-right">Prob. IA</th>
                <th className="py-2.5 px-3 text-right">Poisson Glob.</th>
                <th className="py-2.5 px-3 text-right">Poisson Sede</th>
                <th className="py-2.5 px-3 text-right">No-Vig</th>
                <th className="py-2.5 px-3 text-right">EV vs IA</th>
                <th className="py-2.5 px-3 text-center">Escalera</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {b5.filas.map((row) => (
                <tr key={row.key} className="hover:bg-[#1B2733]/50">
                  <td className="py-2 px-3 font-semibold text-slate-100">{row.mercado}</td>
                  <td className="py-2 px-3 text-right font-bold text-white">{row.cuota_real.toFixed(2)}</td>
                  <td className="py-2 px-3 text-right text-[#5EEAD4]">
                    {row.prob_ia != null ? `${(row.prob_ia * 100).toFixed(1)}%` : '—'}
                  </td>
                  <td className="py-2 px-3 text-right text-slate-300">
                    {row.poisson_global != null ? `${(row.poisson_global * 100).toFixed(1)}%` : '—'}
                  </td>
                  <td className="py-2 px-3 text-right text-slate-300">
                    {row.poisson_split != null ? `${(row.poisson_split * 100).toFixed(1)}%` : (
                      <span className="text-[10px] text-slate-500">N/D (usando Global)</span>
                    )}
                  </td>
                  <td className="py-2 px-3 text-right text-slate-300">
                    {row.prob_novig != null ? `${(row.prob_novig * 100).toFixed(1)}%` : '—'}
                  </td>
                  <td
                    className={`py-2 px-3 text-right font-bold ${
                      row.ev_ia == null
                        ? 'text-slate-500'
                        : row.ev_ia >= 0
                        ? 'text-emerald-400'
                        : row.ev_ia >= -0.08
                        ? 'text-amber-300'
                        : 'text-rose-400'
                    }`}
                  >
                    {row.ev_ia != null ? `${row.ev_ia >= 0 ? '+' : ''}${(row.ev_ia * 100).toFixed(2)}%` : '—'}
                  </td>
                  <td className="py-2 px-3 text-center">
                    <span className="px-2 py-0.5 rounded bg-white/[0.04] border border-white/10 text-[10px] text-slate-300">
                      {row.clasificacion_escalera}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* BLOQUE 2: Contexto Deportivo (Tabla, Forma, H2H, Bajas, Árbitro) */}
      <section className="rounded-xl border border-[#243240] bg-[#16202A] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">{b2.titulo}</h3>
          {b2.h2h_descartados_5y > 0 && (
            <span className="text-[11px] text-amber-300">
              {b2.h2h_descartados_5y} H2H descartado(s) (&gt;5 años)
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {/* Tabla */}
          <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
              Clasificación
            </div>
            {b2.tabla.length ? (
              <div className="space-y-2 text-xs tabular-nums">
                {b2.tabla.map((t) => (
                  <div key={t.equipo} className="flex items-center justify-between">
                    <span>
                      <strong className="text-slate-400 mr-1.5">#{t.posicion}</strong>
                      <span className="font-semibold text-white">{t.equipo}</span>
                    </span>
                    <span className="text-slate-300">
                      PJ {t.pj} · DIF {t.dif >= 0 ? `+${t.dif}` : t.dif} · <strong className="text-[#5EEAD4]">{t.pts} pts</strong>
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">Sin datos de tabla.</p>
            )}
            <div className="mt-3 pt-2 border-t border-[#243240] space-y-2">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-slate-400">{match.equipo_local}</span>
                <div className="flex gap-1">
                  {b2.racha_local.detalle_ultimos_5.map((r, i) => <FormDot key={i} r={r} />)}
                </div>
              </div>
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-slate-400">{match.equipo_visita}</span>
                <div className="flex gap-1">
                  {b2.racha_visita.detalle_ultimos_5.map((r, i) => <FormDot key={i} r={r} />)}
                </div>
              </div>
            </div>
          </div>

          {/* H2H */}
          <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
              Cara a Cara (H2H &lt; 5 años)
            </div>
            <div className="space-y-1.5 text-xs tabular-nums">
              {b2.h2h.length ? b2.h2h.map((h, i) => (
                <div
                  key={i}
                  className={`flex items-center justify-between ${
                    h.descartado_por_antiguedad ? 'opacity-40 line-through' : ''
                  }`}
                >
                  <span className="text-slate-400 text-[11px]">{h.fecha.slice(0, 10)}</span>
                  <span className="text-slate-200 truncate px-1">{h.local} - {h.visitante}</span>
                  <span className="font-bold text-white">{h.marcador}</span>
                </div>
              )) : <p className="text-slate-500">Sin registros H2H.</p>}
            </div>
          </div>

          {/* Bajas Clave */}
          <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-3.5">
            <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">
              <UserX className="w-3.5 h-3.5 text-rose-400" />
              Bajas Clave y Ausencias
            </div>
            <div className="space-y-2 text-xs">
              {b2.bajas_clave.length ? b2.bajas_clave.map((b, i) => (
                <div key={i} className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-100">{b.jugador}</div>
                    <div className="text-[10px] text-slate-400">{b.equipo} · {b.rol} · {b.motivo}</div>
                  </div>
                  {b.impacto_alto && (
                    <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[9px] font-bold shrink-0">
                      ALTA
                    </span>
                  )}
                </div>
              )) : <p className="text-slate-500">Sin bajas críticas reportadas.</p>}
            </div>
          </div>

          {/* Árbitro (solo temporada actual o N/D) */}
          {(() => {
            const arbName = (b2.arbitro.nombre || '').trim();
            const isRefNd = !arbName || arbName.toUpperCase() === 'N/D' || arbName.toUpperCase() === 'POR CONFIRMAR';
            return (
              <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-3.5">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Árbitro
                  </span>
                  <span className="text-xs font-bold text-[#5EEAD4]">{isRefNd ? 'N/D' : arbName}</span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-center my-2 tabular-nums">
                  <div className="p-2 rounded-lg bg-[#16202A] border border-[#243240]">
                    <div className="text-base font-black text-amber-300">
                      {isRefNd || !b2.arbitro.partidos_temporada ? 'N/D' : b2.arbitro.amarillas_promedio.toFixed(1)}
                    </div>
                    <div className="text-[9px] text-slate-400 uppercase">Amarillas</div>
                  </div>
                  <div className="p-2 rounded-lg bg-[#16202A] border border-[#243240]">
                    <div className="text-base font-black text-rose-400">
                      {isRefNd || !b2.arbitro.partidos_temporada ? 'N/D' : b2.arbitro.rojas_promedio.toFixed(1)}
                    </div>
                    <div className="text-[9px] text-slate-400 uppercase">Rojas</div>
                  </div>
                  <div className="p-2 rounded-lg bg-[#16202A] border border-[#243240]">
                    <div className="text-base font-black text-slate-100">
                      {isRefNd || !b2.arbitro.partidos_temporada ? 'N/D' : b2.arbitro.penales_promedio.toFixed(1)}
                    </div>
                    <div className="text-[9px] text-slate-400 uppercase">Penales</div>
                  </div>
                </div>
                <div className="text-[10px] text-slate-400 text-center">
                  {isRefNd || !b2.arbitro.partidos_temporada
                    ? 'Muestra de temporada actual: N/D'
                    : `${b2.arbitro.partidos_temporada} partidos en la temporada actual`}
                </div>
              </div>
            );
          })()}
        </div>

        {/* Jugadores Clave (con fotos reales) */}
        {((ia.jugadores_clave_local?.length || 0) > 0 || (ia.jugadores_clave_visita?.length || 0) > 0) && (
          <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-4 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-200">
              Jugadores Clave
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[
                { name: match.equipo_local, logo: match.logo_local, players: ia.jugadores_clave_local || [] },
                { name: match.equipo_visita, logo: match.logo_visita, players: ia.jugadores_clave_visita || [] },
              ].map((side) => (
                <div key={side.name} className="space-y-2">
                  <div className="flex items-center gap-2 text-xs font-bold text-[#5EEAD4]">
                    <TeamLogo src={side.logo} name={side.name} size={18} />
                    <span>{side.name}</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {side.players.map((pl: any, idx: number) => (
                      <div
                        key={idx}
                        className="flex items-center gap-2.5 p-2 rounded-lg bg-[#16202A] border border-[#243240]"
                      >
                        <PlayerAvatar src={pl.foto} name={pl.nombre || pl.name || '?'} size={38} />
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-white truncate">
                            {pl.nombre || pl.name}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            {pl.posicion || pl.pos || '—'}
                            {pl.dorsal ? ` · #${pl.dorsal}` : ''}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Radar de Noticias / Señales (24–48h) */}
        <div className="rounded-xl bg-[#0F171E] border border-[#243240] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <Radar className="w-4 h-4 text-[#27A995]" />
              <span className="text-xs font-bold text-white">
                Radar de Noticias / Señales (24–48h)
              </span>
              <span className="px-2 py-0.5 rounded-full bg-white/[0.05] border border-white/10 text-[10px] font-medium text-slate-300">
                Solo filtro de veto en Bloque 2 — no altera Poisson ni No-Vig
              </span>
            </div>
            <button
              onClick={() => onScanRadar(match.id)}
              disabled={radarBusy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] text-xs font-semibold text-white transition-colors cursor-pointer disabled:opacity-50"
            >
              <Radar className={`w-3.5 h-3.5 ${radarBusy ? 'animate-spin' : ''}`} />
              {radarBusy ? 'Escaneando RSS…' : 'Escanear Radar (24–48h)'}
            </button>
          </div>

          {!match.radar_signals ? (
            <p className="text-xs text-slate-400">
              Pulsa <strong>Escanear Radar (24–48h)</strong> para revisar prensa y señales recientes de{' '}
              <strong className="text-slate-200">{match.equipo_local}</strong> y{' '}
              <strong className="text-slate-200">{match.equipo_visita}</strong> (lesiones de última hora,
              rotaciones, crisis de vestuario o clima extremo).
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold">
                  <span className="px-2 py-0.5 rounded-md bg-rose-500/15 border border-rose-500/40 text-rose-300">
                    SEÑAL ALTA: {match.radar_signals.counts.alta}
                  </span>
                  <span className="px-2 py-0.5 rounded-md bg-amber-500/15 border border-amber-500/40 text-amber-300">
                    SEÑAL MEDIA: {match.radar_signals.counts.media}
                  </span>
                  <span className="px-2 py-0.5 rounded-md bg-slate-700/40 border border-slate-600/40 text-slate-300">
                    RUIDO: {match.radar_signals.counts.ruido}
                  </span>
                  <span className="text-[10px] font-normal text-slate-500 ml-1">
                    Escaneado: {match.radar_signals.scanned_at.replace('T', ' ')}
                  </span>
                </div>
                {match.radar_signals.counts.ruido > 0 && (
                  <button
                    onClick={() => setShowNoise((v) => !v)}
                    className="text-[11px] text-slate-400 hover:text-slate-200 underline cursor-pointer"
                  >
                    {showNoise ? 'Ocultar ruido' : `Mostrar ruido (${match.radar_signals.counts.ruido})`}
                  </button>
                )}
              </div>

              {match.radar_signals.error && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200">
                  {match.radar_signals.error}
                </div>
              )}

              {match.radar_signals.sugerir_veto && (
                <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-start gap-2 text-xs text-rose-100">
                    <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                    <div>
                      <div className="font-bold text-rose-200">Sugerencia de Veto Contextual</div>
                      <div className="text-[11px] text-rose-100/90 mt-0.5">{match.radar_signals.motivo_veto}</div>
                    </div>
                  </div>
                  <button
                    disabled={isLive || radarBusy}
                    onClick={() =>
                      onApplyRadarVeto(
                        match.id,
                        match.radar_signals!.veto_tipo || 'bajas',
                        match.radar_signals!.motivo_veto
                      )
                    }
                    className="px-3 py-1.5 rounded-lg bg-rose-500 hover:bg-rose-400 text-xs font-bold text-white cursor-pointer disabled:opacity-40 shrink-0"
                  >
                    Aplicar Veto en Bloque 2
                  </button>
                </div>
              )}

              {(() => {
                const visible = match.radar_signals.items.filter(
                  (it) => showNoise || it.severidad !== 'RUIDO'
                );
                if (!visible.length) {
                  return (
                    <p className="text-xs text-slate-500">
                      {match.radar_signals.items.length
                        ? 'No se detectaron alertas ALTA o MEDIA. Pulsa "Mostrar ruido" para ver el resto de titulares.'
                        : 'Sin titulares relevantes en las últimas 48h.'}
                    </p>
                  );
                }
                return (
                  <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                    {visible.map((it, idx) => {
                      const sevCls =
                        it.severidad === 'SEÑAL ALTA'
                          ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                          : it.severidad === 'SEÑAL MEDIA'
                          ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                          : 'bg-slate-700/40 text-slate-400 border-slate-600/40';
                      return (
                        <div
                          key={idx}
                          className="rounded-lg bg-[#16202A] border border-[#243240] p-2.5 flex items-start justify-between gap-3"
                        >
                          <div className="space-y-1 min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className={`px-1.5 py-0.5 rounded border text-[9px] font-bold ${sevCls}`}>
                                {it.severidad}
                              </span>
                              <span className="px-1.5 py-0.5 rounded bg-white/[0.06] text-[10px] font-semibold text-[#5EEAD4]">
                                {it.equipo}
                              </span>
                              <span className="text-[10px] text-slate-400">{it.categoria}</span>
                              {it.fuente_confiable && (
                                <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[9px] font-bold">
                                  Confiable
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-slate-100 font-medium leading-snug">
                              {it.titulo}
                            </div>
                            <div className="text-[10px] text-slate-500">
                              {it.fuente} {it.fecha ? `· ${it.fecha}` : ''}
                            </div>
                          </div>
                          {it.link && (
                            <a
                              href={it.link}
                              target="_blank"
                              rel="noreferrer"
                              className="p-1.5 rounded-lg hover:bg-[#1B2733] text-slate-400 hover:text-[#5EEAD4] shrink-0"
                              title="Abrir noticia"
                            >
                              <ExternalLink className="w-3.5 h-3.5" />
                            </a>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      </section>

      {/* Panel Inferior de Historial y Análisis Diferencial (Diff) */}
      <DiffHistoryPanel passes={match.passes} />

      <div className="rounded-lg bg-[#0F171E] border border-[#243240] px-4 py-3 text-[11px] text-slate-300">
        Cuotas de referencia obtenidas de SofaScore — verificar momio final antes de sellar.
      </div>
    </div>
  );
};
