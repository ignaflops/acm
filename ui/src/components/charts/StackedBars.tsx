import { useMemo } from 'react';
import { cn } from '../../lib/cn';
import { Tooltip } from '../ui/Tooltip';
import { formatCompact } from '../../lib/format';

export interface StackedBarsSeries {
  key: string;
  label: string;
  color: string;       // tailwind class for fill (`bg-...`)
}

export interface StackedBarsRow {
  label: string;       // e.g. "2026-05-27"
  values: Record<string, number>;
}

export function StackedBars({
  rows,
  series,
  height = 132,
  className,
  formatTooltip,
}: {
  rows: StackedBarsRow[];
  series: StackedBarsSeries[];
  height?: number;
  className?: string;
  formatTooltip?: (row: StackedBarsRow) => string;
}) {
  const max = useMemo(() => {
    let m = 0;
    rows.forEach((row) => {
      const total = series.reduce((s, k) => s + (row.values[k.key] || 0), 0);
      if (total > m) m = total;
    });
    return m || 1;
  }, [rows, series]);

  if (!rows.length) {
    return (
      <div className={cn('flex items-end gap-1', className)} style={{ height }}>
        <div className="w-full h-full grid place-items-center text-xs text-text-subtle">No data</div>
      </div>
    );
  }
  return (
    <div className={cn('flex items-end gap-1', className)} style={{ height }}>
      {rows.map((row) => {
        const total = series.reduce((s, k) => s + (row.values[k.key] || 0), 0);
        const tooltip = formatTooltip
          ? formatTooltip(row)
          : `${row.label} · ${formatCompact(total)} (${series
              .map((s) => `${s.label}: ${formatCompact(row.values[s.key] || 0)}`).join(', ')})`;
        const heightPct = (total / max) * 100;
        return (
          <Tooltip key={row.label} label={tooltip} className="flex-1">
            <div
              className="w-full bg-surface-2 rounded-sm overflow-hidden hover:opacity-90 cursor-default flex flex-col-reverse"
              style={{ height: `${Math.max(1, heightPct)}%`, minHeight: 2 }}
            >
              {series.map((s) => {
                const v = row.values[s.key] || 0;
                if (!v) return null;
                const pct = (v / Math.max(1, total)) * 100;
                return <div key={s.key} className={cn(s.color)} style={{ height: `${pct}%` }} />;
              })}
            </div>
          </Tooltip>
        );
      })}
    </div>
  );
}

export function Legend({ series, className }: { series: StackedBarsSeries[]; className?: string }) {
  return (
    <div className={cn('flex items-center gap-3 text-[11px] text-text-dim flex-wrap', className)}>
      {series.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-1.5">
          <span className={cn('w-2 h-2 rounded-sm', s.color)} />
          {s.label}
        </span>
      ))}
    </div>
  );
}
