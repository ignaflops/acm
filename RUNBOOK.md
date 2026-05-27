# Runbook

## Daemons

Two launchd agents (both optional, both `KeepAlive=true`):

| Label                                | Script                                          |
| ------------------------------------ | ----------------------------------------------- |
| `com.commandcenter.mission-control`  | `.claude/skills/mission-control/scripts/heartbeat.py` |
| `com.commandcenter.telegram-bot`     | `.claude/skills/telegram/scripts/telegram_handler.py` |

```bash
launchctl list | grep commandcenter
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.commandcenter.mission-control.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.commandcenter.mission-control.plist
```

Logs land in `$INSTALL_DIR/logs/{server,mission-control,telegram-bot}.{out,err}.log`.
Tail with `cc logs server|dispatcher|telegram`.

## Database

SQLite WAL mode at `$INSTALL_DIR/data/command-center.db`. Inspect with:

```bash
sqlite3 ~/.command-center/data/command-center.db
.tables
SELECT count(*) FROM sessions;
SELECT * FROM ops_tasks WHERE status='running';
```

Re-running any sync or `init_schema()` is idempotent.

## Emergency stop

`POST /api/system/emergency-stop` SIGTERMs only dispatcher-spawned children
(identified by PID marker files in `$INSTALL_DIR/.tmp/mission-control-queue/pids/`
+ verified via `ps -p {pid} -o command=` to be `claude -p` processes). Manual
interactive sessions started by you in another terminal are spared.

`POST /api/system/emergency-resume` clears the flag.

## OTEL

`scripts/setup_otel.py` merges 6 keys into `~/.claude/settings.json` after
making a timestamped backup. **It never overwrites existing settings.** If
something looks wrong, the most recent backup is at
`~/.claude/settings.json.bak.<timestamp>`.

After enabling OTEL you must restart Claude Code for the env vars to propagate.

### Collector (default path)

Claude Code's default `OTEL_EXPORTER_OTLP_ENDPOINT` is `http://localhost:4318` —
the [OTEL Collector](./docker/README.md) running in Docker. The collector
batches and forwards JSON-encoded OTLP to the FastAPI ingest at
`host.docker.internal:8765/v1/{logs,metrics}`.

```bash
cc otel up        # docker compose up -d
cc otel logs      # tail collector output
cc otel down      # docker compose down
```

To bypass the collector and point Claude Code directly at the FastAPI ingest:

```bash
cc setup otel --endpoint http://localhost:8765
```

## Doctor

```bash
cc doctor        # exit 0 when everything is green
```

Checks: Python version, claude CLI, settings.json, ~/.claude/projects/, port
reachable, /api/system/health renders, launchctl agents loaded, Telegram bot
(if token set).
