import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Calendar } from 'lucide-react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { api } from '../../lib/api';

// Python dt.weekday() convention: Mon=0..Sun=6 — must match heartbeat parser.
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MINUTES = [0, 15, 30, 45];

export function ScheduleComposer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [name, setName] = useState('');
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDescription, setTaskDescription] = useState('');
  const [skill, setSkill] = useState('');
  const [hour, setHour] = useState(9);
  const [minute, setMinute] = useState(0);
  const [days, setDays] = useState<number[]>([0, 1, 2, 3, 4]); // Mon-Fri default
  const [enabled, setEnabled] = useState(true);

  const skills = useQuery({ queryKey: ['skills'], queryFn: () => api.skills() });
  const qc = useQueryClient();

  const cron = useMemo(() => {
    const dow = days.length === 7 ? '*' : days.sort((a, b) => a - b).join(',');
    return `${minute} ${hour} * * ${dow}`;
  }, [hour, minute, days]);

  const summary = useMemo(() => {
    if (days.length === 7) return `every day at ${pad(hour)}:${pad(minute)}`;
    if (days.length === 5 && [0, 1, 2, 3, 4].every((d) => days.includes(d))) return `weekdays at ${pad(hour)}:${pad(minute)}`;
    if (days.length === 2 && [5, 6].every((d) => days.includes(d))) return `weekends at ${pad(hour)}:${pad(minute)}`;
    if (days.length === 0) return 'pick at least one day';
    return `${days.sort((a, b) => a - b).map((d) => DAYS[d]).join(', ')} at ${pad(hour)}:${pad(minute)}`;
  }, [days, hour, minute]);

  const create = useMutation({
    mutationFn: () => api.scheduleCreate({
      name: name || taskTitle,
      cron_expression: cron,
      task_title: taskTitle,
      task_description: taskDescription || undefined,
      assigned_skill: skill || undefined,
      enabled: enabled as unknown as any,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['schedules'] });
      onClose();
      setName(''); setTaskTitle(''); setTaskDescription(''); setSkill('');
    },
  });

  const toggleDay = (i: number) => {
    setDays((d) => (d.includes(i) ? d.filter((x) => x !== i) : [...d, i]).slice().sort((a, b) => a - b));
  };

  return (
    <Sheet open={open} onClose={onClose} title="New schedule" subtitle="Recurring task materialised by the dispatcher heartbeat." width="lg"
      footer={
        <div className="flex items-center justify-between">
          <div className="text-[11px] text-text-dim flex items-center gap-2">
            <Calendar size={12} /> <span className="font-mono">{cron}</span>
            <Badge tone="info">{summary}</Badge>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button variant="primary" onClick={() => taskTitle.trim() && days.length > 0 && create.mutate()}
              disabled={!taskTitle.trim() || days.length === 0 || create.isPending}
            >
              Create
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <Field label="Schedule name">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="optional · defaults to task title" className="input" data-autofocus />
        </Field>
        <Field label="Task title" required>
          <input value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} placeholder="e.g. Daily inbox triage" className="input" />
        </Field>
        <Field label="Task description">
          <textarea value={taskDescription} onChange={(e) => setTaskDescription(e.target.value)} rows={3}
            placeholder="The prompt sent to the dispatched session." className="input font-mono" />
        </Field>
        <Field label="Skill">
          <select value={skill} onChange={(e) => setSkill(e.target.value)} className="input">
            <option value="">— router picks —</option>
            {skills.data?.items.map((s) => <option key={s.name} value={s.name}>{s.name} · {s.autonomy_level}</option>)}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Hour">
            <select value={hour} onChange={(e) => setHour(Number(e.target.value))} className="input">
              {Array.from({ length: 24 }, (_, i) => <option key={i} value={i}>{pad(i)}</option>)}
            </select>
          </Field>
          <Field label="Minute">
            <select value={minute} onChange={(e) => setMinute(Number(e.target.value))} className="input">
              {MINUTES.map((m) => <option key={m} value={m}>{pad(m)}</option>)}
            </select>
          </Field>
        </div>
        <div>
          <div className="kicker mb-1.5">Days</div>
          <div className="flex flex-wrap gap-2">
            {DAYS.map((d, i) => {
              const active = days.includes(i);
              return (
                <button
                  key={d}
                  type="button"
                  onClick={() => toggleDay(i)}
                  className={`h-9 w-12 rounded-lg border text-xs font-medium transition-colors ${
                    active ? 'bg-accent-blue/15 border-accent-blue/60 text-text shadow-glow' : 'bg-surface-2 border-border text-text-dim hover:text-text'
                  }`}
                >
                  {d}
                </button>
              );
            })}
            <div className="ml-2 flex items-center gap-1">
              <Button size="sm" variant="ghost" onClick={() => setDays([0, 1, 2, 3, 4, 5, 6])}>Every day</Button>
              <Button size="sm" variant="ghost" onClick={() => setDays([0, 1, 2, 3, 4])}>Weekdays</Button>
              <Button size="sm" variant="ghost" onClick={() => setDays([5, 6])}>Weekends</Button>
            </div>
          </div>
        </div>
        <label className="inline-flex items-center gap-2 text-sm">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          Enabled
        </label>
      </div>
      <style>{`
        .input { width: 100%; background: rgb(var(--surface-2)); color: rgb(var(--text));
          border: 1px solid rgb(var(--border)); border-radius: 8px; padding: 8px 10px;
          font-size: 13px; outline: none; transition: border-color 120ms; }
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

function pad(n: number) { return n.toString().padStart(2, '0'); }
