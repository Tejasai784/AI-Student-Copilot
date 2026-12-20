import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Clock,
  ArrowRight,
  CheckCircle2,
  AlertTriangle,
  Award,
  ChevronRight,
  Flame,
  FileText,
  TrendingUp,
  BookOpen,
  Send,
  Paperclip,
  Calendar,
} from 'lucide-react';
import { api } from '../../lib/api';
import {
  DashboardSummary,
  DocumentItem,
  Goal,
  PerformanceData,
  StudyPlanItem,
  Subject,
  WeakTopic,
} from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  ProgressRing,
  SparklineChart,
  StatusPill,
} from '../ui/Primitives';

interface DashboardViewProps {
  onNavigateToChat: () => void;
  onNavigateToPlanner: () => void;
  onNavigateToQuizzes: () => void;
  onNavigateToMaterials?: () => void;
  onNavigateToAnalytics?: () => void;
  onNavigateToReports?: () => void;
  onNavigateToSyllabus?: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  onNavigateToChat,
  onNavigateToPlanner,
  onNavigateToQuizzes,
  onNavigateToMaterials,
  onNavigateToAnalytics,
  onNavigateToReports,
  onNavigateToSyllabus,
}) => {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [studyPlan, setStudyPlan] = useState<StudyPlanItem | null>(null);
  const [weakTopics, setWeakTopics] = useState<WeakTopic[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [performance, setPerformance] = useState<PerformanceData | null>(null);
  const [quickPrompt, setQuickPrompt] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.getDashboard().catch(() => null),
      api.getGoals().catch(() => []),
      api.getCurrentStudyPlan().catch(() => null),
      api.getWeakTopics().catch(() => []),
      api.getSubjects().catch(() => []),
      api.getDocuments().catch(() => []),
      api.getPerformance().catch(() => null),
    ]).then(([dashData, goalList, planData, weakList, subjectList, docList, perfData]) => {
      if (dashData) setData(dashData);
      if (goalList) setGoals(goalList);
      if (planData) setStudyPlan(planData);
      if (weakList) setWeakTopics(weakList);
      if (subjectList) setSubjects(subjectList);
      if (docList) setDocuments(docList);
      if (perfData) setPerformance(perfData);
      setLoading(false);
    });
  }, []);

  const getGreeting = () => {
    const hr = new Date().getHours();
    if (hr < 12) return 'Good morning';
    if (hr < 17) return 'Good afternoon';
    return 'Good evening';
  };

  const launchTutorWithPrompt = (promptText?: string) => {
    const clean = (promptText ?? quickPrompt).trim();
    if (clean) {
      sessionStorage.setItem('asip_pending_chat_prompt', clean);
    }
    setQuickPrompt('');
    onNavigateToChat();
  };

  const studentName = data?.student_name || 'Student';
  const progressPct = Number(data?.study_progress ?? 0);
  const quizAccuracy = Number(data?.quiz_accuracy ?? performance?.average_percentage ?? 0);
  const totalAttempts = Number(data?.total_attempts ?? performance?.total_exams ?? 0);
  const totalTopics = Number(data?.total_topics ?? 0);
  const completedTopics = Number(data?.completed_topics ?? 0);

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
              ? 'Load starter courses or upload PDF notes to personalize your workspace'
              : 'Ask your AI Tutor a question or run a targeted practice quiz',
          effort_minutes: 30,
          status: 'PENDING' as const,
        };

  const featuredSubject = subjects.length > 0 ? subjects[0] : null;
  const recentDocs = documents.slice(0, 3);
  const planPreviewTasks = (studyPlan?.tasks || []).slice(0, 4);

  const trendPoints: number[] =
    performance?.daily_trend && performance.daily_trend.length >= 2
      ? performance.daily_trend.map((d) => Number(d.score ?? 0))
      : quizAccuracy > 0
      ? [Math.max(10, quizAccuracy - 14), Math.max(15, quizAccuracy - 6), quizAccuracy]
      : [18, 22, 20, 26];

  return (
    <div className="p-4 md:p-7 max-w-[1380px] mx-auto space-y-5">
      {/* 1. Minimal Linear-style Header Strip */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 pb-1">
        <div>
          <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-medium mb-1">
            Academic Command Center
          </p>
          <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
            {getGreeting()}, {studentName}.
          </h2>
          <p className="text-xs md:text-sm text-ink-muted mt-1">
            {loading ? (
              'Syncing live academic telemetry...'
            ) : (
              <>
                Tracking <span className="text-ink font-semibold">{data?.total_subjects ?? 0} subjects</span> ·{' '}
                <span className="text-ink font-semibold">{data?.total_materials ?? 0} study docs</span> ·{' '}
                <span className="text-focus font-semibold">{data?.pending_tasks_today ?? 0} pending tasks</span>
              </>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone="spark" dot>
            <Flame size={12} />
            <span>
              Accuracy <AnimatedNumber value={quizAccuracy} decimals={1} suffix="%" className="font-mono font-semibold" />
            </span>
          </StatusPill>
          <StatusPill tone="focus" dot pulse={!loading}>
            <span className="font-mono">{totalAttempts} Quiz Runs</span>
          </StatusPill>
        </div>
      </div>

      {/* 2. Modern Bento Grid — Primary Hero Row */}
      <div className="grid grid-cols-1 md:grid-cols-6 xl:grid-cols-12 gap-4 md:gap-5">
        {/* Centerpiece Card: AI Academic Tutor + Quick Launch Composer */}
        <BentoCard
          variant="hero"
          delay={0.04}
          interactive={false}
          className="md:col-span-6 xl:col-span-8 p-6 md:p-7 flex flex-col justify-between min-h-[258px]"
        >
          {/* Restrained ambient cyan/violet glow inside hero card */}
          <div className="pointer-events-none absolute -top-24 -right-24 w-72 h-72 rounded-full bg-focus/12 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 left-12 w-64 h-64 rounded-full bg-indigo-500/10 blur-3xl" />

          <div className="relative z-10 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-focus to-indigo-500 text-white flex items-center justify-center shadow-sm">
                  <Sparkles size={15} />
                </div>
                <div>
                  <span className="text-xs font-heading font-semibold text-ink block leading-none">
                    AI Academic Tutor
                  </span>
                  <span className="text-[10px] font-mono text-ink-muted">
                    Multimodal · Images, PDFs &amp; Voice
                  </span>
                </div>
              </div>
              <StatusPill tone="muted">
                <Clock size={11} />
                <span>Focus: {primaryTask.effort_minutes || 45} min</span>
              </StatusPill>
            </div>

            <div className="space-y-1.5">
              <h3 className="font-heading font-bold text-lg md:text-xl text-ink leading-snug max-w-2xl">
                {primaryTask.title}
              </h3>
              <p className="text-xs text-ink-muted max-w-xl">
                Ask any syllabus concept, paste a screenshot of an exam question, or upload notes directly to your tutor.
              </p>
            </div>

            {/* Interactive Quick-Ask Bar (routes prompt straight to AI Academic Tutor) */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                launchTutorWithPrompt();
              }}
              className="relative flex items-center rounded-2xl border border-focus/30 bg-surface/90 dark:bg-canvas/70 focus-within:border-focus focus-within:ring-2 focus-within:ring-focus/15 shadow-sm transition-all"
            >
              <button
                type="button"
                onClick={onNavigateToChat}
                title="Open AI Tutor to attach images or PDFs"
                aria-label="Open AI Tutor to attach images or PDFs"
                className="ml-2 p-2 rounded-lg text-ink-muted hover:text-focus hover:bg-focus/10 transition-colors"
              >
                <Paperclip size={15} />
              </button>
              <input
                type="text"
                value={quickPrompt}
                onChange={(e) => setQuickPrompt(e.target.value)}
                placeholder="Ask your AI Academic Tutor anything..."
                className="flex-1 py-3 px-2.5 bg-transparent text-sm text-ink placeholder:text-ink-muted/70 focus:outline-none"
              />
              <button
                type="submit"
                className="mr-2 px-3.5 py-2 rounded-xl bg-focus hover:bg-focus-hover text-white text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-sm"
              >
                <span>Ask</span>
                <Send size={13} />
              </button>
            </form>
          </div>

          <div className="relative z-10 flex flex-wrap items-center gap-2 pt-4 mt-4 border-t border-border/60">
            {[
              'Explain BCNF vs 3NF',
              'Quicksort vs Mergesort',
              'Summarize my syllabus',
            ].map((chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => launchTutorWithPrompt(chip)}
                className="px-3 py-1 rounded-full border border-border bg-surface/60 hover:border-focus/40 hover:text-ink text-[11px] font-medium text-ink-muted transition-colors"
              >
                {chip}
              </button>
            ))}
            <button
              type="button"
              onClick={onNavigateToChat}
              className="ml-auto text-xs font-semibold text-focus hover:text-focus-hover flex items-center gap-1 transition-colors"
            >
              <span>Full Studio</span>
              <ArrowRight size={13} />
            </button>
          </div>
        </BentoCard>

        {/* Bento Card: Syllabus Progress Ring */}
        <BentoCard
          delay={0.09}
          className="md:col-span-6 xl:col-span-4 p-6 flex flex-col justify-between min-h-[258px]"
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.12em] text-ink-muted font-semibold">
              Syllabus Progress
            </span>
            <BookOpen size={15} className="text-focus" />
          </div>

          <div className="flex items-center gap-5 my-4">
            <ProgressRing percent={progressPct} size={104} strokeWidth={8} label="Complete" />
            <div className="min-w-0 space-y-1.5 flex-1">
              <p className="font-heading font-bold text-base text-ink truncate">
                {featuredSubject ? featuredSubject.name : 'Starter Workspace'}
              </p>
              <p className="text-xs text-ink-muted leading-relaxed">
                <span className="font-mono font-semibold text-ink">{completedTopics}</span> of{' '}
                <span className="font-mono font-semibold text-ink">{totalTopics}</span> topics completed across{' '}
                <span className="text-ink font-medium">{data?.total_subjects ?? 0}</span> courses.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onNavigateToSyllabus || onNavigateToPlanner}
            className="w-full py-2 px-3 rounded-xl border border-border bg-surface-muted/50 hover:bg-surface-muted hover:border-focus/30 text-xs font-semibold text-ink flex items-center justify-between transition-colors"
          >
            <span>Open Syllabus &amp; Topics</span>
            <ChevronRight size={14} className="text-ink-muted" />
          </button>
        </BentoCard>
      </div>

      {/* 3. Bento Metrics & Quick Actions Row (4 equal columns on desktop) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 md:gap-5">
        {/* Quiz Accuracy */}
        <BentoCard delay={0.13} className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Quiz Accuracy
            </span>
            <div className="h-8 w-8 rounded-xl bg-spark/12 text-spark flex items-center justify-center">
              <Flame size={16} />
            </div>
          </div>
          <div className="my-4">
            <p className="font-heading font-bold text-3xl text-ink tracking-tight">
              <AnimatedNumber value={quizAccuracy} decimals={1} suffix="%" />
            </p>
            <p className="text-[11px] text-ink-muted mt-1">
              Across <span className="font-mono text-ink font-medium">{totalAttempts}</span> graded quiz attempts
            </p>
          </div>
          <div className="h-1.5 w-full rounded-full bg-surface-muted overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-spark to-amber-300 transition-all duration-700"
              style={{ width: `${Math.max(4, Math.min(100, quizAccuracy))}%` }}
            />
          </div>
        </BentoCard>

        {/* Exam Readiness Sparkline */}
        <BentoCard delay={0.17} className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Exam Readiness
            </span>
            <div className="h-8 w-8 rounded-xl bg-focus/12 text-focus flex items-center justify-center">
              <TrendingUp size={16} />
            </div>
          </div>
          <div className="my-2">
            <SparklineChart points={trendPoints} height={46} />
            <p className="text-[11px] text-ink-muted mt-1">
              {performance?.daily_trend?.length
                ? `Latest trend across ${performance.daily_trend.length} sessions`
                : 'Complete quizzes to plot your trend'}
            </p>
          </div>
          <button
            type="button"
            onClick={onNavigateToReports || onNavigateToAnalytics || onNavigateToQuizzes}
            className="text-[11px] font-semibold text-focus hover:underline flex items-center gap-1 self-start"
          >
            <span>Readiness Reports</span>
            <ChevronRight size={13} />
          </button>
        </BentoCard>

        {/* Quick Quiz Launcher */}
        <BentoCard delay={0.21} className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Quick Quiz
            </span>
            <div className="h-8 w-8 rounded-xl bg-indigo-500/12 text-indigo-400 flex items-center justify-center">
              <Award size={16} />
            </div>
          </div>
          <div className="my-3 space-y-1">
            <p className="font-heading font-bold text-base text-ink">
              {weakTopics.length > 0 ? 'Drill Weak Concepts' : 'Adaptive Practice Drill'}
            </p>
            <p className="text-xs text-ink-muted">
              {weakTopics.length > 0
                ? `Recommended: ${weakTopics[0].topic_name}`
                : 'Generate MCQ, True/False, or short-answer drills instantly.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onNavigateToQuizzes}
            className="w-full py-2 rounded-xl bg-focus hover:bg-focus-hover text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors shadow-sm"
          >
            <span>Launch Quiz</span>
            <ArrowRight size={13} />
          </button>
        </BentoCard>

        {/* Recent PDF Notes */}
        <BentoCard delay={0.25} className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Recent Notes
            </span>
            <span className="text-[10px] font-mono text-focus font-semibold">
              {data?.total_materials ?? documents.length} indexed
            </span>
          </div>
          <div className="my-3 space-y-1.5">
            {recentDocs.length > 0 ? (
              recentDocs.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-surface-muted/45 border border-border/60"
                >
                  <FileText size={13} className="text-focus flex-shrink-0" />
                  <span className="text-[11px] font-medium text-ink truncate flex-1">
                    {doc.filename}
                  </span>
                  <span className="text-[10px] font-mono text-ink-muted flex-shrink-0">
                    {doc.total_pages || doc.pages || 1}p
                  </span>
                </div>
              ))
            ) : (
              <p className="text-xs text-ink-muted py-2">
                No study PDFs uploaded yet. Attach files in AI Tutor or Course Materials.
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onNavigateToMaterials || onNavigateToChat}
            className="text-[11px] font-semibold text-focus hover:underline flex items-center gap-1 self-start"
          >
            <span>Manage Materials</span>
            <ChevronRight size={13} />
          </button>
        </BentoCard>
      </div>

      {/* 4. Lower Row: Adaptive Study Agenda + Weak Topics Radar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
        <BentoCard delay={0.28} className="lg:col-span-7 p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                <Calendar size={15} />
              </div>
              <div>
                <h3 className="font-heading font-bold text-base text-ink leading-tight">
                  Adaptive Study Agenda
                </h3>
                <p className="text-[11px] text-ink-muted">Live schedule generated from your courses &amp; goals</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onNavigateToPlanner}
              className="text-xs font-semibold text-focus hover:underline flex items-center gap-1"
            >
              <span>Full Planner</span>
              <ChevronRight size={14} />
            </button>
          </div>

          <div className="space-y-2.5">
            {planPreviewTasks.length > 0 ? (
              planPreviewTasks.map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between p-3.5 rounded-2xl bg-surface-muted/35 border border-border/70 hover:border-focus/35 transition-colors"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className={`p-1 rounded-full flex-shrink-0 ${
                        task.status === 'COMPLETED'
                          ? 'text-good bg-good/15'
                          : 'text-ink-muted bg-surface border border-border'
                      }`}
                    >
                      <CheckCircle2 size={14} />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono text-ink-muted">
                          {task.scheduled_date || 'Scheduled'}
                        </span>
                        <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded bg-surface border border-border text-ink">
                          {task.task_type || 'STUDY'}
                        </span>
                      </div>
                      <p className="text-xs md:text-sm font-medium text-ink truncate mt-0.5">
                        {task.title}
                      </p>
                    </div>
                  </div>
                  <span className="text-[11px] text-ink-muted font-mono flex-shrink-0 ml-2">
                    {task.duration_minutes || 45}m
                  </span>
                </div>
              ))
            ) : (
              <div className="p-6 rounded-2xl bg-surface-muted/25 border border-dashed border-border text-center space-y-2.5">
                <p className="text-xs text-ink-muted">No adaptive study plan generated yet.</p>
                <button
                  type="button"
                  onClick={onNavigateToPlanner}
                  className="px-4 py-1.5 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors"
                >
                  Generate Study Plan
                </button>
              </div>
            )}
          </div>
        </BentoCard>

        <BentoCard delay={0.32} className="lg:col-span-5 p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <h3 className="font-heading font-bold text-base text-ink">Priority Weaknesses</h3>
              </div>
              <StatusPill tone="weak">
                <AlertTriangle size={11} />
                <span>{weakTopics.length} flagged</span>
              </StatusPill>
            </div>

            <div className="space-y-2.5">
              {weakTopics.length > 0 ? (
                weakTopics.slice(0, 3).map((w, i) => (
                  <div
                    key={i}
                    className="p-3 rounded-2xl bg-weak/5 border border-weak/20 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-ink truncate">{w.topic_name}</span>
                      <span className="text-[10px] font-mono font-bold text-weak uppercase flex-shrink-0">
                        {Math.round((w.failure_rate ?? 0) * 100)}% miss
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-ink-muted">
                      <span>{w.subject_name || 'General'}</span>
                      <span className="text-focus font-mono">{w.attempts_count || 1} tries</span>
                    </div>
                  </div>
                ))
              ) : (
                <div className="p-5 rounded-2xl bg-surface-muted/25 border border-border text-xs text-ink-muted text-center">
                  No weak topics detected yet. Complete quizzes to surface conceptual gaps.
                </div>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onNavigateToQuizzes}
            className="mt-5 w-full py-2.5 rounded-xl border border-focus/30 bg-focus/10 hover:bg-focus hover:text-white text-focus text-xs font-semibold transition-colors"
          >
            Generate Remediation Quiz Drill
          </button>
        </BentoCard>
      </div>
    </div>
  );
};
