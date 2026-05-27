from __future__ import annotations

"""Merge the 6 OTEL keys into ~/.claude/settings.json.

CRITICAL: only ADD missing keys. Never overwrite existing values. Never touch
the `hooks` array. Always make a timestamped backup first.
"""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple


SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

REQUIRED_KEYS: Dict[str, str] = {
    "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318",
    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",
    "OTEL_METRICS_EXPORTER": "otlp",
    "OTEL_LOGS_EXPORTER": "otlp",
    "OTEL_LOG_TOOL_DETAILS": "1",
}


def _load(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _diff(settings: Dict[str, Any]) -> Tuple[Dict[str, str], Dict[str, str]]:
    env = settings.get("env") or {}
    missing: Dict[str, str] = {}
    existing: Dict[str, str] = {}
    for k, v in REQUIRED_KEYS.items():
        if k in env:
            existing[k] = env[k]
        else:
            missing[k] = v
    return missing, existing


def _backup(path: Path) -> Path:
    if not path.exists():
        return path
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = path.with_suffix(path.suffix + f".bak.{ts}")
    shutil.copy2(path, bak)
    return bak


def _confirm(prompt: str, default_yes: bool = True) -> bool:
    suffix = " [Y/n]" if default_yes else " [y/N]"
    try:
        ans = input(prompt + suffix + ": ").strip().lower()
    except EOFError:
        return default_yes
    if not ans:
        return default_yes
    return ans in ("y", "yes")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    parser.add_argument("--print", action="store_true", help="only show diff, no changes")
    parser.add_argument("--endpoint", default=None,
                        help="override OTEL endpoint (default http://localhost:4318, "
                             "the Docker collector; pass http://localhost:8765 to bypass it)")
    args = parser.parse_args(argv)

    if args.endpoint:
        REQUIRED_KEYS["OTEL_EXPORTER_OTLP_ENDPOINT"] = args.endpoint

    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    settings = _load(SETTINGS_PATH)
    missing, existing = _diff(settings)

    print()
    print("Command Center — OTEL setup")
    print("=" * 40)
    print(f"settings file: {SETTINGS_PATH}")
    if not settings:
        print("(file does not exist yet)")
    print()
    if existing:
        print("Already set:")
        for k, v in existing.items():
            print(f"  {k}={v}")
        print()
    if not missing:
        print("All OTEL keys already present. Nothing to do.")
        return 0
    print("Will add:")
    for k, v in missing.items():
        print(f"  {k}={v}")
    print()

    if args.print:
        return 0
    if not args.yes and not _confirm("Apply changes?", default_yes=True):
        print("Aborted.")
        return 0

    bak = _backup(SETTINGS_PATH)
    if bak.exists() and bak != SETTINGS_PATH:
        print(f"Backed up to: {bak}")
    env = settings.get("env") or {}
    for k, v in missing.items():
        env[k] = v
    settings["env"] = env
    # IMPORTANT: never touch settings.get("hooks") — leave it as-is.
    SETTINGS_PATH.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(f"Merged {len(missing)} key(s) into {SETTINGS_PATH}")
    print()
    print("→ Quit and restart Claude Code so the env vars propagate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
