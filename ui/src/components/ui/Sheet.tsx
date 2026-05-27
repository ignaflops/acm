import { ReactNode, useEffect, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X } from 'lucide-react';
import { cn } from '../../lib/cn';

export function Sheet({
  open,
  onClose,
  title,
  subtitle,
  width = 'md',
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title?: ReactNode;
  subtitle?: ReactNode;
  width?: 'sm' | 'md' | 'lg';
  children: ReactNode;
  footer?: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    const prev = document.activeElement as HTMLElement | null;
    setTimeout(() => panelRef.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus(), 50);
    return () => {
      document.removeEventListener('keydown', onKey);
      prev?.focus?.();
    };
  }, [open, onClose]);

  const widths: Record<NonNullable<Parameters<typeof Sheet>[0]['width']>, string> = {
    sm: 'w-[380px]',
    md: 'w-[460px]',
    lg: 'w-[620px]',
  };

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="fixed inset-0 z-40 bg-bg/60 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={onClose}
            aria-hidden
          />
          <motion.aside
            ref={panelRef}
            role="dialog"
            aria-modal="true"
            aria-label={typeof title === 'string' ? title : undefined}
            className={cn(
              'fixed top-0 right-0 z-50 h-screen bg-surface border-l border-border-glow shadow-elevated flex flex-col',
              widths[width],
            )}
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', stiffness: 380, damping: 36 }}
          >
            <header className="px-6 py-5 flex items-start justify-between gap-4 border-b border-border">
              <div>
                {title && <h2 className="font-semibold text-text text-lg leading-tight">{title}</h2>}
                {subtitle && <div className="text-sm text-text-dim mt-1">{subtitle}</div>}
              </div>
              <button
                onClick={onClose}
                aria-label="Close"
                className="text-text-dim hover:text-text transition-colors p-1 rounded-md hover:bg-surface-2"
              >
                <X size={18} />
              </button>
            </header>
            <div className="flex-1 overflow-auto px-6 py-4">{children}</div>
            {footer && <footer className="px-6 py-4 border-t border-border bg-surface-2/50">{footer}</footer>}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
