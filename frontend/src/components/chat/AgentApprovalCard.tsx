import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  Calculator,
  Calendar,
  CheckCircle2,
  Clock,
  Code2,
  Cpu,
  Edit3,
  ExternalLink,
  Loader2,
  ShieldCheck,
  Sparkles,
  Swords,
  Wrench,
  XCircle,
} from 'lucide-react';
import { api } from '../../lib/api';
import { AgentPlanPreview, AgentTimelineEvent, AgentToolCallSummary } from '../../types';

const LIFECYCLE_ORDER = [
  'RECEIVED',
  'CLASSIFYING',
  'CONTEXT_LOADING',
  'PLANNING',
  'VALIDATING',
  'AWAITING_APPROVAL',
  'TOOL_EXECUTION',
  'VERIFYING',
  'COMPLETED',
];

interface AgentApprovalCardProps {
  runId?: number;
  lifecycleState?: string;
  approvalId?: number;
  approvalRequired?: boolean;
  approvalSummary?: string;
  affectedUtilities?: string[];
  preview?: AgentPlanPreview;
  verification?: Record<string, any>;
  toolCalls?: AgentToolCallSummary[];
  timeline?: AgentTimelineEvent[];
  onNavigate?: (tab: string) => void;
  onStatusUpdated?: () => void;
}

export const AgentApprovalCard: React.FC<AgentApprovalCardProps> = ({
  runId,
  lifecycleState: initialLifecycleState,
  approvalId,
  approvalRequired,
  approvalSummary,
  affectedUtilities: initialUtilities,
  preview: initialPreview,
  verification: initialVerification,
  toolCalls = [],
  timeline = [],
  onNavigate,
  onStatusUpdated,
}) => {
  const [lifecycleState, setLifecycleState] = useState(initialLifecycleState || 'COMPLETED');
  const [approvalStatus, setApprovalStatus] = useState<'PENDING' | 'EXECUTED' | 'REJECTED' | 'FAILED' | string>(
    approvalRequired ? 'PENDING' : initialVerification ? 'EXECUTED' : 'COMPLETED'
  );
  const [preview, setPreview] = useState<AgentPlanPreview | undefined>(initialPreview);
  const [utilities, setUtilities] = useState<string[]>(initialUtilities || []);
  const [verification, setVerification] = useState<Record<string, any> | undefined>(initialVerification);
  const [submitting, setSubmitting] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editedTitle, setEditedTitle] = useState(
    initialPreview?.subject_name ? `${initialPreview.subject_name} Study Plan` : ''
  );
  const [editedSessions, setEditedSessions] = useState<any[]>(initialPreview?.sessions || []);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!approvalId) return;
    let active = true;
    api
      .getApproval(approvalId)
      .then((row) => {
        if (!active) return;
        setApprovalStatus(row.status);
        if (row.preview) {
          setPreview(row.preview);
          setEditedSessions(row.preview.sessions || []);
        }
        if (row.affected_utilities?.length) setUtilities(row.affected_utilities);
        if (row.execution_result?.verification) {
          setVerification(row.execution_result.verification);
        }
        if (row.status === 'EXECUTED') setLifecycleState('COMPLETED');
        if (row.status === 'REJECTED') setLifecycleState('CANCELLED');
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [approvalId]);

  const handleDecision = async (decision: 'approve' | 'reject') => {
    if (!approvalId) return;
    try {
      setSubmitting(true);
      setErrorMsg(null);
      const editedPayload =
        decision === 'approve' && editing
          ? {
              ...(editedTitle.trim() ? { title: editedTitle.trim() } : {}),
              sessions: editedSessions,
            }
          : undefined;
      const res = await api.decideApproval(approvalId, decision, editedPayload);
      if (decision === 'reject') {
        setApprovalStatus('REJECTED');
        setLifecycleState('CANCELLED');
      } else {
        setApprovalStatus(res.status || (res.ok ? 'EXECUTED' : 'FAILED'));
        setLifecycleState(res.lifecycle_state || (res.ok ? 'COMPLETED' : 'FAILED'));
        if (res.verification) setVerification(res.verification);
        if (!res.ok) {
          setErrorMsg(res.failed_actions?.[0]?.error || 'Execution encountered an error.');
        }
      }
      setEditing(false);
      onStatusUpdated?.();
    } catch (err: any) {
      setErrorMsg(err.message || 'Unable to process decision.');
    } finally {
      setSubmitting(false);
    }
  };

  const activeStepIdx = LIFECYCLE_ORDER.indexOf(lifecycleState);
  const hasPreview = Boolean(
    preview?.sessions?.length || preview?.reschedules?.length || preview?.topic_allocations?.length
  );

  return (
    <div className="w-full rounded-2xl border border-focus/25 bg-surface/85 backdrop-blur-md p-4 space-y-3.5 text-xs shadow-sm">
      {/* Header + Lifecycle Badge */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border/60">
        <div className="flex items-center gap-2 min-w-0">
          <div className="h-7 w-7 rounded-lg bg-focus/12 text-focus flex items-center justify-center flex-shrink-0">
            <Cpu size={14} />
          </div>
          <div className="min-w-0">
            <span className="font-heading font-bold text-ink text-xs block truncate">
              Autonomous Study Agent 3.0 {runId ? `· Run #${runId}` : ''}
            </span>
            <span className="text-[11px] text-ink-muted truncate block">
              {approvalSummary ||
                (preview?.subject_name
                  ? `${preview.subject_name} · ${preview.planned_hours || preview.requested_hours || ''}h schedule`
                  : 'Tool-verified academic workflow')}
            </span>
          </div>
        </div>

        <span
          className={`px-2.5 py-1 rounded-full font-mono text-[10px] font-bold uppercase tracking-wider border ${
            lifecycleState === 'COMPLETED'
              ? 'bg-good/10 border-good/30 text-good'
              : lifecycleState === 'AWAITING_APPROVAL'
              ? 'bg-spark/12 border-spark/35 text-spark'
              : lifecycleState === 'CANCELLED' || lifecycleState === 'FAILED'
              ? 'bg-weak/10 border-weak/30 text-weak'
              : 'bg-focus/10 border-focus/30 text-focus'
          }`}
        >
          {lifecycleState}
        </span>
      </div>

      {/* State Machine Stepper */}
      <div className="flex flex-wrap items-center gap-1.5">
        {LIFECYCLE_ORDER.map((step, i) => {
          const isCurrent = step === lifecycleState;
          const isDone = activeStepIdx > i || lifecycleState === 'COMPLETED';
          return (
            <span
              key={step}
              className={`px-2 py-0.5 rounded-md font-mono text-[10px] border transition-colors ${
                isCurrent
                  ? 'bg-focus text-white border-focus font-bold'
                  : isDone
                  ? 'bg-good/10 border-good/25 text-good'
                  : 'bg-surface-muted/40 border-border/60 text-ink-muted'
              }`}
            >
              {step.replace(/_/g, ' ')}
            </span>
          );
        })}
      </div>

      {/* Executed Tool Calls Strip */}
      {toolCalls.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[10px] font-mono uppercase text-ink-muted flex items-center gap-1 mr-1">
            <Wrench size={11} /> Tools:
          </span>
          {toolCalls.map((tc, idx) => (
            <span
              key={`${tc.tool}-${idx}`}
              className={`px-2 py-0.5 rounded-md font-mono text-[10px] border ${
                tc.status === 'FAILED'
                  ? 'bg-weak/10 border-weak/30 text-weak'
                  : 'bg-surface-muted/60 border-border/80 text-ink'
              }`}
            >
              {tc.tool}
              {tc.execution_time_ms ? ` (${Math.round(tc.execution_time_ms)}ms)` : ''}
            </span>
          ))}
        </div>
      )}

      {/* Affected Utilities & Counts */}
      {approvalId && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-canvas/70 border border-border/70 px-3 py-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-mono uppercase text-ink-muted">Utilities:</span>
            {utilities.map((u) => (
              <span
                key={u}
                className="px-2 py-0.5 rounded-full bg-focus/10 text-focus border border-focus/20 font-semibold text-[10px]"
              >
                {u}
              </span>
            ))}
          </div>
          {preview?.sessions && (
            <div className="font-mono text-[11px] text-ink-muted">
              {preview.sessions.length} sessions · {preview.tasks?.length || 0} tasks ·{' '}
              {preview.reminders?.length || 0} reminders ({preview.planned_hours}h)
            </div>
          )}
        </div>
      )}

      {/* Interactive Schedule / Reschedule Preview Table */}
      {hasPreview && preview?.sessions && preview.sessions.length > 0 && (
        <div className="rounded-xl border border-border/70 overflow-hidden">
          {editing && (
            <div className="p-2.5 bg-surface-muted/40 border-b border-border/70 flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold text-ink">Plan Title:</span>
              <input
                type="text"
                value={editedTitle}
                onChange={(e) => setEditedTitle(e.target.value)}
                className="flex-1 min-w-[200px] px-2.5 py-1 rounded-lg border border-border bg-surface text-xs text-ink"
              />
            </div>
          )}
          <div className="max-h-52 overflow-y-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-surface-muted/50 text-ink-muted font-mono uppercase text-[10px] sticky top-0">
                <tr>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Time</th>
                  <th className="px-3 py-2">Topic</th>
                  <th className="px-3 py-2 text-right">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {(editing ? editedSessions : preview.sessions).slice(0, 12).map((s, idx) => (
                  <tr key={idx} className="hover:bg-surface-muted/25">
                    <td className="px-3 py-1.5 font-mono text-ink-muted whitespace-nowrap">{s.session_date}</td>
                    <td className="px-3 py-1.5 font-mono text-ink whitespace-nowrap">
                      {editing ? (
                        <div className="flex items-center gap-1">
                          <input
                            type="text"
                            value={s.start_time}
                            onChange={(e) => {
                              const next = [...editedSessions];
                              next[idx] = { ...next[idx], start_time: e.target.value };
                              setEditedSessions(next);
                            }}
                            className="w-14 px-1 py-0.5 rounded border border-border bg-surface text-[11px]"
                          />
                          <span>-</span>
                          <input
                            type="text"
                            value={s.end_time}
                            onChange={(e) => {
                              const next = [...editedSessions];
                              next[idx] = { ...next[idx], end_time: e.target.value };
                              setEditedSessions(next);
                            }}
                            className="w-14 px-1 py-0.5 rounded border border-border bg-surface text-[11px]"
                          />
                        </div>
                      ) : (
                        `${s.start_time}–${s.end_time}`
                      )}
                    </td>
                    <td className="px-3 py-1.5 text-ink font-medium">{s.topic_name}</td>
                    <td className="px-3 py-1.5 font-mono text-right text-ink-muted whitespace-nowrap">
                      {s.duration_minutes}m
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.sessions.length > 12 && (
            <div className="px-3 py-1.5 bg-surface-muted/30 text-[10px] text-ink-muted font-mono border-t border-border/50">
              Showing first 12 of {preview.sessions.length} conflict-free sessions.
            </div>
          )}
        </div>
      )}

      {preview?.reschedules && preview.reschedules.length > 0 && (
        <div className="rounded-xl border border-border/70 overflow-hidden">
          <table className="w-full text-left text-[11px]">
            <thead className="bg-surface-muted/50 text-ink-muted font-mono uppercase text-[10px]">
              <tr>
                <th className="px-3 py-2">Topic</th>
                <th className="px-3 py-2">Missed Slot</th>
                <th className="px-3 py-2">New Conflict-Free Slot</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {preview.reschedules.map((r, i) => (
                <tr key={i}>
                  <td className="px-3 py-1.5 font-medium text-ink">{r.topic_name}</td>
                  <td className="px-3 py-1.5 font-mono text-ink-muted line-through">
                    {r.old_date} {r.old_time}
                  </td>
                  <td className="px-3 py-1.5 font-mono text-good font-semibold">
                    {r.new_date} {r.new_start_time}–{r.new_end_time}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {errorMsg && (
        <div className="p-2.5 rounded-xl bg-weak/10 border border-weak/30 text-weak text-xs font-medium">
          {errorMsg}
        </div>
      )}

      {/* Approve / Edit / Reject Controls */}
      {approvalId && approvalStatus === 'PENDING' && (
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleDecision('approve')}
              className="px-3.5 py-2 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover disabled:opacity-50 flex items-center gap-1.5 transition-colors"
            >
              {submitting ? (
                <Loader2 size={13} className="animate-spin" />
              ) : (
                <CheckCircle2 size={13} />
              )}
              <span>{submitting ? 'Saving & Verifying...' : 'Approve & Save Plan'}</span>
            </button>

            {preview?.sessions && preview.sessions.length > 0 && (
              <button
                type="button"
                disabled={submitting}
                onClick={() => setEditing((v) => !v)}
                className="px-3 py-2 rounded-xl border border-border bg-surface hover:bg-surface-muted text-ink font-semibold flex items-center gap-1.5 transition-colors"
              >
                <Edit3 size={13} />
                <span>{editing ? 'Done Editing' : 'Edit Schedule'}</span>
              </button>
            )}

            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleDecision('reject')}
              className="px-3 py-2 rounded-xl border border-weak/30 bg-weak/5 hover:bg-weak/15 text-weak font-semibold flex items-center gap-1.5 transition-colors"
            >
              <XCircle size={13} />
              <span>Reject</span>
            </button>
          </div>
          <span className="text-[11px] text-ink-muted flex items-center gap-1">
            <ShieldCheck size={12} className="text-good" /> Verified before commit
          </span>
        </div>
      )}

      {/* Quick Utility Deep Links when read-only utility tools ran */}
      {!approvalId && onNavigate && utilities.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <span className="text-[10px] font-mono uppercase text-ink-muted">Open Utility:</span>
          {utilities.includes('Code Battle') && (
            <button
              type="button"
              onClick={() => onNavigate('code_battle')}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <Swords size={11} className="text-focus" /> Open Code Battle
            </button>
          )}
          {utilities.includes('Code IDE') && (
            <button
              type="button"
              onClick={() => onNavigate('code_ide')}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <Code2 size={11} className="text-focus" /> Open Code IDE
            </button>
          )}
          {utilities.includes('Academic Calendar') && (
            <button
              type="button"
              onClick={() => onNavigate('calendar')}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <Calendar size={11} className="text-focus" /> Open Calendar
            </button>
          )}
          {utilities.includes('Scientific Calculator') && (
            <button
              type="button"
              onClick={() => onNavigate('calculator')}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <Calculator size={11} className="text-focus" /> Open Calculator
            </button>
          )}
          {utilities.includes('Course Materials') && (
            <button
              type="button"
              onClick={() => onNavigate('materials')}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <BookOpen size={11} className="text-focus" /> Open Materials
            </button>
          )}
        </div>
      )}

      {/* Executed & DB-Verified Banner with Deep Utility Links */}
      {approvalStatus === 'EXECUTED' && (
        <div className="rounded-xl bg-good/10 border border-good/30 p-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-good font-semibold">
            <Sparkles size={14} />
            <span>Saved & Verified in Database</span>
            {verification?.records?.study_plan && (
              <span className="font-mono text-[11px] font-normal text-ink">
                ({verification.records.study_plan.sessions_in_db} sessions,{' '}
                {verification.records.study_plan.tasks_in_db} tasks,{' '}
                {verification.records.study_plan.pending_reminders_in_db} reminders)
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {onNavigate && (
              <>
                {(utilities.length === 0 || utilities.includes('Study Planner')) && (
                  <button
                    type="button"
                    onClick={() => onNavigate('planner')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <Clock size={11} className="text-focus" /> Open Planner
                  </button>
                )}
                {(utilities.length === 0 || utilities.includes('Goals') || utilities.includes('Tasks')) && (
                  <button
                    type="button"
                    onClick={() => onNavigate('goals')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <ExternalLink size={11} className="text-focus" /> Open Goals
                  </button>
                )}
                {utilities.includes('Code Battle') && (
                  <button
                    type="button"
                    onClick={() => onNavigate('code_battle')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <Swords size={11} className="text-focus" /> Open Code Battle
                  </button>
                )}
                {utilities.includes('Code IDE') && (
                  <button
                    type="button"
                    onClick={() => onNavigate('code_ide')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <Code2 size={11} className="text-focus" /> Open Code IDE
                  </button>
                )}
                {utilities.includes('Academic Calendar') && (
                  <button
                    type="button"
                    onClick={() => onNavigate('calendar')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <Calendar size={11} className="text-focus" /> Open Calendar
                  </button>
                )}
                {utilities.includes('Scientific Calculator') && (
                  <button
                    type="button"
                    onClick={() => onNavigate('calculator')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <Calculator size={11} className="text-focus" /> Open Calculator
                  </button>
                )}
                {utilities.includes('Course Materials') && (
                  <button
                    type="button"
                    onClick={() => onNavigate('materials')}
                    className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
                  >
                    <BookOpen size={11} className="text-focus" /> Open Materials
                  </button>
                )}
              </>
            )}
            <a
              href={api.getRemindersIcsUrl()}
              className="px-2.5 py-1 rounded-lg bg-surface border border-border hover:border-focus/40 text-ink font-semibold text-[11px] flex items-center gap-1"
            >
              <Calendar size={11} className="text-focus" /> Export .ics
            </a>
          </div>
        </div>
      )}

      {approvalStatus === 'REJECTED' && (
        <div className="rounded-xl bg-surface-muted/40 border border-border px-3 py-2 text-ink-muted text-[11px]">
          Proposal rejected — no study plans, tasks, or reminders were modified.
        </div>
      )}
    </div>
  );
};
