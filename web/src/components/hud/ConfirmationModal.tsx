import React from 'react';
import { AlertTriangle, Check, Loader2, X } from 'lucide-react';
import { AnimatePresence, motion } from 'framer-motion';
import { useBablooWebStore } from '../../stores/useBablooWebStore';

export const ConfirmationModal: React.FC = () => {
  const { confirmations, aiState, resolveConfirmation } = useBablooWebStore();
  const pending = confirmations[0];
  if (!pending) return null;

  const isExecuting = aiState === 'executing';
  const displayTarget =
    String(pending.parameters?.display_name || pending.parameters?.app_name || pending.action_name);
  const headline =
    pending.action_name === 'desktop.app.launch'
      ? `Opening ${displayTarget} requires your approval.`
      : `Action '${pending.action_name}' requires your approval.`;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 z-40 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      >
        <motion.div
          initial={{ scale: 0.94, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          className="hud-panel border-amber-400/50 max-w-md w-full p-5 space-y-4"
        >
          <div className="flex items-center justify-between border-b border-amber-500/25 pb-2.5">
            <div className="flex items-center gap-2 text-amber-300 text-xs font-semibold tracking-[0.2em]">
              <AlertTriangle className="h-4 w-4" />
              CONFIRMATION REQUIRED
            </div>
            <span className="text-[10px] px-2 py-0.5 border border-amber-400/40 text-amber-200 uppercase">
              {pending.risk_level} RISK
            </span>
          </div>

          <div className="space-y-2">
            <p className="text-sm font-medium text-slate-100">{headline}</p>
            <div className="text-[11px] text-slate-400 space-y-1 bg-slate-950/70 p-2.5 border border-cyan-500/20">
              <div>
                <span className="text-slate-500">Confirmation ID:</span> {pending.id}
              </div>
              <div>
                <span className="text-slate-500">Action:</span> {pending.action_name}
              </div>
              <div>
                <span className="text-slate-500">Target Device:</span> {pending.target_device_id}
              </div>
              <div>
                <span className="text-slate-500">Expires:</span>{' '}
                {new Date(pending.expires_at).toLocaleTimeString()}
              </div>
            </div>
          </div>

          {isExecuting ? (
            <div className="flex items-center justify-center gap-2 py-2 text-xs text-cyan-300">
              <Loader2 className="h-4 w-4 animate-spin" />
              Dispatching to Windows Agent & verifying execution...
            </div>
          ) : (
            <div className="flex gap-3 pt-1">
              <button
                onClick={() => resolveConfirmation(pending.id, 'approve')}
                className="flex-1 py-2 bg-emerald-500/20 border border-emerald-400 text-xs font-semibold text-emerald-200 flex items-center justify-center gap-1.5 hover:bg-emerald-500/30 transition"
              >
                <Check className="h-4 w-4" /> APPROVE
              </button>
              <button
                onClick={() => resolveConfirmation(pending.id, 'deny')}
                className="flex-1 py-2 bg-red-500/20 border border-red-400 text-xs font-semibold text-red-200 flex items-center justify-center gap-1.5 hover:bg-red-500/30 transition"
              >
                <X className="h-4 w-4" /> REJECT
              </button>
            </div>
          )}
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
};
