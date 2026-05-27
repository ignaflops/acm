import { useQuery } from '@tanstack/react-query';
import { AlertTriangle } from 'lucide-react';
import { api } from '../../lib/api';
import { Badge } from '../ui/Badge';

export function AttentionBar() {
  const q = useQuery({ queryKey: ['attention'], queryFn: api.attention, refetchInterval: 10_000 });
  if (!q.data || q.data.count === 0) return null;
  const types = q.data.issues.reduce<Record<string, number>>((acc, i) => {
    acc[i.type] = (acc[i.type] || 0) + 1;
    return acc;
  }, {});
  return (
    <div
      role="status"
      className="rounded-xl bg-status-red/10 border border-status-red/40 px-4 py-3 flex items-center gap-3"
      data-testid="attention-bar"
    >
      <AlertTriangle size={16} className="text-status-red" />
      <div className="flex-1 text-sm text-text">
        <span className="font-semibold mr-2">Needs attention</span>
        <span className="text-text-dim">{q.data.count} issue{q.data.count > 1 ? 's' : ''} · </span>
        {Object.entries(types).map(([type, count], i) => (
          <span key={type} className="ml-1 text-text-dim">
            {i > 0 && '· '}
            <span className="text-text font-medium num">{count}</span> {labelFor(type)}
          </span>
        ))}
      </div>
      <Badge tone="danger">{q.data.count}</Badge>
    </div>
  );
}

function labelFor(type: string): string {
  switch (type) {
    case 'decision_pending': return 'pending decision';
    case 'task_failed': return 'failed task';
    case 'dispatcher_stale': return 'dispatcher stalled';
    case 'loop_detected': return 'loop detected';
    default: return type;
  }
}
