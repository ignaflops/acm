---
name: telegram
description: |
  Optional Telegram bridge for the Command Center. Two halves:
    - notifier  (in-process loop in scripts/notifier.py) — pushes outbound
      pings for decisions, failed tasks, overdue schedules, unread inbox.
    - handler   (launchd daemon in scripts/telegram_handler.py) — long-polls
      getUpdates and routes button callbacks back to the dashboard.
---

# telegram

User scripts live in `scripts/`:

- `telegram_send.py`  reusable outbound, inline buttons
- `telegram_handler.py`  getUpdates polling daemon
- `telegram_bot.py`  update/callback router (`dash:` callbacks routed before Claude)
- `dash_router.py`  parses `dash:<action>:<id?>` and POSTs to the dashboard
- `message_db.py`  per-chat conversation log

Configuration sits at `references/messaging.yaml` (allowed user IDs). Tokens
live in `$CC_INSTALL_DIR/.env`.

All inline-button callbacks use the `dash:<action>:<id?>` prefix. The dispatch
order in `telegram_bot.process_callback_query` MUST be dash → Claude — the
dashboard router needs first crack so its actions don't fall through to a
generic Claude reply.
