import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Award,
  BookOpen,
  Calendar,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Clock,
  FileText,
  Flame,
  GraduationCap,
  Mail,
  Paperclip,
  Send,
  Sparkles,
  TrendingUp,
  UserCheck,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../../lib/api';
import {
  AuthSessionData,
  CalendarSummaryData,
  DashboardSummary,
  DocumentItem,
  Goal,
  PerformanceData,
  StudyPlanItem,
  Subject,
  WeakTopic,
} from '../../types';
import { useGsapReveal } from '../../hooks/useGsapReveal';
import { SplitFlapClock } from './SplitFlapClock';
import { AnimatedNumber, ProgressRing } from '../ui/Primitives';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { ChartTooltip } from '../ui/chart-tooltip';
import { Input } from '../ui/input';
import { Progress } from '../ui/progress';
import { Separator } from '../ui/separator';
import { Skeleton } from '../ui/skeleton';

interface DashboardViewProps {
  session?: AuthSessionData | null;
  onNavigateToChat: () => void;
  onNavigateToPlanner: () => void;
  onNavigateToQuizzes: () => void;
  onNavigateToMaterials?: () => void;
  onNavigateToAnalytics?: () => void;
  onNavigateToReports?: () => void;
  onNavigateToSyllabus?: () => void;
  onNavigateToCalendar?: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  session,
  onNavigateToChat,
  onNavigateToPlanner,
  onNavigateToQuizzes,
  onNavigateToMaterials,
  onNavigateToAnalytics,
  onNavigateToReports,
  onNavigateToSyllabus,
  onNavigateToCalendar,
}) => {
  const rootRef = useRef<HTMLDivElement>(null);
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [authSession, setAuthSession] = useState<AuthSessionData | null>(session ?? null);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [studyPlan, setStudyPlan] = useState<StudyPlanItem | null>(null);
  const [weakTopics, setWeakTopics] = useState<WeakTopic[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [performance, setPerformance] = useState<PerformanceData | null>(null);
  const [calendarSummary, setCalendarSummary] = useState<CalendarSummaryData | null>(null);
  const [quickPrompt, setQuickPrompt] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getDashboard().catch(() => null),
      api.getAuthSession().catch(() => null),
      api.getGoals().catch(() => []),
      api.getCurrentStudyPlan().catch(() => null),
      api.getWeakTopics().catch(() => []),
      api.getSubjects().catch(() => []),
      api.getDocuments().catch(() => []),
      api.getPerformance().catch(() => null),
      api.getCalendarSummary().catch(() => null),
    ]).then(([dashData, sessData, goalList, planData, weakList, subjectList, docList, perfData, calData]) => {
      if (!active) return;
      if (dashData) setData(dashData);
      if (sessData) setAuthSession(sessData);
      if (goalList) setGoals(goalList);
      if (planData) setStudyPlan(planData);
      if (weakList) setWeakTopics(weakList);
      if (subjectList) setSubjects(subjectList);
      if (docList) setDocuments(docList);
      if (perfData) setPerformance(perfData);
      if (calData) setCalendarSummary(calData);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  useGsapReveal(rootRef, [loading]);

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

  const studentName =
    authSession?.profile?.name ||
    authSession?.user?.full_name ||
    data?.student_name ||
    authSession?.user?.username ||
    'Student';
  const studentUsername = authSession?.user?.username || null;
  const studentEmail = authSession?.user?.email || null;
  const studentRole = authSession?.user?.role || null;
  const studentCourse = authSession?.profile?.course || data?.course || null;
  const studentBranch = authSession?.profile?.branch || data?.branch || null;
  const studentYear = authSession?.profile?.year || data?.year || null;
  const studentSemester = authSession?.profile?.semester || data?.semester || null;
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

  // Real trend data from backend — never fabricated
  const trendData = (performance?.daily_trend || []).slice(-10).map((d) => ({
    date: d.date,
    label: d.date.length >= 10 ? d.date.slice(5) : d.date,
    score: Number(d.score ?? 0),
    exams: Number(d.exams_count ?? 0),
  }));

  // Real per-course syllabus completion data for Recharts (prefer unique names if codes repeat)
  const codeCounts = subjects.reduce<Record<string, number>>((acc, s) => {
    const k = (s.code || '').trim().toUpperCase();
    if (k) acc[k] = (acc[k] || 0) + 1;
    return acc;
  }, {});
  const seenCourseKeys = new Set<string>();
  const courseChartData = subjects
    .filter((s) => {
      const key = `${(s.code || '').trim().toUpperCase()}::${s.name.trim().toLowerCase()}`;
      if (seenCourseKeys.has(key)) return false;
      seenCourseKeys.add(key);
      return true;
    })
    .slice(0, 6)
    .map((s) => {
      const code = (s.code || '').trim();
      const useCode = code && (codeCounts[code.toUpperCase()] || 0) <= 1;
      const shortLabel = useCode
        ? code
        : s.name.length > 12
        ? `${s.name.slice(0, 11)}…`
        : s.name;
      return {
        name: shortLabel,
        fullName: s.name,
        progress: Math.round(Number(s.progress_percentage ?? 0)),
        completed: Number(s.completed_topics ?? 0),
        total: Number(s.topics_count ?? 0),
      };
    });
  const hasTopicProgress = courseChartData.some((c) => c.total > 0);

  return (
    <div ref={rootRef} className="p-4 md:p-7 max-w-[1380px] mx-auto space-y-5">
      {/* 1. Header Strip */}
      <div
        data-gsap="hero"
        className="flex flex-col md:flex-row md:items-start justify-between gap-4 pb-1"
      >
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-medium mb-1">
            Academic Command Center
          </p>
          <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
            {getGreeting()}, {studentName}.
          </h2>
          {(studentUsername || studentCourse || studentBranch || studentYear || studentSemester) && (
            <div className="flex flex-wrap items-center gap-1.5 mt-2">
              {studentUsername && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-mono bg-focus/10 text-focus border border-focus/20">
                  <UserCheck size={11} />@{studentUsername}
                </span>
              )}
              {studentRole && (
                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono uppercase bg-surface-muted text-ink-muted border border-border">
                  {studentRole}
                </span>
              )}
              {studentEmail && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] bg-surface/80 text-ink-muted border border-border">
                  <Mail size={11} className="text-focus" />
                  {studentEmail}
                </span>
              )}
              {(studentCourse || studentBranch) && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] bg-surface/80 text-ink border border-border font-medium">
                  <GraduationCap size={12} className="text-focus" />
                  {[studentCourse, studentBranch].filter(Boolean).join(' · ')}
                </span>
              )}
              {(studentYear || studentSemester) && (
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] bg-surface-muted/80 text-ink-muted border border-border">
                  {[studentYear, studentSemester].filter(Boolean).join(' · ')}
                </span>
              )}
            </div>
          )}
          <p className="text-xs md:text-sm text-ink-muted mt-1.5">
            {loading ? (
              'Syncing live academic telemetry...'
            ) : (
              <>
                Tracking{' '}
                <span className="text-ink font-semibold">{data?.total_subjects ?? 0} subjects</span>{' '}
                ·{' '}
                <span className="text-ink font-semibold">
                  {data?.total_materials ?? 0} study docs
                </span>{' '}
                ·{' '}
                <span className="text-focus font-semibold">
                  {data?.pending_tasks_today ?? 0} pending tasks
                </span>
              </>
            )}
          </p>
        </div>

        <div className="flex flex-col items-start md:items-end md:justify-between gap-2.5 flex-shrink-0 md:self-stretch">
          <SplitFlapClock />
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="warning" className="py-1">
              <span className="h-1.5 w-1.5 rounded-full bg-spark" />
              <Flame size={12} />
              <span>
                Accuracy{' '}
                <AnimatedNumber
                  value={quizAccuracy}
                  decimals={1}
                  suffix="%"
                  className="font-mono font-semibold"
                />
              </span>
            </Badge>
            <Badge variant="default" className="py-1 font-mono">
              <span
                className={`h-1.5 w-1.5 rounded-full bg-focus ${!loading ? 'animate-pulse' : ''}`}
              />
              {totalAttempts} Quiz Runs
            </Badge>
          </div>
        </div>
      </div>

      {/* 2. Primary Hero Bento Row */}
      <div className="grid grid-cols-1 md:grid-cols-6 xl:grid-cols-12 gap-4 md:gap-5">
        {/* AI Academic Tutor Hero Card */}
        <Card
          variant="hero"
          data-gsap="reveal"
          className="md:col-span-6 xl:col-span-8 p-6 md:p-7 flex flex-col justify-between min-h-[258px]"
        >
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
              <Badge variant="secondary" className="py-1">
                <Clock size={11} />
                <span>Focus: {primaryTask.effort_minutes || 45} min</span>
              </Badge>
            </div>

            <div className="space-y-1.5">
              <h3 className="font-heading font-bold text-lg md:text-xl text-ink leading-snug max-w-2xl">
                {primaryTask.title}
              </h3>
              <p className="text-xs text-ink-muted max-w-xl">
                Ask any syllabus concept, paste a screenshot of an exam question, or upload notes
                directly to your tutor.
              </p>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                launchTutorWithPrompt();
              }}
              className="relative flex items-center rounded-2xl border border-focus/30 bg-surface/90 dark:bg-canvas/70 focus-within:border-focus focus-within:ring-2 focus-within:ring-focus/15 shadow-sm transition-all"
            >
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={onNavigateToChat}
                title="Open AI Tutor to attach images or PDFs"
                aria-label="Open AI Tutor to attach images or PDFs"
                className="ml-1.5 text-ink-muted hover:text-focus hover:bg-focus/10"
              >
                <Paperclip size={15} />
              </Button>
              <Input
                type="text"
                value={quickPrompt}
                onChange={(e) => setQuickPrompt(e.target.value)}
                placeholder="Ask your AI Academic Tutor anything..."
                className="flex-1 h-11 border-0 bg-transparent px-2 focus-visible:ring-0 focus-visible:border-0"
              />
              <Button type="submit" size="sm" className="mr-2 h-8 px-3.5 rounded-xl">
                <span>Ask</span>
                <Send size={13} />
              </Button>
            </form>
          </div>

          <div className="relative z-10 flex flex-wrap items-center gap-2 pt-4 mt-4 border-t border-border/60">
            {['Explain BCNF vs 3NF', 'Quicksort vs Mergesort', 'Summarize my syllabus'].map(
              (chip) => (
                <Button
                  key={chip}
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => launchTutorWithPrompt(chip)}
                  className="rounded-full h-7 px-3 text-[11px] font-medium text-ink-muted hover:text-ink"
                >
                  {chip}
                </Button>
              )
            )}
            <Button
              type="button"
              variant="link"
              onClick={onNavigateToChat}
              className="ml-auto text-xs"
            >
              <span>Full Studio</span>
              <ArrowRight size={13} />
            </Button>
          </div>
        </Card>

        {/* Syllabus Progress Card */}
        <Card
          data-gsap="reveal"
          className="md:col-span-6 xl:col-span-4 p-6 flex flex-col justify-between min-h-[258px]"
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.12em] text-ink-muted font-semibold">
              Syllabus Progress
            </span>
            <BookOpen size={15} className="text-focus" />
          </div>

          {loading ? (
            <div className="flex items-center gap-5 my-4">
              <Skeleton className="h-[104px] w-[104px] rounded-full flex-shrink-0" />
              <div className="space-y-2 flex-1">
                <Skeleton className="h-4 w-3/4" />
                <Skeleton className="h-3 w-full" />
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-5 my-4">
              <ProgressRing percent={progressPct} size={104} strokeWidth={8} label="Complete" />
              <div className="min-w-0 space-y-1.5 flex-1">
                <p className="font-heading font-bold text-base text-ink truncate">
                  {featuredSubject ? featuredSubject.name : 'Starter Workspace'}
                </p>
                <p className="text-xs text-ink-muted leading-relaxed">
                  <span className="font-mono font-semibold text-ink">{completedTopics}</span> of{' '}
                  <span className="font-mono font-semibold text-ink">{totalTopics}</span> topics
                  completed across{' '}
                  <span className="text-ink font-medium">{data?.total_subjects ?? 0}</span> courses.
                </p>
              </div>
            </div>
          )}

          <Button
            type="button"
            variant="secondary"
            onClick={onNavigateToSyllabus || onNavigateToPlanner}
            className="w-full justify-between"
          >
            <span>Open Syllabus &amp; Topics</span>
            <ChevronRight size={14} className="text-ink-muted" />
          </Button>
        </Card>
      </div>

      {/* 3. Metrics & Interactive Recharts Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 md:gap-5">
        {/* Quiz Accuracy */}
        <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Quiz Accuracy
            </span>
            <div className="h-8 w-8 rounded-xl bg-spark/12 text-spark flex items-center justify-center">
              <Flame size={16} />
            </div>
          </div>
          <div className="my-4">
            {loading ? (
              <Skeleton className="h-9 w-24" />
            ) : (
              <p className="font-heading font-bold text-3xl text-ink tracking-tight">
                <AnimatedNumber value={quizAccuracy} decimals={1} suffix="%" />
              </p>
            )}
            <p className="text-[11px] text-ink-muted mt-1">
              Across <span className="font-mono text-ink font-medium">{totalAttempts}</span> graded
              quiz attempts
            </p>
          </div>
          <Progress
            value={quizAccuracy}
            className="h-1.5"
            indicatorClassName="bg-gradient-to-r from-spark to-amber-300"
          />
        </Card>

        {/* Exam Readiness (Recharts AreaChart) */}
        <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Exam Readiness
            </span>
            <div className="h-8 w-8 rounded-xl bg-focus/12 text-focus flex items-center justify-center">
              <TrendingUp size={16} />
            </div>
          </div>
          <div className="my-2">
            {loading ? (
              <Skeleton className="h-16 w-full" />
            ) : trendData.length >= 2 ? (
              <div className="h-16 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={trendData} margin={{ top: 4, right: 4, left: 4, bottom: 0 }}>
                    <defs>
                      <linearGradient id="dashReadinessFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="var(--color-focus)" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="var(--color-focus)" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <Tooltip
                      content={
                        <ChartTooltip
                          valueFormatter={(val) => `${Number(val).toFixed(1)}%`}
                          labelFormatter={(lbl) => `Session ${lbl}`}
                        />
                      }
                    />
                    <Area
                      type="monotone"
                      dataKey="score"
                      name="Score"
                      stroke="var(--color-focus)"
                      strokeWidth={2}
                      fill="url(#dashReadinessFill)"
                      dot={{ r: 2.5, fill: 'var(--color-focus)' }}
                      activeDot={{ r: 4, fill: 'var(--color-focus)' }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-16 rounded-xl border border-dashed border-border/80 bg-surface-muted/30 flex items-center justify-center px-3 text-center">
                <p className="text-[11px] text-ink-muted">
                  Complete 2+ quizzes to plot your readiness trend.
                </p>
              </div>
            )}
            <p className="text-[11px] text-ink-muted mt-1.5">
              {trendData.length > 0
                ? `Live trend across ${trendData.length} day(s)`
                : 'Synced directly from graded attempts'}
            </p>
          </div>
          <Button
            type="button"
            variant="link"
            onClick={onNavigateToReports || onNavigateToAnalytics || onNavigateToQuizzes}
            className="text-[11px] self-start"
          >
            <span>Readiness Reports</span>
            <ChevronRight size={13} />
          </Button>
        </Card>

        {/* Quick Quiz Launcher */}
        <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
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
            <p className="text-xs text-ink-muted line-clamp-2">
              {weakTopics.length > 0
                ? `Recommended: ${weakTopics[0].topic_name}`
                : 'Generate MCQ, True/False, or short-answer drills instantly.'}
            </p>
          </div>
          <Button type="button" onClick={onNavigateToQuizzes} className="w-full">
            <span>Launch Quiz</span>
            <ArrowRight size={13} />
          </Button>
        </Card>

        {/* Recent PDF Notes */}
        <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
              Recent Notes
            </span>
            <span className="text-[10px] font-mono text-focus font-semibold">
              {data?.total_materials ?? documents.length} indexed
            </span>
          </div>
          <div className="my-3 space-y-1.5">
            {loading ? (
              <>
                <Skeleton className="h-7 w-full" />
                <Skeleton className="h-7 w-5/6" />
              </>
            ) : recentDocs.length > 0 ? (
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
          <Button
            type="button"
            variant="link"
            onClick={onNavigateToMaterials || onNavigateToChat}
            className="text-[11px] self-start"
          >
            <span>Manage Materials</span>
            <ChevronRight size={13} />
          </Button>
        </Card>
      </div>

      {/* 4. Course Mastery BarChart (Recharts) when courses exist */}
      {courseChartData.length > 0 && (
        <Card data-gsap="reveal" className="p-0">
          <CardHeader className="flex-row items-center justify-between space-y-0 pb-2">
            <div>
              <CardTitle>Course Syllabus Completion</CardTitle>
              <p className="text-[11px] text-ink-muted mt-0.5">
                Live topic progress across your enrolled courses
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onNavigateToAnalytics || onNavigateToSyllabus}
            >
              <span>Full Analytics</span>
              <ChevronRight size={13} />
            </Button>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            {hasTopicProgress ? (
              <div className="h-[190px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={courseChartData} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="var(--color-border)"
                      opacity={0.5}
                    />
                    <XAxis
                      dataKey="name"
                      tick={{ fill: 'var(--color-ink-muted)', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fill: 'var(--color-ink-muted)', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      unit="%"
                    />
                    <Tooltip
                      cursor={{ fill: 'var(--color-focus)', opacity: 0.08 }}
                      content={
                        <ChartTooltip
                          labelFormatter={(_, payload) =>
                            String(payload?.[0]?.payload?.fullName || '')
                          }
                          valueFormatter={(val, item) => {
                            const completed = Number(item.payload?.completed ?? 0);
                            const total = Number(item.payload?.total ?? 0);
                            return `${val}% (${completed}/${total} ${total === 1 ? 'topic' : 'topics'})`;
                          }}
                        />
                      }
                    />
                    <Bar dataKey="progress" name="Completion" radius={[8, 8, 0, 0]} maxBarSize={52}>
                      {courseChartData.map((entry, idx) => (
                        <Cell
                          key={idx}
                          fill={
                            entry.progress >= 75
                              ? 'var(--color-good)'
                              : entry.progress >= 35
                              ? 'var(--color-focus)'
                              : '#6366f1'
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="rounded-2xl border border-dashed border-border/80 bg-surface-muted/30 p-6 text-center space-y-2.5">
                <p className="text-xs text-ink-muted">
                  No syllabus topics tracked yet across your courses. Add topics to plot live
                  completion bars here.
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={onNavigateToSyllabus || onNavigateToPlanner}
                >
                  Open Syllabus &amp; Topics
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* 4.5. Semester Calendar & Today's Section Timetable Widget */}
      <Card data-gsap="reveal" className="p-5 md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
              <CalendarDays size={15} />
            </div>
            <div>
              <h3 className="font-heading font-bold text-base text-ink leading-tight">
                Semester Calendar &amp; Today&apos;s Classes
              </h3>
              <p className="text-[11px] text-ink-muted">
                {calendarSummary?.today_day || 'Today'} ·{' '}
                {calendarSummary?.sections?.[0] || 'Add your section timetable'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {calendarSummary?.next_exam && (
              <Badge variant="destructive" className="font-mono">
                {calendarSummary.next_exam.title} ·{' '}
                {calendarSummary.next_exam.days_remaining === 0
                  ? 'Today'
                  : `${calendarSummary.next_exam.days_remaining}d left`}
              </Badge>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onNavigateToCalendar}
            >
              <span>Open Calendar</span>
              <ChevronRight size={13} />
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {calendarSummary?.today_classes && calendarSummary.today_classes.length > 0 ? (
            calendarSummary.today_classes.slice(0, 3).map((cls) => (
              <div
                key={cls.id}
                className="rounded-2xl border border-border/70 bg-surface-muted/35 p-3.5 space-y-1"
              >
                <div className="flex items-center justify-between text-[10px] font-mono">
                  <span className="text-focus font-semibold">
                    {cls.start_time}–{cls.end_time}
                  </span>
                  <Badge variant="outline" className="px-1.5 py-0 text-[9px]">
                    {cls.slot_type}
                  </Badge>
                </div>
                <p className="text-xs font-semibold text-ink truncate">{cls.subject_name}</p>
                <p className="text-[11px] text-ink-muted truncate font-mono">
                  {cls.room || cls.section}
                  {cls.faculty ? ` · ${cls.faculty}` : ''}
                </p>
              </div>
            ))
          ) : (
            <div className="md:col-span-3 rounded-2xl border border-dashed border-border/80 bg-surface-muted/25 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <p className="text-xs text-ink-muted">
                No classes scheduled for {calendarSummary?.today_day || 'today'}. Add your semester
                dates and daily section timetable to see live countdowns and classes here.
              </p>
              <Button type="button" size="sm" variant="secondary" onClick={onNavigateToCalendar}>
                Set Up Calendar
              </Button>
            </div>
          )}
        </div>
      </Card>

      {/* 5. Lower Row: Adaptive Study Agenda + Priority Weaknesses */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
        <Card data-gsap="reveal" className="lg:col-span-7 p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                <Calendar size={15} />
              </div>
              <div>
                <h3 className="font-heading font-bold text-base text-ink leading-tight">
                  Adaptive Study Agenda
                </h3>
                <p className="text-[11px] text-ink-muted">
                  Live schedule generated from your courses &amp; goals
                </p>
              </div>
            </div>
            <Button type="button" variant="link" onClick={onNavigateToPlanner} className="text-xs">
              <span>Full Planner</span>
              <ChevronRight size={14} />
            </Button>
          </div>

          <div className="space-y-2.5">
            {loading ? (
              <>
                <Skeleton className="h-14 w-full rounded-2xl" />
                <Skeleton className="h-14 w-full rounded-2xl" />
              </>
            ) : planPreviewTasks.length > 0 ? (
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
                        <Badge variant="outline" className="px-1.5 py-0 text-[10px] font-mono">
                          {task.task_type || 'STUDY'}
                        </Badge>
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
                <Button type="button" size="sm" onClick={onNavigateToPlanner}>
                  Generate Study Plan
                </Button>
              </div>
            )}
          </div>
        </Card>

        <Card data-gsap="reveal" className="lg:col-span-5 p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-heading font-bold text-base text-ink">Priority Weaknesses</h3>
              <Badge variant="destructive">
                <AlertTriangle size={11} />
                <span>{weakTopics.length} flagged</span>
              </Badge>
            </div>

            <div className="space-y-2.5">
              {loading ? (
                <>
                  <Skeleton className="h-14 w-full rounded-2xl" />
                  <Skeleton className="h-14 w-full rounded-2xl" />
                </>
              ) : weakTopics.length > 0 ? (
                weakTopics.slice(0, 3).map((w, i) => (
                  <div
                    key={i}
                    className="p-3 rounded-2xl bg-weak/5 border border-weak/20 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-ink truncate">
                        {w.topic_name}
                      </span>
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

          <Button
            type="button"
            variant="soft"
            onClick={onNavigateToQuizzes}
            className="mt-5 w-full h-10"
          >
            Generate Remediation Quiz Drill
          </Button>
        </Card>
      </div>
    </div>
  );
};
