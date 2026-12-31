import React, { useEffect, useState } from 'react';
import { CalendarDays } from 'lucide-react';

interface SplitFlapDigitProps {
  digit: string;
  accent?: boolean;
}

const SplitFlapDigit: React.FC<SplitFlapDigitProps> = ({ digit, accent = false }) => {
  const [current, setCurrent] = useState(digit);
  const [prev, setPrev] = useState(digit);
  const [flipping, setFlipping] = useState(false);

  useEffect(() => {
    if (digit === current) return;
    setPrev(current);
    setCurrent(digit);
    setFlipping(true);
    const t = window.setTimeout(() => setFlipping(false), 480);
    return () => window.clearTimeout(t);
  }, [digit, current]);

  const textColor = accent
    ? 'text-focus dark:text-[#b49cee]'
    : 'text-ink dark:text-[#f3f0fa]';

  const tileBase =
    'bg-gradient-to-b from-white via-[#f7f4fd] to-[#ece6f7] dark:from-[#1f1a36] dark:via-[#161229] dark:to-[#110e20] border-border dark:border-white/10';

  return (
    <div
      className={`relative w-[26px] sm:w-[30px] h-[38px] sm:h-[42px] rounded-lg border shadow-sm select-none overflow-hidden ${tileBase}`}
      style={{ perspective: '220px' }}
    >
      {/* Top static half (new digit) */}
      <div className="absolute inset-x-0 top-0 h-1/2 overflow-hidden flex items-end justify-center bg-black/[0.015] dark:bg-white/[0.03]">
        <span
          className={`font-mono font-bold text-[19px] sm:text-[22px] leading-none translate-y-[50%] tabular-nums ${textColor}`}
        >
          {current}
        </span>
      </div>

      {/* Bottom static half (previous digit during flip, new digit when settled) */}
      <div className="absolute inset-x-0 bottom-0 h-1/2 overflow-hidden flex items-start justify-center bg-black/[0.04] dark:bg-black/25">
        <span
          className={`font-mono font-bold text-[19px] sm:text-[22px] leading-none -translate-y-[50%] tabular-nums ${textColor}`}
        >
          {flipping ? prev : current}
        </span>
      </div>

      {/* Animated falling top flap (previous digit) */}
      {flipping && (
        <div
          key={`top-${prev}-${current}`}
          className="absolute inset-x-0 top-0 h-1/2 overflow-hidden flex items-end justify-center origin-bottom border-b border-black/15 dark:border-black/50 bg-[#f6f2fc] dark:bg-[#1e1934] animate-flip-top"
          style={{ backfaceVisibility: 'hidden' }}
        >
          <span
            className={`font-mono font-bold text-[19px] sm:text-[22px] leading-none translate-y-[50%] tabular-nums ${textColor}`}
          >
            {prev}
          </span>
        </div>
      )}

      {/* Animated unfolding bottom flap (new digit) */}
      {flipping && (
        <div
          key={`bot-${prev}-${current}`}
          className="absolute inset-x-0 bottom-0 h-1/2 overflow-hidden flex items-start justify-center origin-top bg-[#ece6f7] dark:bg-[#120e22] animate-flip-bottom"
          style={{ backfaceVisibility: 'hidden' }}
        >
          <span
            className={`font-mono font-bold text-[19px] sm:text-[22px] leading-none -translate-y-[50%] tabular-nums ${textColor}`}
          >
            {current}
          </span>
        </div>
      )}

      {/* Center hinge seam */}
      <div className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-[0.5px] h-[1.5px] bg-black/15 dark:bg-black/65 z-10" />
      <div className="pointer-events-none absolute left-0 top-1/2 -translate-y-1/2 w-[2px] h-[5px] bg-black/20 dark:bg-black/70 rounded-r-sm z-10" />
      <div className="pointer-events-none absolute right-0 top-1/2 -translate-y-1/2 w-[2px] h-[5px] bg-black/20 dark:bg-black/70 rounded-l-sm z-10" />
    </div>
  );
};

const ColonSeparator: React.FC = () => (
  <div className="flex flex-col items-center justify-center gap-1.5 px-0.5 pb-3" aria-hidden="true">
    <span className="h-1 w-1 rounded-full bg-ink-muted/65 dark:bg-white/35" />
    <span className="h-1 w-1 rounded-full bg-ink-muted/65 dark:bg-white/35" />
  </div>
);

export const SplitFlapClock: React.FC = () => {
  const [now, setNow] = useState<Date>(() => new Date());

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const rawHours = now.getHours();
  const period = rawHours >= 12 ? 'PM' : 'AM';
  const hours12 = rawHours % 12 || 12;
  const hh = String(hours12).padStart(2, '0');
  const mm = String(now.getMinutes()).padStart(2, '0');
  const ss = String(now.getSeconds()).padStart(2, '0');

  const dateLabel = now.toLocaleDateString(undefined, {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });

  return (
    <div
      className="inline-flex flex-col items-start sm:items-end gap-1.5 px-3 py-2.5 rounded-2xl border border-border/80 bg-surface/75 dark:bg-[#0b0916]/85 backdrop-blur-md shadow-[0_6px_22px_-10px_rgba(124,92,191,0.28)]"
      aria-label={`Current time ${hh}:${mm}:${ss} ${period}, ${dateLabel}`}
    >
      <div className="flex items-center gap-1">
        {/* Hours */}
        <div className="flex flex-col items-center gap-0.5">
          <div className="flex items-center gap-1">
            <SplitFlapDigit digit={hh[0]} />
            <SplitFlapDigit digit={hh[1]} />
          </div>
          <span className="text-[8px] font-mono tracking-[0.18em] text-ink-muted/80 uppercase">
            HRS
          </span>
        </div>

        <ColonSeparator />

        {/* Minutes */}
        <div className="flex flex-col items-center gap-0.5">
          <div className="flex items-center gap-1">
            <SplitFlapDigit digit={mm[0]} />
            <SplitFlapDigit digit={mm[1]} />
          </div>
          <span className="text-[8px] font-mono tracking-[0.18em] text-ink-muted/80 uppercase">
            MIN
          </span>
        </div>

        <ColonSeparator />

        {/* Seconds (accent colored like reference split-flap clock) */}
        <div className="flex flex-col items-center gap-0.5">
          <div className="flex items-center gap-1">
            <SplitFlapDigit digit={ss[0]} accent />
            <SplitFlapDigit digit={ss[1]} accent />
          </div>
          <span className="text-[8px] font-mono tracking-[0.18em] text-focus/90 uppercase">
            SEC
          </span>
        </div>

        {/* AM / PM Period Badge */}
        <div className="flex flex-col items-center justify-center pl-1 pb-3">
          <span className="px-1.5 py-0.5 rounded-md border border-focus/30 bg-focus/12 text-focus font-mono font-bold text-[10px] tracking-wider leading-none">
            {period}
          </span>
        </div>
      </div>

      {/* Live Date */}
      <div className="flex items-center gap-1.5 text-[11px] font-mono text-ink-muted">
        <CalendarDays size={11} className="text-focus flex-shrink-0" />
        <span className="font-medium text-ink/85">{dateLabel}</span>
      </div>
    </div>
  );
};
