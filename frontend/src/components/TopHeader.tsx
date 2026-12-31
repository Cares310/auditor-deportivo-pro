import React, { useEffect, useState } from 'react';
import { Bell, Calendar, DownloadCloud, Search, ShieldAlert } from 'lucide-react';
import { SystemStatus } from '../types';

interface TopHeaderProps {
  searchQuery: string;
  onSearchChange: (q: string) => void;
  selectedDate: string;
  todayDate: string;
  tomorrowDate: string;
  availableDates: string[];
  onDateChange: (d: string) => void;
  selectedLeague: string;
  leagues: string[];
  onLeagueChange: (lg: string) => void;
  alertCount: number;
  onClickBell: () => void;
  onClickUpdate: () => void;
  hasUpdate: boolean;
  systemStatus: SystemStatus | null;
  onResumeSystem: () => void;
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  searchQuery,
  onSearchChange,
  selectedDate,
  todayDate,
  tomorrowDate,
  availableDates,
  onDateChange,
  selectedLeague,
  leagues,
  onLeagueChange,
  alertCount,
  onClickBell,
  onClickUpdate,
  hasUpdate,
  systemStatus,
  onResumeSystem,
}) => {
  const [clock, setClock] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setClock(new Date()), 30000);
    return () => clearInterval(id);
  }, []);

  const dateLabel = clock.toLocaleDateString('es-ES', {
    weekday: 'short',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
  const timeLabel = clock.toLocaleTimeString('es-ES', {
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <header className="sticky top-0 z-30 bg-[#141D26]/95 backdrop-blur-md border-b border-[#22303C]">
      {(systemStatus?.state === 'PAUSADO_ANTIBOT' || systemStatus?.state === 'PAUSADO_AUTENTICACION') && (
        <div className={`border-b px-5 py-2 flex items-center justify-between gap-3 ${
          systemStatus.state === 'PAUSADO_AUTENTICACION'
            ? 'bg-sky-500/15 border-sky-500/40'
            : 'bg-amber-500/15 border-amber-500/40'
        }`}>
          <div className={`flex items-center gap-2 text-xs font-medium ${
            systemStatus.state === 'PAUSADO_AUTENTICACION' ? 'text-sky-200' : 'text-amber-200'
          }`}>
            <ShieldAlert className={`w-4 h-4 shrink-0 ${
              systemStatus.state === 'PAUSADO_AUTENTICACION' ? 'text-sky-400' : 'text-amber-400'
            }`} />
            <span>
              <strong>{systemStatus.state}:</strong>{' '}
              {systemStatus.pause_reason ||
                (systemStatus.state === 'PAUSADO_AUTENTICACION'
                  ? 'Inicia sesión en tu cuenta PRO de SofaScore en la ventana aislada antes de reanudar.'
                  : 'Reto detectado en Chromium. Resuelve el captcha manualmente antes de reanudar.')}
            </span>
          </div>
          <button
            onClick={onResumeSystem}
            className={`px-3 py-1 rounded-md text-slate-950 text-xs font-bold transition-colors cursor-pointer ${
              systemStatus.state === 'PAUSADO_AUTENTICACION'
                ? 'bg-sky-400 hover:bg-sky-300'
                : 'bg-amber-500 hover:bg-amber-400'
            }`}
          >
            Reanudar lote
          </button>
        </div>
      )}

      <div className="px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
        {/* Search */}
        <div className="relative flex-1 max-w-md min-w-[160px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Buscar partidos, ligas, picks..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#0F171E] border border-[#243240] text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-[#2DD4BF]/70 transition-colors"
          />
        </div>

        {/* Date quick switcher (Hoy / Mañana) & League filters */}
        <div className="hidden md:flex items-center gap-2">
          <div className="inline-flex rounded-lg bg-[#0F171E] border border-[#243240] p-0.5 text-[11px] font-semibold">
            <button
              onClick={() => onDateChange(todayDate)}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                selectedDate === todayDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Hoy
            </button>
            <button
              onClick={() => onDateChange(tomorrowDate)}
              className={`px-2.5 py-1 rounded-md transition-colors cursor-pointer ${
                selectedDate === tomorrowDate ? 'bg-[#27A995] text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Mañana
            </button>
          </div>

          <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240]">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => onDateChange(e.target.value)}
              list="header-dates"
              className="bg-transparent text-xs font-semibold text-slate-100 tabular-nums focus:outline-none cursor-pointer"
            />
            <datalist id="header-dates">
              {availableDates.map((d) => (
                <option key={d} value={d} />
              ))}
            </datalist>
          </div>

          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0F171E] border border-[#243240]">
            <span className="text-[10px] uppercase tracking-wider text-slate-500 font-semibold">Liga</span>
            <select
              value={selectedLeague}
              onChange={(e) => onLeagueChange(e.target.value)}
              className="bg-transparent text-xs font-semibold text-slate-100 focus:outline-none cursor-pointer"
            >
              {leagues.map((lg) => (
                <option key={lg} value={lg} className="bg-[#141D26] text-slate-100">
                  {lg}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Right status cluster */}
        <div className="flex items-center gap-3">
          <button
            onClick={onClickBell}
            className="relative p-2 rounded-lg hover:bg-[#1B2733] text-slate-300 transition-colors cursor-pointer"
            title="Ver alertas y Radar"
          >
            <Bell className="w-4 h-4" />
            {alertCount > 0 && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-rose-500 ring-2 ring-[#141D26]" />
            )}
          </button>

          <button
            onClick={onClickUpdate}
            className={`relative inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold transition-colors cursor-pointer ${
              hasUpdate
                ? 'bg-[#27A995]/20 border-[#2DD4BF] text-[#5EEAD4] hover:bg-[#27A995]/30'
                : 'bg-[#0F171E] border-[#243240] text-slate-300 hover:bg-[#1B2733]'
            }`}
            title="Buscar o descargar actualización desde GitHub Releases"
          >
            <DownloadCloud className="w-3.5 h-3.5" />
            <span>Actualizar</span>
            {hasUpdate && <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />}
          </button>

          {systemStatus?.state === 'PAUSADO_ANTIBOT' ? (
            <button
              onClick={onResumeSystem}
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/40 text-[11px] font-semibold text-amber-300 cursor-pointer"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
              Pausado
            </button>
          ) : (
            <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-[11px] font-semibold text-emerald-300">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              Sincronizado
            </span>
          )}

          <div className="hidden xl:flex items-center gap-2 pl-2 border-l border-[#243240] text-right">
            <Calendar className="w-4 h-4 text-slate-400" />
            <div className="leading-tight">
              <div className="text-[11px] font-semibold text-slate-200 capitalize">{dateLabel}</div>
              <div className="text-[10px] text-slate-400 tabular-nums">{timeLabel}</div>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
