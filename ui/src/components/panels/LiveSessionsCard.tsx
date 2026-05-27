import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Activity } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { StatePill } from '../ui/Badge';
import { api, type LiveSession } from '../../lib/api';
import { formatCompact, formatRelative, projectBasename, tildeHome } from '../../lib/format';
import { Tooltip } from '../ui/Tooltip';
import { LiveSessionDetail } from './LiveSessionDetail';

export function LiveSessionsCard() {
  const q = useQuery({ queryKey: ['sessions.live'], queryFn: api.sessionsLive, refetchInterval: 5_000 });
  const [openSession, setOpenSession] = useState<LiveSession | null>(null);

  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>Live</Kicker>
            <CardTitle className="mt-1">Active sessions</CardTitle>
            <CardDescription>Anything Claude Code touched in the last 5 minutes.</CardDescription>
          </div>
          <span className="text-xs text-text-dim num">{q.data?.items.length ?? 0}</span>
        </CardHeader>
        <CardContent className="p-0">
          {q.isLoading ? (
            <div className="px-6 pb-6 space-y-2">
              {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-12 w-full" />)}
            </div>
          ) : !q.data || q.data.items.length === 0 ? (
            <EmptyState
              icon={<Activity size={20} />}
              title="No live sessions right now"
              description="Start a Claude Code session in any project and it will appear here within a few seconds."
            />
          ) : (
            <ul className="divide-y divide-border">
              {q.data.items.map((s) => (
                <li key={s.session_id}>
                  <button
                    onClick={() => setOpenSession(s)}
                    className="w-full text-left px-6 py-3 hover:bg-surface-2/40 transition-colors group"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <StatePill tone={tone(s.state)}>{s.state || 'idle'}</StatePill>
                          <span className="text-sm font-medium text-text truncate">
                            {s.title || projectBasename(s.cwd)}
                          </span>
                        </div>
                        <div className="text-xs text-text-dim mt-1 flex items-center gap-2">
                          <Tooltip label={s.cwd || ''}>
                            <span className="truncate max-w-[28ch]">{tildeHome(s.cwd)}</span>
                          </Tooltip>
                          {s.git_branch && (
                            <>
                              <span>·</span>
                              <span className="font-mono">{s.git_branch}</span>
                            </>
                          )}
                          {s.model && (
                            <>
                              <span>·</span>
                              <span>{s.model}</span>
                            </>
                          )}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="text-sm num text-text">{formatCompact(s.total_tokens)}</div>
                        <div className="text-[11px] text-text-subtle">{formatRelative(s.started_at)}</div>
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <LiveSessionDetail session={openSession} onClose={() => setOpenSession(null)} />
    </>
  );
}

function tone(state: string | null): 'success' | 'warning' | 'info' | 'neutral' {
  if (!state) return 'neutral';
  if (state === 'tool_running' || state === 'thinking') return 'info';
  if (state === 'needs_input') return 'warning';
  if (state === 'idle' || state === 'tool_done') return 'success';
  return 'neutral';
}
