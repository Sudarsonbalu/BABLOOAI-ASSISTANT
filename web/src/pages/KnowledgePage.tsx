import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Download,
  ExternalLink,
  Pause,
  Play,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';
import type {
  KnowledgeCategoryRecord,
  KnowledgeItemRecord,
  KnowledgeStatusResponse,
  KnowledgeTaskRecord,
  PersonalKnowledgeProfileRecord,
} from '../types/babloo';

export const KnowledgePage: React.FC = () => {
  const { paired } = useBablooWebStore();
  const [status, setStatus] = useState<KnowledgeStatusResponse | null>(null);
  const [categories, setCategories] = useState<KnowledgeCategoryRecord[]>([]);
  const [items, setItems] = useState<KnowledgeItemRecord[]>([]);
  const [tasks, setTasks] = useState<KnowledgeTaskRecord[]>([]);
  const [profile, setProfile] = useState<PersonalKnowledgeProfileRecord | null>(null);

  const [selectedCategory, setSelectedCategory] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState('');
  const [learnTopicInput, setLearnTopicInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // Personal profile draft
  const [profileName, setProfileName] = useState('');
  const [profileSkills, setProfileSkills] = useState('');
  const [profileGoals, setProfileGoals] = useState('');
  const [profileConsent, setProfileConsent] = useState(false);

  const loadAll = useCallback(async () => {
    if (!paired || !bablooApi.hasToken()) return;
    try {
      const [st, cats, list, taskList, prof] = await Promise.all([
        bablooApi.getKnowledgeStatus(),
        bablooApi.listKnowledgeCategories(),
        bablooApi.listKnowledgeItems(30, selectedCategory || undefined),
        bablooApi.listKnowledgeTasks(),
        bablooApi.getPersonalProfile(),
      ]);
      setStatus(st);
      setCategories(cats);
      setItems(list);
      setTasks(taskList);
      setProfile(prof);
      setProfileName(prof.name || '');
      setProfileSkills((prof.skills || []).join(', '));
      setProfileGoals((prof.learning_goals || []).join(', '));
      setProfileConsent(Boolean(prof.consent_granted));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to load Knowledge Intelligence.');
    }
  }, [paired, selectedCategory]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleLearnTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    const topic = learnTopicInput.trim();
    if (!topic) return;
    setBusy(true);
    setNotice(null);
    try {
      const res = await bablooApi.learnKnowledgeTopic(topic);
      setLearnTopicInput('');
      setNotice(
        `Acquired knowledge for "${topic}" (${String(res.stored_count ?? 0)} new, ${String(res.duplicates ?? 0)} duplicates).`
      );
      await loadAll();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Topic learning failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) {
      await loadAll();
      return;
    }
    setBusy(true);
    try {
      const hits = await bablooApi.searchKnowledge(q, selectedCategory || undefined);
      setItems(hits);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Search failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleScheduler = async (action: 'start' | 'pause' | 'resume' | 'stop' | 'run-now') => {
    setBusy(true);
    try {
      await bablooApi.controlKnowledgeScheduler(action);
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    const data = await bablooApi.exportKnowledge();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `babloo-knowledge-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const updated = await bablooApi.updatePersonalProfile({
        consent_granted: profileConsent,
        name: profileName.trim(),
        skills: profileSkills
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        learning_goals: profileGoals
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setProfile(updated);
      setNotice('Personal Knowledge Profile saved.');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to update Personal Profile.');
    } finally {
      setBusy(false);
    }
  };

  const schedState = status?.scheduler.state || 'stopped';
  const failedTasks = tasks.filter((t) => t.status === 'failed');

  return (
    <div className="h-full overflow-y-auto p-4 space-y-4">
      {/* Header & Knowledge Core Metrics */}
      <div className="holo-floating-panel rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="relative h-11 w-11 rounded-full border border-[#FFD36A]/60 bg-[#FFB52E]/10 grid place-items-center">
            <BookOpen className="h-5 w-5 text-[#FFD36A]" />
            <span
              className={`absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border border-[#050608] ${
                schedState === 'running'
                  ? 'bg-emerald-400'
                  : schedState === 'paused'
                    ? 'bg-amber-400'
                    : 'bg-slate-500'
              }`}
            />
          </div>
          <div>
            <h2 className="text-sm font-orbitron tracking-[0.16em] text-[#FFE9A6] uppercase">
              Autonomous Knowledge Intelligence
            </h2>
            <p className="text-[11px] text-[#FFD36A]/75">
              Scheduler: <span className="uppercase font-semibold">{schedState}</span> · Mode:{' '}
              {status?.scheduler.schedule_mode ?? 'daily'} · Budget:{' '}
              {status?.scheduler.budget.remaining ?? 0}/{status?.scheduler.budget.daily_budget ?? 120}
              {status?.scheduler.current_topic ? ` · Learning: ${status.scheduler.current_topic}` : ''}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="px-3 py-1.5 rounded border border-[#FFD36A]/30 bg-[#0B0D10]/70">
            <span className="text-[#FFD36A]/65 mr-1.5">DOCS:</span>
            <span className="text-[#FFF8E8] font-semibold">{status?.total_documents ?? 0}</span>
          </div>
          <div className="px-3 py-1.5 rounded border border-[#FFD36A]/30 bg-[#0B0D10]/70">
            <span className="text-[#FFD36A]/65 mr-1.5">FACTS:</span>
            <span className="text-[#FFF8E8] font-semibold">{status?.total_facts ?? 0}</span>
          </div>
          <div className="px-3 py-1.5 rounded border border-[#FFD36A]/30 bg-[#0B0D10]/70">
            <span className="text-[#FFD36A]/65 mr-1.5">VERIFIED:</span>
            <span className="text-emerald-300 font-semibold">{status?.verified_documents ?? 0}</span>
          </div>
          <button
            type="button"
            onClick={() => void handleExport()}
            className="px-2.5 py-1.5 rounded border border-[#FFD36A]/40 text-[#FFE9A6] hover:bg-[#FFB52E]/15 flex items-center gap-1"
          >
            <Download className="h-3.5 w-3.5" /> Export
          </button>
        </div>
      </div>

      {/* Controls Row: Scheduler + Topic Learning + Search */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        {/* Scheduler Controls */}
        <div className="holo-floating-panel rounded-xl p-3 space-y-2.5">
          <div className="text-[11px] uppercase tracking-wider text-[#FFD36A]/80 font-semibold">
            Learning Scheduler
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleScheduler(schedState === 'paused' ? 'resume' : 'start')}
              className="px-2.5 py-1 rounded border border-emerald-400/50 bg-emerald-500/10 text-emerald-300 text-xs flex items-center gap-1 hover:bg-emerald-500/20"
            >
              <Play className="h-3 w-3" /> {schedState === 'paused' ? 'Resume' : 'Start'}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleScheduler('pause')}
              className="px-2.5 py-1 rounded border border-amber-400/50 bg-amber-500/10 text-amber-300 text-xs flex items-center gap-1 hover:bg-amber-500/20"
            >
              <Pause className="h-3 w-3" /> Pause
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleScheduler('stop')}
              className="px-2.5 py-1 rounded border border-red-400/50 bg-red-500/10 text-red-300 text-xs flex items-center gap-1 hover:bg-red-500/20"
            >
              <Square className="h-3 w-3" /> Stop
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleScheduler('run-now')}
              className="px-2.5 py-1 rounded border border-[#FFD36A]/50 bg-[#FFB52E]/10 text-[#FFE9A6] text-xs flex items-center gap-1 hover:bg-[#FFB52E]/20"
            >
              <RefreshCw className="h-3 w-3" /> Update Now
            </button>
          </div>
          <div className="flex items-center gap-2 text-[11px]">
            <span className="text-[#FFD36A]/70">Schedule:</span>
            <select
              value={status?.scheduler.schedule_mode || 'daily'}
              onChange={(e) =>
                void bablooApi
                  .setKnowledgeScheduleMode(e.target.value as 'manual' | 'daily' | 'weekly' | 'topic')
                  .then(loadAll)
              }
              className="bg-[#050608] border border-[#FFD36A]/35 rounded px-2 py-0.5 text-[#FFE9A6]"
            >
              <option value="manual">Manual</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="topic">Topic-Specific</option>
            </select>
          </div>
        </div>

        {/* Acquire / Learn Topic */}
        <form onSubmit={handleLearnTopic} className="holo-floating-panel rounded-xl p-3 space-y-2">
          <div className="text-[11px] uppercase tracking-wider text-[#FFD36A]/80 font-semibold flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5" /> Learn New Topic
          </div>
          <div className="flex gap-2">
            <input
              value={learnTopicInput}
              onChange={(e) => setLearnTopicInput(e.target.value)}
              placeholder="e.g. Quantum computing, ISRO Chandrayaan..."
              className="flex-1 bg-[#050608]/90 border border-[#FFD36A]/35 rounded px-2.5 py-1.5 text-xs text-[#FFF8E8] focus:outline-none focus:border-[#FFD36A]"
            />
            <button
              type="submit"
              disabled={busy || !learnTopicInput.trim()}
              className="px-3 py-1.5 rounded border border-[#FFD36A]/60 bg-[#FFB52E]/20 text-[#FFE9A6] text-xs hover:bg-[#FFB52E]/30 disabled:opacity-40"
            >
              Learn
            </button>
          </div>
        </form>

        {/* Search Knowledge Base */}
        <form onSubmit={handleSearch} className="holo-floating-panel rounded-xl p-3 space-y-2">
          <div className="text-[11px] uppercase tracking-wider text-[#FFD36A]/80 font-semibold flex items-center gap-1.5">
            <Search className="h-3.5 w-3.5" /> Search Knowledge (Semantic + FTS)
          </div>
          <div className="flex gap-2">
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search verified facts, concepts..."
              className="flex-1 bg-[#050608]/90 border border-[#FFD36A]/35 rounded px-2.5 py-1.5 text-xs text-[#FFF8E8] focus:outline-none focus:border-[#FFD36A]"
            />
            <button
              type="submit"
              disabled={busy}
              className="px-3 py-1.5 rounded border border-[#FFD36A]/60 bg-[#FFB52E]/20 text-[#FFE9A6] text-xs hover:bg-[#FFB52E]/30"
            >
              Search
            </button>
          </div>
        </form>
      </div>

      {notice && (
        <div className="px-3 py-2 rounded border border-[#FFD36A]/40 bg-[#FFB52E]/10 text-xs text-[#FFE9A6]">
          {notice}
        </div>
      )}

      {/* Categories Filter */}
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => setSelectedCategory('')}
          className={`px-2.5 py-1 rounded text-[11px] border transition ${
            selectedCategory === ''
              ? 'border-[#FFD36A] bg-[#FFB52E]/20 text-[#FFF8E8]'
              : 'border-[#FFD36A]/25 text-[#FFD36A]/75 hover:border-[#FFD36A]/60'
          }`}
        >
          All ({status?.categories_count ?? categories.length})
        </button>
        {categories.map((cat) => (
          <button
            key={cat.id}
            type="button"
            onClick={() => setSelectedCategory(cat.slug)}
            className={`px-2.5 py-1 rounded text-[11px] border transition ${
              selectedCategory === cat.slug
                ? 'border-[#FFD36A] bg-[#FFB52E]/20 text-[#FFF8E8]'
                : 'border-[#FFD36A]/25 text-[#FFD36A]/75 hover:border-[#FFD36A]/60'
            }`}
          >
            {cat.name}
          </button>
        ))}
      </div>

      {/* Acquired Knowledge List + Personal Profile */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 space-y-2.5">
          <div className="text-xs uppercase tracking-wider text-[#FFD36A]/80 font-semibold">
            Acquired Knowledge ({items.length})
          </div>
          {items.length === 0 ? (
            <div className="holo-floating-panel rounded-xl p-6 text-center text-xs text-[#FFD36A]/60">
              No indexed knowledge yet for this filter. Enter a topic above or ask BABLOO to learn about a subject.
            </div>
          ) : (
            items.map((item) => (
              <div key={item.id} className="holo-floating-panel rounded-xl p-3.5 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-[#FFF8E8]">{item.title}</div>
                    <div className="text-[10px] uppercase tracking-wider text-[#FFD36A]/70 flex flex-wrap items-center gap-2 mt-0.5">
                      <span>{item.category_slug}</span>
                      <span>·</span>
                      <span>{item.publisher}</span>
                      <span>·</span>
                      <span
                        className={`inline-flex items-center gap-1 ${
                          item.reliability_status.startsWith('verified')
                            ? 'text-emerald-300'
                            : item.reliability_status === 'conflicting'
                              ? 'text-amber-300'
                              : 'text-red-300'
                        }`}
                      >
                        <ShieldCheck className="h-3 w-3" />
                        {item.reliability_status.replace(/_/g, ' ')}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="p-1 text-[#FFD36A]/80 hover:text-[#FFE9A6]"
                      title="Open Source"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                    <button
                      type="button"
                      onClick={() => void bablooApi.deleteKnowledgeItem(item.id).then(loadAll)}
                      className="p-1 text-red-400/80 hover:text-red-300"
                      title="Remove Knowledge"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <p className="text-xs text-[#FFF8E8]/85 leading-relaxed">{item.summary}</p>
                {item.facts.length > 0 && (
                  <ul className="list-disc list-inside text-[11px] text-[#FFE9A6]/80 space-y-0.5">
                    {item.facts.slice(0, 3).map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))
          )}
        </div>

        {/* Right Column: Personal Knowledge Profile + Failed Tasks */}
        <div className="space-y-4">
          <form onSubmit={handleSaveProfile} className="holo-floating-panel rounded-xl p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wider text-[#FFD36A]/85 font-semibold flex items-center gap-1.5">
                <UserCheck className="h-3.5 w-3.5" /> Personal Knowledge Profile
              </span>
              {profile?.id && (
                <button
                  type="button"
                  onClick={() => void bablooApi.deletePersonalProfile().then(loadAll)}
                  className="text-[10px] text-red-400 hover:underline"
                >
                  Clear
                </button>
              )}
            </div>
            <label className="flex items-center gap-2 text-[11px] text-[#FFE9A6]/85 cursor-pointer">
              <input
                type="checkbox"
                checked={profileConsent}
                onChange={(e) => setProfileConsent(e.target.checked)}
                className="accent-[#FFD36A]"
              />
              Consent granted to store my personal profile
            </label>
            <input
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
              placeholder="Preferred Name"
              className="w-full bg-[#050608]/90 border border-[#FFD36A]/30 rounded px-2.5 py-1 text-xs text-[#FFF8E8]"
            />
            <input
              value={profileSkills}
              onChange={(e) => setProfileSkills(e.target.value)}
              placeholder="Skills (comma separated)"
              className="w-full bg-[#050608]/90 border border-[#FFD36A]/30 rounded px-2.5 py-1 text-xs text-[#FFF8E8]"
            />
            <input
              value={profileGoals}
              onChange={(e) => setProfileGoals(e.target.value)}
              placeholder="Learning Goals (comma separated)"
              className="w-full bg-[#050608]/90 border border-[#FFD36A]/30 rounded px-2.5 py-1 text-xs text-[#FFF8E8]"
            />
            <button
              type="submit"
              disabled={busy || !profileConsent}
              className="w-full py-1.5 rounded border border-[#FFD36A]/55 bg-[#FFB52E]/15 text-[#FFE9A6] text-xs hover:bg-[#FFB52E]/25 disabled:opacity-40"
            >
              Save Personal Profile
            </button>
          </form>

          <div className="holo-floating-panel rounded-xl p-3.5 space-y-2">
            <div className="text-xs uppercase tracking-wider text-[#FFD36A]/85 font-semibold flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 text-amber-400" /> Learning Tasks & Warnings ({tasks.length})
            </div>
            {failedTasks.length > 0 && (
              <div className="text-[11px] text-red-300">
                {failedTasks.length} failed task(s) logged with backoff details.
              </div>
            )}
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {tasks.slice(0, 8).map((t) => (
                <div key={t.id} className="text-[11px] border border-[#FFD36A]/20 rounded p-2 bg-[#050608]/60">
                  <div className="flex justify-between">
                    <span className="text-[#FFF8E8] font-medium truncate">{t.topic}</span>
                    <span className="text-[#FFD36A]/80 uppercase text-[10px]">{t.status}</span>
                  </div>
                  {(t.result_summary || t.last_error) && (
                    <div className="text-[10px] text-[#FFE9A6]/70 mt-0.5 truncate">
                      {t.last_error || t.result_summary}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
