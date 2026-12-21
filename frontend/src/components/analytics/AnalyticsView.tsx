import React, { useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Award,
  BarChart3,
  BookOpen,
  Calendar,
  CheckCircle,
  RefreshCw,
  TrendingUp,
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
import { useGsapReveal } from '../../hooks/useGsapReveal';
import { AnimatedNumber, PageHeader, ProgressRing } from '../ui/Primitives';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { ChartTooltip } from '../ui/chart-tooltip';
import { Progress } from '../ui/progress';
import { Separator } from '../ui/separator';
import { Skeleton } from '../ui/skeleton';

export const AnalyticsView: React.FC = () => {
  const rootRef = useRef<HTMLDivElement>(null);
  const {
    data: perf = null,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['analytics-performance'],
    queryFn: () => api.getPerformance(),
    retry: 1,
  });

  const loading = isLoading || isFetching;
  const loadAnalytics = () => {
    void refetch();
  };

  const isEmptyData =
    !!perf &&
    perf.total_exams === 0 &&
    perf.total_questions_answered === 0 &&
    (!perf.daily_trend || perf.daily_trend.length === 0);

  useGsapReveal(rootRef, [isLoading, isError, isEmptyData]);

  const accuracyPct = perf ? perf.accuracy_rate * 100 : 0;

  const subjectChartData = (perf?.subject_breakdown || []).map((sb) => ({
    name: sb.subject_name.length > 16 ? `${sb.subject_name.slice(0, 15)}…` : sb.subject_name,
    fullName: sb.subject_name,
    score: Number(Math.min(100, Math.max(0, sb.avg_score)).toFixed(1)),
    attempts: sb.attempts,
  }));

  const dailyChartData = (perf?.daily_trend || []).slice(-14).map((d) => ({
    date: d.date,
    label: d.date.length >= 10 ? d.date.slice(5) : d.date,
    score: Number(Math.min(100, Math.max(0, d.score)).toFixed(1)),
    exams_count: d.exams_count,
  }));

  return (
    <div ref={rootRef} className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        <div data-gsap="hero">
          <PageHeader
            eyebrow="Performance Telemetry"
            title="Progress & Performance Analytics"
            description="Interactive Recharts telemetry tracking score trajectories, accuracy, and mastery across your courses."
            action={
              <Button type="button" variant="outline" onClick={loadAnalytics}>
                <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
                <span>Refresh</span>
              </Button>
            }
          />
        </div>

        {isLoading ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
              {[0, 1, 2, 3].map((i) => (
                <Card key={i} className="p-5 space-y-3">
                  <Skeleton className="h-3 w-24" />
                  <Skeleton className="h-8 w-20" />
                </Card>
              ))}
            </div>
            <Card className="p-8 space-y-4">
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-52 w-full" />
            </Card>
          </div>
        ) : isError ? (
          <Card
            variant="subtle"
            className="p-10 text-center max-w-lg mx-auto space-y-3 border-weak/30 bg-weak/5"
          >
            <AlertTriangle size={28} className="mx-auto text-weak" />
            <h3 className="font-heading font-bold text-base text-ink">
              Unable to Load Analytics
            </h3>
            <p className="text-xs md:text-sm text-ink-muted">
              {(error as Error)?.message ||
                'Failed to fetch performance telemetry from the backend.'}
            </p>
            <Button type="button" onClick={loadAnalytics}>
              <RefreshCw size={13} />
              <span>Retry</span>
            </Button>
          </Card>
        ) : !perf || isEmptyData ? (
          <Card
            variant="subtle"
            className="p-12 text-center max-w-lg mx-auto space-y-3 border-dashed"
          >
            <BarChart3 size={28} className="mx-auto text-focus" />
            <p className="text-xs md:text-sm text-ink-muted">
              No performance data recorded yet. Complete quizzes and study sessions to populate
              metrics.
            </p>
          </Card>
        ) : (
          <div className="space-y-5">
            {/* Key KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
              <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
                    Total Exam Attempts
                  </span>
                  <div className="h-8 w-8 rounded-xl bg-indigo-500/12 text-indigo-500 dark:text-indigo-400 flex items-center justify-center">
                    <BookOpen size={15} />
                  </div>
                </div>
                <span className="font-heading font-bold text-3xl text-ink mt-3 block">
                  <AnimatedNumber value={perf.total_exams} decimals={0} />
                </span>
              </Card>

              <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
                    Average Exam Score
                  </span>
                  <div className="h-8 w-8 rounded-xl bg-focus/12 text-focus flex items-center justify-center">
                    <Award size={15} />
                  </div>
                </div>
                <span className="font-heading font-bold text-3xl text-focus mt-3 block">
                  <AnimatedNumber value={perf.average_percentage} decimals={1} suffix="%" />
                </span>
                <Progress value={perf.average_percentage} className="h-1.5 mt-3" />
              </Card>

              <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
                    Questions Solved
                  </span>
                  <div className="h-8 w-8 rounded-xl bg-spark/12 text-spark flex items-center justify-center">
                    <TrendingUp size={15} />
                  </div>
                </div>
                <span className="font-heading font-bold text-3xl text-ink mt-3 block">
                  <AnimatedNumber value={perf.total_questions_answered} decimals={0} />
                </span>
              </Card>

              <Card data-gsap="reveal" className="p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold">
                    Overall Accuracy
                  </span>
                  <div className="h-8 w-8 rounded-xl bg-good/12 text-good flex items-center justify-center">
                    <CheckCircle size={15} />
                  </div>
                </div>
                <span className="font-heading font-bold text-3xl text-good mt-3 block">
                  <AnimatedNumber value={accuracyPct} decimals={1} suffix="%" />
                </span>
                <Progress
                  value={accuracyPct}
                  className="h-1.5 mt-3"
                  indicatorClassName="bg-good"
                />
              </Card>
            </div>

            {/* Hero Mastery Snapshot + Subject Mastery Comparison (Recharts) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
              <Card
                variant="hero"
                data-gsap="reveal"
                className={`${
                  subjectChartData.length > 0 ? 'lg:col-span-5' : 'lg:col-span-12'
                } p-6 flex flex-col justify-between gap-5`}
              >
                <div className="pointer-events-none absolute -top-24 -right-24 w-60 h-60 rounded-full bg-focus/12 blur-3xl" />
                <div className="pointer-events-none absolute -bottom-24 -left-16 w-52 h-52 rounded-full bg-indigo-500/10 blur-3xl" />

                <div className="relative z-10 flex items-center justify-between gap-3">
                  <div>
                    <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                      Accuracy Profile
                    </p>
                    <h3 className="font-heading font-bold text-lg text-ink mt-0.5">
                      Mastery Snapshot
                    </h3>
                  </div>
                  <Badge
                    variant={
                      accuracyPct >= 75 ? 'success' : accuracyPct >= 50 ? 'warning' : 'destructive'
                    }
                    className="font-mono"
                  >
                    {perf.total_exams} exams
                  </Badge>
                </div>

                <div className="relative z-10 flex flex-wrap items-center gap-5">
                  <ProgressRing
                    percent={accuracyPct}
                    size={112}
                    strokeWidth={9}
                    label="Accuracy"
                    accentColor={
                      accuracyPct >= 75
                        ? 'var(--color-good)'
                        : accuracyPct >= 50
                        ? 'var(--color-spark)'
                        : 'var(--color-weak)'
                    }
                  />
                  <div className="space-y-1.5 min-w-0 flex-1">
                    <p className="font-heading font-bold text-base text-ink">
                      <AnimatedNumber value={perf.average_percentage} decimals={1} suffix="%" /> Avg
                      Score
                    </p>
                    <p className="text-xs text-ink-muted leading-relaxed">
                      Derived from{' '}
                      <span className="font-mono font-semibold text-ink">
                        {perf.total_questions_answered}
                      </span>{' '}
                      answered questions across{' '}
                      <span className="font-mono font-semibold text-ink">{perf.total_exams}</span>{' '}
                      exam attempts.
                    </p>
                  </div>
                </div>

                {dailyChartData.length >= 2 && (
                  <div className="relative z-10 pt-3 border-t border-border/60">
                    <div className="flex items-center justify-between text-[11px] font-mono text-ink-muted mb-2">
                      <span>Score Trajectory</span>
                      <span className="text-focus">{dailyChartData.length} sessions</span>
                    </div>
                    <div className="h-[115px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={dailyChartData}
                          margin={{ top: 6, right: 6, left: -24, bottom: 0 }}
                        >
                          <defs>
                            <linearGradient id="analyticsAreaFill" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="var(--color-focus)" stopOpacity={0.35} />
                              <stop offset="95%" stopColor="var(--color-focus)" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <XAxis
                            dataKey="label"
                            tick={{ fill: 'var(--color-ink-muted)', fontSize: 10 }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <YAxis
                            domain={[0, 100]}
                            tick={{ fill: 'var(--color-ink-muted)', fontSize: 10 }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <Tooltip
                            content={
                              <ChartTooltip
                                labelFormatter={(_, payload) =>
                                  String(payload?.[0]?.payload?.date || '')
                                }
                                valueFormatter={(val, item) => {
                                  const count = Number(item.payload?.exams_count ?? 0);
                                  return `${val}% (${count} ${count === 1 ? 'test' : 'tests'})`;
                                }}
                              />
                            }
                          />
                          <Area
                            type="monotone"
                            dataKey="score"
                            name="Score"
                            stroke="var(--color-focus)"
                            strokeWidth={2}
                            fill="url(#analyticsAreaFill)"
                            dot={{ r: 3, fill: 'var(--color-focus)' }}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </Card>

              {subjectChartData.length > 0 && (
                <Card data-gsap="reveal" className="lg:col-span-7 p-0">
                  <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
                    <div className="flex items-center gap-2.5">
                      <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                        <BarChart3 size={16} />
                      </div>
                      <CardTitle>Subject Mastery Comparison</CardTitle>
                    </div>
                    <span className="text-[11px] font-mono text-ink-muted">
                      Average score (%)
                    </span>
                  </CardHeader>
                  <Separator />
                  <CardContent className="pt-5">
                    <div className="h-[260px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={subjectChartData}
                          layout="vertical"
                          margin={{ top: 0, right: 20, left: 10, bottom: 0 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            horizontal={false}
                            stroke="var(--color-border)"
                            opacity={0.5}
                          />
                          <XAxis
                            type="number"
                            domain={[0, 100]}
                            unit="%"
                            tick={{ fill: 'var(--color-ink-muted)', fontSize: 11 }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <YAxis
                            type="category"
                            dataKey="name"
                            width={120}
                            tick={{ fill: 'var(--color-ink)', fontSize: 11 }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <Tooltip
                            cursor={{ fill: 'var(--color-focus)', opacity: 0.08 }}
                            content={
                              <ChartTooltip
                                labelFormatter={(_, payload) =>
                                  String(payload?.[0]?.payload?.fullName || '')
                                }
                                valueFormatter={(val, item) => {
                                  const count = Number(item.payload?.attempts ?? 0);
                                  return `${val}% (${count} ${count === 1 ? 'attempt' : 'attempts'})`;
                                }}
                              />
                            }
                          />
                          <Bar dataKey="score" name="Avg Score" radius={[0, 8, 8, 0]} maxBarSize={28}>
                            {subjectChartData.map((entry, idx) => (
                              <Cell
                                key={idx}
                                fill={
                                  entry.score >= 75
                                    ? 'var(--color-good)'
                                    : entry.score >= 50
                                    ? 'var(--color-focus)'
                                    : 'var(--color-weak)'
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              )}
            </div>

            {/* Daily Performance Trend (Recharts BarChart) */}
            {dailyChartData.length > 0 && (
              <Card data-gsap="reveal" className="p-0">
                <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                      <Calendar size={16} />
                    </div>
                    <CardTitle>Daily Performance Trend</CardTitle>
                  </div>
                  <Badge variant="secondary" className="font-mono">
                    Last {dailyChartData.length} days
                  </Badge>
                </CardHeader>
                <Separator />
                <CardContent className="pt-5">
                  <div className="h-[240px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={dailyChartData}
                        margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          vertical={false}
                          stroke="var(--color-border)"
                          opacity={0.5}
                        />
                        <XAxis
                          dataKey="label"
                          tick={{ fill: 'var(--color-ink-muted)', fontSize: 11 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          domain={[0, 100]}
                          unit="%"
                          tick={{ fill: 'var(--color-ink-muted)', fontSize: 11 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          cursor={{ fill: 'var(--color-focus)', opacity: 0.08 }}
                          content={
                            <ChartTooltip
                              labelFormatter={(_, payload) =>
                                String(payload?.[0]?.payload?.date || '')
                              }
                              valueFormatter={(val, item) =>
                                `${val}% (${item.payload?.exams_count ?? 0} tests)`
                              }
                            />
                          }
                        />
                        <Bar dataKey="score" name="Daily Score" radius={[8, 8, 0, 0]} maxBarSize={44}>
                          {dailyChartData.map((entry, idx) => (
                            <Cell
                              key={idx}
                              fill={
                                entry.score >= 75
                                  ? 'var(--color-good)'
                                  : entry.score >= 50
                                  ? 'var(--color-spark)'
                                  : 'var(--color-weak)'
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
