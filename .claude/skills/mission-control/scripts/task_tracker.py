from __future__ import annotations

"""DB helpers for the dispatcher. Atomic claim, complete, fail."""

import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import _bootstrap  # noqa: F401
from db import connection


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def list_pending(limit: int = 10) -> List[Dict[str, Any]]:
    with connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT * FROM ops_tasks WHERE status='pending'"
            " ORDER BY priority ASC, id ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def claim_pending(task_id: int) -> Optional[Dict[str, Any]]:
    """Atomically flip a pending task to running. Returns the row or None."""
    with connection() as conn:
        cur = conn.execute(
            "UPDATE ops_tasks SET status='running', started_at=?"
            " WHERE id=? AND status='pending'",
            (_now_iso(), task_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM ops_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None


def update_task(task_id: int, **fields: Any) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    args = list(fields.values()) + [task_id]
    with connection() as conn:
        conn.execute(f"UPDATE ops_tasks SET {sets} WHERE id=?", args)


def attach_session_id(task_id: int, session_id: str) -> None:
    update_task(task_id, session_id=session_id)


def complete_task(task_id: int, *, output_summary: Optional[str] = None,
                  cost_usd: Optional[float] = None,
                  duration_ms: Optional[int] = None) -> None:
    update_task(
        task_id,
        status="done",
        output_summary=output_summary,
        cost_usd=cost_usd,
        duration_ms=duration_ms,
        completed_at=_now_iso(),
        consecutive_failures=0,
    )


def fail_task(task_id: int, *, error_message: str,
              duration_ms: Optional[int] = None,
              cost_usd: Optional[float] = None) -> None:
    with connection() as conn:
        row = conn.execute(
            "SELECT consecutive_failures FROM ops_tasks WHERE id=?",
            (task_id,),
        ).fetchone()
        fails = (row["consecutive_failures"] if row else 0) + 1
        conn.execute(
            "UPDATE ops_tasks SET status='failed', error_message=?, completed_at=?,"
            " duration_ms=?, cost_usd=?, consecutive_failures=? WHERE id=?",
            (error_message[:4000], _now_iso(), duration_ms, cost_usd, fails, task_id),
        )


def create_task(*, title: str, description: Optional[str] = None,
                priority: int = 3, assigned_skill: Optional[str] = None,
                scheduled_for: Optional[str] = None, model: Optional[str] = None,
                execution_mode: str = "classic", quadrant: Optional[str] = None) -> int:
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO ops_tasks(title, description, priority, assigned_skill,"
            " scheduled_for, model, execution_mode, quadrant)"
            " VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            (title, description, priority, assigned_skill, scheduled_for, model,
             execution_mode, quadrant),
        )
        return cur.lastrowid
