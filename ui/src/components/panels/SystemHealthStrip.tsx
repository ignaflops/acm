import { useQuery } from '@tanstack/react-query';
import { Tooltip } from '../ui/Tooltip';
import { StatePill } from '../ui/Badge';
import { Skeleton } from '../ui/Skeleton';
import { api } from '../../lib/api';
import { formatMs } from '../../lib/format';

function ageTone(age: number | null | undefined, ok: number, warn: number): 'success' | 'warning' | 'danger' | 'neutral' {
  if (age === null || age === undefined) return 'neutral';
  if (age <= ok) return 'success';
  if (age <= warn) return 'warning';
  return 'danger';
}

function ageLabel(age: number | null | undefined): string {
  if (age === null || age === undefined) return '—';
  return formatMs(age * 1000);
}

export function SystemHealthStrip() {
  const q = useQuery({ queryKey: ['system.health'], queryFn: api.systemHealth, refetchInterval: 5_000 });
  const data = q.data;
  if (q.isLoading && !data) {
    return <Skeleton className="h-9 w-full" />;
  }
  if (!data) return null;
  const pills = [
    {
      key: 'otel',
      label: 'OTEL',
      tone: ageTone(data.last_otel_received_age_seconds, 120, 600),
      hint:
        data.last_otel_received_age_seconds === null
          ? 'No OTEL events received yet. Enable with `cc setup otel` and restart Claude Code.'
          : `Last OTEL event ${ageLabel(data.last_otel_received_age_seconds)} ago`,
      value: data.last_otel_received_age_seconds === null ? 'idle' : ageLabel(data.last_otel_received_age_seconds),
    },
    {
      key: 'sync',
      label: 'sync',
      tone: ageTone(data.last_sync_tick_age_seconds, 180, 600),
      hint: `JSONL sync tick · ${ageLabel(data.last_sync_tick_age_seconds)} ago`,
      value: ageLabel(data.last_sync_tick_age_seconds),
    },
    {
      key: 'dispatcher',
      label: 'dispatcher',
      tone: ageTone(data.dispatcher_daemon_age_seconds ?? data.last_heartbeat_tick_age_seconds, 180, 600),
      hint:
        data.dispatcher_daemon_age_seconds === null
          ? 'Dispatcher never reported. Check launchd: launchctl list | grep mission-control'
          : `Heartbeat ${ageLabel(data.dispatcher_daemon_age_seconds)} ago`,
      value: ageLabel(data.dispatcher_daemon_age_seconds ?? data.last_heartbeat_tick_age_seconds),
    },
    {
      key: 'notifier',
      label: 'notifier',
      tone: ageTone(data.last_notifier_tick_age_seconds, 60, 300),
      hint:
        data.last_notifier_tick_age_seconds === null
          ? 'Notifier not running (Telegram not configured).'
          : `Notifier tick ${ageLabel(data.last_notifier_tick_age_seconds)} ago`,
      value: ageLabel(data.last_notifier_tick_age_seconds),
    },
  ];
  return (
    <div className="flex items-center gap-2 text-[11px] flex-wrap" data-testid="system-health-strip">
      <span className="kicker">system</span>
      <Tooltip label={`Uptime: ${formatMs(data.uptime_seconds * 1000)} · RSS: ${data.memory_mb.toFixed(1)} MB`}>
        <StatePill tone="info">up {formatMs(data.uptime_seconds * 1000)}</StatePill>
      </Tooltip>
      {pills.map((p) => (
        <Tooltip key={p.key} label={p.hint}>
          <StatePill tone={p.tone as 'success' | 'warning' | 'danger' | 'neutral'}>
            {p.label} · {p.value}
          </StatePill>
        </Tooltip>
      ))}
      {data.tz && (
        <span className="kicker ml-auto">tz · {data.tz}</span>
      )}
    </div>
  );
}
