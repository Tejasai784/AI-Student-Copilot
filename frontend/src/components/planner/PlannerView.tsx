import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bell,
  Calendar,
  CheckCircle2,
  Circle,
  Clock,
  Download,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { api } from '../../lib/api';
import { StudyTaskItem } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  EASE_OUT_EXPO,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';

export const PlannerView: React.FC = () => {
  const queryClient = useQueryClient();
  const [showGenerateModal, setShowGenerateModal] = useState(false);
  const [horizon, setHorizon] = useState('weekly');
  const [examFocus, setExamFocus] = useState('Midterms');
  const [dailyMinutes, setDailyMinutes] = useState(60);
  const [generating, setGenerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    data: plan = null,
    isLoading: loading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['study-plan'],
    queryFn: () => api.getCurrentStudyPlan(),
    retry: 1,
  });

  const { data: sessionBundle } = useQuery({
    queryKey: ['study-sessions'],
    queryFn: () => api.getStudySessions(),
    retry: 1,
  });

  const { data: reminders = [] } = useQuery({
    queryKey: ['study-reminders'],
    queryFn: () => api.getReminders('PENDING'),
    retry: 1,
  });

  const handleToggleTask = async (taskId: number) => {
    try {
      setErrorMsg(null);
      await api.toggleStudyTask(taskId);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['study-plan'] }),
        queryClient.invalidateQueries({ queryKey: ['study-sessions'] }),
      ]);
    } catch (err: any) {
      setErrorMsg(`Toggle failed: ${err.message}`);
    }
  };

  const handleSessionStatus = async (sessionId: number, statusVal: 'COMPLETED' | 'MISSED' | 'PLANNED') => {
    try {
      setErrorMsg(null);
      await api.updateStudySession(sessionId, { status: statusVal });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['study-sessions'] }),
        queryClient.invalidateQueries({ queryKey: ['study-plan'] }),
        queryClient.invalidateQueries({ queryKey: ['study-reminders'] }),
      ]);
    } catch (err: any) {
      setErrorMsg(`Session update failed: ${err.message}`);
    }
  };

  const handleDismissReminder = async (reminderId: number) => {
    try {
      await api.updateReminderStatus(reminderId, 'DISMISSED');
      await queryClient.invalidateQueries({ queryKey: ['study-reminders'] });
    } catch {
      // ignore
    }
  };

  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setErrorMsg(null);
      setGenerating(true);
      const newPlan = await api.generateStudyPlan({
        horizon,
        exam_focus: examFocus,
        daily_minutes: dailyMinutes,
      });
      queryClient.setQueryData(['study-plan'], newPlan);
      setShowGenerateModal(false);
    } catch (err: any) {
      setErrorMsg(`Plan generation failed: ${err.message}`);
    } finally {
      setGenerating(false);
    }
  };

  const totalTasks = plan?.tasks.length || 0;
  const completedTasks = plan?.tasks.filter((t) => t.status === 'COMPLETED').length || 0;
  const remainingTasks = Math.max(0, totalTasks - completedTasks);
  const progressPercent = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 0;
  const totalScheduledMinutes =
    plan?.tasks.reduce((sum, t) => sum + (t.duration_minutes || 0), 0) || 0;

  // Group tasks by scheduled date
  const tasksByDate: Record<string, StudyTaskItem[]> = {};
  if (plan?.tasks) {
    plan.tasks.forEach((t) => {
      const d = t.scheduled_date || 'Today';
      if (!tasksByDate[d]) tasksByDate[d] = [];
      tasksByDate[d].push(t);
    });
  }

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        {/* Header */}
        <PageHeader
          eyebrow="Adaptive Scheduling"
          title="Adaptive Study Planner"
          description="Dynamic calendar balancing syllabus coverage, weak topics, and active learning intervals."
          action={
            <>
              {plan && (
                <StatusPill tone={progressPercent === 100 ? 'good' : 'focus'} dot pulse={progressPercent < 100}>
                  <span className="font-mono">
                    {completedTasks}/{totalTasks} Done
                  </span>
                </StatusPill>
              )}
              <button
                type="button"
                onClick={() => setShowGenerateModal(true)}
                className="px-4 py-2 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center gap-2 focus:outline-none focus:ring-2 focus:ring-focus/40 focus:ring-offset-2 focus:ring-offset-canvas"
              >
                <Sparkles size={14} />
                <span>Generate New Plan</span>
              </button>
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

        {loading ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
            <BentoCard interactive={false} className="lg:col-span-4 p-6 h-64 animate-pulse">
              <div className="h-3 w-24 rounded-full bg-surface-muted mb-3" />
              <div className="h-5 w-48 rounded-full bg-surface-muted mb-6" />
              <div className="h-24 w-full rounded-2xl bg-surface-muted/70" />
            </BentoCard>
            <div className="lg:col-span-8 space-y-4">
              <BentoCard interactive={false} className="p-6 h-40 animate-pulse flex items-center justify-center">
                <span className="text-xs text-ink-muted font-mono">Loading your schedule...</span>
              </BentoCard>
            </div>
          </div>
        ) : isError ? (
          <BentoCard
            variant="subtle"
            interactive={false}
            className="p-10 text-center max-w-lg mx-auto space-y-3 border-weak/30 bg-weak/5"
          >
            <AlertTriangle size={28} className="mx-auto text-weak" />
            <h3 className="font-heading font-bold text-base text-ink">
              Unable to Load Study Plan
            </h3>
            <p className="text-xs md:text-sm text-ink-muted">
              {(error as Error)?.message || 'Failed to fetch your adaptive study plan.'}
            </p>
            <button
              type="button"
              onClick={() => void refetch()}
              className="px-4 py-2 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              <span>Retry</span>
            </button>
          </BentoCard>
        ) : !plan ? (
          <BentoCard
            variant="hero"
            interactive={false}
            className="p-10 md:p-14 text-center max-w-xl mx-auto space-y-5"
          >
            <div className="pointer-events-none absolute -top-20 -right-20 w-56 h-56 rounded-full bg-focus/12 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-20 -left-16 w-48 h-48 rounded-full bg-indigo-500/10 blur-3xl" />

            <div className="relative z-10 space-y-4">
              <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-focus to-indigo-500 text-white flex items-center justify-center mx-auto shadow-sm">
                <Calendar size={26} />
              </div>
              <div className="space-y-1.5">
                <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                  Ready to Plan
                </p>
                <h3 className="font-heading font-bold text-xl text-ink">No Active Study Plan</h3>
                <p className="text-xs md:text-sm text-ink-muted max-w-md mx-auto leading-relaxed">
                  Let the platform analyze your registered subjects, upcoming exams, and weak areas to produce a tailored daily study plan.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowGenerateModal(true)}
                className="px-5 py-2.5 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover shadow-sm transition-colors inline-flex items-center gap-2 focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                <Sparkles size={14} />
                <span>Generate Study Schedule</span>
              </button>
            </div>
          </BentoCard>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5 items-start">
            {/* Plan Summary Hero Card */}
            <BentoCard
              variant="hero"
              delay={0.04}
              interactive={false}
              className="lg:col-span-4 p-6 space-y-6 lg:sticky lg:top-0"
            >
              <div className="pointer-events-none absolute -top-24 -right-24 w-60 h-60 rounded-full bg-focus/12 blur-3xl" />
              <div className="pointer-events-none absolute -bottom-24 -left-16 w-52 h-52 rounded-full bg-indigo-500/10 blur-3xl" />

              <div className="relative z-10 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill tone="focus" dot pulse={plan.status === 'ACTIVE'}>
                    <span className="font-mono uppercase tracking-wider">
                      {plan.horizon} Plan • {plan.status}
                    </span>
                  </StatusPill>
                </div>
                <h2 className="font-heading font-bold text-xl text-ink leading-snug">
                  {plan.title}
                </h2>
                {plan.notes && (
                  <p className="text-xs text-ink-muted leading-relaxed">{plan.notes}</p>
                )}
              </div>

              {/* Circular Progress Ring & Live Stats */}
              <div className="relative z-10 flex items-center gap-5 p-4 rounded-2xl bg-surface-muted/45 border border-border/70">
                <ProgressRing percent={progressPercent} size={92} strokeWidth={8} label="Done" />
                <div className="text-xs space-y-1.5 min-w-0 flex-1">
                  <span className="font-heading font-bold text-sm text-ink block">
                    <AnimatedNumber value={completedTasks} decimals={0} /> of{' '}
                    <AnimatedNumber value={totalTasks} decimals={0} /> Tasks Done
                  </span>
                  <span className="text-[11px] text-ink-muted block truncate">
                    Focus: <span className="text-ink font-medium">{plan.exam_focus || 'Curriculum mastery'}</span>
                  </span>
                  <span className="text-[11px] font-mono text-focus block">
                    {totalScheduledMinutes}m total scheduled
                  </span>
                </div>
              </div>

              {/* Compact Bento Sub-Stats */}
              <div className="relative z-10 grid grid-cols-2 gap-3">
                <div className="p-3.5 rounded-2xl bg-surface/65 border border-border/70">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
                    Remaining
                  </span>
                  <span className="font-heading font-bold text-xl text-ink mt-0.5 block">
                    <AnimatedNumber value={remainingTasks} decimals={0} />
                  </span>
                </div>
                <div className="p-3.5 rounded-2xl bg-surface/65 border border-border/70">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
                    Schedule Days
                  </span>
                  <span className="font-heading font-bold text-xl text-ink mt-0.5 block">
                    <AnimatedNumber value={Object.keys(tasksByDate).length} decimals={0} />
                  </span>
                </div>
              </div>
            </BentoCard>

            {/* Timeline Schedule */}
            <div className="lg:col-span-8 space-y-4 md:space-y-5 min-w-0">
              {Object.entries(tasksByDate).map(([dateStr, tasks], dayIdx) => {
                const doneInDay = tasks.filter((t) => t.status === 'COMPLETED').length;
                const allDone = tasks.length > 0 && doneInDay === tasks.length;
                return (
                  <BentoCard
                    key={dateStr}
                    delay={0.08 + dayIdx * 0.04}
                    interactive={false}
                    className="p-5 md:p-6 space-y-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-3.5">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center flex-shrink-0">
                          <Calendar size={15} />
                        </div>
                        <h3 className="font-heading font-bold text-sm md:text-base text-ink truncate">
                          {dateStr}
                        </h3>
                      </div>
                      <StatusPill tone={allDone ? 'good' : 'muted'} dot={allDone}>
                        <span className="font-mono">
                          {doneInDay} / {tasks.length} completed
                        </span>
                      </StatusPill>
                    </div>

                    <div className="space-y-2.5">
                      {tasks.map((task) => {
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
                              <div className="min-w-0 flex-1 space-y-0.5">
                                <span
                                  className={`text-xs md:text-sm font-semibold block truncate ${
                                    isDone ? 'line-through text-ink-muted' : 'text-ink'
                                  }`}
                                >
                                  {task.title}
                                </span>
                                <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                                  <span className="truncate">{task.topic_name}</span>
                                  <span className="text-border">•</span>
                                  <span className="font-mono text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded-md bg-surface/80 border border-border/70 text-ink-muted">
                                    {task.task_type}
                                  </span>
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-surface/75 border border-border/70 text-[11px] font-mono text-ink-muted flex-shrink-0">
                              <Clock size={12} className="text-focus" />
                              <span>{task.duration_minutes}m</span>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </BentoCard>
                );
              })}

              {/* Conflict-Checked Timed Study Sessions & Verified Hours */}
              {sessionBundle && sessionBundle.sessions.length > 0 && (
                <BentoCard delay={0.18} interactive={false} className="p-5 md:p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-3">
                    <div>
                      <h3 className="font-heading font-bold text-sm md:text-base text-ink">
                        Timed Study Sessions
                      </h3>
                      <p className="text-[11px] text-ink-muted">
                        Planned {sessionBundle.hours_summary.planned_hours}h · Completed{' '}
                        {sessionBundle.hours_summary.completed_hours}h · Remaining{' '}
                        {sessionBundle.hours_summary.remaining_hours}h
                        {sessionBundle.hours_summary.missed_hours > 0
                          ? ` · Missed ${sessionBundle.hours_summary.missed_hours}h`
                          : ''}
                      </p>
                    </div>
                    <a
                      href={api.getRemindersIcsUrl()}
                      className="px-3 py-1.5 rounded-xl border border-border bg-surface hover:border-focus/40 text-xs font-semibold text-ink inline-flex items-center gap-1.5"
                    >
                      <Download size={13} className="text-focus" />
                      <span>Export .ics</span>
                    </a>
                  </div>

                  <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                    {sessionBundle.sessions.map((sess) => {
                      const isDone = sess.status === 'COMPLETED';
                      const isMissed = sess.status === 'MISSED';
                      return (
                        <div
                          key={sess.id}
                          className={`p-3 rounded-2xl border flex flex-wrap items-center justify-between gap-3 text-xs ${
                            isDone
                              ? 'bg-good/5 border-good/25'
                              : isMissed
                              ? 'bg-weak/5 border-weak/25'
                              : 'bg-surface/60 border-border/80'
                          }`}
                        >
                          <div className="min-w-0 flex-1">
                            <p className={`font-semibold truncate ${isDone ? 'line-through text-ink-muted' : 'text-ink'}`}>
                              {sess.topic_name}
                            </p>
                            <p className="text-[11px] font-mono text-ink-muted">
                              {sess.session_date} · {sess.start_time}–{sess.end_time} ({sess.duration_minutes}m) · {sess.status}
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            {sess.status !== 'COMPLETED' && (
                              <button
                                type="button"
                                onClick={() => void handleSessionStatus(sess.id, 'COMPLETED')}
                                className="px-2.5 py-1 rounded-lg bg-good/15 hover:bg-good/25 text-good font-semibold text-[11px]"
                              >
                                Complete
                              </button>
                            )}
                            {sess.status === 'PLANNED' && (
                              <button
                                type="button"
                                onClick={() => void handleSessionStatus(sess.id, 'MISSED')}
                                className="px-2.5 py-1 rounded-lg bg-weak/10 hover:bg-weak/20 text-weak font-semibold text-[11px]"
                              >
                                Mark Missed
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </BentoCard>
              )}

              {/* Upcoming Persisted Reminders */}
              {reminders.length > 0 && (
                <BentoCard delay={0.22} interactive={false} className="p-5 md:p-6 space-y-3">
                  <div className="flex items-center justify-between border-b border-border/70 pb-2.5">
                    <div className="flex items-center gap-2">
                      <Bell size={15} className="text-focus" />
                      <h3 className="font-heading font-bold text-sm text-ink">
                        Active Study Reminders ({reminders.length})
                      </h3>
                    </div>
                  </div>
                  <div className="space-y-2 max-h-56 overflow-y-auto">
                    {reminders.slice(0, 8).map((rem) => (
                      <div
                        key={rem.id}
                        className="p-3 rounded-xl bg-canvas/60 border border-border/70 flex items-center justify-between gap-2 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="font-medium text-ink truncate">{rem.title}</p>
                          <p className="text-[10px] font-mono text-ink-muted">
                            {new Date(rem.remind_at).toLocaleString()}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleDismissReminder(rem.id)}
                          className="text-[11px] font-semibold text-ink-muted hover:text-ink px-2 py-1 rounded-lg border border-border/60"
                        >
                          Dismiss
                        </button>
                      </div>
                    ))}
                  </div>
                </BentoCard>
              )}
            </div>
          </div>
        )}

        {/* Generate Modal */}
        <AnimatePresence>
          {showGenerateModal && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="fixed inset-0 z-50 bg-black/45 dark:bg-black/65 backdrop-blur-sm flex items-center justify-center p-4"
            >
              <motion.div
                initial={{ opacity: 0, scale: 0.96, y: 8 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.96, y: 8 }}
                transition={{ duration: 0.24, ease: EASE_OUT_EXPO }}
                className="relative overflow-hidden glass-surface-strong border border-border rounded-3xl p-6 md:p-7 shadow-2xl max-w-md w-full space-y-5"
              >
                <div className="pointer-events-none absolute -top-16 -right-16 w-44 h-44 rounded-full bg-focus/14 blur-3xl" />

                <div className="relative z-10 flex items-start justify-between gap-3">
                  <div>
                    <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                      Schedule Generator
                    </p>
                    <h3 className="font-heading font-bold text-lg text-ink mt-0.5">
                      Generate Adaptive Schedule
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowGenerateModal(false)}
                    aria-label="Close modal"
                    className="p-1.5 rounded-xl border border-border/70 text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors focus:outline-none focus:ring-2 focus:ring-focus/35"
                  >
                    <X size={15} />
                  </button>
                </div>

                <form onSubmit={handleGeneratePlan} className="relative z-10 space-y-4 text-xs">
                  <div>
                    <label className="block font-semibold text-ink mb-1.5">Schedule Horizon</label>
                    <select
                      value={horizon}
                      onChange={(e) => setHorizon(e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all"
                    >
                      <option value="daily" className="bg-surface text-ink">Daily Schedule</option>
                      <option value="weekly" className="bg-surface text-ink">7-Day Weekly Schedule</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-semibold text-ink mb-1.5">Exam / Target Focus</label>
                    <input
                      type="text"
                      value={examFocus}
                      onChange={(e) => setExamFocus(e.target.value)}
                      placeholder="e.g. Midterms, End-Semester Finals"
                      className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 text-ink placeholder:text-ink-muted/70 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all"
                    />
                  </div>

                  <div>
                    <label className="block font-semibold text-ink mb-1.5">
                      Daily Study Time (Minutes)
                    </label>
                    <input
                      type="number"
                      min="15"
                      max="480"
                      step="15"
                      value={dailyMinutes}
                      onChange={(e) => setDailyMinutes(Number(e.target.value))}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 text-ink font-mono focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all"
                    />
                  </div>

                  <div className="pt-2 flex justify-end gap-2.5">
                    <button
                      type="button"
                      onClick={() => setShowGenerateModal(false)}
                      className="px-4 py-2 rounded-xl border border-border bg-surface/60 text-ink font-semibold hover:bg-surface-muted transition-colors focus:outline-none focus:ring-2 focus:ring-focus/30"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={generating}
                      className="px-5 py-2 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover disabled:opacity-50 shadow-sm transition-colors flex items-center gap-2 focus:outline-none focus:ring-2 focus:ring-focus/40"
                    >
                      <Sparkles size={13} />
                      <span>{generating ? 'Synthesizing Plan...' : 'Generate'}</span>
                    </button>
                  </div>
                </form>
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
};
