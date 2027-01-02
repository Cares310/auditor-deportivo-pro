import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Calendar, CheckCircle2, FileSpreadsheet, Play, Plus } from 'lucide-react';
import { api } from './api';
import { ConfiguracionView } from './components/ConfiguracionView';
import { ExcepcionesView } from './components/ExcepcionesView';
import { DockState, ExecutionDock } from './components/ExecutionDock';
import { HistorialBalanceView } from './components/HistorialBalanceView';
import { InicioDashboardView } from './components/InicioDashboardView';
import { MasterTable } from './components/MasterTable';
import { MatchDetailView } from './components/MatchDetailView';
import { ManualIngestModal } from './components/ManualIngestModal';
import { MaxivDeveloperCredit } from './components/MaxivDeveloperCredit';
import { ResolveMatchModal } from './components/Modals';
import { NavTab, Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { UpdateModal } from './components/UpdateModal';
import {
  AppSettings,
  DashboardAnalytics,
  DaySummaryResponse,
  ExceptionsResponse,
  MatchDetail,
  MatchSummaryItem,
  OddsUpdatePayload,
  SystemStatus,
  UpdateInfo,
} from './types';

const DEFAULT_SETTINGS: AppSettings = {
  active_leagues: ['ENG-PL', 'ENG-CH', 'ENG-FA', 'FRA-L1', 'ITA-SA', 'ESP-L1', 'POR-L1', 'MEX-LMX', 'GER-BL'],
  odds_drift_threshold: 0.08,
  jitter_min_s: 2.5,
  jitter_max_s: 6.0,
  recycle_every_matches: 15,
  update_repo_url: 'https://github.com/Cares310/auditor-deportivo-pro',
};

const IDLE_DOCK: DockState = {
  active: false,
  label: '',
  current: 0,
  total: 0,
  ramMb: 0,
  jitterText: '',
  paused: false,
  logs: [],
};

function localIsoDate(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function App() {
  const todayDate = useMemo(() => localIsoDate(0), []);
  const tomorrowDate = useMemo(() => localIsoDate(1), []);
  const [activeTab, setActiveTab] = useState<NavTab>('inicio');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedDate, setSelectedDate] = useState<string>(() => localIsoDate(0));
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [dayData, setDayData] = useState<DaySummaryResponse | null>(null);
  const [analytics, setAnalytics] = useState<DashboardAnalytics | null>(null);
  const [analyticsDays, setAnalyticsDays] = useState<number>(30);
  const [exceptions, setExceptions] = useState<ExceptionsResponse | null>(null);
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);
  const [selectedLeague, setSelectedLeague] = useState<string>('TODAS');
  const [activeMatch, setActiveMatch] = useState<MatchDetail | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [aliases, setAliases] = useState<Record<string, string>>({});
  const [forceGlobal, setForceGlobal] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [radarBusy, setRadarBusy] = useState(false);
  const [toast, setToast] = useState<{ type: 'info' | 'error' | 'ok'; text: string } | null>(null);
  const [showNewModal, setShowNewModal] = useState(false);
  const [resolveTarget, setResolveTarget] = useState<MatchSummaryItem | null>(null);
  const [dock, setDock] = useState<DockState>(IDLE_DOCK);
  const [showUpdateModal, setShowUpdateModal] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [applyingUpdate, setApplyingUpdate] = useState(false);
  const [updateStatusMsg, setUpdateStatusMsg] = useState<string | null>(null);
  const stopFlag = useRef(false);

  const notify = useCallback((text: string, type: 'info' | 'error' | 'ok' = 'info') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 4500);
  }, []);

  const loadAll = useCallback(async (date: string, days = analyticsDays) => {
    setLoading(true);
    try {
      const [datesRes, matchesRes, sysRes, aliasRes, analyticsRes, excRes, setRes] = await Promise.all([
        api.getDates(),
        api.getMatches(date),
        api.getSystemStatus(),
        api.getAliases(),
        api.getAnalytics(days),
        api.getExceptions(),
        api.getSettings(),
      ]);
      setAvailableDates(datesRes.dates);
      setDayData(matchesRes);
      setSystemStatus(sysRes);
      setAliases(aliasRes);
      setAnalytics(analyticsRes);
      setExceptions(excRes);
      setSettings(setRes);
    } catch (e: any) {
      notify(e.message || 'No se pudo cargar la jornada local.', 'error');
    } finally {
      setLoading(false);
    }
  }, [analyticsDays, notify]);

  useEffect(() => {
    loadAll(selectedDate, analyticsDays);
  }, [selectedDate, analyticsDays, loadAll]);

  // Verificación silenciosa de actualizaciones al iniciar (estilo Soni3Laws)
  useEffect(() => {
    api.checkUpdate().then(setUpdateInfo).catch(() => {});
  }, []);

  const handleCheckUpdate = async () => {
    setCheckingUpdate(true);
    setUpdateStatusMsg(null);
    try {
      const info = await api.checkUpdate();
      setUpdateInfo(info);
      setUpdateStatusMsg(
        info.has_update
          ? `¡Nueva versión v${info.latest_version} disponible!`
          : info.ok
          ? 'Ya estás en la última versión.'
          : info.error || 'No se pudo comprobar.'
      );
    } catch (e: any) {
      setUpdateStatusMsg(e.message);
    } finally {
      setCheckingUpdate(false);
    }
  };

  const handleApplyUpdate = async (downloadUrl: string) => {
    setApplyingUpdate(true);
    setUpdateStatusMsg('Descargando actualización desde GitHub Releases…');
    try {
      const res = await api.applyUpdate(downloadUrl);
      setUpdateStatusMsg(res.message);
      notify(res.message, res.ok ? 'ok' : 'error');
    } catch (e: any) {
      setUpdateStatusMsg(e.message);
    } finally {
      setApplyingUpdate(false);
    }
  };

  const handleUpdateOdds = async (id: string, payload: OddsUpdatePayload) => {
    setBusyId(id);
    try {
      const res = await api.updateMatchOdds(id, payload);
      setActiveMatch(res.match);
      await loadAll(selectedDate);
      notify(res.message, 'ok');
    } catch (e: any) {
      notify(e.message || 'Error actualizando cuotas.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const allMatches = dayData?.matches || [];

  const leagues = useMemo(() => {
    const tags = Array.from(new Set(allMatches.map((m) => m.league_tag)));
    return ['TODAS', ...tags];
  }, [allMatches]);

  const filteredMatches = useMemo(() => {
    let list = allMatches;
    if (selectedLeague !== 'TODAS') {
      list = list.filter((m) => m.league_tag === selectedLeague);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter(
        (m) =>
          m.partido.toLowerCase().includes(q) ||
          m.liga.toLowerCase().includes(q) ||
          m.league_tag.toLowerCase().includes(q) ||
          (m.pick_usuario || '').toLowerCase().includes(q)
      );
    }
    return list;
  }, [allMatches, selectedLeague, searchQuery]);

  const exceptionsCount = exceptions?.total ?? 0;

  const handleSelectMatch = async (id: string) => {
    setLoading(true);
    try {
      const detail = await api.getMatchDetail(id);
      setActiveMatch(detail);
    } catch (e: any) {
      notify(e.message || 'Error cargando ficha.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleReaudit = async (id: string) => {
    setBusyId(id);
    const target = allMatches.find((m) => m.id === id);
    setDock({
      active: true,
      label: `Re-auditando — ${target?.partido || id}`,
      current: 0,
      total: 1,
      ramMb: systemStatus?.last_ram_mb || 0,
      jitterText: 'Ejecución individual',
      paused: false,
      logs: [`[${new Date().toLocaleTimeString()}] Iniciando re-auditoría de ${target?.partido || id}...`],
    });
    try {
      const updated = await api.reauditMatch(id);
      if (activeMatch?.id === id) setActiveMatch(updated);
      await loadAll(selectedDate);
      const diag = updated.cdp_diagnostic;
      if (diag && diag.mode === 'cdp_sofascore_triunfobet') {
        const aiTag = diag.sofascore_ai_found ? 'IA Pro OK' : 'SofaScore API';
        const tbTag =
          diag.triunfobet_status === 'OK'
            ? 'Odds SofaScore PRO OK'
            : diag.triunfobet_detail || `Odds SofaScore: ${diag.triunfobet_status}`;
        notify(
          `Re-auditoría SofaScore PRO (${aiTag} · ${tbTag})`,
          diag.triunfobet_status === 'OK' ? 'ok' : 'info'
        );
      } else {
        notify(`Re-auditoría completada: ${updated.partido}`, 'ok');
      }
    } catch (e: any) {
      await loadAll(selectedDate);
      notify(e.message, 'error');
    } finally {
      setBusyId(null);
      setTimeout(() => setDock(IDLE_DOCK), 600);
    }
  };

  const handlePickFromTable = async (match: MatchSummaryItem, label: string) => {
    if (!label) return;
    const found = match.available_picks.find((p) => p.label === label);
    try {
      const res = await api.freezePick(match.id, {
        pick_label: label,
        cuota_seleccionada: found?.cuota ?? null,
        bloque_origen: label.startsWith('No Sellado') ? 'Observación' : 'Bloque 7 (Escalera)',
      });
      if (activeMatch?.id === match.id) setActiveMatch(res.match);
      await loadAll(selectedDate);
      notify(`Pick congelado: ${label}`, 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handlePickFromDetail = async (label: string, cuota: number | null, bloque: string) => {
    if (!activeMatch) return;
    try {
      const res = await api.freezePick(activeMatch.id, {
        pick_label: label,
        cuota_seleccionada: cuota,
        bloque_origen: bloque,
      });
      setActiveMatch(res.match);
      await loadAll(selectedDate);
      notify(`Pick congelado en ${bloque}: ${label}`, 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleAckChange = async (id: string) => {
    try {
      const updated = await api.ackChange(id);
      setActiveMatch(updated);
      await loadAll(selectedDate);
      notify('Alerta de cambio marcada como revisada.', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleScanRadar = async (id: string) => {
    setRadarBusy(true);
    try {
      const updated = await api.scanRadar(id);
      setActiveMatch(updated);
      const alta = updated.radar_signals?.counts?.alta || 0;
      const media = updated.radar_signals?.counts?.media || 0;
      notify(`Radar completado: ${alta} señal(es) alta(s), ${media} media(s).`, alta > 0 ? 'info' : 'ok');
    } catch (e: any) {
      notify(e.message || 'Error al escanear Radar.', 'error');
    } finally {
      setRadarBusy(false);
    }
  };

  const handleApplyRadarVeto = async (id: string, vetoTipo: string, motivo: string) => {
    setRadarBusy(true);
    try {
      const res = await api.applyRadarVeto(id, { veto_tipo: vetoTipo, motivo });
      setActiveMatch(res.match);
      await loadAll(selectedDate);
      notify(res.message, 'ok');
    } catch (e: any) {
      notify(e.message || 'No se pudo aplicar el veto.', 'error');
    } finally {
      setRadarBusy(false);
    }
  };

  const handleResolveMatch = async (id: string, sofaName: string, opName: string) => {
    try {
      const updated = await api.resolveMatch(id, {
        sofascore_name: sofaName,
        operator_name: opName,
      });
      if (activeMatch?.id === id) setActiveMatch(updated);
      await loadAll(selectedDate);
      notify('Emparejamiento confirmado y guardado en aliases.json', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleAddAlias = async (canonical: string, alias: string) => {
    try {
      const updated = await api.addAlias(canonical, alias);
      setAliases(updated);
      notify('Alias guardado en aliases.json', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleDeleteAlias = async (key: string) => {
    try {
      const updated = await api.deleteAlias(key);
      setAliases(updated);
      notify(`Alias "${key}" eliminado.`, 'info');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleSaveSettings = async (next: AppSettings) => {
    try {
      const saved = await api.saveSettings(next);
      setSettings(saved);
      notify('Configuración guardada correctamente.', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleOpenBrowser = async () => {
    try {
      const res = await api.openBrowser();
      await loadAll(selectedDate);
      notify(res.message, res.ok ? 'ok' : 'info');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleToggleDataSourceMode = async () => {
    const nextMode =
      settings.data_source_mode === 'cdp_sofascore_triunfobet'
        ? 'espn_fast'
        : 'cdp_sofascore_triunfobet';
    try {
      const saved = await api.saveSettings({ ...settings, data_source_mode: nextMode });
      setSettings(saved);
      notify(
        nextMode === 'cdp_sofascore_triunfobet'
          ? 'Modo activo: 100% SofaScore PRO (1 pestaña reciclada).'
          : 'Modo activo: ESPN Rápido (logos y stats públicas).',
        'ok'
      );
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const runSerialQueue = useCallback(
    async (rawQueue: MatchSummaryItem[], targetDate: string, originLabel: string) => {
      const queue = [...rawQueue].sort((a, b) =>
        (a.kickoff_iso || '').localeCompare(b.kickoff_iso || '')
      );
      if (!queue.length) return;
      stopFlag.current = false;
      setDock({
        active: true,
        label: `Auditando partido 1 de ${queue.length} — ${queue[0].partido}`,
        current: 0,
        total: queue.length,
        ramMb: systemStatus?.last_ram_mb || 0,
        jitterText: `100% SofaScore PRO · 1 pestaña · Jitter 2–4 s`,
        paused: false,
        logs: [`[${new Date().toLocaleTimeString()}] ${originLabel}: iniciando auditoría serial de ${queue.length} partido(s)...`],
      });
      try {
        for (let i = 0; i < queue.length; i++) {
          if (stopFlag.current) {
            notify(`Cola detenida tras ${i} partido(s).`, 'info');
            break;
          }
          const m = queue[i];
          setDock((d) => ({
            ...d,
            label: `Auditando partido ${i + 1} de ${queue.length} — ${m.partido}`,
            current: i,
            logs: [...d.logs, `[${new Date().toLocaleTimeString()}] Auditando ${m.partido}...`],
          }));
          try {
            const res = await api.reauditMatch(m.id);
            const diag = res.cdp_diagnostic;
            const suffix =
              diag && diag.mode === 'cdp_sofascore_triunfobet'
                ? ` [${diag.sofascore_ai_found ? 'IA Pro' : 'SIN IA'} · ${diag.triunfobet_status === 'OK' ? 'Odds OK' : diag.triunfobet_status}]`
                : '';
            setDock((d) => ({
              ...d,
              current: i + 1,
              logs: [...d.logs, `[${new Date().toLocaleTimeString()}] ✓ ${m.partido}${suffix}`],
            }));
            // Refresca la tabla del Resumen del Día en tiempo real partido por partido
            const partialDay = await api.getMatches(targetDate);
            setDayData(partialDay);
          } catch (matchErr: any) {
            const msg = String(matchErr?.message || matchErr);
            if (msg.includes('PAUSADO_ANTIBOT') || msg.includes('PAUSADO_AUTENTICACION')) {
              await loadAll(targetDate);
              notify(msg, 'error');
              return;
            }
            setDock((d) => ({
              ...d,
              current: i + 1,
              logs: [...d.logs, `[${new Date().toLocaleTimeString()}] ⚠ ${m.partido}: ${msg}`],
            }));
          }
        }
        await loadAll(targetDate);
        if (!stopFlag.current) {
          notify(`Auditoría serial completada (${queue.length} partido(s)).`, 'ok');
        }
      } finally {
        setTimeout(() => setDock(IDLE_DOCK), 900);
      }
    },
    [loadAll, notify, settings.jitter_max_s, settings.jitter_min_s, systemStatus?.last_ram_mb]
  );

  const handleFetchCalendar = async (overrideDate?: string) => {
    const target = overrideDate || selectedDate;
    setLoading(true);
    try {
      const res = await api.fetchCalendar(target, false);
      const freshDay = await api.getMatches(target);
      setDayData(freshDay);
      setLoading(false);

      // Corrección 2: encolar y auditar automáticamente todos los partidos nuevos/pendientes (sin tocar los LISTO)
      const pending = (freshDay.matches || []).filter(
        (m) =>
          m.estado_auditoria !== 'LISTO' &&
          m.estado_auditoria !== 'LISTO_PARA_SELLAR' &&
          m.estado_auditoria !== 'SIN_CAMBIOS' &&
          m.estado_partido !== 'EN VIVO' &&
          m.estado_partido !== 'FINALIZADO'
      );
      if (pending.length > 0) {
        notify(`${res.message} Iniciando auditoría automática de ${pending.length} partido(s)…`, 'info');
        await runSerialQueue(pending, target, 'Calendario / Agenda');
      } else {
        notify(`${res.message} Todos los partidos ya estaban auditados en caché.`, 'ok');
        await loadAll(target);
      }
    } catch (e: any) {
      await loadAll(selectedDate);
      notify(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleJumpTomorrowAndFetch = async () => {
    setSelectedDate(tomorrowDate);
    setActiveMatch(null);
    setSelectedLeague('TODAS');
    await handleFetchCalendar(tomorrowDate);
  };

  const handleAuditAll = async () => {
    const queue = allMatches.filter(
      (m) =>
        m.estado_partido !== 'EN VIVO' &&
        m.estado_partido !== 'FINALIZADO' &&
        (forceGlobal || (m.estado_auditoria !== 'LISTO' && m.estado_auditoria !== 'LISTO_PARA_SELLAR' && m.estado_auditoria !== 'SIN_CAMBIOS'))
    );
    if (!queue.length) {
      notify('No hay partidos pendientes para auditar. Marca "Forzar re-auditoría global" para reconstruir.', 'info');
      return;
    }
    await runSerialQueue(queue, selectedDate, 'Auditar todos');
  };

  const handleSettle = async () => {
    setDock({
      active: true,
      label: 'Liquidando partidos finalizados…',
      current: 1,
      total: 1,
      ramMb: systemStatus?.last_ram_mb || 0,
      jitterText: 'Verificación post-partido',
      paused: false,
      logs: [`[${new Date().toLocaleTimeString()}] Consultando resultados oficiales...`],
    });
    try {
      const res = await api.settle(selectedDate);
      notify(
        res.settled_count > 0
          ? `Liquidación completada: ${res.settled_count} partido(s) verificado(s).`
          : 'No había partidos FINALIZADOS pendientes de cierre.',
        res.settled_count > 0 ? 'ok' : 'info'
      );
      await loadAll(selectedDate);
      if (activeMatch) setActiveMatch(await api.getMatchDetail(activeMatch.id));
    } catch (e: any) {
      await loadAll(selectedDate);
      notify(e.message, 'error');
    } finally {
      setTimeout(() => setDock(IDLE_DOCK), 600);
    }
  };

  const handleResumeSystem = async () => {
    const s = await api.resumeSystem();
    setSystemStatus(s);
    notify('Sistema reanudado.', 'ok');
  };

  const summary = dayData?.summary || {
    total: 0,
    pendientes: 0,
    en_cache: 0,
    calidad_a: 0,
    calidad_b: 0,
    sin_pick: 0,
    cambios: 0,
    pendientes_cierre: 0,
  };

  const sectionHeading: Record<NavTab, string> = {
    inicio: 'Inicio / Dashboard',
    resumen: 'Resumen del Día',
    historial: 'Historial y Balance',
    excepciones: 'Excepciones / Revisión',
    configuracion: 'Configuración',
  };

  return (
    <div className="min-h-screen flex bg-[#0F171E] text-[#E6EEF4]">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={(tab) => {
          setActiveTab(tab);
          setActiveMatch(null);
        }}
        exceptionsCount={exceptionsCount}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopHeader
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          selectedDate={selectedDate}
          todayDate={todayDate}
          tomorrowDate={tomorrowDate}
          availableDates={availableDates}
          onDateChange={(d) => {
            setSelectedDate(d);
            setActiveMatch(null);
            setSelectedLeague('TODAS');
          }}
          selectedLeague={selectedLeague}
          leagues={leagues}
          onLeagueChange={setSelectedLeague}
          alertCount={exceptionsCount + summary.cambios}
          onClickBell={() => {
            setActiveTab('excepciones');
            setActiveMatch(null);
          }}
          onClickUpdate={() => {
            setShowUpdateModal(true);
            handleCheckUpdate();
          }}
          hasUpdate={!!updateInfo?.has_update}
          systemStatus={systemStatus}
          onResumeSystem={handleResumeSystem}
        />

        <main className={`flex-1 px-4 sm:px-6 py-5 space-y-5 max-w-[1600px] w-full mx-auto ${dock.active ? 'pb-20' : ''}`}>
          {toast && (
            <div
              className={`px-4 py-2.5 rounded-lg border text-xs font-medium flex items-center justify-between ${
                toast.type === 'error'
                  ? 'bg-rose-500/15 border-rose-500/40 text-rose-200'
                  : toast.type === 'ok'
                  ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200'
                  : 'bg-[#27A995]/15 border-[#2DD4BF]/40 text-[#5EEAD4]'
              }`}
            >
              <span>{toast.text}</span>
              <button onClick={() => setToast(null)} className="opacity-70 hover:opacity-100 cursor-pointer">
                ✕
              </button>
            </div>
          )}

          {/* Mobile quick tab bar */}
          <div className="flex lg:hidden gap-1.5 overflow-x-auto pb-1">
            {(['inicio', 'resumen', 'historial', 'excepciones', 'configuracion'] as NavTab[]).map((t) => (
              <button
                key={t}
                onClick={() => {
                  setActiveTab(t);
                  setActiveMatch(null);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap border cursor-pointer ${
                  activeTab === t
                    ? 'bg-[#223342] border-[#2DD4BF]/50 text-white'
                    : 'bg-[#16202A] border-[#243240] text-slate-400'
                }`}
              >
                {sectionHeading[t]}
              </button>
            ))}
          </div>

          {activeMatch ? (
            <MatchDetailView
              match={activeMatch}
              onBack={() => setActiveMatch(null)}
              onReaudit={handleReaudit}
              onPickChange={handlePickFromDetail}
              onAckChange={handleAckChange}
              onScanRadar={handleScanRadar}
              onApplyRadarVeto={handleApplyRadarVeto}
              onUpdateOdds={handleUpdateOdds}
              radarBusy={radarBusy}
              busy={busyId === activeMatch.id}
            />
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold tracking-tight text-white">
                    {sectionHeading[activeTab]}
                  </h2>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    El sistema calcula, audita y califica · Tú decides y sellas
                  </p>
                </div>

                {activeTab === 'resumen' && (
                  <button
                    onClick={() => setShowNewModal(true)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Nueva Auditoría
                  </button>
                )}
              </div>

              {/* SECCIÓN 1: Inicio / Dashboard */}
              {activeTab === 'inicio' && (
                <InicioDashboardView
                  selectedDate={selectedDate}
                  todayDate={todayDate}
                  tomorrowDate={tomorrowDate}
                  matches={allMatches}
                  summary={summary}
                  analytics={analytics}
                  onDateChange={(d) => {
                    setSelectedDate(d);
                    setActiveMatch(null);
                  }}
                  onJumpTomorrowAndFetch={handleJumpTomorrowAndFetch}
                  onFetchCalendar={() => handleFetchCalendar()}
                  onJumpToHistorial={(d) => {
                    setSelectedDate(d);
                    setActiveTab('historial');
                  }}
                  onJumpToExcepciones={() => setActiveTab('excepciones')}
                  onJumpToResumen={() => setActiveTab('resumen')}
                  onDaysChange={(days) => setAnalyticsDays(days)}
                />
              )}

              {/* SECCIÓN 2: Resumen del Día (Toolbar + Tabla Maestra) */}
              {activeTab === 'resumen' && (
                <div className="space-y-4">
                  <div className="rounded-xl bg-[#16202A] border border-[#243240] p-3.5 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="inline-flex rounded-lg bg-[#0F171E] border border-[#243240] p-0.5 text-[11px] font-semibold">
                        <button
                          onClick={() => setSelectedDate(todayDate)}
                          className={`px-2.5 py-1 rounded-md cursor-pointer ${
                            selectedDate === todayDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-white'
                          }`}
                        >
                          Hoy
                        </button>
                        <button
                          onClick={() => setSelectedDate(tomorrowDate)}
                          className={`px-2.5 py-1 rounded-md cursor-pointer ${
                            selectedDate === tomorrowDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-white'
                          }`}
                        >
                          Mañana
                        </button>
                      </div>
                      <button
                        onClick={handleToggleDataSourceMode}
                        disabled={loading || dock.active}
                        title="Alternar entre 100% SofaScore PRO (1 pestaña CDP) y ESPN Rápido"
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold cursor-pointer transition-colors disabled:opacity-50 ${
                          settings.data_source_mode === 'cdp_sofascore_triunfobet'
                            ? 'bg-[#27A995]/20 border-[#2DD4BF]/60 text-[#2DD4BF]'
                            : 'bg-[#0F171E] border-[#243240] text-slate-300 hover:text-white'
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full ${
                            settings.data_source_mode === 'cdp_sofascore_triunfobet'
                              ? 'bg-[#2DD4BF]'
                              : 'bg-slate-500'
                          }`}
                        />
                        {settings.data_source_mode === 'cdp_sofascore_triunfobet'
                          ? '100% SofaScore PRO (CDP)'
                          : 'ESPN Rápido'}
                      </button>

                      <button
                        onClick={() => handleFetchCalendar()}
                        disabled={loading || dock.active}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-100 cursor-pointer disabled:opacity-50"
                      >
                        <Calendar className="w-3.5 h-3.5 text-[#2DD4BF]" />
                        Calendario / Agenda
                      </button>

                      <button
                        onClick={handleAuditAll}
                        disabled={loading || dock.active}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer disabled:opacity-50"
                      >
                        <Play className="w-3.5 h-3.5 fill-current" />
                        Auditar todos
                        <span className="ml-1 text-[10px] font-medium opacity-90">
                          ({summary.pendientes} pendientes / {summary.en_cache} ya en caché)
                        </span>
                      </button>

                      <label className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-[11px] text-slate-300 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={forceGlobal}
                          onChange={(e) => setForceGlobal(e.target.checked)}
                          className="accent-[#27A995]"
                        />
                        Forzar re-auditoría global
                      </label>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={handleSettle}
                        disabled={loading || dock.active}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-xs font-semibold text-emerald-300 cursor-pointer disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        Liquidar / Verificar
                        {summary.pendientes_cierre > 0 && (
                          <span className="px-1.5 rounded-full bg-emerald-500/25 text-[10px]">
                            {summary.pendientes_cierre}
                          </span>
                        )}
                      </button>
                      <a
                        href={api.excelDownloadUrl(selectedDate)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F171E] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-200"
                      >
                        <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
                        Excel
                      </a>
                    </div>
                  </div>

                  <MasterTable
                    title="Tabla Maestra del Día"
                    matches={filteredMatches}
                    emptyMessage={dayData?.empty_message || 'Sin partidos cargados hoy'}
                    selectedDate={selectedDate}
                    todayDate={todayDate}
                    tomorrowDate={tomorrowDate}
                    onJumpTomorrow={handleJumpTomorrowAndFetch}
                    onSelectMatch={handleSelectMatch}
                    onReaudit={handleReaudit}
                    onPickChange={handlePickFromTable}
                    onOpenResolve={(m) => setResolveTarget(m)}
                    onFetchCalendar={() => handleFetchCalendar()}
                    busyId={busyId}
                  />
                  <div className="rounded-lg bg-[#0F171E] border border-[#243240] px-4 py-2.5 text-[11px] text-slate-300">
                    Cuotas de referencia obtenidas de SofaScore — verificar momio final antes de sellar.
                  </div>
                </div>
              )}

              {/* SECCIÓN 3: Historial y Balance (Solo lectura + TSV) */}
              {activeTab === 'historial' && (
                <HistorialBalanceView
                  initialDate={selectedDate}
                  availableDates={availableDates}
                  onSelectMatch={handleSelectMatch}
                  onNotify={notify}
                />
              )}

              {/* SECCIÓN 4: Excepciones / Revisión */}
              {activeTab === 'excepciones' && (
                <ExcepcionesView
                  exceptions={exceptions}
                  onResolve={handleResolveMatch}
                  onRetryMatch={handleReaudit}
                  onOpenBrowser={handleOpenBrowser}
                  busyId={busyId}
                  systemStatus={systemStatus}
                  onResumeSystem={handleResumeSystem}
                />
              )}

              {/* SECCIÓN 6: Configuración */}
              {activeTab === 'configuracion' && (
                <ConfiguracionView
                  settings={settings}
                  aliases={aliases}
                  onSaveSettings={handleSaveSettings}
                  onAddAlias={handleAddAlias}
                  onDeleteAlias={handleDeleteAlias}
                  onOpenBrowser={handleOpenBrowser}
                  onOpenUpdater={() => {
                    setShowUpdateModal(true);
                    handleCheckUpdate();
                  }}
                  queueActive={dock.active}
                />
              )}
            </>
          )}
        </main>

        <footer className="border-t border-[#22303C] bg-[#141D26]/60 py-3.5 px-4 sm:px-6 mt-4">
          <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="text-[11px] text-slate-400">
              Auditor Deportivo Pro — SofaScore PRO | Inteligencia Local de Auditoría.
            </div>
            <MaxivDeveloperCredit variant="dark" />
          </div>
        </footer>
      </div>

      {/* SECCIÓN 5: Monitor de Ejecución (Dock Inferior Colapsable) */}
      <ExecutionDock
        dock={dock}
        onTogglePause={() => {
          setDock((d) => ({ ...d, paused: !d.paused }));
          notify(dock.paused ? 'Cola reanudada.' : 'Cola pausada.', 'info');
        }}
        onStop={() => {
          stopFlag.current = true;
          setDock(IDLE_DOCK);
        }}
      />

      <ManualIngestModal
        open={showNewModal}
        defaultDate={selectedDate}
        onClose={() => setShowNewModal(false)}
        onCreated={async (id) => {
          await loadAll(selectedDate);
          await handleSelectMatch(id);
          notify('Nueva auditoría registrada en SQLite.', 'ok');
        }}
      />

      <ResolveMatchModal
        match={resolveTarget}
        onClose={() => setResolveTarget(null)}
        onResolve={handleResolveMatch}
      />

      <UpdateModal
        open={showUpdateModal}
        info={updateInfo}
        checking={checkingUpdate}
        applying={applyingUpdate}
        statusMsg={updateStatusMsg}
        onClose={() => setShowUpdateModal(false)}
        onCheck={handleCheckUpdate}
        onApply={handleApplyUpdate}
      />
    </div>
  );
}

export default App;
