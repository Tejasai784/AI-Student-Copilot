/**
 * Pure TypeScript Scientific & Engineering Math Engine (zero eval / zero new Function).
 *
 * Includes:
 *  - Tokenizer + Recursive-Descent Parser (Basic, Trig, Inverse Trig, Hyperbolic,
 *    Logs, Powers/Roots, Constants, Factorials, nPr, nCr, abs, mod, reciprocal, EE)
 *  - DEG / RAD angle mode & STD / SCI / ENG number formatting
 *  - Complex Numbers arithmetic, polar <-> rectangular, pow, sqrt
 *  - Matrix Calculator (2x2 to 4x4): +, -, *, k*A, transpose, det, inverse, trace, rank
 *  - Statistics Engine: 1-var summary, quartiles, skewness, linear regression
 *  - Equation Solver: Linear (1-var, 2x2, 3x3) & Quadratic (real + complex roots, steps)
 *  - Number Systems Converter (BigInt DEC/BIN/OCT/HEX + fractional + 2's complement + bitwise)
 */

export type AngleMode = 'DEG' | 'RAD';
export type NumberFormatMode = 'STD' | 'SCI' | 'ENG';

export interface CalcConstant {
  symbol: string;
  insert: string;
  name: string;
  value: number;
  unit?: string;
}

export const MATH_CONSTANTS: CalcConstant[] = [
  { symbol: 'π', insert: 'π', name: 'Pi', value: Math.PI },
  { symbol: 'e', insert: 'e', name: "Euler's Number", value: Math.E },
  { symbol: 'φ', insert: 'φ', name: 'Golden Ratio', value: (1 + Math.sqrt(5)) / 2 },
  { symbol: 'τ', insert: 'τ', name: 'Tau (2π)', value: 2 * Math.PI },
  { symbol: 'c', insert: '299792458', name: 'Speed of light', value: 299792458, unit: 'm/s' },
  { symbol: 'g', insert: '9.80665', name: 'Standard gravity', value: 9.80665, unit: 'm/s²' },
  { symbol: 'h', insert: '6.62607015E-34', name: 'Planck constant', value: 6.62607015e-34, unit: 'J·s' },
  { symbol: 'kB', insert: '1.380649E-23', name: 'Boltzmann constant', value: 1.380649e-23, unit: 'J/K' },
  { symbol: 'NA', insert: '6.02214076E23', name: 'Avogadro constant', value: 6.02214076e23, unit: 'mol⁻¹' },
];

const CONST_MAP: Record<string, number> = {
  pi: Math.PI,
  'π': Math.PI,
  e: Math.E,
  phi: (1 + Math.sqrt(5)) / 2,
  'φ': (1 + Math.sqrt(5)) / 2,
  tau: 2 * Math.PI,
  'τ': 2 * Math.PI,
};

function cleanZero(n: number): number {
  if (!Number.isFinite(n)) return n;
  if (Math.abs(n) < 1e-12) return 0;
  // Clean IEEE-754 noise like 0.49999999999999994 -> 0.5 or 29.999999999999996 -> 30
  const nearestInt = Math.round(n);
  if (Math.abs(n - nearestInt) < 1e-11) return nearestInt;
  const rounded = Number(n.toPrecision(12));
  if (Math.abs(n - rounded) < 1e-12 * Math.max(1, Math.abs(n))) return rounded;
  return n;
}

function toRad(val: number, mode: AngleMode): number {
  return mode === 'DEG' ? (val * Math.PI) / 180 : val;
}

function fromRad(val: number, mode: AngleMode): number {
  return mode === 'DEG' ? (val * 180) / Math.PI : val;
}

export function factorial(n: number): number {
  if (!Number.isFinite(n)) throw new Error('Factorial requires a finite integer.');
  if (Math.abs(n - Math.round(n)) > 1e-12) {
    throw new Error('Factorial is defined only for non-negative integers.');
  }
  const k = Math.round(n);
  if (k < 0) throw new Error('Factorial is undefined for negative numbers.');
  if (k > 170) throw new Error('Result exceeds floating-point limit (max 170!).');
  let res = 1;
  for (let i = 2; i <= k; i++) res *= i;
  return res;
}

export function permutations(n: number, r: number): number {
  if (Math.abs(n - Math.round(n)) > 1e-12 || Math.abs(r - Math.round(r)) > 1e-12) {
    throw new Error('nPr requires non-negative integers.');
  }
  const ni = Math.round(n);
  const ri = Math.round(r);
  if (ni < 0 || ri < 0) throw new Error('n and r must be non-negative.');
  if (ri > ni) throw new Error('r cannot be greater than n in nPr.');
  let res = 1;
  for (let i = 0; i < ri; i++) {
    res *= ni - i;
    if (!Number.isFinite(res)) throw new Error('Permutation result overflowed.');
  }
  return res;
}

export function combinations(n: number, r: number): number {
  if (Math.abs(n - Math.round(n)) > 1e-12 || Math.abs(r - Math.round(r)) > 1e-12) {
    throw new Error('nCr requires non-negative integers.');
  }
  const ni = Math.round(n);
  const ri = Math.round(r);
  if (ni < 0 || ri < 0) throw new Error('n and r must be non-negative.');
  if (ri > ni) throw new Error('r cannot be greater than n in nCr.');
  const k = Math.min(ri, ni - ri);
  let res = 1;
  for (let i = 1; i <= k; i++) {
    res = (res * (ni - k + i)) / i;
    if (!Number.isFinite(res)) throw new Error('Combination result overflowed.');
  }
  return Math.round(res * 1e6) / 1e6;
}

// ============================================================================
// Formatting (STD / SCI / ENG — matches reference screenshot E notation!)
// ============================================================================

export function formatCalcNumber(value: number, mode: NumberFormatMode = 'STD', maxDigits = 12): string {
  if (Number.isNaN(value)) return 'Error';
  if (!Number.isFinite(value)) return value > 0 ? 'Infinity' : '-Infinity';
  const cleaned = Math.abs(value) < 1e-13 ? 0 : value;
  if (cleaned === 0) return '0';

  if (mode === 'SCI') {
    const expStr = cleaned.toExponential(Math.min(maxDigits, 10));
    const [mant, exp] = expStr.split('e');
    const trimmedMant = mant.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '');
    const expNum = Number(exp);
    return `${trimmedMant}E${expNum}`;
  }

  if (mode === 'ENG') {
    const absVal = Math.abs(cleaned);
    const rawExp = Math.floor(Math.log10(absVal));
    const engExp = Math.floor(rawExp / 3) * 3;
    const scaled = cleaned / Math.pow(10, engExp);
    const rounded = Number(scaled.toPrecision(Math.min(maxDigits, 10)));
    return `${rounded}E${engExp}`;
  }

  // STD mode: avoid ugly floating noise, use clean E notation only for very small/large values
  const absVal = Math.abs(cleaned);
  if (absVal >= 1e12 || (absVal > 0 && absVal < 1e-6)) {
    const expStr = cleaned.toExponential(Math.min(maxDigits, 10));
    const [mant, exp] = expStr.split('e');
    const trimmedMant = mant.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '');
    return `${trimmedMant}E${Number(exp)}`;
  }

  const rounded = Number(cleaned.toPrecision(maxDigits));
  return String(rounded);
}

// ============================================================================
// Tokenizer & Recursive-Descent Parser
// ============================================================================

type TokenType = 'NUMBER' | 'IDENT' | 'OP' | 'LPAREN' | 'RPAREN' | 'COMMA' | 'BANG' | 'PERCENT' | 'ABSBAR';

interface Token {
  type: TokenType;
  value: string;
}

const KNOWN_FUNCS = new Set([
  'sin', 'cos', 'tan', 'csc', 'sec', 'cot',
  'asin', 'acos', 'atan', 'acsc', 'asec', 'acot',
  'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
  'log', 'log10', 'ln', 'log2', 'exp',
  'sqrt', 'cbrt', 'abs', 'recip', 'inv',
  'floor', 'ceil', 'round', 'fact', 'rand',
  'npr', 'ncr', 'mod', 'pow', 'root',
]);

function normalizeExpressionInput(raw: string): string {
  return (raw || '')
    .replace(/×/g, '*')
    .replace(/÷/g, '/')
    .replace(/−/g, '-')
    .replace(/–/g, '-')
    .replace(/√\(/g, 'sqrt(')
    .replace(/√(\d+(?:\.\d+)?)/g, 'sqrt($1)')
    .replace(/∛\(/g, 'cbrt(')
    .replace(/∛(\d+(?:\.\d+)?)/g, 'cbrt($1)')
    .replace(/sin⁻¹/g, 'asin')
    .replace(/cos⁻¹/g, 'acos')
    .replace(/tan⁻¹/g, 'atan')
    .replace(/csc⁻¹/g, 'acsc')
    .replace(/sec⁻¹/g, 'asec')
    .replace(/cot⁻¹/g, 'acot')
    .replace(/\bnPr\b/g, 'npr')
    .replace(/\bnCr\b/g, 'ncr')
    .trim();
}

function tokenize(expr: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  const s = expr;

  while (i < s.length) {
    const ch = s[i];
    if (/\s/.test(ch)) {
      i++;
      continue;
    }

    // Number literal (including scientific notation like 1.5E-3 or 6.02e23)
    if (/[0-9.]/.test(ch)) {
      let numStr = '';
      let seenDot = false;
      while (i < s.length && (/[0-9]/.test(s[i]) || (s[i] === '.' && !seenDot))) {
        if (s[i] === '.') seenDot = true;
        numStr += s[i++];
      }
      if (numStr === '.') throw new Error('Invalid decimal point.');
      if (i < s.length && (s[i] === 'E' || s[i] === 'e')) {
        const nextCh = s[i + 1];
        const afterNext = s[i + 2];
        const isSciExp =
          /[0-9]/.test(nextCh || '') ||
          ((nextCh === '+' || nextCh === '-') && /[0-9]/.test(afterNext || ''));
        if (isSciExp) {
          numStr += s[i++];
          if (s[i] === '+' || s[i] === '-') numStr += s[i++];
          while (i < s.length && /[0-9]/.test(s[i])) numStr += s[i++];
        }
      }
      tokens.push({ type: 'NUMBER', value: numStr });
      continue;
    }

    // Greek / Unicode constants
    if (ch === 'π' || ch === 'φ' || ch === 'τ') {
      tokens.push({ type: 'IDENT', value: ch });
      i++;
      continue;
    }

    // Identifiers (functions, constants, Ans, mod, P, C)
    if (/[A-Za-z]/.test(ch)) {
      let id = '';
      while (i < s.length && /[A-Za-z0-9_]/.test(s[i])) id += s[i++];
      const low = id.toLowerCase();
      if (low === 'mod') {
        tokens.push({ type: 'OP', value: 'mod' });
      } else if (id === 'P' && tokens.length > 0 && isValueEnd(tokens[tokens.length - 1])) {
        tokens.push({ type: 'OP', value: 'nPr' });
      } else if (id === 'C' && tokens.length > 0 && isValueEnd(tokens[tokens.length - 1])) {
        tokens.push({ type: 'OP', value: 'nCr' });
      } else {
        tokens.push({ type: 'IDENT', value: id });
      }
      continue;
    }

    if (ch === '+' || ch === '-' || ch === '*' || ch === '/' || ch === '^') {
      tokens.push({ type: 'OP', value: ch });
      i++;
      continue;
    }
    if (ch === '(') {
      tokens.push({ type: 'LPAREN', value: ch });
      i++;
      continue;
    }
    if (ch === ')') {
      tokens.push({ type: 'RPAREN', value: ch });
      i++;
      continue;
    }
    if (ch === ',') {
      tokens.push({ type: 'COMMA', value: ch });
      i++;
      continue;
    }
    if (ch === '!') {
      tokens.push({ type: 'BANG', value: ch });
      i++;
      continue;
    }
    if (ch === '%') {
      tokens.push({ type: 'PERCENT', value: ch });
      i++;
      continue;
    }
    if (ch === '|') {
      tokens.push({ type: 'ABSBAR', value: ch });
      i++;
      continue;
    }
    throw new Error(`Unsupported symbol: "${ch}"`);
  }

  // Insert implicit multiplication tokens (e.g. 2π, 2(3+4), (2)(3), 3sin(30), 2Ans)
  const expanded: Token[] = [];
  for (let idx = 0; idx < tokens.length; idx++) {
    const curr = tokens[idx];
    if (expanded.length > 0) {
      const prev = expanded[expanded.length - 1];
      const prevEndsValue = isValueEnd(prev);
      const currStartsValue =
        curr.type === 'NUMBER' ||
        curr.type === 'LPAREN' ||
        curr.type === 'IDENT';
      if (prevEndsValue && currStartsValue) {
        expanded.push({ type: 'OP', value: '*' });
      }
    }
    expanded.push(curr);
  }
  return expanded;
}

function isValueEnd(tok: Token): boolean {
  if (tok.type === 'NUMBER' || tok.type === 'RPAREN' || tok.type === 'BANG' || tok.type === 'PERCENT') {
    return true;
  }
  if (tok.type === 'IDENT') {
    const low = tok.value.toLowerCase();
    return low === 'ans' || low in CONST_MAP;
  }
  return false;
}

export function evaluateExpression(
  rawExpression: string,
  options: { angleMode?: AngleMode; ans?: number } = {}
): number {
  const angleMode = options.angleMode ?? 'DEG';
  const ans = options.ans ?? 0;

  const normalized = normalizeExpressionInput(rawExpression);
  if (!normalized) throw new Error('Enter an expression.');

  // Replace balanced |x| bars carefully into abs(...) only when used outside nested cases
  let expr = normalized;
  let barDepth = 0;
  let replacedBars = '';
  for (let i = 0; i < expr.length; i++) {
    if (expr[i] === '|') {
      if (barDepth === 0) {
        replacedBars += 'abs(';
        barDepth = 1;
      } else {
        replacedBars += ')';
        barDepth = 0;
      }
    } else {
      replacedBars += expr[i];
    }
  }
  if (barDepth !== 0) throw new Error('Unclosed absolute value bar "|".');
  expr = replacedBars;

  const tokens = tokenize(expr);
  let pos = 0;

  const peek = (): Token | undefined => tokens[pos];
  const consume = (): Token => tokens[pos++];

  function parseExpression(): number {
    let left = parseTerm();
    while (peek()?.type === 'OP' && (peek()!.value === '+' || peek()!.value === '-')) {
      const op = consume().value;
      const right = parseTerm();
      left = op === '+' ? left + right : left - right;
    }
    return left;
  }

  function parseTerm(): number {
    let left = parseComb();
    while (peek()?.type === 'OP' && (peek()!.value === '*' || peek()!.value === '/' || peek()!.value === 'mod')) {
      const op = consume().value;
      const right = parseComb();
      if (op === '*') left *= right;
      else if (op === '/') {
        if (right === 0) throw new Error('Cannot divide by zero.');
        left /= right;
      } else {
        if (right === 0) throw new Error('Modulus by zero is undefined.');
        left = ((left % right) + right) % right;
      }
    }
    return left;
  }

  function parseComb(): number {
    let left = parseUnary();
    while (peek()?.type === 'OP' && (peek()!.value === 'nPr' || peek()!.value === 'nCr')) {
      const op = consume().value;
      const right = parseUnary();
      left = op === 'nPr' ? permutations(left, right) : combinations(left, right);
    }
    return left;
  }

  function parseUnary(): number {
    if (peek()?.type === 'OP' && (peek()!.value === '+' || peek()!.value === '-')) {
      const op = consume().value;
      const val = parseUnary();
      return op === '-' ? -val : val;
    }
    return parsePower();
  }

  function parsePower(): number {
    const base = parsePostfix();
    if (peek()?.type === 'OP' && peek()!.value === '^') {
      consume();
      const exp = parseUnary(); // right-associative: 2^3^2 = 512, 2^-3 = 0.125
      const result = Math.pow(base, exp);
      if (Number.isNaN(result)) throw new Error('Invalid power (complex result).');
      return result;
    }
    return base;
  }

  function parsePostfix(): number {
    let val = parsePrimary();
    while (peek()?.type === 'BANG' || peek()?.type === 'PERCENT') {
      const tok = consume();
      if (tok.type === 'BANG') val = factorial(val);
      else val = val / 100;
    }
    return val;
  }

  function callFunction(nameLow: string, args: number[]): number {
    const need1 = () => {
      if (args.length !== 1) throw new Error(`${nameLow}() expects 1 argument.`);
      return args[0];
    };
    const need2 = () => {
      if (args.length !== 2) throw new Error(`${nameLow}() expects 2 arguments.`);
      return [args[0], args[1]] as const;
    };

    switch (nameLow) {
      case 'sin': return cleanZero(Math.sin(toRad(need1(), angleMode)));
      case 'cos': return cleanZero(Math.cos(toRad(need1(), angleMode)));
      case 'tan': {
        const a = need1();
        if (angleMode === 'DEG' && Math.abs(((a % 180) + 180) % 180 - 90) < 1e-10) {
          throw new Error('tan(90° + 180°k) is undefined.');
        }
        const c = Math.cos(toRad(a, angleMode));
        if (Math.abs(c) < 1e-12) throw new Error('tan is undefined at this angle.');
        return cleanZero(Math.sin(toRad(a, angleMode)) / c);
      }
      case 'csc': {
        const s = Math.sin(toRad(need1(), angleMode));
        if (Math.abs(s) < 1e-12) throw new Error('csc is undefined (sin = 0).');
        return cleanZero(1 / s);
      }
      case 'sec': {
        const c = Math.cos(toRad(need1(), angleMode));
        if (Math.abs(c) < 1e-12) throw new Error('sec is undefined (cos = 0).');
        return cleanZero(1 / c);
      }
      case 'cot': {
        const a = need1();
        const s = Math.sin(toRad(a, angleMode));
        if (Math.abs(s) < 1e-12) throw new Error('cot is undefined (sin = 0).');
        return cleanZero(Math.cos(toRad(a, angleMode)) / s);
      }
      case 'asin': {
        const x = need1();
        if (x < -1 || x > 1) throw new Error('asin domain is [-1, 1].');
        return cleanZero(fromRad(Math.asin(x), angleMode));
      }
      case 'acos': {
        const x = need1();
        if (x < -1 || x > 1) throw new Error('acos domain is [-1, 1].');
        return cleanZero(fromRad(Math.acos(x), angleMode));
      }
      case 'atan': return cleanZero(fromRad(Math.atan(need1()), angleMode));
      case 'acsc': {
        const x = need1();
        if (Math.abs(x) < 1) throw new Error('acsc domain is |x| ≥ 1.');
        return cleanZero(fromRad(Math.asin(1 / x), angleMode));
      }
      case 'asec': {
        const x = need1();
        if (Math.abs(x) < 1) throw new Error('asec domain is |x| ≥ 1.');
        return cleanZero(fromRad(Math.acos(1 / x), angleMode));
      }
      case 'acot': {
        const x = need1();
        if (x === 0) return angleMode === 'DEG' ? 90 : Math.PI / 2;
        return cleanZero(fromRad(Math.atan(1 / x), angleMode));
      }
      case 'sinh': return Math.sinh(need1());
      case 'cosh': return Math.cosh(need1());
      case 'tanh': return Math.tanh(need1());
      case 'asinh': return Math.asinh(need1());
      case 'acosh': {
        const x = need1();
        if (x < 1) throw new Error('acosh domain is x ≥ 1.');
        return Math.acosh(x);
      }
      case 'atanh': {
        const x = need1();
        if (x <= -1 || x >= 1) throw new Error('atanh domain is (-1, 1).');
        return Math.atanh(x);
      }
      case 'log': {
        if (args.length === 1) {
          if (args[0] <= 0) throw new Error('log domain is x > 0.');
          return Math.log10(args[0]);
        }
        const [x, base] = need2();
        if (x <= 0 || base <= 0 || base === 1) throw new Error('Invalid log(x, base) domain.');
        return Math.log(x) / Math.log(base);
      }
      case 'log10': {
        const x = need1();
        if (x <= 0) throw new Error('log10 domain is x > 0.');
        return Math.log10(x);
      }
      case 'log2': {
        const x = need1();
        if (x <= 0) throw new Error('log2 domain is x > 0.');
        return Math.log2(x);
      }
      case 'ln': {
        const x = need1();
        if (x <= 0) throw new Error('ln domain is x > 0.');
        return Math.log(x);
      }
      case 'exp': return Math.exp(need1());
      case 'sqrt': {
        const x = need1();
        if (x < 0) throw new Error('√ of negative number requires Complex mode.');
        return Math.sqrt(x);
      }
      case 'cbrt': return Math.cbrt(need1());
      case 'abs': return Math.abs(need1());
      case 'recip':
      case 'inv': {
        const x = need1();
        if (x === 0) throw new Error('Cannot take reciprocal of zero.');
        return 1 / x;
      }
      case 'floor': return Math.floor(need1());
      case 'ceil': return Math.ceil(need1());
      case 'round': return Math.round(need1());
      case 'fact': return factorial(need1());
      case 'rand': return Math.random();
      case 'npr': {
        const [n, r] = need2();
        return permutations(n, r);
      }
      case 'ncr': {
        const [n, r] = need2();
        return combinations(n, r);
      }
      case 'mod': {
        const [a, b] = need2();
        if (b === 0) throw new Error('Modulus by zero is undefined.');
        return ((a % b) + b) % b;
      }
      case 'pow': {
        const [a, b] = need2();
        return Math.pow(a, b);
      }
      case 'root': {
        const [n, x] = need2();
        if (n === 0) throw new Error('0th root is undefined.');
        if (x < 0 && Math.abs(n % 2) === 1) return -Math.pow(-x, 1 / n);
        if (x < 0) throw new Error('Even root of negative number requires Complex mode.');
        return Math.pow(x, 1 / n);
      }
      default:
        throw new Error(`Unknown function: ${nameLow}()`);
    }
  }

  function parsePrimary(): number {
    const tok = peek();
    if (!tok) throw new Error('Unexpected end of expression.');

    if (tok.type === 'NUMBER') {
      consume();
      const val = Number(tok.value);
      if (Number.isNaN(val)) throw new Error(`Invalid number: ${tok.value}`);
      return val;
    }

    if (tok.type === 'IDENT') {
      consume();
      const low = tok.value.toLowerCase();
      if (low === 'ans') return ans;
      if (low in CONST_MAP) return CONST_MAP[low];

      if (KNOWN_FUNCS.has(low)) {
        const args: number[] = [];
        if (peek()?.type === 'LPAREN') {
          consume();
          if (peek()?.type !== 'RPAREN') {
            args.push(parseExpression());
            while (peek()?.type === 'COMMA') {
              consume();
              args.push(parseExpression());
            }
          }
          if (peek()?.type !== 'RPAREN') throw new Error(`Missing ")" for ${tok.value}().`);
          consume();
        } else if (low !== 'rand') {
          // Allow shorthand like sin30 or √9
          args.push(parsePower());
        }
        return callFunction(low, args);
      }

      throw new Error(`Unknown identifier: "${tok.value}"`);
    }

    if (tok.type === 'LPAREN') {
      consume();
      const val = parseExpression();
      if (peek()?.type !== 'RPAREN') throw new Error('Missing closing parenthesis ")".');
      consume();
      return val;
    }

    throw new Error(`Unexpected token: "${tok.value}"`);
  }

  const result = parseExpression();
  if (pos < tokens.length) {
    throw new Error(`Unexpected token: "${tokens[pos].value}"`);
  }
  if (!Number.isFinite(result)) {
    throw new Error('Result is undefined or overflows.');
  }
  return cleanZero(result);
}

// ============================================================================
// Complex Numbers Engine
// ============================================================================

export interface Complex {
  re: number;
  im: number;
}

export function formatComplex(z: Complex, digits = 6): string {
  const re = Math.abs(z.re) < 1e-10 ? 0 : Number(z.re.toPrecision(digits));
  const im = Math.abs(z.im) < 1e-10 ? 0 : Number(z.im.toPrecision(digits));
  if (im === 0) return String(re);
  if (re === 0) return im === 1 ? 'i' : im === -1 ? '-i' : `${im}i`;
  const sign = im > 0 ? '+' : '−';
  const absIm = Math.abs(im);
  return `${re} ${sign} ${absIm === 1 ? '' : absIm}i`;
}

export function complexAdd(a: Complex, b: Complex): Complex {
  return { re: a.re + b.re, im: a.im + b.im };
}

export function complexSub(a: Complex, b: Complex): Complex {
  return { re: a.re - b.re, im: a.im - b.im };
}

export function complexMul(a: Complex, b: Complex): Complex {
  return { re: a.re * b.re - a.im * b.im, im: a.re * b.im + a.im * b.re };
}

export function complexDiv(a: Complex, b: Complex): Complex {
  const denom = b.re * b.re + b.im * b.im;
  if (denom === 0) throw new Error('Cannot divide by 0 + 0i.');
  return { re: (a.re * b.re + a.im * b.im) / denom, im: (a.im * b.re - a.re * b.im) / denom };
}

export function complexConj(a: Complex): Complex {
  return { re: a.re, im: -a.im };
}

export function complexMag(a: Complex): number {
  return Math.hypot(a.re, a.im);
}

export function complexArg(a: Complex, mode: AngleMode): number {
  return cleanZero(fromRad(Math.atan2(a.im, a.re), mode));
}

export function complexFromPolar(r: number, theta: number, mode: AngleMode): Complex {
  const rad = toRad(theta, mode);
  return { re: cleanZero(r * Math.cos(rad)), im: cleanZero(r * Math.sin(rad)) };
}

export function complexPow(a: Complex, n: number): Complex {
  const r = complexMag(a);
  if (r === 0) return n === 0 ? { re: 1, im: 0 } : { re: 0, im: 0 };
  const theta = Math.atan2(a.im, a.re);
  const rn = Math.pow(r, n);
  return { re: cleanZero(rn * Math.cos(n * theta)), im: cleanZero(rn * Math.sin(n * theta)) };
}

export function complexSqrt(a: Complex): Complex {
  return complexPow(a, 0.5);
}

// ============================================================================
// Matrix Engine (2x2 to 4x4)
// ============================================================================

export type Matrix = number[][];

export function matrixAdd(A: Matrix, B: Matrix): Matrix {
  return A.map((row, i) => row.map((v, j) => cleanZero(v + B[i][j])));
}

export function matrixSub(A: Matrix, B: Matrix): Matrix {
  return A.map((row, i) => row.map((v, j) => cleanZero(v - B[i][j])));
}

export function matrixScalarMul(A: Matrix, k: number): Matrix {
  return A.map((row) => row.map((v) => cleanZero(v * k)));
}

export function matrixMul(A: Matrix, B: Matrix): Matrix {
  const n = A.length;
  const m = B[0].length;
  const inner = B.length;
  const out: Matrix = Array.from({ length: n }, () => Array(m).fill(0));
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < m; j++) {
      let sum = 0;
      for (let k = 0; k < inner; k++) sum += A[i][k] * B[k][j];
      out[i][j] = cleanZero(sum);
    }
  }
  return out;
}

export function matrixTranspose(A: Matrix): Matrix {
  const rows = A.length;
  const cols = A[0].length;
  return Array.from({ length: cols }, (_, j) => Array.from({ length: rows }, (__, i) => A[i][j]));
}

export function matrixTrace(A: Matrix): number {
  let sum = 0;
  for (let i = 0; i < Math.min(A.length, A[0].length); i++) sum += A[i][i];
  return cleanZero(sum);
}

export function matrixDeterminant(A: Matrix): number {
  const n = A.length;
  const M = A.map((r) => [...r]);
  let det = 1;
  let swaps = 0;

  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(M[row][col]) > Math.abs(M[pivot][col])) pivot = row;
    }
    if (Math.abs(M[pivot][col]) < 1e-12) return 0;
    if (pivot !== col) {
      [M[col], M[pivot]] = [M[pivot], M[col]];
      swaps++;
    }
    det *= M[col][col];
    for (let row = col + 1; row < n; row++) {
      const factor = M[row][col] / M[col][col];
      for (let k = col; k < n; k++) M[row][k] -= factor * M[col][k];
    }
  }
  return cleanZero(swaps % 2 === 0 ? det : -det);
}

export function matrixInverse(A: Matrix): Matrix {
  const n = A.length;
  const aug = A.map((row, i) => [...row, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);

  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(aug[row][col]) > Math.abs(aug[pivot][col])) pivot = row;
    }
    if (Math.abs(aug[pivot][col]) < 1e-12) {
      throw new Error('Matrix is singular (determinant = 0) and cannot be inverted.');
    }
    if (pivot !== col) [aug[col], aug[pivot]] = [aug[pivot], aug[col]];
    const pv = aug[col][col];
    for (let k = 0; k < 2 * n; k++) aug[col][k] /= pv;
    for (let row = 0; row < n; row++) {
      if (row === col) continue;
      const factor = aug[row][col];
      for (let k = 0; k < 2 * n; k++) aug[row][k] -= factor * aug[col][k];
    }
  }
  return aug.map((row) => row.slice(n).map((v) => cleanZero(v)));
}

export function matrixRank(A: Matrix): number {
  const M = A.map((r) => [...r]);
  const rows = M.length;
  const cols = M[0].length;
  let rank = 0;

  for (let col = 0; col < cols && rank < rows; col++) {
    let pivot = rank;
    for (let r = rank + 1; r < rows; r++) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    if (Math.abs(M[pivot][col]) < 1e-10) continue;
    [M[rank], M[pivot]] = [M[pivot], M[rank]];
    const pv = M[rank][col];
    for (let c = col; c < cols; c++) M[rank][c] /= pv;
    for (let r = 0; r < rows; r++) {
      if (r !== rank && Math.abs(M[r][col]) > 1e-10) {
        const factor = M[r][col];
        for (let c = col; c < cols; c++) M[r][c] -= factor * M[rank][c];
      }
    }
    rank++;
  }
  return rank;
}

// ============================================================================
// Statistics Engine
// ============================================================================

export interface StatisticsSummary {
  n: number;
  sum: number;
  sumSq: number;
  mean: number;
  median: number;
  modes: number[];
  min: number;
  max: number;
  range: number;
  sampleVariance: number;
  popVariance: number;
  sampleStdDev: number;
  popStdDev: number;
  q1: number;
  q3: number;
  iqr: number;
  skewness: number | null;
}

export interface RegressionResult {
  slope: number;
  intercept: number;
  r: number;
  rSquared: number;
}

export function parseNumberList(raw: string): number[] {
  const parts = (raw || '')
    .split(/[\s,;]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  const nums = parts.map((p) => {
    const v = Number(p);
    if (!Number.isFinite(v)) throw new Error(`Invalid number in dataset: "${p}"`);
    return v;
  });
  return nums;
}

function quantile(sorted: number[], p: number): number {
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}

export function computeStatistics(values: number[]): StatisticsSummary {
  if (values.length === 0) throw new Error('Enter at least one number.');
  const sorted = [...values].sort((a, b) => a - b);
  const n = sorted.length;
  const sum = sorted.reduce((acc, v) => acc + v, 0);
  const sumSq = sorted.reduce((acc, v) => acc + v * v, 0);
  const mean = sum / n;
  const median = quantile(sorted, 0.5);
  const q1 = quantile(sorted, 0.25);
  const q3 = quantile(sorted, 0.75);
  const min = sorted[0];
  const max = sorted[n - 1];

  const freq = new Map<number, number>();
  let maxFreq = 0;
  for (const v of sorted) {
    const f = (freq.get(v) || 0) + 1;
    freq.set(v, f);
    if (f > maxFreq) maxFreq = f;
  }
  const modes = maxFreq > 1 ? [...freq.entries()].filter(([, f]) => f === maxFreq).map(([v]) => v) : [];

  const ss = sorted.reduce((acc, v) => acc + (v - mean) ** 2, 0);
  const popVariance = ss / n;
  const sampleVariance = n > 1 ? ss / (n - 1) : 0;
  const popStdDev = Math.sqrt(popVariance);
  const sampleStdDev = Math.sqrt(sampleVariance);

  let skewness: number | null = null;
  if (n >= 3 && sampleStdDev > 0) {
    const m3 = sorted.reduce((acc, v) => acc + ((v - mean) / sampleStdDev) ** 3, 0);
    skewness = (n / ((n - 1) * (n - 2))) * m3;
  }

  return {
    n,
    sum: cleanZero(sum),
    sumSq: cleanZero(sumSq),
    mean: cleanZero(mean),
    median: cleanZero(median),
    modes,
    min,
    max,
    range: cleanZero(max - min),
    sampleVariance: cleanZero(sampleVariance),
    popVariance: cleanZero(popVariance),
    sampleStdDev: cleanZero(sampleStdDev),
    popStdDev: cleanZero(popStdDev),
    q1: cleanZero(q1),
    q3: cleanZero(q3),
    iqr: cleanZero(q3 - q1),
    skewness: skewness !== null ? cleanZero(skewness) : null,
  };
}

export function computeLinearRegression(xs: number[], ys: number[]): RegressionResult {
  if (xs.length < 2 || ys.length < 2) throw new Error('Enter at least 2 (X, Y) pairs.');
  if (xs.length !== ys.length) throw new Error(`X has ${xs.length} values and Y has ${ys.length} values — counts must match.`);
  const n = xs.length;
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;
  let num = 0;
  let dx = 0;
  let dy = 0;
  for (let i = 0; i < n; i++) {
    num += (xs[i] - mx) * (ys[i] - my);
    dx += (xs[i] - mx) ** 2;
    dy += (ys[i] - my) ** 2;
  }
  if (dx === 0) throw new Error('All X values are identical; slope is undefined.');
  const slope = num / dx;
  const intercept = my - slope * mx;
  const r = dy === 0 ? 1 : num / Math.sqrt(dx * dy);
  return {
    slope: cleanZero(slope),
    intercept: cleanZero(intercept),
    r: cleanZero(r),
    rSquared: cleanZero(r * r),
  };
}

// ============================================================================
// Equation Solvers (Linear 1-var, 2x2, 3x3 & Quadratic)
// ============================================================================

export function solveLinear1(a: number, b: number, c: number): { summary: string; steps: string[] } {
  if (Math.abs(a) < 1e-12) {
    if (Math.abs(b - c) < 1e-12) {
      return { summary: 'Infinite solutions (identity)', steps: [`${b} = ${c} holds for all real x.`] };
    }
    return { summary: 'No solution (contradiction)', steps: [`${b} ≠ ${c}, so no x satisfies the equation.`] };
  }
  const rhs = c - b;
  const x = cleanZero(rhs / a);
  return {
    summary: `x = ${formatCalcNumber(x)}`,
    steps: [
      `Start: ${a}x + ${b} = ${c}`,
      `Subtract ${b}: ${a}x = ${formatCalcNumber(rhs)}`,
      `Divide by ${a}: x = ${formatCalcNumber(x)}`,
    ],
  };
}

export function solveQuadratic(a: number, b: number, c: number): {
  discriminant: number;
  kind: 'two_real' | 'repeated_real' | 'complex';
  rootsText: string[];
  vertex: { x: number; y: number };
  steps: string[];
} {
  if (Math.abs(a) < 1e-12) {
    const lin = solveLinear1(b, c, 0);
    return {
      discriminant: 0,
      kind: 'repeated_real',
      rootsText: [lin.summary],
      vertex: { x: 0, y: c },
      steps: ['Since a = 0, equation reduces to linear:', ...lin.steps],
    };
  }
  const disc = cleanZero(b * b - 4 * a * c);
  const vx = cleanZero(-b / (2 * a));
  const vy = cleanZero(a * vx * vx + b * vx + c);
  const steps = [
    `Standard form: ${a}x² + ${b}x + ${c} = 0`,
    `Discriminant Δ = b² − 4ac = (${b})² − 4(${a})(${c}) = ${formatCalcNumber(disc)}`,
  ];

  if (disc > 0) {
    const sd = Math.sqrt(disc);
    const x1 = cleanZero((-b + sd) / (2 * a));
    const x2 = cleanZero((-b - sd) / (2 * a));
    steps.push(`Δ > 0 → two distinct real roots: x = (−b ± √Δ) / 2a`);
    steps.push(`x₁ = ${formatCalcNumber(x1)},  x₂ = ${formatCalcNumber(x2)}`);
    return {
      discriminant: disc,
      kind: 'two_real',
      rootsText: [`x₁ = ${formatCalcNumber(x1)}`, `x₂ = ${formatCalcNumber(x2)}`],
      vertex: { x: vx, y: vy },
      steps,
    };
  }
  if (Math.abs(disc) < 1e-12) {
    const x = cleanZero(-b / (2 * a));
    steps.push(`Δ = 0 → one repeated real root: x = −b / 2a = ${formatCalcNumber(x)}`);
    return {
      discriminant: 0,
      kind: 'repeated_real',
      rootsText: [`x = ${formatCalcNumber(x)} (double root)`],
      vertex: { x: vx, y: vy },
      steps,
    };
  }
  const realPart = cleanZero(-b / (2 * a));
  const imagPart = cleanZero(Math.sqrt(-disc) / Math.abs(2 * a));
  const r1 = formatComplex({ re: realPart, im: imagPart });
  const r2 = formatComplex({ re: realPart, im: -imagPart });
  steps.push(`Δ < 0 → complex conjugate roots:`);
  steps.push(`x₁ = ${r1},  x₂ = ${r2}`);
  return {
    discriminant: disc,
    kind: 'complex',
    rootsText: [`x₁ = ${r1}`, `x₂ = ${r2}`],
    vertex: { x: vx, y: vy },
    steps,
  };
}

export function solveLinearSystem(A: number[][], b: number[]): {
  status: 'unique' | 'infinite' | 'none';
  values?: number[];
  message: string;
} {
  const n = A.length;
  const aug = A.map((row, i) => [...row, b[i]]);
  const rankA = matrixRank(A);
  const rankAug = matrixRank(aug);

  if (rankA < rankAug) {
    return { status: 'none', message: 'No solution (inconsistent system).' };
  }
  if (rankA < n) {
    return { status: 'infinite', message: 'Infinitely many solutions (dependent equations).' };
  }
  const inv = matrixInverse(A);
  const sol = inv.map((row) => cleanZero(row.reduce((sum, v, j) => sum + v * b[j], 0)));
  return { status: 'unique', values: sol, message: 'Unique solution found.' };
}

// ============================================================================
// Number Systems & Bitwise Engine (BigInt + Fractional + 2's Complement)
// ============================================================================

export type BaseRadix = 2 | 8 | 10 | 16;

const BASE_REGEX: Record<BaseRadix, RegExp> = {
  2: /^-?[01]+(\.[01]+)?$/,
  8: /^-?[0-7]+(\.[0-7]+)?$/,
  10: /^-?[0-9]+(\.[0-9]+)?$/,
  16: /^-?[0-9a-fA-F]+(\.[0-9a-fA-F]+)?$/,
};

export function parseBigIntInBase(raw: string, base: BaseRadix): bigint {
  const cleaned = raw.trim().replace(/\s+/g, '');
  if (!cleaned) throw new Error('Enter a value.');
  const neg = cleaned.startsWith('-');
  const body = neg ? cleaned.slice(1) : cleaned;
  const intPart = body.split('.')[0];
  if (!intPart) throw new Error('Invalid integer digits.');
  let acc = 0n;
  const b = BigInt(base);
  for (const ch of intPart.toLowerCase()) {
    const d = parseInt(ch, base);
    if (Number.isNaN(d) || d < 0 || d >= base) {
      throw new Error(`Invalid digit "${ch}" for base ${base}.`);
    }
    acc = acc * b + BigInt(d);
  }
  return neg ? -acc : acc;
}

export function convertNumberBase(raw: string, fromBase: BaseRadix, toBase: BaseRadix): string {
  const trimmed = (raw || '').trim().replace(/\s+/g, '');
  if (!trimmed) return '';
  if (!BASE_REGEX[fromBase].test(trimmed)) {
    throw new Error(`Invalid base-${fromBase} number: "${trimmed}"`);
  }
  const neg = trimmed.startsWith('-');
  const body = neg ? trimmed.slice(1) : trimmed;
  const [intStr, fracStr] = body.split('.');
  const intBig = parseBigIntInBase(intStr, fromBase);
  let outInt = intBig.toString(toBase).toUpperCase();
  if (neg && intBig !== 0n) outInt = '-' + outInt;
  if (!fracStr) return outInt;

  // Fractional conversion (up to 10 digits)
  let fracVal = 0;
  for (let i = 0; i < fracStr.length; i++) {
    fracVal += parseInt(fracStr[i], fromBase) / Math.pow(fromBase, i + 1);
  }
  let outFrac = '';
  let rem = fracVal;
  for (let step = 0; step < 10 && rem > 1e-12; step++) {
    rem *= toBase;
    const digit = Math.floor(rem);
    outFrac += digit.toString(toBase).toUpperCase();
    rem -= digit;
  }
  if (neg && intBig === 0n && outFrac) outInt = '-0';
  return outFrac ? `${outInt}.${outFrac}` : outInt;
}

export function twosComplementBinary(value: bigint, bits: 8 | 16 | 32): string {
  const mask = (1n << BigInt(bits)) - 1n;
  const wrapped = value & mask;
  const bin = wrapped.toString(2).padStart(bits, '0');
  // Group by 4 bits for readability
  return bin.replace(/(.{4})(?=.)/g, '$1 ');
}

export type BitwiseOp = 'AND' | 'OR' | 'XOR' | 'NOT' | 'SHL' | 'SHR';

export function computeBitwise(a: bigint, b: bigint, op: BitwiseOp, bits: 8 | 16 | 32 = 32): bigint {
  const mask = (1n << BigInt(bits)) - 1n;
  const ua = a & mask;
  const ub = b & mask;
  switch (op) {
    case 'AND': return ua & ub;
    case 'OR': return ua | ub;
    case 'XOR': return ua ^ ub;
    case 'NOT': return (~ua) & mask;
    case 'SHL': return (ua << (ub % BigInt(bits))) & mask;
    case 'SHR': return ua >> (ub % BigInt(bits));
  }
}
