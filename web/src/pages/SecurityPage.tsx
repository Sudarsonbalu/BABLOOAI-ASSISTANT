import React, { useEffect, useState } from 'react';
import { AlertTriangle, Check, ShieldAlert, ShieldCheck, X } from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';
import type { AutonomyConfig, AutonomyMode } from '../types/babloo';

export const SecurityPage: React.FC = () => {
  const {
    confirmations,
    auditLogs,
    privacyMode,
    paired,
    tools,
    resolveConfirmation,
    togglePrivacyMode,
    emergencyStop,
  } = useBablooWebStore();

  const [autonomy, setAutonomy] = useState<AutonomyConfig | null>(null);
  const [trustedAppsInput, setTrustedAppsInput] = useState('');
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!paired) return;
    bablooApi
      .getAutonomy()
      .then((cfg) => {
        setAutonomy(cfg);
        setTrustedAppsInput(cfg.trusted_apps.join(', '));
      })
      .catch(() => {});
  }, [paired]);

  const updateConfig = async (patch: Partial<AutonomyConfig>) => {
    try {
      const updated = await bablooApi.updateAutonomy(patch);
      setAutonomy(updated);
      setTrustedAppsInput(updated.trusted_apps.join(', '));
      setSaveNotice(`Autonomy updated (${updated.mode.replace('_', ' ')}).`);
    } catch (err) {
      setSaveNotice(err instanceof Error ? err.message : 'Failed to update autonomy');
    }
  };

  const toggleTrustedAction = (actionName: string) => {
    if (!autonomy) return;
    const exists = autonomy.trusted_actions.includes(actionName);
    const next = exists
      ? autonomy.trusted_actions.filter((a) => a !== actionName)
      : [...autonomy.trusted_actions, actionName];
    void updateConfig({ trusted_actions: next });
  };

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-cyan-500/20 pb-3">
        <div>
          <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">
            SECURITY & AUTONOMY CENTER
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Configurable Autonomy Modes, granular risk permissions, confirmations & audit logs
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={togglePrivacyMode}
            className={`px-3 py-1.5 border text-xs ${
              privacyMode
                ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                : 'border-cyan-500/40 text-cyan-300'
            }`}
          >
            {privacyMode ? 'Privacy Mode: ON' : 'Privacy Mode: OFF'}
          </button>
          {autonomy?.emergency_halted ? (
            <button
              onClick={async () => {
                const res = await bablooApi.resumeEmergencyStop();
                setAutonomy(res);
                setSaveNotice('Emergency stop cleared.');
              }}
              className="px-3 py-1.5 border border-emerald-500/60 bg-emerald-500/15 text-xs text-emerald-300 flex items-center gap-1"
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Resume Autonomy
            </button>
          ) : (
            <button
              onClick={async () => {
                emergencyStop();
                if (paired) {
                  const res = await bablooApi.triggerEmergencyStop().catch(() => null);
                  if (res) setAutonomy(res);
                }
              }}
              className="px-3 py-1.5 border border-red-500/60 bg-red-500/15 text-xs text-red-300 flex items-center gap-1"
            >
              <ShieldAlert className="h-3.5 w-3.5" /> Emergency Stop
            </button>
          )}
        </div>
      </div>

      {/* Autonomy Mode & Granular Risk Settings */}
      {autonomy && (
        <div className="hud-panel p-4 space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-cyan-300 font-semibold tracking-wider">AUTONOMY MODE</div>
              <div className="text-[11px] text-slate-400">
                Irreversible & financial actions ALWAYS require explicit confirmation.
              </div>
            </div>
            <div className="flex gap-2">
              {(
                [
                  ['supervised', 'Supervised'],
                  ['trusted_autonomy', 'Trusted Autonomy'],
                  ['full_autonomy', 'Full Autonomy'],
                ] as [AutonomyMode, string][]
              ).map(([modeKey, label]) => (
                <button
                  key={modeKey}
                  onClick={() => updateConfig({ mode: modeKey })}
                  className={`px-3 py-1.5 border text-[11px] transition ${
                    autonomy.mode === modeKey
                      ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200 font-semibold'
                      : 'border-slate-700 text-slate-400 hover:text-cyan-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2 border-t border-cyan-500/15">
            <label className="flex items-center justify-between border border-cyan-500/40 bg-cyan-950/25 p-2.5 cursor-pointer md:col-span-3">
              <div>
                <div className="text-cyan-200 font-semibold">No-Prompt Autonomous Mode</div>
                <div className="text-[10px] text-slate-400">
                  Execute authorized multi-step tasks without popups (irreversible &amp; financial safeguards stay active).
                </div>
              </div>
              <input
                type="checkbox"
                checked={Boolean(autonomy.no_prompt_mode)}
                onChange={(e) => updateConfig({ no_prompt_mode: e.target.checked })}
                className="accent-cyan-400"
              />
            </label>
            <label className="flex items-center justify-between border border-cyan-500/20 p-2.5 cursor-pointer">
              <span>Low Risk Auto</span>
              <input
                type="checkbox"
                checked={autonomy.allow_low_risk_auto}
                onChange={(e) => updateConfig({ allow_low_risk_auto: e.target.checked })}
                className="accent-cyan-400"
              />
            </label>
            <label className="flex items-center justify-between border border-cyan-500/20 p-2.5 cursor-pointer">
              <span>Medium Risk Auto</span>
              <input
                type="checkbox"
                checked={autonomy.allow_medium_risk_auto}
                onChange={(e) => updateConfig({ allow_medium_risk_auto: e.target.checked })}
                className="accent-cyan-400"
              />
            </label>
            <label className="flex items-center justify-between border border-amber-500/30 p-2.5 cursor-pointer">
              <span>High Risk Auto (Trusted)</span>
              <input
                type="checkbox"
                checked={autonomy.allow_high_risk_auto}
                onChange={(e) => updateConfig({ allow_high_risk_auto: e.target.checked })}
                className="accent-amber-400"
              />
            </label>
          </div>

          {/* Trusted Apps */}
          <div className="space-y-1.5">
            <div className="text-[11px] text-slate-400">Trusted Applications (comma-separated)</div>
            <div className="flex gap-2">
              <input
                value={trustedAppsInput}
                onChange={(e) => setTrustedAppsInput(e.target.value)}
                className="flex-1 bg-slate-950 border border-cyan-500/30 px-3 py-1.5 text-xs"
              />
              <button
                onClick={() =>
                  updateConfig({
                    trusted_apps: trustedAppsInput
                      .split(',')
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
                className="px-3 py-1.5 border border-cyan-400/50 text-cyan-200"
              >
                Save Apps
              </button>
            </div>
          </div>

          {/* Granular Per-Action Trusted Overrides */}
          <div className="space-y-1.5">
            <div className="text-[11px] text-slate-400">
              Granular Trusted Actions (Medium / Non-Irreversible High Risk)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {tools
                .filter((t) => t.risk_level !== 'low')
                .map((t) => {
                  const active = autonomy.trusted_actions.includes(t.action_name);
                  return (
                    <button
                      key={t.action_name}
                      onClick={() => toggleTrustedAction(t.action_name)}
                      className={`px-2 py-1 border text-[10px] ${
                        active
                          ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-300'
                          : 'border-slate-700 text-slate-400'
                      }`}
                    >
                      {t.action_name} ({t.risk_level})
                    </button>
                  );
                })}
            </div>
          </div>

          {saveNotice && <div className="text-[11px] text-emerald-400">{saveNotice}</div>}
        </div>
      )}

      {/* Pending Confirmations */}
      <div className="space-y-2">
        <div className="text-xs font-semibold tracking-wider text-amber-300 flex items-center gap-1.5">
          <AlertTriangle className="h-3.5 w-3.5" /> PENDING ACTION CONFIRMATIONS ({confirmations.length})
        </div>
        {confirmations.length === 0 ? (
          <div className="hud-panel p-4 text-xs text-slate-400">
            No pending confirmations. High-risk or irreversible actions pause here for explicit approval.
          </div>
        ) : (
          confirmations.map((c) => (
            <div
              key={c.id}
              className="hud-panel p-3.5 border-amber-500/40 flex flex-wrap items-center justify-between gap-3"
            >
              <div>
                <div className="text-xs font-semibold text-amber-200">
                  {c.action_name} ({c.risk_level.toUpperCase()})
                </div>
                <div className="text-[11px] text-slate-300 mt-0.5">
                  Target: {c.target_device_id} · Params: {JSON.stringify(c.parameters)}
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => resolveConfirmation(c.id, 'approve')}
                  className="px-3 py-1.5 bg-emerald-500/20 border border-emerald-400 text-xs text-emerald-300 flex items-center gap-1"
                >
                  <Check className="h-3.5 w-3.5" /> Approve
                </button>
                <button
                  onClick={() => resolveConfirmation(c.id, 'deny')}
                  className="px-3 py-1.5 bg-red-500/20 border border-red-400 text-xs text-red-300 flex items-center gap-1"
                >
                  <X className="h-3.5 w-3.5" /> Deny
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Audit Logs */}
      <div className="space-y-2">
        <div className="text-xs font-semibold tracking-wider text-cyan-300">
          EXECUTION & SECURITY AUDIT LOG (/api/v1/audit)
        </div>
        <div className="hud-panel divide-y divide-cyan-500/10">
          {auditLogs.length === 0 ? (
            <div className="p-4 text-xs text-slate-400">No audit records yet.</div>
          ) : (
            auditLogs.map((a) => (
              <div key={a.id} className="p-3 text-xs flex flex-wrap justify-between gap-2">
                <div>
                  <span className="text-cyan-300 font-semibold">{a.event_type}</span>
                  {a.action_name ? <span className="text-slate-300"> · {a.action_name}</span> : null}
                  <div className="text-[10px] text-slate-500">
                    Actor: {a.actor_device_id} · {new Date(a.created_at).toLocaleString()}
                  </div>
                </div>
                <span
                  className={`text-[10px] px-2 py-0.5 self-start border ${
                    a.outcome === 'allowed' || a.outcome === 'verified'
                      ? 'border-emerald-500/40 text-emerald-300'
                      : a.outcome === 'pending'
                        ? 'border-amber-500/40 text-amber-300'
                        : 'border-red-500/40 text-red-300'
                  }`}
                >
                  {a.outcome.toUpperCase()}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
