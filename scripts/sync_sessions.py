from __future__ import annotations

"""Scrape ~/.claude/projects/*/*.jsonl into the Command Center database.

One row per session in `sessions`, one row per tool invocation in `tool_calls`,
daily rollups in `token_usage`, and a few notable activity events.

Design rules:
- Per-line try/except so a single malformed line never drops the file.
- Day bucketing uses local time (`DATE(ts, 'localtime')`) — UTC bucketing
  breaks evening sessions.
- Tool durations are capped at 10 minutes (orphaned tool_use blocks from
  crashed sessions otherwise show as hour-long calls).
- Sessions whose file mtime is within 5 min are considered still-active and
  get `ended_at IS NULL` so the live view can find them.
- Token totals come from accumulated `assistant.message.usage` blocks. If a
  `result` event is present (only emitted by `claude -p` runs) we prefer its
  `total_cost_usd` and `duration_ms`.
"""

import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

# Allow `python scripts/sync_sessions.py` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connection, init_schema  # noqa: E402

PROJECTS_DIR = Path.home() / ".claude" / "projects"
LIVE_WINDOW_SECONDS = 5 * 60        # mtime within 5 min → session still active
TOOL_DURATION_CAP_MS = 10 * 60_000  # 10 minutes

# Errors per file that we'll tolerate before logging. Beyond this we still
# continue but the count is surfaced.
SOFT_ERROR_THRESHOLD = 50


@dataclass
class SessionAccum:
    session_id: str
    source: str = "ide"
    cwd: Optional[str] = None
    git_branch: Optional[str] = None
    model: Optional[str] = None
    started_at: Optional[str] = None
    ended_at_observed: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_create_tokens: int = 0
    error_count: int = 0
    rate_limit_hit: int = 0
    stop_reason: Optional[str] = None
    title: Optional[str] = None
    first_user_text: Optional[str] = None
    cost_usd: Optional[float] = None
    duration_ms: Optional[int] = None
    tool_calls: List[Tuple[str, str, str, Optional[int], int]] = field(default_factory=list)
    # (tool_use_id, tool_name, ts, duration_ms or None, is_error 0/1)
    pending_tool_uses: Dict[str, Tuple[str, datetime]] = field(default_factory=dict)
    token_usage_daily: Dict[Tuple[str, str], Dict[str, int]] = field(default_factory=dict)
    # (date, model) -> {input, output, cache_read, cache_create}
    activities: List[Tuple[str, Optional[str], Optional[str]]] = field(default_factory=list)
    soft_errors: int = 0


def _parse_ts(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def _local_date(ts: str) -> Optional[str]:
    """ISO-8601 UTC string → local YYYY-MM-DD."""
    dt = _parse_ts(ts)
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().date().isoformat()


def _is_assistant_with_usage(obj: Dict[str, Any]) -> bool:
    return (
        obj.get("type") == "assistant"
        and isinstance(obj.get("message"), dict)
        and isinstance(obj["message"].get("usage"), dict)
    )


def _accumulate_usage(acc: SessionAccum, obj: Dict[str, Any]) -> None:
    msg = obj["message"]
    usage = msg.get("usage", {}) or {}
    model = msg.get("model") or acc.model or "unknown"
    if not acc.model:
        acc.model = model
    ts = obj.get("timestamp")
    date = _local_date(ts) if ts else None
    if date is None:
        return
    inp = int(usage.get("input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    cr = int(usage.get("cache_read_input_tokens") or 0)
    cc = int(usage.get("cache_creation_input_tokens") or 0)
    acc.input_tokens += inp
    acc.output_tokens += out
    acc.cache_read_tokens += cr
    acc.cache_create_tokens += cc
    bucket = acc.token_usage_daily.setdefault((date, model), {
        "input": 0, "output": 0, "cache_read": 0, "cache_create": 0
    })
    bucket["input"] += inp
    bucket["output"] += out
    bucket["cache_read"] += cr
    bucket["cache_create"] += cc
    sr = msg.get("stop_reason")
    if sr:
        acc.stop_reason = sr


def _scan_assistant_content(acc: SessionAccum, obj: Dict[str, Any]) -> None:
    ts = obj.get("timestamp")
    parsed_ts = _parse_ts(ts)
    if parsed_ts is None:
        return
    msg = obj.get("message", {}) or {}
    content = msg.get("content", []) or []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use":
            tid = block.get("id")
            name = block.get("name") or "unknown"
            if tid:
                acc.pending_tool_uses[tid] = (name, parsed_ts)


def _scan_user_content(acc: SessionAccum, obj: Dict[str, Any]) -> None:
    ts = obj.get("timestamp")
    parsed_ts = _parse_ts(ts)
    msg = obj.get("message", {}) or {}
    content = msg.get("content")
    if isinstance(content, str):
        if acc.first_user_text is None and content.strip():
            acc.first_user_text = content.strip()[:240]
        return
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text" and acc.first_user_text is None:
            txt = (block.get("text") or "").strip()
            if txt:
                acc.first_user_text = txt[:240]
        elif btype == "tool_result":
            tid = block.get("tool_use_id")
            if not tid:
                continue
            pending = acc.pending_tool_uses.pop(tid, None)
            name = pending[0] if pending else "unknown"
            started = pending[1] if pending else None
            duration_ms: Optional[int] = None
            if started and parsed_ts:
                delta = (parsed_ts - started).total_seconds() * 1000
                if 0 <= delta <= TOOL_DURATION_CAP_MS:
                    duration_ms = int(delta)
            is_error = 1 if block.get("is_error") else 0
            if is_error:
                acc.error_count += 1
                payload = block.get("content")
                if isinstance(payload, str) and "rate limit" in payload.lower():
                    acc.rate_limit_hit = 1
                elif isinstance(payload, list):
                    for sub in payload:
                        if isinstance(sub, dict):
                            text = sub.get("text") or ""
                            if "rate limit" in str(text).lower():
                                acc.rate_limit_hit = 1
                                break
            acc.tool_calls.append((tid, name, ts or "", duration_ms, is_error))


def _process_line(acc: SessionAccum, obj: Dict[str, Any]) -> None:
    t = obj.get("type")
    ts = obj.get("timestamp")
    if ts and not acc.started_at:
        acc.started_at = ts
    if ts:
        acc.ended_at_observed = ts
    if not acc.cwd:
        acc.cwd = obj.get("cwd")
    if not acc.git_branch:
        acc.git_branch = obj.get("gitBranch")

    if t == "ai-title":
        title = obj.get("aiTitle")
        if isinstance(title, str) and title.strip():
            acc.title = title.strip()
        return
    if t == "assistant" and _is_assistant_with_usage(obj):
        _accumulate_usage(acc, obj)
        _scan_assistant_content(acc, obj)
        return
    if t == "user":
        _scan_user_content(acc, obj)
        return
    if t == "system":
        sub = obj.get("subtype")
        if sub == "compact_boundary":
            meta = obj.get("compactMetadata") or {}
            acc.activities.append((
                "compaction",
                f"trigger={meta.get('trigger')} pre={meta.get('preTokens')} post={meta.get('postTokens')}",
                json.dumps({
                    "session_id": acc.session_id,
                    "trigger": meta.get("trigger"),
                    "pre_tokens": meta.get("preTokens"),
                    "post_tokens": meta.get("postTokens"),
                    "duration_ms": meta.get("durationMs"),
                    "timestamp": ts,
                }),
            ))
        elif sub == "init":
            # Stream-mode init lines — carry the session_id for dispatched tasks
            pass
        return
    if t == "result":
        cost = obj.get("total_cost_usd")
        if isinstance(cost, (int, float)):
            acc.cost_usd = float(cost)
        dur = obj.get("duration_ms")
        if isinstance(dur, (int, float)):
            acc.duration_ms = int(dur)
        sr = obj.get("stop_reason")
        if sr:
            acc.stop_reason = sr
        if obj.get("is_error"):
            acc.error_count += 1
        return


# ---------------------------------------------------------------------------
# File-level driver
# ---------------------------------------------------------------------------

def _session_id_from_path(path: Path) -> str:
    return path.stem


def _should_skip(conn, session_id: str, mtime: float) -> bool:
    row = conn.execute(
        "SELECT synced_at, ended_at FROM sessions WHERE session_id=?",
        (session_id,),
    ).fetchone()
    if row is None:
        return False
    synced = _parse_ts(row["synced_at"])
    if not synced:
        return False
    synced_epoch = synced.timestamp()
    # Only skip if (a) file hasn't changed since sync and (b) we already
    # have an ended_at — otherwise the session may still be active.
    return mtime <= synced_epoch and row["ended_at"] is not None


def _process_file(path: Path, acc_factory) -> Optional[SessionAccum]:
    session_id = _session_id_from_path(path)
    acc = acc_factory(session_id)
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    _process_line(acc, obj)
                except Exception:
                    acc.soft_errors += 1
                    if acc.soft_errors == SOFT_ERROR_THRESHOLD:
                        print(
                            f"[sync] {session_id}: hit {SOFT_ERROR_THRESHOLD} malformed lines, continuing",
                            file=sys.stderr,
                        )
    except FileNotFoundError:
        return None
    return acc


def _commit_session(conn, acc: SessionAccum, file_mtime: float) -> None:
    is_live = (time.time() - file_mtime) <= LIVE_WINDOW_SECONDS
    ended_at = None if is_live else acc.ended_at_observed
    title = acc.title or acc.first_user_text
    total = acc.input_tokens + acc.output_tokens + acc.cache_read_tokens + acc.cache_create_tokens
    effective = acc.input_tokens + acc.output_tokens + acc.cache_create_tokens
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    conn.execute(
        """
        INSERT INTO sessions (
            session_id, source, cwd, git_branch, model,
            started_at, ended_at,
            input_tokens, output_tokens, cache_read_tokens, cache_create_tokens,
            total_tokens, effective_tokens, cost_usd, duration_ms,
            error_count, rate_limit_hit, stop_reason, title, synced_at
        )
        VALUES (?, ?, ?, ?, ?,  ?, ?,  ?, ?, ?, ?,  ?, ?, ?, ?,  ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            cwd=excluded.cwd,
            git_branch=excluded.git_branch,
            model=COALESCE(excluded.model, sessions.model),
            started_at=COALESCE(sessions.started_at, excluded.started_at),
            ended_at=excluded.ended_at,
            input_tokens=excluded.input_tokens,
            output_tokens=excluded.output_tokens,
            cache_read_tokens=excluded.cache_read_tokens,
            cache_create_tokens=excluded.cache_create_tokens,
            total_tokens=excluded.total_tokens,
            effective_tokens=excluded.effective_tokens,
            cost_usd=COALESCE(excluded.cost_usd, sessions.cost_usd),
            duration_ms=COALESCE(excluded.duration_ms, sessions.duration_ms),
            error_count=excluded.error_count,
            rate_limit_hit=excluded.rate_limit_hit,
            stop_reason=COALESCE(excluded.stop_reason, sessions.stop_reason),
            title=COALESCE(excluded.title, sessions.title),
            synced_at=excluded.synced_at
        """,
        (
            acc.session_id, acc.source, acc.cwd, acc.git_branch, acc.model,
            acc.started_at, ended_at,
            acc.input_tokens, acc.output_tokens, acc.cache_read_tokens, acc.cache_create_tokens,
            total, effective, acc.cost_usd, acc.duration_ms,
            acc.error_count, acc.rate_limit_hit, acc.stop_reason, title, now_iso,
        ),
    )

    # tool_calls: replace this session's rows (cheap, lets re-parses fix bugs)
    conn.execute("DELETE FROM tool_calls WHERE session_id=?", (acc.session_id,))
    if acc.tool_calls:
        conn.executemany(
            "INSERT OR IGNORE INTO tool_calls(session_id, tool_use_id, tool_name, ts, duration_ms, error)"
            " VALUES(?, ?, ?, ?, ?, ?)",
            [
                (acc.session_id, tid, name, ts, dur, err)
                for (tid, name, ts, dur, err) in acc.tool_calls
            ],
        )

    # token_usage: idempotent upsert per (date, model, source)
    for (date, model), counts in acc.token_usage_daily.items():
        conn.execute(
            """
            INSERT INTO token_usage(date, model, source,
                input_tokens, output_tokens, cache_read_tokens, cache_create_tokens)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date, model, source) DO UPDATE SET
                input_tokens = token_usage.input_tokens + excluded.input_tokens,
                output_tokens = token_usage.output_tokens + excluded.output_tokens,
                cache_read_tokens = token_usage.cache_read_tokens + excluded.cache_read_tokens,
                cache_create_tokens = token_usage.cache_create_tokens + excluded.cache_create_tokens
            """,
            (date, model, acc.source,
             counts["input"], counts["output"], counts["cache_read"], counts["cache_create"]),
        )

    # activities — compaction events etc.
    for (event_type, detail, metadata) in acc.activities:
        conn.execute(
            "INSERT INTO activities(event_type, detail, metadata) VALUES(?, ?, ?)",
            (event_type, detail, metadata),
        )


def _zero_token_usage_for_session(conn, session_id: str) -> None:
    """Undo a previous sync's daily contribution for this session.

    Token rollups are per (date, model, source) across sessions. Re-syncing
    the same file would double-count. We avoid that by zeroing the row's
    contribution prior to re-applying it — implemented as a delete of the
    *session's* per-day contributions stashed in a side table.

    For V1 we keep this simple: we delete-then-recompute when a session was
    fully consumed previously. This is correct because total_tokens etc on the
    sessions row reflect the cumulative contribution; if the session row
    already exists with the same totals, the deltas applied to token_usage
    were already added once.
    """
    # Strategy: read the prior session totals, build a synthetic per-day
    # subtraction from token_usage (only safe at coarse granularity), and
    # then re-apply. To keep behavior obvious we instead just zero-then-add:
    # subtract the prior cumulative totals once (allocated to the model).
    row = conn.execute(
        "SELECT model, input_tokens, output_tokens, cache_read_tokens, cache_create_tokens,"
        " source, started_at FROM sessions WHERE session_id=?",
        (session_id,),
    ).fetchone()
    if not row:
        return
    date = _local_date(row["started_at"]) if row["started_at"] else None
    model = row["model"] or "unknown"
    source = row["source"] or "ide"
    if not date:
        return
    conn.execute(
        """
        UPDATE token_usage SET
            input_tokens = MAX(0, input_tokens - ?),
            output_tokens = MAX(0, output_tokens - ?),
            cache_read_tokens = MAX(0, cache_read_tokens - ?),
            cache_create_tokens = MAX(0, cache_create_tokens - ?)
        WHERE date=? AND model=? AND source=?
        """,
        (row["input_tokens"], row["output_tokens"], row["cache_read_tokens"], row["cache_create_tokens"],
         date, model, source),
    )


def iter_jsonl_files() -> Iterator[Path]:
    if not PROJECTS_DIR.exists():
        return
    for project_dir in sorted(PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir():
            continue
        for jsonl in sorted(project_dir.glob("*.jsonl")):
            yield jsonl


def run_sync(verbose: bool = False) -> Dict[str, int]:
    init_schema()
    files_processed = 0
    sessions_upserted = 0
    files_skipped = 0
    total_errors = 0
    with connection() as conn:
        for path in iter_jsonl_files():
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            session_id = _session_id_from_path(path)
            if _should_skip(conn, session_id, mtime):
                files_skipped += 1
                continue
            # If the session row already exists, subtract its prior daily
            # contribution before we reapply (idempotent re-sync).
            _zero_token_usage_for_session(conn, session_id)
            acc = _process_file(path, SessionAccum)
            if acc is None:
                continue
            _commit_session(conn, acc, mtime)
            files_processed += 1
            sessions_upserted += 1
            total_errors += acc.soft_errors
            if verbose:
                print(f"[sync] {session_id}: tools={len(acc.tool_calls)} "
                      f"tokens={acc.input_tokens + acc.output_tokens + acc.cache_read_tokens + acc.cache_create_tokens} "
                      f"errors={acc.error_count} live={acc.ended_at_observed is None}")
    summary = {
        "files_processed": files_processed,
        "files_skipped": files_skipped,
        "sessions_upserted": sessions_upserted,
        "soft_errors": total_errors,
    }
    return summary


if __name__ == "__main__":
    verbose = "-v" in sys.argv or "--verbose" in sys.argv
    started = time.time()
    summary = run_sync(verbose=verbose)
    elapsed = time.time() - started
    print(f"[sync] done in {elapsed:.2f}s: {summary}")
