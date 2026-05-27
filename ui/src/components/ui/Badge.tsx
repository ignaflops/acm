import { ReactNode } from 'react';
import { cn } from '../../lib/cn';

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'accent';

const tones: Record<Tone, string> = {
  neutral: 'bg-surface-2 text-text-dim border border-border',
  success: 'bg-status-green/10 text-status-green border border-status-green/40',
  warning: 'bg-status-amber/10 text-status-amber border border-status-amber/40',
  danger: 'bg-status-red/10 text-status-red border border-status-red/40',
  info: 'bg-status-cyan/10 text-status-cyan border border-status-cyan/40',
  accent: 'bg-accent-blue/10 text-accent-blue border border-accent-blue/40',
};

export function Badge({ tone = 'neutral', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[11px] font-medium num', tones[tone], className)}>
      {children}
    </span>
  );
}

export function StatePill({ tone = 'neutral', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  const dot: Record<Tone, string> = {
    neutral: 'bg-text-dim',
    success: 'bg-status-green',
    warning: 'bg-status-amber',
    danger: 'bg-status-red',
    info: 'bg-status-cyan',
    accent: 'bg-accent-blue',
  };
  return (
    <span className={cn('inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border', tones[tone], className)}>
      <span className={cn('w-1.5 h-1.5 rounded-full', dot[tone])} />
      {children}
    </span>
  );
}
