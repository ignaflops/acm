import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useNavigate } from '@tanstack/react-router';
import { Activity, Boxes, ListChecks, Plus, Search, Terminal } from 'lucide-react';
import { cn } from '../lib/cn';

interface Action {
  id: string;
  label: string;
  hint?: string;
  icon: React.ComponentType<{ size?: number | string }>;
  run: () => void;
}

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const actions: Action[] = useMemo(
    () => [
      { id: 'goto:command', label: 'Go to Command', hint: 'main dashboard', icon: Terminal, run: () => navigate({ to: '/' }) },
      { id: 'goto:activity', label: 'Go to Activity', hint: 'firehose, heatmap, sessions', icon: Activity, run: () => navigate({ to: '/activity' }) },
      { id: 'goto:skills', label: 'Go to Skills & MCP', hint: 'mcp servers, skills registry', icon: Boxes, run: () => navigate({ to: '/skills' }) },
      { id: 'task:new', label: 'Queue a new task', hint: 'opens Task composer', icon: Plus, run: () => {
        navigate({ to: '/' }).then(() => { window.dispatchEvent(new CustomEvent('cc:open-task-composer')); });
      }},
      { id: 'schedule:new', label: 'New schedule', hint: 'opens Schedule composer', icon: ListChecks, run: () => {
        navigate({ to: '/' }).then(() => { window.dispatchEvent(new CustomEvent('cc:open-schedule-composer')); });
      }},
    ],
    [navigate],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return actions;
    return actions.filter((a) => {
      const hay = (a.label + ' ' + (a.hint || '')).toLowerCase();
      return q.split(/\s+/).every((tok) => hay.includes(tok));
    });
  }, [query, actions]);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setSelected(0);
    setTimeout(() => inputRef.current?.focus(), 30);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelected((s) => Math.min(s + 1, filtered.length - 1));
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelected((s) => Math.max(s - 1, 0));
      } else if (e.key === 'Enter') {
        e.preventDefault();
        const action = filtered[selected];
        if (action) {
          action.run();
          onClose();
        }
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, filtered, selected, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-[60] bg-bg/70 backdrop-blur-sm flex items-start justify-center pt-[18vh]"
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
        >
          <motion.div
            initial={{ y: -10, scale: 0.98, opacity: 0 }}
            animate={{ y: 0, scale: 1, opacity: 1 }}
            exit={{ y: -10, scale: 0.98, opacity: 0 }}
            transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
            className="w-full max-w-xl bg-surface border border-border-glow rounded-2xl shadow-elevated overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3 px-4 h-12 border-b border-border">
              <Search size={16} className="text-text-dim" />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSelected(0);
                }}
                placeholder="Search pages, queue a task…"
                className="flex-1 bg-transparent text-text placeholder:text-text-subtle outline-none text-sm"
                data-testid="palette-input"
              />
              <kbd className="text-[10px] text-text-subtle font-mono">ESC</kbd>
            </div>
            <ul role="listbox" className="max-h-[320px] overflow-auto py-1">
              {filtered.length === 0 && (
                <li className="px-4 py-6 text-center text-text-dim text-sm">No matches.</li>
              )}
              {filtered.map((a, i) => {
                const Icon = a.icon;
                return (
                  <li
                    key={a.id}
                    role="option"
                    aria-selected={i === selected}
                    onMouseEnter={() => setSelected(i)}
                    onClick={() => { a.run(); onClose(); }}
                    className={cn(
                      'mx-1 px-3 py-2 rounded-md flex items-center gap-3 cursor-pointer',
                      i === selected ? 'bg-surface-2 text-text' : 'text-text-dim hover:text-text hover:bg-surface-2/70',
                    )}
                  >
                    <Icon size={14} />
                    <div className="flex-1">
                      <div className="text-sm font-medium leading-tight">{a.label}</div>
                      {a.hint && <div className="text-xs text-text-subtle">{a.hint}</div>}
                    </div>
                  </li>
                );
              })}
            </ul>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
