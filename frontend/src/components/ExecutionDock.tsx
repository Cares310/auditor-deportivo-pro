import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Cpu, Pause, Play, Square } from 'lucide-react';

export interface DockState {
  active: boolean;
  label: string;
  current: number;
  total: number;
  ramMb: number;
  jitterText: string;
  paused: boolean;
  logs: string[];
}

interface ExecutionDockProps {
  dock: DockState;
  onTogglePause: () => void;
  onStop: () => void;
}

export const ExecutionDock: React.FC<ExecutionDockProps> = ({
  dock,
  onTogglePause,
  onStop,
}) => {
  const [expanded, setExpanded] = useState(false);

  // Permanece completamente oculto (display: none / null) en reposo
  if (!dock.active) return null;

  const pct = dock.total > 0 ? Math.min(100, Math.round((dock.current / dock.total) * 100)) : 35;

  return (
    <div
      className={`fixed bottom-0 left-0 lg:left-[240px] right-0 z-40 bg-[#141D26]/98 backdrop-blur-md border-t border-[#243240] shadow-2xl transition-all duration-200 ${
        expanded ? 'h-[180px]' : 'h-[48px]'
      }`}
    >
      {/* Top 3px linear progress bar */}
      <div className="h-[3px] w-full bg-[#243240]">
        <div
          className="h-full bg-gradient-to-r from-[#27A995] to-[#34D399] transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* Main 45px bar */}
      <div className="h-[45px] px-4 sm:px-6 flex items-center justify-between gap-3">
        <button
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-3 text-left min-w-0 cursor-pointer flex-1"
        >
          <span className="w-2 h-2 rounded-full bg-[#2DD4BF] animate-pulse shrink-0" />
          <span className="text-xs font-semibold text-white truncate">
            {dock.label}
          </span>
          <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#0F171E] border border-[#243240] text-[10px] text-slate-300 tabular-nums shrink-0">
            <Cpu className="w-3 h-3 text-[#2DD4BF]" />
            RAM Aislada: {dock.ramMb > 0 ? `${dock.ramMb.toFixed(0)} MB` : 'Local'}
          </span>
          <span className="hidden md:inline text-[11px] text-slate-400 shrink-0">
            {dock.jitterText}
          </span>
          {expanded ? (
            <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
          ) : (
            <ChevronUp className="w-4 h-4 text-slate-400 shrink-0" />
          )}
        </button>

        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={onTogglePause}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#1B2733] hover:bg-[#243240] border border-[#2E4052] text-[11px] font-semibold text-slate-200 cursor-pointer"
          >
            {dock.paused ? <Play className="w-3 h-3 text-emerald-400" /> : <Pause className="w-3 h-3 text-amber-300" />}
            {dock.paused ? 'Reanudar' : 'Pausar'}
          </button>
          <button
            onClick={() => {
              const remaining = Math.max(0, dock.total - dock.current);
              if (remaining > 3) {
                const ok = window.confirm(
                  `Quedan ${remaining} partidos pendientes en la cola. ¿Seguro que deseas detenerla?`
                );
                if (!ok) return;
              }
              onStop();
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-[11px] font-semibold text-rose-300 cursor-pointer"
          >
            <Square className="w-3 h-3 fill-current" />
            Detener
          </button>
        </div>
      </div>

      {/* Expanded log drawer */}
      {expanded && (
        <div className="px-4 sm:px-6 py-2.5 border-t border-[#22303C] bg-[#0F171E] h-[132px] overflow-y-auto font-mono text-[11px] text-slate-300 space-y-1">
          {dock.logs.length ? (
            dock.logs.map((ln, idx) => (
              <div key={idx} className="truncate">
                <span className="text-[#2DD4BF] mr-2">›</span>
                {ln}
              </div>
            ))
          ) : (
            <div className="text-slate-500">Cola en ejecución…</div>
          )}
        </div>
      )}
    </div>
  );
};
