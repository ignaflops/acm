import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Tooltip } from '../ui/Tooltip';
import { Skeleton } from '../ui/Skeleton';
import { api } from '../../lib/api';
import { formatCompact } from '../../lib/format';

const DAYS_BACK = 30;

export function HeatmapGrid() {
  const q = useQuery({ queryKey: ['usage', '30d'], queryFn: () => api.usage('30d') });
  const cells = useMemo(() => {
    const byDate: Record<string, number> = {};
    (q.data?.daily || []).forEach((d) => {
      const total = (d.input_tokens || 0) + (d.output_tokens || 0) + (d.cache_read_tokens || 0) + (d.cache_create_tokens || 0);
      byDate[d.date] = (byDate[d.date] || 0) + total;
    });
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const arr: { date: string; v: number }[] = [];
    for (let i = DAYS_BACK - 1; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(today.getDate() - i);
      const key = d.toISOString().slice(0, 10);
      arr.push({ date: key, v: byDate[key] || 0 });
    }
    return arr;
  }, [q.data]);
  const max = Math.max(1, ...cells.map((c) => c.v));
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Patterns</Kicker>
          <CardTitle className="mt-1">30-day heatmap</CardTitle>
          <CardDescription>Tokens per day. Darker = more tokens.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-20 w-full" />
        ) : (
          <div className="grid grid-cols-15 gap-1.5" style={{ gridTemplateColumns: `repeat(${DAYS_BACK / 2}, minmax(0,1fr))` }}>
            {cells.map((c) => {
              const ratio = max > 0 ? c.v / max : 0;
              const opacity = c.v === 0 ? 0.08 : 0.20 + ratio * 0.80;
              return (
                <Tooltip key={c.date} label={`${c.date} · ${formatCompact(c.v)}`}>
                  <div
                    className="w-full aspect-square rounded-sm border border-border"
                    style={{ background: `rgba(77, 124, 255, ${opacity.toFixed(2)})` }}
                  />
                </Tooltip>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
