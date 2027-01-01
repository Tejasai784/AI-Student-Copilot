import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Editor, { OnMount } from '@monaco-editor/react';
import * as Dialog from '@radix-ui/react-dialog';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Code2,
  ExternalLink,
  Flame,
  Globe,
  History,
  Layers,
  Loader2,
  Maximize2,
  Minimize2,
  Play,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Swords,
  Trophy,
  X,
  XCircle,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { api } from '../../lib/api';
import {
  CodeBattleAttemptDetail,
  CodeBattleAttemptSummary,
  CodeBattleCatalog,
  CodeBattleDifficulty,
  CodeBattleLeaderboardRow,
  CodeBattleProblem,
  CodeBattleSampleRunResponse,
} from '../../types';
import { MarkdownContent } from '../ui/MarkdownContent';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Card } from '../ui/card';

interface CodeBattleViewProps {
  username?: string;
  onAskTutor?: (prompt: string) => void;
}

type ViewMode = 'hub' | 'arena' | 'report';
type HubTab = 'overview' | 'history' | 'leaderboard';

interface SolutionDraftMap {
  [problemId: string]: {
    language: string;
    code: string;
    byLang?: Record<string, string>;
  };
}

function formatTimer(totalSec: number): string {
  const s = Math.max(0, Math.floor(totalSec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
}

function formatDuration(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return m > 0 ? `${m}m ${rem}s` : `${rem}s`;
}

function cleanProblemText(raw?: string | null): string {
  if (!raw) return '';
  return String(raw)
    .replace(/\r\n/g, '\n')
    .replace(/\$\$/g, '')
    .replace(/\\\(|\\\)|\\\[|\\\]/g, '')
    .replace(/\\leq\b|\\le\b/g, '≤')
    .replace(/\\geq\b|\\ge\b/g, '≥')
    .replace(/\\neq\b|\\ne\b/g, '≠')
    .replace(/\\times\b/g, '×')
    .replace(/\\cdot\b/g, '·')
    .replace(/\\dots\b|\\ldots\b|\\cdots\b/g, '...')
    .replace(/\\in\b/g, '∈')
    .replace(/\\notin\b/g, '∉')
    .replace(/\\infty\b/g, '∞')
    .replace(/\\rightarrow\b|\\to\b/g, '→')
    .replace(/\\leftarrow\b/g, '←')
    .replace(/\\pm\b/g, '±')
    .replace(/\\lfloor\b/g, '⌊')
    .replace(/\\rfloor\b/g, '⌋')
    .replace(/\\lceil\b/g, '⌈')
    .replace(/\\rceil\b/g, '⌉')
    .replace(/\\text\s*\{([^{}]+)\}/g, '$1')
    .replace(/\\mathrm\s*\{([^{}]+)\}/g, '$1')
    .replace(/\\mathbf\s*\{([^{}]+)\}/g, '$1')
    .replace(/\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}/g, '($1)/($2)')
    .replace(/\^\{([^{}]+)\}/g, '^$1')
    .replace(/([A-Za-z])_\{([^{}]+)\}/g, '$1[$2]')
    .replace(/([A-Za-z])_([A-Za-z0-9])\b/g, '$1[$2]')
    .replace(/\$(?!\s)([^$\n]*?\S)\$(?!\d)/g, '$1')
    .replace(/\$(?!\d+(?:\.\d+)?(?:\s|[.,;!?)]|$))/g, '')
    .replace(/\$(?=\d+[^A-Za-z0-9.,;!?)\n]*[≤≥≠<>=^+\-×÷])/g, '')
    .replace(/^\s*#{1,6}\s+/gm, '')
    .replace(/(?<!\w)#{2,6}\s*/g, '')
    .replace(/\*\*([^\n*]+?)\*\*/g, '$1')
    .replace(/__([^\n_]+?)__/g, '$1')
    .replace(/`([^`\n]+?)`/g, '$1')
    .split('\n')
    .map((ln) => ln.replace(/[ \t]{2,}/g, ' ').trim())
    .join('\n')
    .trim();
}

function cleanSourceBadge(label?: string | null): string {
  return String(label || 'Curated Problem')
    .replace(/codechef\s*\/\s*spoj/gi, 'Binary Search')
    .replace(/codechef\s*\/\s*lc/gi, 'Dynamic Programming')
    .replace(/codechef\s*style/gi, 'Competitive')
    .replace(/codechef/gi, 'Competitive')
    .trim();
}

const DIFF_STYLES: Record<CodeBattleDifficulty, { label: string; badge: string; ring: string }> = {
  low: {
    label: 'LOW · BASIC',
    badge: 'bg-good/15 text-good border-good/30',
    ring: 'border-good/50 bg-good/8',
  },
  medium: {
    label: 'MEDIUM · DSA',
    badge: 'bg-spark/15 text-spark border-spark/30',
    ring: 'border-spark/50 bg-spark/8',
  },
  high: {
    label: 'HIGH · HARD',
    badge: 'bg-weak/15 text-weak border-weak/30',
    ring: 'border-weak/50 bg-weak/8',
  },
};

const VERDICT_STYLE: Record<string, string> = {
  Accepted: 'bg-good/15 text-good border-good/30',
  Passed: 'bg-good/15 text-good border-good/30',
  'Wrong Answer': 'bg-weak/15 text-weak border-weak/30',
  'Compilation Error': 'bg-weak/15 text-weak border-weak/30',
  'Runtime Error': 'bg-spark/15 text-spark border-spark/30',
  'Time Limit Exceeded': 'bg-spark/15 text-spark border-spark/30',
  'Not Attempted': 'bg-surface-muted text-ink-muted border-border',
  'Execution Unavailable': 'bg-spark/15 text-spark border-spark/30',
};

export const CodeBattleView: React.FC<CodeBattleViewProps> = ({ username, onAskTutor }) => {
  const { theme } = useTheme();
  const isDark = theme === 'dark';

  const [viewMode, setViewMode] = useState<ViewMode>('hub');
  const [hubTab, setHubTab] = useState<HubTab>('overview');
  const [loadingHub, setLoadingHub] = useState(true);
  const [catalog, setCatalog] = useState<CodeBattleCatalog | null>(null);
  const [history, setHistory] = useState<CodeBattleAttemptSummary[]>([]);
  const [leaderboard, setLeaderboard] = useState<CodeBattleLeaderboardRow[]>([]);
  const [checklistFilter, setChecklistFilter] = useState<'all' | CodeBattleDifficulty>('all');

  // Participate Modal State
  const [setupOpen, setSetupOpen] = useState(false);
  const [setupCount, setSetupCount] = useState<number>(2);
  const [setupDiff, setSetupDiff] = useState<CodeBattleDifficulty>('low');
  const [setupLang, setSetupLang] = useState<string>('python');
  const [setupIncludeOnline, setSetupIncludeOnline] = useState<boolean>(true);
  const [setupGenMode, setSetupGenMode] = useState<'smart_mix' | 'ai_online'>('smart_mix');
  const [setupAntiCopy, setSetupAntiCopy] = useState<boolean>(true);
  const [setupCustomMins, setSetupCustomMins] = useState<string>('');
  const [starting, setStarting] = useState(false);
  const [setupError, setSetupError] = useState<string | null>(null);

  // Active Battle / Report State
  const [battle, setBattle] = useState<CodeBattleAttemptDetail | null>(null);
  const [activeProblemIdx, setActiveProblemIdx] = useState(0);
  const [drafts, setDrafts] = useState<SolutionDraftMap>({});
  const [remainingSec, setRemainingSec] = useState(0);
  const [runningSample, setRunningSample] = useState(false);
  const [sampleResults, setSampleResults] = useState<Record<number, CodeBattleSampleRunResponse>>({});
  const [submitting, setSubmitting] = useState(false);
  const [confirmSubmitOpen, setConfirmSubmitOpen] = useState(false);
  const [confirmLeaveOpen, setConfirmLeaveOpen] = useState(false);
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved'>('idle');
  const [integrityToast, setIntegrityToast] = useState<string | null>(null);
  const [integrityCounts, setIntegrityCounts] = useState({
    tab_switches: 0,
    window_blurs: 0,
    copy_blocks: 0,
    paste_blocks: 0,
    large_paste_bursts: 0,
    fullscreen_exits: 0,
  });
  const [isFullscreen, setIsFullscreen] = useState(false);

  // Report UI State
  const [expandedProblemId, setExpandedProblemId] = useState<number | null>(null);
  const [aiAnalyses, setAiAnalyses] = useState<Record<number, { text: string; model: string }>>({});
  const [analyzingProbId, setAnalyzingProbId] = useState<number | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const arenaRef = useRef<HTMLDivElement | null>(null);
  const draftsRef = useRef<SolutionDraftMap>({});
  const battleRef = useRef<CodeBattleAttemptDetail | null>(null);
  const lastCodeLenRef = useRef<Record<string, number>>({});
  const saveTimerRef = useRef<number | null>(null);
  const autoSubmittedRef = useRef<number | null>(null);
  const ignoreEditorChangeRef = useRef(false);

  draftsRef.current = drafts;
  battleRef.current = battle;

  const loadHubData = useCallback(async () => {
    setLoadingHub(true);
    try {
      const [cat, hist, lb] = await Promise.all([
        api.getCodeBattleCatalog(),
        api.getCodeBattleHistory().catch(() => []),
        api.getCodeBattleLeaderboard().catch(() => []),
      ]);
      setCatalog(cat);
      setHistory(hist);
      setLeaderboard(lb);
    } catch (err: any) {
      setGlobalError(err?.message || 'Could not load Code Battle arena.');
    } finally {
      setLoadingHub(false);
    }
  }, []);

  useEffect(() => {
    void loadHubData();
  }, [loadHubData]);

  const showIntegrityWarning = useCallback((msg: string) => {
    setIntegrityToast(msg);
    window.setTimeout(() => {
      setIntegrityToast((cur) => (cur === msg ? null : cur));
    }, 3400);
  }, []);

  const reportIntegrityEvent = useCallback(
    (eventType: string, detail?: string, warningText?: string) => {
      const b = battleRef.current;
      if (!b || b.status !== 'IN_PROGRESS' || !b.anti_copy_enabled) return;
      if (warningText) showIntegrityWarning(warningText);
      void api
        .logCodeBattleIntegrity(b.id, { event_type: eventType, detail })
        .then((res) => {
          if (res?.counts) {
            setIntegrityCounts((prev) => ({
              tab_switches: res.counts.tab_switches ?? prev.tab_switches,
              window_blurs: res.counts.window_blurs ?? prev.window_blurs,
              copy_blocks: res.counts.copy_blocks ?? prev.copy_blocks,
              paste_blocks: res.counts.paste_blocks ?? prev.paste_blocks,
              large_paste_bursts: res.counts.large_paste_bursts ?? prev.large_paste_bursts,
              fullscreen_exits: res.counts.fullscreen_exits ?? prev.fullscreen_exits,
            }));
          }
        })
        .catch(() => {});
    },
    [showIntegrityWarning]
  );

  const hydrateDraftsForBattle = useCallback((detail: CodeBattleAttemptDetail) => {
    const map: SolutionDraftMap = {};
    detail.problems.forEach((p) => {
      const saved = detail.drafts?.[String(p.id)];
      const lang = saved?.language || detail.language || 'python';
      const starter = p.starter_templates?.[lang] || '';
      const code = saved?.code !== undefined ? saved.code : starter;
      map[String(p.id)] = {
        language: lang,
        code,
        byLang: { [lang]: code },
      };
      lastCodeLenRef.current[`${p.id}:${lang}`] = code.length;
    });
    setDrafts(map);
    setIntegrityCounts(detail.integrity_counts);
    setRemainingSec(detail.remaining_seconds);
    setActiveProblemIdx(0);
    setSampleResults({});
    setAiAnalyses({});
    autoSubmittedRef.current = null;
  }, []);

  const handleSubmitBattle = useCallback(
    async (timedOut = false) => {
      const b = battleRef.current;
      if (!b || submitting) return;
      setSubmitting(true);
      setConfirmSubmitOpen(false);
      setGlobalError(null);
      try {
        const solutions: Record<string, { language: string; code: string }> = {};
        b.problems.forEach((p) => {
          const d = draftsRef.current[String(p.id)];
          const lang = d?.language || b.language;
          solutions[String(p.id)] = {
            language: lang,
            code: d?.code ?? (p.starter_templates?.[lang] || ''),
          };
        });
        const report = await api.submitCodeBattle(b.id, { solutions, timed_out: timedOut });
        setBattle(report);
        setIntegrityCounts(report.integrity_counts);
        setViewMode('report');
        setExpandedProblemId(report.problems[0]?.id ?? null);
        if (document.fullscreenElement) {
          document.exitFullscreen().catch(() => {});
        }
        void loadHubData();
      } catch (err: any) {
        setGlobalError(err?.message || 'Submission failed. Please try again.');
      } finally {
        setSubmitting(false);
      }
    },
    [loadHubData, submitting]
  );

  // Countdown timer with automatic submit on expiry
  useEffect(() => {
    if (viewMode !== 'arena' || !battle || battle.status !== 'IN_PROGRESS') return;
    const id = window.setInterval(() => {
      setRemainingSec((prev) => {
        if (prev <= 1) {
          window.clearInterval(id);
          if (autoSubmittedRef.current !== battle.id) {
            autoSubmittedRef.current = battle.id;
            void handleSubmitBattle(true);
          }
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, [viewMode, battle, handleSubmitBattle]);

  // Anti-copy tab-switch, window blur, clipboard & fullscreen-exit monitoring during active battle
  useEffect(() => {
    if (viewMode !== 'arena' || !battle || battle.status !== 'IN_PROGRESS' || !battle.anti_copy_enabled) {
      return;
    }

    const onVisibility = () => {
      if (document.hidden) {
        reportIntegrityEvent('tab_switch', 'Left battle tab', 'Tab switch detected — logged for this battle.');
      }
    };
    const onBlur = () => {
      reportIntegrityEvent('window_blur', 'Browser window lost focus');
    };
    const onFullscreenChange = () => {
      const active = Boolean(document.fullscreenElement);
      setIsFullscreen(active);
      if (!active) {
        reportIntegrityEvent('fullscreen_exit', 'Exited fullscreen mode', 'Fullscreen exited — event logged.');
      }
    };
    const onCopy = (e: ClipboardEvent) => {
      e.preventDefault();
      reportIntegrityEvent('copy_blocked', 'Attempted copy', 'Copying is disabled during Code Battle.');
    };
    const onCut = (e: ClipboardEvent) => {
      e.preventDefault();
      reportIntegrityEvent('cut_blocked', 'Attempted cut', 'Cutting is disabled during Code Battle.');
    };
    const onPaste = (e: ClipboardEvent) => {
      e.preventDefault();
      reportIntegrityEvent('paste_blocked', 'Attempted paste', 'Pasting is disabled during Code Battle.');
    };
    const onContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      reportIntegrityEvent('context_menu_blocked', 'Right-click menu blocked', 'Right-click is disabled during Code Battle.');
    };
    const onDrop = (e: DragEvent) => {
      e.preventDefault();
      reportIntegrityEvent('drop_blocked', 'Drag-and-drop blocked', 'Drag-and-drop is disabled during Code Battle.');
    };

    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('blur', onBlur);
    document.addEventListener('fullscreenchange', onFullscreenChange);
    document.addEventListener('copy', onCopy, true);
    document.addEventListener('cut', onCut, true);
    document.addEventListener('paste', onPaste, true);
    document.addEventListener('contextmenu', onContextMenu, true);
    document.addEventListener('drop', onDrop, true);

    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('blur', onBlur);
      document.removeEventListener('fullscreenchange', onFullscreenChange);
      document.removeEventListener('copy', onCopy, true);
      document.removeEventListener('cut', onCut, true);
      document.removeEventListener('paste', onPaste, true);
      document.removeEventListener('contextmenu', onContextMenu, true);
      document.removeEventListener('drop', onDrop, true);
    };
  }, [viewMode, battle, reportIntegrityEvent]);

  const handleStartBattle = async () => {
    if (starting) return;
    setStarting(true);
    setSetupError(null);
    try {
      const parsedCustom = setupCustomMins.trim() ? Number(setupCustomMins.trim()) : undefined;
      const detail = await api.startCodeBattle({
        num_problems: setupCount,
        difficulty: setupDiff,
        language: setupLang,
        include_online: setupIncludeOnline,
        generation_mode: setupIncludeOnline ? setupGenMode : 'smart_mix',
        anti_copy_enabled: setupAntiCopy,
        custom_time_minutes:
          parsedCustom && Number.isFinite(parsedCustom) && parsedCustom >= 5 ? parsedCustom : undefined,
      });
      setBattle(detail);
      hydrateDraftsForBattle(detail);
      setSetupOpen(false);
      setViewMode('arena');
      void loadHubData();
    } catch (err: any) {
      setSetupError(err?.message || 'Failed to start Code Battle.');
    } finally {
      setStarting(false);
    }
  };

  const handleOpenAttempt = async (attemptId: number) => {
    setGlobalError(null);
    try {
      const detail = await api.getCodeBattleDetail(attemptId);
      setBattle(detail);
      hydrateDraftsForBattle(detail);
      if (detail.status === 'IN_PROGRESS') {
        setViewMode('arena');
      } else {
        setExpandedProblemId(detail.problems[0]?.id ?? null);
        setViewMode('report');
      }
    } catch (err: any) {
      setGlobalError(err?.message || 'Unable to load battle details.');
    }
  };

  const scheduleDraftSave = (problemId: number, language: string, code: string) => {
    const b = battleRef.current;
    if (!b || b.status !== 'IN_PROGRESS') return;
    setSaveState('saving');
    if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current);
    saveTimerRef.current = window.setTimeout(() => {
      void api
        .saveCodeBattleDraft(b.id, { problem_id: problemId, language, code })
        .then(() => setSaveState('saved'))
        .catch(() => setSaveState('idle'));
    }, 650);
  };

  const activeProblem: CodeBattleProblem | null = battle?.problems?.[activeProblemIdx] || null;
  const activeDraft = activeProblem ? drafts[String(activeProblem.id)] : undefined;
  const activeLang = activeDraft?.language || battle?.language || 'python';
  const activeCode = activeDraft?.code ?? (activeProblem?.starter_templates?.[activeLang] || '');

  const handleCodeChange = (val: string | undefined) => {
    if (!activeProblem) return;
    const nextCode = val ?? '';
    const key = `${activeProblem.id}:${activeLang}`;
    const prevLen = lastCodeLenRef.current[key] ?? nextCode.length;
    const delta = nextCode.length - prevLen;
    lastCodeLenRef.current[key] = nextCode.length;

    if (!ignoreEditorChangeRef.current && battle?.anti_copy_enabled && delta > 140) {
      reportIntegrityEvent(
        'large_paste_burst',
        `+${delta} chars inserted at once`,
        `Sudden +${delta} char insertion detected — logged.`
      );
    }
    ignoreEditorChangeRef.current = false;

    setDrafts((prev) => ({
      ...prev,
      [String(activeProblem.id)]: {
        language: activeLang,
        code: nextCode,
        byLang: { ...(prev[String(activeProblem.id)]?.byLang || {}), [activeLang]: nextCode },
      },
    }));
    scheduleDraftSave(activeProblem.id, activeLang, nextCode);
  };

  const handleSwitchProblemLang = (nextLang: string) => {
    if (!activeProblem) return;
    ignoreEditorChangeRef.current = true;
    setDrafts((prev) => {
      const cur = prev[String(activeProblem.id)];
      const savedForNext = cur?.byLang?.[nextLang];
      const nextCode =
        savedForNext !== undefined ? savedForNext : activeProblem.starter_templates?.[nextLang] || '';
      lastCodeLenRef.current[`${activeProblem.id}:${nextLang}`] = nextCode.length;
      scheduleDraftSave(activeProblem.id, nextLang, nextCode);
      return {
        ...prev,
        [String(activeProblem.id)]: {
          language: nextLang,
          code: nextCode,
          byLang: { ...(cur?.byLang || {}), [activeLang]: activeCode, [nextLang]: nextCode },
        },
      };
    });
  };

  const handleResetTemplate = () => {
    if (!activeProblem) return;
    ignoreEditorChangeRef.current = true;
    const starter = activeProblem.starter_templates?.[activeLang] || '';
    lastCodeLenRef.current[`${activeProblem.id}:${activeLang}`] = starter.length;
    setDrafts((prev) => ({
      ...prev,
      [String(activeProblem.id)]: {
        language: activeLang,
        code: starter,
        byLang: { ...(prev[String(activeProblem.id)]?.byLang || {}), [activeLang]: starter },
      },
    }));
    scheduleDraftSave(activeProblem.id, activeLang, starter);
  };

  const handleRunSample = async () => {
    if (!battle || !activeProblem || runningSample) return;
    setRunningSample(true);
    setGlobalError(null);
    try {
      const res = await api.runCodeBattleSample(battle.id, {
        problem_id: activeProblem.id,
        language: activeLang,
        code: activeCode,
      });
      setSampleResults((prev) => ({ ...prev, [activeProblem.id]: res }));
    } catch (err: any) {
      setGlobalError(err?.message || 'Could not execute sample tests.');
    } finally {
      setRunningSample(false);
    }
  };

  const handleEditorMount: OnMount = (editor, monaco) => {
    if (battleRef.current?.anti_copy_enabled) {
      // Block Ctrl/Cmd + C, V, X right inside Monaco
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyC, () => {
        reportIntegrityEvent('copy_blocked', 'Monaco Ctrl+C blocked', 'Copying is disabled during Code Battle.');
      });
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyV, () => {
        reportIntegrityEvent('paste_blocked', 'Monaco Ctrl+V blocked', 'Pasting is disabled during Code Battle.');
      });
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyX, () => {
        reportIntegrityEvent('cut_blocked', 'Monaco Ctrl+X blocked', 'Cutting is disabled during Code Battle.');
      });
      editor.onDidPaste(() => {
        reportIntegrityEvent('paste_blocked', 'Monaco paste event', 'Pasting is disabled during Code Battle.');
      });
    }
  };

  const handleLeaveToHub = () => {
    if (saveTimerRef.current) {
      window.clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    const curBattle = battleRef.current;
    const curProb = curBattle?.problems[activeProblemIdx];
    const curDraft = curProb ? draftsRef.current[String(curProb.id)] : undefined;
    if (curBattle && curProb && curDraft) {
      void api
        .saveCodeBattleDraft(curBattle.id, {
          problem_id: curProb.id,
          language: curDraft.language,
          code: curDraft.code,
        })
        .catch(() => {});
    }
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    }
    setConfirmLeaveOpen(false);
    setBattle(null);
    setViewMode('hub');
    setHubTab('history');
    void loadHubData();
  };

  const toggleFullscreen = () => {
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    } else if (arenaRef.current?.requestFullscreen) {
      arenaRef.current.requestFullscreen().catch(() => {});
    }
  };

  const handleAnalyzeProblem = async (problemId: number) => {
    if (!battle || analyzingProbId !== null) return;
    setAnalyzingProbId(problemId);
    try {
      const res = await api.analyzeCodeBattleProblem(battle.id, problemId);
      setAiAnalyses((prev) => ({ ...prev, [problemId]: { text: res.analysis, model: res.model_used } }));
    } catch (err: any) {
      setGlobalError(err?.message || 'AI code analysis failed.');
    } finally {
      setAnalyzingProbId(null);
    }
  };

  const defaultTimeMins = useMemo(() => {
    const per = catalog?.difficulty_meta?.[setupDiff]?.minutes_per_problem ?? (setupDiff === 'low' ? 12 : setupDiff === 'medium' ? 22 : 32);
    return per * setupCount;
  }, [catalog, setupDiff, setupCount]);

  const filteredChecklist = useMemo(() => {
    const items = catalog?.checklist_items || [];
    if (checklistFilter === 'all') return items;
    return items.filter((it) => it.difficulty === checklistFilter);
  }, [catalog, checklistFilter]);

  const totalStrikes =
    integrityCounts.tab_switches +
    integrityCounts.copy_blocks +
    integrityCounts.paste_blocks +
    integrityCounts.large_paste_bursts +
    integrityCounts.fullscreen_exits;

  const monacoLang = useMemo(() => {
    const found = catalog?.languages?.find((l) => l.id === activeLang);
    return found?.monaco_language || activeLang;
  }, [catalog, activeLang]);

  const attemptedCount = useMemo(() => {
    if (!battle) return 0;
    return battle.problems.filter((p) => {
      const d = drafts[String(p.id)];
      if (!d) return false;
      const starter = (p.starter_templates?.[d.language] || '').trim();
      return d.code.trim().length > 0 && d.code.trim() !== starter;
    }).length;
  }, [battle, drafts]);

  // =========================================================================
  // VIEW 1: ACTIVE BATTLE ARENA (Competitive Split Judge + Anti-Copy Guard)
  // =========================================================================
  if (viewMode === 'arena' && battle && activeProblem) {
    const sampleRun = sampleResults[activeProblem.id];
    const diffStyle = DIFF_STYLES[activeProblem.difficulty];
    const timerUrgent = remainingSec <= 60;
    const timerWarn = remainingSec <= 300 && !timerUrgent;

    return (
      <div
        ref={arenaRef}
        className={`h-full w-full flex flex-col bg-canvas text-ink overflow-hidden ${
          battle.anti_copy_enabled ? 'select-none' : ''
        }`}
      >
        {/* Top Arena Bar */}
        <header className="flex-shrink-0 border-b glass-surface-strong px-3 md:px-4 py-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setConfirmLeaveOpen(true)}
              className="gap-1 px-2.5 h-8 text-xs flex-shrink-0"
              title="Leave battle arena and return to Code Battle hub"
            >
              <ArrowLeft size={13} />
              <span className="hidden sm:inline">Leave</span>
            </Button>
            <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-focus to-indigo-500 text-white flex items-center justify-center flex-shrink-0">
              <Swords size={15} />
            </div>
            <div className="min-w-0">
              <p className="font-heading font-bold text-xs md:text-sm text-ink truncate">
                {battle.title}
              </p>
              <div className="flex items-center gap-1.5 text-[10px] font-mono">
                <span className={`px-1.5 py-0 rounded border ${diffStyle.badge}`}>{diffStyle.label}</span>
                {battle.anti_copy_enabled && (
                  <span
                    className={`inline-flex items-center gap-1 px-1.5 py-0 rounded border ${
                      totalStrikes === 0
                        ? 'bg-good/12 text-good border-good/25'
                        : 'bg-spark/12 text-spark border-spark/30'
                    }`}
                  >
                    {totalStrikes === 0 ? <ShieldCheck size={10} /> : <ShieldAlert size={10} />}
                    {totalStrikes === 0 ? 'Anti-Copy ON' : `${totalStrikes} event(s)`}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Live Countdown Timer */}
            <div
              className={`px-3 py-1.5 rounded-xl border font-mono font-bold text-xs md:text-sm flex items-center gap-1.5 ${
                timerUrgent
                  ? 'bg-weak/15 border-weak/40 text-weak animate-pulse'
                  : timerWarn
                  ? 'bg-spark/15 border-spark/40 text-spark'
                  : 'bg-surface/85 border-border text-ink'
              }`}
              title="Remaining contest time"
            >
              <Clock size={14} />
              <span>{formatTimer(remainingSec)}</span>
            </div>

            <button
              type="button"
              onClick={toggleFullscreen}
              className="p-2 rounded-lg border border-border bg-surface/80 hover:bg-surface-muted text-ink-muted hover:text-ink"
              title={isFullscreen ? 'Exit fullscreen' : 'Enter fullscreen mode'}
            >
              {isFullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>

            <Button
              type="button"
              size="sm"
              disabled={submitting}
              onClick={() => setConfirmSubmitOpen(true)}
              className="gap-1.5"
            >
              {submitting ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
              <span>Submit Battle</span>
            </Button>
          </div>
        </header>

        {/* Anti-Copy / Error Toasts */}
        {(integrityToast || globalError) && (
          <div
            className={`px-4 py-1.5 text-xs font-medium border-b flex items-center justify-between gap-2 flex-shrink-0 ${
              integrityToast
                ? 'bg-spark/15 border-spark/35 text-spark'
                : 'bg-weak/12 border-weak/30 text-weak'
            }`}
          >
            <div className="flex items-center gap-2">
              <AlertTriangle size={13} />
              <span>{integrityToast || globalError}</span>
            </div>
            <button
              type="button"
              onClick={() => {
                setIntegrityToast(null);
                setGlobalError(null);
              }}
            >
              <X size={13} />
            </button>
          </div>
        )}

        {/* Problem Switcher Strip */}
        <div className="flex-shrink-0 border-b border-border/70 bg-surface-muted/35 px-3 py-1.5 flex items-center gap-2 overflow-x-auto">
          {battle.problems.map((p, idx) => {
            const isActive = idx === activeProblemIdx;
            const sRes = sampleResults[p.id];
            const d = drafts[String(p.id)];
            const started = d && d.code.trim() !== (p.starter_templates?.[d.language] || '').trim();
            const dotClass = sRes
              ? sRes.passed_count === sRes.total_count && !sRes.compile_error
                ? 'bg-good'
                : 'bg-weak'
              : started
              ? 'bg-spark'
              : 'bg-ink-muted/35';

            return (
              <button
                key={p.id}
                type="button"
                onClick={() => setActiveProblemIdx(idx)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-2 whitespace-nowrap border transition-colors ${
                  isActive
                    ? 'bg-focus/15 border-focus/40 text-focus'
                    : 'bg-surface/70 border-border text-ink-muted hover:text-ink'
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${dotClass}`} />
                <span className="font-mono">P{idx + 1}</span>
                <span className="hidden sm:inline truncate max-w-[140px]">{p.title}</span>
                <span className="text-[10px] font-mono opacity-75">{p.points}pt</span>
              </button>
            );
          })}
          <span className="ml-auto text-[10px] font-mono text-ink-muted hidden md:inline">
            {saveState === 'saving' ? 'Saving draft...' : saveState === 'saved' ? 'Draft saved' : `${attemptedCount}/${battle.problems.length} attempted`}
          </span>
        </div>

        {/* Split Problem Statement + Code Editor */}
        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 overflow-hidden">
          {/* Left: Competitive Problem Statement */}
          <section className="lg:col-span-5 relative border-b lg:border-b-0 lg:border-r border-border/80 overflow-y-auto p-4 md:p-5 space-y-4 bg-surface/30">
            {battle.anti_copy_enabled && (
              <div
                aria-hidden="true"
                className="pointer-events-none select-none fixed lg:absolute inset-0 overflow-hidden opacity-[0.03] flex items-center justify-center rotate-[-24deg] z-0"
              >
                <span className="font-mono font-bold text-3xl tracking-widest whitespace-nowrap">
                  @{username || 'student'} · BATTLE #{battle.id}
                </span>
              </div>
            )}

            <div className="relative z-10 space-y-4">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                  <span className="px-2 py-0.5 rounded bg-focus/12 text-focus border border-focus/25 font-semibold">
                    {activeProblem.code}
                  </span>
                  <span className={`px-2 py-0.5 rounded border font-semibold ${diffStyle.badge}`}>
                    {activeProblem.difficulty.toUpperCase()}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-surface-muted border border-border text-ink-muted">
                    {cleanSourceBadge(activeProblem.source_label)}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-surface-muted border border-border text-ink-muted">
                    {activeProblem.points} pts
                  </span>
                </div>
                <h2 className="font-heading font-bold text-lg md:text-xl text-ink leading-snug">
                  {cleanProblemText(activeProblem.title)}
                </h2>
                <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono text-ink-muted">
                  <span>Topic: {activeProblem.topic}</span>
                  <span>Time: {(activeProblem.time_limit_ms / 1000).toFixed(1)}s</span>
                  <span>Mem: {activeProblem.memory_limit_mb} MB</span>
                  <span>Tests: {activeProblem.sample_cases.length} sample + {activeProblem.hidden_case_count} hidden</span>
                </div>
              </div>

              <div className="space-y-1.5">
                <h3 className="text-xs font-mono uppercase tracking-wider text-focus font-semibold">
                  Problem Statement
                </h3>
                <p className="text-sm text-ink leading-relaxed whitespace-pre-line">
                  {cleanProblemText(activeProblem.statement)}
                </p>
              </div>

              <div className="space-y-1.5">
                <h3 className="text-xs font-mono uppercase tracking-wider text-focus font-semibold">
                  Input Format
                </h3>
                <p className="text-xs md:text-sm text-ink-muted leading-relaxed whitespace-pre-line bg-canvas/70 rounded-xl border border-border/70 p-3">
                  {cleanProblemText(activeProblem.input_format)}
                </p>
              </div>

              <div className="space-y-1.5">
                <h3 className="text-xs font-mono uppercase tracking-wider text-focus font-semibold">
                  Output Format
                </h3>
                <p className="text-xs md:text-sm text-ink-muted leading-relaxed whitespace-pre-line bg-canvas/70 rounded-xl border border-border/70 p-3">
                  {cleanProblemText(activeProblem.output_format)}
                </p>
              </div>

              <div className="space-y-1.5">
                <h3 className="text-xs font-mono uppercase tracking-wider text-focus font-semibold">
                  Constraints
                </h3>
                <pre className="text-xs font-mono text-ink bg-surface-muted/50 rounded-xl border border-border/70 p-3 whitespace-pre-wrap">
                  {cleanProblemText(activeProblem.constraints)}
                </pre>
              </div>

              {/* Sample Input / Output Blocks */}
              <div className="space-y-3">
                {activeProblem.sample_cases.map((sc, sIdx) => (
                  <div key={sIdx} className="rounded-xl border border-border bg-surface/75 overflow-hidden">
                    <div className="px-3 py-1.5 border-b border-border/70 bg-surface-muted/45 text-[11px] font-mono font-semibold text-ink">
                      Sample Test Case {sIdx + 1}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-border/70">
                      <div className="p-2.5">
                        <span className="text-[10px] font-mono uppercase text-ink-muted block mb-1">
                          Input
                        </span>
                        <pre className="text-xs font-mono text-ink whitespace-pre-wrap break-words">
                          {sc.input.trimEnd()}
                        </pre>
                      </div>
                      <div className="p-2.5">
                        <span className="text-[10px] font-mono uppercase text-ink-muted block mb-1">
                          Output
                        </span>
                        <pre className="text-xs font-mono text-good whitespace-pre-wrap break-words">
                          {sc.expected_output.trimEnd()}
                        </pre>
                      </div>
                    </div>
                    {sc.explanation && (
                      <div className="px-3 py-2 border-t border-border/60 bg-canvas/50 text-xs text-ink-muted">
                        <strong className="text-ink">Explanation:</strong> {cleanProblemText(sc.explanation)}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-focus/25 bg-focus/8 px-3 py-2 text-[11px] text-ink-muted leading-relaxed">
                <strong className="text-focus">Standard I/O Judge:</strong> Read strictly from{' '}
                <code className="font-mono text-ink">stdin</code> and print ONLY the required answer to{' '}
                <code className="font-mono text-ink">stdout</code>. Do <strong>not</strong> print prompts like{' '}
                <code className="font-mono">&quot;Enter n:&quot;</code>.
              </div>
            </div>
          </section>

          {/* Right: Monaco Editor + Sample Test Output */}
          <section className="lg:col-span-7 flex flex-col min-h-[340px] overflow-hidden bg-surface/20">
            <div className="h-10 px-3 border-b border-border/70 bg-surface-muted/40 flex items-center justify-between gap-2 flex-shrink-0">
              <div className="flex items-center gap-2">
                <Code2 size={14} className="text-focus" />
                <select
                  aria-label="Select battle coding language"
                  value={activeLang}
                  onChange={(e) => handleSwitchProblemLang(e.target.value)}
                  className="text-xs font-semibold rounded-lg bg-canvas border border-border px-2 py-1 text-ink focus:outline-none focus:border-focus"
                >
                  {(catalog?.languages || []).map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.label} ({l.version_label})
                    </option>
                  ))}
                </select>
                {battle.anti_copy_enabled && (
                  <span className="hidden sm:inline text-[10px] font-mono text-ink-muted">
                    No Copy/Paste
                  </span>
                )}
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleResetTemplate}
                  className="p-1.5 rounded-lg border border-border bg-surface hover:bg-surface-muted text-ink-muted hover:text-ink"
                  title="Reset starter template"
                >
                  <RotateCcw size={13} />
                </button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={runningSample}
                  onClick={() => void handleRunSample()}
                  className="h-7 text-xs gap-1.5 border-focus/35 text-focus hover:bg-focus/10"
                >
                  {runningSample ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />}
                  <span>Run Sample Tests</span>
                </Button>
              </div>
            </div>

            <div className="flex-1 min-h-[200px]">
              <Editor
                height="100%"
                language={monacoLang}
                theme={isDark ? 'vs-dark' : 'vs'}
                value={activeCode}
                onChange={handleCodeChange}
                onMount={handleEditorMount}
                options={{
                  fontSize: 14,
                  fontFamily: '"JetBrains Mono", Menlo, Monaco, "Courier New", monospace',
                  minimap: { enabled: false },
                  automaticLayout: true,
                  wordWrap: 'on',
                  scrollBeyondLastLine: false,
                  padding: { top: 12, bottom: 12 },
                  contextmenu: !battle.anti_copy_enabled,
                  dragAndDrop: !battle.anti_copy_enabled,
                  tabSize: activeLang === 'python' ? 4 : 2,
                }}
              />
            </div>

            {/* Bottom Sample Test Results Drawer */}
            <div className="h-[195px] flex-shrink-0 border-t border-border/80 bg-canvas/90 overflow-y-auto p-3 space-y-2">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="font-semibold text-ink">Sample Test Runner</span>
                {sampleRun && (
                  <span
                    className={
                      !sampleRun.compile_error && sampleRun.passed_count === sampleRun.total_count
                        ? 'text-good font-semibold'
                        : 'text-weak font-semibold'
                    }
                  >
                    {sampleRun.compile_error
                      ? 'Compilation Error'
                      : `${sampleRun.passed_count}/${sampleRun.total_count} Passed`}{' '}
                    · {sampleRun.engine_used}
                  </span>
                )}
              </div>

              {!sampleRun && !runningSample && (
                <p className="text-xs text-ink-muted py-4 text-center">
                  Click <strong>Run Sample Tests</strong> to test against visible sample cases before submitting.
                  Hidden tests run when you click <strong>Submit Battle</strong>.
                </p>
              )}

              {runningSample && (
                <div className="flex items-center justify-center gap-2 text-xs text-focus py-6">
                  <Loader2 size={14} className="animate-spin" />
                  <span>Compiling &amp; testing sample cases...</span>
                </div>
              )}

              {sampleRun && !runningSample && (
                <div className="space-y-2">
                  {sampleRun.compile_error && (
                    <pre className="p-2.5 rounded-lg bg-weak/10 border border-weak/30 text-[11px] font-mono text-weak whitespace-pre-wrap">
                      {sampleRun.compile_error}
                    </pre>
                  )}
                  {sampleRun.results.map((r) => (
                    <div
                      key={r.index}
                      className={`p-2.5 rounded-xl border text-xs space-y-1 ${
                        r.passed
                          ? 'border-good/30 bg-good/8'
                          : 'border-weak/30 bg-weak/8'
                      }`}
                    >
                      <div className="flex items-center justify-between font-mono text-[11px]">
                        <span className={`font-semibold flex items-center gap-1 ${r.passed ? 'text-good' : 'text-weak'}`}>
                          {r.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                          {r.name} · {r.status}
                        </span>
                        <span className="text-ink-muted">{r.time_ms} ms</span>
                      </div>
                      {!r.passed && r.diagnosis && (
                        <p className="text-[11px] text-ink leading-snug">{r.diagnosis}</p>
                      )}
                      {!r.passed && !sampleRun.compile_error && (
                        <div className="grid grid-cols-2 gap-2 pt-1 text-[10px] font-mono">
                          <pre className="p-1.5 rounded bg-surface/80 border border-border overflow-x-auto">
                            Exp: {(r.expected_output || '').trim()}
                          </pre>
                          <pre className="p-1.5 rounded bg-surface/80 border border-border overflow-x-auto">
                            Got: {(r.actual_output || r.stderr || '(empty)').trim()}
                          </pre>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Submit Confirmation Modal */}
        <Dialog.Root open={confirmSubmitOpen} onOpenChange={setConfirmSubmitOpen}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
            <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-4 focus:outline-none">
              <Dialog.Title className="font-heading font-bold text-lg text-ink">
                Submit Code Battle?
              </Dialog.Title>
              <Dialog.Description className="text-xs text-ink-muted leading-relaxed">
                You have attempted <strong className="text-ink">{attemptedCount}</strong> of{' '}
                <strong className="text-ink">{battle.problems.length}</strong> problems. Submitting will compile
                and test every problem against all sample and hidden test cases and save your final score permanently.
              </Dialog.Description>
              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setConfirmSubmitOpen(false)}>
                  Keep Coding
                </Button>
                <Button type="button" disabled={submitting} onClick={() => void handleSubmitBattle(false)}>
                  {submitting ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                  <span>Submit &amp; Grade All</span>
                </Button>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        {/* Leave Arena Confirmation Modal */}
        <Dialog.Root open={confirmLeaveOpen} onOpenChange={setConfirmLeaveOpen}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
            <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-4 focus:outline-none">
              <Dialog.Title className="font-heading font-bold text-lg text-ink">
                Leave Code Battle?
              </Dialog.Title>
              <Dialog.Description className="text-xs text-ink-muted leading-relaxed">
                Your latest code drafts are auto-saved. You can return to the Code Battle hub and resume this
                session from the <strong className="text-ink">History</strong> tab while the timer is still running.
              </Dialog.Description>
              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setConfirmLeaveOpen(false)}>
                  Keep Coding
                </Button>
                <Button type="button" variant="destructive" onClick={handleLeaveToHub}>
                  <ArrowLeft size={14} />
                  <span>Leave to Hub</span>
                </Button>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    );
  }

  // =========================================================================
  // VIEW 2: POST-BATTLE RESULTS & ERROR DIAGNOSIS REPORT
  // =========================================================================
  if (viewMode === 'report' && battle) {
    const ic = battle.integrity_counts;
    const totalEvents =
      ic.tab_switches + ic.copy_blocks + ic.paste_blocks + ic.large_paste_bursts + ic.fullscreen_exits;

    return (
      <div className="h-full overflow-y-auto p-4 md:p-7">
        <div className="max-w-[1160px] mx-auto space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setBattle(null);
                setViewMode('hub');
                setHubTab('history');
              }}
              className="gap-1.5"
            >
              <ArrowLeft size={14} />
              <span>Back to Code Battle</span>
            </Button>
            <Button type="button" size="sm" onClick={() => setSetupOpen(true)} className="gap-1.5">
              <Swords size={14} />
              <span>Start Another Battle</span>
            </Button>
          </div>

          {globalError && (
            <div className="rounded-xl border border-weak/30 bg-weak/10 px-4 py-2.5 text-xs text-weak">
              {globalError}
            </div>
          )}

          {/* Score Summary Card */}
          <Card variant="hero" className="p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-semibold">
                  {battle.status === 'EXPIRED' ? 'Time Expired · Auto-Submitted' : 'Code Battle Report'}
                </p>
                <h2 className="font-heading font-bold text-2xl text-ink mt-0.5">{battle.title}</h2>
                <p className="text-xs text-ink-muted mt-1">
                  Completed in <strong className="text-ink">{formatDuration(battle.duration_seconds)}</strong> ·
                  Language: <strong className="text-ink uppercase font-mono">{battle.language}</strong>
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className={`px-2.5 py-1 rounded-full text-xs font-mono font-semibold border ${DIFF_STYLES[battle.difficulty].badge}`}>
                  {DIFF_STYLES[battle.difficulty].label}
                </span>
                <span
                  className={`px-2.5 py-1 rounded-full text-xs font-mono font-semibold border inline-flex items-center gap-1 ${
                    battle.integrity_status === 'CLEAN'
                      ? 'bg-good/15 text-good border-good/30'
                      : battle.integrity_status === 'WARNING'
                      ? 'bg-spark/15 text-spark border-spark/30'
                      : 'bg-weak/15 text-weak border-weak/30'
                  }`}
                >
                  {battle.integrity_status === 'CLEAN' ? <ShieldCheck size={12} /> : <ShieldAlert size={12} />}
                  Integrity: {battle.integrity_status}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-2xl border border-border bg-surface/80 p-3.5">
                <span className="text-[10px] font-mono uppercase text-ink-muted">Total Score</span>
                <p className="font-heading font-bold text-2xl text-ink mt-0.5">
                  {battle.total_score} <span className="text-xs text-ink-muted font-mono">/ {battle.max_score}</span>
                </p>
              </div>
              <div className="rounded-2xl border border-border bg-surface/80 p-3.5">
                <span className="text-[10px] font-mono uppercase text-ink-muted">Accuracy</span>
                <p className="font-heading font-bold text-2xl text-focus mt-0.5">{battle.accuracy}%</p>
              </div>
              <div className="rounded-2xl border border-border bg-surface/80 p-3.5">
                <span className="text-[10px] font-mono uppercase text-ink-muted">Solved</span>
                <p className="font-heading font-bold text-2xl text-good mt-0.5">
                  {battle.solved_count} <span className="text-xs text-ink-muted font-mono">/ {battle.num_problems}</span>
                </p>
              </div>
              <div className="rounded-2xl border border-border bg-surface/80 p-3.5">
                <span className="text-[10px] font-mono uppercase text-ink-muted">Anti-Copy Events</span>
                <p className="font-heading font-bold text-2xl text-ink mt-0.5">{totalEvents}</p>
                <p className="text-[10px] font-mono text-ink-muted">
                  Tabs: {ic.tab_switches} · Copy/Paste: {ic.copy_blocks + ic.paste_blocks}
                </p>
              </div>
            </div>
          </Card>

          {/* Per-Problem Breakdown */}
          <div className="space-y-3">
            {battle.problems.map((prob, idx) => {
              const sub = battle.submissions.find((s) => s.problem_id === prob.id);
              const isOpen = expandedProblemId === prob.id;
              const verdict = sub?.verdict || 'Not Attempted';
              const aiNote = aiAnalyses[prob.id];

              return (
                <Card key={prob.id} className="overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setExpandedProblemId(isOpen ? null : prob.id)}
                    className="w-full p-4 md:p-5 flex flex-wrap items-center justify-between gap-3 text-left hover:bg-surface-muted/30 transition-colors"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="font-mono font-bold text-xs px-2 py-1 rounded-lg bg-focus/12 text-focus border border-focus/25">
                        P{idx + 1}
                      </span>
                      <div className="min-w-0">
                        <p className="font-heading font-bold text-sm md:text-base text-ink truncate">
                          {cleanProblemText(prob.title)}
                        </p>
                        <p className="text-[11px] font-mono text-ink-muted">
                          {prob.code} · {prob.topic} · {cleanSourceBadge(prob.source_label)}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2.5 flex-shrink-0">
                      <span className={`px-2.5 py-1 rounded-full text-[11px] font-mono font-semibold border ${VERDICT_STYLE[verdict] || VERDICT_STYLE['Not Attempted']}`}>
                        {verdict}
                      </span>
                      <span className="text-xs font-mono font-semibold text-ink">
                        {sub?.passed_cases ?? 0}/{sub?.total_cases ?? prob.total_case_count} cases
                      </span>
                      <span className="text-xs font-mono text-focus font-semibold">
                        {sub?.score ?? 0}/{prob.points} pts
                      </span>
                      {isOpen ? <ChevronUp size={16} className="text-ink-muted" /> : <ChevronDown size={16} className="text-ink-muted" />}
                    </div>
                  </button>

                  {isOpen && (
                    <div className="border-t border-border/70 p-4 md:p-5 space-y-4 bg-canvas/40">
                      {/* Error Analysis & Diagnosis */}
                      <div
                        className={`rounded-xl border p-3.5 text-xs space-y-1.5 ${
                          verdict === 'Accepted'
                            ? 'border-good/30 bg-good/8'
                            : 'border-weak/30 bg-weak/8'
                        }`}
                      >
                        <p className={`font-semibold font-mono uppercase text-[10px] ${verdict === 'Accepted' ? 'text-good' : 'text-weak'}`}>
                          Compiler &amp; Logic Error Diagnosis
                        </p>
                        <p className="text-ink leading-relaxed">
                          {sub?.error_analysis || 'No submission recorded.'}
                        </p>
                        {sub?.compile_output && (
                          <pre className="mt-2 p-2.5 rounded-lg bg-surface border border-border text-[11px] font-mono text-weak whitespace-pre-wrap overflow-x-auto">
                            {sub.compile_output}
                          </pre>
                        )}
                        {sub?.stderr && (
                          <pre className="mt-2 p-2.5 rounded-lg bg-surface border border-border text-[11px] font-mono text-spark whitespace-pre-wrap overflow-x-auto">
                            {sub.stderr}
                          </pre>
                        )}
                      </div>

                      {/* Test Case Grid */}
                      {sub && sub.test_results.length > 0 && (
                        <div className="space-y-2">
                          <h4 className="text-xs font-mono uppercase tracking-wider text-ink-muted font-semibold">
                            Test Case Results ({sub.passed_cases}/{sub.total_cases})
                          </h4>
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                            {sub.test_results.map((tc) => (
                              <div
                                key={tc.index}
                                className={`rounded-xl border p-2.5 text-xs space-y-1 ${
                                  tc.passed ? 'border-good/25 bg-good/5' : 'border-weak/25 bg-weak/5'
                                }`}
                              >
                                <div className="flex items-center justify-between font-mono text-[11px]">
                                  <span className={`font-semibold flex items-center gap-1 ${tc.passed ? 'text-good' : 'text-weak'}`}>
                                    {tc.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                                    {tc.name} · {tc.status}
                                  </span>
                                  <span className="text-ink-muted">{tc.time_ms} ms</span>
                                </div>
                                {!tc.passed && (tc.expected_output || tc.expected_preview) && (
                                  <p className="font-mono text-[10px] text-ink-muted break-words">
                                    Expected: <span className="text-good">{(tc.expected_output || tc.expected_preview || '').trim()}</span> · Got:{' '}
                                    <span className="text-weak">{(tc.actual_output || tc.actual_preview || tc.stderr || '(empty)').trim()}</span>
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Complexity & Editorial Hint */}
                      <div className="rounded-xl border border-focus/20 bg-focus/6 p-3.5 text-xs space-y-1">
                        <p className="font-mono uppercase text-[10px] text-focus font-semibold">
                          Complexity Target &amp; Approach
                        </p>
                        {prob.complexity_hint && (
                          <p className="font-mono text-ink font-semibold">{cleanProblemText(prob.complexity_hint)}</p>
                        )}
                        {prob.editorial_hint && <p className="text-ink-muted">{cleanProblemText(prob.editorial_hint)}</p>}
                      </div>

                      {/* Submitted Code */}
                      {sub?.code && (
                        <div className="space-y-1.5">
                          <span className="text-[10px] font-mono uppercase text-ink-muted font-semibold">
                            Your Submitted Code ({sub.language})
                          </span>
                          <pre className="p-3 rounded-xl border border-border bg-[#121020] text-[#ece9f9] text-xs font-mono overflow-x-auto max-h-64 whitespace-pre">
                            {sub.code}
                          </pre>
                        </div>
                      )}

                      {/* Actions */}
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={analyzingProbId === prob.id}
                          onClick={() => void handleAnalyzeProblem(prob.id)}
                          className="gap-1.5 border-focus/35 text-focus hover:bg-focus/10"
                        >
                          {analyzingProbId === prob.id ? (
                            <Loader2 size={13} className="animate-spin" />
                          ) : (
                            <Sparkles size={13} />
                          )}
                          <span>AI Code Analysis &amp; Fix</span>
                        </Button>
                        {onAskTutor && (
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              onAskTutor(
                                `Help me understand and optimize "${prob.title}" (${prob.topic}, ${prob.difficulty} level). My verdict was "${verdict}" (${sub?.error_analysis || ''}).`
                              )
                            }
                            className="gap-1.5"
                          >
                            <span>Discuss in AI Tutor</span>
                            <ExternalLink size={12} />
                          </Button>
                        )}
                      </div>

                      {aiNote && (
                        <div className="rounded-xl border border-focus/30 bg-surface p-4 space-y-2">
                          <div className="flex items-center justify-between text-[10px] font-mono text-focus uppercase font-semibold">
                            <span>AI Mentor Code Review</span>
                            <span>{aiNote.model}</span>
                          </div>
                          <MarkdownContent content={aiNote.text} />
                        </div>
                      )}
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // =========================================================================
  // VIEW 3: CODE BATTLE HUB / LOBBY (+ Participate Setup Modal)
  // =========================================================================
  return (
    <div className="h-full overflow-y-auto p-4 md:p-7">
      <div className="max-w-[1280px] mx-auto space-y-5">
        {/* Hero Banner */}
        <Card variant="hero" className="p-6 md:p-7 flex flex-col md:flex-row md:items-center justify-between gap-5">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono bg-focus/12 text-focus border border-focus/25 font-semibold">
              <Swords size={12} />
              <span>Competitive Coding Arena · Anti-Copy Mode</span>
            </div>
            <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
              Code Battle
            </h2>
            <p className="text-xs md:text-sm text-ink-muted leading-relaxed">
              Sharpen logical thinking, problem solving, and code analysis with timed competitive coding
              challenges from your Basic, Medium &amp; Hard interview checklist <strong>plus</strong> online
              competitive problems. Copying and pasting are blocked during live battles, and every
              submission is compiled, tested against hidden cases, diagnosed for errors, and saved.
            </p>
          </div>
          <Button
            type="button"
            size="lg"
            onClick={() => {
              setSetupError(null);
              setSetupOpen(true);
            }}
            className="gap-2 rounded-2xl px-6 shadow-md flex-shrink-0"
          >
            <Swords size={18} />
            <span>Participate</span>
          </Button>
        </Card>

        {globalError && (
          <div className="rounded-xl border border-weak/30 bg-weak/10 px-4 py-2.5 text-xs text-weak">
            {globalError}
          </div>
        )}

        {/* Stats Row */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          <Card className="p-4">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              Battles Completed
            </span>
            <p className="font-heading font-bold text-2xl text-ink mt-1">
              {catalog?.user_stats.battles_completed ?? 0}
            </p>
          </Card>
          <Card className="p-4">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              Problems Solved
            </span>
            <p className="font-heading font-bold text-2xl text-good mt-1">
              {catalog?.user_stats.problems_solved ?? 0}
              <span className="text-xs font-mono text-ink-muted font-normal">
                {' '}/ {catalog?.total_problems ?? 57}
              </span>
            </p>
          </Card>
          <Card className="p-4">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              Best Battle Score
            </span>
            <p className="font-heading font-bold text-2xl text-focus mt-1">
              {catalog?.user_stats.best_score ?? 0}
            </p>
          </Card>
          <Card className="p-4">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              Avg Accuracy
            </span>
            <p className="font-heading font-bold text-2xl text-spark mt-1">
              {catalog?.user_stats.avg_accuracy ?? 0}%
            </p>
          </Card>
        </div>

        {/* Sub-Tabs */}
        <div className="flex flex-wrap items-center gap-2 border-b border-border/70 pb-2">
          {([
            { id: 'overview', label: 'Problem Bank & Checklist', icon: Layers },
            { id: 'history', label: `Battle History (${history.length})`, icon: History },
            { id: 'leaderboard', label: 'Leaderboard', icon: Trophy },
          ] as const).map((t) => {
            const active = hubTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setHubTab(t.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 border transition-colors ${
                  active
                    ? 'bg-focus/15 border-focus/35 text-focus'
                    : 'bg-surface/60 border-border text-ink-muted hover:text-ink'
                }`}
              >
                <t.icon size={13} />
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>

        {loadingHub ? (
          <div className="flex items-center justify-center py-12 gap-2 text-xs text-ink-muted">
            <Loader2 size={16} className="animate-spin text-focus" />
            <span>Loading Code Battle problem bank...</span>
          </div>
        ) : hubTab === 'overview' ? (
          <div className="space-y-4">
            {/* Difficulty Cards */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {(['low', 'medium', 'high'] as CodeBattleDifficulty[]).map((diff) => {
                const meta = catalog?.difficulty_meta?.[diff];
                const cnt = catalog?.by_difficulty?.[diff] ?? 0;
                return (
                  <Card key={diff} className="p-5 flex flex-col justify-between gap-3">
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${DIFF_STYLES[diff].badge}`}>
                          {DIFF_STYLES[diff].label}
                        </span>
                        <span className="text-xs font-mono text-ink-muted">{cnt} runnable</span>
                      </div>
                      <p className="text-xs text-ink-muted leading-relaxed">{meta?.description}</p>
                      <p className="text-[11px] font-mono text-ink">
                        {meta?.points} pts/problem · {meta?.minutes_per_problem} min/problem
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSetupDiff(diff);
                        setSetupOpen(true);
                      }}
                      className="w-full"
                    >
                      Battle at {diff.toUpperCase()} Level
                    </Button>
                  </Card>
                );
              })}
            </div>

            {/* Source breakdown + Checklist */}
            <Card className="p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-heading font-bold text-base text-ink">
                    Interview Checklist Coverage ({catalog?.checklist_total ?? 57} Topics)
                  </h3>
                  <p className="text-[11px] text-ink-muted">
                    Checklist bank: {catalog?.by_source?.checklist ?? 0} · Online classics:{' '}
                    {catalog?.by_source?.online_classic ?? 0} · AI + Online generated:{' '}
                    {catalog?.by_source?.ai_web ?? 0}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  {(['all', 'low', 'medium', 'high'] as const).map((f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setChecklistFilter(f)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-mono uppercase border transition-colors ${
                        checklistFilter === f
                          ? 'bg-focus text-white border-focus'
                          : 'bg-surface border-border text-ink-muted hover:text-ink'
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2 max-h-[340px] overflow-y-auto pr-1">
                {filteredChecklist.map((item, idx) => (
                  <div
                    key={`${item.difficulty}-${idx}`}
                    className="rounded-xl border border-border/70 bg-canvas/60 px-3 py-2 flex items-start justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-medium text-ink truncate" title={item.title}>
                        {item.title}
                      </p>
                      <p className="text-[10px] font-mono text-ink-muted">
                        {item.topic} · {item.difficulty.toUpperCase()}
                      </p>
                    </div>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase flex-shrink-0 border ${
                        item.solved
                          ? 'bg-good/15 text-good border-good/30'
                          : item.runnable
                          ? 'bg-focus/12 text-focus border-focus/25'
                          : 'bg-surface-muted text-ink-muted border-border'
                      }`}
                    >
                      {item.solved ? 'Solved' : item.runnable ? 'Ready' : 'AI Topic'}
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        ) : hubTab === 'history' ? (
          <Card className="p-5">
            {history.length === 0 ? (
              <div className="text-center py-10 space-y-2">
                <p className="text-sm text-ink-muted">No Code Battles taken yet.</p>
                <Button type="button" size="sm" onClick={() => setSetupOpen(true)}>
                  Start Your First Battle
                </Button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {history.map((h) => (
                  <div
                    key={h.id}
                    className="rounded-2xl border border-border/70 bg-canvas/55 p-4 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-heading font-bold text-sm text-ink">{h.title}</span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${DIFF_STYLES[h.difficulty].badge}`}>
                          {h.difficulty.toUpperCase()}
                        </span>
                        <Badge variant={h.status === 'IN_PROGRESS' ? 'warning' : 'secondary'}>
                          {h.status}
                        </Badge>
                      </div>
                      <p className="text-[11px] font-mono text-ink-muted">
                        {h.language.toUpperCase()} · Solved {h.solved_count}/{h.num_problems} · Accuracy{' '}
                        {h.accuracy}% · Integrity: {h.integrity_status}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="text-right font-mono">
                        <p className="text-sm font-bold text-focus">
                          {h.total_score}/{h.max_score}
                        </p>
                        <p className="text-[10px] text-ink-muted">
                          {h.status === 'IN_PROGRESS' ? 'Active' : formatDuration(h.duration_seconds)}
                        </p>
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant={h.status === 'IN_PROGRESS' ? 'default' : 'outline'}
                        onClick={() => void handleOpenAttempt(h.id)}
                      >
                        {h.status === 'IN_PROGRESS' ? 'Resume' : 'View Report'}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        ) : (
          <Card className="p-5 overflow-x-auto">
            {leaderboard.length === 0 ? (
              <p className="text-sm text-ink-muted text-center py-8">
                Complete a Code Battle to appear on the leaderboard!
              </p>
            ) : (
              <table className="w-full text-xs text-left">
                <thead className="border-b border-border text-[10px] font-mono uppercase text-ink-muted">
                  <tr>
                    <th className="py-2 pr-4">Rank</th>
                    <th className="py-2 pr-4">Student</th>
                    <th className="py-2 pr-4">Points</th>
                    <th className="py-2 pr-4">Solved</th>
                    <th className="py-2 pr-4">Avg Accuracy</th>
                    <th className="py-2">Battles</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/60">
                  {leaderboard.map((row) => (
                    <tr key={row.username} className="hover:bg-surface-muted/30">
                      <td className="py-2.5 pr-4 font-mono font-bold text-focus">#{row.rank}</td>
                      <td className="py-2.5 pr-4 font-semibold text-ink">@{row.username}</td>
                      <td className="py-2.5 pr-4 font-mono font-bold text-ink">{row.total_points}</td>
                      <td className="py-2.5 pr-4 font-mono text-good">{row.total_solved}</td>
                      <td className="py-2.5 pr-4 font-mono text-ink-muted">{row.avg_accuracy}%</td>
                      <td className="py-2.5 font-mono text-ink-muted">{row.battles}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        )}
      </div>

      {/* Participate Setup Modal */}
      <Dialog.Root open={setupOpen} onOpenChange={setSetupOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[94vw] max-w-lg max-h-[90vh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-5 focus:outline-none">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Dialog.Title className="font-heading font-bold text-xl text-ink flex items-center gap-2">
                  <Swords size={19} className="text-focus" />
                  <span>Configure Your Code Battle</span>
                </Dialog.Title>
                <Dialog.Description className="text-xs text-ink-muted mt-1">
                  Choose problem count, difficulty level, source mix, and time limit.
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close setup"
                  className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted"
                >
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>

            {setupError && (
              <div className="rounded-xl border border-weak/30 bg-weak/10 px-3 py-2 text-xs text-weak">
                {setupError}
              </div>
            )}

            {/* 1. Number of Problems */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-ink">
                Number of problems to solve
              </label>
              <div className="grid grid-cols-6 gap-2">
                {[1, 2, 3, 4, 5, 6].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setSetupCount(n)}
                    className={`py-2 rounded-xl border font-mono font-bold text-sm transition-colors ${
                      setupCount === n
                        ? 'bg-focus text-white border-focus shadow-sm'
                        : 'bg-canvas border-border text-ink hover:border-focus/40'
                    }`}
                  >
                    {n}
                  </button>
                ))}
              </div>
            </div>

            {/* 2. Difficulty Level */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-ink">Difficulty level</label>
              <div className="grid grid-cols-3 gap-2">
                {(['low', 'medium', 'high'] as CodeBattleDifficulty[]).map((diff) => {
                  const selected = setupDiff === diff;
                  return (
                    <button
                      key={diff}
                      type="button"
                      onClick={() => setSetupDiff(diff)}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        selected
                          ? DIFF_STYLES[diff].ring + ' border-2'
                          : 'bg-canvas border-border hover:border-focus/35'
                      }`}
                    >
                      <span className="font-mono font-bold text-xs uppercase text-ink block">
                        {diff}
                      </span>
                      <span className="text-[10px] text-ink-muted block mt-0.5">
                        {diff === 'low' ? 'Basic · 12m/q' : diff === 'medium' ? 'DSA · 22m/q' : 'Hard · 32m/q'}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 3. Challenge Source Mode */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-ink">Question Source</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setSetupGenMode('smart_mix')}
                  className={`p-3 rounded-xl border text-left transition-colors ${
                    setupGenMode === 'smart_mix'
                      ? 'border-focus bg-focus/10'
                      : 'border-border bg-canvas hover:border-focus/35'
                  }`}
                >
                  <p className="text-xs font-semibold text-ink flex items-center gap-1.5">
                    <Flame size={13} className="text-focus" />
                    <span>Smart Mix</span>
                  </p>
                  <p className="text-[10px] text-ink-muted mt-0.5">
                    Checklist + Online Classics (instant, verified tests).
                  </p>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setSetupIncludeOnline(true);
                    setSetupGenMode('ai_online');
                  }}
                  className={`p-3 rounded-xl border text-left transition-colors ${
                    setupGenMode === 'ai_online'
                      ? 'border-focus bg-focus/10'
                      : 'border-border bg-canvas hover:border-focus/35'
                  }`}
                >
                  <p className="text-xs font-semibold text-ink flex items-center gap-1.5">
                    <Globe size={13} className="text-focus" />
                    <span>Live AI + Online</span>
                  </p>
                  <p className="text-[10px] text-ink-muted mt-0.5">
                    Adds a fresh web-inspired, verified competitive problem.
                  </p>
                </button>
              </div>
              <label className="flex items-center gap-2 text-xs text-ink-muted pt-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={setupIncludeOnline}
                  onChange={(e) => setSetupIncludeOnline(e.target.checked)}
                  className="accent-focus"
                />
                <span>Include online competitive problems beyond the checklist PDF</span>
              </label>
            </div>

            {/* 4. Language & Time Limit */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-ink">Primary Language</label>
                <select
                  value={setupLang}
                  onChange={(e) => setSetupLang(e.target.value)}
                  className="w-full rounded-xl bg-canvas border border-border px-3 py-2 text-xs text-ink focus:outline-none focus:border-focus"
                >
                  {(catalog?.languages || []).map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.label} ({l.version_label})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-ink">
                  Time Limit (default: {defaultTimeMins} min)
                </label>
                <input
                  type="number"
                  min={5}
                  max={240}
                  value={setupCustomMins}
                  onChange={(e) => setSetupCustomMins(e.target.value)}
                  placeholder={`${defaultTimeMins} minutes`}
                  className="w-full rounded-xl bg-canvas border border-border px-3 py-2 text-xs font-mono text-ink focus:outline-none focus:border-focus"
                />
              </div>
            </div>

            {/* 5. Anti-Copy Mode */}
            <label className="flex items-start gap-2.5 rounded-xl border border-focus/25 bg-focus/6 p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={setupAntiCopy}
                onChange={(e) => setSetupAntiCopy(e.target.checked)}
                className="accent-focus mt-0.5"
              />
              <div className="text-xs">
                <p className="font-semibold text-ink flex items-center gap-1.5">
                  <ShieldCheck size={13} className="text-focus" />
                  <span>Anti-Copy Exam Mode</span>
                </p>
                <p className="text-[11px] text-ink-muted mt-0.5">
                  Blocks copy, cut, paste, right-click &amp; drag-drop, and logs tab switches, window blur &amp;
                  fullscreen exits.
                </p>
              </div>
            </label>

            <div className="flex items-center justify-end gap-2 pt-1">
              <Button type="button" variant="outline" onClick={() => setSetupOpen(false)}>
                Cancel
              </Button>
              <Button
                type="button"
                disabled={starting}
                onClick={() => void handleStartBattle()}
                className="gap-2"
              >
                {starting ? <Loader2 size={14} className="animate-spin" /> : <Swords size={14} />}
                <span>
                  {starting
                    ? setupGenMode === 'ai_online'
                      ? 'Preparing & Verifying Online Problem...'
                      : 'Starting Battle...'
                    : 'Start Code Battle'}
                </span>
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
};
