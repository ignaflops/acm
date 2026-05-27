import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Kicker } from '../ui/Card';
import { Skeleton } from '../ui/Skeleton';
import { EmptyState } from '../ui/EmptyState';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { api, type Skill } from '../../lib/api';

const AUTONOMIES: Skill['autonomy_level'][] = ['auto', 'review', 'manual'];

export function SkillsRegistry() {
  const q = useQuery({ queryKey: ['skills.registry'], queryFn: () => api.skills() });
  const qc = useQueryClient();
  const sync = useMutation({
    mutationFn: api.skillsSync,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['skills.registry'] }),
  });
  const setAutonomy = useMutation({
    mutationFn: ({ name, level }: { name: string; level: Skill['autonomy_level'] }) =>
      api.skillsAutonomy(name, level),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['skills.registry'] }),
  });
  return (
    <Card>
      <CardHeader>
        <div>
          <Kicker>Registry</Kicker>
          <CardTitle className="mt-1">Skills</CardTitle>
          <CardDescription>Every skill across the user + project + dispatched environments.</CardDescription>
        </div>
        <Button size="sm" variant="secondary" onClick={() => sync.mutate()} disabled={sync.isPending}>
          <RefreshCw size={13} className={sync.isPending ? 'animate-spin' : ''} /> Sync
        </Button>
      </CardHeader>
      <CardContent className="p-0">
        {q.isLoading ? (
          <div className="px-6 pb-6"><Skeleton className="h-32 w-full" /></div>
        ) : !q.data?.items.length ? (
          <EmptyState title="No skills indexed" description="Click Sync to discover skills." />
        ) : (
          <div className="overflow-auto max-h-[460px]">
            <table className="w-full text-xs">
              <thead className="text-text-dim sticky top-0 bg-surface">
                <tr className="border-b border-border">
                  <th className="text-left font-medium py-2 pl-6">Skill</th>
                  <th className="text-left font-medium py-2">Env</th>
                  <th className="text-left font-medium py-2">Description</th>
                  <th className="text-left font-medium py-2 pr-6">Autonomy</th>
                </tr>
              </thead>
              <tbody>
                {q.data.items.map((s) => (
                  <tr key={s.name} className="border-b border-border last:border-0 hover:bg-surface-2/40">
                    <td className="py-1.5 pl-6">
                      <div className="text-text font-medium">{s.name}</div>
                      {!!s.user_invocable && <Badge tone="accent">user</Badge>}
                      {!!s.script_codified && <Badge className="ml-1">scripted</Badge>}
                    </td>
                    <td className="text-text-dim">{s.environment}</td>
                    <td className="text-text-dim max-w-[40ch] truncate" title={s.description}>{s.description}</td>
                    <td className="pr-6">
                      <select
                        value={s.autonomy_level}
                        onChange={(e) => setAutonomy.mutate({ name: s.name, level: e.target.value as Skill['autonomy_level'] })}
                        className="bg-surface-2 border border-border rounded-md text-xs px-1.5 h-6 outline-none"
                      >
                        {AUTONOMIES.map((l) => <option key={l} value={l}>{l}</option>)}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
