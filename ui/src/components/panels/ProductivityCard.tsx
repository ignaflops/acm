import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Sparkline } from '../charts/Sparkline';
import { api, type RangeParam } from '../../lib/api';
import { formatNumber } from '../../lib/format';

export function ProductivityCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['productivity', range], queryFn: () => api.productivity(range) });
  const totals = q.data?.totals;
  const empty = q.data && totals
    && (totals.commits === 0 && totals.pull_requests === 0 && totals.lines_of_code === 0)
    && (q.data.daily.length === 0);
  const series = useMemo(() => {
    if (!q.data) return { commits: [] as number[], lines: [] as number[] };
    const byDay: Record<string, { commits: number; lines: number }> = {};
    q.data.daily.forEach((d) => {
      const k = d.day;
      byDay[k] = byDay[k] || { commits: 0, lines: 0 };
      if (d.metric_name.endsWith('commit.count')) byDay[k].commits += d.v;
      if (d.metric_name.endsWith('lines_of_code.count')) byDay[k].lines += d.v;
    });
    const days = Object.keys(byDay).sort();
    return {
      commits: days.map((d) => byDay[d].commits),
      lines: days.map((d) => byDay[d].lines),
    };
  }, [q.data]);

  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Productivity</Kicker>
          <CardTitle className="mt-1">Commits · PRs · lines</CardTitle>
          <CardDescription>OTEL counters from Claude Code itself.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : empty ? (
          <EmptyState
            title="No git-touching events recorded"
            description="Claude Code emits these counters when it stages a commit, opens a PR, or edits lines. Enable OTEL via `cc setup otel`."
          />
        ) : (
          <div className="grid grid-cols-3 gap-3">
            <Tile label="Commits" value={totals!.commits} series={series.commits} />
            <Tile label="PRs" value={totals!.pull_requests} series={[]} />
            <Tile label="Lines" value={totals!.lines_of_code} series={series.lines} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Tile({ label, value, series }: { label: string; value: number; series: number[] }) {
  return (
    <div className="rounded-lg border border-border bg-surface-2/40 px-3 py-3 flex flex-col justify-between min-h-[100px]">
      <div className="kicker">{label}</div>
      <div className="text-2xl font-semibold num text-text">{formatNumber(value)}</div>
      <div className="text-accent-blue">
        <Sparkline values={series.length ? series : [0]} width={120} height={24} />
      </div>
    </div>
  );
}
