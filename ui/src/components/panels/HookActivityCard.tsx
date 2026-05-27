import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { api, type RangeParam } from '../../lib/api';
import { formatMs, formatNumber } from '../../lib/format';

export function HookActivityCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['hooks', range], queryFn: () => api.hooks(range) });
  const totalFires = useMemo(
    () => (q.data?.daily_fires || []).filter((d) => d.event_name === 'hook_execution_start').reduce((s, d) => s + d.c, 0),
    [q.data],
  );
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Hooks</Kicker>
          <CardTitle className="mt-1">Hook activity</CardTitle>
          <CardDescription>Pairs start ↔ complete per session (60s outlier cap).</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : totalFires === 0 ? (
          <EmptyState
            title="No hook executions recorded"
            description="Hooks must be configured in ~/.claude/settings.json AND OTEL must be on. Run `cc setup otel`."
          />
        ) : (
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Hook fires" value={formatNumber(totalFires)} />
            <Stat label="Paired" value={formatNumber(q.data!.paired_durations_count)} />
            <Stat label="p50" value={formatMs(q.data!.p50_ms)} />
            <Stat label="p95" value={formatMs(q.data!.p95_ms)} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface-2/40 px-3 py-3">
      <div className="kicker">{label}</div>
      <div className="text-2xl font-semibold num text-text mt-1">{value}</div>
    </div>
  );
}
