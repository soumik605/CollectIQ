#!/usr/bin/env bash
# Start the backend, runner and frontend dev servers together. Ctrl+C stops all three.
set -euo pipefail

cd "$(dirname "$0")/.."

# A globally activated virtualenv (e.g. from pyenv) would make uv print a warning.
unset VIRTUAL_ENV

if [[ ! -f .env ]]; then
  echo "Missing .env file. Create it with: cp .env.example .env" >&2
  exit 1
fi

# Stop every process started by this script when it exits for any reason.
trap 'kill 0' EXIT

(cd backend && uv run uvicorn --factory app.main:create_app --reload --reload-dir app --port 8000) &
(cd runner && npm run dev) &
(cd frontend && npm start) &

echo "Frontend: http://localhost:4200  Backend: http://localhost:8000/api/v1/docs  Runner: http://localhost:4000/health/live"
wait
