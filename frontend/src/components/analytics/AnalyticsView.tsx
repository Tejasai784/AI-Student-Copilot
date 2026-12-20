import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  TrendingUp,
  Award,
  BookOpen,
  CheckCircle,
  Calendar,
  BarChart3,
  RefreshCw,
} from 'lucide-react';
import { motion } from 'framer-motion';
import { api } from '../../lib/api';
import {
  AnimatedNumber,
  BentoCard,
  EASE_OUT_EXPO,
  PageHeader,
  ProgressRing,
  SparklineChart,
  StatusPill,
} from '../ui/Primitives';

export const AnalyticsView: React.FC = () => {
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

  const accuracyPct = perf ? perf.accuracy_rate * 100 : 0;
  const hasTrendSparkline = Boolean(perf?.daily_trend && perf.daily_trend.length >= 2);
  const trendPoints = perf?.daily_trend ? perf.daily_trend.map((d) => Number(d.score ?? 0)) : [];

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        {/* Header */}
        <PageHeader
          eyebrow="Performance Telemetry"
          title="Progress & Performance Analytics"
          description="Quantitative telemetry monitoring study velocity, accuracy trajectories, and mastery across academic domains."
          action={
            <button
              type="button"
              onClick={loadAnalytics}
              className="px-3.5 py-2 rounded-xl glass-surface border border-border hover:bg-surface-muted hover:border-focus/35 text-ink transition-colors flex items-center gap-2 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-focus/35"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              <span>Refresh</span>
            </button>
          }
        />

        {isLoading ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
              {[0, 1, 2, 3].map((i) => (
                <BentoCard key={i} interactive={false} className="p-5 h-28 animate-pulse" />
              ))}
            </div>
            <BentoCard interactive={false} className="p-12 text-center text-xs text-ink-muted font-mono">
              Aggregating academic telemetry...
            </BentoCard>
          </div>
        ) : isError ? (
          <BentoCard
            variant="subtle"
            interactive={false}
            className="p-10 text-center max-w-lg mx-auto space-y-3 border-weak/30 bg-weak/5"
          >
            <AlertTriangle size={28} className="mx-auto text-weak" />
            <h3 className="font-heading font-bold text-base text-ink">
              Unable to Load Analytics
            </h3>
            <p className="text-xs md:text-sm text-ink-muted">
              {(error as Error)?.message || 'Failed to fetch performance telemetry from the backend.'}
            </p>
            <button
              type="button"
              onClick={loadAnalytics}
              className="px-4 py-2 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              <span>Retry</span>
            </button>
          </BentoCard>
        ) : !perf || isEmptyData ? (
          <BentoCard
            variant="subtle"
            interactive={false}
            className="p-12 text-center max-w-lg mx-auto space-y-3 border-dashed"
          >
            <BarChart3 size={28} className="mx-auto text-focus" />
            <p className="text-xs md:text-sm text-ink-muted">
              No performance data recorded yet. Complete quizzes and study sessions to populate metrics.
            </p>
          </BentoCard>
        ) : (
          <div className="space-y-5">
            {/* Key Stat Bento Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
              <BentoCard delay={0.04} className="p-5 flex flex-col justify-between">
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
              </BentoCard>

              <BentoCard delay={0.08} className="p-5 flex flex-col justify-between">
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
                <div className="h-1.5 w-full rounded-full bg-surface-muted mt-3 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-focus transition-all duration-700"
                    style={{ width: `${Math.min(100, Math.max(0, perf.average_percentage))}%` }}
                  />
                </div>
              </BentoCard>

              <BentoCard delay={0.12} className="p-5 flex flex-col justify-between">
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
              </BentoCard>

              <BentoCard delay={0.16} className="p-5 flex flex-col justify-between">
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
                <div className="h-1.5 w-full rounded-full bg-surface-muted mt-3 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-good transition-all duration-700"
                    style={{ width: `${Math.min(100, Math.max(0, accuracyPct))}%` }}
                  />
                </div>
              </BentoCard>
            </div>

            {/* Hero Mastery Overview + Subject Breakdown */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-5">
              <BentoCard
                variant="hero"
                delay={0.2}
                interactive={false}
                className={`${
                  perf.subject_breakdown && perf.subject_breakdown.length > 0
                    ? 'lg:col-span-5'
                    : 'lg:col-span-12'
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
                  <StatusPill tone={accuracyPct >= 75 ? 'good' : accuracyPct >= 50 ? 'spark' : 'weak'} dot>
                    <span className="font-mono">{perf.total_exams} exams</span>
                  </StatusPill>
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
                      <AnimatedNumber value={perf.average_percentage} decimals={1} suffix="%" /> Avg Score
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

                {hasTrendSparkline && (
                  <div className="relative z-10 pt-3 border-t border-border/60">
                    <div className="flex items-center justify-between text-[11px] font-mono text-ink-muted mb-2">
                      <span>Score Trajectory</span>
                      <span className="text-focus">{trendPoints.length} sessions</span>
                    </div>
                    <SparklineChart points={trendPoints} height={58} />
                  </div>
                )}
              </BentoCard>

              {/* Subject Breakdown Bars */}
              {perf.subject_breakdown && perf.subject_breakdown.length > 0 && (
                <BentoCard delay={0.24} interactive={false} className="lg:col-span-7 p-6 space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-3.5">
                    <div className="flex items-center gap-2.5">
                      <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                        <BarChart3 size={16} />
                      </div>
                      <h3 className="font-heading font-bold text-base text-ink">
                        Subject Mastery Comparison
                      </h3>
                    </div>
                    <span className="text-[11px] font-mono text-ink-muted">
                      Average score across attempts
                    </span>
                  </div>

                  <div className="space-y-4">
                    {perf.subject_breakdown.map((sb) => {
                      const clamped = Math.min(100, Math.max(0, sb.avg_score));
                      return (
                        <div key={sb.subject_id} className="space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            <span className="font-semibold text-ink truncate">{sb.subject_name}</span>
                            <div className="flex items-center gap-2 font-mono flex-shrink-0">
                              <StatusPill tone="muted" className="px-2 py-0.5 text-[10px]">
                                {sb.attempts} attempts
                              </StatusPill>
                              <span className="font-bold text-focus min-w-[46px] text-right">
                                <AnimatedNumber value={sb.avg_score} decimals={1} suffix="%" />
                              </span>
                            </div>
                          </div>
                          <div className="w-full h-2.5 rounded-full bg-surface-muted overflow-hidden">
                            <motion.div
                              initial={{ width: 0 }}
                              animate={{ width: `${clamped}%` }}
                              transition={{ duration: 0.75, ease: EASE_OUT_EXPO }}
                              className="h-full rounded-full bg-gradient-to-r from-focus to-indigo-500"
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </BentoCard>
              )}
            </div>

            {/* Study Consistency & Daily Trend */}
            {perf.daily_trend && perf.daily_trend.length > 0 && (
              <BentoCard delay={0.28} interactive={false} className="p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-3.5">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                      <Calendar size={16} />
                    </div>
                    <h3 className="font-heading font-bold text-base text-ink">
                      Daily Performance Trend
                    </h3>
                  </div>
                  <StatusPill tone="muted">
                    <span className="font-mono">Last {Math.min(14, perf.daily_trend.length)} days</span>
                  </StatusPill>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-3">
                  {perf.daily_trend.slice(-14).map((d, idx) => {
                    const scoreVal = Math.min(100, Math.max(0, d.score));
                    const toneClass =
                      scoreVal >= 75
                        ? 'text-good'
                        : scoreVal >= 50
                        ? 'text-spark'
                        : 'text-weak';
                    const barClass =
                      scoreVal >= 75
                        ? 'bg-good'
                        : scoreVal >= 50
                        ? 'bg-spark'
                        : 'bg-weak';
                    return (
                      <div
                        key={idx}
                        className="p-3.5 rounded-2xl border border-border/80 bg-surface-muted/35 hover:border-focus/35 transition-colors text-center space-y-1.5"
                      >
                        <span className="text-[10px] text-ink-muted block font-mono truncate">
                          {d.date}
                        </span>
                        <span className={`font-heading font-bold text-base block ${toneClass}`}>
                          {d.score}%
                        </span>
                        <div className="h-1 w-full rounded-full bg-surface-muted overflow-hidden">
                          <div className={`h-full rounded-full ${barClass}`} style={{ width: `${scoreVal}%` }} />
                        </div>
                        <span className="text-[10px] text-ink-muted font-mono block">
                          {d.exams_count} tests
                        </span>
                      </div>
                    );
                  })}
                </div>
              </BentoCard>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
