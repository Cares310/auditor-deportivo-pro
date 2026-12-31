import React from 'react';
import {
  Activity,
  CheckCircle2,
  ClipboardList,
  Home,
  Layers,
  Link2,
  Radar,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';

export type NavTab =
  | 'dashboard'
  | 'matches'
  | 'escalera'
  | 'superlibre'
  | 'radar'
  | 'settlement'
  | 'aliases';

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  alertCount: number;
  pendingSettleCount: number;
  reviewMatchCount: number;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: React.FC<{ className?: string }> }[] = [
  { id: 'dashboard', label: 'Panel Principal', icon: Home },
  { id: 'matches', label: 'Partidos / Jornada', icon: ClipboardList },
  { id: 'escalera', label: 'Bloque 7 · Escalera', icon: ShieldCheck },
  { id: 'superlibre', label: 'Bloque 8 · Superlibre', icon: TrendingUp },
  { id: 'radar', label: 'Alertas y Radar', icon: Radar },
  { id: 'settlement', label: 'Liquidación y Cierre', icon: CheckCircle2 },
  { id: 'aliases', label: 'Aliases y Enlaces', icon: Link2 },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  alertCount,
  pendingSettleCount,
  reviewMatchCount,
}) => {
  const getBadge = (id: NavTab) => {
    if (id === 'radar' && alertCount > 0) return alertCount;
    if (id === 'settlement' && pendingSettleCount > 0) return pendingSettleCount;
    if (id === 'aliases' && reviewMatchCount > 0) return reviewMatchCount;
    return 0;
  };

  return (
    <aside className="hidden lg:flex w-[238px] shrink-0 flex-col bg-[#141D26] border-r border-[#22303C] min-h-screen sticky top-0 h-screen">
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
            SofaScore IA + TriunfoBet v1.0
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          const badge = getBadge(item.id);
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
              {badge > 0 && (
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold tabular-nums ${
                    item.id === 'radar'
                      ? 'bg-amber-500/20 text-amber-300'
                      : item.id === 'aliases'
                      ? 'bg-rose-500/20 text-rose-300'
                      : 'bg-[#27A995]/20 text-[#2DD4BF]'
                  }`}
                >
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Bottom local engine status card */}
      <div className="p-3 border-t border-[#22303C]/80">
        <div className="flex items-center gap-3 px-2.5 py-2.5 rounded-xl bg-[#16202A] border border-[#243240]">
          <div className="w-9 h-9 rounded-full bg-gradient-to-br from-[#27A995] to-[#115E59] flex items-center justify-center shrink-0 border border-[#2DD4BF]/30">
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
