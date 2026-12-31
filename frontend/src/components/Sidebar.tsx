import React from 'react';
import {
  Activity,
  AlertTriangle,
  Archive,
  Calendar,
  Home,
  Layers,
  Settings,
} from 'lucide-react';

export type NavTab =
  | 'inicio'
  | 'resumen'
  | 'historial'
  | 'excepciones'
  | 'configuracion';

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  exceptionsCount: number;
}

const TOP_ITEMS: { id: NavTab; label: string; icon: React.FC<{ className?: string }> }[] = [
  { id: 'inicio', label: 'Inicio / Dashboard', icon: Home },
  { id: 'resumen', label: 'Resumen del Día', icon: Calendar },
  { id: 'historial', label: 'Historial y Balance', icon: Archive },
  { id: 'excepciones', label: 'Excepciones / Revisión', icon: AlertTriangle },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  exceptionsCount,
}) => {
  return (
    <aside className="hidden lg:flex w-[240px] shrink-0 flex-col bg-[#141D26] border-r border-[#22303C] min-h-screen sticky top-0 h-screen select-none">
      {/* Brand header */}
      <div className="px-4 py-5 border-b border-[#22303C]/80 flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#2DD4BF]/25 to-[#27A995]/10 border border-[#2DD4BF]/40 flex items-center justify-center shrink-0">
          <Activity className="w-5 h-5 text-[#2DD4BF]" />
        </div>
        <div className="min-w-0">
          <div className="text-[15px] font-bold tracking-tight text-white leading-tight truncate">
            Auditor Deportivo
          </div>
          <div className="text-[10px] text-slate-400 truncate mt-0.5">
            SofaScore IA + TriunfoBet v1.1
          </div>
        </div>
      </div>

      {/* Main 4 Navigation Items */}
      <nav className="flex-1 px-3 py-4 space-y-1.5 overflow-y-auto">
        {TOP_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          const showBadge = item.id === 'excepciones' && exceptionsCount > 0;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors cursor-pointer ${
                active
                  ? 'bg-[#223342] text-white border border-[#2E4658] shadow-sm'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-[#1B2733] border border-transparent'
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#2DD4BF]' : 'text-slate-400'}`} />
                <span className="truncate">{item.label}</span>
              </span>
              {showBadge && (
                <span className="px-1.5 py-0.5 rounded-full text-[10px] font-bold tabular-nums bg-amber-500/20 text-amber-300 border border-amber-500/35">
                  {exceptionsCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Pinned Bottom: Configuración + Engine Status */}
      <div className="px-3 pb-3 pt-2 border-t border-[#22303C]/80 space-y-2.5">
        <button
          onClick={() => onSelectTab('configuracion')}
          className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors cursor-pointer ${
            activeTab === 'configuracion'
              ? 'bg-[#223342] text-white border border-[#2E4658]'
              : 'text-slate-400 hover:text-slate-100 hover:bg-[#1B2733] border border-transparent'
          }`}
        >
          <Settings className={`w-4 h-4 shrink-0 ${activeTab === 'configuracion' ? 'text-[#2DD4BF]' : 'text-slate-400'}`} />
          <span>Configuración</span>
        </button>

        <div className="flex items-center gap-3 px-2.5 py-2.5 rounded-xl bg-[#16202A] border border-[#243240]">
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#27A995] to-[#115E59] flex items-center justify-center shrink-0 border border-[#2DD4BF]/30">
            <Layers className="w-4 h-4 text-white" />
          </div>
          <div className="min-w-0">
            <div className="text-[10px] text-slate-400 leading-none">Motor Determinista</div>
            <div className="text-xs font-semibold text-white truncate mt-1">SQLite Local</div>
            <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              Conectado · &lt;1s
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
};
