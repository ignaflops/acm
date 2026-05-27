import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, RotateCcw, Trash2, Check } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { TaskComposer } from './TaskComposer';
import { api, type Task } from '../../lib/api';
import { formatMs, formatRelative } from '../../lib/format';

const COLUMNS: { key: Task['status'][number]; title: string; statuses: Task['status'][] }[] = [
  { key: 'pending' as any, title: 'Pending', statuses: ['pending', 'awaiting_approval'] },
  { key: 'running' as any, title: 'Running', statuses: ['running'] },
  { key: 'done' as any, title: 'Done', statuses: ['done', 'failed', 'cancelled'] },
];

export function TaskBoard() {
  const [composerOpen, setComposerOpen] = useState(false);
  const tasks = useQuery({ queryKey: ['tasks'], queryFn: () => api.tasks({ limit: 200 }), refetchInterval: 5_000 });
  const qc = useQueryClient();
  const approve = useMutation({ mutationFn: api.taskApprove, onSuccess: () => qc.invalidateQueries({ queryKey: ['tasks'] }) });
  const rerun = useMutation({ mutationFn: api.taskRerun, onSuccess: () => qc.invalidateQueries({ queryKey: ['tasks'] }) });
  const del = useMutation({ mutationFn: api.taskDelete, onSuccess: () => qc.invalidateQueries({ queryKey: ['tasks'] }) });

  // CommandPalette can dispatch this event to pop the composer
  useEffect(() => {
    const open = () => setComposerOpen(true);
    window.addEventListener('cc:open-task-composer', open);
    return () => window.removeEventListener('cc:open-task-composer', open);
  }, []);

  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>Mission Control</Kicker>
            <CardTitle className="mt-1">Tasks</CardTitle>
            <CardDescription>Queue work the dispatcher will pick up on the next heartbeat.</CardDescription>
          </div>
          <Button variant="primary" onClick={() => setComposerOpen(true)}>
            <Plus size={14} /> Queue task
          </Button>
        </CardHeader>
        <CardContent>
          {tasks.isLoading ? (
            <Skeleton className="h-40 w-full" />
          ) : !tasks.data?.items.length ? (
            <EmptyState
              title="No tasks queued"
              description="Hit ⌘K then ‘Queue a new task’, or use the button above."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {COLUMNS.map((col) => {
                const items = (tasks.data?.items || []).filter((t) => col.statuses.includes(t.status));
                return (
                  <div key={col.key} className="rounded-lg border border-border bg-surface-2/40 p-3 min-h-[160px]">
                    <div className="flex items-center justify-between mb-2 px-1">
                      <span className="kicker">{col.title}</span>
                      <span className="text-[11px] text-text-subtle num">{items.length}</span>
                    </div>
                    <ul className="space-y-2">
                      {items.length === 0 && (
                        <li className="text-[11px] text-text-subtle px-1 py-2">Empty</li>
                      )}
                      {items.map((t) => <TaskCard key={t.id} task={t}
                        onApprove={() => approve.mutate(t.id)}
                        onRerun={() => rerun.mutate(t.id)}
                        onDelete={() => del.mutate(t.id)}
                      />)}
                    </ul>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
      <TaskComposer open={composerOpen} onClose={() => setComposerOpen(false)} />
    </>
  );
}

function TaskCard({ task, onApprove, onRerun, onDelete }: {
  task: Task;
  onApprove: () => void;
  onRerun: () => void;
  onDelete: () => void;
}) {
  return (
    <li className="rounded-md bg-surface px-3 py-2 border border-border hover:border-border-glow transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-sm text-text font-medium truncate">{task.title}</div>
          {task.description && (
            <div className="text-[11px] text-text-dim mt-0.5 truncate">{task.description}</div>
          )}
          <div className="flex items-center gap-1 mt-2 flex-wrap">
            {task.assigned_skill && <Badge tone="accent">{task.assigned_skill}</Badge>}
            <Badge tone={task.execution_mode === 'stream' ? 'info' : 'neutral'}>{task.execution_mode}</Badge>
            {task.model && <Badge>{task.model.replace('claude-', '')}</Badge>}
            {!!task.dry_run && <Badge tone="warning">dry-run</Badge>}
            {task.risk_level !== 'low' && <Badge tone={task.risk_level === 'high' ? 'danger' : 'warning'}>{task.risk_level}</Badge>}
          </div>
          <div className="text-[10px] text-text-subtle mt-2 num">
            {task.duration_ms != null ? `${formatMs(task.duration_ms)} · ` : ''}
            {formatRelative(task.created_at)}
          </div>
          {task.status === 'failed' && task.error_message && (
            <div className="mt-1 text-[11px] text-status-red truncate">{task.error_message}</div>
          )}
        </div>
        <div className="flex flex-col gap-1">
          {task.status === 'awaiting_approval' && (
            <Button size="sm" variant="primary" onClick={onApprove}><Check size={12} /></Button>
          )}
          {task.status === 'failed' && (
            <Button size="sm" variant="secondary" onClick={onRerun} title="Re-run"><RotateCcw size={12} /></Button>
          )}
          <Button size="sm" variant="ghost" onClick={onDelete} title="Delete"><Trash2 size={12} /></Button>
        </div>
      </div>
    </li>
  );
}
