import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { StackedBars, Legend, type StackedBarsRow, type StackedBarsSeries } from '../charts/StackedBars';
import { api } from '../../lib/api';

const PALETTE = ['bg-accent-blue/70', 'bg-accent-purple/70', 'bg-status-cyan/70', 'bg-status-amber/70', 'bg-status-green/70', 'bg-status-red/60'];

export function ChartsStrip() {
  const q = useQuery({ queryKey: ['usage', '14d'], queryFn: () => api.usage('30d') });
  const { rows, series } = useMemo(() => {
    if (!q.data) return { rows: [] as StackedBarsRow[], series: [] as StackedBarsSeries[] };
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const dates: string[] = [];
    for (let i = 13; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(today.getDate() - i);
      dates.push(d.toISOString().slice(0, 10));
    }
    const models = Array.from(new Set(q.data.daily.map((d) => d.model)))
      .sort();
    const series: StackedBarsSeries[] = models.map((m, i) => ({
      key: m, label: m.replace('claude-', ''), color: PALETTE[i % PALETTE.length],
    }));
    const byDay: Record<string, Record<string, number>> = {};
    q.data.daily.forEach((d) => {
      const total = (d.input_tokens || 0) + (d.output_tokens || 0) + (d.cache_read_tokens || 0) + (d.cache_create_tokens || 0);
      byDay[d.date] = byDay[d.date] || {};
      byDay[d.date][d.model] = (byDay[d.date][d.model] || 0) + total;
    });
    const rows: StackedBarsRow[] = dates.map((day) => ({
      label: day,
      values: byDay[day] || {},
    }));
    return { rows, series };
  }, [q.data]);

  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Patterns</Kicker>
          <CardTitle className="mt-1">Tokens by model · last 14 days</CardTitle>
          <CardDescription>Stacked by model so you can spot opus vs sonnet days.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {q.isLoading ? <Skeleton className="h-40 w-full" /> : <StackedBars rows={rows} series={series} height={160} />}
        <Legend series={series} className="mt-3" />
      </CardContent>
    </Card>
  );
}
