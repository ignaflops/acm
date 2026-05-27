import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { StackedBars, Legend, type StackedBarsRow } from '../charts/StackedBars';
import { Skeleton } from '../ui/Skeleton';
import { api, type RangeParam } from '../../lib/api';

const SERIES = [
  { key: 'ok', label: 'OK', color: 'bg-status-green/70' },
  { key: 'unfinished', label: 'Unfinished', color: 'bg-text-subtle/60' },
  { key: 'truncated', label: 'Truncated', color: 'bg-status-amber/60' },
  { key: 'rate_limited', label: 'Rate-limited', color: 'bg-status-amber/80' },
  { key: 'errored', label: 'Errored', color: 'bg-status-red/70' },
];

export function SessionOutcomesCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['outcomes', range], queryFn: () => api.outcomes(range) });
  const rows = useMemo<StackedBarsRow[]>(
    () => (q.data?.daily || []).map((d) => ({
      label: d.day,
      values: {
        ok: d.ok || 0,
        unfinished: d.unfinished || 0,
        truncated: d.truncated || 0,
        rate_limited: d.rate_limited || 0,
        errored: d.errored || 0,
      },
    })),
    [q.data],
  );
  const totals = rows.reduce(
    (acc, r) => {
      SERIES.forEach((s) => (acc[s.key] = (acc[s.key] || 0) + (r.values[s.key] || 0)));
      return acc;
    },
    {} as Record<string, number>,
  );
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Outcomes</Kicker>
          <CardTitle className="mt-1">Session outcomes</CardTitle>
          <CardDescription>Each bar sums to the day's session count.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <>
            <StackedBars rows={rows} series={SERIES} height={140} />
            <div className="mt-3 flex items-center justify-between">
              <Legend series={SERIES} />
              <div className="text-xs text-text-dim num">
                ok <span className="text-status-green">{totals.ok || 0}</span> · err <span className="text-status-red">{totals.errored || 0}</span>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
