from __future__ import annotations

"""Routes `dash:<action>:<id?>` inline-button callbacks to dashboard endpoints.

Conventions:
    dash:dec_approve:<decision_id>   POST /api/decisions/<id>/answer "yes"
    dash:dec_snooze:<decision_id>    snooze the notification for 30 minutes
    dash:task_approve:<task_id>      POST /api/tasks/<id>/approve
    dash:task_rerun:<task_id>        POST /api/tasks/<id>/rerun
    dash:task_dismiss:<task_id>      dismiss (snooze the notification 24h)
    dash:inbox_read:<inbox_id>       POST /api/inbox/<id>/read
    dash:dismiss:<id>                snooze the most recent notification 24h
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

import _bootstrap  # noqa: F401
from db import connection
import requests


DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8765")


def _post(path: str, body: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
    try:
        resp = requests.post(DASHBOARD_URL + path, json=body or {}, timeout=5)
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, resp.text
    except Exception as exc:  # noqa: BLE001
        return 0, {"error": str(exc)}


def _snooze(event_type: str, event_key: str, chat_id: str, minutes: int) -> int:
    until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with connection() as conn:
        cur = conn.execute(
            "UPDATE notification_log SET snoozed_until=?"
            " WHERE event_type=? AND event_key=? AND chat_id=?",
            (until, event_type, event_key, chat_id),
        )
        return cur.rowcount


def route(data: str, chat_id: str) -> str:
    """Returns a one-line confirmation suitable for `answerCallbackQuery.text`."""
    if not data.startswith("dash:"):
        return ""
    parts = data.split(":", 2)
    action = parts[1] if len(parts) > 1 else ""
    target_id = parts[2] if len(parts) > 2 else ""

    if action == "dec_approve":
        if not target_id:
            return "No decision id"
        status, _ = _post(f"/api/decisions/{target_id}/answer", {"answer": "yes"})
        return "✓ Decision approved" if status == 200 else f"Failed ({status})"
    if action == "dec_snooze":
        n = _snooze("decision_pending", target_id, chat_id, 30)
        return "Snoozed 30m" if n else "No active notification"
    if action == "task_approve":
        status, _ = _post(f"/api/tasks/{target_id}/approve")
        return "✓ Task approved" if status == 200 else f"Failed ({status})"
    if action == "task_rerun":
        status, _ = _post(f"/api/tasks/{target_id}/rerun")
        return "↻ Re-queued" if status == 200 else f"Failed ({status})"
    if action == "task_dismiss":
        n = _snooze("task_failed", target_id, chat_id, 24 * 60)
        return "Dismissed for 24h" if n else "No active notification"
    if action == "inbox_read":
        status, _ = _post(f"/api/inbox/{target_id}/read")
        return "✓ Marked read" if status == 200 else f"Failed ({status})"
    if action == "schedule_disable":
        # We hand off to PATCH /api/schedules
        try:
            resp = requests.patch(
                f"{DASHBOARD_URL}/api/schedules/{target_id}",
                json={"enabled": False}, timeout=5,
            )
            return "✓ Schedule disabled" if resp.status_code == 200 else f"Failed ({resp.status_code})"
        except Exception as exc:  # noqa: BLE001
            return f"Failed ({exc})"
    if action == "dismiss":
        n = _snooze("any", target_id or "*", chat_id, 24 * 60)
        return "Dismissed" if n else "Nothing to dismiss"
    return f"Unknown action: {action}"
