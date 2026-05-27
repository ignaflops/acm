import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Sparkline } from '../charts/Sparkline';
import { Skeleton } from '../ui/Skeleton';
import { Badge } from '../ui/Badge';
import { api, type RangeParam } from '../../lib/api';
import { formatCompact, formatPercent } from '../../lib/format';

export function CacheEfficiencyCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['usage.cache', range], queryFn: () => api.usageCache(range) });
  const series = q.data?.daily.map((d) => d.hit_rate) || [];
  const target = q.data?.target ?? 0.7;
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Cache</Kicker>
          <CardTitle className="mt-1">Cache efficiency</CardTitle>
          <CardDescription>cache_read / (input + cache_read + cache_create).</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-24 w-full" />
        ) : (
          <>
            <div className="flex items-end justify-between gap-4">
              <div>
                <div className="text-4xl font-semibold num text-text leading-none">
                  {q.data?.hit_rate !== null && q.data?.hit_rate !== undefined ? formatPercent(q.data.hit_rate, 0) : '—'}
                </div>
                <div className="text-xs text-text-dim mt-2 flex items-center gap-2">
                  Target {formatPercent(target)}
                  {q.data?.low_sample && (
                    <Badge tone="warning">low sample · {formatCompact(q.data.total_billable_tokens)} tokens</Badge>
                  )}
                </div>
              </div>
              <div className="text-status-cyan">
                <Sparkline values={series} width={160} height={48} target={target} />
              </div>
            </div>
            <div className="text-[11px] text-text-subtle mt-3 num">
              billable tokens: {formatCompact(q.data?.total_billable_tokens || 0)}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
