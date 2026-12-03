import React from 'react';
import { User } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';
import type { NavSection } from '../../types/babloo';

const NAV_ITEMS: { id: NavSection; label: string }[] = [
  { id: 'command_center', label: 'Overview' },
  { id: 'ai_brain', label: 'AI Brain' },
  { id: 'voice_center', label: 'Live Voice' },
  { id: 'automation', label: 'Agent' },
  { id: 'files', label: 'Files' },
  { id: 'memory', label: 'Memory' },
  { id: 'knowledge', label: 'Knowledge' },
  { id: 'reasoning', label: 'Reasoning' },
  { id: 'devices', label: 'Devices' },
  { id: 'security', label: 'Activity' },
  { id: 'settings', label: 'Settings' },
];

export const SidebarNav: React.FC = () => {
  const { activeSection, setSection, confirmations, backendOnline } = useBablooWebStore();

  return (
    <aside className="flex flex-col justify-between w-full lg:w-52 shrink-0 p-3 gap-3">
      <nav className="holo-floating-panel rounded-[14px] p-2.5 grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-1 gap-1 flex-1">
        {NAV_ITEMS.map(({ id, label }) => {
          const active = activeSection === id;
          return (
            <button
              key={id}
              onClick={() => setSection(id)}
              className={`hud-nav-item ${active ? 'on' : ''}`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <span className="h-1.5 w-1.5 border border-current rotate-45 shrink-0" />
                <span className="truncate">{label}</span>
              </span>
              {id === 'security' && confirmations.length > 0 && (
                <span className="ml-1 px-1.5 py-0.5 rounded text-[9px] bg-[#ff7a88]/15 text-[#ff7a88] border border-[#ff7a88]/50">
                  {confirmations.length}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Operator Badge */}
      <div className="hidden lg:flex items-center gap-3 p-3 holo-floating-panel rounded-lg">
        <div className="relative h-8 w-8 rounded-full border border-[#FFD36A]/50 bg-[#FFB52E]/10 flex items-center justify-center shrink-0">
          <User className="h-4 w-4 text-[#FFE9A6]" />
          <span
            className={`absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border border-[#050608] ${
              backendOnline ? 'bg-emerald-400' : 'bg-red-500'
            }`}
          />
        </div>
        <div className="min-w-0">
          <div className="text-xs font-medium text-[#FFF8E8] truncate">Sudarson Balu</div>
          <div className="text-[10px] tracking-wider text-[#FFD36A]/75 truncate">OPERATOR</div>
        </div>
      </div>
    </aside>
  );
};
