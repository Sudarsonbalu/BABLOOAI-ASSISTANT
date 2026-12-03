import React from 'react';
import { Activity, Battery, Cpu, ShieldAlert, ShieldCheck, Wifi } from 'lucide-react';
import { useBablooWebStore } from '../../stores/useBablooWebStore';

interface GaugeProps {
  label: string;
  value: number | null | undefined;
  color: string;
}

const CircularGauge: React.FC<GaugeProps> = ({ label, value }) => {
  const hasValue = typeof value === 'number' && !Number.isNaN(value);
  const clamped = hasValue ? Math.max(0, Math.min(100, value)) : 0;

  return (
    <div className="flex flex-col items-center justify-center">
      <div
        className="hud-conic-gauge"
        style={{ '--p': hasValue ? clamped : 0 } as React.CSSProperties}
      >
        <div className="leading-tight">
          <div className="text-[9px] tracking-wider text-[#8fa3ad] uppercase">{label}</div>
          <div className="text-[11px] font-semibold text-[#e8eef2]">
            {hasValue ? `${Math.round(clamped)}%` : 'N/A'}
          </div>
        </div>
      </div>
    </div>
  );
};

export const TelemetryRightPanel: React.FC = () => {
  const { telemetry, paired, backendOnline, health, autonomyConfig, confirmations } = useBablooWebStore();

  const isAvailable = Boolean(telemetry?.available);
  const agentOnline = Boolean(health?.windows_agent_online);
  const securityVerified = paired && backendOnline && !autonomyConfig?.emergency_halted;

  return (
    <aside className="w-full lg:w-72 shrink-0 flex flex-col justify-between gap-3 p-3 overflow-y-auto">
      {/* System Telemetry Floating Panel */}
      <div className="holo-floating-panel rounded-lg p-3.5 space-y-3">
        <div className="flex items-center justify-between border-b border-[#FFD36A]/20 pb-2">
          <span className="text-[11px] font-medium tracking-[0.18em] uppercase text-[#FFE9A6] flex items-center gap-2">
            <Cpu className="h-3.5 w-3.5 text-[#FFD36A]" /> Telemetry
          </span>
          <Activity className={`h-3.5 w-3.5 ${isAvailable ? 'text-emerald-400' : 'text-[#FFD36A]/40'}`} />
        </div>

        <div className="grid grid-cols-3 gap-2 py-1">
          <CircularGauge label="CPU" value={isAvailable ? telemetry?.cpu_percent : null} color="#FFD36A" />
          <CircularGauge label="RAM" value={isAvailable ? telemetry?.ram_percent : null} color="#FFB52E" />
          <CircularGauge label="GPU" value={isAvailable ? telemetry?.gpu_percent : null} color="#FFE9A6" />
        </div>

        <div className="space-y-2 text-[11px] pt-2 border-t border-[#FFD36A]/15">
          <div className="flex items-center justify-between">
            <span className="text-[#FFE9A6]/70 flex items-center gap-1.5">
              <Wifi className="h-3 w-3 text-[#FFD36A]" /> Network
            </span>
            <span className="font-mono text-[#FFF8E8]">
              {isAvailable && typeof telemetry?.net_up_kbps === 'number'
                ? `${telemetry.net_up_kbps.toFixed(1)}↑ ${telemetry.net_down_kbps?.toFixed(1) ?? '0.0'}↓`
                : 'Standby'}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[#FFE9A6]/70 flex items-center gap-1.5">
              <Battery className="h-3 w-3 text-[#FFB52E]" /> Battery
            </span>
            <span className="font-mono text-[#FFF8E8]">
              {isAvailable && typeof telemetry?.battery_percent === 'number'
                ? `${Math.round(telemetry.battery_percent)}%`
                : 'N/A'}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[#FFE9A6]/70">Windows Agent</span>
            <span className="flex items-center gap-1.5 font-medium">
              <span
                className={`h-2 w-2 rounded-full ${
                  agentOnline ? 'bg-emerald-400' : 'bg-red-500/80'
                }`}
              />
              <span className={agentOnline ? 'text-emerald-300' : 'text-red-300'}>
                {agentOnline ? 'Connected' : 'Offline'}
              </span>
            </span>
          </div>
        </div>
      </div>

      {/* Security & AI Brain Status Floating Panel */}
      <div className="holo-floating-panel rounded-lg p-3.5 space-y-2">
        <div className="flex items-center justify-between border-b border-[#FFD36A]/20 pb-2">
          <span className="text-[11px] font-medium tracking-[0.18em] uppercase text-[#FFE9A6]">
            Core Status
          </span>
          {securityVerified ? (
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          ) : (
            <ShieldAlert className="h-4 w-4 text-red-400" />
          )}
        </div>
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-[#FFE9A6]/70">AI Brain</span>
          <span className={health?.providers.gemini?.connected ? 'text-emerald-300' : 'text-red-300'}>
            {health?.providers.gemini?.connected ? 'Gemini Connected' : 'Disconnected'}
          </span>
        </div>
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-[#FFE9A6]/70">Security</span>
          <span className={securityVerified ? 'text-emerald-300' : 'text-red-300'}>
            {autonomyConfig?.emergency_halted
              ? 'Emergency Halted'
              : securityVerified
                ? 'Protected'
                : 'Unpaired'}
          </span>
        </div>
        {confirmations.length > 0 && (
          <div className="text-[10px] text-[#FFD36A] pt-1">
            {confirmations.length} confirmation(s) pending
          </div>
        )}
      </div>
    </aside>
  );
};
