import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { api, type RangeParam } from '../../lib/api';
import { formatNumber } from '../../lib/format';

export function AgentFanoutCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['agent-fanout', range], queryFn: () => api.agentFanout(range) });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Agents</Kicker>
          <CardTitle className="mt-1">Agent fan-out</CardTitle>
          <CardDescription>Sessions that dispatched the `Agent` tool. Proxy for subagent usage.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : !q.data?.items || q.data.items.length === 0 ? (
          <EmptyState title="No Agent tool calls in this window"
                      description="Sessions that spawn subagents via the Agent tool will surface here." />
        ) : (
          <ul className="divide-y divide-border max-h-[320px] overflow-auto">
            {q.data.items.slice(0, 12).map((row) => (
              <li key={row.session_id} className="px-6 py-2.5 flex items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  {row.title ? (
                    <div className="text-sm text-text truncate">{row.title}</div>
                  ) : (
                    <div className="text-sm text-text-dim truncate">
                      <span className="text-text-subtle font-mono">session:</span> {row.session_id.slice(0, 8)}
                    </div>
                  )}
                </div>
                <div className="text-right shrink-0">
                  <div className="text-sm num text-text">{formatNumber(row.agent_calls)}</div>
                  <div className="text-[11px] text-text-dim">Agent calls</div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
