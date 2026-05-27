import { ReactNode, useEffect, useId, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronRight } from 'lucide-react';
import { cn } from '../../lib/cn';

const STORAGE_PREFIX = 'cc:section:';

function readPref(id: string, defaultOpen: boolean): boolean {
  if (typeof window === 'undefined') return defaultOpen;
  const v = window.localStorage.getItem(STORAGE_PREFIX + id);
  if (v === null) return defaultOpen;
  return v === '1';
}

function writePref(id: string, open: boolean): void {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(STORAGE_PREFIX + id, open ? '1' : '0');
}

export function CollapsibleSection({
  id,
  title,
  subtitle,
  summary,
  defaultOpen = true,
  children,
  className,
  rightSlot,
}: {
  id: string;
  title: ReactNode;
  subtitle?: ReactNode;
  summary?: ReactNode;
  defaultOpen?: boolean;
  children: ReactNode;
  className?: string;
  rightSlot?: ReactNode;
}) {
  const [open, setOpen] = useState<boolean>(() => readPref(id, defaultOpen));
  const contentId = useId();
  useEffect(() => {
    writePref(id, open);
  }, [id, open]);

  return (
    <section className={cn('mb-6', className)}>
      <header className="flex items-center justify-between gap-3 mb-3">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-controls={contentId}
          className="group flex items-center gap-2.5 text-left flex-1 -ml-1 px-1 py-1 rounded-md hover:bg-surface-2/50 transition-colors"
        >
          <motion.span
            animate={{ rotate: open ? 90 : 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="text-text-dim group-hover:text-text"
            aria-hidden
          >
            <ChevronRight size={16} />
          </motion.span>
          <div className="flex items-baseline gap-3 flex-1 min-w-0">
            <h2 className="font-semibold text-text text-[13px] uppercase tracking-kicker font-mono">{title}</h2>
            {subtitle && <span className="text-xs text-text-dim truncate">{subtitle}</span>}
            {!open && summary && <span className="text-xs text-text-subtle truncate ml-auto">{summary}</span>}
          </div>
        </button>
        {rightSlot && <div className="shrink-0">{rightSlot}</div>}
      </header>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={contentId}
            key="content"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="overflow-hidden"
          >
            <div className="pt-1">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
