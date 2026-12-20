import React, { useState, useEffect } from 'react';
import {
  Brain,
  Plus,
  Trash2,
  ShieldCheck,
  Sparkles,
  Tag,
  RefreshCw,
  X,
} from 'lucide-react';
import { api } from '../../lib/api';
import { MemoryItem } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  StatusPill,
} from '../ui/Primitives';

const getMemoryTypeTone = (type: string): 'focus' | 'spark' | 'good' | 'weak' | 'muted' => {
  switch (type) {
    case 'LEARNING_STYLE':
      return 'focus';
    case 'PREFERENCE':
      return 'spark';
    case 'ACADEMIC_GOAL':
      return 'good';
    case 'WEAK_TOPIC':
      return 'weak';
    default:
      return 'muted';
  }
};

export const MemoryView: React.FC = () => {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterType, setFilterType] = useState<string>('');

  // Add memory modal/form
  const [showAddModal, setShowAddModal] = useState(false);
  const [newKey, setNewKey] = useState('');
  const [newValue, setNewValue] = useState('');
  const [newType, setNewType] = useState('LEARNING_STYLE');
  const [newImportance, setNewImportance] = useState(3);
  const [saving, setSaving] = useState(false);

  const loadMemories = async () => {
    try {
      setLoading(true);
      const data = await api.getMemories(filterType || undefined);
      setMemories(data);
    } catch (err) {
      console.error('Failed to load memories:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMemories();
  }, [filterType]);

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKey.trim() || !newValue.trim()) return;

    try {
      setSaving(true);
      await api.addMemory({
        key: newKey.trim(),
        value: newValue.trim(),
        memory_type: newType,
        importance: newImportance,
        confidence: 1.0,
      });
      setShowAddModal(false);
      setNewKey('');
      setNewValue('');
      await loadMemories();
    } catch (err: any) {
      alert(`Failed to save memory: ${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteMemory = async (id: number) => {
    if (!window.confirm('Delete this personalization memory fact?')) return;
    try {
      await api.deleteMemory(id);
      await loadMemories();
    } catch (err: any) {
      alert(`Delete failed: ${err.message}`);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Long-Term Context"
          title="Personalization & Long-Term Memory"
          description="Persisted learning style tendencies, strengths, and pedagogical preferences guiding the AI Tutor."
          action={
            <>
              <button
                type="button"
                onClick={loadMemories}
                disabled={loading}
                className="px-3.5 py-2.5 rounded-xl glass-surface border text-ink text-xs font-semibold hover:border-focus/40 transition-colors flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/25 disabled:opacity-50"
              >
                <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
                <span>Refresh</span>
              </button>
              <button
                type="button"
                onClick={() => setShowAddModal(true)}
                className="px-4 py-2.5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                <Plus size={14} />
                <span>Add Memory Fact</span>
              </button>
            </>
          }
        />

        {/* Top Bento Row: Privacy Hero + Live Summary */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <BentoCard
            variant="hero"
            interactive={false}
            className="lg:col-span-2 p-5 md:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
          >
            <div
              className="pointer-events-none absolute -top-16 -right-12 h-44 w-44 rounded-full blur-3xl opacity-80"
              style={{ background: 'var(--ambient-cyan)' }}
            />
            <div
              className="pointer-events-none absolute -bottom-20 left-8 h-36 w-36 rounded-full blur-3xl opacity-60"
              style={{ background: 'var(--ambient-violet)' }}
            />
            <div className="relative flex items-start sm:items-center gap-3.5 min-w-0">
              <div className="h-10 w-10 rounded-xl bg-good/10 border border-good/20 text-good flex items-center justify-center flex-shrink-0">
                <ShieldCheck size={20} />
              </div>
              <div className="min-w-0 space-y-0.5">
                <span className="font-heading font-semibold text-sm text-ink block">
                  Privacy &amp; Secret Filter Active
                </span>
                <span className="text-xs text-ink-muted block leading-relaxed">
                  Credentials, API keys, and sensitive tokens are automatically masked and never persisted into long-term memory.
                </span>
              </div>
            </div>
            <div className="relative flex-shrink-0">
              <StatusPill tone="good" dot pulse>
                Filter Active
              </StatusPill>
            </div>
          </BentoCard>

          <BentoCard
            delay={0.05}
            interactive={false}
            className="p-5 md:p-6 flex flex-col justify-between gap-3"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-mono uppercase tracking-[0.12em] text-ink-muted font-medium">
                Stored Facts
              </span>
              <Brain size={16} className="text-focus" />
            </div>
            <div className="flex items-end justify-between gap-3">
              <span className="font-heading font-bold text-3xl text-ink leading-none tracking-tight">
                <AnimatedNumber value={memories.length} decimals={0} />
              </span>
              <StatusPill tone={filterType ? getMemoryTypeTone(filterType) : 'muted'}>
                {filterType ? filterType.replace(/_/g, ' ') : 'All Types'}
              </StatusPill>
            </div>
          </BentoCard>
        </div>

        {/* Filter Bar & Memory Grid */}
        <div className="space-y-4">
          <div className="glass-surface border rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <Tag size={14} className="text-focus flex-shrink-0" />
              <label htmlFor="memory-type-filter" className="text-xs font-medium text-ink-muted">
                Type:
              </label>
              <select
                id="memory-type-filter"
                value={filterType}
                onChange={(e) => setFilterType(e.target.value)}
                className="rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 px-3 py-1.5 text-xs text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors"
              >
                <option value="">All Memory Types ({memories.length})</option>
                <option value="LEARNING_STYLE">Learning Style</option>
                <option value="PREFERENCE">Preference</option>
                <option value="ACADEMIC_GOAL">Academic Goal</option>
                <option value="WEAK_TOPIC">Weak Topic</option>
              </select>
            </div>

            <span className="text-[11px] font-mono text-ink-muted">
              {memories.length} {memories.length === 1 ? 'record' : 'records'}
            </span>
          </div>

          {loading ? (
            <BentoCard interactive={false} className="p-16 text-center space-y-3">
              <RefreshCw size={20} className="mx-auto text-focus animate-spin" />
              <p className="text-xs text-ink-muted">Loading memory items...</p>
            </BentoCard>
          ) : memories.length === 0 ? (
            <BentoCard interactive={false} className="p-12 text-center space-y-3">
              <div className="h-12 w-12 rounded-2xl bg-surface-muted/80 border border-border mx-auto flex items-center justify-center text-ink-muted">
                <Brain size={24} />
              </div>
              <p className="text-xs text-ink-muted max-w-md mx-auto leading-relaxed">
                No memory items found. Add explicit preferences or chat with the tutor to form memories.
              </p>
              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => setShowAddModal(true)}
                  className="px-4 py-2 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover transition-colors inline-flex items-center gap-1.5 focus:outline-none focus:ring-2 focus:ring-focus/40"
                >
                  <Plus size={14} />
                  <span>Add Memory Fact</span>
                </button>
              </div>
            </BentoCard>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {memories.map((mem, idx) => {
                const importance = mem.importance || 1;
                const confidencePct = Math.max(0, Math.min(100, Math.round(mem.confidence * 100)));
                return (
                  <BentoCard
                    key={mem.id}
                    delay={Math.min(idx * 0.04, 0.28)}
                    className="p-5 flex flex-col justify-between gap-4 min-w-0"
                  >
                    <div className="space-y-3 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <StatusPill
                          tone={getMemoryTypeTone(mem.memory_type)}
                          className="font-mono uppercase tracking-wider text-[10px] py-0.5 px-2.5"
                        >
                          {mem.memory_type}
                        </StatusPill>
                        <button
                          type="button"
                          onClick={() => handleDeleteMemory(mem.id)}
                          className="text-ink-muted hover:text-weak hover:bg-weak/10 p-1.5 rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-weak/30 flex-shrink-0"
                          title="Delete memory fact"
                          aria-label={`Delete ${mem.key}`}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                      <h3 className="font-heading font-semibold text-sm text-ink break-words">
                        {mem.key}
                      </h3>
                      <p className="text-xs text-ink-muted leading-relaxed glass-surface border p-3.5 rounded-xl break-words">
                        {mem.value}
                      </p>
                    </div>

                    <div className="flex items-center justify-between gap-3 text-[11px] font-mono text-ink-muted pt-3 border-t border-border/60">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="whitespace-nowrap">Confidence: {confidencePct}%</span>
                        <span className="hidden sm:inline-block h-1.5 w-14 rounded-full bg-surface-muted overflow-hidden flex-shrink-0">
                          <span
                            className="block h-full rounded-full bg-focus"
                            style={{ width: `${confidencePct}%` }}
                          />
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5 whitespace-nowrap">
                        <span>Importance: {importance} / 5</span>
                        <span className="hidden sm:inline-flex items-center gap-0.5" aria-hidden="true">
                          {[1, 2, 3, 4, 5].map((level) => (
                            <span
                              key={level}
                              className={`h-1.5 w-1.5 rounded-full ${
                                level <= importance ? 'bg-focus' : 'bg-border'
                              }`}
                            />
                          ))}
                        </span>
                      </div>
                    </div>
                  </BentoCard>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Add Memory Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-ink/35 dark:bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="relative overflow-hidden glass-surface-strong border rounded-3xl p-6 shadow-2xl max-w-md w-full space-y-5">
            <div
              className="pointer-events-none absolute -top-16 -right-12 h-36 w-36 rounded-full blur-3xl opacity-75"
              style={{ background: 'var(--ambient-cyan)' }}
            />
            <div
              className="pointer-events-none absolute -bottom-16 -left-10 h-32 w-32 rounded-full blur-3xl opacity-60"
              style={{ background: 'var(--ambient-violet)' }}
            />

            <div className="relative flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                  <Sparkles size={17} />
                </div>
                <div>
                  <h3 className="font-heading font-bold text-base text-ink leading-tight">
                    Add Custom Memory Fact
                  </h3>
                  <p className="text-[11px] font-mono uppercase tracking-wider text-ink-muted">
                    Explicit Context
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors focus:outline-none focus:ring-2 focus:ring-focus/25"
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleAddMemory} className="relative space-y-3.5 text-xs">
              <div>
                <label className="block font-medium text-ink mb-1.5">
                  Concept / Attribute Key *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Preferred explanation style, Math background"
                  value={newKey}
                  onChange={(e) => setNewKey(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/75 dark:bg-canvas/70 text-ink placeholder:text-ink-muted/80 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors"
                />
              </div>

              <div>
                <label className="block font-medium text-ink mb-1.5">
                  Memory Value / Fact *
                </label>
                <textarea
                  rows={3}
                  required
                  placeholder="e.g. Prefers real-world analogy and step-by-step mathematical proofs before code implementations."
                  value={newValue}
                  onChange={(e) => setNewValue(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/75 dark:bg-canvas/70 text-ink placeholder:text-ink-muted/80 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 leading-relaxed transition-colors"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-ink mb-1.5">Type</label>
                  <select
                    value={newType}
                    onChange={(e) => setNewType(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-xl border border-border bg-surface/75 dark:bg-canvas/70 text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors"
                  >
                    <option value="LEARNING_STYLE">Learning Style</option>
                    <option value="PREFERENCE">Preference</option>
                    <option value="ACADEMIC_GOAL">Academic Goal</option>
                    <option value="WEAK_TOPIC">Weak Topic</option>
                  </select>
                </div>

                <div>
                  <label className="block font-medium text-ink mb-1.5">Importance (1-5)</label>
                  <input
                    type="number"
                    min="1"
                    max="5"
                    value={newImportance}
                    onChange={(e) => setNewImportance(Number(e.target.value))}
                    className="w-full px-3 py-2.5 rounded-xl border border-border bg-surface/75 dark:bg-canvas/70 text-ink focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors"
                  />
                </div>
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 rounded-xl border border-border glass-surface text-ink font-medium hover:bg-surface-muted transition-colors focus:outline-none focus:ring-2 focus:ring-focus/25"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-focus/40"
                >
                  {saving ? 'Saving...' : 'Save Memory'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
