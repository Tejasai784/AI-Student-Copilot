import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  CheckCircle2,
  Circle,
  Calendar,
  Target,
  Clock,
} from 'lucide-react';
import { api } from '../../lib/api';
import { Goal, Subject } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';

export const GoalsView: React.FC = () => {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [loading, setLoading] = useState(true);

  // Goal decomposition prompt
  const [goalPrompt, setGoalPrompt] = useState('');
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);
  const [decomposing, setDecomposing] = useState(false);

  // Inspected Goal details
  const [activeGoal, setActiveGoal] = useState<any | null>(null);
  const [loadingGoalDetails, setLoadingGoalDetails] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [gList, sList] = await Promise.all([api.getGoals(), api.getSubjects()]);
      setGoals(gList);
      setSubjects(sList);
    } catch (err) {
      console.error('Failed to load goals:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDecomposeGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalPrompt.trim()) return;

    try {
      setErrorMsg(null);
      setDecomposing(true);
      const newGoal = await api.createGoalFromPrompt(goalPrompt.trim(), selectedSubjectId);
      setGoalPrompt('');
      await loadData();
      await handleInspectGoal(newGoal.id);
    } catch (err: any) {
      setErrorMsg(`Goal decomposition failed: ${err.message}`);
    } finally {
      setDecomposing(false);
    }
  };

  const handleInspectGoal = async (goalId: number) => {
    try {
      setErrorMsg(null);
      setLoadingGoalDetails(true);
      const details = await api.getGoal(goalId);
      setActiveGoal(details);
    } catch (err: any) {
      setErrorMsg(`Failed to load goal: ${err.message}`);
    } finally {
      setLoadingGoalDetails(false);
    }
  };

  const handleToggleTask = async (taskId: number) => {
    try {
      setErrorMsg(null);
      await api.toggleGoalTask(taskId);
      if (activeGoal) {
        await handleInspectGoal(activeGoal.id);
      }
      await loadData();
    } catch (err: any) {
      setErrorMsg(`Task toggle failed: ${err.message}`);
    }
  };

  const avgProgress =
    goals.length > 0
      ? Math.round(
          goals.reduce((sum, g) => sum + (g.progress_percentage ?? 0), 0) / goals.length
        )
      : 0;

  const activeGoalTasks: any[] = activeGoal?.tasks || [];
  const activeGoalDoneCount = activeGoalTasks.filter((t) => t.status === 'COMPLETED').length;
  const activeGoalPercent =
    typeof activeGoal?.progress_percentage === 'number'
      ? Math.round(activeGoal.progress_percentage)
      : activeGoalTasks.length > 0
      ? Math.round((activeGoalDoneCount / activeGoalTasks.length) * 100)
      : 0;

  const getStatusTone = (status?: string): 'good' | 'focus' | 'spark' | 'muted' => {
    const normalized = (status || '').toUpperCase();
    if (normalized === 'COMPLETED') return 'good';
    if (normalized === 'IN_PROGRESS' || normalized === 'ACTIVE') return 'focus';
    if (normalized === 'PENDING') return 'spark';
    return 'muted';
  };

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        {/* Header */}
        <PageHeader
          eyebrow="Goal Decomposition"
          title="Academic Goals & Autonomous Decomposition"
          description="State your high-level objective in natural language. The autonomous planner breaks it down into actionable milestones."
          action={
            <>
              <StatusPill tone="focus" dot>
                <span className="font-mono">{goals.length} Active</span>
              </StatusPill>
              {goals.length > 0 && (
                <StatusPill tone={avgProgress === 100 ? 'good' : 'muted'}>
                  <span className="font-mono">
                    <AnimatedNumber value={avgProgress} decimals={0} suffix="%" /> Avg
                  </span>
                </StatusPill>
              )}
            </>
          }
        />

        {errorMsg && (
          <div className="p-3.5 rounded-2xl glass-surface bg-weak/10 border border-weak/25 text-weak text-xs flex items-center justify-between gap-3">
            <span className="min-w-0 break-words">{errorMsg}</span>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="font-semibold underline flex-shrink-0 rounded-lg px-2 py-0.5 hover:bg-weak/10 focus:outline-none focus:ring-2 focus:ring-weak/30"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Decomposition Hero Card */}
        <BentoCard variant="hero" delay={0.04} interactive={false} className="p-5 md:p-7 space-y-4">
          <div className="pointer-events-none absolute -top-24 -right-24 w-72 h-72 rounded-full bg-focus/12 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 left-10 w-64 h-64 rounded-full bg-indigo-500/10 blur-3xl" />

          <div className="relative z-10 flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-focus to-indigo-500 text-white flex items-center justify-center shadow-sm flex-shrink-0">
              <Sparkles size={16} />
            </div>
            <div className="min-w-0">
              <h2 className="font-heading font-bold text-sm md:text-base text-ink leading-tight">
                Decompose a New Learning Goal
              </h2>
              <p className="text-[11px] font-mono text-ink-muted">
                Natural language objective → structured milestone checklist
              </p>
            </div>
          </div>

          <form onSubmit={handleDecomposeGoal} className="relative z-10 space-y-3.5 text-xs">
            <textarea
              rows={2}
              value={goalPrompt}
              onChange={(e) => setGoalPrompt(e.target.value)}
              placeholder="e.g., 'Master Dynamic Programming and Graph Algorithms before next Tuesday's exam', 'Finish Unit 3 Operating Systems notes and solve 10 practice questions'..."
              className="w-full p-3.5 rounded-xl border border-border bg-surface/85 dark:bg-canvas/70 text-ink placeholder:text-ink-muted/70 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 leading-relaxed transition-all"
            />

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
                <span className="text-[11px] font-mono uppercase tracking-wider font-semibold text-ink-muted">
                  Subject (Optional):
                </span>
                <select
                  value={selectedSubjectId ?? ''}
                  onChange={(e) =>
                    setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)
                  }
                  className="rounded-xl border border-border bg-surface/85 dark:bg-canvas/70 px-3.5 py-2 text-xs text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all max-w-full"
                >
                  <option value="" className="bg-surface text-ink">Auto-Detect Subject</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id} className="bg-surface text-ink">
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="submit"
                disabled={decomposing || !goalPrompt.trim()}
                className="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                {decomposing ? (
                  <span>Decomposing Milestones...</span>
                ) : (
                  <>
                    <Target size={14} />
                    <span>Decompose & Track</span>
                  </>
                )}
              </button>
            </div>
          </form>
        </BentoCard>

        {/* Bento Master-Detail Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5 items-start">
          {/* Goals List */}
          <div className="lg:col-span-4 space-y-3 min-w-0">
            <div className="flex items-center justify-between px-1">
              <span className="text-[11px] font-mono font-semibold text-ink-muted uppercase tracking-[0.12em]">
                Active Goals ({goals.length})
              </span>
            </div>

            {loading ? (
              <BentoCard interactive={false} className="p-6 text-center text-xs text-ink-muted animate-pulse font-mono">
                Loading goals...
              </BentoCard>
            ) : goals.length === 0 ? (
              <BentoCard variant="subtle" interactive={false} className="p-8 text-center text-xs text-ink-muted border-dashed">
                No academic goals created yet. Enter a prompt above to generate your first goal!
              </BentoCard>
            ) : (
              <div className="space-y-3">
                {goals.map((g, idx) => {
                  const isSelected = activeGoal?.id === g.id;
                  const pct = g.progress_percentage ?? 0;
                  return (
                    <BentoCard
                      key={g.id}
                      delay={0.06 + idx * 0.03}
                      className={`transition-all ${
                        isSelected
                          ? 'border-focus/55 ring-1 ring-focus/35 bg-surface/95 dark:bg-surface/85'
                          : ''
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => handleInspectGoal(g.id)}
                        className="w-full h-full p-4 text-left cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus/40 rounded-3xl"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-heading font-bold text-sm text-ink truncate">
                            {g.title}
                          </span>
                          <span className="text-xs font-mono font-bold text-focus flex-shrink-0">
                            <AnimatedNumber value={pct} decimals={0} suffix="%" />
                          </span>
                        </div>

                        <p className="text-[11px] text-ink-muted mt-1.5 line-clamp-2 leading-relaxed">
                          {g.objective}
                        </p>

                        <div className="w-full h-1.5 rounded-full bg-surface-muted mt-3.5 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-focus to-indigo-500 transition-all duration-500"
                            style={{ width: `${Math.max(0, Math.min(100, pct))}%` }}
                          />
                        </div>

                        <div className="flex items-center justify-between gap-2 mt-3">
                          <span className="text-[10px] text-ink-muted font-mono">
                            {g.completed_tasks_count || 0} / {g.tasks_count || 0} subtasks
                          </span>
                          <StatusPill tone={getStatusTone(g.status)} className="px-2 py-0.5 text-[10px]">
                            {g.status}
                          </StatusPill>
                        </div>
                      </button>
                    </BentoCard>
                  );
                })}
              </div>
            )}
          </div>

          {/* Goal Detail & Subtask Milestones */}
          <div className="lg:col-span-8 min-w-0">
            {loadingGoalDetails ? (
              <BentoCard interactive={false} className="p-12 text-center text-xs text-ink-muted animate-pulse font-mono">
                Loading goal milestones...
              </BentoCard>
            ) : activeGoal ? (
              <BentoCard variant="hero" delay={0.08} interactive={false} className="p-5 md:p-7 space-y-6">
                <div className="pointer-events-none absolute -top-24 -right-24 w-64 h-64 rounded-full bg-focus/10 blur-3xl" />

                <div className="relative z-10 flex flex-col sm:flex-row sm:items-start justify-between gap-5 border-b border-border/70 pb-5">
                  <div className="space-y-2.5 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill tone={getStatusTone(activeGoal.status)} dot>
                        <span className="font-mono uppercase tracking-wider">
                          Goal #{activeGoal.id} • {activeGoal.status}
                        </span>
                      </StatusPill>
                      {activeGoal.deadline && (
                        <StatusPill tone="muted">
                          <Calendar size={11} />
                          <span className="font-mono">
                            {new Date(activeGoal.deadline).toLocaleDateString()}
                          </span>
                        </StatusPill>
                      )}
                    </div>
                    <h2 className="font-heading font-bold text-xl text-ink leading-snug">
                      {activeGoal.title}
                    </h2>
                    <p className="text-xs md:text-sm text-ink-muted leading-relaxed">
                      {activeGoal.objective}
                    </p>
                  </div>

                  <ProgressRing
                    percent={activeGoalPercent}
                    size={90}
                    strokeWidth={8}
                    label="Done"
                    accentColor={activeGoalPercent === 100 ? 'var(--color-good)' : undefined}
                  />
                </div>

                {/* Subtasks Checklist */}
                <div className="relative z-10 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-mono font-semibold text-ink-muted uppercase tracking-[0.12em]">
                      Actionable Milestones ({activeGoal.tasks?.length || 0})
                    </span>
                    <span className="text-[11px] font-mono text-focus">
                      {activeGoalDoneCount}/{activeGoalTasks.length} complete
                    </span>
                  </div>

                  {activeGoal.tasks && activeGoal.tasks.length > 0 ? (
                    <div className="space-y-2.5">
                      {activeGoal.tasks.map((task: any) => {
                        const isDone = task.status === 'COMPLETED';
                        return (
                          <button
                            key={task.id}
                            type="button"
                            onClick={() => handleToggleTask(task.id)}
                            className={`w-full text-left p-3.5 rounded-2xl border flex items-center justify-between gap-3 cursor-pointer transition-all focus:outline-none focus:ring-2 focus:ring-focus/35 ${
                              isDone
                                ? 'bg-good/5 border-good/25 text-ink-muted'
                                : 'bg-surface-muted/35 hover:bg-surface-muted/70 border-border/80 hover:border-focus/35 text-ink'
                            }`}
                          >
                            <div className="flex items-center gap-3 min-w-0 flex-1">
                              {isDone ? (
                                <CheckCircle2 size={18} className="text-good flex-shrink-0" />
                              ) : (
                                <Circle size={18} className="text-ink-muted flex-shrink-0" />
                              )}
                              <div className="min-w-0 flex-1">
                                <span
                                  className={`text-xs md:text-sm font-semibold block truncate ${
                                    isDone ? 'line-through text-ink-muted' : 'text-ink'
                                  }`}
                                >
                                  {task.title}
                                </span>
                                {task.description && (
                                  <span className="text-[11px] text-ink-muted line-clamp-1 mt-0.5 block">
                                    {task.description}
                                  </span>
                                )}
                              </div>
                            </div>

                            {task.effort_minutes && (
                              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-surface/75 border border-border/70 text-[11px] font-mono text-ink-muted flex-shrink-0">
                                <Clock size={11} className="text-focus" />
                                ~{task.effort_minutes}m
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="py-8 rounded-2xl border border-dashed border-border bg-surface-muted/25 text-center text-xs text-ink-muted">
                      No subtasks attached to this goal.
                    </div>
                  )}
                </div>
              </BentoCard>
            ) : (
              <BentoCard
                variant="subtle"
                interactive={false}
                className="p-12 text-center space-y-3 border-dashed"
              >
                <div className="h-12 w-12 rounded-2xl bg-surface border border-border text-ink-muted flex items-center justify-center mx-auto">
                  <Target size={22} />
                </div>
                <p className="text-xs md:text-sm text-ink-muted">
                  Select a goal on the left to review and check off its milestones.
                </p>
              </BentoCard>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
