import React, { useState } from 'react';
import { RefreshCw, ShieldOff, Unplug } from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';

export const DevicesPage: React.FC = () => {
  const {
    paired,
    deviceId,
    devices,
    apiUrl,
    pairWebClient,
    unpairWebClient,
    refreshAllData,
  } = useBablooWebStore();

  const [webName, setWebName] = useState('BABLOO Web HUD');
  const [urlInput, setUrlInput] = useState(apiUrl);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handlePair = async () => {
    try {
      await pairWebClient(webName.trim() || 'BABLOO Web HUD', urlInput.trim());
      setStatusMsg('Web HUD paired and WebSocket authenticated.');
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : 'Pairing failed');
    }
  };

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <div className="flex items-center justify-between border-b border-cyan-500/20 pb-3">
        <div>
          <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">DEVICE CENTER</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Paired Windows, Android, iOS, and Web nodes from /api/v1/devices
          </p>
        </div>
        {paired && (
          <button
            onClick={refreshAllData}
            className="px-3 py-1.5 border border-cyan-500/40 text-xs text-cyan-300 flex items-center gap-1.5 hover:bg-cyan-500/10"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        )}
      </div>

      {/* Pairing Panel */}
      <div className="hud-panel p-4 space-y-3">
        <div className="text-xs font-semibold tracking-wider text-cyan-300">
          {paired ? `ACTIVE WEB HUD SESSION (${deviceId})` : 'PAIR THIS WEB HUD'}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="http://127.0.0.1:8000"
            className="bg-slate-950 border border-cyan-500/30 px-3 py-2 text-xs text-slate-100"
          />
          <input
            value={webName}
            onChange={(e) => setWebName(e.target.value)}
            placeholder="BABLOO Web HUD"
            className="bg-slate-950 border border-cyan-500/30 px-3 py-2 text-xs text-slate-100"
          />
        </div>
        <div className="flex gap-3">
          {!paired ? (
            <button
              onClick={handlePair}
              className="px-4 py-2 bg-cyan-500/20 border border-cyan-400 text-xs text-cyan-200 hover:bg-cyan-500/30"
            >
              Pair & Authenticate Web HUD
            </button>
          ) : (
            <button
              onClick={unpairWebClient}
              className="px-4 py-2 bg-red-500/15 border border-red-500/50 text-xs text-red-300 hover:bg-red-500/25"
            >
              Revoke & Unpair This Web HUD
            </button>
          )}
        </div>
        {statusMsg && <div className="text-xs text-emerald-400">{statusMsg}</div>}
      </div>

      {/* Registered Devices List */}
      <div className="space-y-2">
        {devices.length === 0 ? (
          <div className="hud-panel p-6 text-center text-xs text-slate-400">
            {paired ? 'No devices returned by backend.' : 'Pair Web HUD above to inspect connected devices.'}
          </div>
        ) : (
          devices.map((d) => (
            <div
              key={d.id}
              className="hud-panel p-3.5 flex flex-wrap items-center justify-between gap-3"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      d.online ? 'bg-emerald-400' : d.is_active ? 'bg-slate-500' : 'bg-red-500'
                    }`}
                  />
                  <span className="text-xs font-semibold text-slate-100">{d.name}</span>
                  <span className="text-[10px] uppercase px-1.5 py-0.5 border border-cyan-500/30 text-cyan-300">
                    {d.platform}
                  </span>
                  {!d.is_active && (
                    <span className="text-[10px] px-1.5 py-0.5 bg-red-500/20 text-red-300">REVOKED</span>
                  )}
                </div>
                <div className="text-[11px] text-slate-400 mt-1">
                  ID: {d.id} · Scopes: {d.granted_scopes.join(', ')}
                </div>
              </div>

              {d.is_active && (
                <div className="flex gap-2">
                  <button
                    onClick={async () => {
                      await bablooApi.disconnectDevice(d.id);
                      await refreshAllData();
                    }}
                    className="px-2.5 py-1 border border-amber-500/40 text-[11px] text-amber-300 flex items-center gap-1"
                  >
                    <Unplug className="h-3 w-3" /> Disconnect
                  </button>
                  <button
                    onClick={async () => {
                      await bablooApi.revokeDevice(d.id);
                      await refreshAllData();
                    }}
                    className="px-2.5 py-1 border border-red-500/40 text-[11px] text-red-300 flex items-center gap-1"
                  >
                    <ShieldOff className="h-3 w-3" /> Revoke
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
