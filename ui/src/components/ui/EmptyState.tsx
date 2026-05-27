import { ReactNode } from 'react';
import { cn } from '../../lib/cn';

export function EmptyState({
  title,
  description,
  className,
  icon,
}: {
  title: ReactNode;
  description?: ReactNode;
  className?: string;
  icon?: ReactNode;
}) {
  return (
    <div className={cn('flex flex-col items-center justify-center text-center py-10 px-6 gap-2', className)}>
      {icon && <div className="text-text-dim mb-1">{icon}</div>}
      <div className="font-medium text-text text-sm">{title}</div>
      {description && <div className="text-xs text-text-dim max-w-sm leading-relaxed">{description}</div>}
    </div>
  );
}
