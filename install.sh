#!/usr/bin/env bash
# Command Center installer.
# Copies source into ~/.command-center/, builds the venv, builds the UI bundle,
# renders launchd plists, runs OTEL/Telegram wizards, starts the server.
set -euo pipefail

# -------- arg parsing --------
YES=0
PROJECT_ROOT=""
PORT=8765
DEFAULT_MODEL="claude-sonnet-4-6"
RUN_OTEL=1
RUN_LAUNCHD=1
ASK_TELEGRAM=1
WANT_TELEGRAM=0
DO_START=1

while [ $# -gt 0 ]; do
  case "$1" in
    --yes) YES=1 ;;
    --project-root) PROJECT_ROOT="$2"; shift ;;
    --project-root=*) PROJECT_ROOT="${1#*=}" ;;
    --port) PORT="$2"; shift ;;
    --port=*) PORT="${1#*=}" ;;
    --model) DEFAULT_MODEL="$2"; shift ;;
    --model=*) DEFAULT_MODEL="${1#*=}" ;;
    --no-otel) RUN_OTEL=0 ;;
    --no-launchd) RUN_LAUNCHD=0 ;;
    --telegram) WANT_TELEGRAM=1; ASK_TELEGRAM=0 ;;
    --no-telegram) WANT_TELEGRAM=0; ASK_TELEGRAM=0 ;;
    --no-start) DO_START=0 ;;
    -h|--help)
      cat <<'EOF'
Usage: install.sh [options]

  --yes                  skip every confirmation prompt
  --project-root PATH    source directory (defaults to the script's dir)
  --port N               dashboard port (default 8765)
  --model NAME           default model for dispatched tasks
  --no-otel              skip the OTEL settings.json merge
  --no-launchd           do not render or load the launchd plists
  --telegram             enable Telegram wizard
  --no-telegram          skip Telegram wizard
  --no-start             do not start the server at the end
EOF
      exit 0
      ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

# -------- locate source --------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -z "$PROJECT_ROOT" ]; then PROJECT_ROOT="$SCRIPT_DIR"; fi
if [ ! -d "$PROJECT_ROOT/scripts" ]; then
  echo "Project root $PROJECT_ROOT has no scripts/ — pass --project-root" >&2
  exit 2
fi

# -------- pick Python --------
PYTHON_BIN=""
for cand in \
  /opt/homebrew/opt/python@3.12/libexec/bin/python3 \
  python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$cand" >/dev/null 2>&1 || [ -x "$cand" ]; then
    PYTHON_BIN="$cand"
    break
  fi
done
if [ -z "$PYTHON_BIN" ]; then
  echo "Could not find any Python 3.x. Install via Homebrew: brew install python@3.12" >&2
  exit 3
fi
PYV=$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
case "$PYV" in
  3.9)  echo "Using Python $PYV (works but 3.10+ recommended)." ;;
  3.10|3.11|3.12|3.13) echo "Using Python $PYV." ;;
  *) echo "Python version $PYV is not supported." >&2; exit 3 ;;
esac

# -------- install layout --------
INSTALL_DIR="${CC_INSTALL_DIR:-$HOME/.command-center}"
echo "Install dir: $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"/{scripts,ui,data,logs,bin}
mkdir -p "$INSTALL_DIR/.claude/skills"
mkdir -p "$INSTALL_DIR/.tmp/mission-control-queue/pids"

# -------- copy files --------
echo "Copying source..."
cp -R "$PROJECT_ROOT/scripts/." "$INSTALL_DIR/scripts/"
cp -R "$PROJECT_ROOT/.claude/skills/." "$INSTALL_DIR/.claude/skills/"
cp "$PROJECT_ROOT/requirements.txt" "$INSTALL_DIR/requirements.txt"
[ -f "$PROJECT_ROOT/.env.sample" ] && cp "$PROJECT_ROOT/.env.sample" "$INSTALL_DIR/.env.sample"
[ -f "$PROJECT_ROOT/README.md" ] && cp "$PROJECT_ROOT/README.md" "$INSTALL_DIR/README.md"
[ -f "$PROJECT_ROOT/RUNBOOK.md" ] && cp "$PROJECT_ROOT/RUNBOOK.md" "$INSTALL_DIR/RUNBOOK.md"

# UI bundle: build if missing, otherwise copy what's there
if [ ! -d "$PROJECT_ROOT/ui/dist" ] || [ -z "$(ls -A "$PROJECT_ROOT/ui/dist" 2>/dev/null)" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Building UI bundle..."
    (cd "$PROJECT_ROOT/ui" && npm install --silent --no-audit --no-fund && npm run build)
  else
    echo "npm not found — skipping UI build. Bundle will be missing." >&2
  fi
fi
if [ -d "$PROJECT_ROOT/ui/dist" ]; then
  cp -R "$PROJECT_ROOT/ui/dist" "$INSTALL_DIR/ui/dist"
fi

# -------- venv --------
if [ ! -d "$INSTALL_DIR/.venv" ]; then
  echo "Creating venv at $INSTALL_DIR/.venv ..."
  "$PYTHON_BIN" -m venv "$INSTALL_DIR/.venv"
fi
"$INSTALL_DIR/.venv/bin/pip" install --quiet --upgrade pip
"$INSTALL_DIR/.venv/bin/pip" install --quiet -r "$INSTALL_DIR/requirements.txt"

# -------- seed .env --------
ENV_FILE="$INSTALL_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
  if [ -f "$INSTALL_DIR/.env.sample" ]; then
    cp "$INSTALL_DIR/.env.sample" "$ENV_FILE"
  else
    : > "$ENV_FILE"
  fi
fi
# Overwrite the dynamic values
python3 - "$ENV_FILE" "$INSTALL_DIR" "$PROJECT_ROOT" "$PORT" "$DEFAULT_MODEL" <<'PYEOF'
import os, sys
path, install, project, port, model = sys.argv[1:6]
existing = open(path).read() if os.path.exists(path) else ""
lines = [l for l in existing.splitlines() if not any(l.startswith(k) for k in
    ("PORT=", "CC_INSTALL_DIR=", "CC_PROJECT_ROOT=", "MISSION_CONTROL_DEFAULT_MODEL="))]
lines.extend([
    f"PORT={port}",
    f"CC_INSTALL_DIR={install}",
    f"CC_PROJECT_ROOT={project}",
    f"MISSION_CONTROL_DEFAULT_MODEL={model}",
])
open(path, "w").write("\n".join(lines) + "\n")
os.chmod(path, 0o600)
PYEOF

# -------- start/stop launchers + cc shim --------
PY="$INSTALL_DIR/.venv/bin/python"
cat > "$INSTALL_DIR/bin/start.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
INSTALL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
set -a
[ -f "$INSTALL_DIR/.env" ] && source "$INSTALL_DIR/.env"
set +a
PORT="${PORT:-8765}"
LOG_DIR="$INSTALL_DIR/logs"
mkdir -p "$LOG_DIR"
nohup "$INSTALL_DIR/.venv/bin/python" -m uvicorn server:app \
  --host 127.0.0.1 --port "$PORT" \
  --app-dir "$INSTALL_DIR/scripts" \
  --log-level info \
  > "$LOG_DIR/server.out.log" 2>> "$LOG_DIR/server.err.log" &
echo $! > "$INSTALL_DIR/.tmp/server.pid"
echo "Command Center listening on http://127.0.0.1:${PORT}"
EOF
chmod +x "$INSTALL_DIR/bin/start.sh"

cat > "$INSTALL_DIR/bin/stop.sh" <<'EOF'
#!/usr/bin/env bash
set -uo pipefail
INSTALL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIDF="$INSTALL_DIR/.tmp/server.pid"
if [ -f "$PIDF" ]; then
  pid=$(cat "$PIDF")
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    sleep 0.5
    kill -9 "$pid" 2>/dev/null || true
  fi
  rm -f "$PIDF"
fi
pkill -f "uvicorn server:app" 2>/dev/null || true
echo "Command Center stopped."
EOF
chmod +x "$INSTALL_DIR/bin/stop.sh"

cp "$PROJECT_ROOT/cc" "$INSTALL_DIR/bin/cc"
chmod +x "$INSTALL_DIR/bin/cc"

# Symlink ~/.local/bin/cc → $INSTALL_DIR/bin/cc if PATH supports it
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/bin/cc" "$HOME/.local/bin/cc"

# -------- launchd plists --------
if [ "$RUN_LAUNCHD" -eq 1 ]; then
  AGENTS_DIR="$HOME/Library/LaunchAgents"
  mkdir -p "$AGENTS_DIR"
  for label in mission-control telegram-bot; do
    tmpl="$PROJECT_ROOT/templates/launchd/com.commandcenter.${label}.plist.template"
    if [ ! -f "$tmpl" ]; then continue; fi
    out="$AGENTS_DIR/com.commandcenter.${label}.plist"
    sed -e "s|{{PYTHON}}|$PY|g" \
        -e "s|{{INSTALL_DIR}}|$INSTALL_DIR|g" \
        -e "s|{{PROJECT_ROOT}}|$PROJECT_ROOT|g" \
        -e "s|{{PORT}}|$PORT|g" \
        -e "s|{{DEFAULT_MODEL}}|$DEFAULT_MODEL|g" \
        -e "s|{{HOME}}|$HOME|g" \
        "$tmpl" > "$out"
    # Mission control auto-loads. Telegram only loads if a token is set later.
    if [ "$label" = "mission-control" ]; then
      launchctl bootout "gui/$(id -u)" "$out" 2>/dev/null || true
      launchctl bootstrap "gui/$(id -u)" "$out" || true
      echo "Loaded $label launchd agent."
    else
      echo "Wrote $out (load with: launchctl bootstrap gui/\$(id -u) $out)"
    fi
  done
fi

# -------- OTEL wizard --------
if [ "$RUN_OTEL" -eq 1 ]; then
  if [ "$YES" -eq 1 ]; then
    "$PY" "$INSTALL_DIR/scripts/setup_otel.py" --yes || true
  else
    "$PY" "$INSTALL_DIR/scripts/setup_otel.py" || true
  fi
  # Offer to bring up the Docker OTEL collector (the new default endpoint).
  COMPOSE_FILE="$PROJECT_ROOT/docker/docker-compose.yml"
  if [ -f "$COMPOSE_FILE" ] && command -v docker >/dev/null 2>&1; then
    START_COLLECTOR=0
    if [ "$YES" -eq 1 ]; then
      START_COLLECTOR=1
    else
      echo
      read -r -p "Start the Docker OTEL collector now? [Y/n]: " ans
      case "$ans" in ''|y|Y|yes|YES) START_COLLECTOR=1 ;; esac
    fi
    if [ "$START_COLLECTOR" -eq 1 ]; then
      docker compose -f "$COMPOSE_FILE" up -d || \
        echo "OTEL collector failed to start; run 'cc otel up' to retry." >&2
    fi
  else
    echo "Docker not detected — see $PROJECT_ROOT/docker/README.md to start the OTEL collector manually."
  fi
fi

# -------- Telegram wizard --------
if [ "$ASK_TELEGRAM" -eq 1 ] && [ "$YES" -ne 1 ]; then
  echo
  read -r -p "Set up Telegram now? [y/N]: " ans
  case "$ans" in y|Y|yes|YES) WANT_TELEGRAM=1 ;; esac
fi
if [ "$WANT_TELEGRAM" -eq 1 ]; then
  CC_INSTALL_DIR="$INSTALL_DIR" "$PY" "$INSTALL_DIR/scripts/setup_telegram.py" || true
fi

# -------- start server --------
if [ "$DO_START" -eq 1 ]; then
  "$INSTALL_DIR/bin/start.sh"
fi

echo
echo "Done."
echo "  Dashboard:  http://127.0.0.1:${PORT}"
echo "  cc doctor   to verify health"
echo "  cc logs server   to tail the server logs"
