import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Search,
  Network,
  Sparkles,
  FileText,
  Layers,
  ArrowRight,
  ExternalLink,
  CheckCircle,
} from 'lucide-react';
import { api } from '../../lib/api';
import { DocumentSearchResult, KnowledgeMapData, Subject } from '../../types';
import { BentoCard, PageHeader, ProgressRing, StatusPill } from '../ui/Primitives';

export const KnowledgeView: React.FC = () => {
  const [activeSubTab, setActiveSubTab] = useState<'search' | 'map'>('search');
  const [searchQuery, setSearchQuery] = useState('');
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubject, setSelectedSubject] = useState<number | undefined>(undefined);
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<DocumentSearchResult | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Knowledge map state
  const [knowledgeMap, setKnowledgeMap] = useState<KnowledgeMapData | null>(null);
  const [loadingMap, setLoadingMap] = useState(false);

  useEffect(() => {
    api.getSubjects().then(setSubjects).catch(console.error);
    loadKnowledgeMap();
  }, []);

  const loadKnowledgeMap = async () => {
    try {
      setLoadingMap(true);
      const data = await api.getKnowledgeMap();
      setKnowledgeMap(data);
    } catch (err) {
      console.error('Failed to load knowledge map:', err);
    } finally {
      setLoadingMap(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    try {
      setSearching(true);
      setSearchError(null);
      const res = await api.searchDocuments(searchQuery.trim(), selectedSubject);
      setSearchResult(res);
    } catch (err: any) {
      setSearchError(err.message || 'Semantic search failed.');
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas p-5 md:p-8 space-y-6 md:space-y-8">
      {/* Header */}
      <PageHeader
        eyebrow="Knowledge Engine"
        title="Academic Knowledge Base"
        description="Query dense vector embeddings across all your uploaded course materials with grounded chunk citations."
        action={
          <div className="glass-surface border rounded-2xl p-1 flex items-center gap-1 shadow-sm">
            <button
              onClick={() => setActiveSubTab('search')}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                activeSubTab === 'search'
                  ? 'bg-focus text-white shadow-sm'
                  : 'text-ink-muted hover:text-ink hover:bg-surface-muted/60'
              }`}
            >
              <Search size={14} />
              <span>Semantic Search</span>
            </button>
            <button
              onClick={() => setActiveSubTab('map')}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/20 ${
                activeSubTab === 'map'
                  ? 'bg-focus text-white shadow-sm'
                  : 'text-ink-muted hover:text-ink hover:bg-surface-muted/60'
              }`}
            >
              <Network size={14} />
              <span>Knowledge Map</span>
            </button>
          </div>
        }
      />

      {activeSubTab === 'search' && (
        <div className="space-y-6 max-w-5xl mx-auto">
          {/* Hero Search Card */}
          <BentoCard variant="hero" interactive={false} className="p-5 md:p-6">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -top-24 -left-16 h-60 w-60 rounded-full blur-3xl"
              style={{ background: 'radial-gradient(circle, var(--ambient-cyan) 0%, transparent 70%)' }}
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-24 -right-16 h-56 w-56 rounded-full blur-3xl"
              style={{ background: 'radial-gradient(circle, var(--ambient-violet) 0%, transparent 70%)' }}
            />

            <form onSubmit={handleSearch} className="relative z-10 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="h-8 w-8 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                    <BookOpen size={15} />
                  </div>
                  <div>
                    <span className="font-heading font-semibold text-sm text-ink block leading-tight">
                      Dense Vector Retrieval
                    </span>
                    <span className="text-[11px] text-ink-muted">
                      Grounded excerpts ranked by semantic similarity
                    </span>
                  </div>
                </div>
                <StatusPill tone="focus" dot>
                  <span className="font-mono">{subjects.length} Subjects Indexed</span>
                </StatusPill>
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                <div className="relative flex-1 min-w-0">
                  <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-muted pointer-events-none" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Ask a technical concept (e.g., 'What is Bellman-Ford algorithm complexity?', 'ACID properties')..."
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-border bg-surface/85 dark:bg-canvas/70 text-xs text-ink placeholder:text-ink-muted focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all"
                  />
                </div>

                <select
                  value={selectedSubject ?? ''}
                  onChange={(e) => setSelectedSubject(e.target.value ? Number(e.target.value) : undefined)}
                  className="rounded-xl border border-border bg-surface/85 dark:bg-canvas/70 px-3 py-2.5 text-xs text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/15 transition-all sm:w-48"
                >
                  <option value="">All Subjects</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>

                <button
                  type="submit"
                  disabled={searching || !searchQuery.trim()}
                  className="py-2.5 px-5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-all flex items-center justify-center gap-1.5 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/30 flex-shrink-0"
                >
                  {searching ? (
                    <span>Searching...</span>
                  ) : (
                    <>
                      <Sparkles size={14} />
                      <span>Retrieve</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </BentoCard>

          {searchError && (
            <div className="px-4 py-3 rounded-2xl bg-weak/10 border border-weak/25 text-weak text-xs">
              {searchError}
            </div>
          )}

          {/* Results Display */}
          {searchResult && (
            <div className="space-y-4">
              <div className="glass-surface border rounded-2xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
                <span>
                  Retrieved <strong className="text-ink">{searchResult.total_results} chunks</strong> for "{searchResult.query}"
                </span>
                <StatusPill tone="muted" className="font-mono text-[10px]">
                  User Scope #{searchResult.user_id || 1}
                </StatusPill>
              </div>

              {searchResult.chunks.length === 0 ? (
                <BentoCard interactive={false} className="p-10 text-center space-y-2">
                  <div className="h-11 w-11 rounded-2xl bg-surface-muted border border-border/80 text-ink-muted flex items-center justify-center mx-auto">
                    <Layers size={20} />
                  </div>
                  <p className="text-xs text-ink-muted max-w-md mx-auto">
                    No matching vector chunks found. Try broader keywords or ensure course materials are indexed.
                  </p>
                </BentoCard>
              ) : (
                <div className="space-y-3">
                  {searchResult.chunks.map((chk, idx) => (
                    <BentoCard
                      key={chk.id || idx}
                      delay={Math.min(idx * 0.04, 0.24)}
                      className="p-5 space-y-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="h-8 w-8 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                            <FileText size={15} />
                          </div>
                          <span className="font-semibold text-xs text-ink truncate">{chk.document_name}</span>
                          <StatusPill tone="muted" className="font-mono text-[10px]">
                            Page {chk.page_number}
                          </StatusPill>
                        </div>
                        {chk.similarity_score !== undefined && (
                          <StatusPill tone="focus" dot className="font-mono text-[10px]">
                            {(chk.similarity_score * 100).toFixed(1)}% match
                          </StatusPill>
                        )}
                      </div>

                      <p className="text-xs leading-relaxed text-ink/90 whitespace-pre-wrap font-sans bg-canvas/65 dark:bg-canvas/50 p-3.5 rounded-2xl border border-border/60">
                        {chk.content}
                      </p>
                    </BentoCard>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeSubTab === 'map' && (
        <div className="space-y-6 max-w-5xl mx-auto">
          <BentoCard variant="hero" interactive={false} className="p-5 md:p-7 space-y-6">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -top-24 -right-16 h-64 w-64 rounded-full blur-3xl"
              style={{ background: 'radial-gradient(circle, var(--ambient-cyan) 0%, transparent 70%)' }}
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-28 -left-16 h-64 w-64 rounded-full blur-3xl"
              style={{ background: 'radial-gradient(circle, var(--ambient-violet) 0%, transparent 70%)' }}
            />

            <div className="relative z-10 space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border/80 pb-5">
                <div className="space-y-1">
                  <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
                    Curriculum Topology
                  </p>
                  <h2 className="font-heading font-bold text-lg text-ink tracking-tight">Topic Mastery Graph</h2>
                  <p className="text-xs text-ink-muted">
                    Curriculum hierarchy and current conceptual mastery level
                  </p>
                </div>
                {knowledgeMap?.mastery_percentage !== undefined && (
                  <div className="flex items-center gap-3 self-start sm:self-auto">
                    <ProgressRing
                      percent={knowledgeMap.mastery_percentage}
                      size={78}
                      strokeWidth={6}
                      label="Mastery"
                    />
                  </div>
                )}
              </div>

              {loadingMap ? (
                <div className="py-12 text-center text-xs text-ink-muted">Loading knowledge topology...</div>
              ) : !knowledgeMap || (!knowledgeMap.subjects?.length && !knowledgeMap.nodes?.length) ? (
                <div className="py-12 text-center text-xs text-ink-muted space-y-3">
                  <div className="h-12 w-12 rounded-2xl bg-surface-muted border border-border/80 flex items-center justify-center mx-auto">
                    <Network size={24} className="text-ink-muted" />
                  </div>
                  <p className="max-w-sm mx-auto">
                    Knowledge map will automatically generate as you complete quizzes and syllabus topics.
                  </p>
                </div>
              ) : (
                <div className="space-y-6">
                  {knowledgeMap.subjects && knowledgeMap.subjects.length > 0 ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {knowledgeMap.subjects.map((s, sIdx) => (
                        <BentoCard
                          key={s.id}
                          variant="subtle"
                          delay={Math.min(sIdx * 0.04, 0.2)}
                          className="p-4 md:p-5 space-y-3.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-heading font-semibold text-sm text-ink truncate">{s.name}</span>
                            <StatusPill tone="focus" className="font-mono text-[10px]">
                              {s.mastery}%
                            </StatusPill>
                          </div>
                          <div className="w-full h-2 rounded-full bg-surface-muted border border-border/60 overflow-hidden">
                            <div
                              className="h-full bg-focus rounded-full transition-all duration-500"
                              style={{ width: `${Math.min(100, Math.max(0, s.mastery))}%` }}
                            />
                          </div>
                          {s.topics && s.topics.length > 0 && (
                            <div className="pt-1 flex flex-wrap gap-1.5">
                              {s.topics.map((t, idx) => (
                                <StatusPill
                                  key={idx}
                                  dot
                                  tone={t.mastery >= 70 ? 'good' : t.mastery >= 40 ? 'spark' : 'weak'}
                                  className="text-[11px] max-w-full whitespace-normal text-left"
                                >
                                  <span className="break-words">{t.name}</span>
                                  <span className="font-mono opacity-80 flex-shrink-0">{t.mastery}%</span>
                                </StatusPill>
                              ))}
                            </div>
                          )}
                        </BentoCard>
                      ))}
                    </div>
                  ) : null}

                  {/* Graph nodes preview if returned */}
                  {knowledgeMap.nodes && knowledgeMap.nodes.length > 0 && (
                    <div className="p-4 md:p-5 rounded-2xl border border-border/80 bg-surface-muted/35 backdrop-blur-sm space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-heading font-semibold text-ink">Concept Nodes</span>
                        <StatusPill tone="muted" className="font-mono text-[10px]">
                          {knowledgeMap.nodes.length} nodes
                        </StatusPill>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {knowledgeMap.nodes.map((node) => (
                          <div
                            key={node.id}
                            className="px-3 py-1.5 rounded-xl border border-border/80 bg-surface/85 dark:bg-surface/65 text-xs flex items-center gap-2 shadow-sm transition-colors hover:border-focus/35"
                          >
                            <span className="font-medium text-ink">{node.name}</span>
                            <span className="text-[10px] font-mono text-focus font-medium">
                              {(node.mastery * 100).toFixed(0)}%
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </BentoCard>
        </div>
      )}
    </div>
  );
};
