import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { api } from '../../lib/api';
import { formatRelative } from '../../lib/format';

export function UnifiedFailures() {
  const sessions = useQuery({
    queryKey: ['sessions', 'with-errors'],
    queryFn: () => api.sessions({ range: '30d', limit: 25 }),
  });
  const failing = (sessions.data?.items || []).filter((s) => (s.error_count || 0) > 0);
  const tasks = useQuery({ queryKey: ['tasks', 'failed'], queryFn: () => api.tasks({ status: 'failed', limit: 20 }) });
  const failedTasks = tasks.data?.items || [];
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Failures</Kicker>
          <CardTitle className="mt-1">Recent failures</CardTitle>
          <CardDescription>Crashed sessions + failed tasks, last 30d.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {sessions.isLoading || tasks.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : failing.length === 0 && failedTasks.length === 0 ? (
          <EmptyState title="Nothing failing" description="Both sessions and tasks are clean." />
        ) : (
          <ul className="divide-y divide-border max-h-[300px] overflow-auto">
            {failedTasks.map((t) => (
              <li key={`t${t.id}`} className="px-6 py-2.5 flex items-start gap-3">
                <Badge tone="danger">task</Badge>
                <div className="min-w-0 flex-1">
                  <div className="text-sm text-text truncate">{t.title}</div>
                  <div className="text-[11px] text-status-red truncate">{t.error_message || 'unknown error'}</div>
                </div>
                <div className="text-[11px] text-text-subtle">{formatRelative(t.completed_at)}</div>
              </li>
            ))}
            {failing.map((s) => (
              <li key={`s${s.session_id}`} className="px-6 py-2.5 flex items-start gap-3">
                <Badge tone="warning">session</Badge>
                <div className="min-w-0 flex-1">
                  <div className="text-sm text-text truncate">{s.title || s.session_id.slice(0, 8)}</div>
                  <div className="text-[11px] text-text-dim truncate">{s.cwd || '—'} · {s.error_count} errors</div>
                </div>
                <div className="text-[11px] text-text-subtle">{formatRelative(s.started_at)}</div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
