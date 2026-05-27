from __future__ import annotations

"""Connection helper + schema bootstrap for the Command Center.

All access is raw `sqlite3` — no ORM. The DB lives at $CC_INSTALL_DIR/data/
command-center.db (or ./data/command-center.db when invoked from source).

`init_schema()` is idempotent — every CREATE uses IF NOT EXISTS and every
migration goes through `_migrate_add_column`.
"""

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

DB_FILENAME = "command-center.db"
_LOCAL = threading.local()


def install_dir() -> Path:
    env = os.environ.get("CC_INSTALL_DIR")
    if env:
        return Path(env).expanduser()
    # Source-tree fallback (running from /Users/.../Projects/ccc)
    here = Path(__file__).resolve().parent.parent
    return here


def data_dir() -> Path:
    d = install_dir() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / DB_FILENAME


def connect(read_only: bool = False) -> sqlite3.Connection:
    """Open a fresh connection with WAL + foreign keys on.

    Caller owns the connection. Use `with connection() as conn:` for the common
    auto-commit/rollback pattern.
    """
    uri = f"file:{db_path()}"
    if read_only:
        uri += "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30.0, isolation_level="DEFERRED")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def connection(read_only: bool = False) -> Iterator[sqlite3.Connection]:
    conn = connect(read_only=read_only)
    try:
        yield conn
        if not read_only:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _has_column(conn: sqlite3.Connection, table: str, col: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r["name"] == col for r in rows)


def _migrate_add_column(
    conn: sqlite3.Connection, table: str, col: str, col_type: str
) -> bool:
    """Idempotent ALTER TABLE ADD COLUMN. Returns True if added."""
    if _has_column(conn, table, col):
        return False
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
    return True


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_SCHEMA_STATEMENTS = [
    # sessions ---------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        source TEXT,                       -- 'ide' or 'cowork'
        cwd TEXT,
        git_branch TEXT,
        model TEXT,
        started_at TEXT,
        ended_at TEXT,
        input_tokens INTEGER DEFAULT 0,
        output_tokens INTEGER DEFAULT 0,
        cache_read_tokens INTEGER DEFAULT 0,
        cache_create_tokens INTEGER DEFAULT 0,
        total_tokens INTEGER DEFAULT 0,
        effective_tokens INTEGER DEFAULT 0,
        cost_usd REAL,
        duration_ms INTEGER,
        error_count INTEGER DEFAULT 0,
        rate_limit_hit INTEGER DEFAULT 0,
        stop_reason TEXT,
        title TEXT,
        synced_at TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_sessions_started_at ON sessions(started_at)",
    "CREATE INDEX IF NOT EXISTS ix_sessions_cwd ON sessions(cwd)",
    "CREATE INDEX IF NOT EXISTS ix_sessions_model ON sessions(model)",
    # token_usage ------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS token_usage (
        date TEXT NOT NULL,                -- local-time YYYY-MM-DD
        model TEXT NOT NULL,
        source TEXT NOT NULL,
        input_tokens INTEGER DEFAULT 0,
        output_tokens INTEGER DEFAULT 0,
        cache_read_tokens INTEGER DEFAULT 0,
        cache_create_tokens INTEGER DEFAULT 0,
        PRIMARY KEY (date, model, source)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_token_usage_date ON token_usage(date)",
    # tool_calls -------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS tool_calls (
        session_id TEXT,
        tool_use_id TEXT,
        tool_name TEXT,
        ts TEXT,
        duration_ms INTEGER,
        error INTEGER DEFAULT 0,
        PRIMARY KEY (session_id, tool_use_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_tool_calls_tool_ts ON tool_calls(tool_name, ts)",
    "CREATE INDEX IF NOT EXISTS ix_tool_calls_session ON tool_calls(session_id)",
    # otel_events ------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS otel_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_name TEXT,
        session_id TEXT,
        prompt_id TEXT,
        timestamp TEXT,
        model TEXT,
        tool_name TEXT,
        tool_success INTEGER,
        tool_duration_ms INTEGER,
        tool_error TEXT,
        cost_usd REAL,
        api_duration_ms INTEGER,
        input_tokens INTEGER,
        output_tokens INTEGER,
        cache_read_tokens INTEGER,
        cache_create_tokens INTEGER,
        speed TEXT,
        error_message TEXT,
        status_code INTEGER,
        attempt_count INTEGER,
        skill_name TEXT,
        skill_source TEXT,
        prompt_length INTEGER,
        decision TEXT,
        decision_source TEXT,
        request_id TEXT,
        tool_result_size_bytes INTEGER,
        mcp_server_scope TEXT,
        plugin_name TEXT,
        plugin_version TEXT,
        marketplace_name TEXT,
        install_trigger TEXT,
        mcp_server_name TEXT,
        mcp_tool_name TEXT,
        received_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_otel_events_event_received ON otel_events(event_name, received_at)",
    "CREATE INDEX IF NOT EXISTS ix_otel_events_session ON otel_events(session_id)",
    "CREATE INDEX IF NOT EXISTS ix_otel_events_tool ON otel_events(tool_name)",
    "CREATE INDEX IF NOT EXISTS ix_otel_events_mcp_server ON otel_events(mcp_server_name)",
    # otel_metrics -----------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS otel_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        metric_name TEXT,
        metric_type TEXT,
        value REAL,
        session_id TEXT,
        model TEXT,
        timestamp TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_otel_metrics_name_ts ON otel_metrics(metric_name, timestamp)",
    # ops_tasks --------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS ops_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        priority INTEGER DEFAULT 3,
        assigned_skill TEXT,
        model TEXT,
        execution_mode TEXT DEFAULT 'classic',
        scheduled_for TEXT,
        requires_approval INTEGER DEFAULT 0,
        risk_level TEXT DEFAULT 'low',
        dry_run INTEGER DEFAULT 0,
        quadrant TEXT,
        approved_at TEXT,
        session_id TEXT,
        started_at TEXT,
        completed_at TEXT,
        duration_ms INTEGER,
        cost_usd REAL,
        output_summary TEXT,
        error_message TEXT,
        consecutive_failures INTEGER DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_ops_tasks_status_sched ON ops_tasks(status, scheduled_for)",
    "CREATE INDEX IF NOT EXISTS ix_ops_tasks_quadrant ON ops_tasks(quadrant)",
    "CREATE INDEX IF NOT EXISTS ix_ops_tasks_created ON ops_tasks(created_at)",
    # ops_schedules ----------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS ops_schedules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        cron_expression TEXT NOT NULL,
        task_title TEXT NOT NULL,
        task_description TEXT,
        assigned_skill TEXT,
        enabled INTEGER DEFAULT 1,
        next_run_at TEXT,
        last_run_at TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_ops_schedules_next ON ops_schedules(enabled, next_run_at)",
    # ops_decisions ----------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS ops_decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        session_id TEXT,
        prompt TEXT NOT NULL,
        answer TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        answered_at TEXT
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_ops_decisions_session_prompt "
    "ON ops_decisions(session_id, prompt) WHERE session_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS ix_ops_decisions_status ON ops_decisions(status)",
    # ops_inbox --------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS ops_inbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER,
        session_id TEXT,
        direction TEXT NOT NULL,
        body TEXT NOT NULL,
        read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_ops_inbox_unread ON ops_inbox(read, created_at)",
    # activities -------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        detail TEXT,
        metadata TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_activities_event_created ON activities(event_type, created_at)",
    # live_session_state -----------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS live_session_state (
        session_id TEXT PRIMARY KEY,
        state TEXT,
        current_tool TEXT,
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_live_session_updated ON live_session_state(updated_at)",
    # mcp_stats --------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS mcp_stats (
        server TEXT PRIMARY KEY,
        tools INTEGER,
        total_tokens INTEGER,
        error TEXT,
        measured_at TEXT
    )
    """,
    # mcp_schemas ------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS mcp_schemas (
        server TEXT,
        tool TEXT,
        schema_json TEXT,
        tokens INTEGER,
        collected_at TEXT,
        PRIMARY KEY (server, tool)
    )
    """,
    # skills -----------------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS skills (
        name TEXT PRIMARY KEY,
        environment TEXT NOT NULL,
        description TEXT,
        path TEXT,
        autonomy_level TEXT DEFAULT 'review',
        user_invocable INTEGER DEFAULT 0,
        script_codified INTEGER DEFAULT 0
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_skills_environment ON skills(environment)",
    # system_state -----------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    # notification_log -------------------------------------------------------
    """
    CREATE TABLE IF NOT EXISTS notification_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        event_key TEXT NOT NULL,
        sent_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        chat_id TEXT,
        telegram_message_id INTEGER,
        snoozed_until TEXT
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_event "
    "ON notification_log(event_type, event_key, chat_id)",
    # ops_messages + ops_conversations (Telegram message_db) ----------------
    """
    CREATE TABLE IF NOT EXISTS ops_conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL,
        chat_id TEXT NOT NULL,
        title TEXT,
        last_message_at TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_ops_conversations "
    "ON ops_conversations(platform, chat_id)",
    """
    CREATE TABLE IF NOT EXISTS ops_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id INTEGER,
        platform TEXT,
        chat_id TEXT,
        direction TEXT,
        body TEXT,
        external_id TEXT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_ops_messages_conv ON ops_messages(conversation_id, created_at)",
]


def init_schema(conn: Optional[sqlite3.Connection] = None) -> None:
    """Create every table + index. Safe to call repeatedly."""
    own = conn is None
    if own:
        conn = connect()
    try:
        for stmt in _SCHEMA_STATEMENTS:
            conn.execute(stmt)
        # Seed system_state defaults
        conn.execute(
            "INSERT OR IGNORE INTO system_state(key, value) VALUES('emergency_stop', '0')"
        )
        if own:
            conn.commit()
    finally:
        if own:
            conn.close()


# ---------------------------------------------------------------------------
# Small helpers used across the codebase
# ---------------------------------------------------------------------------

def get_state(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    row = conn.execute("SELECT value FROM system_state WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO system_state(key, value, updated_at) VALUES(?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))"
        " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, value),
    )


def record_activity(
    conn: sqlite3.Connection,
    event_type: str,
    detail: Optional[str] = None,
    metadata: Optional[str] = None,
) -> None:
    conn.execute(
        "INSERT INTO activities(event_type, detail, metadata) VALUES(?, ?, ?)",
        (event_type, detail, metadata),
    )


if __name__ == "__main__":
    init_schema()
    with connection(read_only=True) as conn:
        tables = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        print(f"db: {db_path()}")
        print(f"tables ({len(tables)}): {', '.join(tables)}")
