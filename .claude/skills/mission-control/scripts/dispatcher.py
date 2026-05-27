from __future__ import annotations

"""Mission Control dispatcher.

Runs as a child of `heartbeat.py` (launchd, every 120s). Picks up to
MAX_CONCURRENT pending tasks, spawns `claude -p` children, and drives them
to completion. Two execution modes:

  - classic: one-shot, headless `claude -p '<prompt>'`. Captures stdout into
    `output_summary`. Best for fire-and-forget work.
  - stream:  `claude -p '<prompt>' --output-format stream-json --input-format stream-json`.
    Parses every JSON line, scans assistant text for DECISION:/INBOX: markers,
    polls a per-session queue file for user follow-ups, and injects them
    into stdin as `{"type":"user","message":{"role":"user","content":"..."}}`.

PID markers
-----------
For every spawned child we write `.tmp/mission-control-queue/pids/<pid>` so
the emergency-stop endpoint can identify dispatched processes safely. The
file is removed in `finally` clauses on every exit path.

Marker grammar
--------------
We scan assistant text line-by-line, skipping triple-backtick fenced regions:

    DECISION: <one-line question>
    INBOX: <one-line message>

The DECISION marker blocks the run until the user answers via
`POST /api/decisions/{id}/answer` (which writes to the queue file). INBOX is
non-blocking — agent → user notification.
"""

import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import _bootstrap  # noqa: F401  (must precede db import)
from db import connection, get_state, install_dir
import task_tracker
import skill_router
import requests


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT", "3"))
TASK_TIMEOUT_SECONDS = int(os.environ.get("TASK_TIMEOUT_SECONDS", "1800"))
DECISION_POLL_SECONDS = float(os.environ.get("DECISION_POLL_SECONDS", "2.0"))
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8765")
OTEL_COLLECTOR_URL = os.environ.get("OTEL_COLLECTOR_URL", "http://127.0.0.1:4318")

INSTALL_DIR = install_dir()
QUEUE_DIR = INSTALL_DIR / ".tmp" / "mission-control-queue"
PIDS_DIR = QUEUE_DIR / "pids"
QUEUE_DIR.mkdir(parents=True, exist_ok=True)
PIDS_DIR.mkdir(parents=True, exist_ok=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ---------------------------------------------------------------------------
# PID marker lifecycle
# ---------------------------------------------------------------------------

def _mark_child_pid(pid: int, meta: Dict[str, Any]) -> Path:
    PIDS_DIR.mkdir(parents=True, exist_ok=True)
    path = PIDS_DIR / str(pid)
    payload = {"pid": pid, "spawned_at": _now_iso(), **meta}
    path.write_text(json.dumps(payload))
    return path


def _unmark_child_pid(pid: int) -> None:
    try:
        (PIDS_DIR / str(pid)).unlink()
    except FileNotFoundError:
        pass


def _sweep_stale_pids() -> int:
    PIDS_DIR.mkdir(parents=True, exist_ok=True)
    cleared = 0
    for entry in PIDS_DIR.iterdir():
        if not entry.is_file():
            continue
        try:
            pid = int(entry.name)
        except ValueError:
            entry.unlink(missing_ok=True)
            cleared += 1
            continue
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, PermissionError):
            entry.unlink(missing_ok=True)
            cleared += 1
    return cleared


# ---------------------------------------------------------------------------
# Marker parsing
# ---------------------------------------------------------------------------

DECISION_RE = re.compile(r"^\s*DECISION:\s*(.+?)\s*$")
INBOX_RE = re.compile(r"^\s*INBOX:\s*(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*```")


def parse_markers(text: str) -> Tuple[List[str], List[str]]:
    """Return (decisions, inbox_messages). Fence-aware (skips ```...``` regions)."""
    decisions: List[str] = []
    inbox: List[str] = []
    in_fence = False
    for line in (text or "").splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = DECISION_RE.match(line)
        if m:
            decisions.append(m.group(1))
            continue
        m = INBOX_RE.match(line)
        if m:
            inbox.append(m.group(1))
    return decisions, inbox


# ---------------------------------------------------------------------------
# Dashboard interactions (best-effort HTTP)
# ---------------------------------------------------------------------------

def _post_decision(session_id: str, prompt: str, task_id: Optional[int]) -> Optional[int]:
    try:
        resp = requests.post(
            f"{DASHBOARD_URL}/api/decisions",
            json={"session_id": session_id, "prompt": prompt, "task_id": task_id},
            timeout=5,
        )
        if resp.status_code == 200:
            data = resp.json()
            return data.get("id")
    except Exception:
        pass
    return None


def _post_inbox(session_id: str, body: str, task_id: Optional[int]) -> None:
    try:
        requests.post(
            f"{DASHBOARD_URL}/api/inbox",
            json={"session_id": session_id, "body": body, "task_id": task_id,
                  "direction": "agent_to_user"},
            timeout=5,
        )
    except Exception:
        pass


def _await_decision_answer(decision_id: int, timeout_seconds: int) -> Optional[str]:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        with connection(read_only=True) as conn:
            row = conn.execute(
                "SELECT answer, status FROM ops_decisions WHERE id=?",
                (decision_id,),
            ).fetchone()
        if row and row["status"] == "answered":
            return row["answer"]
        time.sleep(DECISION_POLL_SECONDS)
    return None


# ---------------------------------------------------------------------------
# Skill resolution + env build
# ---------------------------------------------------------------------------

def _resolve_skill(title: str, description: str, hint: Optional[str]) -> Optional[Dict[str, Any]]:
    with connection(read_only=True) as conn:
        skills = [dict(r) for r in conn.execute("SELECT name, description, autonomy_level FROM skills")]
    if not skills:
        return None
    if hint:
        for s in skills:
            if s["name"] == hint:
                return s
    # If no hint, optionally call Haiku to pick
    picked = skill_router.pick_skill(title, description or "", skills)
    if picked:
        for s in skills:
            if s["name"] == picked:
                return s
    return None


def _resolve_model(task: Dict[str, Any], skill: Optional[Dict[str, Any]]) -> Optional[str]:
    if task.get("model"):
        return task["model"]
    if skill and skill.get("description"):
        # Cheap heuristic: skill frontmatter could carry a "model:" line.
        m = re.search(r"^model:\s*(\S+)\s*$", skill.get("description", ""), re.MULTILINE)
        if m:
            return m.group(1)
    env_model = os.environ.get("MISSION_CONTROL_DEFAULT_MODEL")
    if env_model:
        return env_model
    return None


def _build_env(task: Dict[str, Any]) -> Dict[str, str]:
    env = os.environ.copy()
    env["CLAUDE_CODE_ENABLE_TELEMETRY"] = "1"
    env.setdefault("OTEL_EXPORTER_OTLP_ENDPOINT", DASHBOARD_URL)
    env.setdefault("OTEL_EXPORTER_OTLP_PROTOCOL", "http/json")
    env.setdefault("OTEL_METRICS_EXPORTER", "otlp")
    env.setdefault("OTEL_LOGS_EXPORTER", "otlp")
    env.setdefault("OTEL_LOG_TOOL_DETAILS", "1")
    env["OPS_DISPATCHED"] = "1"
    env["OPS_TASK_ID"] = str(task["id"])
    return env


# ---------------------------------------------------------------------------
# Classic mode: one-shot claude -p
# ---------------------------------------------------------------------------

def _run_classic(task: Dict[str, Any]) -> None:
    cmd: List[str] = ["claude", "-p", task.get("description") or task["title"]]
    model = _resolve_model(task, None)
    if model:
        cmd.extend(["--model", model])
    env = _build_env(task)
    started = time.time()
    proc = subprocess.Popen(
        cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
    )
    marker = _mark_child_pid(proc.pid, {"task_id": task["id"], "mode": "classic"})
    try:
        try:
            out_b, err_b = proc.communicate(timeout=TASK_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            out_b, err_b = proc.communicate()
            task_tracker.fail_task(
                task["id"],
                error_message=f"timeout after {TASK_TIMEOUT_SECONDS}s",
                duration_ms=int((time.time() - started) * 1000),
            )
            return
        duration_ms = int((time.time() - started) * 1000)
        out = (out_b or b"").decode("utf-8", errors="replace")
        err = (err_b or b"").decode("utf-8", errors="replace")
        if proc.returncode == 0:
            task_tracker.complete_task(
                task["id"],
                output_summary=out[:8000],
                duration_ms=duration_ms,
            )
        else:
            task_tracker.fail_task(
                task["id"],
                error_message=(err or out)[:4000] or f"exit {proc.returncode}",
                duration_ms=duration_ms,
            )
    finally:
        _unmark_child_pid(proc.pid)
        try:
            marker.unlink(missing_ok=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Stream mode: --output-format stream-json
# ---------------------------------------------------------------------------

def _drain_stream(stream, q: queue.Queue, source: str) -> None:
    try:
        for raw in iter(stream.readline, b""):
            q.put((source, raw))
    finally:
        try:
            stream.close()
        except Exception:
            pass


def _stream_inject(stdin, payload: Dict[str, Any]) -> None:
    if stdin.closed:
        return
    try:
        stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        stdin.flush()
    except Exception:
        pass


def _run_stream(task: Dict[str, Any]) -> None:
    prompt = task.get("description") or task["title"]
    cmd: List[str] = [
        "claude", "-p", prompt,
        "--output-format", "stream-json",
        "--input-format", "stream-json",
        "--verbose",
    ]
    model = _resolve_model(task, None)
    if model:
        cmd.extend(["--model", model])
    env = _build_env(task)
    started = time.time()
    proc = subprocess.Popen(
        cmd, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        bufsize=0, start_new_session=True,
    )
    marker = _mark_child_pid(proc.pid, {"task_id": task["id"], "mode": "stream"})

    q: queue.Queue = queue.Queue()
    threading.Thread(target=_drain_stream, args=(proc.stdout, q, "stdout"), daemon=True).start()
    threading.Thread(target=_drain_stream, args=(proc.stderr, q, "stderr"), daemon=True).start()

    session_id: Optional[str] = None
    queue_file = QUEUE_DIR / f"<pending>.jsonl"
    queue_offset = 0
    decisions_seen: set = set()
    output_capture: List[str] = []
    error_capture: List[str] = []
    deadline = time.time() + TASK_TIMEOUT_SECONDS

    try:
        while True:
            if time.time() > deadline:
                proc.kill()
                task_tracker.fail_task(
                    task["id"],
                    error_message=f"stream task timeout after {TASK_TIMEOUT_SECONDS}s",
                    duration_ms=int((time.time() - started) * 1000),
                )
                return

            # Poll for queue follow-ups
            if session_id and queue_file.exists():
                try:
                    with queue_file.open("r", encoding="utf-8") as fh:
                        fh.seek(queue_offset)
                        chunk = fh.read()
                        queue_offset = fh.tell()
                    for line in chunk.splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        # Three kinds of queue entries: text follow-up, decision answer, inbox reply
                        text = obj.get("text") or obj.get("answer") or obj.get("inbox_reply")
                        if not text:
                            continue
                        _stream_inject(proc.stdin, {
                            "type": "user",
                            "message": {"role": "user", "content": text},
                        })
                except FileNotFoundError:
                    pass
                except Exception:
                    pass

            try:
                source, raw = q.get(timeout=0.5)
            except queue.Empty:
                if proc.poll() is not None:
                    break
                continue

            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if source == "stderr":
                error_capture.append(line)
                continue
            try:
                obj = json.loads(line)
            except Exception:
                output_capture.append(line)
                continue

            t = obj.get("type")
            sub = obj.get("subtype")
            if t == "system" and sub == "init" and not session_id:
                session_id = obj.get("session_id") or obj.get("sessionId")
                if session_id:
                    task_tracker.attach_session_id(task["id"], session_id)
                    queue_file = QUEUE_DIR / f"{session_id}.jsonl"
            elif t == "assistant":
                msg = obj.get("message", {}) or {}
                for block in msg.get("content", []) or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text":
                        text = block.get("text") or ""
                        if not text:
                            continue
                        output_capture.append(text)
                        decisions, inbox_msgs = parse_markers(text)
                        for prompt_text in decisions:
                            key = (session_id or "?", prompt_text)
                            if key in decisions_seen:
                                continue
                            decisions_seen.add(key)
                            if not session_id:
                                continue
                            decision_id = _post_decision(session_id, prompt_text, task["id"])
                            if decision_id is None:
                                continue
                            answer = _await_decision_answer(decision_id, TASK_TIMEOUT_SECONDS)
                            if answer is not None:
                                _stream_inject(proc.stdin, {
                                    "type": "user",
                                    "message": {"role": "user", "content": answer},
                                })
                        for inbox_text in inbox_msgs:
                            if not session_id:
                                continue
                            _post_inbox(session_id, inbox_text, task["id"])
            elif t == "result":
                cost = obj.get("total_cost_usd")
                dur_ms = obj.get("duration_ms")
                if obj.get("is_error"):
                    task_tracker.fail_task(
                        task["id"],
                        error_message=(obj.get("error") or "result reported error")[:4000],
                        duration_ms=int(dur_ms or (time.time() - started) * 1000),
                        cost_usd=float(cost) if cost is not None else None,
                    )
                    return
                task_tracker.complete_task(
                    task["id"],
                    output_summary="\n".join(output_capture)[-8000:],
                    cost_usd=float(cost) if cost is not None else None,
                    duration_ms=int(dur_ms or (time.time() - started) * 1000),
                )
                return

        # Drained — fall through to final disposition
        duration_ms = int((time.time() - started) * 1000)
        if proc.returncode == 0:
            task_tracker.complete_task(
                task["id"],
                output_summary="\n".join(output_capture)[-8000:],
                duration_ms=duration_ms,
            )
        else:
            err = "\n".join(error_capture)[-4000:] or f"exit {proc.returncode}"
            task_tracker.fail_task(task["id"], error_message=err, duration_ms=duration_ms)
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        _unmark_child_pid(proc.pid)
        try:
            marker.unlink(missing_ok=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Top-level orchestration
# ---------------------------------------------------------------------------

def _autonomy_decision(task: Dict[str, Any]) -> str:
    """Returns 'run', 'await_approval' or 'skip'."""
    if task.get("requires_approval"):
        return "await_approval"
    skill_name = task.get("assigned_skill")
    if not skill_name:
        return "run"
    with connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT autonomy_level FROM skills WHERE name=?", (skill_name,)
        ).fetchone()
    level = row["autonomy_level"] if row else "review"
    if level == "auto":
        return "run"
    if level == "manual":
        return "await_approval"
    # 'review' → also await approval, surface in dashboard
    return "await_approval"


def run_once(max_tasks: int = MAX_CONCURRENT) -> Dict[str, Any]:
    with connection(read_only=True) as conn:
        if get_state(conn, "emergency_stop") == "1":
            return {"skipped": True, "reason": "emergency_stop"}

    cleared = _sweep_stale_pids()
    pending = task_tracker.list_pending(limit=max_tasks)
    promoted = 0
    ran = 0
    for task in pending:
        decision = _autonomy_decision(task)
        if decision == "await_approval":
            task_tracker.update_task(task["id"], status="awaiting_approval")
            promoted += 1
            continue
        claimed = task_tracker.claim_pending(task["id"])
        if not claimed:
            continue
        try:
            if claimed.get("execution_mode") == "stream":
                _run_stream(claimed)
            else:
                _run_classic(claimed)
            ran += 1
        except Exception as exc:  # noqa: BLE001
            task_tracker.fail_task(claimed["id"], error_message=f"dispatcher error: {exc}"[:4000])
    return {"ran": ran, "promoted": promoted, "stale_cleared": cleared}


if __name__ == "__main__":
    import json as _json
    print(_json.dumps(run_once(), indent=2))
