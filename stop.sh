#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT/.camera.pid"
APP="$ROOT/gallery_esp32.py"
LEGACY_APP="$ROOT/app.py"

stop_pid() {
  local pid="$1"
  kill "$pid" 2>/dev/null || true

  for _ in {1..10}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done

  kill -9 "$pid" 2>/dev/null || true
}

stopped=false

if [[ -f "$PID_FILE" ]]; then
  pid="$(cat "$PID_FILE")"
  if kill -0 "$pid" 2>/dev/null; then
    stop_pid "$pid"
    stopped=true
  else
    echo "Stale PID file ($pid)"
  fi
  rm -f "$PID_FILE"
fi

for script in "$APP" "$LEGACY_APP"; do
  while read -r pid; do
    if kill -0 "$pid" 2>/dev/null; then
      stop_pid "$pid"
      stopped=true
    fi
  done < <(pgrep -f "$script" 2>/dev/null || true)
done

if $stopped; then
  echo "Camera gallery stopped"
else
  echo "Camera gallery is not running"
fi
