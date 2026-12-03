import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowUp,
  CheckCircle2,
  ExternalLink,
  FileText,
  Folder,
  FolderPlus,
  HardDrive,
  RefreshCw,
  Search,
  Trash2,
  WifiOff,
} from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';
import type { FilesystemEntry, FilesystemRoot } from '../types/babloo';

function formatBytes(bytes: number): string {
  if (!bytes) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let val = bytes;
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function FileExplorerPage() {
  const { paired, setSection } = useBablooWebStore();
  const [roots, setRoots] = useState<FilesystemRoot[]>([]);
  const [currentPath, setCurrentPath] = useState<string>('');
  const [parentPath, setParentPath] = useState<string | null>(null);
  const [entries, setEntries] = useState<FilesystemEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearchMode, setIsSearchMode] = useState(false);
  const [newFolderName, setNewFolderName] = useState('');
  const [showMkdir, setShowMkdir] = useState(false);
  const [loading, setLoading] = useState(true);
  const [agentOffline, setAgentOffline] = useState(false);
  const [banner, setBanner] = useState<{ kind: 'success' | 'error'; text: string } | null>(null);
  const [pendingDelete, setPendingDelete] = useState<{
    entry: FilesystemEntry;
    confirmationId: string;
  } | null>(null);

  const loadDirectory = useCallback(async (targetPath?: string) => {
    setLoading(true);
    setIsSearchMode(false);
    try {
      const resp = await bablooApi.listFiles(targetPath || undefined);
      if (!resp.success || !resp.data) {
        const offline = (resp.data as { agent_online?: boolean } | null)?.agent_online === false;
        setAgentOffline(offline);
        setBanner({ kind: 'error', text: resp.error || 'Failed to list directory.' });
        return;
      }
      setAgentOffline(false);
      setCurrentPath(resp.data.path);
      setParentPath(resp.data.parent);
      setEntries(resp.data.entries);
      setBanner(null);
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Unable to reach filesystem API.',
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const loadRootsAndInitial = useCallback(async () => {
    if (!paired || !bablooApi.hasToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const rootsResp = await bablooApi.getFileRoots();
      if (!rootsResp.success || !rootsResp.data) {
        const offline = (rootsResp.data as { agent_online?: boolean } | null)?.agent_online === false;
        setAgentOffline(offline);
        setBanner({ kind: 'error', text: rootsResp.error || 'Failed to load Windows roots.' });
        setLoading(false);
        return;
      }
      setAgentOffline(false);
      setRoots(rootsResp.data.roots);
      const firstPath = rootsResp.data.roots[0]?.path;
      await loadDirectory(firstPath);
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Failed to load filesystem roots.',
      });
      setLoading(false);
    }
  }, [loadDirectory, paired]);

  useEffect(() => {
    loadRootsAndInitial();
  }, [loadRootsAndInitial]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) {
      await loadDirectory(currentPath);
      return;
    }
    setLoading(true);
    setIsSearchMode(true);
    try {
      const resp = await bablooApi.searchFiles(q, currentPath || undefined);
      if (!resp.success || !resp.data) {
        setBanner({ kind: 'error', text: resp.error || 'Search failed.' });
        return;
      }
      setEntries(resp.data.results);
      setBanner({
        kind: 'success',
        text: `Found ${resp.data.results.length} result(s) for "${q}".`,
      });
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Search failed.' });
    } finally {
      setLoading(false);
    }
  };

  const handleMkdir = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newFolderName.trim();
    if (!name || !currentPath) return;
    const sep = currentPath.endsWith('\\') ? '' : '\\';
    const target = `${currentPath}${sep}${name}`;
    try {
      const resp = await bablooApi.mkdirFile(target);
      if (!resp.success) {
        setBanner({ kind: 'error', text: resp.error || 'Could not create directory.' });
        return;
      }
      setNewFolderName('');
      setShowMkdir(false);
      await loadDirectory(currentPath);
      setBanner({ kind: 'success', text: `Created folder "${name}".` });
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Mkdir failed.' });
    }
  };

  const handleOpen = async (entry: FilesystemEntry) => {
    if (entry.is_dir) {
      await loadDirectory(entry.path);
      return;
    }
    try {
      const resp = await bablooApi.openFile(entry.path);
      if (!resp.success) {
        setBanner({ kind: 'error', text: resp.error || 'Failed to open file.' });
        return;
      }
      setBanner({ kind: 'success', text: `Opened "${entry.name}" in Windows Shell.` });
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Failed to open file.' });
    }
  };

  const requestDelete = async (entry: FilesystemEntry) => {
    try {
      const resp = await bablooApi.deleteFile(entry.path, undefined, entry.is_dir);
      if (resp.data?.requires_confirmation && resp.data.confirmation_id) {
        setPendingDelete({ entry, confirmationId: resp.data.confirmation_id });
        return;
      }
      if (!resp.success) {
        setBanner({ kind: 'error', text: resp.error || 'Delete request rejected.' });
      }
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Delete failed.' });
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    const { entry, confirmationId } = pendingDelete;
    try {
      const resolved = (await bablooApi.resolveConfirmation(
        confirmationId,
        'approve',
        'Approved via File Explorer'
      )) as { status?: string; execution?: { verified?: boolean; reply_text?: string } };
      setPendingDelete(null);
      if (resolved.status === 'executed' || resolved.execution?.verified) {
        await loadDirectory(currentPath);
        setBanner({ kind: 'success', text: `Deleted "${entry.name}".` });
        return;
      }
      setBanner({
        kind: 'error',
        text: resolved.execution?.reply_text || 'Delete confirmation was not verified.',
      });
    } catch (err) {
      setPendingDelete(null);
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Delete failed.' });
    }
  };

  return (
    <div className="h-full overflow-y-auto px-4 py-3 space-y-4">
      <div className="hud-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold tracking-wide text-cyan-100">
            WINDOWS FILE EXPLORER
          </h2>
          <p className="text-xs text-slate-400">
            Authenticated real Windows filesystem browser via BABLOO Desktop Agent
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowMkdir((v) => !v)}
            disabled={agentOffline || !currentPath}
            className="px-3 py-1.5 rounded border border-cyan-400/40 bg-cyan-500/15 text-xs text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-40 flex items-center gap-1.5"
          >
            <FolderPlus className="h-3.5 w-3.5" />
            New Folder
          </button>
          <button
            type="button"
            onClick={loadRootsAndInitial}
            className="px-2.5 py-1.5 rounded border border-cyan-500/30 bg-slate-900/70 text-cyan-200 hover:bg-cyan-500/15"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {!paired ? (
        <div className="hud-card p-6 text-center space-y-3 border-cyan-500/40">
          <div className="text-sm font-semibold text-cyan-200">
            Device Pairing Required
          </div>
          <p className="text-xs text-slate-300">
            Pair this Web HUD to obtain a Bearer authentication token before accessing the Windows filesystem.
          </p>
          <button
            type="button"
            onClick={() => setSection('devices')}
            className="px-4 py-2 rounded border border-cyan-400/50 bg-cyan-500/20 text-xs font-medium text-cyan-100 hover:bg-cyan-500/30"
          >
            Go to Device Pairing
          </button>
        </div>
      ) : null}

      {agentOffline ? (
        <div className="hud-card p-4 border-amber-400/40 bg-amber-500/10 flex items-center gap-3 text-xs text-amber-200">
          <WifiOff className="h-5 w-5 shrink-0 text-amber-300" />
          <div>
            <div className="font-semibold">Windows Desktop Agent Offline</div>
            <div className="text-amber-200/80">
              Start the paired BABLOO Windows Desktop Agent to browse drives and files.
            </div>
          </div>
        </div>
      ) : null}

      {banner ? (
        <div
          className={`rounded border px-3 py-2 text-xs flex items-center gap-2 ${
            banner.kind === 'error'
              ? 'border-rose-500/40 bg-rose-500/10 text-rose-200'
              : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
          }`}
        >
          {banner.kind === 'error' ? (
            <AlertTriangle className="h-4 w-4 shrink-0" />
          ) : (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          )}
          <span>{banner.text}</span>
        </div>
      ) : null}

      {showMkdir ? (
        <form onSubmit={handleMkdir} className="hud-card p-3 flex items-center gap-2">
          <input
            type="text"
            value={newFolderName}
            onChange={(e) => setNewFolderName(e.target.value)}
            placeholder="New folder name..."
            className="flex-1 rounded border border-cyan-500/30 bg-slate-950/80 px-3 py-1.5 text-xs text-cyan-50 focus:outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            className="px-3 py-1.5 rounded border border-cyan-400/50 bg-cyan-500/20 text-xs text-cyan-100"
          >
            Create
          </button>
        </form>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-3 hud-card p-3 space-y-2">
          <div className="text-[11px] uppercase tracking-wider text-cyan-300/80 px-1">
            Approved Roots & Drives
          </div>
          <div className="space-y-1.5">
            {roots.map((root) => (
              <button
                key={root.path}
                type="button"
                onClick={() => loadDirectory(root.path)}
                className={`w-full text-left px-2.5 py-2 rounded border text-xs flex items-center gap-2 transition ${
                  currentPath.toLowerCase() === root.path.toLowerCase()
                    ? 'border-cyan-400/60 bg-cyan-500/15 text-cyan-100'
                    : 'border-slate-700/70 bg-slate-900/50 text-slate-300 hover:border-cyan-500/35'
                }`}
              >
                {root.kind === 'drive' ? (
                  <HardDrive className="h-4 w-4 text-cyan-300 shrink-0" />
                ) : (
                  <Folder className="h-4 w-4 text-cyan-300 shrink-0" />
                )}
                <div className="min-w-0">
                  <div className="truncate font-medium">{root.name}</div>
                  {root.kind === 'drive' && root.free_bytes !== undefined ? (
                    <div className="text-[10px] text-slate-400">
                      {formatBytes(root.free_bytes)} free
                    </div>
                  ) : null}
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-9 hud-card p-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!parentPath || loading}
              onClick={() => parentPath && loadDirectory(parentPath)}
              className="px-2.5 py-1.5 rounded border border-slate-700 bg-slate-900/70 text-xs text-slate-200 hover:border-cyan-400/40 disabled:opacity-40 flex items-center gap-1"
            >
              <ArrowUp className="h-3.5 w-3.5" />
              Up
            </button>
            <div className="flex-1 min-w-[180px] rounded border border-slate-700/80 bg-slate-950/75 px-3 py-1.5 text-xs font-mono text-cyan-200 truncate">
              {currentPath || '—'}
            </div>
            <form onSubmit={handleSearch} className="flex items-center gap-1.5">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search current folder..."
                className="rounded border border-cyan-500/30 bg-slate-950/75 px-2.5 py-1.5 text-xs text-cyan-50 focus:outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                className="px-2.5 py-1.5 rounded border border-cyan-400/40 bg-cyan-500/15 text-xs text-cyan-100 flex items-center gap-1"
              >
                <Search className="h-3.5 w-3.5" />
                Search
              </button>
            </form>
          </div>

          {loading ? (
            <div className="py-12 text-center text-xs text-cyan-300 flex items-center justify-center gap-2">
              <RefreshCw className="h-4 w-4 animate-spin" />
              Loading real Windows filesystem entries...
            </div>
          ) : entries.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-400">
              {isSearchMode ? 'No matching files or folders found.' : 'This folder is empty.'}
            </div>
          ) : (
            <div className="divide-y divide-slate-800/80 max-h-[420px] overflow-y-auto">
              {entries.map((entry) => (
                <div
                  key={entry.path}
                  className="py-2 px-2 flex items-center justify-between gap-3 hover:bg-cyan-500/5 rounded"
                >
                  <button
                    type="button"
                    onClick={() => handleOpen(entry)}
                    className="flex items-center gap-2.5 min-w-0 flex-1 text-left"
                  >
                    {entry.is_dir ? (
                      <Folder className="h-4 w-4 text-cyan-300 shrink-0" />
                    ) : (
                      <FileText className="h-4 w-4 text-slate-300 shrink-0" />
                    )}
                    <div className="min-w-0">
                      <div className="text-xs text-slate-100 truncate">{entry.name}</div>
                      {isSearchMode ? (
                        <div className="text-[10px] text-slate-400 truncate font-mono">
                          {entry.path}
                        </div>
                      ) : null}
                    </div>
                  </button>

                  <div className="flex items-center gap-3 shrink-0">
                    <span className="text-[11px] text-slate-400 w-16 text-right">
                      {entry.is_dir ? 'Folder' : formatBytes(entry.size_bytes)}
                    </span>
                    <button
                      type="button"
                      title="Open in Windows"
                      onClick={() => handleOpen(entry)}
                      className="p-1.5 rounded border border-slate-700 text-cyan-300 hover:border-cyan-400/50"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete"
                      onClick={() => requestDelete(entry)}
                      className="p-1.5 rounded border border-slate-700 text-rose-300 hover:border-rose-400/50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {pendingDelete ? (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="hud-card max-w-md w-full p-5 space-y-4 border-rose-500/50">
            <div className="flex items-center gap-2 text-rose-300 text-sm font-semibold">
              <AlertTriangle className="h-5 w-5" />
              Confirm Permanent Deletion
            </div>
            <p className="text-xs text-slate-300">
              Permanently delete{' '}
              <span className="font-mono text-cyan-200">{pendingDelete.entry.path}</span>?
              This action cannot be undone.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingDelete(null)}
                className="px-3 py-1.5 rounded border border-slate-600 text-xs text-slate-200"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDelete}
                className="px-3 py-1.5 rounded border border-rose-400/60 bg-rose-500/20 text-xs text-rose-100"
              >
                Confirm Delete
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
