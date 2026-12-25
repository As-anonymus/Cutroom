#!/usr/bin/env bash
# Starts the studio: migrations, API and worker. Ctrl-C stops all of it.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
[ -f .env ] && { set -a; . ./.env; set +a; }
PORT="${CUTROOM_PORT:-8787}"; HOST="${CUTROOM_HOST:-127.0.0.1}"
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "Port $PORT is already in use, most likely by Cutroom in another terminal."
  echo "To restart it, press Ctrl-C in that terminal first, then run npm start again."; exit 1
fi
[ -d web/dist ] || npm run build -w web
if ! curl -sf "${OLLAMA_URL:-http://127.0.0.1:11434}/api/version" >/dev/null && command -v ollama >/dev/null; then
  echo "Starting Ollama"; mkdir -p "${CUTROOM_DATA:-data}/logs"; ollama serve >"${CUTROOM_DATA:-data}/logs/ollama.log" 2>&1 & OLLAMA=$!
fi
cd backend; .venv/bin/alembic upgrade head
.venv/bin/uvicorn app.api:app --host "$HOST" --port "$PORT" --no-server-header & API=$!
# The queue is durable, so a worker that dies is restarted and resumes its jobs.
( trap 'kill $W 2>/dev/null; wait $W 2>/dev/null; exit 0' TERM INT; while true; do .venv/bin/python -m app.worker & W=$!; wait $W && exit 0; echo "worker stopped, restarting in 3 s"; sleep 3; done ) & WORKER=$!
trap 'kill $API $WORKER ${OLLAMA:-} 2>/dev/null; wait 2>/dev/null; exit 0' INT TERM
echo "Cutroom is at http://localhost:$PORT"
wait $API || true; kill $WORKER ${OLLAMA:-} 2>/dev/null || true; exit 1
