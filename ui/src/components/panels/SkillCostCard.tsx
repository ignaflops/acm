import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { api } from '../../lib/api';
import { formatCompact, formatPercent } from '../../lib/format';

// V1: derive a rough cost-per-skill proxy from sessions count × avg tokens. Real
// per-skill telemetry lands once OTEL skill_name is reliably populated.
export function SkillCostCard() {
  const skills = useQuery({ queryKey: ['skills'], queryFn: () => api.skills() });
  const sessions = useQuery({ queryKey: ['sessions', '30d'], queryFn: () => api.sessions({ range: '30d', limit: 200 }) });
  const items = (skills.data?.items || []).map((s) => ({
    name: s.name, environment: s.environment, autonomy: s.autonomy_level,
    // No direct usage signal yet — show a teaching value
    share: 0,
  }));
  const totalSessions = sessions.data?.total || 0;
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Skills</Kicker>
          <CardTitle className="mt-1">Skill economics</CardTitle>
          <CardDescription>Token cost per skill — once OTEL skill_name lands, sort by total.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {skills.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : items.length === 0 ? (
          <EmptyState title="No skills installed" description="Add skills under ~/.claude/skills/ or the project's .claude/skills/." />
        ) : (
          <>
            <ul className="divide-y divide-border max-h-[320px] overflow-auto">
              {items.map((s) => (
                <li key={s.name} className="px-6 py-2.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-text">{s.name}</div>
                    <div className="text-[11px] text-text-dim">{s.environment} · {s.autonomy}</div>
                  </div>
                  <span className="text-[11px] text-text-subtle num">{formatPercent(s.share, 0)}</span>
                </li>
              ))}
            </ul>
            <div className="px-6 pb-4 pt-3 text-[11px] text-text-subtle border-t border-border">
              Indexing {items.length} skill{items.length !== 1 && 's'} across {formatCompact(totalSessions)} sessions.
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
