import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Tooltip } from '../ui/Tooltip';
import { api, type RangeParam } from '../../lib/api';
import { formatCompact, formatNumber, formatPercent, projectBasename, tildeHome } from '../../lib/format';

export function ProjectBreakdownCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['by-project', range], queryFn: () => api.byProject(range) });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Projects</Kicker>
          <CardTitle className="mt-1">By project</CardTitle>
          <CardDescription>Where the tokens went, grouped by working directory.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : !q.data?.items || q.data.items.length === 0 ? (
          <EmptyState title="No sessions in this window" />
        ) : (
          <ul className="divide-y divide-border max-h-[320px] overflow-auto">
            {q.data.items.slice(0, 12).map((p) => (
              <li key={p.cwd} className="px-6 py-2.5 flex items-center justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <Tooltip label={p.cwd}>
                    <div className="text-sm font-medium text-text truncate">{projectBasename(p.cwd)}</div>
                  </Tooltip>
                  <div className="text-[11px] text-text-subtle font-mono truncate">{tildeHome(p.cwd)}</div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-sm num text-text">{formatCompact(p.total_tokens)}</div>
                  <div className="text-[11px] text-text-dim num">
                    {formatNumber(p.sessions)} sess · {formatNumber(p.tools)} tools · {formatPercent(p.share, 0)}
                  </div>
                </div>
                <div className="w-16 h-1.5 rounded-full bg-surface-2 overflow-hidden">
                  <div className="h-full bg-accent-gradient" style={{ width: `${Math.min(100, p.share * 100)}%` }} />
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
