import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { api, type RangeParam } from '../../lib/api';
import { formatRelative } from '../../lib/format';

export function PressurePanel() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['pressure', range], queryFn: () => api.pressure(range) });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Pressure</Kicker>
          <CardTitle className="mt-1">System pressure</CardTitle>
          <CardDescription>
            Retry exhaustion (threshold {q.data?.retry_threshold ?? 10}) · compactions · recent api_errors.
          </CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Counter label="Retry exhaustions" value={q.data?.retry_exhaustion_count ?? 0} alarmIf={(n) => n > 0} />
            <Counter label="Compactions" value={q.data?.compaction_count ?? 0} alarmIf={(n) => n > 5} />
            <div className="rounded-lg border border-border bg-surface-2/40 px-3 py-3 md:col-span-1">
              <div className="kicker">Last api_errors</div>
              {!q.data?.recent_api_errors.length ? (
                <EmptyState title="No recent api_errors" className="py-3" />
              ) : (
                <ul className="mt-2 space-y-1 max-h-32 overflow-auto pr-1">
                  {q.data.recent_api_errors.slice(0, 6).map((e, i) => (
                    <li key={i} className="text-[11px] text-text-dim font-mono flex items-center gap-2">
                      <Badge tone={(e.attempt_count || 0) >= (q.data?.retry_threshold || 10) ? 'danger' : 'warning'}>
                        {e.status_code || '—'}
                      </Badge>
                      <span className="truncate flex-1">{(e.error_message || '').slice(0, 80)}</span>
                      <span className="text-text-subtle shrink-0">{formatRelative(e.received_at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Counter({ label, value, alarmIf }: { label: string; value: number; alarmIf: (n: number) => boolean }) {
  const alarm = alarmIf(value);
  return (
    <div className="rounded-lg border border-border bg-surface-2/40 px-3 py-3">
      <div className="kicker">{label}</div>
      <div className={`text-3xl font-semibold num mt-1 ${alarm ? 'text-status-amber' : 'text-text'}`}>
        {value}
      </div>
    </div>
  );
}
