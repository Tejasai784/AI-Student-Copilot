import React from 'react';

interface ChartTooltipPayloadItem {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string;
  payload?: Record<string, unknown>;
}

interface ChartTooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: ChartTooltipPayloadItem[];
  valueFormatter?: (value: number | string, item: ChartTooltipPayloadItem) => string;
  labelFormatter?: (label: string | number, payload?: ChartTooltipPayloadItem[]) => string;
}

/** Shared theme-aware Recharts tooltip using ASIP semantic Tailwind tokens. */
export const ChartTooltip: React.FC<ChartTooltipProps> = ({
  active,
  label,
  payload,
  valueFormatter,
  labelFormatter,
}) => {
  if (!active || !payload || payload.length === 0) return null;

  const heading = labelFormatter ? labelFormatter(label ?? '', payload) : String(label ?? '');

  return (
    <div className="rounded-xl border border-border bg-surface/95 backdrop-blur-md px-3 py-2 shadow-xl text-xs space-y-1 min-w-[140px]">
      {heading && (
        <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted border-b border-border/60 pb-1">
          {heading}
        </p>
      )}
      {payload.map((entry, idx) => {
        const displayVal =
          valueFormatter && entry.value !== undefined
            ? valueFormatter(entry.value, entry)
            : String(entry.value ?? '');
        return (
          <div key={idx} className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-1.5 text-ink-muted">
              <span
                className="h-2 w-2 rounded-full flex-shrink-0"
                style={{ backgroundColor: entry.color || 'var(--color-focus)' }}
              />
              <span className="truncate">{entry.name || entry.dataKey}</span>
            </span>
            <span className="font-mono font-semibold text-ink">{displayVal}</span>
          </div>
        );
      })}
    </div>
  );
};
