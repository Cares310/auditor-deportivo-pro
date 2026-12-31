import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, FileSpreadsheet, Link2, Play, Plus, Radar, RotateCw } from 'lucide-react';
import { api } from './api';
import {
  AlertsWidget,
  BreakdownBarsCard,
  KpiCardsRow,
  QualityDonutCard,
  ScheduleWidget,
} from './components/DashboardWidgets';
import { MasterTable } from './components/MasterTable';
import { MatchDetailView } from './components/MatchDetailView';
import { ManualIngestModal } from './components/ManualIngestModal';
import { MaxivDeveloperCredit } from './components/MaxivDeveloperCredit';
import { AuditConfirmModal, ResolveMatchModal } from './components/Modals';
import { NavTab, Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { DaySummaryResponse, MatchDetail, MatchSummaryItem, SystemStatus } from './types';

function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedDate, setSelectedDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [dayData, setDayData] = useState<DaySummaryResponse | null>(null);
  const [selectedLeague, setSelectedLeague] = useState<string>('TODAS');
  const [activeMatch, setActiveMatch] = useState<MatchDetail | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [aliases, setAliases] = useState<Record<string, string>>({});
  const [newAliasCanonical, setNewAliasCanonical] = useState('');
  const [newAliasOp, setNewAliasOp] = useState('');
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [radarBusy, setRadarBusy] = useState(false);
  const [toast, setToast] = useState<{ type: 'info' | 'error' | 'ok'; text: string } | null>(null);
  const [showNewModal, setShowNewModal] = useState(false);
  const [showAuditModal, setShowAuditModal] = useState(false);
  const [resolveTarget, setResolveTarget] = useState<MatchSummaryItem | null>(null);

  const notify = (text: string, type: 'info' | 'error' | 'ok' = 'info') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 4500);
  };

  const loadDay = useCallback(async (date: string) => {
    setLoading(true);
    try {
      const [datesRes, matchesRes, sysRes, aliasRes] = await Promise.all([
        api.getDates(),
        api.getMatches(date),
        api.getSystemStatus(),
        api.getAliases(),
      ]);
      setAvailableDates(datesRes.dates);
      setDayData(matchesRes);
      setSystemStatus(sysRes);
      setAliases(aliasRes);
    } catch (e: any) {
      notify(e.message || 'No se pudo cargar la jornada local.', 'error');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDay(selectedDate);
  }, [selectedDate, loadDay]);

  const allMatches = dayData?.matches || [];

  const leagues = useMemo(() => {
    const tags = Array.from(new Set(allMatches.map((m) => m.league_tag)));
    return ['TODAS', ...tags];
  }, [allMatches]);

  const reviewMatchCount = useMemo(
    () => allMatches.filter((m) => m.estado_emparejamiento === 'REVISAR_MATCH').length,
    [allMatches]
  );

  const alertCount = useMemo(
    () => (dayData?.summary.cambios || 0) + reviewMatchCount,
    [dayData, reviewMatchCount]
  );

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
    if (activeTab === 'escalera') {
      return list.filter(
        (m) =>
          m.pick_bloque?.includes('Bloque 7') ||
          m.semaforo_calidad === 'CALIDAD A'
      );
    }
    if (activeTab === 'superlibre') {
      return list.filter(
        (m) =>
          m.pick_bloque?.includes('Bloque 8') ||
          m.semaforo_calidad === 'CALIDAD A' ||
          m.semaforo_calidad === 'CALIDAD B'
      );
    }
    if (activeTab === 'radar') {
      return list.filter(
        (m) => m.cambio_detectado || m.estado_emparejamiento === 'REVISAR_MATCH' || m.semaforo_calidad === 'REVISAR'
      );
    }
    if (activeTab === 'settlement') {
      return list.filter((m) => m.estado_partido === 'FINALIZADO' || !!m.pick_usuario);
    }
    return list;
  }, [allMatches, selectedLeague, searchQuery, activeTab]);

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
    try {
      const updated = await api.reauditMatch(id);
      if (activeMatch?.id === id) setActiveMatch(updated);
      await loadDay(selectedDate);
      notify(`Re-auditoría completada: ${updated.partido}`, 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setBusyId(null);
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
      await loadDay(selectedDate);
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
      await loadDay(selectedDate);
      notify(`Pick congelado en ${bloque}: ${label}`, 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleAckChange = async (id: string) => {
    try {
      const updated = await api.ackChange(id);
      setActiveMatch(updated);
      await loadDay(selectedDate);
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
      await loadDay(selectedDate);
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
      await loadDay(selectedDate);
      notify('Emparejamiento confirmado y guardado en aliases.json', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleAddAlias = async () => {
    if (!newAliasCanonical.trim() || !newAliasOp.trim()) return;
    try {
      const updated = await api.addAlias(newAliasCanonical.trim(), newAliasOp.trim());
      setAliases(updated);
      setNewAliasCanonical('');
      setNewAliasOp('');
      notify('Alias guardado en aliases.json', 'ok');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleFetchCalendar = async () => {
    setLoading(true);
    try {
      const res = await api.fetchCalendar(selectedDate, false);
      notify(res.message, 'info');
      await loadDay(selectedDate);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleAuditAll = async (force: boolean) => {
    setLoading(true);
    try {
      const res = await api.auditAll(selectedDate, force);
      notify(res.message, 'ok');
      await loadDay(selectedDate);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleSettle = async () => {
    setLoading(true);
    try {
      const res = await api.settle(selectedDate);
      notify(
        res.settled_count > 0
          ? `Liquidación completada: ${res.settled_count} partido(s) verificado(s).`
          : 'No había partidos FINALIZADOS pendientes de cierre.',
        res.settled_count > 0 ? 'ok' : 'info'
      );
      await loadDay(selectedDate);
      if (activeMatch) setActiveMatch(await api.getMatchDetail(activeMatch.id));
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setLoading(false);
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
    dashboard: 'Dashboard',
    matches: 'Partidos / Jornada',
    escalera: 'Bloque 7 · Escalera',
    superlibre: 'Bloque 8 · Superlibre',
    radar: 'Alertas y Radar (24–48h)',
    settlement: 'Liquidación y Cierre',
    aliases: 'Aliases y Enlaces',
  };

  return (
    <div className="min-h-screen flex bg-[#0F171E] text-[#E6EEF4]">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={(tab) => {
          setActiveTab(tab);
          setActiveMatch(null);
        }}
        alertCount={alertCount}
        pendingSettleCount={summary.pendientes_cierre}
        reviewMatchCount={reviewMatchCount}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopHeader
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          selectedDate={selectedDate}
          availableDates={availableDates}
          onDateChange={(d) => {
            setSelectedDate(d);
            setActiveMatch(null);
            setSelectedLeague('TODAS');
          }}
          selectedLeague={selectedLeague}
          leagues={leagues}
          onLeagueChange={setSelectedLeague}
          alertCount={alertCount}
          onClickBell={() => {
            setActiveTab('radar');
            setActiveMatch(null);
          }}
          systemStatus={systemStatus}
          onResumeSystem={handleResumeSystem}
        />

        <main className="flex-1 px-4 sm:px-6 py-5 space-y-5 max-w-[1600px] w-full mx-auto">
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
            {(['dashboard', 'matches', 'escalera', 'superlibre', 'radar', 'settlement', 'aliases'] as NavTab[]).map((t) => (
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
              radarBusy={radarBusy}
              busy={busyId === activeMatch.id}
            />
          ) : (
            <>
              {/* Title + Action Toolbar matching mockup */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold tracking-tight text-white">
                    {sectionHeading[activeTab]}
                  </h2>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    El sistema calcula, audita y califica · Tú decides y sellas
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => setShowNewModal(true)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white transition-colors shadow-sm cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Nueva Auditoría
                  </button>

                  <button
                    onClick={() => setShowAuditModal(true)}
                    disabled={loading}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-100 transition-colors cursor-pointer disabled:opacity-50"
                  >
                    <Play className="w-3.5 h-3.5 text-[#2DD4BF]" />
                    Auditar Todos
                    {summary.pendientes > 0 && (
                      <span className="px-1.5 rounded-full bg-[#27A995]/25 text-[#5EEAD4] text-[10px] tabular-nums">
                        {summary.pendientes}
                      </span>
                    )}
                  </button>

                  <button
                    onClick={handleSettle}
                    disabled={loading}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-100 transition-colors cursor-pointer disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                    Liquidar
                    {summary.pendientes_cierre > 0 && (
                      <span className="px-1.5 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px] tabular-nums">
                        {summary.pendientes_cierre}
                      </span>
                    )}
                  </button>

                  <a
                    href={api.excelDownloadUrl(selectedDate)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#16202A] hover:bg-[#1B2733] border border-[#243240] text-xs font-semibold text-slate-100 transition-colors"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
                    Exportar Excel (XLSX)
                  </a>
                </div>
              </div>

              {/* VIEW: Dashboard (Full Executive Layout matching mockup) */}
              {activeTab === 'dashboard' && (
                <>
                  <KpiCardsRow matches={allMatches} summary={summary} />

                  <div className="grid grid-cols-1 xl:grid-cols-[1fr_340px] gap-4 items-start">
                    <div className="space-y-4 min-w-0">
                      <MasterTable
                        title="Auditorías Recientes por Encuentro"
                        matches={filteredMatches}
                        emptyMessage={dayData?.empty_message || null}
                        onSelectMatch={handleSelectMatch}
                        onReaudit={handleReaudit}
                        onPickChange={handlePickFromTable}
                        onOpenResolve={(m) => setResolveTarget(m)}
                        onFetchCalendar={handleFetchCalendar}
                        busyId={busyId}
                      />
                      <BreakdownBarsCard matches={allMatches} />
                    </div>

                    <div className="space-y-4">
                      <AlertsWidget
                        matches={allMatches}
                        onSelectMatch={handleSelectMatch}
                        onOpenResolve={(m) => setResolveTarget(m)}
                      />
                      <ScheduleWidget matches={allMatches} onSelectMatch={handleSelectMatch} />
                      <QualityDonutCard summary={summary} />
                    </div>
                  </div>
                </>
              )}

              {/* VIEW: Matches / Escalera / Superlibre / Settlement */}
              {(activeTab === 'matches' ||
                activeTab === 'escalera' ||
                activeTab === 'superlibre' ||
                activeTab === 'settlement') && (
                <MasterTable
                  title={sectionHeading[activeTab]}
                  matches={filteredMatches}
                  emptyMessage={
                    activeTab === 'settlement'
                      ? 'No hay partidos finalizados ni picks congelados para liquidar.'
                      : dayData?.empty_message || 'Sin eventos para este filtro.'
                  }
                  onSelectMatch={handleSelectMatch}
                  onReaudit={handleReaudit}
                  onPickChange={handlePickFromTable}
                  onOpenResolve={(m) => setResolveTarget(m)}
                  onFetchCalendar={handleFetchCalendar}
                  busyId={busyId}
                />
              )}

              {/* VIEW: Alertas y Radar */}
              {activeTab === 'radar' && (
                <div className="space-y-4">
                  <div className="rounded-xl bg-[#16202A] border border-[#243240] p-4 flex items-center gap-3 text-xs text-slate-300">
                    <Radar className="w-5 h-5 text-[#2DD4BF] shrink-0" />
                    <div>
                      Entra a cualquier partido y pulsa <strong className="text-white">Escanear Radar (24–48h)</strong> dentro del{' '}
                      <strong className="text-[#2DD4BF]">Bloque 2</strong> para consultar noticias de bajas, rotaciones o clima como filtro de veto sin alterar Poisson ni No-Vig.
                    </div>
                  </div>
                  <AlertsWidget
                    matches={allMatches}
                    onSelectMatch={handleSelectMatch}
                    onOpenResolve={(m) => setResolveTarget(m)}
                  />
                  <MasterTable
                    title="Partidos con Alertas o Para Revisar"
                    matches={filteredMatches}
                    emptyMessage="No hay alertas activas en esta jornada."
                    onSelectMatch={handleSelectMatch}
                    onReaudit={handleReaudit}
                    onPickChange={handlePickFromTable}
                    onOpenResolve={(m) => setResolveTarget(m)}
                    busyId={busyId}
                  />
                </div>
              )}

              {/* VIEW: Aliases y Enlaces */}
              {activeTab === 'aliases' && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-4">
                    <div className="flex items-center gap-2">
                      <Link2 className="w-4 h-4 text-[#2DD4BF]" />
                      <h3 className="text-sm font-bold text-white">Diccionario Persistente (aliases.json)</h3>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <input
                        value={newAliasOp}
                        onChange={(e) => setNewAliasOp(e.target.value)}
                        placeholder="Alias operador (ej. Man Utd)"
                        className="flex-1 min-w-[140px] px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
                      />
                      <input
                        value={newAliasCanonical}
                        onChange={(e) => setNewAliasCanonical(e.target.value)}
                        placeholder="Nombre SofaScore (ej. Manchester United)"
                        className="flex-1 min-w-[160px] px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-white focus:outline-none focus:border-[#2DD4BF]"
                      />
                      <button
                        onClick={handleAddAlias}
                        className="px-3.5 py-1.5 rounded-lg bg-[#27A995] hover:bg-[#2DD4BF] hover:text-slate-950 text-xs font-bold text-white cursor-pointer"
                      >
                        Guardar
                      </button>
                    </div>
                    <div className="divide-y divide-[#202D3A] border border-[#243240] rounded-lg overflow-hidden max-h-[380px] overflow-y-auto">
                      {Object.entries(aliases).map(([k, v]) => (
                        <div key={k} className="px-3.5 py-2 flex items-center justify-between text-xs bg-[#0F171E]/60">
                          <span className="text-slate-400 font-mono">{k}</span>
                          <span className="text-emerald-300 font-semibold">→ {v}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl bg-[#16202A] border border-[#243240] p-5 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold text-white">Cola REVISAR_MATCH</h3>
                      <button
                        onClick={() => loadDay(selectedDate)}
                        className="p-1.5 rounded-lg hover:bg-[#1B2733] text-slate-400 cursor-pointer"
                      >
                        <RotateCw className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    {allMatches.filter((m) => m.estado_emparejamiento === 'REVISAR_MATCH').length === 0 ? (
                      <p className="text-xs text-slate-400">Todos los partidos están emparejados correctamente.</p>
                    ) : (
                      allMatches
                        .filter((m) => m.estado_emparejamiento === 'REVISAR_MATCH')
                        .map((m) => (
                          <div
                            key={m.id}
                            className="p-3 rounded-lg bg-[#0F171E] border border-rose-500/35 flex items-center justify-between gap-3"
                          >
                            <div className="text-xs">
                              <div className="font-semibold text-white">{m.partido}</div>
                              <div className="text-[11px] text-slate-400">
                                Operador: {m.operator_match_name || '—'}
                              </div>
                            </div>
                            <button
                              onClick={() => setResolveTarget(m)}
                              className="px-3 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 text-xs font-semibold text-rose-200 cursor-pointer"
                            >
                              Enlazar
                            </button>
                          </div>
                        ))
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </main>

        <footer className="border-t border-[#22303C] bg-[#141D26]/60 py-3.5 px-4 sm:px-6 mt-4">
          <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="text-[11px] text-slate-500">
              Auditor Deportivo Pro · Uso estrictamente informativo y analítico. No realiza apuestas ni interactúa con cuentas transaccionales.
            </div>
            <MaxivDeveloperCredit variant="dark" />
          </div>
        </footer>
      </div>

      <ManualIngestModal
        open={showNewModal}
        defaultDate={selectedDate}
        onClose={() => setShowNewModal(false)}
        onCreated={async (id) => {
          await loadDay(selectedDate);
          await handleSelectMatch(id);
          notify('Nueva auditoría registrada en SQLite.', 'ok');
        }}
      />

      <AuditConfirmModal
        open={showAuditModal}
        pendingCount={summary.pendientes}
        cachedCount={summary.en_cache}
        onClose={() => setShowAuditModal(false)}
        onConfirm={handleAuditAll}
      />

      <ResolveMatchModal
        match={resolveTarget}
        onClose={() => setResolveTarget(null)}
        onResolve={handleResolveMatch}
      />
    </div>
  );
}

export default App;
