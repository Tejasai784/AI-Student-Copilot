import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Calendar,
  Clock,
  ArrowRight,
  CheckCircle2,
  AlertTriangle,
  BookOpen,
  Award,
  ChevronRight,
  Flame,
  Target,
} from 'lucide-react';
import { api } from '../../lib/api';
import {
  DashboardSummary,
  Goal,
  StudyPlanItem,
  Subject,
  WeakTopic,
} from '../../types';

interface DashboardViewProps {
  onNavigateToChat: () => void;
  onNavigateToPlanner: () => void;
  onNavigateToQuizzes: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  onNavigateToChat,
  onNavigateToPlanner,
  onNavigateToQuizzes,
}) => {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [studyPlan, setStudyPlan] = useState<StudyPlanItem | null>(null);
  const [weakTopics, setWeakTopics] = useState<WeakTopic[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.getDashboard().catch(() => null),
      api.getGoals().catch(() => []),
      api.getCurrentStudyPlan().catch(() => null),
      api.getWeakTopics().catch(() => []),
      api.getSubjects().catch(() => []),
    ]).then(([dashData, goalList, planData, weakList, subjectList]) => {
      if (dashData) setData(dashData);
      if (goalList) setGoals(goalList);
      if (planData) setStudyPlan(planData);
      if (weakList) setWeakTopics(weakList);
      if (subjectList) setSubjects(subjectList);
      setLoading(false);
    });
  }, []);

  const getGreeting = () => {
    const hr = new Date().getHours();
    if (hr < 12) return 'Good morning';
    if (hr < 17) return 'Good afternoon';
    return 'Good evening';
  };

  const studentName = data?.student_name || 'Student';
  const progressPct = Number(data?.study_progress ?? 0);
  const activeGoal = goals.length > 0 ? goals[0] : null;
  const pendingGoalTasks = activeGoal?.tasks?.filter((t) => t.status !== 'COMPLETED') || [];
  const pendingPlanTasks = studyPlan?.tasks?.filter((t) => t.status !== 'COMPLETED') || [];
  const primaryTask =
    pendingGoalTasks.length > 0
      ? pendingGoalTasks[0]
      : pendingPlanTasks.length > 0
      ? {
          id: pendingPlanTasks[0].id,
          title: pendingPlanTasks[0].title,
          effort_minutes: pendingPlanTasks[0].duration_minutes || 45,
          status: pendingPlanTasks[0].status,
        }
      : {
          id: 0,
          title:
            subjects.length === 0
              ? 'Load starter courses or upload study materials to personalize your workspace'
              : 'Ask the AI Tutor a question or run a targeted practice quiz',
          effort_minutes: 30,
          status: 'PENDING' as const,
        };
  const featuredSubject = subjects.length > 0 ? subjects[0] : null;
  const planPreviewTasks = (studyPlan?.tasks || []).slice(0, 4);

  // SVG Circle calculation for progress ring
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (progressPct / 100) * circumference;

  return (
    <div className="p-4 md:p-8 max-w-7xl mx-auto space-y-6">
      {/* 1. Greeting & Proactive Status */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
            {getGreeting()}, {studentName}.
          </h2>
          <p className="text-sm text-ink-muted mt-1">
            {loading ? (
              'Syncing live academic telemetry...'
            ) : (
              <>
                Tracking <strong className="text-ink font-semibold">{data?.total_subjects ?? 0} subjects</strong>,{' '}
                <strong className="text-ink font-semibold">{data?.total_materials ?? 0} study docs</strong>, and{' '}
                <strong className="text-focus font-semibold">{data?.pending_tasks_today ?? 0} tasks today</strong>.
              </>
            )}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-spark/15 text-spark border border-spark/30 text-xs font-semibold">
            <Flame size={15} />
            <span>Quiz Accuracy: {(data?.quiz_accuracy ?? 0).toFixed(1)}%</span>
          </div>
        </div>
      </div>

      {/* 2. Top Asymmetric Row: "Today" Hero + Exam Countdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* "TODAY" Hero Panel (2 cols) */}
        <div className="lg:col-span-2 rounded-2xl bg-surface border border-border p-6 md:p-8 shadow-sm flex flex-col justify-between relative overflow-hidden">
          <div className="absolute top-0 right-0 w-64 h-64 bg-focus/5 rounded-full -translate-y-24 translate-x-24 pointer-events-none" />

          <div>
            <div className="flex items-center justify-between mb-4">
              <span className="text-xs font-bold uppercase tracking-wider text-focus font-mono bg-focus/10 px-2.5 py-1 rounded-md">
                Today's Priority Focus
              </span>
              <span className="text-xs text-ink-muted flex items-center gap-1.5">
                <Clock size={14} />
                Estimated: {primaryTask.effort_minutes || 45} min
              </span>
            </div>

            <div className="flex flex-col sm:flex-row items-start sm:items-center gap-6 mt-2">
              {/* Circular Progress Ring */}
              <div className="relative flex-shrink-0">
                <svg className="w-24 h-24 transform -rotate-90">
                  <circle
                    cx="48"
                    cy="48"
                    r={radius}
                    stroke="currentColor"
                    strokeWidth="8"
                    className="text-border"
                    fill="transparent"
                  />
                  <circle
                    cx="48"
                    cy="48"
                    r={radius}
                    stroke="currentColor"
                    strokeWidth="8"
                    strokeDasharray={circumference}
                    strokeDashoffset={strokeDashoffset}
                    strokeLinecap="round"
                    className="text-focus transition-all duration-1000 ease-out"
                    fill="transparent"
                  />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center font-heading">
                  <span className="text-lg font-bold text-ink">{Math.round(progressPct)}%</span>
                  <span className="text-[10px] text-ink-muted uppercase">Ready</span>
                </div>
              </div>

              {/* Task Details */}
              <div className="space-y-1">
                <h3 className="font-heading font-bold text-lg md:text-xl text-ink leading-snug">
                  {primaryTask.title}
                </h3>
                <p className="text-sm text-ink-muted">
                  Focus on mastering syntax, recursion depth, and edge cases before taking the diagnostic mock test.
                </p>
              </div>
            </div>
          </div>

          {/* Primary Action Button */}
          <div className="mt-8 pt-4 border-t border-border/60 flex flex-wrap items-center justify-between gap-4">
            <button
              onClick={onNavigateToChat}
              className="px-5 py-2.5 rounded-lg bg-focus hover:bg-focus-hover text-white font-heading font-semibold text-sm flex items-center gap-2 shadow-sm transition-all"
            >
              <span>Start Study Session</span>
              <ArrowRight size={16} />
            </button>
            <span className="text-xs text-ink-muted">
              Auto-tailored from syllabus & uploaded notes
            </span>
          </div>
        </div>

        {/* Featured Course Progress Card (1 col) */}
        <div className="rounded-2xl bg-surface border border-border p-6 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-ink-muted font-mono">
                Active Course Focus
              </span>
              <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-focus/15 text-focus">
                {data?.total_attempts ?? 0} Quizzes
              </span>
            </div>

            {featuredSubject ? (
              <>
                <h3 className="font-heading font-bold text-lg text-ink">
                  {featuredSubject.name} ({featuredSubject.code})
                </h3>
                <p className="text-xs text-ink-muted mt-1">
                  {featuredSubject.description || `${featuredSubject.semester} Curriculum`}
                </p>

                <div className="mt-6 p-4 rounded-xl bg-canvas border border-border/80 space-y-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-ink-muted">Course Progress:</span>
                    <span className="font-bold text-focus font-heading text-sm">
                      {(featuredSubject.progress_percentage ?? 0).toFixed(0)}%
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-ink-muted">Completed Topics:</span>
                    <span className="font-bold text-good font-heading text-sm">
                      {featuredSubject.completed_topics ?? 0} / {featuredSubject.topics_count ?? 0}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-ink-muted">Indexed Docs:</span>
                    <span className="font-semibold text-ink">{data?.total_materials ?? 0} Files</span>
                  </div>
                </div>
              </>
            ) : (
              <>
                <h3 className="font-heading font-bold text-lg text-ink">
                  Ready to Configure Courses
                </h3>
                <p className="text-xs text-ink-muted mt-1">
                  Add subjects in Syllabus &amp; Topics or jump straight into a General Topics practice quiz.
                </p>
                <div className="mt-6 p-4 rounded-xl bg-canvas border border-border/80 space-y-2 text-xs text-ink-muted">
                  <div className="flex items-center justify-between">
                    <span>Quiz Attempts:</span>
                    <span className="font-bold text-ink">{data?.total_attempts ?? 0}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Materials Indexed:</span>
                    <span className="font-bold text-ink">{data?.total_materials ?? 0}</span>
                  </div>
                </div>
              </>
            )}
          </div>

          <div className="mt-6 pt-4 border-t border-border/60">
            <button
              onClick={onNavigateToQuizzes}
              className="w-full py-2 rounded-lg bg-surface-muted hover:bg-surface-muted/80 text-ink text-xs font-semibold transition-colors flex items-center justify-center gap-1.5"
            >
              <Award size={14} className="text-focus" />
              <span>Launch Practice Quiz</span>
            </button>
          </div>
        </div>
      </div>

      {/* 3. Lower Row: Adaptive 7-Day Plan Timeline + Weak Topics Radar */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Adaptive Plan Timeline (2 cols) */}
        <div className="lg:col-span-2 rounded-2xl bg-surface border border-border p-6 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="font-heading font-bold text-base md:text-lg text-ink">
                Adaptive Study Agenda
              </h3>
              <p className="text-xs text-ink-muted">Live schedule generated from your courses and exam goals</p>
            </div>
            <button
              onClick={onNavigateToPlanner}
              className="text-xs font-semibold text-focus hover:underline flex items-center gap-1"
            >
              <span>Full Planner</span>
              <ChevronRight size={14} />
            </button>
          </div>

          <div className="space-y-3 mt-4">
            {planPreviewTasks.length > 0 ? (
              planPreviewTasks.map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between p-3.5 rounded-xl bg-canvas border border-border/60 hover:border-focus/40 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <div className={`p-1 rounded-full ${task.status === 'COMPLETED' ? 'text-good bg-good/15' : 'text-ink-muted bg-surface'}`}>
                      <CheckCircle2 size={16} />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold font-mono text-ink-muted">{task.scheduled_date || 'Scheduled'}</span>
                        <span className="text-xs font-semibold px-2 py-0.5 rounded bg-surface border border-border text-ink">
                          {task.task_type || 'STUDY'}
                        </span>
                      </div>
                      <p className="text-sm font-medium text-ink mt-0.5">{task.title}</p>
                    </div>
                  </div>
                  <span className="text-xs text-ink-muted font-mono">{task.duration_minutes || 45} min</span>
                </div>
              ))
            ) : (
              <div className="p-6 rounded-xl bg-canvas border border-dashed border-border text-center space-y-2">
                <p className="text-xs text-ink-muted">No adaptive study plan generated yet.</p>
                <button
                  onClick={onNavigateToPlanner}
                  className="px-4 py-1.5 rounded-lg bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors"
                >
                  Generate Study Plan
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Weak Topics Radar (1 col) */}
        <div className="rounded-2xl bg-surface border border-border p-6 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-heading font-bold text-base text-ink">
                Priority Weaknesses
              </h3>
              <span className="text-xs text-weak font-semibold flex items-center gap-1">
                <AlertTriangle size={13} />
                Attention
              </span>
            </div>

            <p className="text-xs text-ink-muted mb-4">
              Detected automatically from graded quizzes and mock exam results:
            </p>

            <div className="space-y-3">
              {weakTopics.length > 0 ? (
                weakTopics.slice(0, 3).map((w, i) => (
                  <div key={i} className="p-3 rounded-xl bg-weak/5 border border-weak/20 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-ink truncate">{w.topic_name}</span>
                      <span className="text-[10px] font-bold text-weak uppercase flex-shrink-0">
                        {Math.round((w.failure_rate ?? 0) * 100)}% miss
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-ink-muted">
                      <span>{w.subject_name || 'General'}</span>
                      <span className="text-focus font-medium">{w.attempts_count || 1} attempts</span>
                    </div>
                  </div>
                ))
              ) : (
                <div className="p-4 rounded-xl bg-canvas border border-border text-xs text-ink-muted text-center">
                  No weak topics detected yet. Complete quizzes to analyze conceptual gaps.
                </div>
              )}
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-border/60">
            <button
              onClick={onNavigateToQuizzes}
              className="w-full py-2 rounded-lg bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors shadow-sm"
            >
              Generate Remediation Quiz Drill
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
