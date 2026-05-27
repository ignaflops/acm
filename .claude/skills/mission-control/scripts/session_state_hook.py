from __future__ import annotations

"""Hook target for live-session awareness.

Wire into ~/.claude/settings.json as a SessionStart / PreToolUse / Stop hook:

    {"matcher": "*", "hooks": [
      {"type": "command", "command": "<install>/.venv/bin/python <install>/.claude/skills/mission-control/scripts/session_state_hook.py"}
    ]}

Stdin is a JSON payload from Claude Code carrying `session_id`, `hook_event_name`
and `tool_name` (when applicable). We translate the event into a state string
and upsert into `live_session_state`.
"""

import json
import sys
from datetime import datetime, timezone

import _bootstrap  # noqa: F401
from db import connection


STATE_BY_EVENT = {
    "SessionStart": "starting",
    "UserPromptSubmit": "thinking",
    "PreToolUse": "tool_running",
    "PostToolUse": "tool_done",
    "Stop": "idle",
    "SubagentStop": "idle",
    "Notification": "needs_input",
}


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        return 0
    session_id = payload.get("session_id") or payload.get("sessionId")
    if not session_id:
        return 0
    event = payload.get("hook_event_name") or payload.get("event")
    state = STATE_BY_EVENT.get(event, "active")
    tool = payload.get("tool_name") or payload.get("toolName")
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with connection() as conn:
        conn.execute(
            "INSERT INTO live_session_state(session_id, state, current_tool, updated_at)"
            " VALUES(?, ?, ?, ?)"
            " ON CONFLICT(session_id) DO UPDATE SET state=excluded.state,"
            " current_tool=excluded.current_tool, updated_at=excluded.updated_at",
            (session_id, state, tool, now_iso),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
