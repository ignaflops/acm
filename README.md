# Command Center

Local-first dashboard for Claude Code. Runs entirely on your Mac — no cloud, no
account, no outbound telemetry.

- Live view of every active Claude Code session, with token + tool-call telemetry
- Queue tasks (interactive or one-shot) and approve HITL decisions from the UI
- MCP per-server latency drill-down · session outcomes · cache efficiency
- Optional Telegram bridge for pings on failures, decisions, overdue schedules
- One-click emergency stop that kills runaway dispatched sessions only
- Pure SQLite storage, single FastAPI process, single React bundle

## Install

```bash
git clone <this repo> ~/Projects/ccc
cd ~/Projects/ccc
./install.sh
```

After the installer finishes:

```bash
cc doctor       # verify everything is wired up
cc start        # launch the server
open http://127.0.0.1:8765
```

## Layout

```
scripts/                Python backend (server, sync, notifier, setup, doctor)
ui/                     Vite + React 18 + TS + Tailwind + TanStack Router
.claude/skills/         mission-control + telegram skills (dispatched code)
templates/launchd/      *.plist.template (rendered by install.sh)
data/                   SQLite database (created on install)
install.sh              One-command installer with OTEL/Telegram wizards
cc                      Launcher shim — symlinked to ~/.local/bin/cc
```

See [RUNBOOK.md](./RUNBOOK.md) for runtime + debugging notes.
