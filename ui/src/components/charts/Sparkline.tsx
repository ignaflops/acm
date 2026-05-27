import { useMemo } from 'react';
import { cn } from '../../lib/cn';

export function Sparkline({
  values,
  width = 120,
  height = 32,
  className,
  stroke = 'currentColor',
  fill = 'currentColor',
  fillOpacity = 0.12,
  target,
}: {
  values: Array<number | null>;
  width?: number;
  height?: number;
  className?: string;
  stroke?: string;
  fill?: string;
  fillOpacity?: number;
  target?: number; // 0-1 if proportion, otherwise absolute
}) {
  const { path, area, targetY } = useMemo(() => {
    const nums = values.filter((v): v is number => typeof v === 'number');
    if (nums.length === 0) return { path: '', area: '', targetY: null as number | null };
    const min = Math.min(...nums, target ?? Infinity);
    const max = Math.max(...nums, target ?? -Infinity);
    const range = Math.max(1e-9, max - min);
    const w = width;
    const h = height;
    const step = values.length > 1 ? w / (values.length - 1) : w;
    const pts: string[] = [];
    values.forEach((v, i) => {
      if (typeof v !== 'number') return;
      const x = i * step;
      const y = h - ((v - min) / range) * (h - 4) - 2;
      pts.push(`${x.toFixed(2)},${y.toFixed(2)}`);
    });
    const p = pts.length ? `M ${pts.join(' L ')}` : '';
    const a = pts.length ? `${p} L ${w},${h} L 0,${h} Z` : '';
    const ty = target !== undefined ? h - ((target - min) / range) * (h - 4) - 2 : null;
    return { path: p, area: a, targetY: ty };
  }, [values, width, height, target]);
  if (!path) {
    return (
      <svg width={width} height={height} className={cn('text-text-subtle', className)} aria-hidden>
        <line x1={0} y1={height - 1} x2={width} y2={height - 1} stroke="currentColor" strokeOpacity={0.3} />
      </svg>
    );
  }
  return (
    <svg width={width} height={height} className={cn('overflow-visible', className)} aria-hidden>
      <path d={area} fill={fill} fillOpacity={fillOpacity} stroke="none" />
      <path d={path} fill="none" stroke={stroke} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
      {targetY !== null && (
        <line x1={0} y1={targetY} x2={width} y2={targetY} stroke={stroke} strokeDasharray="2 3" strokeOpacity={0.4} />
      )}
    </svg>
  );
}
