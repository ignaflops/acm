from __future__ import annotations

"""Deterministic health check. Exits 0 if all green."""

import json
import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Optional


GREEN = "\033[32m"
RED = "\033[31m"
AMBER = "\033[33m"
DIM = "\033[2m"
RESET = "\033[0m"


def ok(msg: str) -> None:
    print(f"  {GREEN}✓{RESET} {msg}")


def warn(msg: str) -> None:
    print(f"  {AMBER}!{RESET} {msg}")


def bad(msg: str) -> None:
    print(f"  {RED}✗{RESET} {msg}")


def section(title: str) -> None:
    print()
    print(f"{DIM}── {title} ──{RESET}")


def main() -> int:
    failures = 0
    warnings = 0

    section("Python toolchain")
    pv = sys.version_info
    if pv >= (3, 10):
        ok(f"Python {pv.major}.{pv.minor}.{pv.micro}")
    elif pv >= (3, 9):
        warn(f"Python {pv.major}.{pv.minor}.{pv.micro} — works but 3.10+ recommended")
        warnings += 1
    else:
        bad(f"Python {pv.major}.{pv.minor} too old (need ≥3.9)")
        failures += 1

    claude = _which("claude")
    if claude:
        ver = _try_command([claude, "--version"])
        ok(f"claude on PATH ({ver or claude})")
    else:
        warn("claude CLI not found — dispatcher cannot run tasks")
        warnings += 1

    section("Claude Code settings + OTEL")
    settings_path = Path.home() / ".claude" / "settings.json"
    if settings_path.exists():
        ok(f"{settings_path}")
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            env = settings.get("env") or {}
            required = ["CLAUDE_CODE_ENABLE_TELEMETRY", "OTEL_EXPORTER_OTLP_ENDPOINT",
                        "OTEL_EXPORTER_OTLP_PROTOCOL", "OTEL_METRICS_EXPORTER",
                        "OTEL_LOGS_EXPORTER", "OTEL_LOG_TOOL_DETAILS"]
            missing = [k for k in required if k not in env]
            if not missing:
                ok("all 6 OTEL keys present")
            else:
                warn(f"missing OTEL keys: {', '.join(missing)} — run `cc setup otel`")
                warnings += 1
            if settings.get("hooks"):
                ok(f"{len(settings['hooks']) if isinstance(settings['hooks'], list) else 'hooks dict'} hook(s) configured")
        except Exception as exc:
            bad(f"settings.json malformed: {exc}")
            failures += 1
    else:
        warn("~/.claude/settings.json does not exist — run `cc setup otel` to create it")
        warnings += 1

    section("Source data")
    projects = Path.home() / ".claude" / "projects"
    if projects.exists():
        count = sum(1 for _ in projects.glob("*/*.jsonl"))
        ok(f"~/.claude/projects/ has {count} JSONL file(s)")
    else:
        warn("~/.claude/projects/ does not exist (no Claude Code sessions yet)")
        warnings += 1

    section("Dashboard server")
    port = int(os.environ.get("PORT", "8765"))
    if _port_open("127.0.0.1", port):
        ok(f"port {port} reachable")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/system/health", timeout=3) as r:
                body = json.loads(r.read())
                ok(f"server uptime: {body['uptime_seconds']:.1f}s · RSS {body['memory_mb']:.1f} MB")
                if body.get("last_otel_received_age_seconds") is None:
                    warn("no OTEL events received yet — enable + restart Claude Code")
                    warnings += 1
                elif body["last_otel_received_age_seconds"] > 600:
                    warn(f"OTEL idle for {body['last_otel_received_age_seconds']:.0f}s")
                    warnings += 1
                else:
                    ok(f"last OTEL event {body['last_otel_received_age_seconds']:.0f}s ago")
                if body.get("dispatcher_daemon_age_seconds") is None:
                    warn("dispatcher heartbeat never recorded — `launchctl list | grep mission-control` to check")
                    warnings += 1
                elif body["dispatcher_daemon_age_seconds"] > 600:
                    warn(f"dispatcher stale ({body['dispatcher_daemon_age_seconds']:.0f}s)")
                    warnings += 1
                else:
                    ok(f"dispatcher heartbeat {body['dispatcher_daemon_age_seconds']:.0f}s ago")
        except Exception as exc:
            bad(f"/api/system/health failed: {exc}")
            failures += 1
    else:
        bad(f"port {port} not reachable — run `cc start`")
        failures += 1

    section("Launchd agents")
    for label in ("com.commandcenter.mission-control", "com.commandcenter.telegram-bot"):
        if _launchctl_loaded(label):
            ok(f"{label} loaded")
        else:
            warn(f"{label} not loaded (optional)")
            warnings += 1

    section("Telegram (optional)")
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        ok("Telegram disabled (no TELEGRAM_BOT_TOKEN set) — fine")
    else:
        try:
            import requests  # noqa: WPS433
            r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=5).json()
            if r.get("ok"):
                ok(f"Telegram bot reachable: @{r['result'].get('username')}")
            else:
                bad(f"Telegram getMe failed: {r.get('description')}")
                failures += 1
        except Exception as exc:
            bad(f"Telegram getMe error: {exc}")
            failures += 1

    print()
    if failures:
        print(f"{RED}FAIL{RESET}: {failures} hard issue(s), {warnings} warning(s).")
        return 1
    if warnings:
        print(f"{AMBER}OK with warnings{RESET}: {warnings} warning(s).")
        return 0
    print(f"{GREEN}All green.{RESET}")
    return 0


def _which(name: str) -> Optional[str]:
    from shutil import which as _w
    return _w(name)


def _try_command(cmd: list[str]) -> Optional[str]:
    try:
        out = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=5)
        return out.stdout.strip().splitlines()[0] if out.stdout else None
    except Exception:
        return None


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def _launchctl_loaded(label: str) -> bool:
    try:
        out = subprocess.run(["launchctl", "list"], check=False, capture_output=True, text=True, timeout=5)
        return label in (out.stdout or "")
    except Exception:
        return False


if __name__ == "__main__":
    sys.exit(main())
