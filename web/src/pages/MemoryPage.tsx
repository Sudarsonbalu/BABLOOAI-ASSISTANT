import React, { useState } from 'react';
import { Download, Plus, Trash2 } from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';

export const MemoryPage: React.FC = () => {
  const { memories, paired, createMemoryEntry, deleteMemoryEntry, clearMessages } =
    useBablooWebStore();
  const [query, setQuery] = useState('');
  const [keyInput, setKeyInput] = useState('');
  const [contentInput, setContentInput] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const filtered = memories.filter(
    (m) =>
      !query.trim() ||
      m.key.toLowerCase().includes(query.toLowerCase()) ||
      m.content.toLowerCase().includes(query.toLowerCase())
  );

  const handleExport = async () => {
    const data = await bablooApi.exportMemories();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `babloo-memory-export-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="p-5 space-y-5 overflow-y-auto h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-cyan-500/20 pb-3">
        <div>
          <h2 className="text-sm font-semibold tracking-[0.25em] text-cyan-300">MEMORY CENTER</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            User-controlled persistent memory (/api/v1/memory)
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={clearMessages}
            className="px-3 py-1.5 border border-slate-600 text-xs text-slate-300"
          >
            Clear HUD Chat
          </button>
          {paired && (
            <button
              onClick={handleExport}
              className="px-3 py-1.5 border border-cyan-500/40 text-xs text-cyan-300 flex items-center gap-1"
            >
              <Download className="h-3.5 w-3.5" /> Export JSON
            </button>
          )}
        </div>
      </div>

      {/* Add Memory */}
      {paired && (
        <div className="hud-panel p-3.5 space-y-2.5">
          <div className="text-xs font-semibold text-cyan-300">STORE EXPLICIT MEMORY</div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            <input
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder="Memory key (e.g. workspace)"
              className="bg-slate-950 border border-cyan-500/30 px-3 py-2 text-xs"
            />
            <input
              value={contentInput}
              onChange={(e) => setContentInput(e.target.value)}
              placeholder="Content..."
              className="md:col-span-2 bg-slate-950 border border-cyan-500/30 px-3 py-2 text-xs"
            />
          </div>
          <button
            onClick={async () => {
              if (!keyInput.trim() || !contentInput.trim()) return;
              await createMemoryEntry(keyInput.trim(), contentInput.trim());
              setKeyInput('');
              setContentInput('');
            }}
            className="px-3.5 py-1.5 bg-cyan-500/20 border border-cyan-400 text-xs text-cyan-200 flex items-center gap-1"
          >
            <Plus className="h-3.5 w-3.5" /> Save Memory
          </button>
        </div>
      )}

      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search memories..."
        className="w-full bg-slate-950 border border-cyan-500/30 px-3 py-2 text-xs"
      />

      <div className="space-y-2">
        {filtered.length === 0 ? (
          <div className="hud-panel p-5 text-center text-xs text-slate-400">
            No matching memories found.
          </div>
        ) : (
          filtered.map((m) => (
            <div key={m.id} className="hud-panel p-3.5 flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-semibold text-cyan-300">
                  {m.key}{' '}
                  <span className="text-[10px] text-slate-500 font-normal">
                    [{m.scope}/{m.category}]
                  </span>
                </div>
                <div className="text-xs text-slate-200 mt-1">{m.content}</div>
              </div>

              {confirmDeleteId === m.id ? (
                <div className="flex gap-1.5 shrink-0">
                  <button
                    onClick={async () => {
                      await deleteMemoryEntry(m.id);
                      setConfirmDeleteId(null);
                    }}
                    className="px-2 py-1 bg-red-500/20 border border-red-400 text-[10px] text-red-300"
                  >
                    Confirm Delete
                  </button>
                  <button
                    onClick={() => setConfirmDeleteId(null)}
                    className="px-2 py-1 border border-slate-600 text-[10px] text-slate-300"
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setConfirmDeleteId(m.id)}
                  className="text-slate-400 hover:text-red-400 p-1"
                  title="Delete memory"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
