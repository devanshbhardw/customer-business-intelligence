#!/usr/bin/env bash
# Start the API (port 8000) and the web app (port 3000) together. Ctrl+C stops both.
#   ./run_app.sh          development mode (auto-reload when code changes)
#   ./run_app.sh prod     production build (faster pages)
set -euo pipefail
cd "$(dirname "$0")"

source .venv/bin/activate
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT

cd frontend
[ -d node_modules ] || npm install --no-audit --no-fund
if [ "${1:-}" = "prod" ]; then
  npx next build && npx next start -p 3000
else
  npx next dev -p 3000
fi
