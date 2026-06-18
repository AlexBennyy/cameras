#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT/.camera.pid"
LOG_FILE="$ROOT/camera.log"
APP="$ROOT/gallery_esp32.py"

cd "$ROOT"

if [[ -f "$PID_FILE" ]]; then
  pid="$(cat "$PID_FILE")"
  if kill -0 "$pid" 2>/dev/null; then
    echo "Camera gallery already running (PID $pid)"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
else
  PYTHON="python"
fi

nohup "$PYTHON" "$APP" >>"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"

sleep 1
if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Camera gallery started (PID $(cat "$PID_FILE"))"
  echo "Log: $LOG_FILE"
  echo "URL: http://0.0.0.0:5000/"
else
  echo "Failed to start camera gallery. See $LOG_FILE" >&2
  rm -f "$PID_FILE"
  exit 1
fi
