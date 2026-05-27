from __future__ import annotations

"""Per-chat conversation + message log. Uses the main SQLite database."""

import _bootstrap  # noqa: F401
from db import connection


def upsert_conversation(platform: str, chat_id: str, title: str = "") -> int:
    with connection() as conn:
        row = conn.execute(
            "SELECT id FROM ops_conversations WHERE platform=? AND chat_id=?",
            (platform, chat_id),
        ).fetchone()
        if row:
            return row["id"]
        cur = conn.execute(
            "INSERT INTO ops_conversations(platform, chat_id, title) VALUES(?, ?, ?)",
            (platform, chat_id, title),
        )
        return cur.lastrowid


def log_message(platform: str, chat_id: str, direction: str, body: str, external_id: str = "") -> int:
    conv_id = upsert_conversation(platform, chat_id)
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO ops_messages(conversation_id, platform, chat_id, direction, body, external_id)"
            " VALUES(?, ?, ?, ?, ?, ?)",
            (conv_id, platform, chat_id, direction, body, external_id),
        )
        conn.execute(
            "UPDATE ops_conversations SET last_message_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (conv_id,),
        )
        return cur.lastrowid


def last_update_offset() -> int:
    with connection() as conn:
        row = conn.execute(
            "SELECT value FROM system_state WHERE key='telegram_offset'"
        ).fetchone()
    if not row or row["value"] is None:
        return 0
    try:
        return int(row["value"])
    except ValueError:
        return 0


def set_update_offset(offset: int) -> None:
    with connection() as conn:
        conn.execute(
            "INSERT INTO system_state(key, value, updated_at) VALUES('telegram_offset', ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (str(offset),),
        )
