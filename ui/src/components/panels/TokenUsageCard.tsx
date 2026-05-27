import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { StackedBars, Legend, type StackedBarsRow } from '../charts/StackedBars';
import { Skeleton } from '../ui/Skeleton';
import { api, type RangeParam } from '../../lib/api';
import { formatCompact } from '../../lib/format';

const SERIES = [
  { key: 'input', label: 'Input', color: 'bg-accent-blue/70' },
  { key: 'output', label: 'Output', color: 'bg-accent-purple/70' },
  { key: 'cache_read', label: 'Cache read', color: 'bg-status-cyan/70' },
  { key: 'cache_create', label: 'Cache create', color: 'bg-status-amber/70' },
];

export function TokenUsageCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['usage', range], queryFn: () => api.usage(range) });

  const rows = useMemo<StackedBarsRow[]>(() => {
    if (!q.data) return [];
    const byDate: Record<string, StackedBarsRow> = {};
    q.data.daily.forEach((r) => {
      const row = byDate[r.date] || { label: r.date, values: { input: 0, output: 0, cache_read: 0, cache_create: 0 } };
      row.values.input += r.input_tokens;
      row.values.output += r.output_tokens;
      row.values.cache_read += r.cache_read_tokens;
      row.values.cache_create += r.cache_create_tokens;
      byDate[r.date] = row;
    });
    return Object.values(byDate).sort((a, b) => a.label.localeCompare(b.label));
  }, [q.data]);

  const totals = q.data?.totals;
  const total = totals
    ? (totals.input_tokens || 0) + (totals.output_tokens || 0) + (totals.cache_read_tokens || 0) + (totals.cache_create_tokens || 0)
    : 0;

  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Tokens</Kicker>
          <CardTitle className="mt-1">Token usage</CardTitle>
          <CardDescription>Input · output · cache-read · cache-create, by day.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <>
            <div className="flex items-end justify-between mb-3">
              <div>
                <div className="text-3xl font-semibold num text-text">{formatCompact(total)}</div>
                <div className="text-xs text-text-dim mt-0.5">total tokens · {range}</div>
              </div>
              <div className="text-xs text-text-dim grid grid-cols-2 gap-x-3 gap-y-1 text-right num">
                <div>Input</div><div>{formatCompact(totals?.input_tokens || 0)}</div>
                <div>Output</div><div>{formatCompact(totals?.output_tokens || 0)}</div>
                <div>Cache read</div><div>{formatCompact(totals?.cache_read_tokens || 0)}</div>
                <div>Cache create</div><div>{formatCompact(totals?.cache_create_tokens || 0)}</div>
              </div>
            </div>
            <StackedBars rows={rows} series={SERIES} height={140} />
            <div className="mt-3 flex items-center justify-between">
              <Legend series={SERIES} />
              {q.data?.by_model && q.data.by_model.length > 0 && (
                <div className="text-xs text-text-dim">
                  Top model: <span className="text-text num">{q.data.by_model[0].model}</span>
                </div>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
