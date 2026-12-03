import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertOctagon,
  BrainCircuit,
  CheckCircle2,
  GitBranch,
  Play,
  RotateCcw,
  Scale,
  ShieldAlert,
} from 'lucide-react';
import { bablooApi } from '../services/api/bablooApi';
import { useBablooWebStore } from '../stores/useBablooWebStore';
import type {
  ReasoningAnalysisResponse,
  ReasoningDecisionRecord,
  ReasoningPlanRecord,
} from '../types/babloo';

export const ReasoningPage: React.FC = () => {
  const { paired, preferredProvider, preferredLanguage } = useBablooWebStore();
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<string>('');
  const [analysis, setAnalysis] = useState<ReasoningAnalysisResponse | null>(null);
  const [decisions, setDecisions] = useState<ReasoningDecisionRecord[]>([]);
  const [plans, setPlans] = useState<ReasoningPlanRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState<string>('idle');
  const [emergencyStopped, setEmergencyStopped] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    if (!paired || !bablooApi.hasToken()) return;
    try {
      const [decList, planList] = await Promise.all([
        bablooApi.listReasoningDecisions(10),
        bablooApi.listReasoningPlans(10),
      ]);
      setDecisions(decList);
      setPlans(planList);
    } catch {
      // handled gracefully
    }
  }, [paired]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (!q) return;
    setBusy(true);
    setStage('analyzing');
    setError(null);
    try {
      const res = await bablooApi.analyzeReasoning(q, {
        preferredProvider,
        preferredLanguage,
        mode: mode || undefined,
      });
      setAnalysis(res);
      setStage('completed');
      await loadHistory();
    } catch (err) {
      setStage('failed');
      setError(err instanceof Error ? err.message : 'Reasoning analysis failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleExecutePlan = async (planId: string) => {
    setBusy(true);
    setStage('executing');
    setError(null);
    try {
      await bablooApi.executeReasoningPlan(planId);
      setStage('completed');
      await loadHistory();
    } catch (err) {
      setStage('failed');
      setError(err instanceof Error ? err.message : 'Plan execution failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleCancelPlan = async (planId: string) => {
    setBusy(true);
    try {
      await bablooApi.cancelReasoningPlan(planId);
      await loadHistory();
    } finally {
      setBusy(false);
    }
  };

  const handleRetryPlan = async (planId: string) => {
    setBusy(true);
    setStage('executing');
    try {
      await bablooApi.retryReasoningPlan(planId);
      setStage('completed');
      await loadHistory();
    } catch (err) {
      setStage('failed');
      setError(err instanceof Error ? err.message : 'Plan retry failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyToggle = async () => {
    setBusy(true);
    try {
      const res = emergencyStopped
        ? await bablooApi.resumeReasoning()
        : await bablooApi.emergencyStopReasoning();
      setEmergencyStopped(Boolean(res.emergency_stopped));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-4 space-y-4">
      {/* Header & Global Emergency Stop */}
      <div className="holo-floating-panel rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-full border border-[#FFD36A]/60 bg-[#FFB52E]/10 grid place-items-center">
            <BrainCircuit className="h-5 w-5 text-[#FFD36A]" />
          </div>
          <div>
            <h2 className="text-sm font-orbitron tracking-[0.16em] text-[#FFE9A6] uppercase">
              Reasoning &amp; Decision Intelligence
            </h2>
            <p className="text-[11px] text-[#FFD36A]/75">
              Multi-Step Planning · Option Comparison · Risk &amp; Cost Analysis · Knowledge-Aware Verification
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void handleEmergencyToggle()}
          disabled={busy}
          className={`px-3 py-1.5 rounded border text-xs flex items-center gap-1.5 transition ${
            emergencyStopped
              ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-300'
              : 'border-red-500/60 bg-red-500/15 text-red-300 hover:bg-red-500/25'
          }`}
        >
          {emergencyStopped ? <RotateCcw className="h-3.5 w-3.5" /> : <AlertOctagon className="h-3.5 w-3.5" />}
          {emergencyStopped ? 'Resume Reasoning' : 'Emergency Stop'}
        </button>
      </div>

      {/* Reasoning Input */}
      <form onSubmit={handleAnalyze} className="holo-floating-panel rounded-xl p-4 space-y-3">
        <div className="flex flex-wrap gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder='e.g. "Compare FastAPI vs Django for an AI cybersecurity project" or "Help me build an AI cybersecurity project"'
            className="flex-1 min-w-[260px] bg-[#050608]/90 border border-[#FFD36A]/35 rounded px-3 py-2 text-xs text-[#FFF8E8] focus:outline-none focus:border-[#FFD36A]"
          />
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="bg-[#050608] border border-[#FFD36A]/35 rounded px-2.5 py-2 text-xs text-[#FFE9A6]"
          >
            <option value="">Auto Mode</option>
            <option value="decision_comparison">Decision Comparison</option>
            <option value="project_planning">Project Planning</option>
            <option value="problem_solving">Problem Solving</option>
          </select>
          <button
            type="submit"
            disabled={busy || !paired || !query.trim()}
            className="px-4 py-2 rounded border border-[#FFD36A]/65 bg-[#FFB52E]/20 text-[#FFE9A6] text-xs font-semibold hover:bg-[#FFB52E]/30 disabled:opacity-40"
          >
            {busy ? 'Analyzing...' : 'Analyze & Plan'}
          </button>
        </div>
        {error && <div className="text-xs text-red-300">{error}</div>}
        <div className="flex flex-wrap gap-1.5 text-[10px] uppercase tracking-wider">
          {[
            'Understanding Request',
            'Retrieving Knowledge',
            'Analyzing Options',
            'Building Plan',
            'Authorizing & Executing',
            'Verifying Results',
          ].map((label, idx) => {
            const active =
              (stage === 'analyzing' && idx <= 3) ||
              (stage === 'executing' && idx <= 4) ||
              (stage === 'completed' && idx <= 5);
            return (
              <span
                key={label}
                className={`px-2 py-0.5 rounded border transition ${
                  active
                    ? 'border-[#FFD36A]/70 bg-[#FFB52E]/15 text-[#FFE9A6]'
                    : 'border-[#FFD36A]/20 text-[#FFD36A]/50'
                }`}
              >
                {label}
              </span>
            );
          })}
        </div>
      </form>

      {/* Active Analysis Result */}
      {analysis && (
        <div className="space-y-4">
          <div className="holo-floating-panel rounded-xl p-4 space-y-2">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-[#FFD36A]/80">
              <span>Objective: {analysis.objective}</span>
              <span>
                {analysis.category} · {analysis.provider}/{analysis.model}
              </span>
            </div>
            <p className="text-xs text-[#FFF8E8] leading-relaxed whitespace-pre-line">
              {analysis.user_reply}
            </p>
            {analysis.recommended_option && (
              <div className="text-xs text-emerald-300 flex items-center gap-1.5 pt-1">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Recommended: <span className="font-semibold">{analysis.recommended_option}</span>
              </div>
            )}
          </div>

          {/* Options Comparison Matrix */}
          {analysis.options.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {analysis.options.map((opt, idx) => (
                <div key={idx} className="holo-floating-panel rounded-xl p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#FFE9A6] flex items-center gap-1.5">
                      <Scale className="h-3.5 w-3.5 text-[#FFD36A]" /> {opt.name}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded border border-[#FFD36A]/35 text-[#FFD36A]">
                      Score {opt.priority_score}/10 · Risk: {opt.risk_level}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#FFD36A]/75">
                    Est. Time: {opt.estimated_time} · Cost: {opt.estimated_cost}
                  </div>
                  <div className="text-[11px] text-emerald-300/90">
                    Pros: {(opt.pros || []).join('; ')}
                  </div>
                  <div className="text-[11px] text-amber-300/90">
                    Cons: {(opt.cons || []).join('; ')}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Epistemic Distinction: Verified Facts vs Assumptions vs Uncertainties */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[11px]">
            <div className="holo-floating-panel rounded-xl p-3 space-y-1">
              <div className="uppercase tracking-wider text-emerald-300 font-semibold">Verified Facts</div>
              <ul className="list-disc list-inside text-[#FFF8E8]/80 space-y-0.5">
                {(analysis.verified_facts.length ? analysis.verified_facts : ['None retrieved']).map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            </div>
            <div className="holo-floating-panel rounded-xl p-3 space-y-1">
              <div className="uppercase tracking-wider text-[#FFD36A] font-semibold">Assumptions</div>
              <ul className="list-disc list-inside text-[#FFF8E8]/80 space-y-0.5">
                {(analysis.assumptions.length ? analysis.assumptions : ['Standard environment']).map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
            <div className="holo-floating-panel rounded-xl p-3 space-y-1">
              <div className="uppercase tracking-wider text-amber-300 font-semibold flex items-center gap-1">
                <ShieldAlert className="h-3.5 w-3.5" /> Uncertainties
              </div>
              <ul className="list-disc list-inside text-[#FFF8E8]/80 space-y-0.5">
                {(analysis.uncertainties.length ? analysis.uncertainties : ['None flagged']).map((u, i) => (
                  <li key={i}>{u}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Persisted Plans & Decisions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="holo-floating-panel rounded-xl p-3.5 space-y-2">
          <div className="text-xs uppercase tracking-wider text-[#FFD36A]/85 font-semibold flex items-center gap-1.5">
            <GitBranch className="h-3.5 w-3.5" /> Task Plans ({plans.length})
          </div>
          {plans.map((p) => (
            <div key={p.id} className="border border-[#FFD36A]/25 rounded p-2.5 bg-[#050608]/60 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#FFF8E8] truncate">{p.goal}</span>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[10px] uppercase text-[#FFD36A]">{p.status}</span>
                  {(p.status === 'planned' || p.status === 'running') && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleExecutePlan(p.id)}
                      className="px-2 py-0.5 rounded border border-emerald-400/50 bg-emerald-500/15 text-emerald-300 text-[10px] flex items-center gap-1"
                    >
                      <Play className="h-2.5 w-2.5" /> Execute
                    </button>
                  )}
                  {p.status === 'failed' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleRetryPlan(p.id)}
                      className="px-2 py-0.5 rounded border border-amber-400/50 bg-amber-500/15 text-amber-300 text-[10px] flex items-center gap-1"
                    >
                      <RotateCcw className="h-2.5 w-2.5" /> Retry
                    </button>
                  )}
                  {(p.status === 'planned' || p.status === 'running') && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleCancelPlan(p.id)}
                      className="px-2 py-0.5 rounded border border-red-400/50 bg-red-500/15 text-red-300 text-[10px]"
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </div>
              <div className="space-y-0.5 text-[11px] text-[#FFE9A6]/80">
                {p.steps.map((s) => (
                  <div key={s.step_number} className="flex justify-between gap-2">
                    <span className="truncate">
                      {s.step_number}. {s.title}
                      {s.depends_on.length ? ` (deps: ${s.depends_on.join(',')})` : ''}
                    </span>
                    <span className="text-[10px] uppercase opacity-75">{s.status}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className="holo-floating-panel rounded-xl p-3.5 space-y-2">
          <div className="text-xs uppercase tracking-wider text-[#FFD36A]/85 font-semibold">
            Decision History ({decisions.length})
          </div>
          {decisions.map((d) => (
            <div key={d.id} className="border border-[#FFD36A]/25 rounded p-2.5 bg-[#050608]/60 space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-[#FFF8E8] font-medium truncate">{d.objective}</span>
                <span className="text-[10px] uppercase text-[#FFD36A]/80">{d.category}</span>
              </div>
              {d.recommended_option && (
                <div className="text-[11px] text-emerald-300">Rec: {d.recommended_option}</div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
