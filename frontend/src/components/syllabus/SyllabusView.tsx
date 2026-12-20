import React, { useState, useEffect } from 'react';
import {
  FileText,
  Plus,
  CheckCircle2,
  Circle,
  BookOpen,
  Layers,
  ChevronDown,
  ChevronRight,
  RefreshCw,
  FolderPlus,
} from 'lucide-react';
import { api } from '../../lib/api';
import { Subject, SyllabusTopic } from '../../types';
import { BentoCard, PageHeader, ProgressRing, StatusPill } from '../ui/Primitives';

export const SyllabusView: React.FC = () => {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | null>(null);
  const [subjectDetails, setSubjectDetails] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);

  // Modals & forms
  const [showAddSubject, setShowAddSubject] = useState(false);
  const [newSubjName, setNewSubjName] = useState('');
  const [newSubjCode, setNewSubjCode] = useState('');
  const [newSubjSemester, setNewSubjSemester] = useState('6th Semester');
  const [newSubjDesc, setNewSubjDesc] = useState('');

  const [showAddTopic, setShowAddTopic] = useState(false);
  const [newTopicUnit, setNewTopicUnit] = useState<number>(1);
  const [newTopicName, setNewTopicName] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);

  const loadSubjects = async () => {
    try {
      setLoading(true);
      const subs = await api.getSubjects();
      setSubjects(subs);
      if (subs.length > 0 && selectedSubjectId === null) {
        setSelectedSubjectId(subs[0].id);
      }
    } catch (err) {
      console.error('Failed to load subjects:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSubjects();
  }, []);

  useEffect(() => {
    if (selectedSubjectId) {
      loadSubjectDetails(selectedSubjectId);
    }
  }, [selectedSubjectId]);

  const loadSubjectDetails = async (id: number) => {
    try {
      setLoadingDetails(true);
      const details = await api.getSubject(id);
      setSubjectDetails(details);
    } catch (err) {
      console.error('Failed to load subject details:', err);
    } finally {
      setLoadingDetails(false);
    }
  };

  const handleToggleTopic = async (topicId: number) => {
    if (!selectedSubjectId) return;
    try {
      setErrorMsg(null);
      await api.toggleTopic(selectedSubjectId, topicId);
      await loadSubjectDetails(selectedSubjectId);
      await loadSubjects();
    } catch (err: any) {
      setErrorMsg(`Toggle failed: ${err.message}`);
    }
  };

  const handleSeedCourses = async () => {
    try {
      setErrorMsg(null);
      setSeeding(true);
      const seeded = await api.seedDefaultSubjects();
      setSubjects(seeded);
      if (seeded.length > 0 && selectedSubjectId === null) {
        setSelectedSubjectId(seeded[0].id);
      }
    } catch (err: any) {
      setErrorMsg(`Failed to seed starter courses: ${err.message}`);
    } finally {
      setSeeding(false);
    }
  };

  const handleCreateSubject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSubjName.trim() || !newSubjCode.trim()) return;
    try {
      setErrorMsg(null);
      const created = await api.createSubject({
        name: newSubjName.trim(),
        code: newSubjCode.trim(),
        semester: newSubjSemester,
        description: newSubjDesc.trim() || undefined,
      });
      setShowAddSubject(false);
      setNewSubjName('');
      setNewSubjCode('');
      setNewSubjDesc('');
      await loadSubjects();
      setSelectedSubjectId(created.id);
    } catch (err: any) {
      setErrorMsg(`Failed to add subject: ${err.message}`);
    }
  };

  const handleCreateTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSubjectId || !newTopicName.trim()) return;
    try {
      setErrorMsg(null);
      await api.addTopic(selectedSubjectId, {
        unit_number: Number(newTopicUnit),
        topic_name: newTopicName.trim(),
      });
      setShowAddTopic(false);
      setNewTopicName('');
      await loadSubjectDetails(selectedSubjectId);
      await loadSubjects();
    } catch (err: any) {
      setErrorMsg(`Failed to add topic: ${err.message}`);
    }
  };

  // Group topics by unit
  const topicsByUnit: Record<number, any[]> = {};
  if (subjectDetails?.topics) {
    subjectDetails.topics.forEach((t: any) => {
      const u = t.unit_number || 1;
      if (!topicsByUnit[u]) topicsByUnit[u] = [];
      topicsByUnit[u].push(t);
    });
  }

  const activeSubjectSummary = subjects.find((s) => s.id === selectedSubjectId);
  const totalTopicsCount = subjectDetails?.topics?.length ?? activeSubjectSummary?.topics_count ?? 0;
  const completedTopicsCount = subjectDetails?.topics
    ? subjectDetails.topics.filter((t: any) => t.is_completed).length
    : activeSubjectSummary?.completed_topics ?? 0;
  const activeSubjectProgress =
    totalTopicsCount > 0
      ? Math.round((completedTopicsCount / totalTopicsCount) * 100)
      : activeSubjectSummary?.progress_percentage ?? 0;

  return (
    <div className="flex-1 overflow-y-auto bg-canvas p-5 md:p-8 space-y-6 md:space-y-8">
      {/* Header */}
      <PageHeader
        eyebrow="Curriculum & Mastery"
        title="Syllabus & Course Structure"
        description="Browse units, track mastery completion, and align AI tutoring with your curriculum."
        action={
          <>
            {subjects.length === 0 && (
              <button
                onClick={handleSeedCourses}
                disabled={seeding}
                className="glass-surface border px-3.5 py-2 rounded-xl hover:border-focus/40 text-ink font-semibold text-xs shadow-sm transition-all flex items-center gap-1.5 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/15"
              >
                <RefreshCw size={14} className={seeding ? 'animate-spin text-focus' : ''} />
                <span>{seeding ? 'Loading...' : 'Load Starter Courses'}</span>
              </button>
            )}
            <button
              onClick={() => setShowAddSubject(true)}
              className="px-3.5 py-2 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-all flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/30"
            >
              <FolderPlus size={15} />
              <span>Add Subject</span>
            </button>
          </>
        }
      />

      {errorMsg && (
        <div className="px-4 py-3 rounded-2xl bg-weak/10 border border-weak/25 text-weak text-xs flex items-center justify-between gap-2">
          <span>{errorMsg}</span>
          <button type="button" onClick={() => setErrorMsg(null)} className="font-semibold underline flex-shrink-0">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left: Subjects List */}
        <div className="lg:col-span-1 space-y-3 min-w-0">
          <div className="flex items-center justify-between px-1">
            <span className="text-[11px] font-mono font-medium text-ink-muted uppercase tracking-[0.12em]">
              Registered Subjects
            </span>
            <StatusPill tone="muted" className="font-mono text-[10px] py-0.5 px-2">
              {subjects.length}
            </StatusPill>
          </div>

          <div className="space-y-2.5">
            {subjects.map((s) => {
              const isSelected = s.id === selectedSubjectId;
              return (
                <button
                  key={s.id}
                  onClick={() => setSelectedSubjectId(s.id)}
                  className={`bento-card w-full text-left p-4 rounded-2xl transition-all focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                    isSelected
                      ? 'border-focus/60 ring-1 ring-focus/30 bg-surface/95 dark:bg-surface/85'
                      : 'hover:border-focus/30'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-heading font-bold text-xs text-ink truncate">{s.code}</span>
                    <StatusPill tone={isSelected ? 'focus' : 'muted'} className="font-mono text-[10px] py-0.5 px-2">
                      {s.progress_percentage ?? 0}%
                    </StatusPill>
                  </div>
                  <div className="text-xs font-medium text-ink mt-1.5 truncate">{s.name}</div>
                  <div className="text-[11px] text-ink-muted mt-2 flex items-center justify-between gap-2">
                    <span>{s.topics_count ?? 0} topics</span>
                    <span>{s.completed_topics ?? 0} done</span>
                  </div>
                  {/* Progress bar */}
                  <div className="w-full h-1.5 rounded-full bg-surface-muted border border-border/50 mt-2 overflow-hidden">
                    <div
                      className="h-full bg-focus rounded-full transition-all duration-300"
                      style={{ width: `${s.progress_percentage ?? 0}%` }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Subject Detail & Topics Tree */}
        <div className="lg:col-span-3 space-y-6 min-w-0">
          {subjectDetails ? (
            <BentoCard variant="hero" interactive={false} className="p-5 md:p-7">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-16 h-64 w-64 rounded-full blur-3xl"
                style={{ background: 'radial-gradient(circle, var(--ambient-cyan) 0%, transparent 70%)' }}
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-24 -left-16 h-60 w-60 rounded-full blur-3xl"
                style={{ background: 'radial-gradient(circle, var(--ambient-violet) 0%, transparent 70%)' }}
              />

              <div className="relative z-10 space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border/80 pb-5">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill tone="focus" className="font-mono font-semibold text-[11px]">
                        {subjectDetails.code}
                      </StatusPill>
                      <h2 className="font-heading font-bold text-lg md:text-xl text-ink tracking-tight break-words">
                        {subjectDetails.name}
                      </h2>
                    </div>
                    {subjectDetails.description && (
                      <p className="text-xs text-ink-muted max-w-2xl">{subjectDetails.description}</p>
                    )}
                  </div>

                  <div className="flex items-center gap-3 self-start sm:self-auto flex-shrink-0">
                    <ProgressRing percent={activeSubjectProgress} size={68} strokeWidth={6} label="Done" />
                    <button
                      onClick={() => setShowAddTopic(true)}
                      className="glass-surface border px-3.5 py-2 rounded-xl hover:border-focus/40 text-xs font-semibold text-ink flex items-center gap-1.5 transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                    >
                      <Plus size={14} />
                      <span>Add Topic</span>
                    </button>
                  </div>
                </div>

                {loadingDetails ? (
                  <div className="py-12 text-center text-xs text-ink-muted">Loading topics...</div>
                ) : Object.keys(topicsByUnit).length === 0 ? (
                  <div className="py-12 text-center text-xs text-ink-muted space-y-3">
                    <div className="h-12 w-12 rounded-2xl bg-surface-muted border border-border/80 flex items-center justify-center mx-auto">
                      <Layers size={24} className="text-ink-muted" />
                    </div>
                    <p>No syllabus topics defined yet for this subject.</p>
                    <button
                      onClick={() => setShowAddTopic(true)}
                      className="px-4 py-2 rounded-xl bg-focus text-white text-xs font-semibold hover:bg-focus-hover transition-all inline-block focus:outline-none focus:ring-2 focus:ring-focus/30"
                    >
                      Add First Topic
                    </button>
                  </div>
                ) : (
                  <div className="space-y-5">
                    {Object.entries(topicsByUnit).map(([unit, topics]) => {
                      const doneCount = topics.filter((t) => t.is_completed).length;
                      const allDone = topics.length > 0 && doneCount === topics.length;
                      return (
                        <div
                          key={unit}
                          className="border border-border/80 rounded-2xl overflow-hidden bg-surface-muted/30 dark:bg-canvas/45"
                        >
                          <div className="glass-surface px-4 py-3 border-b border-border/80 flex items-center justify-between gap-2">
                            <span className="font-heading font-semibold text-xs text-ink">
                              Unit {unit}
                            </span>
                            <StatusPill tone={allDone ? 'good' : 'muted'} dot className="font-mono text-[10px] py-0.5">
                              {doneCount} / {topics.length} done
                            </StatusPill>
                          </div>

                          <div className="divide-y divide-border/50">
                            {topics.map((t) => (
                              <div
                                key={t.id}
                                onClick={() => handleToggleTopic(t.id)}
                                className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-surface/75 dark:hover:bg-surface/40 cursor-pointer transition-colors group"
                              >
                                <div className="flex items-center gap-3 min-w-0">
                                  {t.is_completed ? (
                                    <CheckCircle2 size={18} className="text-good flex-shrink-0" />
                                  ) : (
                                    <Circle size={18} className="text-ink-muted/50 group-hover:text-focus flex-shrink-0 transition-colors" />
                                  )}
                                  <span
                                    className={`text-xs font-medium break-words ${
                                      t.is_completed ? 'line-through text-ink-muted' : 'text-ink'
                                    }`}
                                  >
                                    {t.topic_name}
                                  </span>
                                </div>

                                <span className="text-[11px] font-mono text-ink-muted opacity-0 group-hover:opacity-100 transition-opacity hidden sm:inline whitespace-nowrap">
                                  Click to toggle
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </BentoCard>
          ) : (
            <BentoCard interactive={false} className="p-12 text-center text-xs text-ink-muted space-y-2">
              <div className="h-11 w-11 rounded-2xl bg-surface-muted border border-border/80 flex items-center justify-center mx-auto">
                <BookOpen size={20} className="text-ink-muted" />
              </div>
              <p>Select a subject from the left panel to inspect its topics and units.</p>
            </BentoCard>
          )}
        </div>
      </div>

      {/* Add Subject Modal */}
      {showAddSubject && (
        <div className="fixed inset-0 z-50 bg-slate-950/45 dark:bg-black/65 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-surface-strong border rounded-3xl p-6 shadow-2xl max-w-md w-full space-y-5">
            <div className="space-y-0.5">
              <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                New Course
              </p>
              <h3 className="font-heading font-bold text-lg text-ink">Register New Subject</h3>
            </div>
            <form onSubmit={handleCreateSubject} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-medium text-ink mb-1.5">Subject Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Distributed Operating Systems"
                  value={newSubjName}
                  onChange={(e) => setNewSubjName(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink placeholder:text-ink-muted focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-ink mb-1.5">Code *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. CS601"
                    value={newSubjCode}
                    onChange={(e) => setNewSubjCode(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink placeholder:text-ink-muted focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  />
                </div>
                <div>
                  <label className="block font-medium text-ink mb-1.5">Semester</label>
                  <input
                    type="text"
                    value={newSubjSemester}
                    onChange={(e) => setNewSubjSemester(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  />
                </div>
              </div>
              <div>
                <label className="block font-medium text-ink mb-1.5">Description (Optional)</label>
                <textarea
                  rows={2}
                  placeholder="Course overview or prerequisites..."
                  value={newSubjDesc}
                  onChange={(e) => setNewSubjDesc(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink placeholder:text-ink-muted focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddSubject(false)}
                  className="px-3.5 py-2 rounded-xl border border-border text-ink hover:bg-surface-muted transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover transition-all focus:outline-none focus:ring-2 focus:ring-focus/30"
                >
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Topic Modal */}
      {showAddTopic && (
        <div className="fixed inset-0 z-50 bg-slate-950/45 dark:bg-black/65 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-surface-strong border rounded-3xl p-6 shadow-2xl max-w-md w-full space-y-5">
            <div className="space-y-0.5">
              <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                New Unit Entry
              </p>
              <h3 className="font-heading font-bold text-lg text-ink">Add Syllabus Topic</h3>
            </div>
            <form onSubmit={handleCreateTopic} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-medium text-ink mb-1.5">Unit Number</label>
                <input
                  type="number"
                  min="1"
                  max="20"
                  required
                  value={newTopicUnit}
                  onChange={(e) => setNewTopicUnit(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                />
              </div>
              <div>
                <label className="block font-medium text-ink mb-1.5">Topic Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Paxos Consensus Algorithm"
                  value={newTopicName}
                  onChange={(e) => setNewTopicName(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-border bg-surface/85 dark:bg-canvas/75 text-ink placeholder:text-ink-muted focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddTopic(false)}
                  className="px-3.5 py-2 rounded-xl border border-border text-ink hover:bg-surface-muted transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover transition-all focus:outline-none focus:ring-2 focus:ring-focus/30"
                >
                  Add Topic
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
