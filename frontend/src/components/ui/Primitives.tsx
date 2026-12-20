import React, { useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import gsap from 'gsap';
import * as Tooltip from '@radix-ui/react-tooltip';
import { cn } from '../../lib/utils';

/** Shared Motion easing tuned for Linear/Vercel crispness */
export const EASE_OUT_EXPO: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface BentoCardProps extends React.HTMLAttributes<HTMLDivElement> {
  delay?: number;
  variant?: 'default' | 'hero' | 'subtle';
  interactive?: boolean;
  children?: React.ReactNode;
}

/**
 * Core hybrid Bento + Glass + Linear card container.
 * Uses hairline borders, restrained frosted glass, and calm Motion entrances.
 */
export const BentoCard: React.FC<BentoCardProps> = ({
  delay = 0,
  variant = 'default',
  interactive = true,
  className,
  children,
  ...props
}) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.38, delay, ease: EASE_OUT_EXPO }}
      whileHover={interactive ? { y: -2, transition: { duration: 0.18, ease: 'easeOut' } } : undefined}
      className={cn(
        'relative overflow-hidden rounded-3xl',
        variant === 'default' && 'bento-card',
        variant === 'hero' &&
          'bento-card border-focus/25 bg-surface/90 dark:bg-surface/75',
        variant === 'subtle' &&
          'rounded-2xl border border-border/80 bg-surface-muted/45 backdrop-blur-sm transition-colors hover:border-focus/30',
        className
      )}
      {...(props as any)}
    >
      {children}
    </motion.div>
  );
};

/**
 * GSAP-choreographed numeric counter that animates smoothly to live API values.
 */
export const AnimatedNumber: React.FC<{
  value: number;
  decimals?: number;
  suffix?: string;
  className?: string;
}> = ({ value, decimals = 0, suffix = '', className }) => {
  const spanRef = useRef<HTMLSpanElement>(null);
  const proxyRef = useRef<{ val: number }>({ val: 0 });

  useEffect(() => {
    const el = spanRef.current;
    if (!el) return;

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      el.textContent = `${value.toFixed(decimals)}${suffix}`;
      proxyRef.current.val = value;
      return;
    }

    const tween = gsap.to(proxyRef.current, {
      val: value,
      duration: 0.85,
      ease: 'power3.out',
      onUpdate: () => {
        if (spanRef.current) {
          spanRef.current.textContent = `${proxyRef.current.val.toFixed(decimals)}${suffix}`;
        }
      },
    });

    return () => {
      tween.kill();
    };
  }, [value, decimals, suffix]);

  return (
    <span ref={spanRef} className={className}>
      {`${value.toFixed(decimals)}${suffix}`}
    </span>
  );
};

/**
 * Crisp animated SVG progress ring for syllabus/readiness metrics.
 */
export const ProgressRing: React.FC<{
  percent: number;
  size?: number;
  strokeWidth?: number;
  label?: string;
  accentColor?: string;
}> = ({ percent, size = 96, strokeWidth = 7, label = 'Ready', accentColor }) => {
  const clamped = Math.max(0, Math.min(100, percent));
  const r = (size - strokeWidth * 2) / 2;
  const circumference = 2 * Math.PI * r;
  const targetOffset = circumference - (clamped / 100) * circumference;

  return (
    <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke="currentColor"
          strokeWidth={strokeWidth}
          className="text-border"
          fill="transparent"
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={accentColor || 'currentColor'}
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: targetOffset }}
          transition={{ duration: 0.9, ease: EASE_OUT_EXPO }}
          strokeLinecap="round"
          className={accentColor ? '' : 'text-focus'}
          fill="transparent"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center font-heading">
        <span className="text-lg font-bold text-ink leading-none">
          <AnimatedNumber value={clamped} decimals={0} suffix="%" />
        </span>
        <span className="text-[10px] font-medium text-ink-muted uppercase tracking-wider mt-0.5">
          {label}
        </span>
      </div>
    </div>
  );
};

/**
 * Minimal crisp SVG sparkline built from real trend points.
 */
export const SparklineChart: React.FC<{
  points: number[];
  height?: number;
  className?: string;
}> = ({ points, height = 44, className }) => {
  const width = 200;
  const safePoints = points.length >= 2 ? points : [0, 0, 0, 0];
  const maxVal = Math.max(100, ...safePoints);
  const minVal = Math.min(0, ...safePoints);
  const range = Math.max(1, maxVal - minVal);

  const coords = safePoints.map((p, idx) => {
    const x = (idx / Math.max(1, safePoints.length - 1)) * (width - 8) + 4;
    const y = height - 6 - ((p - minVal) / range) * (height - 12);
    return { x, y };
  });

  const linePath = coords.map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x} ${c.y}`).join(' ');
  const areaPath = `${linePath} L ${coords[coords.length - 1].x} ${height} L ${coords[0].x} ${height} Z`;
  const last = coords[coords.length - 1];

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className={cn('w-full overflow-visible', className)}
      style={{ height }}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--color-focus)" stopOpacity="0.28" />
          <stop offset="100%" stopColor="var(--color-focus)" stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill="url(#sparkFill)" />
      <motion.path
        d={linePath}
        fill="none"
        stroke="var(--color-focus)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0, opacity: 0.4 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.85, ease: EASE_OUT_EXPO }}
      />
      <circle cx={last.x} cy={last.y} r="3.2" fill="var(--color-focus)" />
    </svg>
  );
};

/**
 * Crisp Linear-inspired status pill with optional live dot.
 */
export const StatusPill: React.FC<{
  tone?: 'focus' | 'good' | 'spark' | 'weak' | 'muted';
  dot?: boolean;
  pulse?: boolean;
  children: React.ReactNode;
  className?: string;
}> = ({ tone = 'muted', dot = false, pulse = false, children, className }) => {
  const styles: Record<string, string> = {
    focus: 'bg-focus/10 text-focus border-focus/25',
    good: 'bg-good/10 text-good border-good/25',
    spark: 'bg-spark/10 text-spark border-spark/25',
    weak: 'bg-weak/10 text-weak border-weak/25',
    muted: 'bg-surface-muted/80 text-ink-muted border-border',
  };
  const dotColors: Record<string, string> = {
    focus: 'bg-focus',
    good: 'bg-good',
    spark: 'bg-spark',
    weak: 'bg-weak',
    muted: 'bg-ink-muted',
  };
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-medium whitespace-nowrap',
        styles[tone],
        className
      )}
    >
      {dot && (
        <span
          className={cn('h-1.5 w-1.5 rounded-full flex-shrink-0', dotColors[tone], pulse && 'animate-pulse')}
        />
      )}
      {children}
    </span>
  );
};

/**
 * Minimal Linear-inspired page header with mono eyebrow, tight heading, and optional right slot.
 */
export const PageHeader: React.FC<{
  eyebrow: string;
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ eyebrow, title, description, action }) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.3, ease: EASE_OUT_EXPO }}
    className="flex flex-col md:flex-row md:items-end justify-between gap-4 pb-1"
  >
    <div className="space-y-1">
      <p className="text-[11px] font-mono uppercase tracking-[0.14em] text-focus font-medium">
        {eyebrow}
      </p>
      <h2 className="font-heading font-bold text-2xl md:text-3xl text-ink tracking-tight">
        {title}
      </h2>
      {description && (
        <p className="text-xs md:text-sm text-ink-muted max-w-2xl">{description}</p>
      )}
    </div>
    {action && <div className="flex flex-wrap items-center gap-2 flex-shrink-0">{action}</div>}
  </motion.div>
);

/**
 * Accessible Radix UI Tooltip wrapper for sidebar items and icon controls.
 */
export const RadixTooltip: React.FC<{
  content: string;
  side?: 'top' | 'right' | 'bottom' | 'left';
  disabled?: boolean;
  children: React.ReactElement;
}> = ({ content, side = 'right', disabled = false, children }) => {
  if (disabled) return children;
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content
          side={side}
          sideOffset={8}
          className="z-50 rounded-lg border border-border bg-surface/95 backdrop-blur-md px-2.5 py-1.5 text-[11px] font-medium text-ink shadow-lg animate-in fade-in-0 zoom-in-95"
        >
          {content}
          <Tooltip.Arrow className="fill-border" />
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
};
