import React, { useState, useEffect, useRef } from 'react';
import {
  Award,
  Clock,
  Play,
  CheckCircle,
  XCircle,
  AlertTriangle,
  RotateCcw,
  Sparkles,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { api } from '../../lib/api';
import { QuizAttempt, Subject } from '../../types';
import {
  BentoCard,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';

export const MockExamsView: React.FC = () => {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);
  const [topicName, setTopicName] = useState('');
  const [difficulty, setDifficulty] = useState('hard');
  const [questionTypes, setQuestionTypes] = useState<string[]>(['MCQ', 'SHORT', 'LONG']);
  const [examDuration, setExamDuration] = useState<number>(30); // minutes
  const [numQuestions, setNumQuestions] = useState<number>(10);
  const [loading, setLoading] = useState(false);

  const toggleQuestionType = (qt: string) => {
    setQuestionTypes((prev) => {
      if (prev.includes(qt)) {
        return prev.length > 1 ? prev.filter((x) => x !== qt) : prev;
      }
      return [...prev, qt];
    });
  };

  // Active exam state
  const [activeExam, setActiveExam] = useState<QuizAttempt | null>(null);
  const [currentQIndex, setCurrentQIndex] = useState(0);
  const [userAnswers, setUserAnswers] = useState<Record<number, string>>({});
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [failedSaves, setFailedSaves] = useState<Record<number, string>>({});
  const [timeLeftSeconds, setTimeLeftSeconds] = useState<number>(0);

  const persistExamAnswer = async (examId: number, qId: number, ans: string) => {
    setSaveStatus('saving');
    try {
      await api.recordQuizAnswer(examId, qId, ans);
      setFailedSaves((prev) => {
        if (!(qId in prev)) return prev;
        const next = { ...prev };
        delete next[qId];
        return next;
      });
      setSaveStatus('saved');
    } catch {
      setFailedSaves((prev) => ({ ...prev, [qId]: ans }));
      setSaveStatus('error');
    }
  };

  const retryFailedExamSaves = async () => {
    if (!activeExam) return;
    for (const [qIdStr, ans] of Object.entries(failedSaves)) {
      await persistExamAnswer(activeExam.id, Number(qIdStr), ans);
    }
  };
  const [submitting, setSubmitting] = useState(false);
  const [examResult, setExamResult] = useState<QuizAttempt | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const timerRef = useRef<any>(null);

  useEffect(() => {
    api.getSubjects().then((subs) => {
      setSubjects(subs);
      if (subs.length > 0) setSelectedSubjectId(subs[0].id);
    }).catch(console.error);
  }, []);

  // Timer effect
  useEffect(() => {
    if (activeExam && timeLeftSeconds > 0) {
      timerRef.current = setInterval(() => {
        setTimeLeftSeconds((prev) => {
          if (prev <= 1) {
            clearInterval(timerRef.current);
            handleAutoSubmit();
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [activeExam]);

  const handleStartExam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setErrorMsg(null);
      setLoading(true);
      const attempt = await api.generateQuiz({
        subject_id: selectedSubjectId,
        topic_name: topicName.trim() || undefined,
        num_questions: numQuestions,
        difficulty,
        question_types: questionTypes,
        time_limit_seconds: examDuration * 60,
        exam_kind: 'MOCK_EXAM',
      });
      const full = await api.getQuizAttempt(attempt.id);
      setActiveExam(full);
      setTimeLeftSeconds(examDuration * 60);
      setCurrentQIndex(0);
      setUserAnswers({});
      setExamResult(null);
    } catch (err: any) {
      setErrorMsg(`Failed to launch mock exam: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSelectAnswer = (qId: number, ans: string) => {
    setUserAnswers((prev) => ({ ...prev, [qId]: ans }));
    if (activeExam) {
      void persistExamAnswer(activeExam.id, qId, ans);
    }
  };

  const handleAutoSubmit = async () => {
    if (!activeExam) return;
    try {
      setSubmitting(true);
      const res = await api.submitQuiz(activeExam.id, userAnswers);
      const full = await api.getQuizAttempt(res.id);
      setExamResult(full);
      setActiveExam(null);
    } catch (err: any) {
      console.error('Auto submit error:', err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleManualSubmit = async () => {
    if (!activeExam) return;
    if (!window.confirm('Are you sure you want to finish and submit your Mock Exam?')) return;
    if (timerRef.current) clearInterval(timerRef.current);
    await handleAutoSubmit();
  };

  const formatTimer = (totalSeconds: number) => {
    const mins = Math.floor(totalSeconds / 60);
    const secs = totalSeconds % 60;
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-7xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Simulation · Timed Assessment"
          title="Timed Mock Examinations"
          description="Simulate real exam pressure with strict time limits, comprehensive curriculum coverage, and automated grading."
          action={
            <div className="flex flex-wrap items-center gap-2">
              {!activeExam && !examResult && (
                <StatusPill tone="spark" dot>
                  Strict Timer · {difficulty.charAt(0).toUpperCase() + difficulty.slice(1)} Difficulty
                </StatusPill>
              )}
              {activeExam && activeExam.questions && (
                <StatusPill tone={timeLeftSeconds < 180 ? 'weak' : 'focus'} dot pulse>
                  In Progress · {Object.keys(userAnswers).length} / {activeExam.questions.length}
                </StatusPill>
              )}
              {examResult && (
                <StatusPill tone={examResult.percentage >= 60 ? 'good' : 'weak'} dot>
                  Exam Completed
                </StatusPill>
              )}
            </div>
          }
        />

        {errorMsg && (
          <div className="p-4 rounded-2xl glass-surface border border-weak/30 bg-weak/10 text-weak text-xs flex items-center justify-between gap-3">
            <span>{errorMsg}</span>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="px-2.5 py-1 rounded-lg hover:bg-weak/15 font-semibold transition-colors flex-shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {!activeExam && !examResult && (
          <div className="max-w-4xl mx-auto grid grid-cols-1 md:grid-cols-12 gap-5 md:gap-6">
            <BentoCard
              variant="hero"
              interactive={false}
              className="md:col-span-7 p-6 md:p-7"
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-20 -right-16 h-52 w-52 rounded-full bg-focus/15 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 h-48 w-48 rounded-full bg-indigo-500/10 blur-3xl"
              />

              <div className="relative z-10 space-y-6">
                <div className="flex items-start justify-between gap-3 border-b border-border/80 pb-4">
                  <div className="flex items-center gap-3">
                    <div className="h-10 w-10 rounded-xl bg-spark/10 border border-spark/20 text-spark flex items-center justify-center flex-shrink-0">
                      <Award size={20} />
                    </div>
                    <div>
                      <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                        Exam Setup
                      </p>
                      <h2 className="font-heading font-bold text-base text-ink leading-tight">
                        Configure Mock Exam
                      </h2>
                      <p className="text-xs text-ink-muted mt-0.5">
                        Full-length timed evaluation session
                      </p>
                    </div>
                  </div>
                </div>

                <form onSubmit={handleStartExam} className="space-y-5 text-xs">
                  <div>
                    <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                      Subject
                    </label>
                    <select
                      value={selectedSubjectId ?? ''}
                      onChange={(e) => setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)}
                      className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3.5 py-2.5 text-xs text-ink transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                    >
                      <option value="">General / All Topics</option>
                      {subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.code})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                      Topic Focus (Optional)
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Deadlocks, SQL Joins, Graph Traversal"
                      value={topicName}
                      onChange={(e) => setTopicName(e.target.value)}
                      className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3.5 py-2.5 text-xs text-ink placeholder:text-ink-muted/60 transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                    />
                  </div>

                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                        Difficulty
                      </label>
                      <select
                        value={difficulty}
                        onChange={(e) => setDifficulty(e.target.value)}
                        className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3 py-2.5 text-xs text-ink transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                      >
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                        Duration
                      </label>
                      <select
                        value={examDuration}
                        onChange={(e) => setExamDuration(Number(e.target.value))}
                        className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3 py-2.5 text-xs text-ink transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                      >
                        <option value={15}>15 Min</option>
                        <option value={30}>30 Min</option>
                        <option value={45}>45 Min</option>
                        <option value={60}>60 Min</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                        Questions
                      </label>
                      <select
                        value={numQuestions}
                        onChange={(e) => setNumQuestions(Number(e.target.value))}
                        className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3 py-2.5 text-xs text-ink transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                      >
                        <option value={5}>5 Qs</option>
                        <option value={10}>10 Qs</option>
                        <option value={15}>15 Qs</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                      Question Mix
                    </label>
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        { id: 'MCQ', label: 'MCQ' },
                        { id: 'TRUE_FALSE', label: 'True/False' },
                        { id: 'MULTI_SELECT', label: 'Multi-Select' },
                        { id: 'SHORT', label: 'Short' },
                        { id: 'LONG', label: 'Long' },
                        { id: 'CODE', label: 'Code' },
                      ].map((item) => {
                        const active = questionTypes.includes(item.id);
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => toggleQuestionType(item.id)}
                            className={`px-2.5 py-1 rounded-lg border text-[11px] font-medium transition-all ${
                              active
                                ? 'border-focus bg-focus/12 text-focus'
                                : 'border-border bg-surface/60 text-ink-muted hover:border-focus/40 hover:text-ink'
                            }`}
                          >
                            {item.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-3 px-4 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/25"
                  >
                    {loading ? (
                      <span>Assembling Mock Exam...</span>
                    ) : (
                      <>
                        <Play size={15} />
                        <span>Begin Timed Mock Exam</span>
                      </>
                    )}
                  </button>
                </form>
              </div>
            </BentoCard>

            <BentoCard
              delay={0.06}
              interactive={false}
              className="md:col-span-5 p-6 flex flex-col justify-between gap-5"
            >
              <div className="space-y-4">
                <StatusPill tone="spark" dot className="uppercase font-mono text-[10px] tracking-wider">
                  Exam Conditions Notice
                </StatusPill>
                <div className="flex items-center gap-2 font-heading font-semibold text-sm text-ink">
                  <AlertTriangle size={15} className="text-spark flex-shrink-0" />
                  <span>Before You Begin</span>
                </div>
                <ul className="space-y-2.5 text-xs text-ink-muted leading-relaxed">
                  <li className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-spark flex-shrink-0" />
                    <span>The countdown starts immediately upon clicking launch.</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-focus flex-shrink-0" />
                    <span>Your answers auto-save on selection.</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-weak flex-shrink-0" />
                    <span>When the timer expires, unsubmitted answers will automatically submit.</span>
                  </li>
                </ul>
              </div>

              <div className="grid grid-cols-2 gap-3 pt-4 border-t border-border/80">
                <div className="glass-surface border rounded-2xl p-3.5 space-y-1">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
                    Time Limit
                  </span>
                  <span className="font-mono font-bold text-base text-ink flex items-center gap-1.5">
                    <Clock size={14} className="text-focus" />
                    {examDuration}m
                  </span>
                </div>
                <div className="glass-surface border rounded-2xl p-3.5 space-y-1">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
                    Item Count
                  </span>
                  <span className="font-mono font-bold text-base text-ink flex items-center gap-1.5">
                    <Sparkles size={14} className="text-spark" />
                    {numQuestions} Qs
                  </span>
                </div>
              </div>
            </BentoCard>
          </div>
        )}

        {/* ACTIVE TIMED EXAM */}
        {activeExam && activeExam.questions && (
          <div className="max-w-5xl mx-auto space-y-5">
            {/* Top Bar with Timer */}
            <div className="sticky top-0 z-20 glass-surface-strong border rounded-2xl p-4 md:px-5 shadow-sm flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <span className="font-heading font-bold text-sm text-ink">
                  Question {currentQIndex + 1} of {activeExam.questions.length}
                </span>
                <StatusPill tone="muted" className="font-mono text-[10px]">
                  {Object.keys(userAnswers).length} Answered
                </StatusPill>
                <StatusPill
                  tone={activeExam.grounded ? 'good' : 'muted'}
                  className="font-mono text-[10px]"
                >
                  {activeExam.grounded ? 'Grounded on Notes' : 'AI Subject Knowledge'}
                </StatusPill>
                {saveStatus !== 'idle' && (
                  <StatusPill
                    tone={saveStatus === 'error' ? 'weak' : saveStatus === 'saved' ? 'good' : 'muted'}
                    dot
                  >
                    <span className="font-mono text-[10px]">
                      {saveStatus === 'saving'
                        ? 'Saving...'
                        : saveStatus === 'saved'
                        ? 'Saved'
                        : 'Save failed'}
                    </span>
                    {saveStatus === 'error' && (
                      <button
                        type="button"
                        onClick={() => void retryFailedExamSaves()}
                        className="ml-1 underline font-semibold hover:text-ink"
                      >
                        Retry
                      </button>
                    )}
                  </StatusPill>
                )}
              </div>

              {/* Countdown Badge */}
              <StatusPill
                tone={timeLeftSeconds < 180 ? 'weak' : 'muted'}
                dot={timeLeftSeconds < 180}
                pulse={timeLeftSeconds < 180}
                className={`px-3.5 py-1.5 font-mono font-bold text-sm ${
                  timeLeftSeconds < 180 ? 'animate-pulse' : ''
                }`}
              >
                <Clock size={14} />
                <span>{formatTimer(timeLeftSeconds)}</span>
              </StatusPill>

              <button
                onClick={handleManualSubmit}
                disabled={submitting}
                className="px-4 py-2 rounded-xl bg-good text-white font-semibold text-xs hover:bg-good/90 shadow-sm transition-all disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-good/25"
              >
                Submit Exam
              </button>

              <div className="basis-full h-1 rounded-full bg-surface-muted overflow-hidden">
                <div
                  className="h-full rounded-full bg-focus transition-all duration-300 ease-out"
                  style={{
                    width: `${
                      activeExam.questions.length > 0
                        ? (Object.keys(userAnswers).length / activeExam.questions.length) * 100
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-12 gap-5">
              {/* Question Card */}
              <BentoCard
                variant="hero"
                interactive={false}
                className="md:col-span-8 lg:col-span-9 p-6 md:p-8"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute -top-24 -right-20 h-48 w-48 rounded-full bg-focus/10 blur-3xl"
                />
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute -bottom-24 -left-20 h-44 w-44 rounded-full bg-indigo-500/8 blur-3xl"
                />

                <div className="relative z-10 space-y-6">
                  {(() => {
                    const q = activeExam.questions[currentQIndex];
                    const currentAns = userAnswers[q.id] || '';
                    const opts =
                      q.options && q.options.length > 0
                        ? q.options
                        : (q.question_type || '').toUpperCase() === 'TRUE_FALSE'
                        ? ['True', 'False']
                        : [];

                    return (
                      <>
                        <div className="space-y-3">
                          <StatusPill
                            tone="focus"
                            className="font-mono uppercase text-[10px] tracking-wider"
                          >
                            {q.topic_name || 'Question Focus'} · {q.max_marks} marks
                          </StatusPill>
                          <h3 className="font-heading font-semibold text-base md:text-lg text-ink leading-relaxed">
                            {q.question_text}
                          </h3>
                        </div>

                        {opts.length > 0 ? (
                          <div className="space-y-2.5">
                            {(q.question_type || '').toUpperCase() === 'MULTI_SELECT' && (
                              <p className="text-[11px] font-mono text-ink-muted">
                                Select all statements that apply.
                              </p>
                            )}
                            {opts.map((opt, oIdx) => {
                              const isMulti = (q.question_type || '').toUpperCase() === 'MULTI_SELECT';
                              let multiSelected: string[] = [];
                              if (isMulti && currentAns) {
                                try {
                                  const parsed = JSON.parse(currentAns);
                                  multiSelected = Array.isArray(parsed) ? parsed.map(String) : [currentAns];
                                } catch {
                                  multiSelected = currentAns.split(',').map((s) => s.trim()).filter(Boolean);
                                }
                              }
                              const isSelected = isMulti ? multiSelected.includes(opt) : currentAns === opt;
                              const handleClick = () => {
                                if (isMulti) {
                                  const next = multiSelected.includes(opt)
                                    ? multiSelected.filter((x) => x !== opt)
                                    : [...multiSelected, opt];
                                  handleSelectAnswer(q.id, JSON.stringify(next));
                                } else {
                                  handleSelectAnswer(q.id, opt);
                                }
                              };
                              return (
                                <button
                                  key={oIdx}
                                  type="button"
                                  onClick={handleClick}
                                  className={`w-full text-left p-4 rounded-2xl border text-xs font-medium transition-all flex items-center gap-3.5 focus:outline-none focus:ring-2 focus:ring-focus/15 ${
                                    isSelected
                                      ? 'border-focus bg-focus/10 text-ink ring-1 ring-focus/30 shadow-sm'
                                      : 'glass-surface border-border hover:border-focus/40 hover:bg-surface-muted/60 text-ink'
                                  }`}
                                >
                                  <span
                                    className={`h-7 w-7 rounded-xl flex items-center justify-center font-mono text-[11px] font-bold flex-shrink-0 transition-colors ${
                                      isSelected
                                        ? 'bg-focus text-white'
                                        : 'bg-surface-muted border border-border text-ink-muted'
                                    }`}
                                  >
                                    {String.fromCharCode(65 + oIdx)}
                                  </span>
                                  <span className="flex-1 leading-relaxed">{opt}</span>
                                </button>
                              );
                            })}
                          </div>
                        ) : (
                          <textarea
                            rows={5}
                            value={currentAns}
                            onChange={(e) => handleSelectAnswer(q.id, e.target.value)}
                            placeholder="Write your detailed solution / code..."
                            className="w-full p-4 rounded-2xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm text-xs text-ink font-mono placeholder:text-ink-muted/60 transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                          />
                        )}

                        <div className="flex items-center justify-between pt-5 border-t border-border/80">
                          <button
                            disabled={currentQIndex === 0}
                            onClick={() => setCurrentQIndex((prev) => prev - 1)}
                            className="px-4 py-2 rounded-xl border border-border glass-surface hover:border-focus/30 hover:bg-surface-muted/60 text-xs font-semibold text-ink flex items-center gap-1.5 transition-all disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-focus/15"
                          >
                            <ChevronLeft size={15} />
                            <span>Previous</span>
                          </button>

                          <button
                            disabled={currentQIndex >= activeExam.questions.length - 1}
                            onClick={() => setCurrentQIndex((prev) => prev + 1)}
                            className="px-4 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 hover:text-focus text-xs font-semibold text-ink flex items-center gap-1.5 transition-all disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-focus/15"
                          >
                            <span>Next</span>
                            <ChevronRight size={15} />
                          </button>
                        </div>
                      </>
                    );
                  })()}
                </div>
              </BentoCard>

              {/* Jump Navigation Grid */}
              <BentoCard
                delay={0.05}
                interactive={false}
                className="md:col-span-4 lg:col-span-3 p-5 space-y-4 h-fit"
              >
                <div className="space-y-1">
                  <span className="text-[11px] font-mono uppercase tracking-[0.14em] text-ink-muted block">
                    Question Map
                  </span>
                  <div className="flex items-center gap-3 text-[10px] text-ink-muted pt-1">
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-focus" />
                      Current
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-good" />
                      Saved
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-5 md:grid-cols-4 gap-2">
                  {activeExam.questions.map((q, idx) => {
                    const isAnswered = !!userAnswers[q.id];
                    const isCurrent = idx === currentQIndex;
                    return (
                      <button
                        key={q.id}
                        onClick={() => setCurrentQIndex(idx)}
                        className={`h-9 rounded-xl font-mono text-xs font-bold transition-all focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                          isCurrent
                            ? 'ring-2 ring-focus/40 bg-focus text-white shadow-sm'
                            : isAnswered
                            ? 'bg-good/15 text-good border border-good/35 hover:bg-good/20'
                            : 'glass-surface border border-border text-ink-muted hover:border-focus/40 hover:text-ink'
                        }`}
                      >
                        {idx + 1}
                      </button>
                    );
                  })}
                </div>
              </BentoCard>
            </div>
          </div>
        )}

        {/* EXAM RESULTS BREAKDOWN */}
        {examResult && (
          <div className="max-w-3xl mx-auto">
            <BentoCard variant="hero" interactive={false} className="p-6 md:p-10">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-20 h-56 w-56 rounded-full bg-focus/15 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 h-48 w-48 rounded-full bg-indigo-500/10 blur-3xl"
              />

              <div className="relative z-10 flex flex-col sm:flex-row items-center justify-between gap-6 text-center sm:text-left">
                <div className="flex flex-col sm:flex-row items-center gap-6">
                  <ProgressRing
                    percent={examResult.percentage}
                    size={124}
                    strokeWidth={8}
                    label="Score"
                    accentColor={
                      examResult.percentage >= 60 ? 'var(--color-good)' : 'var(--color-weak)'
                    }
                  />
                  <div className="space-y-2">
                    <StatusPill
                      tone={examResult.percentage >= 60 ? 'good' : 'weak'}
                      dot
                      className="uppercase font-mono text-[10px] tracking-wider"
                    >
                      Mock Exam Results
                    </StatusPill>
                    <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
                      Final Score Summary
                    </h2>
                    <p className="text-xs text-ink-muted font-mono">
                      {examResult.user_marks} of {examResult.total_marks} Marks Total
                    </p>
                  </div>
                </div>

                <button
                  onClick={() => {
                    setExamResult(null);
                    setActiveExam(null);
                  }}
                  className="px-5 py-2.5 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover shadow-sm transition-all inline-flex items-center gap-2 flex-shrink-0 focus:outline-none focus:ring-2 focus:ring-focus/25"
                >
                  <RotateCcw size={14} />
                  <span>Back to Mock Exams</span>
                </button>
              </div>
            </BentoCard>
          </div>
        )}
      </div>
    </div>
  );
};
