import React from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  FileSpreadsheet,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { SystemStatus } from '../types';

interface TopToolbarProps {
  selectedDate: string;
  availableDates: string[];
  onDateChange: (date: string) => void;
  selectedLeague: string;
  leagues: string[];
  onLeagueChange: (league: string) => void;
  pendingCount: number;
  cachedCount: number;
  pendingSettleCount: number;
  onFetchCalendar: () => void;
  onOpenAuditAll: () => void;
  onSettle: () => void;
  onOpenNewAudit: () => void;
  excelUrl: string;
  systemStatus: SystemStatus | null;
  onResumeSystem: () => void;
  loading: boolean;
}

export const TopToolbar: React.FC<TopToolbarProps> = ({
  selectedDate,
  availableDates,
  onDateChange,
  selectedLeague,
  leagues,
  onLeagueChange,
  pendingCount,
  pendingSettleCount,
  onFetchCalendar,
  onOpenAuditAll,
  onSettle,
  onOpenNewAudit,
  excelUrl,
  systemStatus,
  onResumeSystem,
  loading,
}) => {
  return (
    <header className="sticky top-0 z-30 border-b border-[#242D42] bg-[#0B0E14]/95 backdrop-blur-md">
      {systemStatus?.state === 'PAUSADO_ANTIBOT' && (
        <div className="bg-amber-500/15 border-b border-amber-500/40 px-4 py-2 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-amber-200 text-xs font-medium">
            <ShieldAlert className="w-4 h-4 shrink-0 text-amber-400" />
            <span>
              <strong>PAUSADO_ANTIBOT:</strong> {systemStatus.pause_reason || 'Reto detectado en Chromium.'} Resuelve el captcha manualmente antes de reanudar.
            </span>
          </div>
          <button
            onClick={onResumeSystem}
            className="px-3 py-1 rounded-md bg-amber-500 text-slate-950 text-xs font-bold hover:bg-amber-400 transition-colors cursor-pointer"
          >
            Reanudar lote
          </button>
        </div>
      )}

      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#2997FF] to-[#0055B8] flex items-center justify-center shadow-lg shadow-sky-500/15 border border-white/15">
              <span className="text-sm font-black tracking-tight text-white">AD</span>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">
                  Auditor Deportivo <span className="text-[#2997FF]">Pro</span>
                </h1>
                <span className="hidden sm:inline-flex items-center px-1.5 py-0.5 rounded bg-white/[0.06] border border-white/10 text-[10px] font-semibold text-slate-300">
                  SofaScore IA + TriunfoBet
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                El sistema calcula, audita y califica · Tú decides y sellas
              </p>
            </div>
          </div>

          {/* Primary Actions */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex items-center">
              <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 pointer-events-none" />
              <input
                type="date"
                value={selectedDate}
                onChange={(e) => onDateChange(e.target.value)}
                list="available-dates"
                className="pl-8 pr-2.5 py-1.5 rounded-lg bg-[#131823] border border-[#242D42] text-xs font-medium text-slate-100 tabular-nums focus:outline-none focus:border-[#2997FF]"
              />
              <datalist id="available-dates">
                {availableDates.map((d) => (
                  <option key={d} value={d} />
                ))}
              </datalist>
            </div>

            <button
              onClick={onFetchCalendar}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1B2232] hover:bg-[#242D42] border border-[#2E3A54] text-xs font-semibold text-slate-100 transition-colors cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#2997FF] ${loading ? 'animate-spin' : ''}`} />
              Calendario / Agenda
            </button>

            <button
              onClick={onOpenAuditAll}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2997FF] hover:bg-[#1E88E5] text-xs font-semibold text-white transition-colors shadow-sm cursor-pointer disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              Auditar todos
              {pendingCount > 0 && (
                <span className="ml-0.5 px-1.5 py-0.2 rounded-full bg-white/20 text-[10px] tabular-nums">
                  {pendingCount}
                </span>
              )}
            </button>

            <button
              onClick={onSettle}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-xs font-semibold text-emerald-300 transition-colors cursor-pointer disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Liquidar / Verificar
              {pendingSettleCount > 0 && (
                <span className="px-1.5 rounded-full bg-emerald-500/25 text-[10px] tabular-nums">
                  {pendingSettleCount}
                </span>
              )}
            </button>

            <button
              onClick={onOpenNewAudit}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#131823] hover:bg-[#1B2232] border border-[#242D42] text-xs font-semibold text-slate-200 transition-colors cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5 text-[#2997FF]" />
              Nueva Auditoría
            </button>

            <a
              href={excelUrl}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#131823] hover:bg-[#1B2232] border border-[#242D42] text-xs font-semibold text-emerald-300 transition-colors"
            >
              <FileSpreadsheet className="w-3.5 h-3.5" />
              Excel
            </a>
          </div>
        </div>

        {/* League Filter Chips & System Status */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {leagues.map((lg) => (
              <button
                key={lg}
                onClick={() => onLeagueChange(lg)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold transition-colors cursor-pointer border ${
                  selectedLeague === lg
                    ? 'bg-[#2997FF]/20 border-[#2997FF]/60 text-sky-200'
                    : 'bg-[#131823] border-[#242D42] text-slate-400 hover:text-slate-200'
                }`}
              >
                {lg}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 text-[11px] text-slate-400">
            {systemStatus && !systemStatus.playwright_installed && (
              <span className="inline-flex items-center gap-1 text-amber-300/90" title={systemStatus.last_log}>
                <AlertTriangle className="w-3 h-3" />
                Modo Capturas / Manual
              </span>
            )}
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-[#131823] border border-[#242D42]">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              SQLite local (&lt;1s)
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};
