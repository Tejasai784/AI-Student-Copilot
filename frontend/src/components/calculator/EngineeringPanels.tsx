import React, { useMemo, useState } from 'react';
import { Copy, Check, RotateCcw, Sparkles } from 'lucide-react';
import {
  AngleMode,
  BaseRadix,
  BitwiseOp,
  Matrix,
  NumberFormatMode,
  complexAdd,
  complexArg,
  complexConj,
  complexDiv,
  complexFromPolar,
  complexMag,
  complexMul,
  complexPow,
  complexSqrt,
  complexSub,
  computeBitwise,
  computeLinearRegression,
  computeStatistics,
  convertNumberBase,
  formatCalcNumber,
  formatComplex,
  matrixAdd,
  matrixDeterminant,
  matrixInverse,
  matrixMul,
  matrixRank,
  matrixScalarMul,
  matrixSub,
  matrixTrace,
  matrixTranspose,
  parseBigIntInBase,
  parseNumberList,
  solveLinear1,
  solveLinearSystem,
  solveQuadratic,
  twosComplementBinary,
} from './mathEngine';

export type EngineeringSubTab = 'complex' | 'matrices' | 'statistics' | 'equations' | 'bases';

export interface HistoryRecordCallback {
  (category: 'Complex' | 'Matrix' | 'Stats' | 'Solver' | 'Base', expression: string, result: string): void;
}

interface SharedProps {
  angleMode: AngleMode;
  formatMode: NumberFormatMode;
  onRecordHistory: HistoryRecordCallback;
  onAskTutor?: (prompt: string) => void;
}

const inputCls =
  'w-full px-3 py-2 rounded-xl border border-border bg-surface/80 dark:bg-canvas/70 text-ink text-xs font-mono focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-colors';

const smallBtnCls =
  'px-3 py-1.5 rounded-xl border border-border bg-surface/80 hover:border-focus/40 hover:bg-focus/10 text-ink text-xs font-semibold transition-colors';

const primaryBtnCls =
  'px-3.5 py-2 rounded-xl bg-focus hover:bg-focus-hover text-white text-xs font-semibold transition-colors shadow-sm';

// ============================================================================
// 1. Complex Numbers Studio
// ============================================================================

const ComplexPanel: React.FC<SharedProps> = ({ angleMode, formatMode, onRecordHistory }) => {
  const [aRe, setARe] = useState('3');
  const [aIm, setAIm] = useState('4');
  const [bRe, setBRe] = useState('1');
  const [bIm, setBIm] = useState('-2');
  const [powerN, setPowerN] = useState('2');
  const [polarR, setPolarR] = useState('5');
  const [polarTheta, setPolarTheta] = useState('53.13');
  const [output, setOutput] = useState<{ label: string; rect: string; polar: string } | null>(null);
  const [error, setError] = useState('');

  const z1 = useMemo(() => ({ re: Number(aRe) || 0, im: Number(aIm) || 0 }), [aRe, aIm]);
  const z2 = useMemo(() => ({ re: Number(bRe) || 0, im: Number(bIm) || 0 }), [bRe, bIm]);
  const unit = angleMode === 'DEG' ? '°' : ' rad';

  const runOp = (label: string, fn: () => { re: number; im: number }) => {
    try {
      setError('');
      const res = fn();
      const rect = formatComplex(res, 7);
      const r = formatCalcNumber(complexMag(res), formatMode, 7);
      const th = formatCalcNumber(complexArg(res, angleMode), 'STD', 6);
      const polar = `${r} ∠ ${th}${unit}`;
      setOutput({ label, rect, polar });
      onRecordHistory('Complex', label, rect);
    } catch (err: any) {
      setError(err?.message || 'Complex operation failed.');
      setOutput(null);
    }
  };

  const polarToRect = () => {
    try {
      setError('');
      const r = Number(polarR);
      const th = Number(polarTheta);
      if (!Number.isFinite(r) || !Number.isFinite(th)) throw new Error('Enter valid polar values.');
      const res = complexFromPolar(r, th, angleMode);
      const rect = formatComplex(res, 7);
      setOutput({ label: `${r} ∠ ${th}${unit}`, rect, polar: `${r} ∠ ${th}${unit}` });
      onRecordHistory('Complex', `${r} ∠ ${th}${unit}`, rect);
    } catch (err: any) {
      setError(err?.message || 'Conversion failed.');
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div className="p-4 rounded-2xl glass-surface border space-y-2.5">
          <div className="flex items-center justify-between text-xs font-semibold text-ink">
            <span>z₁ = a + bi</span>
            <span className="font-mono text-[11px] text-focus">
              {formatCalcNumber(complexMag(z1), formatMode, 5)} ∠ {formatCalcNumber(complexArg(z1, angleMode), 'STD', 5)}{unit}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">Real (a)</label>
              <input className={inputCls} value={aRe} onChange={(e) => setARe(e.target.value)} type="number" step="any" />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">Imag (b)</label>
              <input className={inputCls} value={aIm} onChange={(e) => setAIm(e.target.value)} type="number" step="any" />
            </div>
          </div>
        </div>

        <div className="p-4 rounded-2xl glass-surface border space-y-2.5">
          <div className="flex items-center justify-between text-xs font-semibold text-ink">
            <span>z₂ = c + di</span>
            <span className="font-mono text-[11px] text-focus">
              {formatCalcNumber(complexMag(z2), formatMode, 5)} ∠ {formatCalcNumber(complexArg(z2, angleMode), 'STD', 5)}{unit}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">Real (c)</label>
              <input className={inputCls} value={bRe} onChange={(e) => setBRe(e.target.value)} type="number" step="any" />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">Imag (d)</label>
              <input className={inputCls} value={bIm} onChange={(e) => setBIm(e.target.value)} type="number" step="any" />
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={primaryBtnCls} onClick={() => runOp('z₁ + z₂', () => complexAdd(z1, z2))}>z₁ + z₂</button>
        <button type="button" className={primaryBtnCls} onClick={() => runOp('z₁ − z₂', () => complexSub(z1, z2))}>z₁ − z₂</button>
        <button type="button" className={primaryBtnCls} onClick={() => runOp('z₁ × z₂', () => complexMul(z1, z2))}>z₁ × z₂</button>
        <button type="button" className={primaryBtnCls} onClick={() => runOp('z₁ ÷ z₂', () => complexDiv(z1, z2))}>z₁ ÷ z₂</button>
        <button type="button" className={smallBtnCls} onClick={() => runOp('conj(z₁)', () => complexConj(z1))}>z̄₁</button>
        <button type="button" className={smallBtnCls} onClick={() => runOp('√z₁', () => complexSqrt(z1))}>√z₁</button>
        <div className="inline-flex items-center gap-1.5">
          <input className="w-14 px-2 py-1.5 rounded-xl border border-border bg-surface text-xs font-mono text-ink" value={powerN} onChange={(e) => setPowerN(e.target.value)} type="number" step="any" aria-label="Exponent n" />
          <button type="button" className={smallBtnCls} onClick={() => runOp(`z₁^${powerN}`, () => complexPow(z1, Number(powerN) || 0))}>z₁ⁿ</button>
        </div>
      </div>

      <div className="p-4 rounded-2xl glass-surface border space-y-2.5">
        <div className="text-xs font-semibold text-ink">Polar → Rectangular (r ∠ θ{unit})</div>
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex-1 min-w-[110px]">
            <label className="text-[10px] font-mono text-ink-muted block mb-1">Magnitude (r)</label>
            <input className={inputCls} value={polarR} onChange={(e) => setPolarR(e.target.value)} type="number" step="any" />
          </div>
          <div className="flex-1 min-w-[110px]">
            <label className="text-[10px] font-mono text-ink-muted block mb-1">Angle θ ({angleMode})</label>
            <input className={inputCls} value={polarTheta} onChange={(e) => setPolarTheta(e.target.value)} type="number" step="any" />
          </div>
          <button type="button" className={primaryBtnCls} onClick={polarToRect}>Convert</button>
        </div>
      </div>

      {error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{error}</div>}
      {output && (
        <div className="p-4 rounded-2xl border border-focus/30 bg-focus/8 space-y-1">
          <div className="text-[11px] font-mono text-ink-muted">{output.label}</div>
          <div className="text-xl font-mono font-bold text-ink">{output.rect}</div>
          <div className="text-xs font-mono text-focus">Polar: {output.polar}</div>
        </div>
      )}
    </div>
  );
};

// ============================================================================
// 2. Matrix Calculator (2x2 to 4x4)
// ============================================================================

function makeMatrix(size: number, fillFn: (i: number, j: number) => number): string[][] {
  return Array.from({ length: size }, (_, i) => Array.from({ length: size }, (__, j) => String(fillFn(i, j))));
}

const MatrixPanel: React.FC<SharedProps> = ({ formatMode, onRecordHistory }) => {
  const [size, setSize] = useState<2 | 3 | 4>(2);
  const [matA, setMatA] = useState<string[][]>(() => [['4', '7'], ['2', '6']]);
  const [matB, setMatB] = useState<string[][]>(() => [['1', '2'], ['3', '4']]);
  const [scalar, setScalar] = useState('3');
  const [resultMat, setResultMat] = useState<{ label: string; data: Matrix } | null>(null);
  const [scalarOut, setScalarOut] = useState<{ label: string; value: string } | null>(null);
  const [error, setError] = useState('');

  const handleSizeChange = (next: 2 | 3 | 4) => {
    setSize(next);
    setMatA(makeMatrix(next, (i, j) => (i === j ? i + 2 : i + j === next - 1 ? 1 : 0)));
    setMatB(makeMatrix(next, (i, j) => (i === j ? 1 : 0)));
    setResultMat(null);
    setScalarOut(null);
    setError('');
  };

  const toNum = (m: string[][]): Matrix =>
    m.map((row) =>
      row.map((cell) => {
        const v = Number(cell);
        if (!Number.isFinite(v)) throw new Error(`Invalid matrix entry: "${cell}"`);
        return v;
      })
    );

  const runMatOp = (label: string, fn: (A: Matrix, B: Matrix) => Matrix) => {
    try {
      setError('');
      setScalarOut(null);
      const data = fn(toNum(matA), toNum(matB));
      setResultMat({ label, data });
      const compact = data.map((r) => `[${r.map((v) => formatCalcNumber(v, formatMode, 5)).join(', ')}]`).join('; ');
      onRecordHistory('Matrix', label, compact);
    } catch (err: any) {
      setError(err?.message || 'Matrix operation failed.');
      setResultMat(null);
    }
  };

  const runScalarOp = (label: string, fn: (A: Matrix) => number) => {
    try {
      setError('');
      setResultMat(null);
      const val = fn(toNum(matA));
      const formatted = formatCalcNumber(val, formatMode, 8);
      setScalarOut({ label, value: formatted });
      onRecordHistory('Matrix', label, formatted);
    } catch (err: any) {
      setError(err?.message || 'Matrix calculation failed.');
      setScalarOut(null);
    }
  };

  const updateCell = (which: 'A' | 'B', r: number, c: number, val: string) => {
    const setter = which === 'A' ? setMatA : setMatB;
    setter((prev) => prev.map((row, ri) => (ri === r ? row.map((v, ci) => (ci === c ? val : v)) : row)));
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex rounded-xl border border-border bg-surface p-0.5 text-xs font-semibold">
          {([2, 3, 4] as const).map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => handleSizeChange(d)}
              className={`px-3 py-1 rounded-lg transition-colors ${
                size === d ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
              }`}
            >
              {d}×{d}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1.5 text-[11px]">
          <button type="button" className={smallBtnCls} onClick={() => setMatA(makeMatrix(size, (i, j) => (i === j ? 1 : 0)))}>A = I</button>
          <button type="button" className={smallBtnCls} onClick={() => setMatB(makeMatrix(size, () => 0))}>B = 0</button>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        {(['A', 'B'] as const).map((label) => {
          const grid = label === 'A' ? matA : matB;
          return (
            <div key={label} className="p-3.5 rounded-2xl glass-surface border space-y-2">
              <div className="text-xs font-semibold text-ink">Matrix {label} ({size}×{size})</div>
              <div className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${size}, minmax(0, 1fr))` }}>
                {grid.map((row, r) =>
                  row.map((val, c) => (
                    <input
                      key={`${label}-${r}-${c}`}
                      type="number"
                      step="any"
                      value={val}
                      onChange={(e) => updateCell(label, r, c, e.target.value)}
                      className="px-2 py-1.5 rounded-lg border border-border bg-canvas/80 text-center font-mono text-xs text-ink focus:outline-none focus:border-focus"
                    />
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={primaryBtnCls} onClick={() => runMatOp('A + B', (A, B) => matrixAdd(A, B))}>A + B</button>
        <button type="button" className={primaryBtnCls} onClick={() => runMatOp('A − B', (A, B) => matrixSub(A, B))}>A − B</button>
        <button type="button" className={primaryBtnCls} onClick={() => runMatOp('A × B', (A, B) => matrixMul(A, B))}>A × B</button>
        <div className="inline-flex items-center gap-1.5">
          <input className="w-14 px-2 py-1.5 rounded-xl border border-border bg-surface text-xs font-mono text-ink" value={scalar} onChange={(e) => setScalar(e.target.value)} type="number" step="any" aria-label="Scalar k" />
          <button type="button" className={smallBtnCls} onClick={() => runMatOp(`${scalar}·A`, (A) => matrixScalarMul(A, Number(scalar) || 0))}>k·A</button>
        </div>
        <button type="button" className={smallBtnCls} onClick={() => runMatOp('Aᵀ', (A) => matrixTranspose(A))}>Aᵀ</button>
        <button type="button" className={smallBtnCls} onClick={() => runMatOp('A⁻¹', (A) => matrixInverse(A))}>A⁻¹</button>
        <button type="button" className={smallBtnCls} onClick={() => runScalarOp('det(A)', (A) => matrixDeterminant(A))}>det(A)</button>
        <button type="button" className={smallBtnCls} onClick={() => runScalarOp('rank(A)', (A) => matrixRank(A))}>rank(A)</button>
        <button type="button" className={smallBtnCls} onClick={() => runScalarOp('trace(A)', (A) => matrixTrace(A))}>trace(A)</button>
      </div>

      {error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{error}</div>}
      {scalarOut && (
        <div className="p-4 rounded-2xl border border-focus/30 bg-focus/8">
          <div className="text-[11px] font-mono text-ink-muted">{scalarOut.label}</div>
          <div className="text-2xl font-mono font-bold text-ink">{scalarOut.value}</div>
        </div>
      )}
      {resultMat && (
        <div className="p-4 rounded-2xl border border-focus/30 bg-focus/8 space-y-2 overflow-x-auto">
          <div className="text-[11px] font-mono text-ink-muted">{resultMat.label}</div>
          <div className="grid gap-1.5 w-fit" style={{ gridTemplateColumns: `repeat(${resultMat.data[0].length}, minmax(64px, auto))` }}>
            {resultMat.data.flatMap((row, ri) =>
              row.map((val, ci) => (
                <div key={`${ri}-${ci}`} className="px-3 py-1.5 rounded-lg bg-surface border border-border font-mono text-xs text-center font-semibold text-ink">
                  {formatCalcNumber(val, formatMode, 5)}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};

// ============================================================================
// 3. Statistics & Linear Regression
// ============================================================================

const StatisticsPanel: React.FC<SharedProps> = ({ formatMode, onRecordHistory }) => {
  const [rawX, setRawX] = useState('12, 15, 18, 22, 22, 25, 30, 34');
  const [rawY, setRawY] = useState('24, 29, 36, 43, 45, 51, 61, 67');
  const [showReg, setShowReg] = useState(false);

  const statsRes = useMemo(() => {
    try {
      const nums = parseNumberList(rawX);
      return { data: computeStatistics(nums), error: '' };
    } catch (err: any) {
      return { data: null, error: err?.message || 'Invalid dataset.' };
    }
  }, [rawX]);

  const regRes = useMemo(() => {
    if (!showReg) return { data: null, error: '' };
    try {
      const xs = parseNumberList(rawX);
      const ys = parseNumberList(rawY);
      return { data: computeLinearRegression(xs, ys), error: '' };
    } catch (err: any) {
      return { data: null, error: err?.message || 'Invalid X/Y values.' };
    }
  }, [rawX, rawY, showReg]);

  const saveSnapshot = () => {
    if (!statsRes.data) return;
    onRecordHistory(
      'Stats',
      `Stats (n=${statsRes.data.n})`,
      `x̄=${formatCalcNumber(statsRes.data.mean, formatMode, 6)}, s=${formatCalcNumber(statsRes.data.sampleStdDev, formatMode, 6)}`
    );
  };

  return (
    <div className="space-y-4">
      <div className="p-4 rounded-2xl glass-surface border space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <label className="text-xs font-semibold text-ink">Dataset X (comma, space, or newline separated)</label>
          <div className="flex items-center gap-1.5">
            <button type="button" className={smallBtnCls} onClick={() => setRawX('12, 15, 18, 22, 22, 25, 30, 34')}>Sample</button>
            <button type="button" className={smallBtnCls} onClick={saveSnapshot}>Save to History</button>
          </div>
        </div>
        <textarea
          rows={2}
          value={rawX}
          onChange={(e) => setRawX(e.target.value)}
          placeholder="e.g. 10, 20, 30, 40"
          className={inputCls}
        />
        <label className="inline-flex items-center gap-2 text-xs text-ink-muted cursor-pointer pt-1">
          <input type="checkbox" checked={showReg} onChange={(e) => setShowReg(e.target.checked)} className="rounded border-border text-focus focus:ring-focus" />
          <span>Enable Linear Regression (paired Y values)</span>
        </label>
        {showReg && (
          <textarea
            rows={2}
            value={rawY}
            onChange={(e) => setRawY(e.target.value)}
            placeholder="Y values matching length of X..."
            className={inputCls}
          />
        )}
      </div>

      {statsRes.error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{statsRes.error}</div>}
      {statsRes.data && (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
          {[
            ['Count (n)', String(statsRes.data.n)],
            ['Mean (x̄)', formatCalcNumber(statsRes.data.mean, formatMode, 7)],
            ['Median (Q2)', formatCalcNumber(statsRes.data.median, formatMode, 7)],
            ['Mode', statsRes.data.modes.length ? statsRes.data.modes.join(', ') : 'None'],
            ['Sum (Σx)', formatCalcNumber(statsRes.data.sum, formatMode, 8)],
            ['Sum Sq (Σx²)', formatCalcNumber(statsRes.data.sumSq, formatMode, 8)],
            ['Std Dev (s)', formatCalcNumber(statsRes.data.sampleStdDev, formatMode, 7)],
            ['Pop Std (σ)', formatCalcNumber(statsRes.data.popStdDev, formatMode, 7)],
            ['Variance (s²)', formatCalcNumber(statsRes.data.sampleVariance, formatMode, 7)],
            ['Pop Var (σ²)', formatCalcNumber(statsRes.data.popVariance, formatMode, 7)],
            ['Min / Max', `${statsRes.data.min} / ${statsRes.data.max}`],
            ['Q1 / Q3 / IQR', `${formatCalcNumber(statsRes.data.q1, 'STD', 4)} / ${formatCalcNumber(statsRes.data.q3, 'STD', 4)} / ${formatCalcNumber(statsRes.data.iqr, 'STD', 4)}`],
            ['Range', formatCalcNumber(statsRes.data.range, formatMode, 7)],
            ['Skewness', statsRes.data.skewness !== null ? formatCalcNumber(statsRes.data.skewness, formatMode, 6) : 'n ≥ 3 req.'],
          ].map(([k, v]) => (
            <div key={k} className={`p-3 rounded-xl glass-surface border ${k === 'Q1 / Q3 / IQR' ? 'col-span-2' : ''}`}>
              <div className="text-[10px] font-mono uppercase text-ink-muted">{k}</div>
              <div className="text-sm font-mono font-bold text-ink mt-0.5 break-words" title={v}>{v}</div>
            </div>
          ))}
        </div>
      )}

      {showReg && regRes.error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{regRes.error}</div>}
      {showReg && regRes.data && (
        <div className="p-4 rounded-2xl border border-focus/30 bg-focus/8 space-y-1">
          <div className="text-[11px] font-mono text-ink-muted">Linear Regression Fit</div>
          <div className="text-lg font-mono font-bold text-ink">
            y = {formatCalcNumber(regRes.data.slope, formatMode, 6)}x {regRes.data.intercept >= 0 ? '+' : '−'} {formatCalcNumber(Math.abs(regRes.data.intercept), formatMode, 6)}
          </div>
          <div className="text-xs font-mono text-focus">
            r = {formatCalcNumber(regRes.data.r, 'STD', 6)} · R² = {formatCalcNumber(regRes.data.rSquared, 'STD', 6)}
          </div>
        </div>
      )}
    </div>
  );
};

// ============================================================================
// 4. Equation Solver (Linear 1-var, 2x2, 3x3 & Quadratic)
// ============================================================================

const EquationsPanel: React.FC<SharedProps> = ({ formatMode, onRecordHistory, onAskTutor }) => {
  const [eqType, setEqType] = useState<'quad' | 'lin1' | 'lin2' | 'lin3'>('quad');
  // Quadratic: ax^2 + bx + c = 0
  const [qa, setQa] = useState('1');
  const [qb, setQb] = useState('-5');
  const [qc, setQc] = useState('6');
  // Linear 1-var: ax + b = c
  const [l1a, setL1a] = useState('3');
  const [l1b, setL1b] = useState('4');
  const [l1c, setL1c] = useState('19');
  // 2x2 system
  const [s2, setS2] = useState([['2', '1', '5'], ['1', '-1', '1']]);
  // 3x3 system
  const [s3, setS3] = useState([['2', '1', '-1', '8'], ['-3', '-1', '2', '-11'], ['-2', '1', '2', '-3']]);

  const [solution, setSolution] = useState<{ title: string; lines: string[]; steps?: string[]; prompt: string } | null>(null);
  const [error, setError] = useState('');

  const handleSolve = () => {
    try {
      setError('');
      if (eqType === 'quad') {
        const a = Number(qa), b = Number(qb), c = Number(qc);
        const res = solveQuadratic(a, b, c);
        const title = `${a}x² + (${b})x + (${c}) = 0`;
        setSolution({
          title,
          lines: [
            ...res.rootsText,
            `Δ = ${formatCalcNumber(res.discriminant, formatMode, 7)}`,
            `Vertex: (${formatCalcNumber(res.vertex.x, 'STD', 5)}, ${formatCalcNumber(res.vertex.y, 'STD', 5)})`,
          ],
          steps: res.steps,
          prompt: `Explain step by step how to solve the quadratic equation ${a}x^2 + (${b})x + (${c}) = 0`,
        });
        onRecordHistory('Solver', title, res.rootsText.join(', '));
      } else if (eqType === 'lin1') {
        const a = Number(l1a), b = Number(l1b), c = Number(l1c);
        const res = solveLinear1(a, b, c);
        const title = `${a}x + (${b}) = ${c}`;
        setSolution({
          title,
          lines: [res.summary],
          steps: res.steps,
          prompt: `Explain step by step how to solve ${a}x + (${b}) = ${c}`,
        });
        onRecordHistory('Solver', title, res.summary);
      } else if (eqType === 'lin2') {
        const A = s2.map((r) => [Number(r[0]), Number(r[1])]);
        const b = s2.map((r) => Number(r[2]));
        const res = solveLinearSystem(A, b);
        const lines = res.values
          ? [`x = ${formatCalcNumber(res.values[0], formatMode, 6)}`, `y = ${formatCalcNumber(res.values[1], formatMode, 6)}`]
          : [res.message];
        setSolution({
          title: '2×2 Linear System',
          lines,
          prompt: `Show step-by-step solution for the 2x2 system: ${s2[0][0]}x + ${s2[0][1]}y = ${s2[0][2]} and ${s2[1][0]}x + ${s2[1][1]}y = ${s2[1][2]}`,
        });
        onRecordHistory('Solver', '2×2 System', lines.join(', '));
      } else {
        const A = s3.map((r) => [Number(r[0]), Number(r[1]), Number(r[2])]);
        const b = s3.map((r) => Number(r[3]));
        const res = solveLinearSystem(A, b);
        const lines = res.values
          ? [
              `x = ${formatCalcNumber(res.values[0], formatMode, 6)}`,
              `y = ${formatCalcNumber(res.values[1], formatMode, 6)}`,
              `z = ${formatCalcNumber(res.values[2], formatMode, 6)}`,
            ]
          : [res.message];
        setSolution({
          title: '3×3 Linear System',
          lines,
          prompt: `Show Gaussian elimination steps for solving this 3x3 linear system: ${s3.map((r) => `${r[0]}x+${r[1]}y+${r[2]}z=${r[3]}`).join('; ')}`,
        });
        onRecordHistory('Solver', '3×3 System', lines.join(', '));
      }
    } catch (err: any) {
      setError(err?.message || 'Could not solve equation.');
      setSolution(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="inline-flex flex-wrap rounded-xl border border-border bg-surface p-0.5 text-xs font-semibold">
        {([
          ['quad', 'Quadratic (ax²+bx+c=0)'],
          ['lin1', 'Linear (ax+b=c)'],
          ['lin2', '2×2 System'],
          ['lin3', '3×3 System'],
        ] as const).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              setEqType(id);
              setSolution(null);
              setError('');
            }}
            className={`px-3 py-1.5 rounded-lg transition-colors ${
              eqType === id ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="p-4 rounded-2xl glass-surface border space-y-3">
        {eqType === 'quad' && (
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">a (x² coeff)</label>
              <input className={inputCls} type="number" step="any" value={qa} onChange={(e) => setQa(e.target.value)} />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">b (x coeff)</label>
              <input className={inputCls} type="number" step="any" value={qb} onChange={(e) => setQb(e.target.value)} />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">c (constant)</label>
              <input className={inputCls} type="number" step="any" value={qc} onChange={(e) => setQc(e.target.value)} />
            </div>
          </div>
        )}

        {eqType === 'lin1' && (
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">a (x coeff)</label>
              <input className={inputCls} type="number" step="any" value={l1a} onChange={(e) => setL1a(e.target.value)} />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">b (left const)</label>
              <input className={inputCls} type="number" step="any" value={l1b} onChange={(e) => setL1b(e.target.value)} />
            </div>
            <div>
              <label className="text-[10px] font-mono text-ink-muted block mb-1">c (right side)</label>
              <input className={inputCls} type="number" step="any" value={l1c} onChange={(e) => setL1c(e.target.value)} />
            </div>
          </div>
        )}

        {eqType === 'lin2' && (
          <div className="space-y-2">
            {s2.map((row, ri) => (
              <div key={ri} className="flex flex-wrap items-center gap-2 text-xs font-mono">
                <input className={`${inputCls} w-20 text-center`} type="number" step="any" value={row[0]} onChange={(e) => setS2((p) => p.map((r, i) => (i === ri ? [e.target.value, r[1], r[2]] : r)))} />
                <span>x +</span>
                <input className={`${inputCls} w-20 text-center`} type="number" step="any" value={row[1]} onChange={(e) => setS2((p) => p.map((r, i) => (i === ri ? [r[0], e.target.value, r[2]] : r)))} />
                <span>y =</span>
                <input className={`${inputCls} w-20 text-center`} type="number" step="any" value={row[2]} onChange={(e) => setS2((p) => p.map((r, i) => (i === ri ? [r[0], r[1], e.target.value] : r)))} />
              </div>
            ))}
          </div>
        )}

        {eqType === 'lin3' && (
          <div className="space-y-2">
            {s3.map((row, ri) => (
              <div key={ri} className="flex flex-wrap items-center gap-1.5 text-xs font-mono">
                <input className={`${inputCls} w-16 text-center`} type="number" step="any" value={row[0]} onChange={(e) => setS3((p) => p.map((r, i) => (i === ri ? [e.target.value, r[1], r[2], r[3]] : r)))} />
                <span>x +</span>
                <input className={`${inputCls} w-16 text-center`} type="number" step="any" value={row[1]} onChange={(e) => setS3((p) => p.map((r, i) => (i === ri ? [r[0], e.target.value, r[2], r[3]] : r)))} />
                <span>y +</span>
                <input className={`${inputCls} w-16 text-center`} type="number" step="any" value={row[2]} onChange={(e) => setS3((p) => p.map((r, i) => (i === ri ? [r[0], r[1], e.target.value, r[3]] : r)))} />
                <span>z =</span>
                <input className={`${inputCls} w-16 text-center`} type="number" step="any" value={row[3]} onChange={(e) => setS3((p) => p.map((r, i) => (i === ri ? [r[0], r[1], r[2], e.target.value] : r)))} />
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center gap-2 pt-1">
          <button type="button" className={primaryBtnCls} onClick={handleSolve}>Solve Equation</button>
          {solution && onAskTutor && (
            <button
              type="button"
              onClick={() => onAskTutor(solution.prompt)}
              className="px-3 py-2 rounded-xl border border-focus/30 bg-focus/10 hover:bg-focus/20 text-focus text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Sparkles size={13} />
              <span>Explain with AI Tutor</span>
            </button>
          )}
        </div>
      </div>

      {error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{error}</div>}
      {solution && (
        <div className="p-4 rounded-2xl border border-focus/30 bg-focus/8 space-y-2">
          <div className="text-[11px] font-mono text-ink-muted">{solution.title}</div>
          <div className="flex flex-wrap gap-3">
            {solution.lines.map((ln) => (
              <span key={ln} className="px-3 py-1.5 rounded-xl bg-surface border border-border font-mono text-sm font-bold text-ink">
                {ln}
              </span>
            ))}
          </div>
          {solution.steps && solution.steps.length > 0 && (
            <div className="pt-2 border-t border-border/60 space-y-1 text-xs font-mono text-ink-muted">
              {solution.steps.map((st, idx) => (
                <div key={idx}>{idx + 1}. {st}</div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ============================================================================
// 5. Number Systems & Bitwise Operations
// ============================================================================

const NumberSystemsPanel: React.FC<SharedProps> = ({ onRecordHistory }) => {
  const [dec, setDec] = useState('255');
  const [bin, setBin] = useState('11111111');
  const [oct, setOct] = useState('377');
  const [hex, setHex] = useState('FF');
  const [bits, setBits] = useState<8 | 16 | 32>(8);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState<string | null>(null);

  const [bitA, setBitA] = useState('12');
  const [bitB, setBitB] = useState('10');
  const [bitOp, setBitOp] = useState<BitwiseOp>('AND');
  const [bitResult, setBitResult] = useState<string | null>(null);

  const syncFromBase = (raw: string, base: BaseRadix) => {
    if (base === 10) setDec(raw);
    if (base === 2) setBin(raw);
    if (base === 8) setOct(raw);
    if (base === 16) setHex(raw);

    if (!raw.trim()) {
      setDec(''); setBin(''); setOct(''); setHex(''); setError('');
      return;
    }
    try {
      setError('');
      const d = convertNumberBase(raw, base, 10);
      const b = convertNumberBase(raw, base, 2);
      const o = convertNumberBase(raw, base, 8);
      const h = convertNumberBase(raw, base, 16);
      setDec(d); setBin(b); setOct(o); setHex(h);
    } catch (err: any) {
      setError(err?.message || 'Invalid base value.');
    }
  };

  const twosView = useMemo(() => {
    if (!dec.trim() || dec.includes('.')) return null;
    try {
      const val = parseBigIntInBase(dec, 10);
      return twosComplementBinary(val, bits);
    } catch {
      return null;
    }
  }, [dec, bits]);

  const runBitwise = () => {
    try {
      setError('');
      const a = parseBigIntInBase(bitA, 10);
      const b = parseBigIntInBase(bitB || '0', 10);
      const res = computeBitwise(a, b, bitOp, bits);
      const text = `${res.toString(10)}  (BIN: ${res.toString(2)}, HEX: 0x${res.toString(16).toUpperCase()})`;
      setBitResult(text);
      onRecordHistory('Base', bitOp === 'NOT' ? `~${bitA}` : `${bitA} ${bitOp} ${bitB}`, text);
    } catch (err: any) {
      setError(err?.message || 'Bitwise calculation error.');
    }
  };

  const copyVal = (label: string, val: string) => {
    void navigator.clipboard.writeText(val).then(() => {
      setCopied(label);
      window.setTimeout(() => setCopied(null), 1200);
    });
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {([
          [10, 'DEC', 'Decimal (Base 10)', dec],
          [2, 'BIN', 'Binary (Base 2)', bin],
          [8, 'OCT', 'Octal (Base 8)', oct],
          [16, 'HEX', 'Hexadecimal (Base 16)', hex],
        ] as const).map(([radix, tag, label, val]) => (
          <div key={tag} className="p-3.5 rounded-2xl glass-surface border space-y-1.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-ink">{label}</span>
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-focus/10 text-focus">{tag}</span>
                <button
                  type="button"
                  onClick={() => copyVal(tag, val)}
                  className="p-1 text-ink-muted hover:text-ink"
                  title={`Copy ${tag}`}
                >
                  {copied === tag ? <Check size={12} className="text-good" /> : <Copy size={12} />}
                </button>
              </div>
            </div>
            <input
              value={val}
              onChange={(e) => syncFromBase(e.target.value, radix)}
              placeholder={`Enter ${tag}...`}
              className={inputCls}
            />
          </div>
        ))}
      </div>

      <div className="p-4 rounded-2xl glass-surface border space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-ink">Two&apos;s Complement Representation</span>
          <div className="inline-flex rounded-lg border border-border bg-surface p-0.5 text-[10px] font-mono font-semibold">
            {([8, 16, 32] as const).map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setBits(w)}
                className={`px-2 py-0.5 rounded ${bits === w ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'}`}
              >
                {w}-bit
              </button>
            ))}
          </div>
        </div>
        <div className="p-2.5 rounded-xl bg-canvas border border-border font-mono text-xs text-ink break-all">
          {twosView || 'Enter an integer in DEC above to view Two’s Complement bits.'}
        </div>
      </div>

      <div className="p-4 rounded-2xl glass-surface border space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-ink">Bitwise Calculator ({bits}-bit unsigned)</span>
          <button type="button" onClick={() => syncFromBase('255', 10)} className="text-[11px] text-ink-muted hover:text-ink inline-flex items-center gap-1">
            <RotateCcw size={11} /> Reset 255
          </button>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex-1 min-w-[90px]">
            <label className="text-[10px] font-mono text-ink-muted block mb-1">A (DEC)</label>
            <input className={inputCls} value={bitA} onChange={(e) => setBitA(e.target.value)} type="number" />
          </div>
          <div className="w-24">
            <label className="text-[10px] font-mono text-ink-muted block mb-1">Op</label>
            <select className={inputCls} value={bitOp} onChange={(e) => setBitOp(e.target.value as BitwiseOp)}>
              <option value="AND">AND (&amp;)</option>
              <option value="OR">OR (|)</option>
              <option value="XOR">XOR (^)</option>
              <option value="NOT">NOT (~A)</option>
              <option value="SHL">A &lt;&lt; B</option>
              <option value="SHR">A &gt;&gt; B</option>
            </select>
          </div>
          {bitOp !== 'NOT' && (
            <div className="flex-1 min-w-[90px]">
              <label className="text-[10px] font-mono text-ink-muted block mb-1">B (DEC)</label>
              <input className={inputCls} value={bitB} onChange={(e) => setBitB(e.target.value)} type="number" />
            </div>
          )}
          <button type="button" className={primaryBtnCls} onClick={runBitwise}>Compute</button>
        </div>
        {bitResult && (
          <div className="p-3 rounded-xl border border-focus/30 bg-focus/8 font-mono text-xs font-semibold text-ink">
            Result: {bitResult}
          </div>
        )}
      </div>

      {error && <div className="p-3 rounded-xl bg-weak/10 border border-weak/25 text-weak text-xs">{error}</div>}
    </div>
  );
};

// ============================================================================
// Wrapper with Sub-Tabs
// ============================================================================

export const EngineeringPanels: React.FC<
  SharedProps & { activeSubTab: EngineeringSubTab; onSelectSubTab: (t: EngineeringSubTab) => void }
> = ({ activeSubTab, onSelectSubTab, ...shared }) => {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-2xl glass-surface border w-fit">
        {([
          ['complex', 'Complex Numbers'],
          ['matrices', 'Matrices'],
          ['statistics', 'Statistics'],
          ['equations', 'Equation Solver'],
          ['bases', 'Number Systems'],
        ] as const).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => onSelectSubTab(id)}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
              activeSubTab === id
                ? 'bg-focus text-white shadow-sm'
                : 'text-ink-muted hover:text-ink hover:bg-surface-muted/60'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeSubTab === 'complex' && <ComplexPanel {...shared} />}
      {activeSubTab === 'matrices' && <MatrixPanel {...shared} />}
      {activeSubTab === 'statistics' && <StatisticsPanel {...shared} />}
      {activeSubTab === 'equations' && <EquationsPanel {...shared} />}
      {activeSubTab === 'bases' && <NumberSystemsPanel {...shared} />}
    </div>
  );
};
