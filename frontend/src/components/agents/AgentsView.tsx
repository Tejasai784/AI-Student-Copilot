import React, { useState, useEffect } from 'react';
import {
  Activity,
  Terminal,
  Clock,
  CheckCircle,
  AlertCircle,
  Play,
  RotateCcw,
  Cpu,
  ChevronRight,
} from 'lucide-react';
import { api } from '../../lib/api';
import { AgentRunItem } from '../../types';
import { BentoCard, PageHeader, StatusPill } from '../ui/Primitives';

const getRunStatusTone = (status?: string): 'good' | 'weak' | 'spark' | 'focus' | 'muted' => {
  const normalized = (status || '').toUpperCase();
  if (normalized.includes('FAIL') || normalized.includes('ERROR')) return 'weak';
  if (normalized.includes('RUN') || normalized.includes('PEND') || normalized.includes('PROGRESS')) {
    return 'spark';
  }
  if (normalized.includes('COMPLET') || normalized.includes('SUCCESS') || normalized === 'OK') {
    return 'good';
  }
  return normalized ? 'focus' : 'muted';
};

export const AgentsView: React.FC = () => {
  const [runs, setRuns] = useState<AgentRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<AgentRunItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);

  // Live test orchestrator
  const [orchestratorQuery, setOrchestratorQuery] = useState('');
  const [runningOrchestration, setRunningOrchestration] = useState(false);
  const [orchestrationResult, setOrchestrationResult] = useState<any | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadRuns = async () => {
    try {
      setLoading(true);
      const data = await api.getAgentRuns(30);
      setRuns(data);
      if (data.length > 0 && !selectedRun) {
        handleInspectRun(data[0].id);
      }
    } catch (err) {
      console.error('Failed to load agent runs:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  const handleInspectRun = async (id: number) => {
    try {
      setErrorMsg(null);
      setLoadingDetails(true);
      const details = await api.getAgentRun(id);
      setSelectedRun(details);
    } catch (err: any) {
      setErrorMsg(`Could not load run: ${err.message}`);
    } finally {
      setLoadingDetails(false);
    }
  };

  const handleRunOrchestration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orchestratorQuery.trim()) return;

    try {
      setErrorMsg(null);
      setRunningOrchestration(true);
      const res = await api.orchestrateQuery(orchestratorQuery.trim());
      setOrchestrationResult(res);
      await loadRuns();
      if (res.agent_run_id) {
        await handleInspectRun(res.agent_run_id);
      }
    } catch (err: any) {
      setErrorMsg(`Orchestration failed: ${err.message}`);
    } finally {
      setRunningOrchestration(false);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Autonomous Runtime"
          title="Multi-Agent Orchestrator & Execution Traces"
          description="Observe autonomous specialist agent state transitions, tool invocations, and self-evaluation scorecards."
          action={
            <>
              <StatusPill tone="focus" dot>
                {runs.length} {runs.length === 1 ? 'Run' : 'Runs'} Logged
              </StatusPill>
              <button
                type="button"
                onClick={loadRuns}
                disabled={loading}
                className="px-3.5 py-2 rounded-xl glass-surface border text-ink text-xs font-semibold hover:border-focus/40 transition-colors flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/25 disabled:opacity-50"
              >
                <RotateCcw size={13} className={loading ? 'animate-spin' : ''} />
                <span>Refresh</span>
              </button>
            </>
          }
        />

        {/* Hero Live Query Orchestrator Panel */}
        <BentoCard variant="hero" interactive={false} className="p-5 md:p-6 space-y-4">
          <div
            className="pointer-events-none absolute -top-20 -right-12 h-56 w-56 rounded-full blur-3xl opacity-80"
            style={{ background: 'var(--ambient-cyan)' }}
          />
          <div
            className="pointer-events-none absolute -bottom-24 left-10 h-48 w-48 rounded-full blur-3xl opacity-65"
            style={{ background: 'var(--ambient-violet)' }}
          />

          <div className="relative flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="h-9 w-9 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                <Cpu size={18} />
              </div>
              <div>
                <h2 className="font-heading font-bold text-sm text-ink">
                  Execute Live Agent Orchestration
                </h2>
                <p className="text-[11px] font-mono text-ink-muted uppercase tracking-wider">
                  Multi-step dispatch &amp; self-evaluation
                </p>
              </div>
            </div>

            <StatusPill
              tone={runningOrchestration ? 'spark' : 'good'}
              dot
              pulse={runningOrchestration}
            >
              {runningOrchestration ? 'Orchestrating' : 'Ready'}
            </StatusPill>
          </div>

          <form onSubmit={handleRunOrchestration} className="relative flex flex-col sm:flex-row gap-3">
            <input
              type="text"
              value={orchestratorQuery}
              onChange={(e) => setOrchestratorQuery(e.target.value)}
              placeholder="e.g. 'Plan my preparation for Distributed Systems Unit 2 and test me with a hard question'..."
              className="flex-1 min-w-0 px-4 py-2.5 rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 text-xs text-ink placeholder:text-ink-muted/80 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors"
            />

            <button
              type="submit"
              disabled={runningOrchestration || !orchestratorQuery.trim()}
              className="px-5 py-2.5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/40 flex-shrink-0"
            >
              {runningOrchestration ? (
                <>
                  <RotateCcw size={14} className="animate-spin" />
                  <span>Orchestrating...</span>
                </>
              ) : (
                <>
                  <Play size={14} />
                  <span>Dispatch Agents</span>
                </>
              )}
            </button>
          </form>

          {errorMsg && (
            <div className="relative p-3.5 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 min-w-0">
                <AlertCircle size={15} className="flex-shrink-0" />
                <span className="break-words">{errorMsg}</span>
              </div>
              <button
                type="button"
                onClick={() => setErrorMsg(null)}
                className="font-semibold underline flex-shrink-0 hover:opacity-80 focus:outline-none focus:ring-2 focus:ring-weak/30 rounded"
              >
                Dismiss
              </button>
            </div>
          )}

          {orchestrationResult && (
            <div className="relative space-y-3">
              {orchestrationResult.combined_summary && (
                <div className="p-4 rounded-2xl glass-surface border text-xs text-ink whitespace-pre-wrap break-words leading-relaxed max-h-60 overflow-y-auto">
                  {orchestrationResult.combined_summary}
                </div>
              )}
              {orchestrationResult.evaluation && (
                <div className="p-3.5 rounded-2xl glass-surface border text-xs flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <StatusPill tone="focus" dot>
                      Self-Evaluation Score:{' '}
                      {((orchestrationResult.evaluation.overall_score || 0) * 100).toFixed(0)}%
                    </StatusPill>
                  </div>
                  <span className="text-good font-semibold flex items-center gap-1.5 break-words">
                    <CheckCircle size={14} className="flex-shrink-0" />
                    <span>Feedback: {orchestrationResult.evaluation.feedback}</span>
                  </span>
                </div>
              )}
            </div>
          )}
        </BentoCard>

        {/* Two Column Bento Layout: Past Runs vs Inspected Trace */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Past Runs */}
          <BentoCard interactive={false} className="lg:col-span-4 p-4 space-y-3 min-w-0">
            <div className="flex items-center justify-between px-1 pb-2 border-b border-border/60">
              <span className="text-[11px] font-mono font-medium text-ink-muted uppercase tracking-[0.12em]">
                Execution Logs ({runs.length})
              </span>
              <Activity size={14} className="text-focus" />
            </div>

            {loading ? (
              <div className="py-12 text-center text-xs text-ink-muted space-y-2">
                <RotateCcw size={16} className="mx-auto text-focus animate-spin" />
                <p>Loading agent runs...</p>
              </div>
            ) : runs.length === 0 ? (
              <div className="glass-surface border rounded-2xl p-8 text-center text-xs text-ink-muted">
                No agent runs logged yet. Execute a query above to initiate a run!
              </div>
            ) : (
              <div className="space-y-2 max-h-[680px] overflow-y-auto pr-1">
                {runs.map((r) => {
                  const isSelected = selectedRun?.id === r.id;
                  return (
                    <button
                      type="button"
                      key={r.id}
                      onClick={() => handleInspectRun(r.id)}
                      className={`w-full text-left p-3.5 rounded-xl border transition-all focus:outline-none focus:ring-2 focus:ring-focus/30 ${
                        isSelected
                          ? 'glass-surface-strong border-focus/50 shadow-sm ring-1 ring-focus/20'
                          : 'border-border/80 bg-surface/40 dark:bg-surface/25 hover:bg-surface/75 hover:border-focus/30 text-ink'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-bold text-focus uppercase truncate">
                          {r.agent_name}
                        </span>
                        <StatusPill
                          tone={getRunStatusTone(r.status)}
                          className="text-[10px] py-0.5 px-2 font-mono uppercase"
                        >
                          {r.status}
                        </StatusPill>
                      </div>

                      <p className="text-xs text-ink font-medium mt-1.5 truncate">{r.input_query}</p>

                      <div className="flex items-center justify-between gap-2 text-[10px] text-ink-muted mt-2.5 font-mono">
                        <span className="flex items-center gap-1">
                          <Terminal size={11} />
                          {r.tool_calls_count || 0} tool calls
                        </span>
                        <span className="flex items-center gap-1">
                          <Clock size={11} />
                          {r.started_at ? new Date(r.started_at).toLocaleTimeString() : ''}
                          {isSelected && <ChevronRight size={12} className="text-focus" />}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </BentoCard>

          {/* Right: Trace Timeline & Tool Calls */}
          <div className="lg:col-span-8 min-w-0">
            {selectedRun ? (
              <BentoCard interactive={false} className="p-5 md:p-6 space-y-6">
                <div
                  className="pointer-events-none absolute -top-16 right-4 h-40 w-40 rounded-full blur-3xl opacity-55"
                  style={{ background: 'var(--ambient-cyan)' }}
                />

                <div className="relative border-b border-border/70 pb-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] font-mono font-bold text-focus uppercase tracking-wider">
                      RUN #{selectedRun.id} • {selectedRun.agent_name}
                    </span>
                    <div className="flex items-center gap-2">
                      {loadingDetails && (
                        <StatusPill tone="muted" className="font-mono text-[10px] py-0.5 px-2">
                          <RotateCcw size={10} className="animate-spin" />
                          Syncing
                        </StatusPill>
                      )}
                      <StatusPill
                        tone={getRunStatusTone(selectedRun.status)}
                        dot
                        className="font-mono uppercase"
                      >
                        {selectedRun.status}
                      </StatusPill>
                    </div>
                  </div>
                  <h3 className="font-heading font-semibold text-base text-ink break-words">
                    {selectedRun.input_query}
                  </h3>
                  {selectedRun.lifecycle_state && (
                    <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] font-mono">
                      <span className="px-2 py-0.5 rounded-md bg-focus/10 text-focus border border-focus/20">
                        Lifecycle: {selectedRun.lifecycle_state}
                      </span>
                      {selectedRun.correlation_id && (
                        <span className="text-ink-muted">Correlation: {selectedRun.correlation_id}</span>
                      )}
                    </div>
                  )}
                </div>

                {/* State Machine History */}
                {selectedRun.state_history && selectedRun.state_history.length > 0 && (
                  <div className="relative space-y-2">
                    <span className="text-[11px] font-mono font-medium text-ink-muted uppercase tracking-[0.12em] block">
                      State Transitions
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedRun.state_history.map((st, idx) => (
                        <span
                          key={`${st.state}-${idx}`}
                          title={st.note || st.timestamp}
                          className="px-2.5 py-1 rounded-lg bg-surface/75 border border-border/70 font-mono text-[10px] text-ink"
                        >
                          {st.state}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Tool Calls Log */}
                <div className="relative space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-mono font-medium text-ink-muted uppercase tracking-[0.12em]">
                      Tool Invocations ({selectedRun.tool_calls?.length || 0})
                    </span>
                    <Terminal size={13} className="text-ink-muted" />
                  </div>

                  {selectedRun.tool_calls && selectedRun.tool_calls.length > 0 ? (
                    <div className="space-y-3">
                      {selectedRun.tool_calls.map((tc) => (
                        <div
                          key={tc.id}
                          className="p-4 rounded-2xl glass-surface border text-xs space-y-2.5 font-mono min-w-0"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold text-focus text-[11px] break-all">
                              {tc.tool_name}
                            </span>
                            <StatusPill tone="muted" className="font-mono text-[10px] py-0.5 px-2">
                              <Clock size={10} />
                              {tc.execution_time_ms}ms
                            </StatusPill>
                          </div>

                          {tc.tool_input && (
                            <div className="glass-surface-strong border rounded-xl p-3 space-y-1 overflow-x-auto">
                              <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted block">
                                Input
                              </span>
                              <div className="text-[11px] text-ink-muted whitespace-pre-wrap break-words">
                                {tc.tool_input}
                              </div>
                            </div>
                          )}

                          {tc.tool_output && (
                            <div className="glass-surface-strong border rounded-xl p-3 space-y-1 overflow-x-auto">
                              <span className="text-[10px] font-semibold uppercase tracking-wider text-focus block">
                                Output
                              </span>
                              <div className="text-[11px] text-ink whitespace-pre-wrap break-words">
                                {tc.tool_output}
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-ink-muted glass-surface border rounded-xl p-4">
                      No external tools invoked for this run.
                    </p>
                  )}
                </div>

                {/* Final Synthesis Output Result */}
                {selectedRun.output_result && (
                  <div className="relative space-y-2.5 pt-4 border-t border-border/70">
                    <span className="text-[11px] font-mono font-medium text-ink-muted uppercase tracking-[0.12em] block">
                      Synthesized Result
                    </span>
                    <div className="p-4 rounded-2xl glass-surface border text-xs text-ink leading-relaxed whitespace-pre-wrap break-words font-sans">
                      {selectedRun.output_result}
                    </div>
                  </div>
                )}
              </BentoCard>
            ) : (
              <BentoCard interactive={false} className="p-14 text-center space-y-3">
                <div className="h-12 w-12 rounded-2xl bg-surface-muted/80 border border-border mx-auto flex items-center justify-center text-ink-muted">
                  <Activity size={22} />
                </div>
                <p className="text-xs text-ink-muted">
                  Select an execution run from the left panel to inspect its execution trace.
                </p>
              </BentoCard>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
