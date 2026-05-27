from __future__ import annotations

"""Launchd entry. Runs every 120s.

Three duties on each tick:
  1. Materialize due schedules into ops_tasks (under BEGIN IMMEDIATE so two
     concurrent ticks don't double-materialize).
  2. Invoke dispatcher.run_once() to claim + run pending tasks.
  3. Write an `activities` heartbeat row so the dashboard health endpoint
     can detect a stalled dispatcher.

Run standalone with --once for manual testing:
    python heartbeat.py --once
"""

import argparse
import json
import sys
import time
from datetime import datetime
from typing import Optional

import _bootstrap  # noqa: F401
from db import connection, get_state
import cron as cron_mod
import dispatcher


def _materialize_schedules() -> int:
    now = datetime.now()
    now_iso = now.isoformat()
    created = 0
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            rows = conn.execute(
                "SELECT * FROM ops_schedules WHERE enabled=1"
                " AND (next_run_at IS NULL OR next_run_at <= ?)",
                (now_iso,),
            ).fetchall()
            for row in rows:
                cron_expr = row["cron_expression"]
                try:
                    nxt = cron_mod.next_run(cron_expr, now)
                except Exception as exc:  # noqa: BLE001
                    print(f"[heartbeat] bad cron in schedule {row['id']}: {exc}", file=sys.stderr)
                    continue
                if row["next_run_at"] is not None:
                    conn.execute(
                        "INSERT INTO ops_tasks(title, description, assigned_skill, priority,"
                        " quadrant, status, created_at)"
                        " VALUES(?, ?, ?, 3, 'schedule', 'pending', strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                        (
                            row["task_title"] or row["name"],
                            row["task_description"] or f"From schedule '{row['name']}'",
                            row["assigned_skill"],
                        ),
                    )
                    created += 1
                conn.execute(
                    "UPDATE ops_schedules SET next_run_at=?, last_run_at=? WHERE id=?",
                    (nxt.isoformat() if nxt else None,
                     now_iso if row["next_run_at"] is not None else row["last_run_at"],
                     row["id"]),
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return created


def main(once: bool = False) -> int:
    while True:
        started = time.time()
        try:
            created = _materialize_schedules()
        except Exception as exc:  # noqa: BLE001
            print(f"[heartbeat] schedule error: {exc}", file=sys.stderr)
            created = 0
        try:
            summary = dispatcher.run_once()
        except Exception as exc:  # noqa: BLE001
            print(f"[heartbeat] dispatcher error: {exc}", file=sys.stderr)
            summary = {"error": str(exc)}
        elapsed_ms = int((time.time() - started) * 1000)
        try:
            with connection() as conn:
                conn.execute(
                    "INSERT INTO activities(event_type, detail, metadata) VALUES(?, ?, ?)",
                    (
                        "heartbeat",
                        f"materialized={created} {summary}",
                        json.dumps({"materialized": created, "elapsed_ms": elapsed_ms,
                                    **summary}),
                    ),
                )
        except Exception:
            pass
        if once:
            print(json.dumps({"materialized": created, "summary": summary,
                              "elapsed_ms": elapsed_ms}))
            return 0
        time.sleep(int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "120")))


if __name__ == "__main__":
    import os
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    sys.exit(main(once=args.once))
