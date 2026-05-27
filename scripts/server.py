from __future__ import annotations

"""Command Center FastAPI server.

Single process. Serves:
  - /v1/logs and /v1/metrics      OTLP/HTTP JSON ingest, always 200
  - /api/*                        REST surface used by the React UI
  - /                             static React bundle from ui/dist

Background lifespan loops:
  - sync_loop      (re-walk ~/.claude/projects every 120s)
  - heartbeat_loop (schedule materialiser + dispatcher tick — M6)
  - notifier_loop  (Telegram outbound — M10)
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid as uuid_lib
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connection, init_schema, install_dir, get_state, set_state  # noqa: E402
from otlp import parse_logs, parse_metrics, to_event_row  # noqa: E402
import sync_sessions  # noqa: E402
import cron as cron_mod  # noqa: E402


# ---------------------------------------------------------------------------
# Logging + counters
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=os.environ.get("CC_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("cc.server")

SERVER_STARTED_AT = time.time()
DROPPED_OTEL_LOGS = 0
DROPPED_OTEL_METRICS = 0
ACCEPTED_OTEL_LOGS = 0
ACCEPTED_OTEL_METRICS = 0
LAST_OTEL_RECEIVED_AT: Optional[float] = None
LAST_SYNC_TICK_AT: Optional[float] = None
LAST_HEARTBEAT_TICK_AT: Optional[float] = None
LAST_NOTIFIER_TICK_AT: Optional[float] = None

SYNC_INTERVAL_SECONDS = int(os.environ.get("CC_SYNC_INTERVAL_SECONDS", "120"))
HEARTBEAT_INTERVAL_SECONDS = int(os.environ.get("CC_HEARTBEAT_INTERVAL_SECONDS", "120"))
NOTIFIER_INTERVAL_SECONDS = int(os.environ.get("CC_NOTIFIER_INTERVAL_SECONDS", "30"))

INSTALL_DIR = install_dir()
QUEUE_DIR = INSTALL_DIR / ".tmp" / "mission-control-queue"
QUEUE_PIDS_DIR = QUEUE_DIR / "pids"

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


# ---------------------------------------------------------------------------
# Background loops
# ---------------------------------------------------------------------------

async def _sync_loop() -> None:
    global LAST_SYNC_TICK_AT
    while True:
        try:
            summary = await asyncio.to_thread(sync_sessions.run_sync, False)
            LAST_SYNC_TICK_AT = time.time()
            with connection() as conn:
                conn.execute(
                    "INSERT INTO activities(event_type, detail, metadata) VALUES(?, ?, ?)",
                    ("sync_loop_heartbeat", "ok", json.dumps(summary)),
                )
        except Exception as exc:  # noqa: BLE001
            log.exception("sync loop error: %s", exc)
        await asyncio.sleep(SYNC_INTERVAL_SECONDS)


async def _heartbeat_loop() -> None:
    """Wakes the dispatcher heartbeat in-process when launchd isn't used.

    The launchd plist runs the dispatcher heartbeat externally on most installs.
    For laptops without launchd loaded (eg. development) the in-process loop
    keeps the schedule materializer ticking. It's safe to run both — the
    heartbeat itself is idempotent.
    """
    global LAST_HEARTBEAT_TICK_AT
    while True:
        try:
            await asyncio.to_thread(_heartbeat_tick)
            LAST_HEARTBEAT_TICK_AT = time.time()
        except Exception as exc:  # noqa: BLE001
            log.exception("heartbeat loop error: %s", exc)
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)


def _heartbeat_tick() -> None:
    """Materialize any due schedules into ops_tasks. Dispatcher proper runs M6."""
    now = datetime.now(timezone.utc).isoformat()
    with connection() as conn:
        # BEGIN IMMEDIATE so multiple ticks don't double-materialize.
        conn.execute("BEGIN IMMEDIATE")
        try:
            due = conn.execute(
                "SELECT * FROM ops_schedules WHERE enabled=1 "
                "AND (next_run_at IS NULL OR next_run_at <= ?) ",
                (now,),
            ).fetchall()
            for row in due:
                cron_expr = row["cron_expression"]
                try:
                    nxt = cron_mod.next_run(cron_expr, datetime.now())
                except Exception as exc:  # noqa: BLE001
                    log.warning("bad cron in schedule %s: %s", row["id"], exc)
                    continue
                # Only materialize if next_run_at was already due (or NULL on creation).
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
                next_at = nxt.isoformat() if nxt else None
                conn.execute(
                    "UPDATE ops_schedules SET next_run_at=?, last_run_at=? WHERE id=?",
                    (next_at, now if row["next_run_at"] is not None else row["last_run_at"], row["id"]),
                )
            conn.execute(
                "INSERT INTO activities(event_type, detail) VALUES(?, ?)",
                ("heartbeat", f"due={len(due)}"),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


async def _notifier_loop() -> None:
    """Wraps scripts/notifier.py. Stays silent if Telegram is not configured."""
    global LAST_NOTIFIER_TICK_AT
    try:
        import notifier as _notifier_mod  # noqa: WPS433
    except Exception as exc:  # noqa: BLE001
        log.info("notifier disabled: %s", exc)
        return
    while True:
        try:
            await asyncio.to_thread(_notifier_mod.tick)
            LAST_NOTIFIER_TICK_AT = time.time()
            with connection() as conn:
                conn.execute(
                    "INSERT INTO activities(event_type, detail) VALUES(?, ?)",
                    ("notifier_heartbeat", "ok"),
                )
        except Exception as exc:  # noqa: BLE001
            log.exception("notifier loop error: %s", exc)
        await asyncio.sleep(NOTIFIER_INTERVAL_SECONDS)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_schema()
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    QUEUE_PIDS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        await asyncio.to_thread(sync_sessions.run_sync, False)
    except Exception as exc:  # noqa: BLE001
        log.warning("boot sync failed: %s", exc)
    tasks = [
        asyncio.create_task(_sync_loop(), name="cc-sync-loop"),
        asyncio.create_task(_heartbeat_loop(), name="cc-heartbeat-loop"),
        asyncio.create_task(_notifier_loop(), name="cc-notifier-loop"),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t


app = FastAPI(title="Command Center", lifespan=_lifespan)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _range_clause(range_param: str, ts_col: str = "started_at") -> Tuple[str, Tuple[Any, ...]]:
    """Returns ('WHERE …', params) for the given range.

    Always uses local-time day bucketing.
    """
    if range_param == "today":
        return (f"DATE({ts_col}, 'localtime') = DATE('now','localtime')", ())
    if range_param == "30d":
        return (f"DATE({ts_col}, 'localtime') >= DATE('now','localtime','-29 day')", ())
    return (f"DATE({ts_col}, 'localtime') >= DATE('now','localtime','-6 day')", ())  # default 7d


def _valid_range(r: str) -> str:
    return r if r in ("today", "7d", "30d") else "7d"


def _row_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def _rows(cur) -> List[Dict[str, Any]]:
    return [dict(r) for r in cur]


def _percentile(values: List[float], pct: float) -> Optional[float]:
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * pct / 100
    f = int(k)
    c = min(f + 1, len(values) - 1)
    if f == c:
        return float(values[f])
    return float(values[f] + (values[c] - values[f]) * (k - f))


def _validate_session_id(sid: str) -> None:
    if not UUID_RE.match(sid):
        raise HTTPException(status_code=400, detail="invalid session id (must be UUID)")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: int = 3
    quadrant: Optional[str] = None
    requires_approval: bool = False
    risk_level: str = "low"
    dry_run: bool = False
    model: Optional[str] = None
    execution_mode: str = "stream"
    assigned_skill: Optional[str] = None
    scheduled_for: Optional[str] = None

    @field_validator("execution_mode")
    @classmethod
    def _check_mode(cls, v: str) -> str:
        if v not in ("classic", "stream"):
            raise ValueError("execution_mode must be 'classic' or 'stream'")
        return v


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    quadrant: Optional[str] = None
    requires_approval: Optional[bool] = None
    risk_level: Optional[str] = None
    dry_run: Optional[bool] = None
    model: Optional[str] = None
    execution_mode: Optional[str] = None
    assigned_skill: Optional[str] = None
    scheduled_for: Optional[str] = None


VALID_STATUS_TRANSITIONS = {
    "pending": {"awaiting_approval", "running", "cancelled", "failed"},
    "awaiting_approval": {"pending", "running", "cancelled", "failed"},
    "running": {"done", "failed", "cancelled"},
    "failed": {"pending"},
    "done": set(),
    "cancelled": set(),
}


class ScheduleCreate(BaseModel):
    name: str
    cron_expression: str
    task_title: str
    task_description: Optional[str] = None
    assigned_skill: Optional[str] = None
    enabled: bool = True

    @field_validator("cron_expression")
    @classmethod
    def _check_cron(cls, v: str) -> str:
        cron_mod.parse_cron(v)
        return v


class ScheduleUpdate(BaseModel):
    name: Optional[str] = None
    cron_expression: Optional[str] = None
    task_title: Optional[str] = None
    task_description: Optional[str] = None
    assigned_skill: Optional[str] = None
    enabled: Optional[bool] = None

    @field_validator("cron_expression")
    @classmethod
    def _check_cron(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            cron_mod.parse_cron(v)
        return v


class DecisionCreate(BaseModel):
    task_id: Optional[int] = None
    session_id: Optional[str] = None
    prompt: str


class DecisionAnswer(BaseModel):
    answer: str


class InboxCreate(BaseModel):
    task_id: Optional[int] = None
    session_id: Optional[str] = None
    body: str
    direction: str = "agent_to_user"


class InboxReply(BaseModel):
    body: str


class AutonomyUpdate(BaseModel):
    autonomy_level: str

    @field_validator("autonomy_level")
    @classmethod
    def _check_autonomy(cls, v: str) -> str:
        if v not in ("auto", "review", "manual"):
            raise ValueError("autonomy_level must be 'auto', 'review' or 'manual'")
        return v


class NlScheduleParse(BaseModel):
    text: str


# ---------------------------------------------------------------------------
# OTLP ingest
# ---------------------------------------------------------------------------

LOG_INSERT_COLS = ("event_name", "session_id", "prompt_id", "timestamp", "model",
                   "tool_name", "tool_success", "tool_duration_ms", "tool_error",
                   "cost_usd", "api_duration_ms", "input_tokens", "output_tokens",
                   "cache_read_tokens", "cache_create_tokens", "speed", "error_message",
                   "status_code", "attempt_count", "skill_name", "skill_source",
                   "prompt_length", "decision", "decision_source", "request_id",
                   "tool_result_size_bytes", "mcp_server_scope", "plugin_name",
                   "plugin_version", "marketplace_name", "install_trigger",
                   "mcp_server_name", "mcp_tool_name")


@app.post("/v1/logs")
async def ingest_logs(request: Request) -> Response:
    global DROPPED_OTEL_LOGS, ACCEPTED_OTEL_LOGS, LAST_OTEL_RECEIVED_AT
    try:
        body = await request.body()
        payload = json.loads(body) if body else {}
    except Exception as exc:  # noqa: BLE001
        log.warning("v1/logs: malformed body (%s)", exc)
        DROPPED_OTEL_LOGS += 1
        return JSONResponse({"accepted": 0, "dropped": 1}, status_code=200)

    rows = parse_logs(payload) if isinstance(payload, dict) else []
    accepted = 0
    dropped = 0
    placeholders = ", ".join("?" for _ in LOG_INSERT_COLS)
    sql = f"INSERT INTO otel_events ({', '.join(LOG_INSERT_COLS)}) VALUES ({placeholders})"
    with connection() as conn:
        for rec in rows:
            try:
                row = to_event_row(rec)
                conn.execute(sql, tuple(row.get(c) for c in LOG_INSERT_COLS))
                accepted += 1
            except Exception as exc:  # noqa: BLE001
                dropped += 1
                log.warning("v1/logs: row dropped (%s)", exc)
    ACCEPTED_OTEL_LOGS += accepted
    DROPPED_OTEL_LOGS += dropped
    LAST_OTEL_RECEIVED_AT = time.time()
    return JSONResponse({"accepted": accepted, "dropped": dropped}, status_code=200)


@app.post("/v1/metrics")
async def ingest_metrics(request: Request) -> Response:
    global DROPPED_OTEL_METRICS, ACCEPTED_OTEL_METRICS, LAST_OTEL_RECEIVED_AT
    try:
        body = await request.body()
        payload = json.loads(body) if body else {}
    except Exception as exc:  # noqa: BLE001
        log.warning("v1/metrics: malformed body (%s)", exc)
        DROPPED_OTEL_METRICS += 1
        return JSONResponse({"accepted": 0, "dropped": 1}, status_code=200)

    rows = parse_metrics(payload) if isinstance(payload, dict) else []
    accepted = 0
    dropped = 0
    sql = ("INSERT INTO otel_metrics(metric_name, metric_type, value,"
           " session_id, model, timestamp) VALUES (?, ?, ?, ?, ?, ?)")
    with connection() as conn:
        for m in rows:
            try:
                conn.execute(sql, (m.metric_name, m.metric_type, m.value,
                                   m.session_id, m.model, m.timestamp))
                accepted += 1
            except Exception as exc:  # noqa: BLE001
                dropped += 1
                log.warning("v1/metrics: row dropped (%s)", exc)
    ACCEPTED_OTEL_METRICS += accepted
    DROPPED_OTEL_METRICS += dropped
    LAST_OTEL_RECEIVED_AT = time.time()
    return JSONResponse({"accepted": accepted, "dropped": dropped}, status_code=200)


# ===========================================================================
# 1. System
# ===========================================================================

@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "uptime_seconds": round(time.time() - SERVER_STARTED_AT, 1),
    }


@app.get("/api/system/health")
async def system_health() -> Dict[str, Any]:
    import resource
    rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024
    now = time.time()

    def _age(t: Optional[float]) -> Optional[float]:
        return round(now - t, 1) if t else None

    last_otel_age = _age(LAST_OTEL_RECEIVED_AT)
    last_sync_age = _age(LAST_SYNC_TICK_AT)
    last_heartbeat_age = _age(LAST_HEARTBEAT_TICK_AT)
    last_notifier_age = _age(LAST_NOTIFIER_TICK_AT)

    # Look up the most recent dispatcher heartbeat from activities, in case
    # the launchd-driven dispatcher is what's keeping the heart alive.
    daemon_age = None
    with connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT MAX(created_at) AS ts FROM activities WHERE event_type='heartbeat'"
        ).fetchone()
        if row and row["ts"]:
            try:
                dt = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
                daemon_age = round((datetime.now(timezone.utc) - dt).total_seconds(), 1)
            except Exception:
                pass
    tzname = datetime.now().astimezone().tzname()
    return {
        "uptime_seconds": round(now - SERVER_STARTED_AT, 1),
        "memory_mb": round(rss_mb, 1),
        "last_otel_received_age_seconds": last_otel_age,
        "last_sync_tick_age_seconds": last_sync_age,
        "last_heartbeat_tick_age_seconds": last_heartbeat_age,
        "last_notifier_tick_age_seconds": last_notifier_age,
        "dispatcher_daemon_age_seconds": daemon_age,
        "tz": tzname,
        "otel": {
            "accepted_logs": ACCEPTED_OTEL_LOGS,
            "dropped_logs": DROPPED_OTEL_LOGS,
            "accepted_metrics": ACCEPTED_OTEL_METRICS,
            "dropped_metrics": DROPPED_OTEL_METRICS,
        },
    }


@app.get("/api/system/state")
async def system_state() -> Dict[str, Any]:
    with connection(read_only=True) as conn:
        rows = conn.execute("SELECT key, value, updated_at FROM system_state").fetchall()
    return {"state": _rows(rows)}


@app.post("/api/system/emergency-stop")
async def emergency_stop() -> Dict[str, Any]:
    """SIGTERM dispatcher-launched `claude -p` children only. Sets the emergency flag."""
    import signal
    killed: List[int] = []
    spared: List[int] = []  # interactive claude -p we deliberately did not touch
    stale: List[int] = []
    QUEUE_PIDS_DIR.mkdir(parents=True, exist_ok=True)

    # Scan PID marker files. These are written by the dispatcher when it
    # spawns a `claude -p` child. The presence of a marker is necessary
    # but not sufficient — we still verify via `ps` that the process is
    # actually a `claude -p` to defend against PID recycling.
    for entry in QUEUE_PIDS_DIR.iterdir():
        if not entry.is_file():
            continue
        try:
            pid = int(entry.name)
        except ValueError:
            try:
                entry.unlink()
            except OSError:
                pass
            continue
        # Is it still alive?
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, PermissionError):
            try:
                entry.unlink()
            except OSError:
                pass
            stale.append(pid)
            continue
        # Verify it's a claude -p
        try:
            out = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                check=False, capture_output=True, text=True, timeout=3,
            )
            cmdline = (out.stdout or "").strip()
        except Exception:
            cmdline = ""
        if "claude" in cmdline and " -p" in (" " + cmdline):
            try:
                os.kill(pid, signal.SIGTERM)
                killed.append(pid)
            except OSError:
                pass
            try:
                entry.unlink()
            except OSError:
                pass
        else:
            # PID was recycled / not our process — leave it alone.
            spared.append(pid)
            try:
                entry.unlink()
            except OSError:
                pass

    # Count any *other* claude -p processes that we deliberately did not kill
    # (interactive sessions). This is the number we report as `interactive_spared`.
    # macOS `pgrep -a` only prints PIDs, so we go through ps directly.
    interactive_spared = 0
    try:
        ps_out = subprocess.run(
            ["ps", "-ax", "-o", "pid=,command="],
            check=False, capture_output=True, text=True, timeout=3,
        ).stdout or ""
        for line in ps_out.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            try:
                pid = int(parts[0])
            except ValueError:
                continue
            cmd = parts[1]
            # `claude -p`: must contain claude binary token AND the -p flag.
            if " -p" not in (" " + cmd):
                continue
            tokens = cmd.split()
            if not any(tok == "claude" or tok.endswith("/claude") for tok in tokens):
                continue
            if pid in killed:
                continue
            interactive_spared += 1
    except Exception:
        pass

    with connection() as conn:
        set_state(conn, "emergency_stop", "1")
        conn.execute(
            "UPDATE ops_tasks SET status='failed', error_message='Emergency stop triggered',"
            " completed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE status='running'"
        )
        conn.execute(
            "INSERT INTO activities(event_type, detail, metadata) VALUES(?, ?, ?)",
            ("emergency_stop", f"killed={len(killed)} spared={interactive_spared}",
             json.dumps({"killed_pids": killed, "stale": stale, "non_claude_spared": spared})),
        )
    return {
        "stopped": True,
        "processes_killed": len(killed),
        "killed_pids": killed,
        "interactive_spared": interactive_spared,
        "stale_pids_cleared": len(stale),
    }


@app.post("/api/system/emergency-resume")
async def emergency_resume() -> Dict[str, Any]:
    with connection() as conn:
        set_state(conn, "emergency_stop", "0")
    return {"resumed": True}


@app.get("/api/attention")
async def attention() -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    with connection(read_only=True) as conn:
        # Pending decisions
        pending = conn.execute(
            "SELECT id, prompt, created_at FROM ops_decisions WHERE status='pending'"
            " ORDER BY created_at ASC LIMIT 25"
        ).fetchall()
        for r in pending:
            issues.append({
                "type": "decision_pending",
                "id": r["id"],
                "title": (r["prompt"] or "")[:140],
                "created_at": r["created_at"],
            })
        # Failed tasks in last 24h
        failed = conn.execute(
            "SELECT id, title, error_message, completed_at FROM ops_tasks"
            " WHERE status='failed' AND completed_at >= datetime('now','-1 day')"
            " ORDER BY completed_at DESC LIMIT 25"
        ).fetchall()
        for r in failed:
            issues.append({
                "type": "task_failed",
                "id": r["id"],
                "title": r["title"],
                "detail": (r["error_message"] or "")[:200],
                "created_at": r["completed_at"],
            })
        # Stale dispatcher
        row = conn.execute(
            "SELECT MAX(created_at) AS ts FROM activities WHERE event_type='heartbeat'"
        ).fetchone()
        if row and row["ts"]:
            try:
                last = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - last).total_seconds()
                if age > 600:
                    issues.append({
                        "type": "dispatcher_stale",
                        "detail": f"No heartbeat for {int(age)}s",
                        "created_at": row["ts"],
                    })
            except Exception:
                pass
        # Loop detector activity
        loops = conn.execute(
            "SELECT id, detail, created_at FROM activities WHERE event_type='loop_detected'"
            " AND created_at >= datetime('now','-1 day') ORDER BY id DESC LIMIT 10"
        ).fetchall()
        for r in loops:
            issues.append({
                "type": "loop_detected",
                "id": r["id"],
                "detail": r["detail"],
                "created_at": r["created_at"],
            })
    return {"issues": issues, "count": len(issues)}


@app.get("/api/firehose")
async def firehose(request: Request, event: Optional[str] = None,
                   interval_ms: int = 1500) -> StreamingResponse:
    """SSE stream of recent OTEL events."""
    interval = max(0.25, interval_ms / 1000)

    async def gen() -> AsyncIterator[bytes]:
        last_id = 0
        # Send recent batch up-front
        with connection(read_only=True) as conn:
            sql = "SELECT id, event_name, session_id, model, tool_name, timestamp," \
                  " received_at, mcp_server_name, mcp_tool_name, cost_usd, input_tokens," \
                  " output_tokens, error_message, status_code FROM otel_events"
            if event:
                sql += " WHERE event_name = ?"
                rows = conn.execute(sql + " ORDER BY id DESC LIMIT 50", (event,)).fetchall()
            else:
                rows = conn.execute(sql + " ORDER BY id DESC LIMIT 50").fetchall()
        for r in reversed(rows):
            d = dict(r)
            last_id = max(last_id, d["id"])
            yield f"data: {json.dumps(d, default=str)}\n\n".encode("utf-8")
        # Then poll for new rows
        while True:
            if await request.is_disconnected():
                return
            try:
                with connection(read_only=True) as conn:
                    if event:
                        rows = conn.execute(
                            "SELECT id, event_name, session_id, model, tool_name, timestamp,"
                            " received_at, mcp_server_name, mcp_tool_name, cost_usd, input_tokens,"
                            " output_tokens, error_message, status_code FROM otel_events"
                            " WHERE id > ? AND event_name=? ORDER BY id ASC LIMIT 200",
                            (last_id, event),
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            "SELECT id, event_name, session_id, model, tool_name, timestamp,"
                            " received_at, mcp_server_name, mcp_tool_name, cost_usd, input_tokens,"
                            " output_tokens, error_message, status_code FROM otel_events"
                            " WHERE id > ? ORDER BY id ASC LIMIT 200",
                            (last_id,),
                        ).fetchall()
                for r in rows:
                    d = dict(r)
                    last_id = max(last_id, d["id"])
                    yield f"data: {json.dumps(d, default=str)}\n\n".encode("utf-8")
                if not rows:
                    yield b": keepalive\n\n"
            except Exception as exc:  # noqa: BLE001
                yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n".encode("utf-8")
            await asyncio.sleep(interval)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ===========================================================================
# 2. Sessions + summary
# ===========================================================================

@app.get("/api/sessions")
async def sessions(
    range: str = "30d",
    source: Optional[str] = None,
    model: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "started_at")
    extra: List[str] = [where]
    args: List[Any] = list(params)
    if source:
        extra.append("source = ?"); args.append(source)
    if model:
        extra.append("model = ?"); args.append(model)
    if search:
        extra.append("(title LIKE ? OR cwd LIKE ?)")
        args.extend([f"%{search}%", f"%{search}%"])
    sql_where = " WHERE " + " AND ".join(extra)
    with connection(read_only=True) as conn:
        total = conn.execute(f"SELECT COUNT(*) AS c FROM sessions {sql_where}", args).fetchone()["c"]
        rows = conn.execute(
            f"SELECT session_id, source, cwd, git_branch, model, started_at, ended_at,"
            f" total_tokens, effective_tokens, error_count, cost_usd, duration_ms, title"
            f" FROM sessions {sql_where} ORDER BY started_at DESC LIMIT ? OFFSET ?",
            args + [limit, offset],
        ).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "items": _rows(rows)}


@app.get("/api/sessions/{sid}/details")
async def session_details(sid: str) -> Dict[str, Any]:
    _validate_session_id(sid)
    with connection(read_only=True) as conn:
        session = conn.execute(
            "SELECT * FROM sessions WHERE session_id=?", (sid,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="session not found")
        tools = conn.execute(
            "SELECT tool_use_id, tool_name, ts, duration_ms, error FROM tool_calls"
            " WHERE session_id=? ORDER BY ts ASC",
            (sid,),
        ).fetchall()
        otel = conn.execute(
            "SELECT event_name, timestamp, tool_name, cost_usd, input_tokens, output_tokens,"
            " cache_read_tokens, cache_create_tokens, error_message FROM otel_events"
            " WHERE session_id=? ORDER BY id ASC LIMIT 500",
            (sid,),
        ).fetchall()
    return {
        "session": _row_dict(session),
        "tools": _rows(tools),
        "otel": _rows(otel),
    }


@app.get("/api/sessions/live")
async def sessions_live() -> Dict[str, Any]:
    """Sessions whose JSONL was touched in the last 5 minutes."""
    with connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT s.session_id, s.cwd, s.git_branch, s.model, s.started_at,"
            " s.total_tokens, s.title, l.state, l.current_tool, l.updated_at AS live_updated_at"
            " FROM sessions s LEFT JOIN live_session_state l ON l.session_id = s.session_id"
            " WHERE s.ended_at IS NULL OR s.synced_at >= datetime('now','-5 minutes')"
            " ORDER BY COALESCE(s.synced_at, s.started_at) DESC LIMIT 50"
        ).fetchall()
    return {"items": _rows(rows)}


@app.get("/api/sessions/live/{sid}/state")
async def sessions_live_state(sid: str) -> Dict[str, Any]:
    _validate_session_id(sid)
    with connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT session_id, state, current_tool, updated_at FROM live_session_state"
            " WHERE session_id=?",
            (sid,),
        ).fetchone()
    return {"state": _row_dict(row)}


@app.get("/api/sessions/live/{sid}/stream")
async def sessions_live_stream(request: Request, sid: str) -> StreamingResponse:
    _validate_session_id(sid)

    # Find the JSONL file
    target: Optional[Path] = None
    projects = Path.home() / ".claude" / "projects"
    if projects.exists():
        for project_dir in projects.iterdir():
            cand = project_dir / f"{sid}.jsonl"
            if cand.exists():
                target = cand
                break

    if target is None:
        raise HTTPException(status_code=404, detail="session JSONL not found")

    async def gen() -> AsyncIterator[bytes]:
        offset = 0
        with target.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(0, 2)  # end
            offset = fh.tell()
            # Send last few lines for context
            fh.seek(max(0, offset - 32_768))
            tail_lines = fh.read().splitlines()
            for line in tail_lines[-25:]:
                if line.strip():
                    yield f"data: {line}\n\n".encode("utf-8")
            offset = fh.tell()
        while True:
            if await request.is_disconnected():
                return
            try:
                with target.open("r", encoding="utf-8", errors="replace") as fh:
                    fh.seek(offset)
                    chunk = fh.read()
                    offset = fh.tell()
                    if chunk:
                        for line in chunk.splitlines():
                            if line.strip():
                                yield f"data: {line}\n\n".encode("utf-8")
                    else:
                        yield b": keepalive\n\n"
            except FileNotFoundError:
                return
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


class LiveMessageIn(BaseModel):
    text: str


@app.post("/api/sessions/live/{sid}/message")
async def sessions_live_message(sid: str, body: LiveMessageIn) -> Dict[str, Any]:
    _validate_session_id(sid)
    # Must correspond to a stream-mode task
    with connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT execution_mode FROM ops_tasks WHERE session_id=? ORDER BY id DESC LIMIT 1",
            (sid,),
        ).fetchone()
    if not row or row["execution_mode"] != "stream":
        raise HTTPException(
            status_code=400,
            detail="follow-up only available for stream-mode tasks (queue as Interactive)",
        )
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    queue_file = QUEUE_DIR / f"{sid}.jsonl"
    payload = json.dumps({"text": body.text, "queued_at": _now_iso()})
    with queue_file.open("a", encoding="utf-8") as fh:
        fh.write(payload + "\n")
    return {"queued": True, "path": str(queue_file)}


@app.get("/api/summary")
async def summary() -> Dict[str, Any]:
    with connection(read_only=True) as conn:
        today_sessions = conn.execute(
            "SELECT COUNT(*) c FROM sessions WHERE DATE(started_at,'localtime')=DATE('now','localtime')"
        ).fetchone()["c"]
        today_tokens_row = conn.execute(
            "SELECT COALESCE(SUM(input_tokens+output_tokens+cache_read_tokens+cache_create_tokens),0) t"
            " FROM token_usage WHERE date=DATE('now','localtime')"
        ).fetchone()
        today_tools = conn.execute(
            "SELECT COUNT(*) c FROM tool_calls WHERE DATE(ts,'localtime')=DATE('now','localtime')"
        ).fetchone()["c"]
        today_errors = conn.execute(
            "SELECT COUNT(*) c FROM tool_calls WHERE error=1 AND DATE(ts,'localtime')=DATE('now','localtime')"
        ).fetchone()["c"]
    return {
        "today": {
            "sessions": today_sessions,
            "tokens": today_tokens_row["t"],
            "tools": today_tools,
            "errors": today_errors,
        },
    }


@app.post("/api/sync")
async def manual_sync() -> Dict[str, Any]:
    summary = await asyncio.to_thread(sync_sessions.run_sync, False)
    global LAST_SYNC_TICK_AT
    LAST_SYNC_TICK_AT = time.time()
    return summary


# ===========================================================================
# 3. Observability
# ===========================================================================

@app.get("/api/usage")
async def usage(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "date")
    with connection(read_only=True) as conn:
        daily = conn.execute(
            f"SELECT date, model, source,"
            f" SUM(input_tokens) input_tokens, SUM(output_tokens) output_tokens,"
            f" SUM(cache_read_tokens) cache_read_tokens, SUM(cache_create_tokens) cache_create_tokens"
            f" FROM token_usage WHERE {where} GROUP BY date, model, source ORDER BY date ASC, model ASC",
            params,
        ).fetchall()
        totals = conn.execute(
            f"SELECT model,"
            f" SUM(input_tokens) input_tokens, SUM(output_tokens) output_tokens,"
            f" SUM(cache_read_tokens) cache_read_tokens, SUM(cache_create_tokens) cache_create_tokens"
            f" FROM token_usage WHERE {where} GROUP BY model ORDER BY"
            f" (SUM(input_tokens)+SUM(output_tokens)+SUM(cache_read_tokens)+SUM(cache_create_tokens)) DESC",
            params,
        ).fetchall()
        grand = conn.execute(
            f"SELECT SUM(input_tokens) input_tokens, SUM(output_tokens) output_tokens,"
            f" SUM(cache_read_tokens) cache_read_tokens, SUM(cache_create_tokens) cache_create_tokens"
            f" FROM token_usage WHERE {where}",
            params,
        ).fetchone()
    return {"range": r, "daily": _rows(daily), "by_model": _rows(totals), "totals": _row_dict(grand) or {}}


@app.get("/api/usage/cache")
async def usage_cache(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "date")
    with connection(read_only=True) as conn:
        daily = conn.execute(
            f"SELECT date,"
            f" SUM(input_tokens) input_tokens, SUM(cache_read_tokens) cache_read_tokens,"
            f" SUM(cache_create_tokens) cache_create_tokens"
            f" FROM token_usage WHERE {where} GROUP BY date ORDER BY date ASC",
            params,
        ).fetchall()
    total_billable = 0
    total_read = 0
    out_daily: List[Dict[str, Any]] = []
    for r0 in daily:
        d = dict(r0)
        denom = (d["input_tokens"] or 0) + (d["cache_read_tokens"] or 0) + (d["cache_create_tokens"] or 0)
        d["hit_rate"] = (d["cache_read_tokens"] / denom) if denom else None
        total_billable += denom
        total_read += d["cache_read_tokens"] or 0
        out_daily.append(d)
    hit_rate = (total_read / total_billable) if total_billable else None
    return {
        "range": r,
        "hit_rate": hit_rate,
        "daily": out_daily,
        "total_billable_tokens": total_billable,
        "low_sample": total_billable < 10_000,
        "target": 0.70,
    }


@app.get("/api/sessions/outcomes")
async def sessions_outcomes(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "started_at")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT DATE(started_at,'localtime') AS day,"
            f" SUM(CASE WHEN error_count > 0 AND rate_limit_hit = 0 AND COALESCE(stop_reason,'') != 'max_tokens'"
            f"     AND ended_at IS NOT NULL THEN 1 ELSE 0 END) AS errored,"
            f" SUM(CASE WHEN rate_limit_hit = 1 THEN 1 ELSE 0 END) AS rate_limited,"
            f" SUM(CASE WHEN stop_reason='max_tokens' AND rate_limit_hit=0 THEN 1 ELSE 0 END) AS truncated,"
            f" SUM(CASE WHEN ended_at IS NULL AND rate_limit_hit=0"
            f"     AND COALESCE(stop_reason,'') != 'max_tokens' AND error_count = 0 THEN 1 ELSE 0 END) AS unfinished,"
            f" SUM(CASE WHEN ended_at IS NOT NULL AND error_count = 0 AND rate_limit_hit=0"
            f"     AND COALESCE(stop_reason,'') != 'max_tokens' THEN 1 ELSE 0 END) AS ok"
            f" FROM sessions WHERE {where} GROUP BY day ORDER BY day ASC",
            params,
        ).fetchall()
    return {"range": r, "daily": _rows(rows)}


@app.get("/api/tools/latency")
async def tools_latency(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "ts")
    with connection(read_only=True) as conn:
        names = conn.execute(
            f"SELECT tool_name, COUNT(*) n, SUM(error) errors FROM tool_calls"
            f" WHERE {where} AND tool_name IS NOT NULL GROUP BY tool_name ORDER BY n DESC LIMIT 100",
            params,
        ).fetchall()
        durations: Dict[str, List[int]] = {}
        cur = conn.execute(
            f"SELECT tool_name, duration_ms FROM tool_calls WHERE {where} AND duration_ms IS NOT NULL",
            params,
        )
        for r0 in cur:
            durations.setdefault(r0["tool_name"], []).append(r0["duration_ms"])
    items: List[Dict[str, Any]] = []
    for row in names:
        name = row["tool_name"]
        ds = durations.get(name, [])
        items.append({
            "tool_name": name,
            "calls": row["n"],
            "errors": row["errors"],
            "error_rate": (row["errors"] / row["n"]) if row["n"] else None,
            "p50_ms": _percentile(ds, 50),
            "p95_ms": _percentile(ds, 95),
            "max_ms": max(ds) if ds else None,
        })
    items.sort(key=lambda x: (x["p95_ms"] or 0), reverse=True)
    return {"range": r, "items": items}


@app.get("/api/hooks/activity")
async def hooks_activity(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "received_at")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT id, event_name, session_id, tool_name, received_at FROM otel_events"
            f" WHERE event_name IN ('hook_execution_start','hook_execution_complete') AND {where}"
            f" ORDER BY id ASC",
            params,
        ).fetchall()
        daily = conn.execute(
            f"SELECT DATE(received_at,'localtime') AS day, event_name, COUNT(*) c"
            f" FROM otel_events WHERE event_name IN ('hook_execution_start','hook_execution_complete') AND {where}"
            f" GROUP BY day, event_name ORDER BY day ASC",
            params,
        ).fetchall()
    # FIFO pair starts → completes per session
    pending: Dict[str, List[Tuple[str, datetime]]] = {}
    durations_ms: List[float] = []
    for r0 in rows:
        sid = r0["session_id"] or ""
        try:
            ts = datetime.fromisoformat((r0["received_at"] or "").replace("Z", "+00:00"))
        except Exception:
            continue
        if r0["event_name"] == "hook_execution_start":
            pending.setdefault(sid, []).append((r0["tool_name"] or "", ts))
        else:
            q = pending.get(sid) or []
            if not q:
                continue
            _, start_ts = q.pop(0)
            delta = (ts - start_ts).total_seconds() * 1000
            if 0 <= delta <= 60_000:
                durations_ms.append(delta)
    return {
        "range": r,
        "daily_fires": _rows(daily),
        "paired_durations_count": len(durations_ms),
        "p50_ms": _percentile(durations_ms, 50),
        "p95_ms": _percentile(durations_ms, 95),
        "max_ms": max(durations_ms) if durations_ms else None,
    }


@app.get("/api/sessions/by-project")
async def sessions_by_project(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "started_at")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT COALESCE(cwd,'(unknown)') cwd, COUNT(*) sessions,"
            f" COALESCE(SUM(effective_tokens),0) effective_tokens,"
            f" COALESCE(SUM(total_tokens),0) total_tokens"
            f" FROM sessions WHERE {where} GROUP BY cwd ORDER BY total_tokens DESC LIMIT 50",
            params,
        ).fetchall()
        tools_per_project = conn.execute(
            f"SELECT s.cwd, COUNT(t.tool_use_id) tools FROM sessions s"
            f" LEFT JOIN tool_calls t ON t.session_id = s.session_id"
            f" WHERE {where.replace('started_at', 's.started_at')}"
            f" GROUP BY s.cwd",
            params,
        ).fetchall()
    tools_by_cwd = {r0["cwd"]: r0["tools"] for r0 in tools_per_project}
    total_all = sum(r0["total_tokens"] for r0 in rows) or 1
    out = []
    for r0 in rows:
        d = dict(r0)
        d["tools"] = tools_by_cwd.get(d["cwd"], 0)
        d["share"] = d["total_tokens"] / total_all if total_all else 0
        out.append(d)
    return {"range": r, "items": out}


@app.get("/api/tools/agent-fanout")
async def tools_agent_fanout(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "ts")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT t.session_id, COUNT(*) agent_calls, s.title FROM tool_calls t"
            f" LEFT JOIN sessions s ON s.session_id = t.session_id"
            f" WHERE t.tool_name = 'Agent' AND {where.replace('ts','t.ts')}"
            f" GROUP BY t.session_id ORDER BY agent_calls DESC LIMIT 50",
            params,
        ).fetchall()
    return {"range": r, "items": _rows(rows)}


@app.get("/api/tools/edit-decisions")
async def tools_edit_decisions(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "received_at")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT tool_name, decision, COUNT(*) c FROM otel_events"
            f" WHERE event_name='tool_decision' AND {where} AND tool_name IS NOT NULL"
            f" GROUP BY tool_name, decision ORDER BY tool_name",
            params,
        ).fetchall()
    by_tool: Dict[str, Dict[str, int]] = {}
    for r0 in rows:
        name = r0["tool_name"]
        by_tool.setdefault(name, {"accept": 0, "reject": 0, "auto": 0, "other": 0})
        decision = (r0["decision"] or "").lower()
        if decision == "accept":
            by_tool[name]["accept"] += r0["c"]
        elif decision == "reject":
            by_tool[name]["reject"] += r0["c"]
        elif decision == "auto":
            by_tool[name]["auto"] += r0["c"]
        else:
            by_tool[name]["other"] += r0["c"]
    items: List[Dict[str, Any]] = []
    for name, counts in by_tool.items():
        n = sum(counts.values())
        items.append({
            "tool_name": name,
            **counts,
            "total": n,
            "accept_rate": (counts["accept"] / n) if n else None,
            "low_sample": n < 10,
        })
    items.sort(key=lambda x: x["total"], reverse=True)
    return {"range": r, "items": items}


@app.get("/api/activity/productivity")
async def activity_productivity(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "timestamp")
    with connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT metric_name, SUM(value) v FROM otel_metrics"
            f" WHERE metric_name IN ('claude_code.commit.count','claude_code.pull_request.count','claude_code.lines_of_code.count')"
            f" AND {where} GROUP BY metric_name",
            params,
        ).fetchall()
        daily = conn.execute(
            f"SELECT DATE(timestamp,'localtime') day, metric_name, SUM(value) v"
            f" FROM otel_metrics WHERE metric_name IN ('claude_code.commit.count','claude_code.pull_request.count','claude_code.lines_of_code.count')"
            f" AND {where} GROUP BY day, metric_name ORDER BY day ASC",
            params,
        ).fetchall()
    totals = {r0["metric_name"]: r0["v"] for r0 in rows}
    return {
        "range": r,
        "totals": {
            "commits": totals.get("claude_code.commit.count", 0) or 0,
            "pull_requests": totals.get("claude_code.pull_request.count", 0) or 0,
            "lines_of_code": totals.get("claude_code.lines_of_code.count", 0) or 0,
        },
        "daily": _rows(daily),
    }


@app.get("/api/system/pressure")
async def system_pressure(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where, params = _range_clause(r, "received_at")
    try:
        retry_threshold = int(os.environ.get("CLAUDE_CODE_MAX_RETRIES", "10"))
    except ValueError:
        retry_threshold = 10
    with connection(read_only=True) as conn:
        retry_exhaust = conn.execute(
            f"SELECT COUNT(*) c FROM otel_events"
            f" WHERE event_name='api_error' AND attempt_count >= ? AND {where}",
            (retry_threshold,) + tuple(params),
        ).fetchone()["c"]
        compactions = conn.execute(
            f"SELECT COUNT(*) c FROM activities"
            f" WHERE event_type='compaction' AND created_at >= datetime('now','-7 days')"
        ).fetchone()["c"]
        recent_errors = conn.execute(
            f"SELECT received_at, status_code, attempt_count, error_message, model"
            f" FROM otel_events WHERE event_name='api_error'"
            f" ORDER BY id DESC LIMIT 10"
        ).fetchall()
    return {
        "range": r,
        "retry_threshold": retry_threshold,
        "retry_exhaustion_count": retry_exhaust,
        "compaction_count": compactions,
        "recent_api_errors": _rows(recent_errors),
    }


# ===========================================================================
# 4. MCP
# ===========================================================================

def _mcp_tools_from_otel(conn: sqlite3.Connection, server: str, where: str, params: Tuple) -> Dict[str, List[int]]:
    out: Dict[str, List[int]] = {}
    cur = conn.execute(
        f"SELECT mcp_tool_name, tool_duration_ms FROM otel_events"
        f" WHERE mcp_server_name = ? AND tool_duration_ms IS NOT NULL AND {where}",
        (server,) + tuple(params),
    )
    for r in cur:
        out.setdefault(r["mcp_tool_name"] or "(unknown)", []).append(r["tool_duration_ms"])
    return out


def _mcp_tools_from_jsonl(conn: sqlite3.Connection, server: str, where: str, params: Tuple) -> Dict[str, List[int]]:
    out: Dict[str, List[int]] = {}
    cur = conn.execute(
        f"SELECT tool_name, duration_ms FROM tool_calls"
        f" WHERE tool_name LIKE ? AND duration_ms IS NOT NULL AND {where}",
        (f"mcp__{server}__%",) + tuple(params),
    )
    for r in cur:
        bare = (r["tool_name"] or "").split("__", 2)
        tool = bare[2] if len(bare) == 3 else (r["tool_name"] or "(unknown)")
        out.setdefault(tool, []).append(r["duration_ms"])
    return out


@app.get("/api/mcp")
async def mcp_index(range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where_otel, p_otel = _range_clause(r, "received_at")
    where_jsonl, p_jsonl = _range_clause(r, "ts")
    servers: Dict[str, Dict[str, Any]] = {}
    with connection(read_only=True) as conn:
        # OTEL-derived servers
        cur = conn.execute(
            f"SELECT mcp_server_name AS server, COUNT(*) calls, AVG(tool_duration_ms) avg_ms,"
            f" SUM(CASE WHEN tool_success=0 THEN 1 ELSE 0 END) errors, MIN(received_at) first_seen"
            f" FROM otel_events WHERE mcp_server_name IS NOT NULL AND {where_otel}"
            f" GROUP BY mcp_server_name",
            p_otel,
        )
        for r0 in cur:
            servers[r0["server"]] = {
                "server": r0["server"], "calls": r0["calls"] or 0,
                "errors": r0["errors"] or 0, "avg_ms": r0["avg_ms"],
                "source": "otel",
            }
        # JSONL fallback — parse from tool_name mcp__server__tool
        cur = conn.execute(
            f"SELECT tool_name, COUNT(*) calls, AVG(duration_ms) avg_ms,"
            f" SUM(error) errors FROM tool_calls"
            f" WHERE tool_name LIKE 'mcp__%' AND {where_jsonl} GROUP BY tool_name",
            p_jsonl,
        )
        for r0 in cur:
            parts = (r0["tool_name"] or "").split("__", 2)
            if len(parts) < 2:
                continue
            srv = parts[1]
            entry = servers.setdefault(srv, {
                "server": srv, "calls": 0, "errors": 0, "avg_ms": None, "source": "jsonl",
            })
            entry["calls"] = (entry["calls"] or 0) + (r0["calls"] or 0)
            entry["errors"] = (entry["errors"] or 0) + (r0["errors"] or 0)
            if entry["avg_ms"] is None:
                entry["avg_ms"] = r0["avg_ms"]
        # p95: collect durations
        for srv, entry in list(servers.items()):
            durations: List[int] = []
            cur = conn.execute(
                f"SELECT tool_duration_ms d FROM otel_events"
                f" WHERE mcp_server_name=? AND tool_duration_ms IS NOT NULL AND {where_otel}",
                (srv,) + tuple(p_otel),
            )
            for d in cur:
                if d["d"] is not None:
                    durations.append(d["d"])
            cur = conn.execute(
                f"SELECT duration_ms d FROM tool_calls"
                f" WHERE tool_name LIKE ? AND duration_ms IS NOT NULL AND {where_jsonl}",
                (f"mcp__{srv}__%",) + tuple(p_jsonl),
            )
            for d in cur:
                if d["d"] is not None:
                    durations.append(d["d"])
            entry["p95_ms"] = _percentile(durations, 95)
        # Pull mcp_stats metadata if present
        for r0 in conn.execute("SELECT server, tools, total_tokens, error, measured_at FROM mcp_stats"):
            entry = servers.setdefault(r0["server"], {
                "server": r0["server"], "calls": 0, "errors": 0, "avg_ms": None, "p95_ms": None,
            })
            entry.update({
                "tool_count": r0["tools"],
                "total_tokens": r0["total_tokens"],
                "measure_error": r0["error"],
                "measured_at": r0["measured_at"],
            })
    items = sorted(servers.values(), key=lambda x: (x.get("calls") or 0), reverse=True)
    return {"range": r, "items": items}


@app.get("/api/mcp/{server}/tools")
async def mcp_server_tools(server: str, range: str = "7d") -> Dict[str, Any]:
    r = _valid_range(range)
    where_otel, p_otel = _range_clause(r, "received_at")
    where_jsonl, p_jsonl = _range_clause(r, "ts")
    with connection(read_only=True) as conn:
        otel_durations = _mcp_tools_from_otel(conn, server, where_otel, p_otel)
        jsonl_durations = _mcp_tools_from_jsonl(conn, server, where_jsonl, p_jsonl)
        err_counts: Dict[str, int] = {}
        cur = conn.execute(
            f"SELECT mcp_tool_name tool, SUM(CASE WHEN tool_success=0 THEN 1 ELSE 0 END) errors"
            f" FROM otel_events WHERE mcp_server_name=? AND {where_otel} GROUP BY mcp_tool_name",
            (server,) + tuple(p_otel),
        )
        for r0 in cur:
            err_counts[r0["tool"] or "(unknown)"] = r0["errors"] or 0
        cur = conn.execute(
            f"SELECT tool_name, SUM(error) errors FROM tool_calls"
            f" WHERE tool_name LIKE ? AND {where_jsonl} GROUP BY tool_name",
            (f"mcp__{server}__%",) + tuple(p_jsonl),
        )
        for r0 in cur:
            parts = (r0["tool_name"] or "").split("__", 2)
            tool = parts[2] if len(parts) == 3 else "(unknown)"
            err_counts[tool] = err_counts.get(tool, 0) + (r0["errors"] or 0)
    tools: List[Dict[str, Any]] = []
    all_tool_names = set(otel_durations) | set(jsonl_durations) | set(err_counts)
    for name in all_tool_names:
        merged = otel_durations.get(name, []) + jsonl_durations.get(name, [])
        n = len(merged)
        tools.append({
            "tool": name,
            "calls": n,
            "errors": err_counts.get(name, 0),
            "error_rate": (err_counts.get(name, 0) / n) if n else None,
            "p50_ms": _percentile(merged, 50),
            "p95_ms": _percentile(merged, 95),
            "max_ms": max(merged) if merged else None,
        })
    tools.sort(key=lambda x: (x["p95_ms"] or 0), reverse=True)
    return {"server": server, "range": r, "tools": tools}


@app.post("/api/mcp/sync")
async def mcp_sync() -> Dict[str, Any]:
    """Rebuild mcp_stats from current activity. Lightweight — no schema scrape."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT mcp_server_name srv, COUNT(DISTINCT mcp_tool_name) tools,"
            " SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)) tokens"
            " FROM otel_events WHERE mcp_server_name IS NOT NULL GROUP BY mcp_server_name"
        ).fetchall()
        # JSONL fallback
        jsonl = conn.execute(
            "SELECT tool_name FROM tool_calls WHERE tool_name LIKE 'mcp__%' GROUP BY tool_name"
        ).fetchall()
        servers_from_jsonl: Dict[str, set] = {}
        for r0 in jsonl:
            parts = (r0["tool_name"] or "").split("__", 2)
            if len(parts) >= 2:
                servers_from_jsonl.setdefault(parts[1], set()).add(parts[2] if len(parts) == 3 else "")
        merged: Dict[str, Dict[str, Any]] = {}
        for r0 in rows:
            merged[r0["srv"]] = {"tools": r0["tools"], "tokens": r0["tokens"] or 0}
        for srv, tools in servers_from_jsonl.items():
            entry = merged.setdefault(srv, {"tools": len(tools), "tokens": 0})
            entry["tools"] = max(entry.get("tools") or 0, len(tools))
        now = _now_iso()
        for srv, info in merged.items():
            conn.execute(
                "INSERT INTO mcp_stats(server, tools, total_tokens, error, measured_at)"
                " VALUES(?, ?, ?, NULL, ?)"
                " ON CONFLICT(server) DO UPDATE SET tools=excluded.tools,"
                " total_tokens=excluded.total_tokens, measured_at=excluded.measured_at",
                (srv, info["tools"], info["tokens"], now),
            )
    return {"synced": len(merged), "servers": list(merged.keys())}


@app.post("/api/mcp/measure")
async def mcp_measure() -> Dict[str, Any]:
    """Placeholder for schema-size measurement. V1 just re-runs the sync."""
    return await mcp_sync()


# ===========================================================================
# 5. Skills
# ===========================================================================

@app.get("/api/skills")
async def skills(environment: Optional[str] = None,
                 user_invocable: Optional[bool] = None) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    if environment:
        where.append("environment = ?")
        args.append(environment)
    if user_invocable is not None:
        where.append("user_invocable = ?")
        args.append(1 if user_invocable else 0)
    sql = "SELECT * FROM skills"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY environment, name"
    with connection(read_only=True) as conn:
        rows = conn.execute(sql, args).fetchall()
    return {"items": _rows(rows)}


def _scan_skills() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    sources = [
        (Path.home() / ".claude" / "skills", "ide:global"),
        (Path.cwd() / ".claude" / "skills", "ide:project"),
        (INSTALL_DIR / ".claude" / "skills", "ide:project"),
    ]
    seen: set = set()
    for base, env in sources:
        if not base.exists():
            continue
        for entry in base.iterdir():
            if not entry.is_dir():
                continue
            name = entry.name
            if name in seen:
                continue
            seen.add(name)
            description = ""
            invocable = False
            scripted = (entry / "scripts").exists() or any(entry.glob("*.py"))
            skill_md = entry / "SKILL.md"
            if not skill_md.exists():
                skill_md = entry / "skill.md"
            if skill_md.exists():
                try:
                    raw = skill_md.read_text(encoding="utf-8", errors="replace")
                    desc_match = re.search(r"^description:\s*(.+)$", raw, re.MULTILINE)
                    if desc_match:
                        description = desc_match.group(1).strip().strip('"').strip("'")
                    if re.search(r"trigger", raw, re.IGNORECASE):
                        invocable = True
                except Exception:
                    pass
            items.append({
                "name": name, "environment": env, "description": description,
                "path": str(entry), "user_invocable": invocable, "script_codified": scripted,
            })
    return items


@app.post("/api/skills/sync")
async def skills_sync() -> Dict[str, Any]:
    items = _scan_skills()
    with connection() as conn:
        for item in items:
            conn.execute(
                "INSERT INTO skills(name, environment, description, path, autonomy_level,"
                " user_invocable, script_codified)"
                " VALUES(?, ?, ?, ?, COALESCE((SELECT autonomy_level FROM skills WHERE name=?), 'review'),"
                " ?, ?)"
                " ON CONFLICT(name) DO UPDATE SET environment=excluded.environment,"
                " description=excluded.description, path=excluded.path,"
                " user_invocable=excluded.user_invocable, script_codified=excluded.script_codified",
                (item["name"], item["environment"], item["description"], item["path"],
                 item["name"], 1 if item["user_invocable"] else 0, 1 if item["script_codified"] else 0),
            )
    return {"synced": len(items)}


@app.patch("/api/skills/{name}/autonomy")
async def skills_autonomy(name: str, body: AutonomyUpdate) -> Dict[str, Any]:
    with connection() as conn:
        cur = conn.execute(
            "UPDATE skills SET autonomy_level=? WHERE name=?",
            (body.autonomy_level, name),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="skill not found")
    return {"updated": True, "name": name, "autonomy_level": body.autonomy_level}


# ===========================================================================
# 6. HITL
# ===========================================================================

@app.get("/api/decisions")
async def decisions(status: Optional[str] = None, limit: int = 50) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    if status:
        where.append("status=?")
        args.append(status)
    sql = "SELECT * FROM ops_decisions"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connection(read_only=True) as conn:
        rows = conn.execute(sql, args).fetchall()
    return {"items": _rows(rows)}


@app.post("/api/decisions")
async def decisions_create(body: DecisionCreate) -> Dict[str, Any]:
    with connection() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO ops_decisions(task_id, session_id, prompt, status)"
                " VALUES(?, ?, ?, 'pending')",
                (body.task_id, body.session_id, body.prompt),
            )
            return {"id": cur.lastrowid, "created": True}
        except sqlite3.IntegrityError:
            row = conn.execute(
                "SELECT id FROM ops_decisions WHERE session_id=? AND prompt=?",
                (body.session_id, body.prompt),
            ).fetchone()
            return {"id": row["id"] if row else None, "created": False}


@app.post("/api/decisions/{decision_id}/answer")
async def decisions_answer(decision_id: int, body: DecisionAnswer) -> Dict[str, Any]:
    with connection() as conn:
        row = conn.execute(
            "SELECT session_id FROM ops_decisions WHERE id=?", (decision_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="decision not found")
        conn.execute(
            "UPDATE ops_decisions SET answer=?, status='answered',"
            " answered_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (body.answer, decision_id),
        )
        sid = row["session_id"]
        if sid and UUID_RE.match(sid):
            QUEUE_DIR.mkdir(parents=True, exist_ok=True)
            queue_file = QUEUE_DIR / f"{sid}.jsonl"
            payload = json.dumps({"decision_id": decision_id, "answer": body.answer, "ts": _now_iso()})
            with queue_file.open("a", encoding="utf-8") as fh:
                fh.write(payload + "\n")
    return {"answered": True}


@app.get("/api/inbox")
async def inbox(unread: int = 1, max_age_days: int = 30, limit: int = 50) -> Dict[str, Any]:
    where: List[str] = ["created_at >= datetime('now', ?)"]
    args: List[Any] = [f"-{int(max_age_days)} days"]
    if unread:
        where.append("read=0")
    sql = ("SELECT * FROM ops_inbox WHERE " + " AND ".join(where) +
           " ORDER BY id DESC LIMIT ?")
    args.append(limit)
    with connection(read_only=True) as conn:
        rows = conn.execute(sql, args).fetchall()
    return {"items": _rows(rows)}


@app.post("/api/inbox")
async def inbox_create(body: InboxCreate) -> Dict[str, Any]:
    if body.direction not in ("agent_to_user", "user_to_agent"):
        raise HTTPException(status_code=400, detail="invalid direction")
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO ops_inbox(task_id, session_id, direction, body) VALUES(?, ?, ?, ?)",
            (body.task_id, body.session_id, body.direction, body.body),
        )
    return {"id": cur.lastrowid, "created": True}


@app.post("/api/inbox/{inbox_id}/read")
async def inbox_read(inbox_id: int) -> Dict[str, Any]:
    with connection() as conn:
        cur = conn.execute("UPDATE ops_inbox SET read=1 WHERE id=?", (inbox_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="not found")
    return {"read": True}


@app.post("/api/inbox/{inbox_id}/reply")
async def inbox_reply(inbox_id: int, body: InboxReply) -> Dict[str, Any]:
    with connection() as conn:
        row = conn.execute(
            "SELECT session_id FROM ops_inbox WHERE id=?", (inbox_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="not found")
        conn.execute(
            "INSERT INTO ops_inbox(task_id, session_id, direction, body) VALUES(NULL, ?, 'user_to_agent', ?)",
            (row["session_id"], body.body),
        )
        sid = row["session_id"]
        if sid and UUID_RE.match(sid):
            QUEUE_DIR.mkdir(parents=True, exist_ok=True)
            queue_file = QUEUE_DIR / f"{sid}.jsonl"
            payload = json.dumps({"inbox_reply": body.body, "ts": _now_iso()})
            with queue_file.open("a", encoding="utf-8") as fh:
                fh.write(payload + "\n")
    return {"replied": True}


# ===========================================================================
# 7. Tasks
# ===========================================================================

@app.get("/api/tasks")
async def tasks_list(status: Optional[str] = None,
                     quadrant: Optional[str] = None,
                     limit: int = 200) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    if status:
        where.append("status=?"); args.append(status)
    if quadrant:
        where.append("quadrant=?"); args.append(quadrant)
    sql = "SELECT * FROM ops_tasks"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connection(read_only=True) as conn:
        rows = conn.execute(sql, args).fetchall()
    return {"items": _rows(rows)}


@app.post("/api/tasks")
async def tasks_create(body: TaskCreate) -> Dict[str, Any]:
    initial_status = "awaiting_approval" if body.requires_approval else "pending"
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO ops_tasks(title, description, status, priority, assigned_skill, model,"
            " execution_mode, scheduled_for, requires_approval, risk_level, dry_run, quadrant)"
            " VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (body.title, body.description, initial_status, body.priority,
             body.assigned_skill, body.model, body.execution_mode, body.scheduled_for,
             1 if body.requires_approval else 0, body.risk_level,
             1 if body.dry_run else 0, body.quadrant),
        )
    return {"id": cur.lastrowid, "status": initial_status}


@app.patch("/api/tasks/{task_id}")
async def tasks_update(task_id: int, body: TaskUpdate) -> Dict[str, Any]:
    with connection() as conn:
        existing = conn.execute("SELECT * FROM ops_tasks WHERE id=?", (task_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="task not found")
        sets: List[str] = []
        args: List[Any] = []
        for field, val in body.model_dump(exclude_unset=True).items():
            if field == "status":
                allowed = VALID_STATUS_TRANSITIONS.get(existing["status"], set())
                if val not in allowed and val != existing["status"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"illegal status transition: {existing['status']} → {val}",
                    )
            if field in ("requires_approval", "dry_run"):
                val = 1 if val else 0
            sets.append(f"{field}=?")
            args.append(val)
        if not sets:
            return {"updated": False}
        args.append(task_id)
        conn.execute(f"UPDATE ops_tasks SET {', '.join(sets)} WHERE id=?", args)
    return {"updated": True}


@app.delete("/api/tasks/{task_id}")
async def tasks_delete(task_id: int) -> Dict[str, Any]:
    with connection() as conn:
        cur = conn.execute("DELETE FROM ops_tasks WHERE id=?", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="task not found")
    return {"deleted": task_id}


@app.post("/api/tasks/{task_id}/approve")
async def tasks_approve(task_id: int) -> Dict[str, Any]:
    with connection() as conn:
        existing = conn.execute(
            "SELECT status FROM ops_tasks WHERE id=?", (task_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="task not found")
        if existing["status"] != "awaiting_approval":
            raise HTTPException(status_code=400, detail="task is not awaiting approval")
        conn.execute(
            "UPDATE ops_tasks SET status='pending',"
            " approved_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (task_id,),
        )
    return {"approved": True}


@app.post("/api/tasks/{task_id}/rerun")
async def tasks_rerun(task_id: int) -> Dict[str, Any]:
    with connection() as conn:
        existing = conn.execute(
            "SELECT status FROM ops_tasks WHERE id=?", (task_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="task not found")
        if existing["status"] != "failed":
            raise HTTPException(status_code=400, detail="only failed tasks can be re-run")
        conn.execute(
            "UPDATE ops_tasks SET status='pending', error_message=NULL,"
            " completed_at=NULL, started_at=NULL, duration_ms=NULL,"
            " output_summary=NULL, session_id=NULL WHERE id=?",
            (task_id,),
        )
    return {"rerun": True, "task_id": task_id}


@app.post("/api/dispatcher/trigger")
async def dispatcher_trigger() -> Dict[str, Any]:
    """Run a one-shot dispatcher heartbeat in the background."""
    script = INSTALL_DIR / ".claude" / "skills" / "mission-control" / "scripts" / "heartbeat.py"
    if not script.exists():
        # Try project tree
        script = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "mission-control" / "scripts" / "heartbeat.py"
    if not script.exists():
        raise HTTPException(status_code=503, detail="dispatcher script not installed")
    python_bin = sys.executable
    cmd = [python_bin, str(script), "--once"]

    def _spawn() -> int:
        proc = subprocess.Popen(
            cmd, start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return proc.pid

    pid = await asyncio.to_thread(_spawn)
    return {"triggered": True, "pid": pid}


# ===========================================================================
# 8. Schedules
# ===========================================================================

@app.get("/api/schedules")
async def schedules_list() -> Dict[str, Any]:
    with connection(read_only=True) as conn:
        rows = conn.execute("SELECT * FROM ops_schedules ORDER BY enabled DESC, id ASC").fetchall()
    return {"items": _rows(rows)}


@app.post("/api/schedules")
async def schedules_create(body: ScheduleCreate) -> Dict[str, Any]:
    nxt = cron_mod.next_run(body.cron_expression, datetime.now())
    next_at = nxt.isoformat() if nxt else None
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO ops_schedules(name, cron_expression, task_title, task_description,"
            " assigned_skill, enabled, next_run_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (body.name, body.cron_expression, body.task_title, body.task_description,
             body.assigned_skill, 1 if body.enabled else 0, next_at),
        )
    return {"id": cur.lastrowid, "next_run_at": next_at}


@app.patch("/api/schedules/{schedule_id}")
async def schedules_update(schedule_id: int, body: ScheduleUpdate) -> Dict[str, Any]:
    with connection() as conn:
        existing = conn.execute(
            "SELECT * FROM ops_schedules WHERE id=?", (schedule_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="schedule not found")
        sets: List[str] = []
        args: List[Any] = []
        next_at_override: Optional[str] = None
        for field, val in body.model_dump(exclude_unset=True).items():
            if field == "cron_expression":
                # Clear next_run_at to force immediate re-compute
                nxt = cron_mod.next_run(val, datetime.now())
                next_at_override = nxt.isoformat() if nxt else None
            if field == "enabled":
                val = 1 if val else 0
            sets.append(f"{field}=?")
            args.append(val)
        if next_at_override is not None:
            sets.append("next_run_at=?")
            args.append(next_at_override)
        if not sets:
            return {"updated": False}
        args.append(schedule_id)
        conn.execute(f"UPDATE ops_schedules SET {', '.join(sets)} WHERE id=?", args)
    return {"updated": True}


@app.delete("/api/schedules/{schedule_id}")
async def schedules_delete(schedule_id: int) -> Dict[str, Any]:
    with connection() as conn:
        cur = conn.execute("DELETE FROM ops_schedules WHERE id=?", (schedule_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="schedule not found")
    return {"deleted": schedule_id}


@app.get("/api/schedules/{schedule_id}/runs")
async def schedules_runs(schedule_id: int, limit: int = 10) -> Dict[str, Any]:
    with connection(read_only=True) as conn:
        sched = conn.execute(
            "SELECT name, task_title FROM ops_schedules WHERE id=?", (schedule_id,)
        ).fetchone()
        if not sched:
            raise HTTPException(status_code=404, detail="schedule not found")
        rows = conn.execute(
            "SELECT id, title, status, started_at, completed_at, duration_ms, error_message"
            " FROM ops_tasks WHERE title=? AND quadrant='schedule' ORDER BY id DESC LIMIT ?",
            (sched["task_title"], limit),
        ).fetchall()
    return {"items": _rows(rows)}


def _haiku_parse_nl_cron(text: str) -> Tuple[str, str]:
    """Call Anthropic Haiku to turn 'every weekday at 9am' into a cron expression."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="ANTHROPIC_API_KEY not configured")
    import requests
    prompt = (
        "Convert this English schedule into a 5-field cron expression "
        "(minute hour day-of-month month day-of-week, where day-of-week uses "
        "0=Monday..6=Sunday). Respond ONLY with JSON like "
        "{\"cron\": \"30 9 * * 0,1,2,3,4\", \"description\": \"weekdays at 9:30\"}.\n\n"
        f"Schedule: {text}"
    )
    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 256,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"haiku call failed: {exc}")
    content = payload.get("content") or []
    text_out = next((c.get("text", "") for c in content if c.get("type") == "text"), "")
    match = re.search(r"\{.*\}", text_out, re.DOTALL)
    if not match:
        raise HTTPException(status_code=502, detail="haiku response was not JSON")
    try:
        data = json.loads(match.group(0))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"haiku JSON parse failed: {exc}")
    cron_expr = data.get("cron") or ""
    cron_mod.parse_cron(cron_expr)
    return cron_expr, data.get("description") or cron_mod.describe(cron_expr)


@app.post("/api/schedules/parse-nl")
async def schedules_parse_nl(body: NlScheduleParse) -> Dict[str, Any]:
    cron_expr, desc = await asyncio.to_thread(_haiku_parse_nl_cron, body.text)
    return {"cron_expression": cron_expr, "description": desc}


# ===========================================================================
# Static UI mount — must be last
# ===========================================================================

UI_DIST = INSTALL_DIR / "ui" / "dist"

_INDEX_FALLBACK = """<!doctype html><html><head>
<meta charset='utf-8'><title>Command Center — bootstrapping</title>
<style>body{font-family:-apple-system,sans-serif;background:#0a0a0f;color:#e8e8f0;
padding:48px;max-width:680px;margin:auto}h1{font-weight:600}code{background:#1a1a27;
padding:2px 6px;border-radius:4px;color:#8b5cf6}a{color:#4d7cff}</style>
</head><body><h1>Command Center — server is up</h1>
<p>UI bundle not built yet. Build it with:</p>
<pre><code>cd ui &amp;&amp; npm install &amp;&amp; npm run build</code></pre>
<p>Health: <a href='/api/health'>/api/health</a></p>
</body></html>"""

if UI_DIST.exists():
    # Asset bundles live at /assets — let StaticFiles handle 404s there normally.
    assets_dir = UI_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="ui_assets")

    @app.get("/", response_class=HTMLResponse)
    @app.get("/{path:path}", response_class=HTMLResponse)
    async def _spa(path: str = "") -> Response:
        # /api/* and /v1/* are claimed by their decorated routes above.
        # For everything else, check if it's a real file in the dist root;
        # otherwise return index.html so the client router can handle the URL.
        candidate = UI_DIST / path if path else UI_DIST / "index.html"
        if path and candidate.exists() and candidate.is_file():
            return Response(candidate.read_bytes(), media_type=_guess_media_type(candidate))
        index = UI_DIST / "index.html"
        return HTMLResponse(index.read_text(encoding="utf-8"))
else:
    @app.get("/", response_class=HTMLResponse)
    async def _index_placeholder() -> str:
        return _INDEX_FALLBACK


def _guess_media_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".html": "text/html",
        ".css": "text/css",
        ".js": "application/javascript",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".ico": "image/x-icon",
    }.get(suffix, "application/octet-stream")


def main() -> None:
    import uvicorn
    port = int(os.environ.get("PORT", "8765"))
    host = os.environ.get("HOST", "127.0.0.1")
    uvicorn.run("server:app", host=host, port=port, reload=False, log_level="info")


if __name__ == "__main__":
    main()
