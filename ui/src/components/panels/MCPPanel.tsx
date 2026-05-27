import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'framer-motion';
import { Boxes, ChevronRight, RefreshCw } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge, StatePill } from '../ui/Badge';
import { Button } from '../ui/Button';
import { RangeToggle } from '../ui/RangeToggle';
import { api, type RangeParam } from '../../lib/api';
import { formatMs, formatNumber, formatPercent } from '../../lib/format';

export function MCPPanel() {
  const [range, setRange] = useState<RangeParam>('7d');
  const [expanded, setExpanded] = useState<string | null>(null);
  const q = useQuery({ queryKey: ['mcp', range], queryFn: () => api.mcp(range) });
  const qc = useQueryClient();
  const sync = useMutation({
    mutationFn: api.mcpSync,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['mcp'] }),
  });

  return (
    <Card glow>
      <CardHeader>
        <div>
          <Kicker>MCP</Kicker>
          <CardTitle className="mt-1">MCP servers</CardTitle>
          <CardDescription>Click a server to see per-tool latency. Slow ≥10s = red flag, sub-500ms = green.</CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <RangeToggle value={range} onChange={setRange} />
          <Button size="sm" variant="secondary" onClick={() => sync.mutate()} disabled={sync.isPending}>
            <RefreshCw size={13} className={sync.isPending ? 'animate-spin' : ''} />
            Sync
          </Button>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-40 w-full" /></div>
        ) : !q.data?.items.length ? (
          <EmptyState
            icon={<Boxes size={20} />}
            title="No MCP activity yet"
            description="Configure MCP servers in ~/.claude/settings.json and use them in a Claude Code session."
          />
        ) : (
          <ul className="divide-y divide-border">
            {q.data.items.map((s) => (
              <li key={s.server}>
                <button
                  onClick={() => setExpanded(expanded === s.server ? null : s.server)}
                  className="w-full text-left px-6 py-3 hover:bg-surface-2/40 transition-colors flex items-center gap-3"
                >
                  <motion.span animate={{ rotate: expanded === s.server ? 90 : 0 }} transition={{ duration: 0.22 }}>
                    <ChevronRight size={14} className="text-text-dim" />
                  </motion.span>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-text">{s.server}</div>
                    <div className="text-[11px] text-text-dim mt-0.5 flex items-center gap-2">
                      {s.tool_count != null && <span>{s.tool_count} tools</span>}
                      <span>{formatNumber(s.calls)} calls</span>
                      {s.errors > 0 && <span className="text-status-red">{s.errors} err</span>}
                      {s.source && <Badge>{s.source}</Badge>}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 text-xs num">
                    <SpeedFlag p95={s.p95_ms} />
                    <span className="text-text-dim w-16 text-right">avg {formatMs(s.avg_ms)}</span>
                    <span className="text-text w-16 text-right">p95 {formatMs(s.p95_ms)}</span>
                  </div>
                </button>
                <AnimatePresence>
                  {expanded === s.server && (
                    <motion.div
                      key="drill"
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }}
                      className="overflow-hidden bg-surface-2/40"
                    >
                      <McpToolsTable server={s.server} range={range} />
                    </motion.div>
                  )}
                </AnimatePresence>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function McpToolsTable({ server, range }: { server: string; range: RangeParam }) {
  const q = useQuery({ queryKey: ['mcp.tools', server, range], queryFn: () => api.mcpTools(server, range) });
  if (q.isLoading) {
    return <div className="px-6 py-4"><Skeleton className="h-24 w-full" /></div>;
  }
  if (!q.data?.tools.length) {
    return <div className="px-6 py-4 text-xs text-text-dim">No per-tool data yet.</div>;
  }
  return (
    <div className="px-6 py-3">
      <table className="w-full text-xs">
        <thead className="text-text-dim">
          <tr className="border-b border-border">
            <th className="text-left font-medium py-1.5">Tool</th>
            <th className="text-right font-medium py-1.5">N</th>
            <th className="text-right font-medium py-1.5">p50</th>
            <th className="text-right font-medium py-1.5">p95</th>
            <th className="text-right font-medium py-1.5">max</th>
            <th className="text-right font-medium py-1.5">err</th>
          </tr>
        </thead>
        <tbody>
          {q.data.tools.map((t) => {
            const slow = (t.p95_ms || 0) >= 10_000;
            const fast = (t.p95_ms || 0) < 500 && t.p95_ms !== null;
            return (
              <tr key={t.tool} className="border-b border-border last:border-0">
                <td className="py-1 text-text">
                  <div className="flex items-center gap-2">
                    <span className="font-mono">{t.tool}</span>
                    {slow && <Badge tone="danger">· slow</Badge>}
                    {fast && <Badge tone="success">· fast</Badge>}
                  </div>
                </td>
                <td className="text-right text-text-dim num">{t.calls}</td>
                <td className="text-right num">{formatMs(t.p50_ms)}</td>
                <td className="text-right num">{formatMs(t.p95_ms)}</td>
                <td className="text-right text-text-dim num">{formatMs(t.max_ms)}</td>
                <td className={`text-right num ${(t.error_rate || 0) > 0.05 ? 'text-status-red' : 'text-text-dim'}`}>{formatPercent(t.error_rate)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SpeedFlag({ p95 }: { p95: number | null }) {
  if (p95 === null) return <StatePill>idle</StatePill>;
  if (p95 >= 10_000) return <StatePill tone="danger">slow</StatePill>;
  if (p95 < 500) return <StatePill tone="success">fast</StatePill>;
  return <StatePill tone="neutral">ok</StatePill>;
}
