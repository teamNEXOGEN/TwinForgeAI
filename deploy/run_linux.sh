#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

HOST="${TWINFORGE_HOST:-127.0.0.1}"
PORT="${TWINFORGE_PORT:-8000}"
MODE="${1:-auto}"

if [[ -f ".venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

if [[ "$MODE" == "--mock" ]] || [[ ! -s "Backend/backend/app/main.py" ]]; then
  if ! command -v node >/dev/null 2>&1; then
    echo "Error: Node.js is required to run mock/mock_server.js." >&2
    exit 1
  fi
  echo "Starting TwinForgeAI standalone mock server on http://${HOST}:${PORT}"
  MOCK_HOST="$HOST" MOCK_PORT="$PORT" exec node "mock/mock_server.js"
fi

if command -v uvicorn >/dev/null 2>&1; then
  UVICORN_CMD=(uvicorn)
else
  UVICORN_CMD=(python3 -m uvicorn)
fi

export PYTHONPATH="${ROOT_DIR}/Backend:${ROOT_DIR}/src:${PYTHONPATH:-}"
echo "Starting TwinForgeAI backend (single worker, TWINFORGE_ENGINE=${TWINFORGE_ENGINE:-twinforge}) on http://${HOST}:${PORT}"
exec "${UVICORN_CMD[@]}" backend.app.main:app --app-dir Backend --host "$HOST" --port "$PORT" --workers 1
