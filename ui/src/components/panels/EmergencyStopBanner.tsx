import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Power, ShieldCheck } from 'lucide-react';
import { Button } from '../ui/Button';
import { api } from '../../lib/api';

export function EmergencyStopBanner() {
  const qc = useQueryClient();
  const state = useQuery({
    queryKey: ['system.state'],
    queryFn: api.systemState,
    refetchInterval: 10_000,
  });
  const stop = useMutation({
    mutationFn: api.emergencyStop,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['system.state'] }),
  });
  const resume = useMutation({
    mutationFn: api.emergencyResume,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['system.state'] }),
  });
  const [confirming, setConfirming] = useState(false);

  const isStopped = state.data?.state.find((s) => s.key === 'emergency_stop')?.value === '1';

  if (isStopped) {
    return (
      <div className="rounded-xl bg-status-red/15 border border-status-red/50 px-4 py-3 flex items-center gap-3">
        <ShieldCheck size={16} className="text-status-red" />
        <div className="flex-1 text-sm">
          <span className="font-semibold text-status-red">Emergency stop is active.</span>{' '}
          <span className="text-text-dim">Dispatcher is paused. Clear it once the situation is handled.</span>
        </div>
        <Button variant="primary" size="sm" onClick={() => resume.mutate()} disabled={resume.isPending}>
          Clear stop
        </Button>
      </div>
    );
  }

  return (
    <div className="flex items-center justify-end" data-testid="emergency-stop-row">
      {confirming ? (
        <div className="flex items-center gap-2 text-xs text-text-dim">
          <span>Kill all dispatched <code className="font-mono text-text">claude -p</code> children?</span>
          <Button
            variant="danger"
            size="sm"
            onClick={() => {
              stop.mutate();
              setConfirming(false);
            }}
            disabled={stop.isPending}
          >
            Confirm stop
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setConfirming(false)}>
            Cancel
          </Button>
        </div>
      ) : (
        <Button variant="danger" size="sm" onClick={() => setConfirming(true)}>
          <Power size={13} />
          Emergency stop
        </Button>
      )}
    </div>
  );
}
