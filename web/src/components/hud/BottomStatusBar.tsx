import React from 'react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';

export const BottomStatusBar: React.FC = () => {
  const { backendOnline, health } = useBablooWebStore();

  const geminiConnected = Boolean(health?.providers?.gemini?.connected);
  const routerState = health?.providers?.router_state;
  const ollamaAvail = Boolean(health?.providers?.ollama?.available);
  const ollamaModel = health?.providers?.ollama?.model || 'qwen2.5:3b';
  const ollamaActive = health?.providers?.active_provider === 'ollama';

  const geminiLabel = !backendOnline
    ? 'OFFLINE'
    : geminiConnected
      ? 'CONNECTED'
      : routerState === 'GEMINI_QUOTA_EXHAUSTED'
        ? 'QUOTA EXHAUSTED'
        : routerState === 'GEMINI_RATE_LIMITED'
          ? 'RATE LIMITED'
          : 'STANDBY';

  const ollamaLabel = !backendOnline
    ? 'OFFLINE'
    : ollamaActive
      ? `ACTIVE (${ollamaModel})`
      : ollamaAvail
        ? `READY (${ollamaModel})`
        : 'UNAVAILABLE';

  return (
    <footer className="h-8 shrink-0 border-t border-cyan-400/20 bg-[#020712] px-4 flex items-center justify-center gap-6 text-[10px] tracking-wider font-mono">
      <div className="flex items-center gap-1.5">
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            !backendOnline ? 'bg-red-500' : geminiConnected ? 'bg-emerald-400' : 'bg-amber-400'
          }`}
        />
        <span className="text-slate-400">GEMINI:</span>
        <span className={!backendOnline ? 'text-red-400' : geminiConnected ? 'text-emerald-300' : 'text-amber-300'}>
          {geminiLabel}
        </span>
      </div>

      <div className="flex items-center gap-1.5">
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            !backendOnline ? 'bg-red-500' : ollamaActive ? 'bg-amber-300' : ollamaAvail ? 'bg-emerald-400' : 'bg-slate-500'
          }`}
        />
        <span className="text-slate-400">OLLAMA:</span>
        <span
          className={
            !backendOnline
              ? 'text-red-400'
              : ollamaActive
                ? 'text-amber-200'
                : ollamaAvail
                  ? 'text-emerald-300'
                  : 'text-slate-400'
          }
        >
          {ollamaLabel}
        </span>
      </div>
    </footer>
  );
};
