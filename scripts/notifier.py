from __future__ import annotations

"""Outbound Telegram notifications.

`tick()` is called once every 30s by the server lifespan loop. Each tick:
  - Pending decisions     → "❓ Decision waiting"      + ✓ Approve / Snooze 30m
  - Awaiting approval     → "🟡 Approval needed"       + ✓ Approve / Dismiss
  - Recently-failed tasks → "⚠️ Task failed"           + ↻ Re-run  / Dismiss
  - Overdue schedules     → "⏰ Schedule overdue"      + Disable   / Dismiss
  - Unread inbox          → "📨 Inbox"                 + ✓ Mark read / Dismiss

Plain text only — no parse_mode. Dedupe via the `notification_log` UNIQUE index.
A snoozed row re-fires once snoozed_until elapses.
"""

import os
import sys
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connection  # noqa: E402

# Lazy-import telegram_send so users without the bridge installed don't pay
# the cost.
_telegram_send_mod = None


def _send_mod():
    global _telegram_send_mod
    if _telegram_send_mod is None:
        telegram_scripts = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "telegram" / "scripts"
        # Try install-dir path too
        if not telegram_scripts.exists():
            install_dir = Path(os.environ.get("CC_INSTALL_DIR", "")).expanduser()
            telegram_scripts = install_dir / ".claude" / "skills" / "telegram" / "scripts"
        if telegram_scripts.exists():
            sys.path.insert(0, str(telegram_scripts))
        import importlib
        _telegram_send_mod = importlib.import_module("telegram_send")
    return _telegram_send_mod


def _enabled() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_DASH_CHAT_ID"))


def _chat_id() -> str:
    return os.environ.get("TELEGRAM_DASH_CHAT_ID", "")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _already_notified(conn: sqlite3.Connection, event_type: str, event_key: str, chat_id: str) -> bool:
    row = conn.execute(
        "SELECT snoozed_until FROM notification_log"
        " WHERE event_type=? AND event_key=? AND chat_id=?",
        (event_type, event_key, chat_id),
    ).fetchone()
    if row is None:
        return False
    snoozed = row["snoozed_until"]
    if not snoozed:
        return True  # already sent and not snoozed → don't re-fire
    return snoozed > _now_iso()


def _mark_notified(conn: sqlite3.Connection, event_type: str, event_key: str,
                   chat_id: str, message_id: Optional[int]) -> None:
    conn.execute(
        "INSERT INTO notification_log(event_type, event_key, chat_id, telegram_message_id)"
        " VALUES(?, ?, ?, ?)"
        " ON CONFLICT(event_type, event_key, chat_id) DO UPDATE SET"
        " sent_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),"
        " snoozed_until=NULL,"
        " telegram_message_id=excluded.telegram_message_id",
        (event_type, event_key, chat_id, message_id),
    )


def _send_with_dedup(conn: sqlite3.Connection, event_type: str, event_key: str,
                     text: str, buttons: List[List[Tuple[str, str]]]) -> None:
    chat = _chat_id()
    if _already_notified(conn, event_type, event_key, chat):
        return
    resp = _send_mod().send_message(text, buttons=buttons)
    if not resp.get("ok"):
        print(f"[notifier] send failed for {event_type}:{event_key}: {resp.get('description') or resp.get('error')}", file=sys.stderr)
        return
    msg_id = (resp.get("result") or {}).get("message_id")
    _mark_notified(conn, event_type, event_key, chat, int(msg_id) if isinstance(msg_id, int) else None)


# ---------------------------------------------------------------------------
# Builders for each notification type
# ---------------------------------------------------------------------------

def _decision_pending(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, prompt FROM ops_decisions WHERE status='pending'"
        " ORDER BY created_at ASC LIMIT 10"
    ).fetchall()
    for row in rows:
        body = f"❓ Decision waiting\n\n{(row['prompt'] or '')[:600]}"
        buttons = [[("✓ Approve", f"dash:dec_approve:{row['id']}"),
                    ("Snooze 30m", f"dash:dec_snooze:{row['id']}")]]
        _send_with_dedup(conn, "decision_pending", str(row["id"]), body, buttons)


def _approval_needed(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, title, description FROM ops_tasks WHERE status='awaiting_approval'"
        " ORDER BY id ASC LIMIT 10"
    ).fetchall()
    for row in rows:
        body = f"🟡 Approval needed\n\n{row['title']}\n{(row['description'] or '')[:400]}"
        buttons = [[("✓ Approve", f"dash:task_approve:{row['id']}"),
                    ("Dismiss", f"dash:task_dismiss:{row['id']}")]]
        _send_with_dedup(conn, "task_approval", str(row["id"]), body, buttons)


def _task_failed(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, title, error_message FROM ops_tasks WHERE status='failed'"
        " AND completed_at >= datetime('now','-1 day')"
        " ORDER BY id DESC LIMIT 10"
    ).fetchall()
    for row in rows:
        body = f"⚠️ Task failed\n\n{row['title']}\n\n{(row['error_message'] or '')[:600]}"
        buttons = [[("↻ Re-run", f"dash:task_rerun:{row['id']}"),
                    ("Dismiss", f"dash:task_dismiss:{row['id']}")]]
        _send_with_dedup(conn, "task_failed", str(row["id"]), body, buttons)


def _schedule_overdue(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, name, next_run_at FROM ops_schedules"
        " WHERE enabled=1 AND next_run_at IS NOT NULL"
        " AND next_run_at < datetime('now','-5 minutes')"
    ).fetchall()
    for row in rows:
        body = f"⏰ Schedule overdue\n\n{row['name']} was due {row['next_run_at']}.\nDispatcher may be stalled."
        buttons = [[("Disable schedule", f"dash:schedule_disable:{row['id']}"),
                    ("Dismiss", f"dash:dismiss:{row['id']}")]]
        _send_with_dedup(conn, "schedule_overdue", str(row["id"]), body, buttons)


def _inbox_unread(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT id, body FROM ops_inbox WHERE read=0 AND direction='agent_to_user'"
        " AND created_at >= datetime('now','-3 days') ORDER BY id DESC LIMIT 10"
    ).fetchall()
    for row in rows:
        body = f"📨 Inbox\n\n{(row['body'] or '')[:600]}"
        buttons = [[("✓ Mark read", f"dash:inbox_read:{row['id']}"),
                    ("Dismiss", f"dash:dismiss:{row['id']}")]]
        _send_with_dedup(conn, "inbox_unread", str(row["id"]), body, buttons)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def tick() -> None:
    if not _enabled():
        return
    with connection() as conn:
        for fn in (_decision_pending, _approval_needed, _task_failed, _schedule_overdue, _inbox_unread):
            try:
                fn(conn)
            except Exception as exc:  # noqa: BLE001
                print(f"[notifier] {fn.__name__} error: {exc}", file=sys.stderr)


if __name__ == "__main__":
    tick()
    print("notifier tick complete")
