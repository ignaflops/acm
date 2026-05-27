import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { RangeToggle } from '../ui/RangeToggle';
import { LiveSessionDetail } from './LiveSessionDetail';
import { api, type RangeParam, type LiveSession } from '../../lib/api';
import { formatCompact, formatRelative, projectBasename, tildeHome } from '../../lib/format';

export function SessionsTable() {
  const [range, setRange] = useState<RangeParam>('30d');
  const [search, setSearch] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 25;
  const q = useQuery({
    queryKey: ['sessions', range, search, offset],
    queryFn: () => api.sessions({ range, search, limit, offset }),
  });
  const [active, setActive] = useState<LiveSession | null>(null);
  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>Sessions</Kicker>
            <CardTitle className="mt-1">All sessions</CardTitle>
            <CardDescription>Pulled from ~/.claude/projects/*.jsonl.</CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <input
              placeholder="search title or cwd"
              value={search}
              onChange={(e) => { setOffset(0); setSearch(e.target.value); }}
              className="bg-surface-2 border border-border rounded-md text-xs px-2 h-7 outline-none w-44"
            />
            <RangeToggle value={range} onChange={(r) => { setOffset(0); setRange(r); }} />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {q.isLoading ? (
            <div className="px-6 pb-6"><Skeleton className="h-40 w-full" /></div>
          ) : !q.data?.items.length ? (
            <EmptyState title="No sessions match" description="Try a wider range or clear the search." />
          ) : (
            <>
              <div className="overflow-auto max-h-[480px]">
                <table className="w-full text-xs">
                  <thead className="text-text-dim sticky top-0 bg-surface">
                    <tr className="border-b border-border">
                      <th className="text-left font-medium py-2 pl-6">Title / cwd</th>
                      <th className="text-left font-medium py-2">Model</th>
                      <th className="text-right font-medium py-2">Tokens</th>
                      <th className="text-right font-medium py-2">Err</th>
                      <th className="text-right font-medium py-2 pr-6">Started</th>
                    </tr>
                  </thead>
                  <tbody>
                    {q.data.items.map((s) => (
                      <tr
                        key={s.session_id}
                        onClick={() => setActive(s as unknown as LiveSession)}
                        className="border-b border-border last:border-0 hover:bg-surface-2/40 cursor-pointer"
                      >
                        <td className="py-2 pl-6">
                          <div className="text-text font-medium truncate max-w-[44ch]">
                            {s.title || projectBasename(s.cwd)}
                          </div>
                          <div className="text-[10px] text-text-subtle font-mono truncate max-w-[44ch]">{tildeHome(s.cwd)}</div>
                        </td>
                        <td className="text-text-dim">{s.model?.replace('claude-', '') || '—'}</td>
                        <td className="text-right num">{formatCompact(s.total_tokens || 0)}</td>
                        <td className="text-right">
                          {(s.error_count || 0) > 0 ? <Badge tone="danger">{s.error_count}</Badge> : <span className="text-text-subtle">0</span>}
                        </td>
                        <td className="text-right text-text-subtle pr-6">{formatRelative(s.started_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="px-6 py-3 flex items-center justify-between text-xs text-text-dim border-t border-border">
                <span>showing {offset + 1}–{Math.min(offset + q.data.items.length, q.data.total)} of {q.data.total}</span>
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Prev</Button>
                  <Button size="sm" variant="ghost" disabled={offset + limit >= q.data.total} onClick={() => setOffset(offset + limit)}>Next</Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
      <LiveSessionDetail session={active} onClose={() => setActive(null)} />
    </>
  );
}
