import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Send } from 'lucide-react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { Tooltip } from '../ui/Tooltip';
import { api } from '../../lib/api';

type Mode = 'stream' | 'classic';
type Risk = 'low' | 'medium' | 'high';
type Quadrant = 'do' | 'schedule' | 'delegate' | 'archive';

export function TaskComposer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [model, setModel] = useState('');
  const [skill, setSkill] = useState('');
  const [mode, setMode] = useState<Mode>('stream');
  const [priority, setPriority] = useState(3);
  const [quadrant, setQuadrant] = useState<Quadrant>('do');
  const [risk, setRisk] = useState<Risk>('low');
  const [requiresApproval, setRequiresApproval] = useState(false);
  const [dryRun, setDryRun] = useState(false);

  const skills = useQuery({ queryKey: ['skills'], queryFn: () => api.skills() });
  const qc = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.taskCreate({
      title, description,
      model: model || undefined,
      assigned_skill: skill || undefined,
      execution_mode: mode,
      priority,
      quadrant,
      risk_level: risk,
      requires_approval: requiresApproval as any,
      dry_run: dryRun as any,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tasks'] });
      onClose();
      setTitle(''); setDescription(''); setSkill(''); setModel(''); setDryRun(false); setRequiresApproval(false);
    },
  });

  return (
    <Sheet open={open} onClose={onClose} title="Queue a task" subtitle="Dispatcher will pick this up on the next heartbeat." width="lg"
      footer={
        <div className="flex items-center justify-between">
          <div className="text-[11px] text-text-subtle">
            {requiresApproval && <Badge tone="warning">awaiting approval after submit</Badge>}
            {dryRun && <Badge tone="info" className="ml-2">dry-run</Badge>}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button variant="primary" onClick={() => title.trim() && create.mutate()} disabled={!title.trim() || create.isPending}>
              <Send size={14} /> Queue
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <Field label="Title" required>
          <input
            data-autofocus
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Run morning trading chain"
            className="input"
          />
        </Field>
        <Field label="Description">
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="The full prompt to send to Claude. Markdown OK."
            rows={5}
            className="input font-mono"
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Skill">
            <select className="input" value={skill} onChange={(e) => setSkill(e.target.value)}>
              <option value="">— from router —</option>
              {skills.data?.items.map((s) => (
                <option key={s.name} value={s.name}>{s.name} · {s.autonomy_level}</option>
              ))}
            </select>
          </Field>
          <Field label="Model">
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="claude-sonnet-4-6"
              className="input"
            />
          </Field>
        </div>
        <div>
          <div className="kicker mb-1.5">Mode</div>
          <div className="grid grid-cols-2 gap-2">
            <ModeOption
              active={mode === 'stream'}
              onClick={() => setMode('stream')}
              title="Interactive (stream)"
              hint="Reply mid-run from the dashboard"
            />
            <ModeOption
              active={mode === 'classic'}
              onClick={() => setMode('classic')}
              title="One-shot (classic)"
              hint="Fire and forget — no back-and-forth"
            />
          </div>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Priority">
            <select className="input" value={priority} onChange={(e) => setPriority(Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </Field>
          <Field label="Quadrant">
            <select className="input" value={quadrant} onChange={(e) => setQuadrant(e.target.value as Quadrant)}>
              <option value="do">Do</option>
              <option value="schedule">Schedule</option>
              <option value="delegate">Delegate</option>
              <option value="archive">Archive</option>
            </select>
          </Field>
          <Field label="Risk">
            <select className="input" value={risk} onChange={(e) => setRisk(e.target.value as Risk)}>
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
            </select>
          </Field>
        </div>
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={requiresApproval} onChange={(e) => setRequiresApproval(e.target.checked)} />
            <span>Require approval before running</span>
          </label>
          <Tooltip label="Adds a `dry-run: true` hint to the prompt — task records but doesn't execute side effects." >
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
              <span>Dry-run</span>
            </label>
          </Tooltip>
        </div>
      </div>
      <style>{`
        .input {
          width: 100%; background: rgb(var(--surface-2)); color: rgb(var(--text));
          border: 1px solid rgb(var(--border)); border-radius: 8px; padding: 8px 10px;
          font-size: 13px; outline: none; transition: border-color 120ms;
        }
        .input:focus { border-color: #4d7cff; }
      `}</style>
    </Sheet>
  );
}

function Field({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <label className="block">
      <div className="kicker mb-1.5">{label}{required && <span className="text-status-red ml-1">*</span>}</div>
      {children}
    </label>
  );
}

function ModeOption({ active, onClick, title, hint }: { active: boolean; onClick: () => void; title: string; hint: string }) {
  return (
    <button
      onClick={onClick}
      type="button"
      className={`text-left rounded-lg border p-3 transition-colors ${
        active ? 'border-accent-blue/60 bg-accent-blue/5 shadow-glow' : 'border-border bg-surface-2/30 hover:border-border-glow'
      }`}
    >
      <div className="text-sm font-medium text-text">{title}</div>
      <div className="text-[11px] text-text-dim mt-0.5">{hint}</div>
    </button>
  );
}
