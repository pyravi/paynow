#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
WEB_DIR="$ROOT_DIR/apps/web"
BACKEND_VENV="$BACKEND_DIR/.venv"

if [[ ! -x "$BACKEND_VENV/bin/python" || ! -x "$BACKEND_VENV/bin/uvicorn" || ! -x "$BACKEND_VENV/bin/alembic" ]]; then
  echo "Backend environment is missing. Set it up with:" >&2
  echo "  cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt" >&2
  exit 1
fi

if [[ ! -x "$WEB_DIR/node_modules/.bin/next" ]]; then
  echo "Frontend dependencies are missing. Set them up with: cd apps/web && npm ci" >&2
  exit 1
fi

for port in 8000 3000; do
  if ! "$BACKEND_VENV/bin/python" -c \
    'import socket, sys; s = socket.socket(); s.settimeout(0.5); code = s.connect_ex(("127.0.0.1", int(sys.argv[1]))); s.close(); sys.exit(0 if code != 0 else 1)' \
    "$port"; then
    echo "Port $port is already in use. Stop the existing service and try again." >&2
    exit 1
  fi
done

if [[ ! -f "$BACKEND_DIR/.env" ]]; then
  cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  echo "Created backend/.env from backend/.env.example."
fi

(
  cd "$BACKEND_DIR"
  "$BACKEND_VENV/bin/alembic" upgrade head
  "$BACKEND_VENV/bin/python" -m app.db.seed
)

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local pid
  for pid in "$BACKEND_PID" "$FRONTEND_PID"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  for pid in "$BACKEND_PID" "$FRONTEND_PID"; do
    if [[ -n "$pid" ]]; then
      wait "$pid" 2>/dev/null || true
    fi
  done
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

(
  cd "$BACKEND_DIR"
  exec "$BACKEND_VENV/bin/uvicorn" app.main:app --reload --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

(
  cd "$WEB_DIR"
  exec env BACKEND_URL=http://localhost:8000 npm run dev -- --hostname 127.0.0.1 --port 3000
) &
FRONTEND_PID=$!

echo "Backend:  http://localhost:8000"
echo "Frontend: http://localhost:3000"
echo "Press Ctrl+C to stop both services."

while true; do
  for service in "Backend:$BACKEND_PID" "Frontend:$FRONTEND_PID"; do
    name="${service%%:*}"
    pid="${service#*:}"
    if ! kill -0 "$pid" 2>/dev/null; then
      if wait "$pid"; then
        status=0
      else
        status=$?
      fi
      echo "$name exited with status $status." >&2
      exit "$status"
    fi
  done
  sleep 1
done
