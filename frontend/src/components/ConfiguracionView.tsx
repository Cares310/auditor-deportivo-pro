import React, { useEffect, useState } from 'react';
import { CheckCircle2, DownloadCloud, ExternalLink, Link2, Plus, RefreshCw, Save, Search, Sliders, Trash2 } from 'lucide-react';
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
  aliases,
  onSaveSettings,
  onAddAlias,
  onDeleteAlias,
  onOpenBrowser,
  onOpenUpdater,
  queueActive = false,
}) => {
  const [form, setForm] = useState<AppSettings>(settings);
  const [aliasSearch, setAliasSearch] = useState('');
  const [newOp, setNewOp] = useState('');
  const [newCanon, setNewCanon] = useState('');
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

  const filteredAliases = Object.entries(aliases).filter(([k, v]) => {
    if (!aliasSearch.trim()) return true;
    const q = aliasSearch.toLowerCase();
    return k.toLowerCase().includes(q) || v.toLowerCase().includes(q);
  });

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
        <label className="block text-xs">
          <span className="text-slate-400">GEMINI_API_KEY local (opcional — para lectura automática de 3 capturas OCR/VLM en el .exe):</span>
          <input
            type="password"
            value={form.gemini_api_key || ''}
            onChange={(e) => setForm({ ...form, gemini_api_key: e.target.value })}
            placeholder="AIza... (se guarda solo en tu SQLite local)"
            className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-white font-mono text-[11px] focus:outline-none focus:border-[#2DD4BF]"
          />
        </label>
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

        <div className="pt-3 border-t border-[#243240] grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <label className="block">
            <span className="text-slate-400">Modo de Extracción de Cartelera:</span>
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
              <option value="espn_fast">Rápido en Vivo (ESPN + TheSportsDB logos/fotos)</option>
              <option value="cdp_sofascore_triunfobet">Navegador Interno Aislado (SofaScore Pro + TriunfoBet CDP)</option>
            </select>
          </label>
          <label className="block">
            <span className="text-slate-400">URL de TriunfoBet:</span>
            <input
              value={form.triunfobet_url || 'https://triunfobet.com/altenar#/sport/66'}
              onChange={(e) => setForm({ ...form, triunfobet_url: e.target.value })}
              className="mt-1 w-full px-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-[#2DD4BF] font-mono text-[11px] focus:outline-none focus:border-[#2DD4BF]"
            />
          </label>
        </div>

        <div className="pt-3 border-t border-[#243240] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-400">
              Levanta Edge/Chrome aislado (perfil persistente propio) para iniciar sesión una vez en SofaScore Pro y TriunfoBet o resolver CAPTCHAs. Al abrirlo, el modo CDP se activa automáticamente.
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
                Abrir Ventana de Navegador Aislada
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

      {/* 3. Editor CRUD aliases.json */}
      <section className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Link2 className="w-4 h-4 text-[#2DD4BF]" />
            <h3 className="text-sm font-bold text-white">Editor de Equivalencias (aliases.json)</h3>
          </div>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              value={aliasSearch}
              onChange={(e) => setAliasSearch(e.target.value)}
              placeholder="Buscar alias..."
              className="pl-8 pr-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            value={newOp}
            onChange={(e) => setNewOp(e.target.value)}
            placeholder="Nombre Bookmaker (ej. Man Utd)"
            className="flex-1 min-w-[160px] px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
          />
          <input
            value={newCanon}
            onChange={(e) => setNewCanon(e.target.value)}
            placeholder="Nombre Estándar SofaScore (ej. Manchester United)"
            className="flex-1 min-w-[180px] px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
          />
          <button
            onClick={() => {
              if (newOp.trim() && newCanon.trim()) {
                onAddAlias(newCanon.trim(), newOp.trim());
                setNewOp('');
                setNewCanon('');
              }
            }}
            className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Añadir Alias Manual
          </button>
        </div>

        <div className="overflow-x-auto rounded-lg border border-[#243240] max-h-[340px] overflow-y-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-[#141D26] border-b border-[#243240] text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 px-3">Nombre Estándar (SofaScore)</th>
                <th className="py-2 px-3">Nombre Mapeado (Bookmaker)</th>
                <th className="py-2 px-3 text-right">Eliminar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202D3A]">
              {filteredAliases.map(([k, v]) => (
                <tr key={k} className="hover:bg-[#1B2733]/60">
                  <td className="py-2 px-3 text-emerald-300 font-semibold">{v}</td>
                  <td className="py-2 px-3 text-slate-300 font-mono">{k}</td>
                  <td className="py-2 px-3 text-right">
                    <button
                      onClick={() => onDeleteAlias(k)}
                      className="p-1.5 rounded-lg hover:bg-rose-500/20 text-slate-400 hover:text-rose-300 cursor-pointer"
                      title="Eliminar alias"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
