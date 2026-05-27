import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { RangeToggle } from '../ui/RangeToggle';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { api, type RangeParam } from '../../lib/api';
import { formatMs, formatPercent } from '../../lib/format';

export function ToolLatencyCard() {
  const [range, setRange] = useState<RangeParam>('7d');
  const q = useQuery({ queryKey: ['tools.latency', range], queryFn: () => api.toolsLatency(range) });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Latency</Kicker>
          <CardTitle className="mt-1">Tool latency</CardTitle>
          <CardDescription>Slow ones float to the top. Sort = p95.</CardDescription>
        </div>
        <RangeToggle value={range} onChange={setRange} />
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-40 w-full" /></div>
        ) : !q.data || q.data.items.length === 0 ? (
          <EmptyState title="No tool calls in this window" />
        ) : (
          <div className="overflow-auto max-h-[320px]">
            <table className="w-full text-xs">
              <thead className="text-text-dim sticky top-0 bg-surface">
                <tr className="border-b border-border">
                  <th className="text-left font-medium py-2 pl-6">Tool</th>
                  <th className="text-right font-medium py-2">N</th>
                  <th className="text-right font-medium py-2">p50</th>
                  <th className="text-right font-medium py-2">p95</th>
                  <th className="text-right font-medium py-2">max</th>
                  <th className="text-right font-medium py-2 pr-6">err</th>
                </tr>
              </thead>
              <tbody>
                {q.data.items.map((row) => {
                  const slow = (row.p95_ms || 0) >= 10_000;
                  const fast = (row.p95_ms || 0) < 500 && row.p95_ms !== null;
                  return (
                    <tr key={row.tool_name} className="border-b border-border last:border-0 hover:bg-surface-2/40">
                      <td className="py-1.5 pl-6 text-text font-medium">
                        <div className="flex items-center gap-2">
                          <span>{row.tool_name}</span>
                          {slow && <Badge tone="danger">slow</Badge>}
                          {fast && <Badge tone="success">fast</Badge>}
                        </div>
                      </td>
                      <td className="text-right num text-text-dim">{row.calls}</td>
                      <td className="text-right num">{formatMs(row.p50_ms)}</td>
                      <td className="text-right num">{formatMs(row.p95_ms)}</td>
                      <td className="text-right num text-text-dim">{formatMs(row.max_ms)}</td>
                      <td className={`text-right num pr-6 ${(row.error_rate || 0) > 0.05 ? 'text-status-red' : 'text-text-dim'}`}>
                        {formatPercent(row.error_rate)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
