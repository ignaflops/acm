from __future__ import annotations

"""Long-poll getUpdates and dispatch to telegram_bot.process_update."""

import os
import sys
import time

import _bootstrap  # noqa: F401
import telegram_send
import telegram_bot
import message_db


def main() -> int:
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        print("[telegram-handler] TELEGRAM_BOT_TOKEN not set; idling.", file=sys.stderr)
        # Sleep forever; launchd KeepAlive will restart us if config arrives later.
        while True:
            time.sleep(3600)
    offset = message_db.last_update_offset()
    print(f"[telegram-handler] starting at offset {offset}", file=sys.stderr)
    while True:
        try:
            payload = telegram_send.get_updates(offset=offset + 1 if offset else None, timeout=25)
        except Exception as exc:  # noqa: BLE001
            print(f"[telegram-handler] poll error: {exc}", file=sys.stderr)
            time.sleep(5)
            continue
        if not payload.get("ok"):
            err = payload.get("error") or payload.get("description") or "unknown"
            print(f"[telegram-handler] api not OK: {err}", file=sys.stderr)
            time.sleep(5)
            continue
        for update in payload.get("result", []) or []:
            try:
                telegram_bot.process_update(update)
            except Exception as exc:  # noqa: BLE001
                print(f"[telegram-handler] dispatch error: {exc}", file=sys.stderr)
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                offset = max(offset, update_id)
                message_db.set_update_offset(offset)
        # tiny pause to avoid hot-loop when no updates
        time.sleep(0.2)


if __name__ == "__main__":
    sys.exit(main())
