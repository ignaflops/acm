#!/usr/bin/env bash
# Command Center launcher shim.
# Installed to ~/.local/bin/cc as a symlink to <INSTALL_DIR>/bin/cc.
# Subcommands: start | stop | restart | doctor | setup [otel|telegram] | sync | logs | otel
set -euo pipefail

# Resolve install dir. When invoked as ~/.local/bin/cc, follow symlink.
_resolve_self() {
  local src="${BASH_SOURCE[0]}"
  while [ -L "$src" ]; do
    local dir
    dir="$(cd -P "$(dirname "$src")" && pwd)"
    src="$(readlink "$src")"
    [[ "$src" != /* ]] && src="$dir/$src"
  done
  echo "$(cd -P "$(dirname "$src")" && pwd)"
}

BIN_DIR="$(_resolve_self)"
INSTALL_DIR="$(cd "$BIN_DIR/.." && pwd)"
export CC_INSTALL_DIR="$INSTALL_DIR"

if [ -f "$INSTALL_DIR/.env" ]; then
  # Honor any vars already set in the environment.
  while IFS='=' read -r key value; do
    case "$key" in ''|\#*) continue ;; esac
    [ -z "${!key+x}" ] && export "$key=$value"
  done < "$INSTALL_DIR/.env"
fi

PORT="${PORT:-8765}"
PYTHON_BIN="${PYTHON_BIN:-$INSTALL_DIR/.venv/bin/python}"
LOG_DIR="$INSTALL_DIR/logs"
mkdir -p "$LOG_DIR"

cmd="${1:-help}"
shift || true

case "$cmd" in
  start)
    "$INSTALL_DIR/bin/start.sh" "$@"
    ;;
  stop)
    "$INSTALL_DIR/bin/stop.sh" "$@"
    ;;
  restart)
    "$INSTALL_DIR/bin/stop.sh" || true
    sleep 1
    "$INSTALL_DIR/bin/start.sh" "$@"
    ;;
  doctor)
    "$PYTHON_BIN" "$INSTALL_DIR/scripts/doctor.py" "$@"
    ;;
  setup)
    sub="${1:-}"; shift || true
    case "$sub" in
      otel)     "$PYTHON_BIN" "$INSTALL_DIR/scripts/setup_otel.py" "$@" ;;
      telegram) "$PYTHON_BIN" "$INSTALL_DIR/scripts/setup_telegram.py" "$@" ;;
      *) echo "usage: cc setup [otel|telegram]"; exit 2 ;;
    esac
    ;;
  sync)
    "$PYTHON_BIN" "$INSTALL_DIR/scripts/sync_sessions.py" "$@"
    ;;
  logs)
    target="${1:-server}"
    case "$target" in
      server)         tail -F "$LOG_DIR/server.out.log" "$LOG_DIR/server.err.log" ;;
      dispatcher|mc)  tail -F "$LOG_DIR/mission-control.out.log" "$LOG_DIR/mission-control.err.log" ;;
      telegram)       tail -F "$LOG_DIR/telegram-bot.out.log" "$LOG_DIR/telegram-bot.err.log" ;;
      *) echo "usage: cc logs [server|dispatcher|telegram]"; exit 2 ;;
    esac
    ;;
  otel)
    compose_file="${CC_PROJECT_ROOT:-$INSTALL_DIR}/docker/docker-compose.yml"
    if [ ! -f "$compose_file" ]; then
      echo "cc otel: compose file not found at $compose_file" >&2
      echo "         set CC_PROJECT_ROOT in $INSTALL_DIR/.env to the repo root." >&2
      exit 2
    fi
    sub="${1:-up}"; shift || true
    case "$sub" in
      up)    docker compose -f "$compose_file" up -d "$@" ;;
      down)  docker compose -f "$compose_file" down "$@" ;;
      logs)  docker compose -f "$compose_file" logs -f "$@" ;;
      ps)    docker compose -f "$compose_file" ps "$@" ;;
      *) echo "usage: cc otel [up|down|logs|ps]"; exit 2 ;;
    esac
    ;;
  help|--help|-h|"")
    cat <<EOF
Command Center — local Claude Code dashboard

usage: cc <command>

Commands:
  start                Start the FastAPI server on port \$PORT (default 8765)
  stop                 Stop the server (pkill on the uvicorn process)
  restart              Stop then start
  doctor               Run deterministic health checks (exit 0 if all green)
  setup otel           Merge OTEL env keys into ~/.claude/settings.json
  setup telegram       Interactive Telegram bot setup wizard
  sync                 Run a one-shot JSONL sync against ~/.claude/projects/
  logs [target]        Tail server | dispatcher | telegram logs
  otel [up|down|...]   Manage the Docker OTEL collector (compose lifecycle)

Web UI: http://127.0.0.1:\$PORT
Install dir: $INSTALL_DIR
EOF
    ;;
  *)
    echo "cc: unknown command '$cmd'. Try 'cc help'." >&2
    exit 2
    ;;
esac
