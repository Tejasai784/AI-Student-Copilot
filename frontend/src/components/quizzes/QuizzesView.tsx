import React, { useState, useEffect } from 'react';
import {
  HelpCircle,
  Play,
  CheckCircle,
  XCircle,
  Clock,
  Sparkles,
  ChevronRight,
  ChevronLeft,
  RotateCcw,
  Award,
  History,
  AlertCircle,
  Mic,
  MicOff,
  Volume2,
  Square,
  Loader2,
} from 'lucide-react';
import { api } from '../../lib/api';
import { useVoiceAssistant } from '../../hooks/useVoiceAssistant';
import { QuizAttempt, QuizQuestion, Subject } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  ProgressRing,
  StatusPill,
} from '../ui/Primitives';

interface QuizzesViewProps {
  initialTopic?: string;
  onInitialTopicConsumed?: () => void;
}

export const QuizzesView: React.FC<QuizzesViewProps> = ({
  initialTopic,
  onInitialTopicConsumed,
}) => {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [history, setHistory] = useState<QuizAttempt[]>([]);
  const [loading, setLoading] = useState(false);

  // Generator form
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(undefined);
  const [topicName, setTopicName] = useState(initialTopic || '');
  const [difficulty, setDifficulty] = useState('medium');
  const [numQuestions, setNumQuestions] = useState(5);
  const [questionTypes, setQuestionTypes] = useState<string[]>(['MCQ', 'TRUE_FALSE', 'SHORT']);

  const toggleQuestionType = (qt: string) => {
    setQuestionTypes((prev) => {
      if (prev.includes(qt)) {
        return prev.length > 1 ? prev.filter((x) => x !== qt) : prev;
      }
      return [...prev, qt];
    });
  };

  // Active quiz session
  const [activeAttempt, setActiveAttempt] = useState<QuizAttempt | null>(null);
  const [currentQIndex, setCurrentQIndex] = useState(0);
  const [userAnswers, setUserAnswers] = useState<Record<number, string>>({});
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [failedSaves, setFailedSaves] = useState<Record<number, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submittedResult, setSubmittedResult] = useState<QuizAttempt | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (initialTopic) {
      setTopicName(initialTopic);
      onInitialTopicConsumed?.();
    }
  }, [initialTopic]);

  const persistAnswer = async (attemptId: number, qId: number, answer: string) => {
    setSaveStatus('saving');
    try {
      await api.recordQuizAnswer(attemptId, qId, answer);
      setFailedSaves((prev) => {
        if (!(qId in prev)) return prev;
        const next = { ...prev };
        delete next[qId];
        return next;
      });
      setSaveStatus('saved');
    } catch {
      setFailedSaves((prev) => ({ ...prev, [qId]: answer }));
      setSaveStatus('error');
    }
  };

  const retryFailedSaves = async () => {
    if (!activeAttempt) return;
    const entries = Object.entries(failedSaves);
    for (const [qIdStr, ans] of entries) {
      await persistAnswer(activeAttempt.id, Number(qIdStr), ans);
    }
  };

  const voice = useVoiceAssistant({
    contextHint:
      subjects.find((s) => s.id === selectedSubjectId)?.name || topicName || 'Academic Quiz',
    onTranscriptUpdate: (text, isFinal) => {
      if (!isFinal || !activeAttempt) return;
      const q = activeAttempt.questions?.[currentQIndex];
      if (!q) return;
      setUserAnswers((prev) => {
        const existing = (prev[q.id] || '').trim();
        const merged = existing ? `${existing} ${text}` : text;
        void persistAnswer(activeAttempt.id, q.id, merged);
        return { ...prev, [q.id]: merged };
      });
    },
  });

  useEffect(() => {
    api.getSubjects().then((subs) => {
      setSubjects(subs);
      if (subs.length > 0) setSelectedSubjectId(subs[0].id);
    }).catch(console.error);

    loadHistory();
  }, []);

  const loadHistory = async () => {
    try {
      const hist = await api.getQuizHistory();
      setHistory(hist);
    } catch (err) {
      console.error('Failed to load quiz history:', err);
    }
  };

  const handleStartQuiz = async (e: React.FormEvent) => {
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
        exam_kind: 'PRACTICE_QUIZ',
      });
      // Fetch full details with questions
      const full = await api.getQuizAttempt(attempt.id);
      setActiveAttempt(full);
      setCurrentQIndex(0);
      setUserAnswers({});
      setSubmittedResult(null);
    } catch (err: any) {
      setErrorMsg(`Quiz generation failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSelectAnswer = (qId: number, answer: string) => {
    setUserAnswers((prev) => ({ ...prev, [qId]: answer }));
    if (activeAttempt) {
      void persistAnswer(activeAttempt.id, qId, answer);
    }
  };

  const handleSubmitQuiz = async () => {
    if (!activeAttempt) return;

    try {
      voice.stopListening();
      voice.stopSpeaking();
      setErrorMsg(null);
      setSubmitting(true);
      const res = await api.submitQuiz(activeAttempt.id, userAnswers);
      const full = await api.getQuizAttempt(res.id);
      setSubmittedResult(full);
      setActiveAttempt(null);
      await loadHistory();
    } catch (err: any) {
      setErrorMsg(`Submission failed: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReviewAttempt = async (attemptId: number) => {
    try {
      setErrorMsg(null);
      setLoading(true);
      const full = await api.getQuizAttempt(attemptId);
      setSubmittedResult(full);
      setActiveAttempt(null);
    } catch (err: any) {
      setErrorMsg(`Could not load attempt: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-7xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Assessment · Adaptive Practice"
          title="Practice Quizzes & Evaluation"
          description="Test your conceptual grasp with automated AI questions, voice dictation, and detailed explanations."
          action={
            <div className="flex flex-wrap items-center gap-2">
              {!activeAttempt && !submittedResult && (
                <StatusPill tone="muted" dot>
                  {history.length} {history.length === 1 ? 'Attempt' : 'Attempts'}
                </StatusPill>
              )}
              {activeAttempt && activeAttempt.questions && (
                <StatusPill tone="focus" dot pulse>
                  Live · {Object.keys(userAnswers).length} / {activeAttempt.questions.length} Answered
                </StatusPill>
              )}
              {submittedResult && (
                <StatusPill tone={submittedResult.percentage >= 60 ? 'good' : 'weak'} dot>
                  Evaluation Ready
                </StatusPill>
              )}
            </div>
          }
        />

        {errorMsg && (
          <div className="p-4 rounded-2xl glass-surface border border-weak/30 bg-weak/10 text-weak text-xs flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <AlertCircle size={16} className="flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="px-2.5 py-1 rounded-lg hover:bg-weak/15 font-semibold transition-colors flex-shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* When NO active quiz & NO submitted result -> Show Generator + Past History */}
        {!activeAttempt && !submittedResult && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 md:gap-6">
            {/* Generator Form */}
            <BentoCard
              variant="hero"
              interactive={false}
              className="lg:col-span-5 xl:col-span-4 p-6 h-fit"
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-20 -right-16 h-48 w-48 rounded-full bg-focus/15 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 h-44 w-44 rounded-full bg-indigo-500/10 blur-3xl"
              />

              <div className="relative z-10 space-y-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="h-10 w-10 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                      <Sparkles size={19} />
                    </div>
                    <div>
                      <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                        AI Generator
                      </p>
                      <h2 className="font-heading font-bold text-base text-ink leading-tight">
                        Generate New Quiz
                      </h2>
                    </div>
                  </div>
                  <StatusPill tone="focus" className="text-[10px] py-0.5 px-2 font-mono uppercase">
                    {difficulty}
                  </StatusPill>
                </div>

                <p className="text-xs text-ink-muted leading-relaxed">
                  AI-crafted questions targeted to your syllabus and preferred difficulty level.
                </p>

                <form onSubmit={handleStartQuiz} className="space-y-4 text-xs">
                  <div>
                    <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                      Subject
                    </label>
                    <select
                      value={selectedSubjectId ?? ''}
                      onChange={(e) => setSelectedSubjectId(e.target.value ? Number(e.target.value) : undefined)}
                      className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3.5 py-2.5 text-ink text-xs transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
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
                      placeholder="e.g. Graph Algorithms, Normalization"
                      value={topicName}
                      onChange={(e) => setTopicName(e.target.value)}
                      className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3.5 py-2.5 text-ink text-xs placeholder:text-ink-muted/60 transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                        Difficulty
                      </label>
                      <select
                        value={difficulty}
                        onChange={(e) => setDifficulty(e.target.value)}
                        className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3 py-2.5 text-ink text-xs transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                      >
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                        Questions Count
                      </label>
                      <select
                        value={numQuestions}
                        onChange={(e) => setNumQuestions(Number(e.target.value))}
                        className="w-full rounded-xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm px-3 py-2.5 text-ink text-xs transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                      >
                        <option value={3}>3 Questions</option>
                        <option value={5}>5 Questions</option>
                        <option value={10}>10 Questions</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] font-mono uppercase tracking-wider text-ink-muted mb-1.5">
                      Question Types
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
                    className="w-full py-2.5 px-4 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/25"
                  >
                    {loading ? (
                      <>
                        <Loader2 size={14} className="animate-spin" />
                        <span>Generating Questions...</span>
                      </>
                    ) : (
                      <>
                        <Play size={14} />
                        <span>Start Practice Quiz</span>
                      </>
                    )}
                  </button>
                </form>
              </div>
            </BentoCard>

            {/* Past Quiz History */}
            <div className="lg:col-span-7 xl:col-span-8 space-y-4">
              <div className="flex items-center justify-between px-1">
                <div className="flex items-center gap-2 text-xs font-semibold text-ink">
                  <History size={15} className="text-focus" />
                  <span className="font-heading text-sm">Past Quiz Attempts</span>
                </div>
                <StatusPill tone="muted" className="font-mono text-[10px]">
                  {history.length}
                </StatusPill>
              </div>

              {history.length === 0 ? (
                <BentoCard
                  variant="subtle"
                  interactive={false}
                  className="p-12 text-center space-y-2"
                >
                  <div className="mx-auto h-10 w-10 rounded-xl bg-surface-muted border border-border flex items-center justify-center text-ink-muted">
                    <History size={18} />
                  </div>
                  <p className="text-xs font-medium text-ink">No quizzes attempted yet</p>
                  <p className="text-xs text-ink-muted">
                    Generate your first practice quiz on the left to start tracking progress.
                  </p>
                </BentoCard>
              ) : (
                <div className="space-y-3">
                  {history.map((att, idx) => {
                    const subj = subjects.find((s) => s.id === att.subject_id);
                    const isPass = att.percentage >= 60;
                    return (
                      <BentoCard
                        key={att.id}
                        delay={Math.min(idx * 0.04, 0.24)}
                        className="p-4 md:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                      >
                        <div className="space-y-1.5 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-heading font-semibold text-sm text-ink truncate">
                              {subj ? subj.name : 'General Quiz'}
                            </span>
                            {att.topic_name && (
                              <StatusPill tone="muted" className="text-[10px] py-0.5 px-2">
                                {att.topic_name}
                              </StatusPill>
                            )}
                          </div>
                          <div className="text-[11px] text-ink-muted font-mono">
                            {att.questions_count} questions · {new Date(att.created_at).toLocaleDateString()}
                          </div>
                        </div>

                        <div className="flex items-center justify-between sm:justify-end gap-3.5 flex-shrink-0">
                          <div className="text-right space-y-0.5">
                            <StatusPill tone={isPass ? 'good' : 'weak'} dot className="font-mono font-bold">
                              <AnimatedNumber value={att.percentage} decimals={0} suffix="%" />
                            </StatusPill>
                            <span className="text-[10px] font-mono text-ink-muted block pr-1">
                              {att.user_marks} / {att.total_marks} marks
                            </span>
                          </div>
                          <button
                            onClick={() => handleReviewAttempt(att.id)}
                            className="px-3.5 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 hover:text-focus text-xs font-semibold text-ink transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                          >
                            Review
                          </button>
                        </div>
                      </BentoCard>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}

        {/* ACTIVE QUIZ SESSION */}
        {activeAttempt && activeAttempt.questions && activeAttempt.questions.length > 0 && (
          <div className="max-w-3xl mx-auto space-y-5">
            {/* Quiz Stepper Header */}
            <div className="glass-surface-strong border rounded-2xl p-4 md:p-5 space-y-3 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="space-y-1">
                  <span className="text-[11px] font-mono uppercase tracking-[0.12em] text-ink-muted block">
                    Question {currentQIndex + 1} of {activeAttempt.questions.length}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-heading font-bold text-sm md:text-base text-ink">
                      {activeAttempt.questions[currentQIndex].topic_name || 'Practice Question'}
                    </span>
                    {(() => {
                      const diff = (activeAttempt.questions[currentQIndex].difficulty || '').toLowerCase();
                      const diffTone = diff === 'easy' ? 'good' : diff === 'hard' ? 'weak' : 'spark';
                      return (
                        <StatusPill tone={diffTone} className="uppercase font-mono text-[10px] py-0.5 px-2">
                          {activeAttempt.questions[currentQIndex].difficulty}
                        </StatusPill>
                      );
                    })()}
                    <StatusPill
                      tone={activeAttempt.grounded ? 'good' : 'muted'}
                      className="font-mono text-[10px] py-0.5 px-2"
                    >
                      {activeAttempt.grounded ? 'Grounded on Notes' : 'AI Subject Knowledge'}
                    </StatusPill>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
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
                          onClick={() => void retryFailedSaves()}
                          className="ml-1 underline font-semibold hover:text-ink"
                        >
                          Retry
                        </button>
                      )}
                    </StatusPill>
                  )}
                  <StatusPill tone="focus" dot>
                    <span className="font-mono font-semibold">
                      {Object.keys(userAnswers).length} / {activeAttempt.questions.length} Answered
                    </span>
                  </StatusPill>
                </div>
              </div>

              <div className="h-1 w-full rounded-full bg-surface-muted overflow-hidden">
                <div
                  className="h-full rounded-full bg-focus transition-all duration-300 ease-out"
                  style={{
                    width: `${((currentQIndex + 1) / activeAttempt.questions.length) * 100}%`,
                  }}
                />
              </div>
            </div>

            {/* Question Card */}
            {(() => {
              const currentQ = activeAttempt.questions[currentQIndex];
              const currentAns = userAnswers[currentQ.id] || '';
              const qTypeUpper = (currentQ.question_type || '').toUpperCase();
              const opts =
                currentQ.options && currentQ.options.length > 0
                  ? currentQ.options
                  : qTypeUpper === 'TRUE_FALSE'
                  ? ['True', 'False']
                  : [];

              return (
                <BentoCard variant="hero" interactive={false} className="p-6 md:p-8">
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute -top-24 -right-20 h-48 w-48 rounded-full bg-focus/10 blur-3xl"
                  />
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute -bottom-24 -left-20 h-44 w-44 rounded-full bg-indigo-500/8 blur-3xl"
                  />

                  <div className="relative z-10 space-y-6">
                    <div className="flex items-start justify-between gap-4">
                      <h3 className="font-heading font-semibold text-base md:text-lg text-ink leading-relaxed flex-1">
                        {currentQ.question_text}
                      </h3>
                      {voice.ttsSupported && (
                        <button
                          type="button"
                          onClick={() => voice.speakMessage(`quiz-q-${currentQ.id}`, currentQ.question_text)}
                          className={`px-3 py-1.5 rounded-xl border text-xs font-semibold flex items-center gap-1.5 flex-shrink-0 transition-all focus:outline-none focus:ring-2 focus:ring-focus/15 ${
                            voice.speakingMessageId === `quiz-q-${currentQ.id}` && voice.isSpeaking
                              ? 'border-weak/40 bg-weak/10 text-weak'
                              : 'glass-surface border-border text-ink-muted hover:border-focus/40 hover:text-focus'
                          }`}
                          title="Read question aloud"
                        >
                          {voice.speakingMessageId === `quiz-q-${currentQ.id}` && voice.isSpeaking ? (
                            <>
                              <Square size={13} />
                              <span>Stop</span>
                            </>
                          ) : (
                            <>
                              <Volume2 size={14} />
                              <span>Read Aloud</span>
                            </>
                          )}
                        </button>
                      )}
                    </div>

                    {/* Options List */}
                    {opts.length > 0 ? (
                      <div className="space-y-2.5">
                        {qTypeUpper === 'MULTI_SELECT' && (
                          <p className="text-[11px] font-mono text-ink-muted">
                            Select all statements that apply.
                          </p>
                        )}
                        {opts.map((opt, oIdx) => {
                          let multiSelected: string[] = [];
                          if (qTypeUpper === 'MULTI_SELECT' && currentAns) {
                            try {
                              const parsed = JSON.parse(currentAns);
                              multiSelected = Array.isArray(parsed) ? parsed.map(String) : [currentAns];
                            } catch {
                              multiSelected = currentAns.split(',').map((s) => s.trim()).filter(Boolean);
                            }
                          }
                          const isSelected =
                            qTypeUpper === 'MULTI_SELECT'
                              ? multiSelected.includes(opt)
                              : currentAns === opt;
                          const handleOptionClick = () => {
                            if (qTypeUpper === 'MULTI_SELECT') {
                              const next = multiSelected.includes(opt)
                                ? multiSelected.filter((x) => x !== opt)
                                : [...multiSelected, opt];
                              handleSelectAnswer(currentQ.id, JSON.stringify(next));
                            } else {
                              handleSelectAnswer(currentQ.id, opt);
                            }
                          };
                          return (
                            <button
                              key={oIdx}
                              type="button"
                              onClick={handleOptionClick}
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
                      <div className="space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <label className="block text-xs font-medium text-ink-muted">
                            Enter your written answer or dictate orally (Viva mode):
                          </label>
                          <button
                            type="button"
                            onClick={voice.toggleListening}
                            disabled={voice.isTranscribing}
                            className={`px-3 py-1.5 rounded-xl border text-[11px] font-semibold flex items-center gap-1.5 transition-all focus:outline-none focus:ring-2 focus:ring-focus/15 disabled:opacity-60 ${
                              voice.isListening
                                ? 'border-weak bg-weak text-white animate-pulse'
                                : 'glass-surface border-border hover:border-focus/40 hover:text-focus text-ink'
                            }`}
                          >
                            {voice.isTranscribing ? (
                              <>
                                <Loader2 size={12} className="animate-spin" />
                                <span>Transcribing...</span>
                              </>
                            ) : voice.isListening ? (
                              <>
                                <MicOff size={12} />
                                <span>Stop Dictation</span>
                              </>
                            ) : (
                              <>
                                <Mic size={12} />
                                <span>Dictate Answer</span>
                              </>
                            )}
                          </button>
                        </div>
                        {voice.voiceNotice && !voice.voiceError && (
                          <p className="text-[11px] text-focus font-medium">{voice.voiceNotice}</p>
                        )}
                        {voice.voiceError && (
                          <p className="text-[11px] text-weak font-medium">{voice.voiceError}</p>
                        )}
                        <textarea
                          rows={4}
                          value={currentAns}
                          onChange={(e) => handleSelectAnswer(currentQ.id, e.target.value)}
                          placeholder="Type your explanation or click Dictate Answer to speak your response..."
                          className="w-full p-4 rounded-2xl border border-border bg-surface/75 dark:bg-canvas/60 backdrop-blur-sm text-xs text-ink font-mono placeholder:text-ink-muted/60 transition-all focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15"
                        />
                      </div>
                    )}

                    {/* Navigation Stepper Buttons */}
                    <div className="flex items-center justify-between pt-5 border-t border-border/80">
                      <button
                        type="button"
                        disabled={currentQIndex === 0}
                        onClick={() => setCurrentQIndex((prev) => prev - 1)}
                        className="px-4 py-2 rounded-xl border border-border glass-surface hover:border-focus/30 hover:bg-surface-muted/60 text-xs font-semibold text-ink flex items-center gap-1.5 transition-all disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-focus/15"
                      >
                        <ChevronLeft size={15} />
                        <span>Previous</span>
                      </button>

                      {currentQIndex < activeAttempt.questions.length - 1 ? (
                        <button
                          type="button"
                          onClick={() => setCurrentQIndex((prev) => prev + 1)}
                          className="px-4 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 hover:text-focus text-xs font-semibold text-ink flex items-center gap-1.5 transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                        >
                          <span>Next</span>
                          <ChevronRight size={15} />
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={submitting}
                          onClick={handleSubmitQuiz}
                          className="px-5 py-2 rounded-xl bg-good text-white text-xs font-semibold hover:bg-good/90 shadow-sm transition-all flex items-center gap-1.5 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-good/25"
                        >
                          <CheckCircle size={15} />
                          <span>{submitting ? 'Submitting...' : 'Submit & Evaluate'}</span>
                        </button>
                      )}
                    </div>
                  </div>
                </BentoCard>
              );
            })()}
          </div>
        )}

        {/* SUBMITTED EVALUATION REVIEW */}
        {submittedResult && (
          <div className="max-w-3xl mx-auto space-y-6">
            {/* Score Hero */}
            <BentoCard variant="hero" interactive={false} className="p-6 md:p-8">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-20 h-56 w-56 rounded-full bg-focus/15 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 h-48 w-48 rounded-full bg-indigo-500/10 blur-3xl"
              />

              <div className="relative z-10 flex flex-col sm:flex-row items-center justify-between gap-6 text-center sm:text-left">
                <div className="flex flex-col sm:flex-row items-center gap-5">
                  <ProgressRing
                    percent={submittedResult.percentage}
                    size={112}
                    strokeWidth={8}
                    label="Score"
                    accentColor={
                      submittedResult.percentage >= 60 ? 'var(--color-good)' : 'var(--color-weak)'
                    }
                  />
                  <div className="space-y-2">
                    <StatusPill
                      tone={submittedResult.percentage >= 60 ? 'good' : 'weak'}
                      dot
                      className="uppercase font-mono text-[10px] tracking-wider"
                    >
                      Evaluation Completed
                    </StatusPill>
                    <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
                      Score Summary
                    </h2>
                    <p className="text-xs text-ink-muted font-mono">
                      {submittedResult.user_marks} of {submittedResult.total_marks} Marks Earned
                    </p>
                  </div>
                </div>

                <button
                  onClick={() => {
                    setSubmittedResult(null);
                    setActiveAttempt(null);
                  }}
                  className="px-5 py-2.5 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover shadow-sm transition-all flex items-center gap-2 flex-shrink-0 focus:outline-none focus:ring-2 focus:ring-focus/25"
                >
                  <RotateCcw size={14} />
                  <span>Practice Another Quiz</span>
                </button>
              </div>
            </BentoCard>

            {/* Questions Review List */}
            <div className="space-y-4">
              <div className="flex items-center justify-between px-1">
                <div className="flex items-center gap-2">
                  <Award size={15} className="text-focus" />
                  <h3 className="font-heading font-bold text-sm text-ink">
                    Detailed Explanations & Rationale
                  </h3>
                </div>
                <StatusPill tone="muted" className="font-mono text-[10px]">
                  {submittedResult.questions?.length || 0} Questions
                </StatusPill>
              </div>

              {submittedResult.questions?.map((q, idx) => {
                const ans = submittedResult.answers?.find((a) => a.question_id === q.id);
                const isCorrect = ans ? ans.is_correct : false;

                return (
                  <BentoCard
                    key={q.id}
                    delay={Math.min(idx * 0.04, 0.24)}
                    interactive={false}
                    className={`p-5 md:p-6 space-y-4 ${
                      isCorrect ? 'border-good/30' : 'border-weak/30'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-2.5">
                        {isCorrect ? (
                          <CheckCircle size={19} className="text-good flex-shrink-0 mt-0.5" />
                        ) : (
                          <XCircle size={19} className="text-weak flex-shrink-0 mt-0.5" />
                        )}
                        <div>
                          <span className="font-mono text-xs font-bold text-ink">Q{idx + 1}: </span>
                          <span className="text-xs md:text-sm text-ink font-medium leading-relaxed">
                            {q.question_text}
                          </span>
                        </div>
                      </div>
                      <StatusPill
                        tone={isCorrect ? 'good' : 'weak'}
                        className="font-mono font-bold text-[11px] flex-shrink-0"
                      >
                        {ans?.score || 0} / {q.max_marks} pts
                      </StatusPill>
                    </div>

                    <div className="text-xs space-y-2 glass-surface border rounded-2xl p-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-ink-muted font-medium">Your Answer:</span>
                        <span className={`font-semibold ${isCorrect ? 'text-good' : 'text-weak'}`}>
                          {ans?.user_answer || '(No answer provided)'}
                        </span>
                      </div>

                      {(q.correct_answer || ans?.model_answer) && (
                        <div className="flex flex-wrap items-start gap-2">
                          <span className="text-ink-muted font-medium flex-shrink-0">
                            Correct / Model Answer:
                          </span>
                          <span className="font-semibold text-ink">
                            {q.correct_answer || ans?.model_answer}
                          </span>
                        </div>
                      )}

                      {(q.explanation || ans?.explanation) && (
                        <div className="pt-2.5 border-t border-border/60 text-ink/90 leading-relaxed">
                          <strong className="text-ink font-medium">Explanation: </strong>
                          {q.explanation || ans?.explanation}
                        </div>
                      )}

                      {ans?.improvement_suggestions && (
                        <div className="pt-2.5 border-t border-border/60 text-ink/90 leading-relaxed">
                          <strong className="text-focus font-medium">Improvement Suggestion: </strong>
                          {ans.improvement_suggestions}
                        </div>
                      )}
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
