import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { api, type RangeParam } from '../../lib/api';
import { formatNumber, formatPercent } from '../../lib/format';

export function EditAcceptanceCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['edit-decisions', range], queryFn: () => api.editDecisions(range) });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Edits</Kicker>
          <CardTitle className="mt-1">Edit acceptance</CardTitle>
          <CardDescription>From tool_decision events — Edit / MultiEdit / Write / NotebookEdit.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : !q.data?.items || q.data.items.length === 0 ? (
          <EmptyState
            title="No tool_decision events yet"
            description="Enable OTEL with `cc setup otel` and restart Claude Code to capture edit accept/reject signal."
          />
        ) : (
          <ul className="divide-y divide-border">
            {q.data.items.map((row) => (
              <li key={row.tool_name} className="px-6 py-3 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-sm font-medium text-text">{row.tool_name}</span>
                  {row.low_sample && <Badge tone="warning">low sample · {row.total}</Badge>}
                </div>
                <div className="flex items-center gap-4 text-xs num">
                  <span className="text-status-green">{row.accept} ✓</span>
                  <span className="text-status-red">{row.reject} ✕</span>
                  <span className="text-text-dim w-12 text-right">{formatPercent(row.accept_rate)}</span>
                  <span className="text-text-subtle">N {formatNumber(row.total)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
