import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { Badge } from '../ui/Badge';
import { api } from '../../lib/api';
import { formatNumber } from '../../lib/format';

// Static-ish snapshot. Pulled from /api/system/health + a future settings endpoint.
export function ContextHealthCard() {
  const health = useQuery({ queryKey: ['system.health.context'], queryFn: api.systemHealth });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Context</Kicker>
          <CardTitle className="mt-1">Context health</CardTitle>
          <CardDescription>Read-only scan of your runtime context budget.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {health.isLoading ? (
          <Skeleton className="h-24 w-full" />
        ) : (
          <dl className="grid grid-cols-2 gap-3 text-xs">
            <Stat label="Server RSS" value={`${health.data?.memory_mb.toFixed(1) || 0} MB`} />
            <Stat label="OTEL events" value={formatNumber(health.data?.otel.accepted_logs || 0)} />
            <Stat label="OTEL dropped" value={formatNumber(health.data?.otel.dropped_logs || 0)}
              tone={(health.data?.otel.dropped_logs || 0) > 0 ? 'warning' : 'neutral'} />
            <Stat label="Timezone" value={health.data?.tz || '—'} mono />
          </dl>
        )}
      </CardContent>
    </Card>
  );
}

function Stat({ label, value, tone = 'neutral', mono = false }: { label: string; value: string; tone?: 'neutral' | 'warning'; mono?: boolean }) {
  return (
    <div className="rounded-md bg-surface-2/40 border border-border px-3 py-2">
      <div className="kicker mb-1">{label}</div>
      <div className={`text-sm font-semibold ${mono ? 'font-mono' : 'num'} ${tone === 'warning' ? 'text-status-amber' : 'text-text'}`}>
        {value}
      </div>
      {tone === 'warning' && <Badge tone="warning" className="mt-1">attention</Badge>}
    </div>
  );
}
