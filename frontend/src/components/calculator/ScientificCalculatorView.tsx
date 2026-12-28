import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import * as Popover from '@radix-ui/react-popover';
import * as Dialog from '@radix-ui/react-dialog';
import {
  Atom,
  Check,
  Copy,
  Delete,
  History,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  AngleMode,
  MATH_CONSTANTS,
  NumberFormatMode,
  evaluateExpression,
  formatCalcNumber,
} from './mathEngine';
import { EngineeringPanels, EngineeringSubTab } from './EngineeringPanels';

export type CalcMode = 'basic' | 'scientific' | 'engineering';
export type HistoryCategory = 'Basic' | 'Sci' | 'Complex' | 'Matrix' | 'Stats' | 'Solver' | 'Base';

export interface CalcHistoryItem {
  id: string;
  category: HistoryCategory;
  expression: string;
  result: string;
  angleMode?: AngleMode;
  timestamp: number;
}

interface ScientificCalculatorViewProps {
  storageScope?: string;
  onAskTutor?: (prompt: string) => void;
}

const MAX_HISTORY = 120;

function readHistory(storageKey: string): CalcHistoryItem[] {
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(0, MAX_HISTORY) : [];
  } catch {
    return [];
  }
}

export const ScientificCalculatorView: React.FC<ScientificCalculatorViewProps> = ({
  storageScope = 'default',
  onAskTutor,
}) => {
  const storageKey = `asip_sci_calc_history_v1_${storageScope}`;

  const [mode, setMode] = useState<CalcMode>('scientific');
  const [engTab, setEngTab] = useState<EngineeringSubTab>('complex');
  const [angleMode, setAngleMode] = useState<AngleMode>('DEG');
  const [formatMode, setFormatMode] = useState<NumberFormatMode>('STD');
  const [isSecond, setIsSecond] = useState(false);
  const [isHyp, setIsHyp] = useState(false);

  const [expression, setExpression] = useState('');
  const [justEvaluated, setJustEvaluated] = useState(false);
  const [lastAns, setLastAns] = useState(0);
  const [evalError, setEvalError] = useState('');
  const [copiedResult, setCopiedResult] = useState(false);

  const [history, setHistory] = useState<CalcHistoryItem[]>(() => readHistory(storageKey));
  const [historyOpen, setHistoryOpen] = useState(true);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);
  const [historySearch, setHistorySearch] = useState('');
  const [historyFilter, setHistoryFilter] = useState<'All' | HistoryCategory>('All');
  const [confirmClear, setConfirmClear] = useState(false);

  const exprInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setHistory(readHistory(storageKey));
  }, [storageKey]);

  useEffect(() => {
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(history.slice(0, MAX_HISTORY)));
    } catch {
      // ignore storage quota
    }
  }, [history, storageKey]);

  const recordHistory = useCallback(
    (category: HistoryCategory, expr: string, result: string, angle?: AngleMode) => {
      const entry: CalcHistoryItem = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        category,
        expression: expr,
        result,
        angleMode: angle,
        timestamp: Date.now(),
      };
      setHistory((prev) => [entry, ...prev].slice(0, MAX_HISTORY));
    },
    []
  );

  // Live preview evaluation (zero side effects)
  const livePreview = useMemo(() => {
    const trimmed = expression.trim();
    if (!trimmed) return { text: '', ok: false };
    try {
      const val = evaluateExpression(trimmed, { angleMode, ans: lastAns });
      return { text: formatCalcNumber(val, formatMode, 12), ok: true, numeric: val };
    } catch {
      return { text: '', ok: false };
    }
  }, [expression, angleMode, lastAns, formatMode]);

  // Inline ticker matches reference image: last 3 Basic/Sci calculations inside display
  const tickerItems = useMemo(
    () => history.filter((h) => h.category === 'Basic' || h.category === 'Sci').slice(0, 3).reverse(),
    [history]
  );

  const filteredHistory = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    return history.filter((item) => {
      if (historyFilter !== 'All' && item.category !== historyFilter) return false;
      if (!q) return true;
      return (
        item.expression.toLowerCase().includes(q) ||
        item.result.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
      );
    });
  }, [history, historySearch, historyFilter]);

  const insertToken = (token: string, opts?: { replaceOnFresh?: boolean }) => {
    setEvalError('');
    setExpression((prev) => {
      if (justEvaluated && opts?.replaceOnFresh) {
        setJustEvaluated(false);
        return token;
      }
      if (justEvaluated && /^[+\-×÷*/^%!,)]/.test(token.trim())) {
        setJustEvaluated(false);
        return prev + token;
      }
      setJustEvaluated(false);
      return prev + token;
    });
  };

  const handleClear = () => {
    setExpression('');
    setEvalError('');
    setJustEvaluated(false);
  };

  const handleBackspace = () => {
    setEvalError('');
    setJustEvaluated(false);
    setExpression((prev) => {
      if (!prev) return '';
      // Remove trailing function names cleanly when deleting
      const fnMatch = prev.match(/(asin|acos|atan|acsc|asec|acot|sinh|cosh|tanh|asinh|acosh|atanh|log10|log2|sqrt|cbrt|floor|ceil|round|recip|sin|cos|tan|csc|sec|cot|log|ln|abs|mod|nPr|nCr|Ans|rand)\(?$/);
      if (fnMatch) return prev.slice(0, -fnMatch[0].length);
      return prev.slice(0, -1);
    });
  };

  const handleEvaluate = useCallback(() => {
    const trimmed = expression.trim();
    if (!trimmed) return;
    try {
      const val = evaluateExpression(trimmed, { angleMode, ans: lastAns });
      const formatted = formatCalcNumber(val, formatMode, 12);
      setLastAns(val);
      setEvalError('');
      const cat: HistoryCategory = mode === 'basic' ? 'Basic' : 'Sci';
      recordHistory(cat, trimmed, formatted, angleMode);
      setExpression(formatted);
      setJustEvaluated(true);
    } catch (err: any) {
      setEvalError(err?.message || 'Invalid expression.');
    }
  }, [expression, angleMode, lastAns, formatMode, mode, recordHistory]);

  const handleReciprocal = () => {
    setEvalError('');
    setExpression((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return '1÷(';
      return `recip(${trimmed})`;
    });
    setJustEvaluated(false);
  };

  const handleAbsWrap = () => {
    setEvalError('');
    setExpression((prev) => {
      const trimmed = prev.trim();
      if (!trimmed || justEvaluated) {
        setJustEvaluated(false);
        return trimmed ? `|${trimmed}|` : 'abs(';
      }
      return prev + 'abs(';
    });
  };

  const handleCopyResult = () => {
    const target = livePreview.ok ? livePreview.text : expression;
    if (!target) return;
    void navigator.clipboard.writeText(target).then(() => {
      setCopiedResult(true);
      window.setTimeout(() => setCopiedResult(false), 1400);
    });
  };

  const handleReuseEntry = (item: CalcHistoryItem, useResult = false) => {
    if (item.category === 'Basic' || item.category === 'Sci') {
      setMode(item.category === 'Basic' ? 'basic' : 'scientific');
      setExpression(useResult ? item.result : item.expression);
      setJustEvaluated(false);
      setEvalError('');
      setMobileHistoryOpen(false);
      window.setTimeout(() => exprInputRef.current?.focus(), 30);
      return;
    }
    if (item.category === 'Complex') { setMode('engineering'); setEngTab('complex'); }
    else if (item.category === 'Matrix') { setMode('engineering'); setEngTab('matrices'); }
    else if (item.category === 'Stats') { setMode('engineering'); setEngTab('statistics'); }
    else if (item.category === 'Solver') { setMode('engineering'); setEngTab('equations'); }
    else if (item.category === 'Base') { setMode('engineering'); setEngTab('bases'); }
    setMobileHistoryOpen(false);
  };

  // Global keyboard handler when in Basic/Scientific mode & not focused inside another field
  useEffect(() => {
    if (mode === 'engineering') return;
    const onKeyDown = (e: KeyboardEvent) => {
      const active = document.activeElement as HTMLElement | null;
      const isExprInput = active === exprInputRef.current;
      const isOtherEditable =
        active &&
        !isExprInput &&
        (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable);
      if (isOtherEditable || e.ctrlKey || e.metaKey || e.altKey) return;

      if (e.key === 'Enter' || e.key === '=') {
        e.preventDefault();
        handleEvaluate();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        handleClear();
      } else if (!isExprInput) {
        if (e.key === 'Backspace') {
          e.preventDefault();
          handleBackspace();
        } else if (/^[0-9.()!%+\-*/^]$/.test(e.key)) {
          e.preventDefault();
          const map: Record<string, string> = { '*': '×', '/': '÷', '-': '−' };
          insertToken(map[e.key] || e.key, { replaceOnFresh: /^[0-9.]$/.test(e.key) });
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mode, handleEvaluate, expression, justEvaluated]);

  const cycleFormat = () => {
    setFormatMode((prev) => (prev === 'STD' ? 'SCI' : prev === 'SCI' ? 'ENG' : 'STD'));
  };

  // Reusable tactile circular-pill button matching the uploaded reference aesthetic
  const keyBase =
    'select-none rounded-full font-semibold transition-all active:scale-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40 flex items-center justify-center border';
  const numKeyCls = `${keyBase} ${mode === 'scientific' ? 'h-11 sm:h-12 text-base sm:text-lg' : 'h-14 sm:h-16 text-lg sm:text-xl'} bg-surface/90 dark:bg-[#231e36] border-border/80 text-ink hover:bg-surface-muted dark:hover:bg-[#2e2747] shadow-sm`;
  const utilKeyCls = `${keyBase} ${mode === 'scientific' ? 'h-11 sm:h-12 text-sm sm:text-base' : 'h-14 sm:h-16 text-base sm:text-lg'} bg-surface-muted/90 dark:bg-[#2e2746] border-border/80 text-ink hover:bg-focus/15 hover:border-focus/30 shadow-sm`;
  const opKeyCls = `${keyBase} ${mode === 'scientific' ? 'h-11 sm:h-12 text-lg sm:text-xl' : 'h-14 sm:h-16 text-xl sm:text-2xl'} bg-focus/12 dark:bg-[#332a52] border-focus/25 text-focus hover:bg-focus/20 shadow-sm`;
  const eqKeyCls = `${keyBase} ${mode === 'scientific' ? 'h-11 sm:h-12 text-xl' : 'h-14 sm:h-16 text-2xl'} bg-focus hover:bg-focus-hover border-focus text-white shadow-md shadow-focus/25`;
  const sciKeyCls = `${keyBase} h-9 sm:h-10 text-[11px] sm:text-xs font-mono bg-surface/80 dark:bg-[#1e1930] border-border/75 text-ink hover:border-focus/40 hover:bg-focus/10 hover:text-focus px-1`;
  const sciToggleCls = (active: boolean) =>
    `${keyBase} h-9 sm:h-10 text-[11px] sm:text-xs font-mono px-1 ${
      active
        ? 'bg-focus text-white border-focus shadow-sm'
        : 'bg-surface-muted/80 dark:bg-[#292240] border-border/80 text-ink-muted hover:text-ink'
    }`;

  const historyContent = (
    <div className="flex flex-col h-full min-h-0">
      <div className="flex items-center justify-between gap-2 pb-3 border-b border-border/70">
        <div className="flex items-center gap-2">
          <History size={15} className="text-focus" />
          <span className="font-heading font-bold text-sm text-ink">History</span>
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-surface-muted text-ink-muted border border-border">
            {history.length}
          </span>
        </div>
        {history.length > 0 && (
          confirmClear ? (
            <div className="flex items-center gap-1.5 text-[11px]">
              <button
                type="button"
                onClick={() => {
                  setHistory([]);
                  setConfirmClear(false);
                }}
                className="px-2 py-0.5 rounded-lg bg-weak text-white font-semibold"
              >
                Clear
              </button>
              <button
                type="button"
                onClick={() => setConfirmClear(false)}
                className="px-2 py-0.5 rounded-lg border border-border text-ink-muted"
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmClear(true)}
              className="text-[11px] font-semibold text-ink-muted hover:text-weak inline-flex items-center gap-1"
            >
              <Trash2 size={12} /> Clear
            </button>
          )
        )}
      </div>

      {/* Search & Category Filters */}
      <div className="py-2.5 space-y-2 border-b border-border/60">
        <div className="relative">
          <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-muted" />
          <input
            type="text"
            value={historySearch}
            onChange={(e) => setHistorySearch(e.target.value)}
            placeholder="Search calculations..."
            className="w-full pl-8 pr-3 py-1.5 rounded-xl border border-border bg-canvas/80 text-xs text-ink focus:outline-none focus:border-focus"
          />
        </div>
        <div className="flex flex-wrap gap-1">
          {(['All', 'Basic', 'Sci', 'Complex', 'Matrix', 'Stats', 'Solver', 'Base'] as const).map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setHistoryFilter(cat)}
              className={`px-2 py-0.5 rounded-lg text-[10px] font-mono font-semibold transition-colors ${
                historyFilter === cat
                  ? 'bg-focus text-white'
                  : 'bg-surface-muted/70 text-ink-muted hover:text-ink'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Scrollable Entries */}
      <div className="flex-1 overflow-y-auto pt-2.5 space-y-2 pr-0.5">
        {filteredHistory.length === 0 ? (
          <div className="text-center py-10 text-xs text-ink-muted space-y-1">
            <p>No calculations yet.</p>
            <p className="text-[11px] opacity-80">Press = to save results automatically.</p>
          </div>
        ) : (
          filteredHistory.map((item) => (
            <div
              key={item.id}
              className="group p-2.5 rounded-xl border border-border/75 bg-surface/75 hover:border-focus/40 transition-colors space-y-1"
            >
              <div className="flex items-center justify-between gap-2 text-[10px] font-mono text-ink-muted">
                <div className="flex items-center gap-1.5">
                  <span className="px-1.5 py-0.5 rounded bg-focus/10 text-focus uppercase">{item.category}</span>
                  {item.angleMode && <span>{item.angleMode}</span>}
                </div>
                <button
                  type="button"
                  aria-label="Delete history entry"
                  onClick={() => setHistory((prev) => prev.filter((x) => x.id !== item.id))}
                  className="opacity-70 md:opacity-0 md:group-hover:opacity-100 p-0.5 rounded text-ink-muted hover:text-weak transition-opacity"
                >
                  <Trash2 size={11} />
                </button>
              </div>

              <button
                type="button"
                onClick={() => handleReuseEntry(item, false)}
                className="w-full text-left font-mono text-xs text-ink-muted hover:text-ink break-all"
                title="Click to reuse expression"
              >
                {item.expression}
              </button>

              <div className="flex items-center justify-between gap-2 pt-0.5">
                <button
                  type="button"
                  onClick={() => handleReuseEntry(item, true)}
                  className="font-mono text-sm font-bold text-ink hover:text-focus truncate text-left"
                  title="Click to insert result"
                >
                  = {item.result}
                </button>
                <button
                  type="button"
                  onClick={() => void navigator.clipboard.writeText(item.result)}
                  className="p-1 text-ink-muted hover:text-ink flex-shrink-0"
                  title="Copy result"
                >
                  <Copy size={11} />
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );

  const basicKeypad = (
    <div className="grid grid-cols-4 gap-2.5 sm:gap-3">
      <button type="button" onClick={handleClear} className={utilKeyCls} aria-label="All Clear">AC</button>
      <button type="button" onClick={() => insertToken('%')} className={utilKeyCls} aria-label="Percent">%</button>
      <button type="button" onClick={handleBackspace} className={utilKeyCls} aria-label="Backspace">
        <Delete size={20} />
      </button>
      <button type="button" onClick={() => insertToken('÷')} className={opKeyCls} aria-label="Divide">÷</button>

      <button type="button" onClick={() => insertToken('7', { replaceOnFresh: true })} className={numKeyCls}>7</button>
      <button type="button" onClick={() => insertToken('8', { replaceOnFresh: true })} className={numKeyCls}>8</button>
      <button type="button" onClick={() => insertToken('9', { replaceOnFresh: true })} className={numKeyCls}>9</button>
      <button type="button" onClick={() => insertToken('×')} className={opKeyCls} aria-label="Multiply">×</button>

      <button type="button" onClick={() => insertToken('4', { replaceOnFresh: true })} className={numKeyCls}>4</button>
      <button type="button" onClick={() => insertToken('5', { replaceOnFresh: true })} className={numKeyCls}>5</button>
      <button type="button" onClick={() => insertToken('6', { replaceOnFresh: true })} className={numKeyCls}>6</button>
      <button type="button" onClick={() => insertToken('−')} className={opKeyCls} aria-label="Subtract">−</button>

      <button type="button" onClick={() => insertToken('1', { replaceOnFresh: true })} className={numKeyCls}>1</button>
      <button type="button" onClick={() => insertToken('2', { replaceOnFresh: true })} className={numKeyCls}>2</button>
      <button type="button" onClick={() => insertToken('3', { replaceOnFresh: true })} className={numKeyCls}>3</button>
      <button type="button" onClick={() => insertToken('+')} className={opKeyCls} aria-label="Add">+</button>

      <button type="button" onClick={() => insertToken('00', { replaceOnFresh: true })} className={numKeyCls}>00</button>
      <button type="button" onClick={() => insertToken('0', { replaceOnFresh: true })} className={numKeyCls}>0</button>
      <button type="button" onClick={() => insertToken('.', { replaceOnFresh: true })} className={numKeyCls}>.</button>
      <button type="button" onClick={handleEvaluate} className={eqKeyCls} aria-label="Equals">=</button>
    </div>
  );

  const scientificMatrix = (
    <div className="grid grid-cols-6 gap-2">
      {/* Row 1: Mode toggles + Trig / Inverse / Hyperbolic */}
      <button type="button" onClick={() => setIsSecond((v) => !v)} className={sciToggleCls(isSecond)}>2nd</button>
      <button type="button" onClick={() => setIsHyp((v) => !v)} className={sciToggleCls(isHyp)}>hyp</button>
      <button
        type="button"
        onClick={() => insertToken(isHyp ? (isSecond ? 'asinh(' : 'sinh(') : isSecond ? 'asin(' : 'sin(', { replaceOnFresh: true })}
        className={sciKeyCls}
      >
        {isHyp ? (isSecond ? 'sinh⁻¹' : 'sinh') : isSecond ? 'sin⁻¹' : 'sin'}
      </button>
      <button
        type="button"
        onClick={() => insertToken(isHyp ? (isSecond ? 'acosh(' : 'cosh(') : isSecond ? 'acos(' : 'cos(', { replaceOnFresh: true })}
        className={sciKeyCls}
      >
        {isHyp ? (isSecond ? 'cosh⁻¹' : 'cosh') : isSecond ? 'cos⁻¹' : 'cos'}
      </button>
      <button
        type="button"
        onClick={() => insertToken(isHyp ? (isSecond ? 'atanh(' : 'tanh(') : isSecond ? 'atan(' : 'tan(', { replaceOnFresh: true })}
        className={sciKeyCls}
      >
        {isHyp ? (isSecond ? 'tanh⁻¹' : 'tanh') : isSecond ? 'tan⁻¹' : 'tan'}
      </button>
      <button
        type="button"
        onClick={() => setAngleMode((m) => (m === 'DEG' ? 'RAD' : 'DEG'))}
        className={sciToggleCls(angleMode === 'RAD')}
        title="Toggle Degrees / Radians"
      >
        {angleMode}
      </button>

      {/* Row 2: Reciprocal Trig + Logs */}
      <button type="button" onClick={() => insertToken(isSecond ? 'acsc(' : 'csc(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? 'csc⁻¹' : 'csc'}
      </button>
      <button type="button" onClick={() => insertToken(isSecond ? 'asec(' : 'sec(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? 'sec⁻¹' : 'sec'}
      </button>
      <button type="button" onClick={() => insertToken(isSecond ? 'acot(' : 'cot(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? 'cot⁻¹' : 'cot'}
      </button>
      <button type="button" onClick={() => insertToken(isSecond ? '10^(' : 'log(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? '10ˣ' : 'log'}
      </button>
      <button type="button" onClick={() => insertToken(isSecond ? 'e^(' : 'ln(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? 'eˣ' : 'ln'}
      </button>
      <button type="button" onClick={() => insertToken('log2(', { replaceOnFresh: true })} className={sciKeyCls}>
        log₂
      </button>

      {/* Row 3: Powers, Roots & Special */}
      <button type="button" onClick={() => insertToken(isSecond ? '^3' : '^2')} className={sciKeyCls}>
        {isSecond ? 'x³' : 'x²'}
      </button>
      <button type="button" onClick={() => insertToken('^')} className={sciKeyCls}>xʸ</button>
      <button type="button" onClick={() => insertToken(isSecond ? 'cbrt(' : 'sqrt(', { replaceOnFresh: true })} className={sciKeyCls}>
        {isSecond ? '∛x' : '√x'}
      </button>
      <button type="button" onClick={() => insertToken('root(', { replaceOnFresh: true })} className={sciKeyCls} title="nth root: root(n, x)">
        ⁿ√x
      </button>
      <button type="button" onClick={handleReciprocal} className={sciKeyCls} title="Reciprocal (1/x)">
        1/x
      </button>
      <button type="button" onClick={handleAbsWrap} className={sciKeyCls} title="Absolute value |x|">
        |x|
      </button>

      {/* Row 4: Factorial, Permutations, Combinations, Modulus, Parentheses */}
      <button type="button" onClick={() => insertToken('!')} className={sciKeyCls} title="Factorial">x!</button>
      <button type="button" onClick={() => insertToken(' P ')} className={sciKeyCls} title="Permutations (e.g. 5 P 2)">nPr</button>
      <button type="button" onClick={() => insertToken(' C ')} className={sciKeyCls} title="Combinations (e.g. 5 C 2)">nCr</button>
      <button type="button" onClick={() => insertToken(' mod ')} className={sciKeyCls} title="Modulus (e.g. 17 mod 5)">mod</button>
      <button type="button" onClick={() => insertToken('(', { replaceOnFresh: true })} className={sciKeyCls}>(</button>
      <button type="button" onClick={() => insertToken(')')} className={sciKeyCls}>)</button>

      {/* Row 5: Constants, Scientific Notation (EE), Ans, Comma, Constants Popover */}
      <button type="button" onClick={() => insertToken('π', { replaceOnFresh: true })} className={sciKeyCls}>π</button>
      <button type="button" onClick={() => insertToken('e', { replaceOnFresh: true })} className={sciKeyCls}>e</button>
      <button type="button" onClick={() => insertToken('φ', { replaceOnFresh: true })} className={sciKeyCls} title="Golden Ratio φ">φ</button>
      <button type="button" onClick={() => insertToken('E')} className={sciKeyCls} title="Scientific Notation (e.g. 1.5E-3)">EE</button>
      <button type="button" onClick={() => insertToken('Ans', { replaceOnFresh: true })} className={sciKeyCls}>Ans</button>

      <Popover.Root>
        <Popover.Trigger asChild>
          <button type="button" className={sciKeyCls} title="Mathematical & Physical Constants">
            <Atom size={14} />
          </button>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content
            side="top"
            align="end"
            sideOffset={6}
            className="z-50 w-64 rounded-2xl border border-border glass-surface-strong shadow-xl p-2 space-y-1 focus:outline-none"
          >
            <div className="px-2 py-1 text-[10px] font-mono uppercase tracking-wider text-ink-muted border-b border-border/60">
              Constants
            </div>
            <div className="max-h-56 overflow-y-auto space-y-0.5">
              {MATH_CONSTANTS.map((c) => (
                <button
                  key={c.symbol}
                  type="button"
                  onClick={() => insertToken(c.insert, { replaceOnFresh: true })}
                  className="w-full px-2 py-1.5 rounded-lg hover:bg-focus/10 flex items-center justify-between text-xs text-left"
                >
                  <div>
                    <span className="font-mono font-bold text-focus mr-1.5">{c.symbol}</span>
                    <span className="text-ink">{c.name}</span>
                  </div>
                  <span className="font-mono text-[10px] text-ink-muted">
                    {formatCalcNumber(c.value, 'SCI', 4)} {c.unit || ''}
                  </span>
                </button>
              ))}
            </div>
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>

      {/* Row 6: Extra handy functions */}
      <button type="button" onClick={() => insertToken('τ', { replaceOnFresh: true })} className={sciKeyCls} title="Tau (2π)">τ</button>
      <button type="button" onClick={() => insertToken(',')} className={sciKeyCls} title="Argument separator for log(x,b), root(n,x)">,</button>
      <button type="button" onClick={() => insertToken('floor(', { replaceOnFresh: true })} className={sciKeyCls}>floor</button>
      <button type="button" onClick={() => insertToken('ceil(', { replaceOnFresh: true })} className={sciKeyCls}>ceil</button>
      <button type="button" onClick={() => insertToken('round(', { replaceOnFresh: true })} className={sciKeyCls}>round</button>
      <button type="button" onClick={() => insertToken('rand()', { replaceOnFresh: true })} className={sciKeyCls}>rand</button>
    </div>
  );

  return (
    <div className="flex-1 w-full p-4 md:p-6 lg:p-8 max-w-7xl mx-auto">
      {/* Top Mode Bar (faithful to reference image centered pill switcher!) */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="inline-flex items-center p-1 rounded-full glass-surface border shadow-sm">
          {([
            ['basic', 'Basic'],
            ['scientific', 'Scientific'],
            ['engineering', 'Engineering'],
          ] as const).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setMode(id)}
              className={`relative px-4 py-1.5 rounded-full text-xs sm:text-sm font-semibold transition-colors ${
                mode === id ? 'text-white' : 'text-ink-muted hover:text-ink'
              }`}
            >
              {mode === id && (
                <motion.span
                  layoutId="calcModePill"
                  transition={{ type: 'spring', stiffness: 450, damping: 35 }}
                  className="absolute inset-0 rounded-full bg-focus shadow-sm"
                />
              )}
              <span className="relative z-10">{label}</span>
            </button>
          ))}
        </div>

        {/* Angle, Scientific Format & History Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-full border border-border bg-surface/80 p-0.5 text-[11px] font-mono font-bold">
            {(['DEG', 'RAD'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setAngleMode(m)}
                className={`px-2.5 py-1 rounded-full transition-colors ${
                  angleMode === m ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={cycleFormat}
            title="Cycle number format: STD → SCI → ENG"
            className="px-3 py-1.5 rounded-full border border-border bg-surface/80 hover:border-focus/40 text-[11px] font-mono font-bold text-ink transition-colors"
          >
            FMT: <span className="text-focus">{formatMode}</span>
          </button>

          {/* Desktop history toggle */}
          <button
            type="button"
            onClick={() => setHistoryOpen((v) => !v)}
            className={`hidden lg:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-semibold transition-colors ${
              historyOpen
                ? 'border-focus/35 bg-focus/12 text-focus'
                : 'border-border bg-surface/80 text-ink-muted hover:text-ink'
            }`}
          >
            <History size={14} />
            <span>History ({history.length})</span>
          </button>

          {/* Mobile history drawer trigger */}
          <button
            type="button"
            onClick={() => setMobileHistoryOpen(true)}
            className="lg:hidden inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-border bg-surface/80 text-xs font-semibold text-ink"
          >
            <History size={14} className="text-focus" />
            <span>{history.length}</span>
          </button>
        </div>
      </div>

      {/* Main Layout: Calculator + Desktop History Rail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className={historyOpen ? 'lg:col-span-8' : 'lg:col-span-12'}>
          {mode === 'engineering' ? (
            <div className="rounded-3xl glass-surface-strong border p-4 sm:p-6 shadow-sm">
              <EngineeringPanels
                activeSubTab={engTab}
                onSelectSubTab={setEngTab}
                angleMode={angleMode}
                formatMode={formatMode}
                onRecordHistory={(cat, expr, res) => recordHistory(cat, expr, res, angleMode)}
                onAskTutor={onAskTutor}
              />
            </div>
          ) : (
            <div
              className={`rounded-3xl glass-surface-strong border shadow-sm overflow-hidden ${
                mode === 'basic' ? 'max-w-md mx-auto' : 'max-w-2xl mx-auto'
              }`}
            >
              {/* Display Area with inline recent history ticker (reference image style!) */}
              <div className={`${mode === 'scientific' ? 'p-4 sm:p-5' : 'p-5 sm:p-6'} bg-gradient-to-b from-surface/90 to-surface-muted/40 dark:from-[#120f21] dark:to-[#18142b] border-b border-border/70 space-y-1.5`}>
                <div className="flex items-center justify-between text-[10px] font-mono text-ink-muted">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-focus/12 text-focus font-bold">{angleMode}</span>
                    <span className="px-2 py-0.5 rounded-full bg-surface border border-border">{formatMode}</span>
                    {lastAns !== 0 && (
                      <button
                        type="button"
                        onClick={() => insertToken('Ans', { replaceOnFresh: true })}
                        className="hover:text-focus transition-colors"
                      >
                        Ans = {formatCalcNumber(lastAns, formatMode, 6)}
                      </button>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    {onAskTutor && expression.trim() && (
                      <button
                        type="button"
                        onClick={() =>
                          onAskTutor(
                            `Explain step by step how to calculate ${expression.trim()} (in ${angleMode} mode)${
                              livePreview.ok ? `, which equals ${livePreview.text}` : ''
                            }.`
                          )
                        }
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-focus/10 hover:bg-focus/20 text-focus text-[10px] font-semibold transition-colors"
                      >
                        <Sparkles size={10} />
                        <span>Explain</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={handleCopyResult}
                      aria-label="Copy result"
                      className="p-1 rounded-lg hover:bg-surface text-ink-muted hover:text-ink transition-colors"
                    >
                      {copiedResult ? <Check size={13} className="text-good" /> : <Copy size={13} />}
                    </button>
                  </div>
                </div>

                {/* Inline ticker (last 3 calculations, just like reference screenshot) */}
                <div className="min-h-[60px] flex flex-col justify-end items-end gap-0.5 overflow-hidden">
                  {tickerItems.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleReuseEntry(item, false)}
                      className="font-mono text-xs sm:text-[13px] text-ink-muted/85 hover:text-focus transition-colors truncate max-w-full text-right"
                      title="Click to reuse expression"
                    >
                      {item.expression} = {item.result}
                    </button>
                  ))}
                </div>

                {/* Editable Expression Display */}
                <input
                  ref={exprInputRef}
                  type="text"
                  aria-label="Calculator expression"
                  value={expression}
                  onChange={(e) => {
                    setEvalError('');
                    setJustEvaluated(false);
                    setExpression(e.target.value);
                  }}
                  placeholder="0"
                  className="w-full bg-transparent text-right font-mono font-bold text-3xl sm:text-4xl text-ink placeholder:text-ink-muted/50 focus:outline-none tracking-tight"
                />

                {/* Live Preview Result or Error */}
                <div className="h-7 flex items-center justify-end">
                  {evalError ? (
                    <span className="text-xs font-medium text-weak truncate" role="alert">
                      {evalError}
                    </span>
                  ) : livePreview.ok && expression.trim() && livePreview.text !== expression.trim() ? (
                    <span
                      data-testid="calc-live-preview"
                      className="font-mono text-base sm:text-lg font-semibold text-focus truncate"
                    >
                      = {livePreview.text}
                    </span>
                  ) : null}
                </div>
              </div>

              {/* Keypad Section */}
              <div className="p-4 sm:p-5 bg-canvas/50 dark:bg-[#0e0b1a]">
                {mode === 'basic' ? (
                  basicKeypad
                ) : (
                  <div className="space-y-4">
                    <div>{scientificMatrix}</div>
                    <div className="pt-3 border-t border-border/60">{basicKeypad}</div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Desktop Persistent History Panel */}
        {historyOpen && (
          <aside className="hidden lg:block lg:col-span-4 rounded-3xl glass-surface-strong border p-4 h-[600px] sticky top-4 shadow-sm">
            {historyContent}
          </aside>
        )}
      </div>

      {/* Mobile History Drawer (Radix Dialog) */}
      <Dialog.Root open={mobileHistoryOpen} onOpenChange={setMobileHistoryOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm lg:hidden" />
          <Dialog.Content className="fixed inset-y-0 right-0 z-50 w-80 max-w-[90vw] glass-surface-strong border-l border-border p-4 flex flex-col shadow-2xl lg:hidden focus:outline-none">
            <div className="flex items-center justify-between pb-2 mb-2 border-b border-border/60">
              <Dialog.Title className="font-heading font-bold text-sm text-ink">
                Calculation History
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" aria-label="Close history" className="p-1 rounded-lg hover:bg-surface-muted text-ink-muted">
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>
            <div className="flex-1 min-h-0">{historyContent}</div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
};
