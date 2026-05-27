import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCheck, Send } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Button } from '../ui/Button';
import { Sheet } from '../ui/Sheet';
import { api, type InboxItem } from '../../lib/api';
import { formatRelative } from '../../lib/format';

export function InboxCard() {
  const q = useQuery({ queryKey: ['inbox'], queryFn: api.inbox, refetchInterval: 10_000 });
  const qc = useQueryClient();
  const markRead = useMutation({
    mutationFn: (id: number) => api.inboxRead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['inbox'] }),
  });
  const [replyTo, setReplyTo] = useState<InboxItem | null>(null);
  return (
    <>
      <Card>
        <CardHeader>
          <div>
            <Kicker>HITL</Kicker>
            <CardTitle className="mt-1">Inbox</CardTitle>
            <CardDescription>Non-blocking notes from the agent.</CardDescription>
          </div>
          <span className="text-xs text-text-dim num">{q.data?.items.length ?? 0}</span>
        </CardHeader>
        <CardContent className="p-0">
          {q.isLoading ? (
            <div className="px-6 pb-6"><Skeleton className="h-24 w-full" /></div>
          ) : !q.data || q.data.items.length === 0 ? (
            <EmptyState title="No unread messages" description="Anything an agent posts via INBOX: appears here." />
          ) : (
            <ul className="divide-y divide-border max-h-[280px] overflow-auto">
              {q.data.items.map((it) => (
                <li key={it.id} className="px-6 py-3 flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="text-sm text-text leading-snug">{it.body}</div>
                    <div className="text-[11px] text-text-subtle mt-1">{formatRelative(it.created_at)} · {it.direction}</div>
                  </div>
                  <div className="flex items-center gap-1">
                    <Button size="sm" variant="ghost" onClick={() => markRead.mutate(it.id)} title="Mark read">
                      <CheckCheck size={14} />
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setReplyTo(it)}>Reply</Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <ReplySheet item={replyTo} onClose={() => setReplyTo(null)} />
    </>
  );
}

function ReplySheet({ item, onClose }: { item: InboxItem | null; onClose: () => void }) {
  const [body, setBody] = useState('');
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api.inboxReply(item!.id, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['inbox'] }); onClose(); setBody(''); },
  });
  return (
    <Sheet open={!!item} onClose={onClose} title="Reply to inbox message" subtitle={item?.body} width="md"
      footer={
        <div className="flex items-center justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!body.trim() || m.isPending} onClick={() => body.trim() && m.mutate()}>
            <Send size={14} /> Send
          </Button>
        </div>
      }
    >
      <textarea
        value={body}
        onChange={(e) => setBody(e.target.value)}
        rows={4}
        placeholder="Your reply…"
        className="w-full bg-surface-2 rounded-md border border-border focus:border-accent-blue/60 outline-none p-3 text-sm font-mono"
        data-autofocus
      />
    </Sheet>
  );
}
