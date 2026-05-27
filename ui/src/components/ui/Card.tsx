import { ReactNode } from 'react';
import { cn } from '../../lib/cn';

export function Card({ className, children, glow = false }: { className?: string; children: ReactNode; glow?: boolean }) {
  return (
    <div
      className={cn(
        'rounded-2xl bg-surface/80 backdrop-blur-sm shadow-card flex flex-col',
        glow && 'shadow-elevated',
        className,
      )}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('px-6 pt-5 pb-3 flex items-start justify-between gap-4', className)}>{children}</div>;
}

export function CardTitle({ children, className }: { children: ReactNode; className?: string }) {
  return <h3 className={cn('font-semibold text-text text-base leading-tight', className)}>{children}</h3>;
}

export function CardDescription({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn('text-sm text-text-dim mt-0.5', className)}>{children}</p>;
}

export function CardContent({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('px-6 pb-6 flex-1', className)}>{children}</div>;
}

export function CardFooter({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('px-6 pb-5 pt-3 border-t border-border flex items-center justify-between gap-3', className)}>{children}</div>;
}

export function Kicker({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('kicker', className)}>{children}</div>;
}
