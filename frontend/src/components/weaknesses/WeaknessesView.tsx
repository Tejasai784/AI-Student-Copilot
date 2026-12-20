import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Sparkles,
  CheckCircle,
  HelpCircle,
  RefreshCw,
  Lightbulb,
} from 'lucide-react';
import { api } from '../../lib/api';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';

interface WeaknessesViewProps {
  onPracticeTopic?: (topicName: string) => void;
  onAskTutor?: (topicName: string) => void;
}

export const WeaknessesView: React.FC<WeaknessesViewProps> = ({ onPracticeTopic, onAskTutor }) => {
  const {
    data: weakTopics = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['weak-topics'],
    queryFn: () => api.getWeakTopics(),
    retry: 1,
  });

  const loading = isLoading || isFetching;
  const loadWeaknesses = () => {
    void refetch();
  };

  const getPriorityBadge = (priority: string) => {
    switch (priority) {
      case 'HIGH':
        return (
          <StatusPill tone="weak" dot pulse>
            High Priority
          </StatusPill>
        );
      case 'MEDIUM':
        return (
          <StatusPill tone="spark" dot>
            Medium Priority
          </StatusPill>
        );
      default:
        return (
          <StatusPill tone="focus" dot>
            Low Priority
          </StatusPill>
        );
    }
  };

  const getPriorityAccentColor = (priority: string) => {
    if (priority === 'HIGH') return 'var(--color-weak)';
    if (priority === 'MEDIUM') return 'var(--color-spark)';
    return 'var(--color-focus)';
  };

  const highPriorityCount = weakTopics.filter((t) => t.priority === 'HIGH').length;
  const avgFailurePct =
    weakTopics.length > 0
      ? (weakTopics.reduce((sum, t) => sum + t.failure_rate, 0) / weakTopics.length) * 100
      : 0;

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden bg-canvas p-4 md:p-7">
      <div className="max-w-[1380px] mx-auto space-y-6">
        {/* Header */}
        <PageHeader
          eyebrow="Error Diagnostics"
          title="Weak Topics & Targeted Remediation"
          description="Algorithmic error pattern analysis identifying curriculum areas requiring immediate reinforcement."
          action={
            <button
              type="button"
              onClick={loadWeaknesses}
              className="px-3.5 py-2 rounded-xl glass-surface border border-border hover:bg-surface-muted hover:border-focus/35 text-ink transition-colors flex items-center gap-2 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-focus/35"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              <span>Refresh Analysis</span>
            </button>
          }
        />

        {isLoading ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 md:gap-5">
              {[0, 1, 2].map((i) => (
                <BentoCard key={i} interactive={false} className="p-5 h-24 animate-pulse" />
              ))}
            </div>
            <BentoCard interactive={false} className="p-12 text-center text-xs text-ink-muted font-mono">
              Analyzing quiz responses and error rates...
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
              Unable to Load Weak Topics
            </h3>
            <p className="text-xs md:text-sm text-ink-muted">
              {(error as Error)?.message || 'Failed to fetch weak topic diagnostics.'}
            </p>
            <button
              type="button"
              onClick={loadWeaknesses}
              className="px-4 py-2 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-colors inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              <span>Retry</span>
            </button>
          </BentoCard>
        ) : weakTopics.length === 0 ? (
          <BentoCard
            variant="hero"
            interactive={false}
            className="p-10 md:p-14 text-center max-w-xl mx-auto space-y-4"
          >
            <div className="pointer-events-none absolute -top-20 -right-20 w-56 h-56 rounded-full bg-good/12 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-20 -left-16 w-48 h-48 rounded-full bg-focus/10 blur-3xl" />

            <div className="relative z-10 space-y-3">
              <div className="h-14 w-14 rounded-2xl bg-good/12 text-good border border-good/25 flex items-center justify-center mx-auto">
                <CheckCircle size={28} />
              </div>
              <h3 className="font-heading font-bold text-lg text-ink">
                No Critical Weaknesses Detected!
              </h3>
              <p className="text-xs md:text-sm text-ink-muted leading-relaxed max-w-md mx-auto">
                Your quiz accuracy across syllabus topics is currently strong. Keep practicing or explore new course units to stay sharp.
              </p>
            </div>
          </BentoCard>
        ) : (
          <div className="space-y-6">
            {/* Summary Bento KPI Row */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 md:gap-5">
              <BentoCard delay={0.04} className="p-5 flex items-center justify-between gap-3">
                <div>
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold block">
                    Flagged Topics
                  </span>
                  <span className="font-heading font-bold text-3xl text-ink mt-1 block">
                    <AnimatedNumber value={weakTopics.length} decimals={0} />
                  </span>
                </div>
                <div className="h-10 w-10 rounded-xl bg-focus/12 text-focus flex items-center justify-center flex-shrink-0">
                  <AlertTriangle size={18} />
                </div>
              </BentoCard>

              <BentoCard delay={0.08} className="p-5 flex items-center justify-between gap-3">
                <div>
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold block">
                    High Priority
                  </span>
                  <span className="font-heading font-bold text-3xl text-weak mt-1 block">
                    <AnimatedNumber value={highPriorityCount} decimals={0} />
                  </span>
                </div>
                <StatusPill tone="weak" dot pulse={highPriorityCount > 0}>
                  Immediate
                </StatusPill>
              </BentoCard>

              <BentoCard delay={0.12} className="p-5 flex items-center justify-between gap-3">
                <div>
                  <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-ink-muted font-semibold block">
                    Avg Failure Rate
                  </span>
                  <span className="font-heading font-bold text-3xl text-ink mt-1 block">
                    <AnimatedNumber value={avgFailurePct} decimals={0} suffix="%" />
                  </span>
                </div>
                <ProgressRing
                  percent={avgFailurePct}
                  size={60}
                  strokeWidth={6}
                  label="Miss"
                  accentColor="var(--color-weak)"
                />
              </BentoCard>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted px-1">
              <span>
                Found <strong className="text-ink">{weakTopics.length} topics</strong> needing reinforcement
              </span>
              <span className="font-mono text-[11px] uppercase tracking-wider">
                Ranked by failure frequency
              </span>
            </div>

            <div className="space-y-4">
              {weakTopics.map((item, idx) => {
                const failurePct = Math.max(0, Math.min(100, item.failure_rate * 100));
                const accent = getPriorityAccentColor(item.priority);
                return (
                  <BentoCard
                    key={idx}
                    delay={0.06 + idx * 0.04}
                    className={`p-5 md:p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-5 ${
                      item.priority === 'HIGH'
                        ? 'hover:border-weak/45'
                        : item.priority === 'MEDIUM'
                        ? 'hover:border-spark/45'
                        : 'hover:border-focus/45'
                    }`}
                  >
                    <div className="flex items-start gap-4 flex-1 min-w-0">
                      <div className="hidden sm:block flex-shrink-0 pt-0.5">
                        <ProgressRing
                          percent={failurePct}
                          size={72}
                          strokeWidth={6}
                          label="Miss"
                          accentColor={accent}
                        />
                      </div>

                      <div className="space-y-2.5 flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          {getPriorityBadge(item.priority)}
                          {item.subject_name && (
                            <StatusPill tone="muted">{item.subject_name}</StatusPill>
                          )}
                        </div>

                        <h3 className="font-heading font-bold text-base md:text-lg text-ink leading-snug">
                          {item.topic_name}
                        </h3>

                        <div className="flex flex-wrap items-center gap-3 text-xs font-mono text-ink-muted">
                          <span>
                            Failure Rate:{' '}
                            <strong className="text-weak font-bold">
                              <AnimatedNumber value={failurePct} decimals={0} suffix="%" />
                            </strong>
                          </span>
                          <span className="text-border">•</span>
                          <span>{item.attempts_count || 1} attempts logged</span>
                        </div>

                        {item.recommended_action && (
                          <div className="flex items-start gap-2.5 text-xs text-ink-muted bg-surface-muted/45 p-3.5 rounded-2xl border border-border/70">
                            <Lightbulb size={15} className="text-spark flex-shrink-0 mt-0.5" />
                            <p className="leading-relaxed">
                              <strong className="text-ink">Recommendation:</strong>{' '}
                              {item.recommended_action}
                            </p>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-col sm:flex-row lg:flex-col xl:flex-row items-stretch sm:items-center gap-2.5 flex-shrink-0">
                      <button
                        type="button"
                        onClick={() => {
                          if (onPracticeTopic) onPracticeTopic(item.topic_name);
                          else alert(`Starting targeted quiz for ${item.topic_name}`);
                        }}
                        className="px-4 py-2.5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center justify-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/40"
                      >
                        <HelpCircle size={14} />
                        <span>Practice Quiz</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => {
                          if (onAskTutor) onAskTutor(item.topic_name);
                          else alert(`Opening AI Tutor session on ${item.topic_name}`);
                        }}
                        className="px-4 py-2.5 rounded-xl glass-surface border border-border hover:bg-surface-muted hover:border-focus/35 text-ink font-semibold text-xs transition-colors flex items-center justify-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/35"
                      >
                        <Sparkles size={14} className="text-spark" />
                        <span>Explain Concept</span>
                      </button>
                    </div>
                  </BentoCard>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
