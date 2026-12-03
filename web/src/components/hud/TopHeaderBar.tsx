import React, { useEffect, useState } from 'react';
import { Maximize2, Menu, Minus, X } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';

export const TopHeaderBar: React.FC<{ onToggleNav?: () => void }> = ({ onToggleNav }) => {
  const { backendOnline, wsConnected, emergencyStop } = useBablooWebStore();
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const toggleMaximize = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.();
    } else {
      document.exitFullscreen?.();
    }
  };

  const handleMinimize = () => {
    if (document.fullscreenElement) {
      document.exitFullscreen?.();
    }
  };

  const allOnline = backendOnline && wsConnected;

  return (
    <header className="h-14 shrink-0 border-b border-[#FFD36A]/20 bg-[#050608]/85 backdrop-blur-md px-4 flex items-center justify-between gap-3">
      {/* Left: Menu Toggle + SB Gold Emblem + BABLOO Branding */}
      <div className="flex items-center gap-3 shrink-0">
        {onToggleNav && (
          <button
            onClick={onToggleNav}
            title="Toggle Navigation"
            aria-label="Toggle Navigation"
            className="p-1.5 rounded border border-[#FFD36A]/25 bg-[#0B0D10]/70 text-[#FFE9A6] hover:border-[#FFD36A]/60"
          >
            <Menu className="h-4 w-4" />
          </button>
        )}
        <svg viewBox="0 0 56 56" className="h-9 w-9 shrink-0" aria-label="SB Logo">
          <circle cx="28" cy="30" r="23" fill="#0B0D10" stroke="rgba(255,211,106,0.55)" strokeWidth="1.2" />
          <path d="M17 17 L20 9 L28 14 L36 9 L39 17 Z" fill="#FFB52E" stroke="#FFE9A6" strokeWidth="0.9" />
          <text x="14" y="40" fill="#FFF8E8" fontSize="21" fontWeight="700" fontFamily="ui-sans-serif, system-ui">
            S
          </text>
          <text x="29" y="40" fill="#FFD36A" fontSize="21" fontWeight="700" fontFamily="ui-sans-serif, system-ui">
            B
          </text>
        </svg>

        <div className="h-7 w-[1px] bg-[#FFD36A]/25" />

        <div>
          <div className="font-orbitron text-lg font-medium tracking-[0.28em] text-[#8fb8bf] leading-none">
            BABLOO
          </div>
          <div className="font-rajdhani text-[9px] font-semibold tracking-[0.28em] text-[#f6b93b] mt-1 uppercase">
            HOLOGRAPHIC AI OS
          </div>
        </div>
      </div>

      {/* Center Tagline */}
      <div className="hidden lg:flex items-center gap-3 px-4 py-1 rounded-full border border-[#FFD36A]/20 bg-[#0B0D10]/60">
        <span className="text-[#FFB52E] text-[10px] tracking-[0.3em] select-none">///</span>
        <span className="text-[11px] font-light tracking-[0.14em] text-[#FFE9A6]">
          Just Ask... I&apos;m Here to Help You
        </span>
        <span className="text-[#FFB52E] text-[10px] tracking-[0.3em] select-none">///</span>
      </div>

      {/* Right: Online Status + Digital Clock */}
      <div className="flex items-center gap-3 shrink-0">
        <div className="hidden sm:flex items-center gap-2 px-3 py-1 rounded-full border border-[#FFD36A]/25 bg-[#0B0D10]/70">
          <span
            className={`h-2 w-2 rounded-full ${
              allOnline
                ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.85)]'
                : backendOnline
                  ? 'bg-[#FFD36A]'
                  : 'bg-red-500'
            }`}
          />
          <span className="text-[10px] tracking-[0.14em] uppercase text-[#FFF8E8]">
            {allOnline ? 'Systems Online' : backendOnline ? 'Core Ready' : 'Offline'}
          </span>
        </div>

        <div className="text-right leading-tight">
          <div className="text-xs font-mono text-[#FFE9A6] tabular-nums">
            {now.toLocaleTimeString()}
          </div>
          <div className="text-[9px] text-[#FFD36A]/70">
            {now.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}
          </div>
        </div>

        <div className="hidden sm:flex items-center gap-1 border-l border-[#FFD36A]/20 pl-2">
          <button
            onClick={handleMinimize}
            title="Exit Fullscreen"
            className="p-1 text-[#FFE9A6]/70 hover:text-[#FFF8E8]"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={toggleMaximize}
            title="Fullscreen"
            className="p-1 text-[#FFE9A6]/70 hover:text-[#FFF8E8]"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={emergencyStop}
            title="Emergency Stop"
            className="p-1 text-red-400/80 hover:text-red-300"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
};
