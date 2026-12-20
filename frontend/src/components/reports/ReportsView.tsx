import React, { useState, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Download,
  CheckCircle,
  AlertTriangle,
  FileText,
  RefreshCw,
} from 'lucide-react';
import { api } from '../../lib/api';
import { Subject } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';
import { MarkdownContent } from '../ui/MarkdownContent';

export const ReportsView: React.FC = () => {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);

  useEffect(() => {
    api.getSubjects().then(setSubjects).catch(console.error);
  }, []);

  const {
    data: report = null,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['exam-readiness', selectedSubjectId ?? 'all'],
    queryFn: () => api.getExamReadiness(selectedSubjectId),
    retry: 1,
  });

  const loading = isLoading || isFetching;
  const loadReport = () => {
    void refetch();
  };

  const readinessScore = report?.overall_readiness_score ?? 0;
  const readinessTone: 'good' | 'spark' | 'weak' =
    readinessScore >= 75 ? 'good' : readinessScore >= 50 ? 'spark' : 'weak';
  const readinessColor =
    readinessScore >= 75
      ? 'var(--color-good)'
      : readinessScore >= 50
      ? 'var(--color-spark)'
      : 'var(--color-weak)';

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        {/* Header */}
        <PageHeader
          eyebrow="Readiness Diagnostics"
          title="Exam Readiness Reports"
          description="Formal academic readiness diagnosis evaluating syllabus completeness, quiz retention, and confidence intervals."
          action={
            <>
              <select
                value={selectedSubjectId ?? ''}
                onChange={(e) =>
                  setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)
                }
                className="rounded-xl glass-surface border border-border px-3.5 py-2 text-xs text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all max-w-full"
              >
                <option value="" className="bg-surface text-ink">All Subjects (Comprehensive)</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id} className="bg-surface text-ink">
                    {s.name}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={loadReport}
                className="px-3.5 py-2 rounded-xl bg-focus text-white hover:bg-focus-hover shadow-sm transition-colors flex items-center gap-1.5 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
                <span>Generate</span>
              </button>
            </>
          }
        />

        {isLoading ? (
          <div className="space-y-4">
            <BentoCard interactive={false} className="p-10 h-44 animate-pulse flex items-center justify-center">
              <span className="text-xs text-ink-muted font-mono">
                Synthesizing academic readiness evaluation...
              </span>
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
              Unable to Load Readiness Report
            </h3>
            <p className="text-xs md:text-sm text-ink-muted">
              {(error as Error)?.message || 'The readiness report request failed.'}
            </p>
            <button
              type="button"
              onClick={loadReport}
              className="px-4 py-2 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              <span>Retry</span>
            </button>
          </BentoCard>
        ) : !report ? (
          <BentoCard
            variant="subtle"
            interactive={false}
            className="p-12 text-center max-w-lg mx-auto space-y-3 border-dashed"
          >
            <FileText size={28} className="mx-auto text-focus" />
            <p className="text-xs md:text-sm text-ink-muted">
              No readiness report data yet. Add subjects and complete quizzes to generate a report.
            </p>
          </BentoCard>
        ) : (
          <div className="space-y-5">
            {/* Readiness Score Hero Banner */}
            <BentoCard
              variant="hero"
              delay={0.04}
              interactive={false}
              className="p-6 md:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6"
            >
              <div className="pointer-events-none absolute -top-24 -right-24 w-72 h-72 rounded-full bg-focus/12 blur-3xl" />
              <div className="pointer-events-none absolute -bottom-24 left-12 w-60 h-60 rounded-full bg-indigo-500/10 blur-3xl" />

              <div className="relative z-10 space-y-2.5 text-center lg:text-left min-w-0">
                <div className="flex flex-wrap items-center justify-center lg:justify-start gap-2">
                  <StatusPill tone={readinessTone} dot>
                    <span className="font-mono uppercase tracking-wider">
                      Readiness Assessment • {report.subject_name}
                    </span>
                  </StatusPill>
                  {report.generated_at && (
                    <StatusPill tone="muted">
                      <span className="font-mono">
                        {new Date(report.generated_at).toLocaleDateString()}
                      </span>
                    </StatusPill>
                  )}
                </div>
                <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
                  Student: {report.student_name}
                </h2>
                <p className="text-xs md:text-sm text-ink-muted max-w-xl">
                  Calculated based on completed syllabus topics, quiz accuracy scores, and retrieval coverage.
                </p>
              </div>

              <div className="relative z-10 flex flex-col sm:flex-row items-center justify-center gap-6 flex-shrink-0">
                <div className="flex items-center gap-4">
                  <ProgressRing
                    percent={readinessScore}
                    size={112}
                    strokeWidth={9}
                    label="Ready"
                    accentColor={readinessColor}
                  />
                  <div className="text-left sm:hidden md:block">
                    <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
                      Readiness Index
                    </span>
                    <span
                      className={`font-heading font-bold text-2xl block ${
                        readinessScore >= 75
                          ? 'text-good'
                          : readinessScore >= 50
                          ? 'text-spark'
                          : 'text-weak'
                      }`}
                    >
                      <AnimatedNumber value={readinessScore} decimals={0} suffix="%" />
                    </span>
                  </div>
                </div>

                {/* Download Buttons */}
                <div className="flex flex-row sm:flex-col gap-2 w-full sm:w-auto">
                  <a
                    href={api.getReportDownloadUrl(selectedSubjectId, 'markdown')}
                    download="readiness_report.md"
                    className="flex-1 sm:flex-initial px-4 py-2 rounded-xl glass-surface border border-border hover:bg-surface-muted hover:border-focus/35 text-ink text-xs font-semibold transition-colors flex items-center justify-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/35"
                  >
                    <Download size={13} />
                    <span>Download .MD</span>
                  </a>
                  <a
                    href={api.getReportDownloadUrl(selectedSubjectId, 'html')}
                    download="readiness_report.html"
                    className="flex-1 sm:flex-initial px-4 py-2 rounded-xl bg-focus text-white hover:bg-focus-hover shadow-sm text-xs font-semibold transition-colors flex items-center justify-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/40"
                  >
                    <Download size={13} />
                    <span>Download .HTML</span>
                  </a>
                </div>
              </div>
            </BentoCard>

            {/* Strengths & Weaknesses Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 md:gap-5">
              {/* Strengths */}
              <BentoCard delay={0.1} interactive={false} className="p-6 border-good/25 space-y-4">
                <div className="pointer-events-none absolute -top-16 -right-16 w-40 h-40 rounded-full bg-good/10 blur-3xl" />
                <div className="relative z-10 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-xl bg-good/12 text-good flex items-center justify-center">
                      <CheckCircle size={16} />
                    </div>
                    <h3 className="font-heading font-bold text-sm md:text-base text-ink">
                      Demonstrated Strengths
                    </h3>
                  </div>
                  <StatusPill tone="good">
                    <span className="font-mono">{report.strengths?.length || 0}</span>
                  </StatusPill>
                </div>
                {report.strengths && report.strengths.length > 0 ? (
                  <ul className="relative z-10 space-y-2.5 text-xs text-ink/90">
                    {report.strengths.map((str, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2.5 p-2.5 rounded-xl bg-good/5 border border-good/15 leading-relaxed"
                      >
                        <span className="text-good font-bold mt-0.5 flex-shrink-0">•</span>
                        <span>{str}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="relative z-10 text-xs text-ink-muted">
                    Complete more quizzes to surface strengths.
                  </p>
                )}
              </BentoCard>

              {/* Critical Gaps */}
              <BentoCard delay={0.14} interactive={false} className="p-6 border-weak/25 space-y-4">
                <div className="pointer-events-none absolute -top-16 -right-16 w-40 h-40 rounded-full bg-weak/10 blur-3xl" />
                <div className="relative z-10 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-xl bg-weak/12 text-weak flex items-center justify-center">
                      <AlertTriangle size={16} />
                    </div>
                    <h3 className="font-heading font-bold text-sm md:text-base text-ink">
                      Knowledge Gaps
                    </h3>
                  </div>
                  <StatusPill tone="weak">
                    <span className="font-mono">{report.weaknesses?.length || 0}</span>
                  </StatusPill>
                </div>
                {report.weaknesses && report.weaknesses.length > 0 ? (
                  <ul className="relative z-10 space-y-2.5 text-xs text-ink/90">
                    {report.weaknesses.map((w, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2.5 p-2.5 rounded-xl bg-weak/5 border border-weak/15 leading-relaxed"
                      >
                        <span className="text-weak font-bold mt-0.5 flex-shrink-0">•</span>
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="relative z-10 text-xs text-ink-muted">
                    No high-risk knowledge gaps identified.
                  </p>
                )}
              </BentoCard>
            </div>

            {/* Markdown Content Preview */}
            {report.markdown_report && (
              <BentoCard delay={0.18} interactive={false} className="overflow-hidden">
                <div className="glass-surface border-b border-border/70 px-5 md:px-6 py-4 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
                      <FileText size={16} />
                    </div>
                    <h3 className="font-heading font-bold text-sm md:text-base text-ink">
                      Executive Report Preview
                    </h3>
                  </div>
                  <StatusPill tone="muted">
                    <span className="font-mono uppercase">Markdown</span>
                  </StatusPill>
                </div>
                <div className="p-5 md:p-6">
                  <div className="p-4 md:p-6 rounded-2xl bg-canvas/80 border border-border/80 max-h-[34rem] overflow-y-auto">
                    <MarkdownContent content={report.markdown_report} />
                  </div>
                </div>
              </BentoCard>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
