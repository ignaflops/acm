import { ReactNode, useEffect, useState } from 'react';
import { Link, useLocation } from '@tanstack/react-router';
import { Activity, Boxes, Command, Search, Terminal } from 'lucide-react';
import { cn } from '../lib/cn';
import { CommandPalette } from './CommandPalette';

const navItems = [
  { to: '/', label: 'Command', icon: Terminal, end: true },
  { to: '/activity', label: 'Activity', icon: Activity, end: false },
  { to: '/skills', label: 'Skills & MCP', icon: Boxes, end: false },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-30 backdrop-blur-xl bg-bg/70 border-b border-border">
        <div className="max-w-[1480px] mx-auto px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2 group">
              <span className="w-7 h-7 rounded-lg bg-accent-gradient grid place-items-center text-white shadow-glow">
                <Command size={16} />
              </span>
              <span className="font-semibold text-text tracking-tight">Command Center</span>
            </Link>
            <nav className="flex items-center gap-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                const isActive = item.end ? location.pathname === item.to : location.pathname.startsWith(item.to);
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    className={cn(
                      'px-3 h-9 rounded-md inline-flex items-center gap-2 text-sm transition-colors',
                      isActive
                        ? 'text-text bg-surface-2 border border-border'
                        : 'text-text-dim hover:text-text hover:bg-surface-2/70',
                    )}
                  >
                    <Icon size={14} />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>
          <button
            onClick={() => setPaletteOpen(true)}
            className="inline-flex items-center gap-2 px-3 h-9 rounded-md text-sm text-text-dim border border-border bg-surface-2/60 hover:text-text hover:border-border-glow transition-colors"
            aria-label="Open command palette"
          >
            <Search size={14} />
            <span>Quick action</span>
            <kbd className="ml-3 hidden sm:inline font-mono text-[10px] text-text-subtle border border-border rounded px-1.5 py-0.5">⌘K</kbd>
          </button>
        </div>
      </header>
      <main className="max-w-[1480px] mx-auto w-full px-6 py-8 flex-1">
        {children}
      </main>
      <footer className="max-w-[1480px] mx-auto w-full px-6 py-6 text-xs text-text-subtle border-t border-border mt-12">
        <div className="flex items-center justify-between">
          <span>Command Center · local-first · no telemetry egress</span>
          <span className="font-mono">{window.location.host}</span>
        </div>
      </footer>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
