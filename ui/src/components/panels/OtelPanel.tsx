import { useEffect, useRef, useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { formatRelative } from '../../lib/format';

interface FirehoseEvent {
  id: number;
  event_name: string | null;
  session_id: string | null;
  tool_name: string | null;
  timestamp: string | null;
  received_at: string | null;
  mcp_server_name: string | null;
  cost_usd: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  error_message: string | null;
}

const FILTERS = ['all', 'tool_result', 'api_request', 'api_error', 'hook_execution_start', 'tool_decision', 'compaction'];

export function OtelPanel() {
  const [filter, setFilter] = useState<string>('all');
  const [events, setEvents] = useState<FirehoseEvent[]>([]);
  const [paused, setPaused] = useState(false);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    esRef.current?.close();
    setEvents([]);
    const url = filter === 'all' ? '/api/firehose' : `/api/firehose?event=${encodeURIComponent(filter)}`;
    const es = new EventSource(url);
    esRef.current = es;
    es.onmessage = (msg) => {
      if (paused) return;
      try {
        const obj = JSON.parse(msg.data) as FirehoseEvent;
        setEvents((prev) => [obj, ...prev].slice(0, 400));
      } catch {
        // ignore
      }
    };
    es.onerror = () => { /* let EventSource auto-reconnect */ };
    return () => { es.close(); };
  }, [filter, paused]);

  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Firehose</Kicker>
          <CardTitle className="mt-1">OTEL events</CardTitle>
          <CardDescription>Live stream from <code className="font-mono text-text">/api/firehose</code> SSE.</CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <select value={filter} onChange={(e) => setFilter(e.target.value)}
            className="bg-surface-2 border border-border rounded-md text-xs px-2 h-7 outline-none">
            {FILTERS.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
          <button
            onClick={() => setPaused((p) => !p)}
            className={`text-[11px] px-2 h-7 rounded-md border ${paused ? 'border-status-amber/60 text-status-amber' : 'border-border text-text-dim hover:text-text'}`}
          >{paused ? 'paused' : 'live'}</button>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        <div className="max-h-[420px] overflow-auto font-mono text-[11px]">
          {events.length === 0 ? (
            <div className="px-6 py-8 text-center text-text-subtle">Waiting for events…</div>
          ) : (
            <ul className="divide-y divide-border">
              {events.map((e) => (
                <li key={e.id} className="px-6 py-1.5 flex items-center gap-2">
                  <Badge tone={toneFor(e.event_name)}>{e.event_name || '—'}</Badge>
                  {e.tool_name && <span className="text-text">{e.tool_name}</span>}
                  {e.mcp_server_name && <span className="text-status-cyan">mcp · {e.mcp_server_name}</span>}
                  <span className="text-text-subtle truncate flex-1">{e.session_id?.slice(0, 8)}</span>
                  {e.cost_usd != null && <span className="text-status-green num">${e.cost_usd.toFixed(4)}</span>}
                  {e.input_tokens != null && <span className="text-text-dim num">in {e.input_tokens}</span>}
                  {e.output_tokens != null && <span className="text-text-dim num">out {e.output_tokens}</span>}
                  {e.error_message && <span className="text-status-red truncate max-w-[40ch]">{e.error_message}</span>}
                  <span className="text-text-subtle shrink-0 ml-auto">{formatRelative(e.received_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function toneFor(name: string | null): 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'accent' {
  switch (name) {
    case 'tool_result': return 'info';
    case 'api_request': return 'neutral';
    case 'api_error': return 'danger';
    case 'hook_execution_start':
    case 'hook_execution_complete': return 'accent';
    case 'tool_decision': return 'warning';
    case 'compaction': return 'warning';
    default: return 'neutral';
  }
}
