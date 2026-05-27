/**
 * Typed fetch wrappers for the Command Center backend.
 * Mirrors every response shape from scripts/server.py.
 */

const API_BASE = '';

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(API_BASE + path, {
    headers: { 'content-type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!resp.ok) {
    let detail = '';
    try {
      const body = await resp.json();
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body);
    } catch {
      detail = await resp.text();
    }
    throw new Error(`${resp.status} ${resp.statusText} — ${detail}`);
  }
  if (resp.status === 204) return undefined as unknown as T;
  return (await resp.json()) as T;
}

// ---------- types ----------

export type RangeParam = 'today' | '7d' | '30d';

export interface HealthResp { ok: boolean; uptime_seconds: number; }

export interface SystemHealth {
  uptime_seconds: number;
  memory_mb: number;
  last_otel_received_age_seconds: number | null;
  last_sync_tick_age_seconds: number | null;
  last_heartbeat_tick_age_seconds: number | null;
  last_notifier_tick_age_seconds: number | null;
  dispatcher_daemon_age_seconds: number | null;
  tz: string | null;
  otel: { accepted_logs: number; dropped_logs: number; accepted_metrics: number; dropped_metrics: number; };
}

export interface SummaryResp { today: { sessions: number; tokens: number; tools: number; errors: number; }; }

export interface Issue {
  type: 'decision_pending' | 'task_failed' | 'dispatcher_stale' | 'loop_detected';
  id?: number;
  title?: string;
  detail?: string;
  created_at?: string;
}
export interface AttentionResp { issues: Issue[]; count: number; }

export interface Session {
  session_id: string;
  source: string | null;
  cwd: string | null;
  git_branch: string | null;
  model: string | null;
  started_at: string | null;
  ended_at: string | null;
  total_tokens: number | null;
  effective_tokens: number | null;
  error_count: number | null;
  cost_usd: number | null;
  duration_ms: number | null;
  title: string | null;
}
export interface SessionsResp { total: number; limit: number; offset: number; items: Session[]; }

export interface SessionDetailsResp {
  session: Session | null;
  tools: Array<{ tool_use_id: string; tool_name: string; ts: string; duration_ms: number | null; error: number; }>;
  otel: Array<Record<string, unknown>>;
}

export interface LiveSession {
  session_id: string;
  cwd: string | null;
  git_branch: string | null;
  model: string | null;
  started_at: string | null;
  total_tokens: number;
  title: string | null;
  state: string | null;
  current_tool: string | null;
  live_updated_at: string | null;
}
export interface LiveSessionsResp { items: LiveSession[]; }

export interface UsageDaily { date: string; model: string; source: string; input_tokens: number; output_tokens: number; cache_read_tokens: number; cache_create_tokens: number; }
export interface UsageResp {
  range: RangeParam;
  daily: UsageDaily[];
  by_model: Array<{ model: string; input_tokens: number; output_tokens: number; cache_read_tokens: number; cache_create_tokens: number; }>;
  totals: { input_tokens: number; output_tokens: number; cache_read_tokens: number; cache_create_tokens: number; };
}

export interface CacheResp {
  range: RangeParam;
  hit_rate: number | null;
  daily: Array<{ date: string; input_tokens: number; cache_read_tokens: number; cache_create_tokens: number; hit_rate: number | null; }>;
  total_billable_tokens: number;
  low_sample: boolean;
  target: number;
}

export interface OutcomesResp {
  range: RangeParam;
  daily: Array<{ day: string; errored: number; rate_limited: number; truncated: number; unfinished: number; ok: number; }>;
}

export interface ToolLatencyItem {
  tool_name: string;
  calls: number;
  errors: number;
  error_rate: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  max_ms: number | null;
}
export interface ToolLatencyResp { range: RangeParam; items: ToolLatencyItem[]; }

export interface HooksActivityResp {
  range: RangeParam;
  daily_fires: Array<{ day: string; event_name: string; c: number }>;
  paired_durations_count: number;
  p50_ms: number | null;
  p95_ms: number | null;
  max_ms: number | null;
}

export interface ProjectBreakdownResp {
  range: RangeParam;
  items: Array<{ cwd: string; sessions: number; effective_tokens: number; total_tokens: number; tools: number; share: number; }>;
}

export interface AgentFanoutResp {
  range: RangeParam;
  items: Array<{ session_id: string; agent_calls: number; title: string | null }>;
}

export interface EditDecisionsItem {
  tool_name: string;
  accept: number;
  reject: number;
  auto: number;
  other: number;
  total: number;
  accept_rate: number | null;
  low_sample: boolean;
}
export interface EditDecisionsResp { range: RangeParam; items: EditDecisionsItem[]; }

export interface ProductivityResp {
  range: RangeParam;
  totals: { commits: number; pull_requests: number; lines_of_code: number };
  daily: Array<{ day: string; metric_name: string; v: number }>;
}

export interface PressureResp {
  range: RangeParam;
  retry_threshold: number;
  retry_exhaustion_count: number;
  compaction_count: number;
  recent_api_errors: Array<{ received_at: string; status_code: number | null; attempt_count: number | null; error_message: string | null; model: string | null; }>;
}

export interface McpServer {
  server: string;
  calls: number;
  errors: number;
  avg_ms: number | null;
  p95_ms: number | null;
  tool_count?: number | null;
  total_tokens?: number | null;
  source?: 'otel' | 'jsonl';
}
export interface McpIndexResp { range: RangeParam; items: McpServer[]; }

export interface McpToolDetail {
  tool: string;
  calls: number;
  errors: number;
  error_rate: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  max_ms: number | null;
}
export interface McpToolsResp { server: string; range: RangeParam; tools: McpToolDetail[]; }

export interface Skill {
  name: string;
  environment: string;
  description: string;
  path: string;
  autonomy_level: 'auto' | 'review' | 'manual';
  user_invocable: number;
  script_codified: number;
}
export interface SkillsResp { items: Skill[]; }

export interface Decision {
  id: number;
  task_id: number | null;
  session_id: string | null;
  prompt: string;
  answer: string | null;
  status: 'pending' | 'answered';
  created_at: string;
  answered_at: string | null;
}
export interface DecisionsResp { items: Decision[]; }

export interface InboxItem {
  id: number;
  task_id: number | null;
  session_id: string | null;
  direction: 'agent_to_user' | 'user_to_agent';
  body: string;
  read: number;
  created_at: string;
}
export interface InboxResp { items: InboxItem[]; }

export interface Task {
  id: number;
  title: string;
  description: string | null;
  status: 'pending' | 'awaiting_approval' | 'running' | 'done' | 'failed' | 'cancelled';
  priority: number;
  assigned_skill: string | null;
  model: string | null;
  execution_mode: 'classic' | 'stream';
  scheduled_for: string | null;
  requires_approval: number;
  risk_level: string;
  dry_run: number;
  quadrant: string | null;
  approved_at: string | null;
  session_id: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  cost_usd: number | null;
  output_summary: string | null;
  error_message: string | null;
  consecutive_failures: number;
  created_at: string;
}
export interface TasksResp { items: Task[]; }

export interface Schedule {
  id: number;
  name: string;
  cron_expression: string;
  task_title: string;
  task_description: string | null;
  assigned_skill: string | null;
  enabled: number;
  next_run_at: string | null;
  last_run_at: string | null;
  created_at: string;
}
export interface SchedulesResp { items: Schedule[]; }

// ---------- endpoints ----------

export const api = {
  health: () => http<HealthResp>('/api/health'),
  systemHealth: () => http<SystemHealth>('/api/system/health'),
  systemState: () => http<{ state: Array<{ key: string; value: string; updated_at: string }> }>('/api/system/state'),
  emergencyStop: () => http<{ stopped: boolean; processes_killed: number; killed_pids: number[]; interactive_spared: number; stale_pids_cleared: number; }>('/api/system/emergency-stop', { method: 'POST' }),
  emergencyResume: () => http<{ resumed: boolean }>('/api/system/emergency-resume', { method: 'POST' }),
  attention: () => http<AttentionResp>('/api/attention'),
  summary: () => http<SummaryResp>('/api/summary'),
  sync: () => http<{ files_processed: number; files_skipped: number; sessions_upserted: number; soft_errors: number; }>('/api/sync', { method: 'POST' }),

  sessions: (params: { range?: RangeParam; source?: string; model?: string; search?: string; limit?: number; offset?: number; } = {}) =>
    http<SessionsResp>('/api/sessions?' + new URLSearchParams(stripUndef(params as any)).toString()),
  sessionDetails: (id: string) => http<SessionDetailsResp>(`/api/sessions/${id}/details`),
  sessionsLive: () => http<LiveSessionsResp>('/api/sessions/live'),
  sessionLiveState: (id: string) => http<{ state: { session_id: string; state: string | null; current_tool: string | null; updated_at: string } | null }>(`/api/sessions/live/${id}/state`),
  sessionLiveMessage: (id: string, text: string) => http<{ queued: boolean }>(`/api/sessions/live/${id}/message`, { method: 'POST', body: JSON.stringify({ text }) }),

  usage: (range: RangeParam = '7d') => http<UsageResp>(`/api/usage?range=${range}`),
  usageCache: (range: RangeParam = '7d') => http<CacheResp>(`/api/usage/cache?range=${range}`),
  outcomes: (range: RangeParam = '7d') => http<OutcomesResp>(`/api/sessions/outcomes?range=${range}`),
  toolsLatency: (range: RangeParam = '7d') => http<ToolLatencyResp>(`/api/tools/latency?range=${range}`),
  hooks: (range: RangeParam = '7d') => http<HooksActivityResp>(`/api/hooks/activity?range=${range}`),
  byProject: (range: RangeParam = '7d') => http<ProjectBreakdownResp>(`/api/sessions/by-project?range=${range}`),
  agentFanout: (range: RangeParam = '7d') => http<AgentFanoutResp>(`/api/tools/agent-fanout?range=${range}`),
  editDecisions: (range: RangeParam = '7d') => http<EditDecisionsResp>(`/api/tools/edit-decisions?range=${range}`),
  productivity: (range: RangeParam = '7d') => http<ProductivityResp>(`/api/activity/productivity?range=${range}`),
  pressure: (range: RangeParam = '7d') => http<PressureResp>(`/api/system/pressure?range=${range}`),

  mcp: (range: RangeParam = '7d') => http<McpIndexResp>(`/api/mcp?range=${range}`),
  mcpTools: (server: string, range: RangeParam = '7d') => http<McpToolsResp>(`/api/mcp/${encodeURIComponent(server)}/tools?range=${range}`),
  mcpSync: () => http<{ synced: number; servers: string[] }>('/api/mcp/sync', { method: 'POST' }),

  skills: (env?: string) => http<SkillsResp>('/api/skills' + (env ? `?environment=${env}` : '')),
  skillsSync: () => http<{ synced: number }>('/api/skills/sync', { method: 'POST' }),
  skillsAutonomy: (name: string, autonomy_level: 'auto' | 'review' | 'manual') =>
    http<{ updated: boolean }>(`/api/skills/${encodeURIComponent(name)}/autonomy`, { method: 'PATCH', body: JSON.stringify({ autonomy_level }) }),

  decisions: (status?: 'pending' | 'answered') => http<DecisionsResp>(`/api/decisions${status ? `?status=${status}` : ''}`),
  decisionAnswer: (id: number, answer: string) => http<{ answered: boolean }>(`/api/decisions/${id}/answer`, { method: 'POST', body: JSON.stringify({ answer }) }),

  inbox: () => http<InboxResp>('/api/inbox?unread=1'),
  inboxRead: (id: number) => http<{ read: boolean }>(`/api/inbox/${id}/read`, { method: 'POST' }),
  inboxReply: (id: number, body: string) => http<{ replied: boolean }>(`/api/inbox/${id}/reply`, { method: 'POST', body: JSON.stringify({ body }) }),

  tasks: (params: { status?: string; quadrant?: string; limit?: number } = {}) =>
    http<TasksResp>('/api/tasks?' + new URLSearchParams(stripUndef(params as any)).toString()),
  taskCreate: (body: Partial<Task> & { title: string; execution_mode?: 'classic' | 'stream' }) =>
    http<{ id: number; status: string }>('/api/tasks', { method: 'POST', body: JSON.stringify(body) }),
  taskUpdate: (id: number, body: Partial<Task>) =>
    http<{ updated: boolean }>(`/api/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  taskDelete: (id: number) => http<{ deleted: number }>(`/api/tasks/${id}`, { method: 'DELETE' }),
  taskApprove: (id: number) => http<{ approved: boolean }>(`/api/tasks/${id}/approve`, { method: 'POST' }),
  taskRerun: (id: number) => http<{ rerun: boolean; task_id: number }>(`/api/tasks/${id}/rerun`, { method: 'POST' }),
  dispatcherTrigger: () => http<{ triggered: boolean; pid: number }>('/api/dispatcher/trigger', { method: 'POST' }),

  schedules: () => http<SchedulesResp>('/api/schedules'),
  scheduleCreate: (body: Partial<Schedule> & { name: string; cron_expression: string; task_title: string; enabled?: boolean }) =>
    http<{ id: number; next_run_at: string | null }>('/api/schedules', { method: 'POST', body: JSON.stringify(body) }),
  scheduleUpdate: (id: number, body: Partial<Schedule>) =>
    http<{ updated: boolean }>(`/api/schedules/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  scheduleDelete: (id: number) => http<{ deleted: number }>(`/api/schedules/${id}`, { method: 'DELETE' }),
  scheduleRuns: (id: number, limit = 10) => http<{ items: Array<Pick<Task, 'id' | 'title' | 'status' | 'started_at' | 'completed_at' | 'duration_ms' | 'error_message'>> }>(`/api/schedules/${id}/runs?limit=${limit}`),
};

function stripUndef(obj: Record<string, unknown>): Record<string, string> {
  const out: Record<string, string> = {};
  Object.entries(obj).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') out[k] = String(v);
  });
  return out;
}
