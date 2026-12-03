import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Square,
  Terminal,
} from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';
import type { AgentStepRecord, AgentTaskRecord, AutonomyConfig } from '../types/babloo';

const SAMPLE_GOALS = [
  'Open Chrome, search for Python interview questions and save useful results in a document.',
  'Open Notepad',
  'Create folder BablooNotes',
  'Take a screenshot',
  'Set volume to 50%',
  'Chrome open pannu, FastAPI tutorial search pannu',
];

function formatExecutionPhase(task: AgentTaskRecord): string {
  if (task.status === 'running') {
    const hasCompleted = task.steps.some((s) => s.status === 'completed');
    return hasCompleted ? 'EXECUTING / VERIFYING' : 'PLANNING / EXECUTING';
  }
  if (task.status === 'awaiting_confirmation') return 'WAITING_FOR_APPROVAL';
  if (task.status === 'completed') {
    const allVerified =
      task.steps.length > 0 &&
      task.steps.every((s) => Boolean(s.verified ?? (s.result as { verified?: boolean } | undefined)?.verified));
    return allVerified ? 'COMPLETED & VERIFIED' : 'COMPLETED';
  }
  if (task.status === 'failed') {
    const someDone = task.steps.some((s) => s.status === 'completed');
    return someDone ? 'PARTIALLY_COMPLETED' : 'FAILED';
  }
  return task.status.toUpperCase();
}

function stepStatusBadge(status: string): string {
  switch (status) {
    case 'completed':
      return 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300';
    case 'running':
      return 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200 animate-pulse';
    case 'awaiting_confirmation':
      return 'border-amber-400/40 bg-amber-500/15 text-amber-200';
    case 'failed':
      return 'border-rose-400/40 bg-rose-500/15 text-rose-300';
    case 'stopped':
    case 'cancelled':
      return 'border-orange-400/40 bg-orange-500/15 text-orange-200';
    default:
      return 'border-slate-500/40 bg-slate-500/10 text-slate-300';
  }
}

function StepIcon({ status }: { status: string }) {
  if (status === 'completed') return <CheckCircle2 className="h-4 w-4 text-emerald-400" />;
  if (status === 'failed') return <AlertTriangle className="h-4 w-4 text-rose-400" />;
  if (status === 'awaiting_confirmation') return <ShieldAlert className="h-4 w-4 text-amber-300" />;
  if (status === 'running') return <RefreshCw className="h-4 w-4 text-cyan-300 animate-spin" />;
  return <Clock className="h-4 w-4 text-slate-400" />;
}

export function AgentWorkspacePage() {
  const { paired, setSection } = useBablooWebStore();
  const [goal, setGoal] = useState('');
  const [tasks, setTasks] = useState<AgentTaskRecord[]>([]);
  const [selectedTask, setSelectedTask] = useState<AgentTaskRecord | null>(null);
  const [autonomy, setAutonomy] = useState<AutonomyConfig | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!paired || !bablooApi.hasToken()) {
      return;
    }
    try {
      const [taskList, autonomyCfg] = await Promise.all([
        bablooApi.listAgentTasks(20),
        bablooApi.getAutonomy(),
      ]);
      setTasks(taskList);
      setAutonomy(autonomyCfg);
      if (taskList.length > 0) {
        setSelectedTask((prev) => {
          if (!prev) return taskList[0];
          return taskList.find((t) => t.task_id === prev.task_id) || taskList[0];
        });
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Agent Workspace.');
    }
  }, [paired]);

  useEffect(() => {
    if (!paired) return;
    loadWorkspace();
    const timer = window.setInterval(loadWorkspace, 3500);
    return () => window.clearInterval(timer);
  }, [paired, loadWorkspace]);

  const handleRunTask = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = goal.trim();
    if (!trimmed) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await bablooApi.createAgentTask(trimmed);
      setSelectedTask(created);
      setGoal('');
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to execute agent task.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStopTask = async () => {
    if (!selectedTask) return;
    setStopping(true);
    try {
      const updated = await bablooApi.stopAgentTask(selectedTask.task_id);
      setSelectedTask(updated);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to stop task.');
    } finally {
      setStopping(false);
    }
  };

  const canStop =
    selectedTask &&
    ['pending', 'running', 'awaiting_confirmation'].includes(selectedTask.status);

  return (
    <div className="h-full overflow-y-auto px-4 py-3 space-y-4">
      <div className="hud-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-lg border border-cyan-400/40 bg-cyan-500/15 flex items-center justify-center text-cyan-300">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold tracking-wide text-cyan-100">
              AUTONOMOUS AGENT WORKSPACE
            </h2>
            <p className="text-xs text-slate-400">
              Multilingual task planner, verified desktop execution, and live audit trace
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs">
          {autonomy ? (
            <div
              className={`px-3 py-1.5 rounded-md border flex items-center gap-1.5 ${
                autonomy.emergency_halted
                  ? 'border-rose-400/50 bg-rose-500/15 text-rose-200'
                  : 'border-cyan-400/35 bg-cyan-500/10 text-cyan-200'
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>
                Mode: <strong className="uppercase">{autonomy.mode.replace('_', ' ')}</strong>
                {autonomy.emergency_halted ? ' • EMERGENCY HALTED' : ''}
              </span>
            </div>
          ) : null}
          <button
            type="button"
            onClick={loadWorkspace}
            className="px-2.5 py-1.5 rounded-md border border-cyan-500/30 bg-slate-900/70 text-cyan-200 hover:bg-cyan-500/15 transition"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {!paired ? (
        <div className="hud-card p-6 text-center space-y-3 border-cyan-500/40">
          <div className="text-sm font-semibold text-cyan-200">Device Pairing Required</div>
          <p className="text-xs text-slate-300">
            Pair this Web HUD to authenticate with a Bearer token before running autonomous agent tasks.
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

      <form onSubmit={handleRunTask} className="hud-card p-4 space-y-3">
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="Describe a goal in English, Tamil, Tanglish, Malayalam, Telugu, or Kannada..."
            className="flex-1 rounded-md border border-cyan-500/30 bg-slate-950/75 px-3 py-2 text-sm text-cyan-50 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={submitting || !goal.trim()}
            className="px-4 py-2 rounded-md bg-cyan-500/20 border border-cyan-400/50 text-cyan-100 text-sm font-medium hover:bg-cyan-500/30 disabled:opacity-50 flex items-center justify-center gap-1.5 transition"
          >
            <Play className="h-4 w-4" />
            {submitting ? 'Planning & Running...' : 'Run Agent Task'}
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {SAMPLE_GOALS.map((sample) => (
            <button
              key={sample}
              type="button"
              onClick={() => setGoal(sample)}
              className="text-[11px] px-2.5 py-1 rounded border border-slate-700/80 bg-slate-900/60 text-slate-300 hover:border-cyan-400/40 hover:text-cyan-200 transition"
            >
              {sample}
            </button>
          ))}
        </div>

        {error ? (
          <div className="rounded border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        ) : null}
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-4 hud-card p-3 space-y-2">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-cyan-300/80 px-1">
            <span>Recent Tasks ({tasks.length})</span>
          </div>
          <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
            {tasks.length === 0 ? (
              <p className="text-xs text-slate-400 px-1 py-4">
                No agent tasks yet. Enter a goal above to plan and execute.
              </p>
            ) : (
              tasks.map((task) => (
                <button
                  key={task.task_id}
                  type="button"
                  onClick={() => setSelectedTask(task)}
                  className={`w-full text-left p-2.5 rounded-md border transition ${
                    selectedTask?.task_id === task.task_id
                      ? 'border-cyan-400/60 bg-cyan-500/15'
                      : 'border-slate-700/70 bg-slate-900/50 hover:border-cyan-500/35'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span
                      className={`text-[10px] uppercase px-1.5 py-0.5 rounded border ${stepStatusBadge(
                        task.status
                      )}`}
                    >
                      {task.status}
                    </span>
                    <span className="text-[10px] text-slate-400">{task.language}</span>
                  </div>
                  <div className="text-xs text-slate-100 line-clamp-2">{task.goal}</div>
                  <div className="text-[10px] text-slate-400 mt-1">
                    {task.steps.length} step(s)
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-8 space-y-4">
          {selectedTask ? (
            <>
              <div className="hud-card p-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span
                        className={`text-[10px] uppercase px-2 py-0.5 rounded border ${stepStatusBadge(
                          selectedTask.status
                        )}`}
                      >
                        {formatExecutionPhase(selectedTask)}
                      </span>
                      <span className="text-xs text-slate-400">
                        Lang: {selectedTask.language}
                      </span>
                      {selectedTask.created_at && selectedTask.completed_at ? (
                        <span className="text-[10px] text-slate-400">
                          Duration:{' '}
                          {Math.max(
                            0,
                            Math.round(
                              (new Date(selectedTask.completed_at).getTime() -
                                new Date(selectedTask.created_at).getTime()) /
                                100
                            ) / 10
                          )}
                          s
                        </span>
                      ) : null}
                      {selectedTask.duplicate_prevented ? (
                        <span className="text-[10px] px-2 py-0.5 rounded border border-amber-400/40 bg-amber-500/10 text-amber-200">
                          Duplicate Prevented
                        </span>
                      ) : null}
                    </div>
                    <h3 className="text-sm font-medium text-cyan-50 mt-1.5">
                      {selectedTask.goal}
                    </h3>
                  </div>

                  <button
                    type="button"
                    onClick={handleStopTask}
                    disabled={!canStop || stopping}
                    className="px-3 py-1.5 rounded-md border border-rose-400/50 bg-rose-500/15 text-rose-200 text-xs font-medium hover:bg-rose-500/25 disabled:opacity-40 flex items-center gap-1.5 transition"
                  >
                    <Square className="h-3.5 w-3.5" />
                    Stop Task
                  </button>
                </div>

                {selectedTask.error ? (
                  <div className="rounded border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                    {selectedTask.error}
                  </div>
                ) : null}

                <div className="space-y-2">
                  <div className="text-xs uppercase tracking-wider text-cyan-300/80">
                    Execution Plan ({selectedTask.steps.length} steps)
                  </div>
                  {selectedTask.steps.map((step: AgentStepRecord) => (
                    <div
                      key={step.step_id}
                      className="rounded-md border border-slate-700/80 bg-slate-950/60 p-2.5 flex items-start justify-between gap-3"
                    >
                      <div className="flex items-start gap-2.5">
                        <div className="mt-0.5">
                          <StepIcon status={step.status} />
                        </div>
                        <div>
                          <div className="text-xs font-medium text-slate-100">
                            {step.index + 1}. {step.title}
                          </div>
                          <div className="text-[11px] text-cyan-300/80 font-mono">
                            {step.action_name}
                            {Boolean(step.verified ?? (step.result as { verified?: boolean } | undefined)?.verified) ? (
                              <span className="ml-2 text-emerald-300 font-sans">• Verified</span>
                            ) : null}
                          </div>
                          {(step.result_message || (step.result as { message?: string } | undefined)?.message) ? (
                            <div className="text-[11px] text-slate-300 mt-1">
                              {String(step.result_message || (step.result as { message?: string } | undefined)?.message)}
                            </div>
                          ) : null}
                          {(() => {
                            const ev =
                              step.evidence ||
                              (step.result as { evidence?: Record<string, unknown> } | undefined)?.evidence;
                            if (!ev || Object.keys(ev).length === 0) return null;
                            return (
                              <div className="text-[10px] text-slate-400 font-mono mt-1 break-all">
                                {Object.entries(ev)
                                  .filter(([, v]) => v !== null && v !== undefined && typeof v !== 'object')
                                  .slice(0, 3)
                                  .map(([k, v]) => `${k}: ${String(v)}`)
                                  .join(' | ')}
                              </div>
                            );
                          })()}
                          {step.error ? (
                            <div className="text-[11px] text-rose-300 mt-1">{step.error}</div>
                          ) : null}
                        </div>
                      </div>
                      <span
                        className={`text-[10px] uppercase px-2 py-0.5 rounded border shrink-0 ${stepStatusBadge(
                          step.status
                        )}`}
                      >
                        {step.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="hud-card p-4 space-y-2">
                <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-cyan-300/80">
                  <Terminal className="h-3.5 w-3.5" />
                  <span>Execution Logs</span>
                </div>
                <div className="max-h-48 overflow-y-auto rounded bg-slate-950/80 border border-slate-800 p-2.5 space-y-1 font-mono text-[11px]">
                  {selectedTask.logs.map((log, i) => (
                    <div key={`${log.timestamp}-${i}`} className="flex gap-2">
                      <span className="text-slate-500 shrink-0">
                        {new Date(log.timestamp).toLocaleTimeString()}
                      </span>
                      <span
                        className={
                          log.level === 'error'
                            ? 'text-rose-300'
                            : log.level === 'warning'
                            ? 'text-amber-300'
                            : 'text-cyan-200'
                        }
                      >
                        [{log.level.toUpperCase()}]
                      </span>
                      <span className="text-slate-200">{log.message}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <div className="hud-card p-8 text-center text-xs text-slate-400">
              Select or run an autonomous agent task to inspect its plan, step verification, and logs.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
