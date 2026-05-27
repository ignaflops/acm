import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Send } from 'lucide-react';
import { Sheet } from '../ui/Sheet';
import { Skeleton } from '../ui/Skeleton';
import { Badge, StatePill } from '../ui/Badge';
import { Button } from '../ui/Button';
import { api, type LiveSession } from '../../lib/api';
import { formatCompact, formatMs, formatRelative, projectBasename, tildeHome } from '../../lib/format';

export function LiveSessionDetail({
  session,
  onClose,
}: {
  session: LiveSession | null;
  onClose: () => void;
}) {
  const open = !!session;
  const sid = session?.session_id;
  const q = useQuery({
    queryKey: ['session.details', sid],
    queryFn: () => api.sessionDetails(sid!),
    enabled: open && !!sid,
    refetchInterval: 5_000,
  });
  // Need to know if there's a stream-mode task for this session — checked via tasks
  const tasks = useQuery({
    queryKey: ['tasks.for-session', sid],
    queryFn: () => api.tasks({ limit: 50 }),
    enabled: open,
  });
  const taskForSession = tasks.data?.items.find((t) => t.session_id === sid);
  const isStream = taskForSession?.execution_mode === 'stream';

  const [draft, setDraft] = useState('');
  const qc = useQueryClient();
  const send = useMutation({
    mutationFn: () => api.sessionLiveMessage(sid!, draft),
    onSuccess: () => {
      setDraft('');
      qc.invalidateQueries({ queryKey: ['session.details', sid] });
    },
  });

  useEffect(() => {
    if (!open) setDraft('');
  }, [open]);

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={session?.title || (session ? projectBasename(session.cwd) : 'Session')}
      subtitle={session ? `${tildeHome(session.cwd) || 'unknown'} · ${session.model || 'model unknown'}` : undefined}
      width="lg"
      footer={
        isStream ? (
          <form
            className="flex items-center gap-2"
            onSubmit={(e) => { e.preventDefault(); if (draft.trim()) send.mutate(); }}
          >
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={2}
              placeholder="Reply to this stream-mode session…"
              className="flex-1 bg-surface-2 rounded-md border border-border focus:border-accent-blue/60 outline-none p-2 text-sm resize-none font-mono"
              data-autofocus
            />
            <Button type="submit" variant="primary" disabled={!draft.trim() || send.isPending}>
              <Send size={14} /> Send
            </Button>
          </form>
        ) : (
          <div className="text-xs text-text-dim">
            Read-only — this task was queued as One-shot. Re-queue as Interactive to reply from the dashboard.
          </div>
        )
      }
    >
      {q.isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : q.data?.session ? (
        <div className="space-y-5">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <Stat label="Tokens" value={formatCompact(q.data.session.total_tokens)} />
            <Stat label="Effective" value={formatCompact(q.data.session.effective_tokens)} />
            <Stat label="Tools" value={String(q.data.tools.length)} />
            <Stat label="Errors" value={String(q.data.session.error_count ?? 0)} tone={(q.data.session.error_count || 0) > 0 ? 'danger' : 'neutral'} />
          </div>
          <section>
            <div className="kicker mb-2">Tool timeline</div>
            {q.data.tools.length === 0 ? (
              <div className="text-xs text-text-dim">No tool calls yet.</div>
            ) : (
              <ol className="space-y-1 max-h-[420px] overflow-auto pr-1">
                {q.data.tools.map((t) => (
                  <li key={t.tool_use_id} className="flex items-center justify-between gap-3 text-xs py-1.5 border-b border-border last:border-0">
                    <div className="flex items-center gap-2 min-w-0">
                      <StatePill tone={t.error ? 'danger' : 'success'}>{t.tool_name}</StatePill>
                      <span className="text-text-subtle truncate font-mono">{formatRelative(t.ts)}</span>
                    </div>
                    <span className="num text-text-dim">{formatMs(t.duration_ms)}</span>
                  </li>
                ))}
              </ol>
            )}
          </section>
          <section>
            <div className="kicker mb-2">Recent OTEL events</div>
            <div className="space-y-1 max-h-[260px] overflow-auto pr-1">
              {q.data.otel.length === 0 ? (
                <div className="text-xs text-text-dim">No OTEL events yet for this session.</div>
              ) : (
                q.data.otel.slice(-30).reverse().map((e, i) => (
                  <div key={i} className="text-[11px] font-mono text-text-dim truncate">
                    <Badge tone="info" className="mr-2">{String(e.event_name)}</Badge>
                    {e.tool_name ? <span>{String(e.tool_name)} · </span> : null}
                    <span className="text-text-subtle">{String(e.timestamp)}</span>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      ) : null}
    </Sheet>
  );
}

function Stat({ label, value, tone = 'neutral' }: { label: string; value: string; tone?: 'neutral' | 'danger' | 'success' }) {
  const toneClass = tone === 'danger' ? 'text-status-red' : tone === 'success' ? 'text-status-green' : 'text-text';
  return (
    <div className="rounded-lg border border-border bg-surface-2/40 px-3 py-2">
      <div className="kicker">{label}</div>
      <div className={`text-xl font-semibold num mt-0.5 ${toneClass}`}>{value}</div>
    </div>
  );
}
