import { ReactNode, useEffect, useId, useState } from 'react';
import { cn } from '../../lib/cn';

export function Tooltip({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  const [show, setShow] = useState(false);
  const id = useId();
  useEffect(() => {
    if (!show) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setShow(false); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [show]);
  return (
    <span className={cn('relative inline-flex', className)}
      onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)}
      onFocus={() => setShow(true)} onBlur={() => setShow(false)}>
      <span aria-describedby={show ? id : undefined}>{children}</span>
      {show && (
        <span
          id={id}
          role="tooltip"
          className="absolute z-50 left-1/2 -translate-x-1/2 -top-2 -translate-y-full whitespace-nowrap rounded-md bg-surface-2 border border-border-glow shadow-elevated px-2 py-1 text-[11px] text-text"
        >
          {label}
        </span>
      )}
    </span>
  );
}
