import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Button } from '../ui/Button';
import { Sheet } from '../ui/Sheet';
import { api, type Decision } from '../../lib/api';
import { formatRelative } from '../../lib/format';

export function DecisionsCard() {
  const q = useQuery({ queryKey: ['decisions', 'pending'], queryFn: () => api.decisions('pending'), refetchInterval: 5_000 });
  const [active, setActive] = useState<Decision | null>(null);
  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>HITL</Kicker>
            <CardTitle className="mt-1">Decisions</CardTitle>
            <CardDescription>Agent has paused; needs a one-line answer to continue.</CardDescription>
          </div>
          <span className="text-xs text-text-dim num">{q.data?.items.length ?? 0}</span>
        </CardHeader>
        <CardContent className="p-0">
          {q.isLoading ? (
            <div className="px-6 pb-6"><Skeleton className="h-24 w-full" /></div>
          ) : !q.data || q.data.items.length === 0 ? (
            <EmptyState title="No pending decisions" description="Anything an agent posts via DECISION: lands here." />
          ) : (
            <ul className="divide-y divide-border">
              {q.data.items.map((d) => (
                <li key={d.id} className="px-6 py-3 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm text-text leading-snug">{d.prompt}</div>
                    <div className="text-[11px] text-text-subtle mt-1">{formatRelative(d.created_at)}</div>
                  </div>
                  <Button size="sm" onClick={() => setActive(d)}>Answer</Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <AnswerSheet decision={active} onClose={() => setActive(null)} />
    </>
  );
}

function AnswerSheet({ decision, onClose }: { decision: Decision | null; onClose: () => void }) {
  const [text, setText] = useState('');
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api.decisionAnswer(decision!.id, text),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['decisions'] });
      onClose();
      setText('');
    },
  });
  return (
    <Sheet open={!!decision} onClose={onClose} title="Answer decision" subtitle={decision?.prompt} width="md"
      footer={
        <div className="flex items-center justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => text.trim() && m.mutate()} disabled={!text.trim() || m.isPending}>
            <Check size={14} /> Send answer
          </Button>
        </div>
      }
    >
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={4}
        placeholder="Type the answer the agent should receive…"
        className="w-full bg-surface-2 rounded-md border border-border focus:border-accent-blue/60 outline-none p-3 text-sm font-mono"
        data-autofocus
      />
      <p className="text-[11px] text-text-subtle mt-2">
        The answer is written to the per-session queue file. The dispatcher injects it into stdin once.
      </p>
    </Sheet>
  );
}
