import React from 'react';
import { useBablooWebStore } from '../stores/useBablooWebStore';

export const PlatformModulesPage: React.FC<{ section: 'applications' | 'files' | 'automation' }> = ({
  section,
}) => {
  const { mobileApps, paired, sendCommand } = useBablooWebStore();

  if (section === 'applications') {
    return (
      <div className="p-5 space-y-4 overflow-y-auto h-full">
        <div className="border-b border-cyan-500/20 pb-3">
          <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">APPLICATIONS</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Synced Mobile Apps (/api/v1/mobile/apps). Desktop /api/apps/* endpoints not yet implemented.
          </p>
        </div>
        {mobileApps.length === 0 ? (
          <div className="hud-panel p-5 text-xs text-slate-400">
            {paired
              ? 'No mobile apps synced yet. Sync from BABLOO Mobile or issue "Open WhatsApp" in Command Center.'
              : 'Pair Web HUD to view synced applications.'}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {mobileApps.map((app) => (
              <div
                key={app.package_or_scheme}
                className="hud-panel p-3 flex items-center justify-between"
              >
                <div>
                  <div className="text-xs font-semibold text-cyan-200">{app.display_name}</div>
                  <div className="text-[10px] text-slate-400">{app.package_or_scheme}</div>
                </div>
                <button
                  onClick={() => sendCommand(`Open ${app.display_name}`)}
                  className="px-2.5 py-1 border border-cyan-400/50 text-[11px] text-cyan-200"
                >
                  Launch
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="p-5 space-y-4 overflow-y-auto h-full">
      <div className="border-b border-cyan-500/20 pb-3">
        <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">
          {section === 'files' ? 'FILE EXPLORER' : 'AUTOMATION CENTER'}
        </h2>
      </div>
      <div className="hud-panel p-5 text-xs text-cyan-200 space-y-2">
        <div className="font-semibold">PLATFORM MODULE STATUS</div>
        <p className="text-slate-300 leading-relaxed">
          {section === 'files'
            ? 'Windows File Explorer is active via /api/v1/files/* and the BABLOO Desktop Agent. Use the Files section in the navigation menu to browse and manage approved directories.'
            : 'Autonomous multi-step workflows are active via /api/v1/agent/tasks*. Use the Agent section in the navigation menu to run and monitor workflows.'}
        </p>
      </div>
    </div>
  );
};
