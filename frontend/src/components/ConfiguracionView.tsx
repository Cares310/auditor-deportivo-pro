import React, { useEffect, useState } from 'react';
import { CheckCircle2, DownloadCloud, ExternalLink, RefreshCw, Save, Sliders } from 'lucide-react';
import { api } from '../api';
import { AppSettings, SessionCheckResponse } from '../types';

const ALL_LEAGUES = [
  { tag: 'ENG-PL', country: 'Inglaterra', name: 'Premier League' },
  { tag: 'ENG-CH', country: 'Inglaterra', name: 'Championship' },
  { tag: 'ENG-FA', country: 'Inglaterra', name: 'FA Cup' },
  { tag: 'FRA-L1', country: 'Francia', name: 'Ligue 1' },
  { tag: 'ITA-SA', country: 'Italia', name: 'Serie A' },
  { tag: 'ESP-L1', country: 'España', name: 'LaLiga' },
  { tag: 'POR-L1', country: 'Portugal', name: 'Liga Portugal Betclic' },
  { tag: 'MEX-LMX', country: 'México', name: 'Liga MX' },
  { tag: 'GER-BL', country: 'Alemania', name: 'Bundesliga' },
];

interface ConfiguracionViewProps {
  settings: AppSettings;
  aliases: Record<string, string>;
  onSaveSettings: (s: AppSettings) => void;
  onAddAlias: (canonical: string, alias: string) => void;
  onDeleteAlias: (key: string) => void;
  onOpenBrowser: () => void;
  onOpenUpdater: () => void;
  queueActive?: boolean;
}

export const ConfiguracionView: React.FC<ConfiguracionViewProps> = ({
  settings,
  onSaveSettings,
  onOpenBrowser,
  onOpenUpdater,
  queueActive = false,
}) => {
  const [form, setForm] = useState<AppSettings>(settings);
  const [sessionInfo, setSessionInfo] = useState<SessionCheckResponse | null>(null);
  const [checkingSession, setCheckingSession] = useState(false);

  const handleCheckSession = async () => {
    setCheckingSession(true);
    try {
      const info = await api.checkSessions();
      setSessionInfo(info);
    } catch {
      setSessionInfo(null);
    } finally {
      setCheckingSession(false);
    }
  };

  useEffect(() => {
    setForm(settings);
  }, [settings]);

  const toggleLeague = (tag: string) => {
    const active = form.active_leagues.includes(tag)
      ? form.active_leagues.filter((t) => t !== tag)
      : [...form.active_leagues, tag];
    setForm({ ...form, active_leagues: active });
  };

  return (
    <div className="space-y-5">
      {/* 1. Ligas Seguidas */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#2DD4BF]" />
            <h3 className="text-sm font-bold text-white">Ligas y Competiciones Seguidas</h3>
          </div>
          <button
            onClick={() => onSaveSettings(form)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            Guardar Configuración
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {ALL_LEAGUES.map((lg) => {
            const on = form.active_leagues.includes(lg.tag);
            return (
              <button
                key={lg.tag}
                onClick={() => toggleLeague(lg.tag)}
                className={`flex items-center justify-between px-3 py-2.5 rounded-lg border text-xs transition-colors cursor-pointer ${
                  on
                    ? 'bg-[#27A995]/15 border-[#2DD4BF]/50 text-white'
                    : 'bg-[#0F171E] border-[#243240] text-slate-400 hover:text-slate-200'
                }`}
              >
                <span className="text-left truncate">
                  <span className="block text-[10px] text-slate-400 leading-none">{lg.country}</span>
                  <span className="font-semibold block mt-0.5 truncate">{lg.name}</span>
                </span>
                <span
                  className={`w-7 h-4 rounded-full p-0.5 transition-colors shrink-0 ml-2 ${
                    on ? 'bg-[#27A995]' : 'bg-slate-700'
                  }`}
                >
                  <span
                    className={`block w-3 h-3 rounded-full bg-white transition-transform ${
                      on ? 'translate-x-3' : 'translate-x-0'
                    }`}
                  />
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Actualizaciones (GitHub) */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <DownloadCloud className="w-4 h-4 text-[#2DD4BF]" />
            <h3 className="text-sm font-bold text-white">Actualizaciones desde GitHub (1 clic)</h3>
          </div>
          <button
            onClick={onOpenUpdater}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer"
          >
            <DownloadCloud className="w-3.5 h-3.5" />
            Buscar / Instalar Actualización
          </button>
        </div>
        <label className="block text-xs">
          <span className="text-slate-400">Link del repositorio de actualizaciones:</span>
          <input
            value={form.update_repo_url || 'https://github.com/Cares310/auditor-deportivo-pro'}
            onChange={(e) => setForm({ ...form, update_repo_url: e.target.value })}
            className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-[#2DD4BF] font-mono text-[11px] focus:outline-none focus:border-[#2DD4BF]"
          />
        </label>
      </section>

      {/* Gestión de Banca, Kelly y OCR Local */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-4">
        <h3 className="text-sm font-bold text-white">Gestión de Banca (Kelly), Stop-Loss y OCR Local</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <label className="block">
            <span className="text-slate-400">Banca Total ($)</span>
            <input
              type="number"
              step="1"
              value={form.bankroll_total ?? 100}
              onChange={(e) => setForm({ ...form, bankroll_total: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Fracción Kelly (0.25 = 1/4)</span>
            <input
              type="number"
              step="0.05"
              value={form.kelly_fraction ?? 0.25}
              onChange={(e) => setForm({ ...form, kelly_fraction: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Tope Stake (% banca)</span>
            <input
              type="number"
              step="0.5"
              value={form.max_stake_pct ?? 3.0}
              onChange={(e) => setForm({ ...form, max_stake_pct: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Stop-Loss Diario (u)</span>
            <input
              type="number"
              step="0.5"
              value={form.daily_stop_loss_u ?? -3.0}
              onChange={(e) => setForm({ ...form, daily_stop_loss_u: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
        </div>
        <div className="rounded-lg bg-[#27A995]/10 border border-[#2DD4BF]/40 px-3.5 py-3 text-xs space-y-1">
          <div className="flex items-center gap-1.5 font-bold text-[#5EEAD4]">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Motor Lógico Determinista Local (6 Compuertas) — ACTIVO
          </div>
          <p className="text-slate-300 leading-relaxed">
            Los Bloques 6, 7 y 8 se calculan 100% en tu equipo a partir de los datos reales extraídos de tu cuenta
            SofaScore PRO (AI Insights, Odds y Lineups). No se requiere GEMINI_API_KEY: cero llamadas a APIs externas
            de IA durante el procesamiento de partidos.
          </p>
        </div>
      </section>

      {/* 2. Parámetros Analíticos y Anti-Bot */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-4">
        <h3 className="text-sm font-bold text-white">Parámetros del Motor Analítico y Anti-Bot</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <label className="block">
            <span className="text-slate-400">Umbral Alerta Cuota (±)</span>
            <input
              type="number"
              step="0.01"
              value={form.odds_drift_threshold}
              onChange={(e) => setForm({ ...form, odds_drift_threshold: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Jitter Mínimo (seg)</span>
            <input
              type="number"
              step="0.5"
              value={form.jitter_min_s}
              onChange={(e) => setForm({ ...form, jitter_min_s: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Jitter Máximo (seg)</span>
            <input
              type="number"
              step="0.5"
              value={form.jitter_max_s}
              onChange={(e) => setForm({ ...form, jitter_max_s: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
          <label className="block">
            <span className="text-slate-400">Reciclar Navegador cada (partidos)</span>
            <input
              type="number"
              step="1"
              value={form.recycle_every_matches}
              onChange={(e) => setForm({ ...form, recycle_every_matches: Number(e.target.value) })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white tabular-nums focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
        </div>

        <div className="pt-3 border-t border-[#243240] grid grid-cols-1 gap-3 text-xs">
          <label className="block">
            <span className="text-slate-400">Fuente de Extracción de Cartelera y Auditoría:</span>
            <select
              value={form.data_source_mode || 'espn_fast'}
              onChange={(e) =>
                setForm({
                  ...form,
                  data_source_mode: e.target.value as 'espn_fast' | 'cdp_sofascore_triunfobet',
                })
              }
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white focus:outline-none focus:border-[#2DD4BF]"
            >
              <option value="cdp_sofascore_triunfobet">100% SofaScore PRO (Navegador Interno Aislado — 1 pestaña)</option>
              <option value="espn_fast">Rápido en Vivo (ESPN + TheSportsDB logos/fotos)</option>
            </select>
          </label>
        </div>

        <div className="pt-3 border-t border-[#243240] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-400">
              Levanta Edge/Chrome aislado (1 sola pestaña reciclada, perfil persistente propio) para iniciar sesión en SofaScore PRO o resolver CAPTCHAs.
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={handleCheckSession}
                disabled={checkingSession}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200 cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${checkingSession ? 'animate-spin' : ''}`} />
                Verificar Sesión
              </button>
              <button
                disabled={queueActive}
                onClick={onOpenBrowser}
                title={queueActive ? 'Deshabilitado durante una cola activa en el Monitor' : 'Abrir ventana aislada'}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-[#2DD4BF] cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                Abrir Ventana Aislada de SofaScore PRO
              </button>
            </div>
          </div>
          {sessionInfo && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] bg-[#0F171E] border border-[#243240] rounded-lg px-3 py-2">
              <span
                className={`inline-flex items-center gap-1 font-semibold ${
                  sessionInfo.cdp_alive ? 'text-emerald-300' : 'text-amber-300'
                }`}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {sessionInfo.cdp_alive ? 'Navegador CDP conectado' : 'Navegador CDP en reposo'}
              </span>
              <span className="text-slate-500">·</span>
              <span className={sessionInfo.profile_has_data ? 'text-[#2DD4BF]' : 'text-slate-400'}>
                {sessionInfo.profile_has_data ? 'Sesión guardada en perfil' : 'Sin cookies guardadas aún'}
              </span>
              {sessionInfo.sofascore_logged_in === true && (
                <>
                  <span className="text-slate-500">·</span>
                  <span className="text-emerald-300 font-semibold">
                    SofaScore: {sessionInfo.sofascore_pro_verified ? 'sesión PRO activa' : (sessionInfo.sofascore_user || 'sesión activa')}
                  </span>
                </>
              )}
              {sessionInfo.sofascore_logged_in === false && (
                <>
                  <span className="text-slate-500">·</span>
                  <span className="text-amber-300">SofaScore: sin sesión activa</span>
                </>
              )}
              {sessionInfo.active_tabs.length > 0 && (
                <span className="text-slate-500 ml-auto">
                  {sessionInfo.active_tabs.length} pestaña(s) abierta(s)
                </span>
              )}
            </div>
          )}
        </div>
      </section>

      <div className="rounded-lg bg-[#0F171E] border border-[#243240] px-4 py-3 text-[11px] text-slate-300">
        Cuotas de referencia obtenidas de SofaScore — verificar momio final antes de sellar.
      </div>
    </div>
  );
};
