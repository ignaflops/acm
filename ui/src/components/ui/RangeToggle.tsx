import { cn } from '../../lib/cn';
import type { RangeParam } from '../../lib/api';

const OPTIONS: { value: RangeParam; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: '7d', label: '7d' },
  { value: '30d', label: '30d' },
];

export function RangeToggle({
  value,
  onChange,
  className,
}: {
  value: RangeParam;
  onChange: (v: RangeParam) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={cn(
        'inline-flex items-center gap-0.5 rounded-md border border-border bg-surface-2/50 p-0.5',
        className,
      )}
    >
      {OPTIONS.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              'px-2 h-6 rounded text-[11px] font-medium transition-colors num',
              active ? 'bg-surface text-text shadow-sm' : 'text-text-dim hover:text-text',
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
