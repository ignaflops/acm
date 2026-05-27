import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { api } from '../../lib/api';

export function TopSkills() {
  // Skills usage: pull from otel_events skill_name when present, fallback to tool_calls Agent.
  // V1: just list known skills from /api/skills and rank by their environment as a teaching empty.
  const skills = useQuery({ queryKey: ['skills'], queryFn: () => api.skills() });
  const items = useMemo(() => (skills.data?.items || []).slice(0, 10), [skills.data]);
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Skills</Kicker>
          <CardTitle className="mt-1">Top skills</CardTitle>
          <CardDescription>Installed skills with autonomy level. Usage stats appear once OTEL skill_name lands.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {skills.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : items.length === 0 ? (
          <EmptyState title="No skills synced yet" description="Run `cc sync` or POST /api/skills/sync." />
        ) : (
          <ul className="divide-y divide-border max-h-[280px] overflow-auto">
            {items.map((s) => (
              <li key={s.name} className="px-6 py-2.5 flex items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-text">{s.name}</div>
                  <div className="text-[11px] text-text-subtle truncate">{s.description}</div>
                </div>
                <div className="text-[11px] text-text-dim">{s.environment} · {s.autonomy_level}</div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
