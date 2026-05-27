import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { Badge } from '../ui/Badge';
import { api } from '../../lib/api';
import { formatMs } from '../../lib/format';

export function SolverStatusCard() {
  const health = useQuery({ queryKey: ['system.health.solver'], queryFn: api.systemHealth, refetchInterval: 10_000 });
  const state = useQuery({ queryKey: ['system.state.solver'], queryFn: api.systemState, refetchInterval: 10_000 });
  const tasks = useQuery({ queryKey: ['tasks.running'], queryFn: () => api.tasks({ status: 'running' }) });
  const pending = useQuery({ queryKey: ['tasks.pending'], queryFn: () => api.tasks({ status: 'pending' }) });
  const isStopped = state.data?.state.find((s) => s.key === 'emergency_stop')?.value === '1';
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Solver</Kicker>
          <CardTitle className="mt-1">Dispatcher status</CardTitle>
          <CardDescription>Heartbeat health + queue depth.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {health.isLoading ? (
          <Skeleton className="h-24 w-full" />
        ) : (
          <div className="space-y-3">
            <div>
              <div className="kicker">State</div>
              <div className="mt-1">
                {isStopped ? (
                  <Badge tone="danger">emergency stop active</Badge>
                ) : (
                  <Badge tone="success">running</Badge>
                )}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <Tile label="Heartbeat age" value={formatMs((health.data?.dispatcher_daemon_age_seconds ?? health.data?.last_heartbeat_tick_age_seconds ?? 0) * 1000)} />
              <Tile label="In-flight" value={String(tasks.data?.items.length ?? 0)} />
              <Tile label="Pending" value={String(pending.data?.items.length ?? 0)} />
              <Tile label="Notifier age" value={formatMs((health.data?.last_notifier_tick_age_seconds ?? 0) * 1000)} />
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-surface-2/40 border border-border px-3 py-2">
      <div className="kicker mb-1">{label}</div>
      <div className="text-sm font-semibold num text-text">{value}</div>
    </div>
  );
}
