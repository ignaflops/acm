import { useQuery } from '@tanstack/react-query';
import { Card } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { api } from '../../lib/api';
import { formatCompact, formatNumber } from '../../lib/format';
import { AlertCircle, Activity, Hammer, Layers } from 'lucide-react';

const tiles = [
  { key: 'sessions', label: 'Sessions today', icon: Layers, format: (n: number) => formatNumber(n) },
  { key: 'tokens', label: 'Tokens today', icon: Activity, format: (n: number) => formatCompact(n) },
  { key: 'tools', label: 'Tool calls', icon: Hammer, format: (n: number) => formatNumber(n) },
  { key: 'errors', label: 'Errors today', icon: AlertCircle, format: (n: number) => formatNumber(n) },
] as const;

export function KpiRow() {
  const q = useQuery({ queryKey: ['summary'], queryFn: api.summary, refetchInterval: 15_000 });
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      {tiles.map((t) => {
        const Icon = t.icon;
        const value = q.data?.today[t.key as keyof typeof q.data.today];
        return (
          <Card key={t.key} className="px-5 py-4">
            <div className="flex items-center justify-between">
              <span className="kicker">{t.label}</span>
              <Icon size={14} className="text-text-dim" />
            </div>
            <div className="mt-2 text-3xl font-semibold num tracking-tight text-text">
              {q.isLoading && value === undefined ? <Skeleton className="h-9 w-20" /> : t.format(value ?? 0)}
            </div>
          </Card>
        );
      })}
    </div>
  );
}
