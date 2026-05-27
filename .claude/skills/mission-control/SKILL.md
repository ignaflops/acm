---
name: mission-control
description: |
  Background dispatcher for the Command Center. Owned by launchd; runs
  every 120s. Materializes due schedules into tasks, claims pending tasks,
  spawns `claude -p` children (classic or stream mode), parses DECISION:
  and INBOX: markers, and writes results back into the DB.
---

# mission-control

Internal skill. Not user-invocable from the Claude chat — driven by launchd.

Components:

- `scripts/heartbeat.py` — launchd entrypoint, 120s cadence
- `scripts/dispatcher.py` — claims pending tasks and runs them
- `scripts/task_tracker.py` — DB helpers (atomic claim, complete, fail)
- `scripts/skill_router.py` — optional Haiku-powered skill picker
- `scripts/session_state_hook.py` — hook target for live-session awareness

PID markers for dispatched `claude -p` children live at
`$CC_INSTALL_DIR/.tmp/mission-control-queue/pids/<pid>`. The emergency-stop
endpoint walks this directory to know which processes are safe to kill.

Per-session follow-up queues live at
`$CC_INSTALL_DIR/.tmp/mission-control-queue/<session_id>.jsonl`. The dispatcher
tails them and injects each line into the stream-mode child's stdin once.
