import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Calendar, Plus, Trash2 } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { ScheduleComposer } from './ScheduleComposer';
import { api } from '../../lib/api';
import { formatRelative } from '../../lib/format';

export function SchedulesCard() {
  const q = useQuery({ queryKey: ['schedules'], queryFn: api.schedules, refetchInterval: 30_000 });
  const qc = useQueryClient();
  const update = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => api.scheduleUpdate(id, { enabled: enabled as any }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['schedules'] }),
  });
  const del = useMutation({
    mutationFn: (id: number) => api.scheduleDelete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['schedules'] }),
  });
  const [composerOpen, setComposerOpen] = useState(false);
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;

  useEffect(() => {
    const open = () => setComposerOpen(true);
    window.addEventListener('cc:open-schedule-composer', open);
    return () => window.removeEventListener('cc:open-schedule-composer', open);
  }, []);

  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>Mission Control</Kicker>
            <CardTitle className="mt-1">Schedules</CardTitle>
            <CardDescription>
              {q.data?.items.length ?? 0} schedule{(q.data?.items.length ?? 0) !== 1 && 's'} · timezone <span className="font-mono">{tz}</span>
            </CardDescription>
          </div>
          <Button variant="primary" onClick={() => setComposerOpen(true)}>
            <Plus size={14} /> New schedule
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          {q.isLoading ? (
            <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
          ) : !q.data?.items.length ? (
            <EmptyState
              icon={<Calendar size={20} />}
              title="No schedules yet"
              description="Create recurring tasks that the dispatcher materializes on their cron schedule."
            />
          ) : (
            <ul className="divide-y divide-border">
              {q.data.items.map((s) => {
                const stale = s.next_run_at && new Date(s.next_run_at).getTime() < Date.now() - 5 * 60_000;
                return (
                  <li key={s.id} className="px-6 py-3 flex items-start gap-3">
                    <span className={`w-1.5 h-1.5 rounded-full mt-2 ${stale ? 'bg-status-amber' : s.enabled ? 'bg-status-green' : 'bg-text-subtle'}`} />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium text-text">{s.name}</div>
                      <div className="text-[11px] text-text-dim font-mono mt-0.5 truncate">{s.cron_expression} → {s.task_title}</div>
                      <div className="text-[11px] text-text-subtle mt-1">
                        Next: {s.next_run_at ? formatRelative(s.next_run_at) : 'unscheduled'}
                        {s.last_run_at && ` · last ${formatRelative(s.last_run_at)}`}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {!!s.assigned_skill && <Badge tone="accent">{s.assigned_skill}</Badge>}
                      <label className="inline-flex items-center gap-1 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={!!s.enabled}
                          onChange={(e) => update.mutate({ id: s.id, enabled: e.target.checked })}
                        />
                        on
                      </label>
                      <Button size="sm" variant="ghost" onClick={() => del.mutate(s.id)} title="Delete">
                        <Trash2 size={13} />
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
      <ScheduleComposer open={composerOpen} onClose={() => setComposerOpen(false)} />
    </>
  );
}
