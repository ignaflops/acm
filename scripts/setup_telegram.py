from __future__ import annotations

"""Interactive wizard for the Telegram bridge.

Flow:
  1. Show BotFather instructions + link.
  2. Prompt for the bot token.
  3. Show how to find chat id (@userinfobot).
  4. Prompt for chat id.
  5. Test sendMessage with a ✓ greeting. Abort with clear error if fail.
  6. Update .claude/skills/telegram/references/messaging.yaml with the user_id.
  7. Append TELEGRAM_BOT_TOKEN + TELEGRAM_DASH_CHAT_ID to .env (chmod 600).
  8. Remind to restart the server + telegram launchd agent.
"""

import os
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import install_dir  # noqa: E402

import requests
import yaml


GREETING = "✓ Command Center is wired up."


def _read(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        return default or ""
    return value or (default or "")


def _test_token(token: str, chat_id: str) -> tuple[bool, str]:
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": GREETING}, timeout=10,
        )
        body = resp.json()
        if body.get("ok"):
            return True, "ok"
        return False, str(body.get("description") or body)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _update_allow_list(user_id: int, chat_id: int, repo_root: Path) -> None:
    yaml_path = repo_root / ".claude" / "skills" / "telegram" / "references" / "messaging.yaml"
    yaml_path.parent.mkdir(parents=True, exist_ok=True)
    data = {"allowed_user_ids": [], "allowed_chat_ids": []}
    if yaml_path.exists():
        try:
            existing = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            data["allowed_user_ids"] = list(existing.get("allowed_user_ids") or [])
            data["allowed_chat_ids"] = list(existing.get("allowed_chat_ids") or [])
        except Exception:
            pass
    if user_id and user_id not in data["allowed_user_ids"]:
        data["allowed_user_ids"].append(user_id)
    if chat_id and chat_id not in data["allowed_chat_ids"]:
        data["allowed_chat_ids"].append(chat_id)
    yaml_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _append_env(install: Path, token: str, chat_id: str) -> Path:
    env_path = install / ".env"
    existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    lines = existing.splitlines()
    keep = [ln for ln in lines if not ln.startswith("TELEGRAM_BOT_TOKEN=") and not ln.startswith("TELEGRAM_DASH_CHAT_ID=")]
    keep.append(f"TELEGRAM_BOT_TOKEN={token}")
    keep.append(f"TELEGRAM_DASH_CHAT_ID={chat_id}")
    env_path.write_text("\n".join(keep) + "\n", encoding="utf-8")
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass
    return env_path


def main() -> int:
    install = install_dir()
    repo_root = Path(__file__).resolve().parent.parent

    print()
    print("Command Center — Telegram setup")
    print("=" * 40)
    print()
    print("1. Open Telegram and chat @BotFather → /newbot")
    print("   https://t.me/BotFather")
    print()
    token = _read("Paste your bot token (e.g. 1234:AAA...)")
    if not token:
        print("Aborted — no token.", file=sys.stderr)
        return 1
    print()
    print("2. Chat your bot once. Then open @userinfobot to find your chat id.")
    print("   https://t.me/userinfobot")
    print()
    chat_id_str = _read("Paste your chat id (numeric)")
    if not chat_id_str:
        print("Aborted — no chat id.", file=sys.stderr)
        return 1
    try:
        chat_id_int = int(chat_id_str)
    except ValueError:
        print(f"Chat id must be numeric, got {chat_id_str}", file=sys.stderr)
        return 1
    print()
    print("Sending a test message...")
    ok, detail = _test_token(token, chat_id_str)
    if not ok:
        print(f"FAILED: {detail}", file=sys.stderr)
        print("Common causes: wrong token, bot blocked, never messaged the bot from this chat id.",
              file=sys.stderr)
        return 2
    print("✓ Test message sent — check your Telegram.")

    user_id_str = _read("Your Telegram user id (defaults to chat id for DMs)", default=str(chat_id_int))
    try:
        user_id_int = int(user_id_str)
    except ValueError:
        user_id_int = chat_id_int

    _update_allow_list(user_id_int, chat_id_int, repo_root)
    env_path = _append_env(install, token, chat_id_str)

    print()
    print(f"Wrote TELEGRAM_BOT_TOKEN + TELEGRAM_DASH_CHAT_ID to {env_path}")
    print("Updated allow-list in .claude/skills/telegram/references/messaging.yaml")
    print()
    print("Next:")
    print("  cc restart                                  # so the notifier loop sees the new env")
    print("  launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.commandcenter.telegram-bot.plist")
    print("    (if you want the long-poll handler to start)")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
