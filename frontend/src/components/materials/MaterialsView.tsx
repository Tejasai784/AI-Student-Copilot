import React, { useState, useEffect, useRef } from 'react';
import {
  UploadCloud,
  FileText,
  Trash2,
  CheckCircle,
  Clock,
  AlertCircle,
  Layers,
  Search,
  Filter,
  RefreshCw,
  Eye,
  FileCheck,
} from 'lucide-react';
import { api } from '../../lib/api';
import { DocumentItem, DocumentChunkItem, Subject } from '../../types';
import { AnimatedNumber, BentoCard, PageHeader, StatusPill } from '../ui/Primitives';

export const MaterialsView: React.FC = () => {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubject, setSelectedSubject] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [selectedDocChunks, setSelectedDocChunks] = useState<{ doc: DocumentItem; chunks: DocumentChunkItem[] } | null>(null);
  const [loadingChunks, setLoadingChunks] = useState(false);

  // Form state
  const [uploadMode, setUploadMode] = useState<'file' | 'text'>('file');
  const [targetSubjectId, setTargetSubjectId] = useState<number | ''>('');
  const [docType, setDocType] = useState('Lecture Notes');
  const [unitNumber, setUnitNumber] = useState<number | ''>('');
  const [topicName, setTopicName] = useState('');
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [seedingSubjects, setSeedingSubjects] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [docs, subs] = await Promise.all([
        api.getDocuments(selectedSubject),
        api.getSubjects(),
      ]);
      setDocuments(docs);
      setSubjects(subs);
      if (subs.length > 0 && targetSubjectId === '') {
        setTargetSubjectId(subs[0].id);
      }
    } catch (err: any) {
      console.error('Failed to load materials data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedSubject]);

  const handleSeedCourses = async () => {
    try {
      setSeedingSubjects(true);
      setUploadError(null);
      const seeded = await api.seedDefaultSubjects();
      setSubjects(seeded);
      if (seeded.length > 0) setTargetSubjectId(seeded[0].id);
      setUploadSuccess('Starter courses added! You can now upload or paste study notes.');
    } catch (err: any) {
      setUploadError(err.message || 'Could not seed starter courses.');
    } finally {
      setSeedingSubjects(false);
    }
  };

  const handleFileUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setUploadError(null);
    setUploadSuccess(null);

    if (uploadMode === 'text') {
      if (!noteTitle.trim() || noteContent.trim().length < 20) {
        setUploadError('Enter a note title and at least 20 characters of study content.');
        return;
      }
      try {
        setUploading(true);
        const doc = await api.uploadTextNote({
          title: noteTitle.trim(),
          content: noteContent.trim(),
          subject_id: targetSubjectId ? Number(targetSubjectId) : undefined,
          unit_number: unitNumber ? Number(unitNumber) : undefined,
          topic_name: topicName.trim() || undefined,
          document_type: docType,
        });
        setUploadSuccess(`"${doc.filename}" saved and indexed into RAG vector search!`);
        setNoteTitle('');
        setNoteContent('');
        setTopicName('');
        setUnitNumber('');
        await loadData();
      } catch (err: any) {
        setUploadError(err.message || 'Failed to save study note.');
      } finally {
        setUploading(false);
      }
      return;
    }

    const files = fileInputRef.current?.files;
    if (!files || files.length === 0) {
      setUploadError('Please choose a file to upload.');
      return;
    }

    const file = files[0];
    const formData = new FormData();
    formData.append('file', file);
    if (targetSubjectId) formData.append('subject_id', String(targetSubjectId));
    formData.append('document_type', docType);
    if (unitNumber) formData.append('unit_number', String(unitNumber));
    if (topicName.trim()) formData.append('topic_name', topicName.trim());

    try {
      setUploading(true);
      await api.uploadDocument(formData);
      setUploadSuccess(`"${file.name}" uploaded and indexed successfully.`);
      if (fileInputRef.current) fileInputRef.current.value = '';
      setTopicName('');
      setUnitNumber('');
      await loadData();
    } catch (err: any) {
      setUploadError(err.message || 'File upload failed. Ensure file is valid PDF/DOCX/TXT/MD under 25MB.');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (docId: number, name: string) => {
    if (!window.confirm(`Are you sure you want to delete "${name}"? This removes all vector chunks and search embeddings.`)) {
      return;
    }
    try {
      await api.deleteDocument(docId);
      if (selectedDocChunks?.doc.id === docId) {
        setSelectedDocChunks(null);
      }
      await loadData();
    } catch (err: any) {
      alert(`Delete failed: ${err.message}`);
    }
  };

  const handleInspectChunks = async (doc: DocumentItem) => {
    try {
      setLoadingChunks(true);
      const chunks = await api.getDocumentChunks(doc.id);
      setSelectedDocChunks({ doc, chunks });
    } catch (err: any) {
      alert(`Could not load chunks: ${err.message}`);
    } finally {
      setLoadingChunks(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'READY':
        return (
          <StatusPill tone="good">
            <CheckCircle size={11} />
            <span>Ready / Indexed</span>
          </StatusPill>
        );
      case 'PROCESSING':
      case 'INDEXING':
      case 'UPLOADING':
        return (
          <StatusPill tone="spark">
            <RefreshCw size={11} className="animate-spin" />
            <span>{status}</span>
          </StatusPill>
        );
      case 'FAILED':
        return (
          <StatusPill tone="weak">
            <AlertCircle size={11} />
            <span>Failed</span>
          </StatusPill>
        );
      default:
        return (
          <StatusPill tone="muted">
            <Clock size={11} />
            <span>{status}</span>
          </StatusPill>
        );
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas p-5 md:p-8 space-y-6 md:space-y-8">
      {/* Header */}
      <PageHeader
        eyebrow="Library & Indexing"
        title="Course Materials & Library"
        description="Upload syllabi, notes, textbooks, and past papers. Automatically chunked and indexed into the RAG vector store."
        action={
          <button
            onClick={loadData}
            className="glass-surface border px-3.5 py-2 rounded-xl hover:border-focus/40 text-ink transition-all flex items-center gap-2 text-xs font-semibold shadow-sm focus:outline-none focus:ring-2 focus:ring-focus/15"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin text-focus' : ''} />
            <span>Refresh</span>
          </button>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Upload Form Hero Card */}
        <BentoCard variant="hero" interactive={false} className="lg:col-span-4 p-5 md:p-6 h-fit">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-24 -left-20 h-56 w-56 rounded-full blur-3xl"
            style={{ background: 'radial-gradient(circle, var(--ambient-cyan) 0%, transparent 70%)' }}
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-24 -right-16 h-56 w-56 rounded-full blur-3xl"
            style={{ background: 'radial-gradient(circle, var(--ambient-violet) 0%, transparent 70%)' }}
          />

          <div className="relative z-10 space-y-5">
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                <UploadCloud size={19} />
              </div>
              <div className="min-w-0">
                <h2 className="font-heading font-bold text-base text-ink leading-tight">Upload Academic Material</h2>
                <p className="text-[11px] text-ink-muted mt-0.5">Upload files (PDF, DOCX, TXT, MD) or paste notes directly</p>
              </div>
            </div>

            {/* Mode Tabs */}
            <div className="glass-surface border grid grid-cols-2 gap-1 p-1 rounded-xl text-xs">
              <button
                type="button"
                onClick={() => setUploadMode('file')}
                className={`py-1.5 rounded-lg font-semibold transition-all focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                  uploadMode === 'file'
                    ? 'bg-focus text-white shadow-sm'
                    : 'text-ink-muted hover:text-ink hover:bg-surface-muted/60'
                }`}
              >
                Upload File
              </button>
              <button
                type="button"
                onClick={() => setUploadMode('text')}
                className={`py-1.5 rounded-lg font-semibold transition-all focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                  uploadMode === 'text'
                    ? 'bg-focus text-white shadow-sm'
                    : 'text-ink-muted hover:text-ink hover:bg-surface-muted/60'
                }`}
              >
                Paste Study Notes
              </button>
            </div>

            {subjects.length === 0 && (
              <div className="p-3.5 rounded-2xl bg-focus/5 border border-focus/20 text-xs space-y-2.5">
                <p className="text-ink-muted">
                  No subjects created yet. Uploads will auto-create <strong className="text-ink">General Studies</strong>, or load starter courses:
                </p>
                <button
                  type="button"
                  onClick={handleSeedCourses}
                  disabled={seedingSubjects}
                  className="w-full py-2 px-3 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover disabled:opacity-50 transition-all focus:outline-none focus:ring-2 focus:ring-focus/30"
                >
                  {seedingSubjects ? 'Loading Starter Courses...' : 'Load Starter Courses (Python, DSA, DBMS)'}
                </button>
              </div>
            )}

            {uploadError && (
              <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs flex items-start gap-2">
                <AlertCircle size={15} className="flex-shrink-0 mt-0.5" />
                <span>{uploadError}</span>
              </div>
            )}

            {uploadSuccess && (
              <div className="p-3 rounded-xl bg-good/10 border border-good/25 text-good text-xs flex items-start gap-2">
                <CheckCircle size={15} className="flex-shrink-0 mt-0.5" />
                <span>{uploadSuccess}</span>
              </div>
            )}

            <form onSubmit={handleFileUpload} className="space-y-4 text-xs">
              {uploadMode === 'file' ? (
                <div>
                  <label className="block font-medium text-ink mb-1.5">File Document *</label>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.docx,.txt,.md,.csv,.json"
                    className="w-full text-xs text-ink file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-surface-muted file:text-ink hover:file:bg-border cursor-pointer border border-border rounded-xl p-1.5 bg-surface/80 dark:bg-canvas/70 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  />
                </div>
              ) : (
                <>
                  <div>
                    <label className="block font-medium text-ink mb-1.5">Note Title *</label>
                    <input
                      type="text"
                      placeholder="e.g. Python Decorators & Generators"
                      value={noteTitle}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink placeholder:text-ink-muted text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-ink mb-1.5">Study Content *</label>
                    <textarea
                      rows={5}
                      placeholder="Paste lecture notes, definitions, or exam formulas here..."
                      value={noteContent}
                      onChange={(e) => setNoteContent(e.target.value)}
                      className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink placeholder:text-ink-muted text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="block font-medium text-ink mb-1.5">Subject</label>
                <select
                  value={targetSubjectId}
                  onChange={(e) => setTargetSubjectId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                >
                  <option value="">General Studies (Auto-assign)</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.code})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-ink mb-1.5">Document Type</label>
                  <select
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  >
                    <option value="Lecture Notes">Lecture Notes</option>
                    <option value="Syllabus">Syllabus</option>
                    <option value="Textbook Chapter">Textbook Chapter</option>
                    <option value="Past Exam">Past Exam</option>
                    <option value="Reference">Reference</option>
                  </select>
                </div>

                <div>
                  <label className="block font-medium text-ink mb-1.5">Unit (Optional)</label>
                  <input
                    type="number"
                    min="1"
                    max="20"
                    placeholder="e.g. 1"
                    value={unitNumber}
                    onChange={(e) => setUnitNumber(e.target.value ? Number(e.target.value) : '')}
                    className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink placeholder:text-ink-muted text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  />
                </div>
              </div>

              <div>
                <label className="block font-medium text-ink mb-1.5">Topic Focus (Optional)</label>
                <input
                  type="text"
                  placeholder="e.g. Dynamic Programming, Normalization"
                  value={topicName}
                  onChange={(e) => setTopicName(e.target.value)}
                  className="w-full rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-2 text-ink placeholder:text-ink-muted text-xs focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                />
              </div>

              <button
                type="submit"
                disabled={uploading}
                className="w-full py-2.5 px-4 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/30"
              >
                {uploading ? (
                  <>
                    <RefreshCw size={14} className="animate-spin" />
                    <span>Processing & Indexing...</span>
                  </>
                ) : (
                  <>
                    <UploadCloud size={15} />
                    <span>Upload & Embed</span>
                  </>
                )}
              </button>
            </form>
          </div>
        </BentoCard>

        {/* Documents Table / List */}
        <div className="lg:col-span-8 space-y-4 min-w-0">
          <div className="glass-surface border rounded-2xl px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <Filter size={14} className="text-focus" />
              <span className="text-xs font-semibold text-ink">Filter by Subject:</span>
              <select
                value={selectedSubject ?? ''}
                onChange={(e) => setSelectedSubject(e.target.value ? Number(e.target.value) : undefined)}
                className="rounded-xl border border-border bg-surface/85 dark:bg-canvas/70 px-3 py-1.5 text-xs text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
              >
                <option value="">All Subjects ({documents.length})</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-2 text-xs text-ink-muted">
              <span>Vector Chunks:</span>
              <StatusPill tone="focus" dot className="font-mono text-[11px]">
                <AnimatedNumber value={documents.reduce((acc, d) => acc + (d.total_chunks || d.chunks || 0), 0)} />
              </StatusPill>
            </div>
          </div>

          {documents.length === 0 ? (
            <BentoCard interactive={false} className="p-12 text-center space-y-3">
              <div className="h-12 w-12 rounded-2xl bg-surface-muted border border-border/80 text-ink-muted flex items-center justify-center mx-auto">
                <FileText size={22} />
              </div>
              <h3 className="font-heading font-semibold text-base text-ink">No course materials uploaded yet</h3>
              <p className="text-xs text-ink-muted max-w-sm mx-auto">
                Upload your course syllabus or lecture notes to enable AI tutor citations and deep knowledge retrieval.
              </p>
            </BentoCard>
          ) : (
            <BentoCard interactive={false} className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-border/80 bg-surface-muted/45 text-[11px] font-mono uppercase tracking-wider text-ink-muted">
                      <th className="py-3 px-4 font-medium">Document</th>
                      <th className="py-3 px-4 font-medium">Subject</th>
                      <th className="py-3 px-4 font-medium">Status</th>
                      <th className="py-3 px-4 font-medium text-center">Pages / Chunks</th>
                      <th className="py-3 px-4 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {documents.map((doc) => {
                      const subj = subjects.find((s) => s.id === doc.subject_id);
                      return (
                        <tr key={doc.id} className="hover:bg-surface-muted/35 transition-colors">
                          <td className="py-3.5 px-4">
                            <div className="flex items-center gap-2.5 min-w-0">
                              <div className="h-8 w-8 rounded-lg bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                                <FileText size={15} />
                              </div>
                              <div className="truncate max-w-[180px] sm:max-w-xs min-w-0">
                                <span className="font-semibold text-ink block truncate" title={doc.filename}>
                                  {doc.filename}
                                </span>
                                <span className="text-[11px] text-ink-muted">
                                  {doc.document_type || 'Document'} • {doc.size_kb ? `${doc.size_kb} KB` : 'Indexed'}
                                </span>
                              </div>
                            </div>
                          </td>
                          <td className="py-3.5 px-4">
                            <StatusPill tone="muted" className="text-[11px]">
                              {subj ? subj.name : `Subject #${doc.subject_id}`}
                            </StatusPill>
                          </td>
                          <td className="py-3.5 px-4">{getStatusBadge(doc.status)}</td>
                          <td className="py-3.5 px-4 text-center font-mono text-[11px] text-ink whitespace-nowrap">
                            {doc.total_pages || doc.pages || 1}p / {doc.total_chunks || doc.chunks || 0}c
                          </td>
                          <td className="py-3.5 px-4 text-right">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => handleInspectChunks(doc)}
                                title="Inspect Vector Chunks"
                                className="p-1.5 rounded-xl border border-border/80 bg-surface/65 hover:bg-surface-muted hover:border-focus/35 text-ink transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                              >
                                <Layers size={14} />
                              </button>
                              <button
                                onClick={() => handleDelete(doc.id, doc.filename)}
                                title="Delete Document & Chunks"
                                className="p-1.5 rounded-xl border border-border/80 bg-surface/65 hover:bg-weak/10 hover:border-weak/30 hover:text-weak text-ink-muted transition-all focus:outline-none focus:ring-2 focus:ring-weak/20"
                              >
                                <Trash2 size={14} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </BentoCard>
          )}

          {/* Panel for Inspected Chunks */}
          {selectedDocChunks && (
            <div className="glass-surface-strong border border-focus/30 rounded-3xl p-5 md:p-6 shadow-xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/80 pb-3.5">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="h-8 w-8 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                    <Layers size={15} />
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-heading font-bold text-sm text-ink truncate">
                      Vector Store Chunks: {selectedDocChunks.doc.filename}
                    </h3>
                  </div>
                  <StatusPill tone="focus" className="font-mono text-[10px]">
                    {selectedDocChunks.chunks.length} chunks
                  </StatusPill>
                </div>
                <button
                  onClick={() => setSelectedDocChunks(null)}
                  className="text-xs text-ink-muted hover:text-ink font-semibold px-3 py-1.5 rounded-xl border border-border/80 bg-surface/70 hover:bg-surface-muted transition-all focus:outline-none focus:ring-2 focus:ring-focus/15"
                >
                  Close
                </button>
              </div>

              {loadingChunks ? (
                <div className="py-8 text-center text-xs text-ink-muted">Loading chunks...</div>
              ) : selectedDocChunks.chunks.length === 0 ? (
                <div className="py-6 text-center text-xs text-ink-muted">No chunks found for this document.</div>
              ) : (
                <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
                  {selectedDocChunks.chunks.map((chk) => (
                    <div
                      key={chk.id}
                      className="p-3.5 rounded-2xl border border-border/80 bg-surface-muted/35 dark:bg-canvas/55 text-xs space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted font-mono">
                        <span>Chunk #{chk.chunk_index + 1} (Page {chk.page_number})</span>
                        {chk.token_count && (
                          <StatusPill tone="muted" className="font-mono text-[10px] py-0.5">
                            ~{chk.token_count} tokens
                          </StatusPill>
                        )}
                      </div>
                      <p className="text-ink text-[12px] leading-relaxed whitespace-pre-wrap font-sans bg-surface/70 dark:bg-surface/40 p-3 rounded-xl border border-border/50">
                        {chk.content}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
