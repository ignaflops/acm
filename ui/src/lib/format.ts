/** Display helpers used across panels. */

export function formatNumber(n: number | null | undefined, opts?: Intl.NumberFormatOptions): string {
  if (n === null || n === undefined) return '—';
  return new Intl.NumberFormat('en-US', opts).format(n);
}

export function formatCompact(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—';
  if (n === 0) return '0';
  return new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(n);
}

export function formatCurrency(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(n);
}

export function formatPercent(p: number | null | undefined, fractionDigits = 0): string {
  if (p === null || p === undefined) return '—';
  return new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: fractionDigits }).format(p);
}

export function formatMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—';
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)}s`;
  const minutes = Math.floor(ms / 60_000);
  const seconds = Math.floor((ms % 60_000) / 1000);
  return `${minutes}m${seconds.toString().padStart(2, '0')}s`;
}

export function formatRelative(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return '—';
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return '—';
  const delta = (t - now.getTime()) / 1000;
  const abs = Math.abs(delta);
  const sign = delta > 0 ? 'in ' : '';
  const suffix = delta > 0 ? '' : ' ago';
  if (abs < 5) return 'just now';
  if (abs < 60) return `${sign}${Math.round(abs)}s${suffix}`;
  if (abs < 3600) return `${sign}${Math.round(abs / 60)}m${suffix}`;
  if (abs < 86_400) return `${sign}${Math.round(abs / 3600)}h${suffix}`;
  return `${sign}${Math.round(abs / 86_400)}d${suffix}`;
}

export function formatAbsolute(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString();
}

export function tildeHome(cwd: string | null | undefined): string {
  if (!cwd) return '—';
  return cwd.replace(/^\/Users\/[^/]+/, '~');
}

export function projectBasename(cwd: string | null | undefined): string {
  if (!cwd) return 'unknown';
  const parts = cwd.replace(/\/$/, '').split('/');
  return parts[parts.length - 1] || cwd;
}
