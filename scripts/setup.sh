#!/usr/bin/env bash
# One-time setup on macOS (Homebrew) or Debian/Ubuntu. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
need() { command -v "$1" >/dev/null || MISSING="${MISSING:-} $2"; }
MISSING=""; need node node; need ffmpeg ffmpeg; need uv uv; need espeak-ng espeak-ng
if [ "$(uname)" = Darwin ]; then
  need ollama ollama
  [ -z "$MISSING" ] || { command -v brew >/dev/null || { echo "Install Homebrew from https://brew.sh, then run this again."; exit 1; }; brew install $MISSING; }
elif [ -n "$MISSING" ]; then echo "Install these first:$MISSING"; exit 1; fi
npm ci
[ -d backend/.venv ] || uv venv -q --python 3.11 backend/.venv
uv pip install -q --python backend/.venv/bin/python -r backend/requirements.txt
[ -d ml/.venv ] || uv venv -q --python 3.11 ml/.venv
uv pip install -q --python ml/.venv/bin/python -r ml/requirements.txt --override ml/overrides.txt
npm run build -w web
[ -f .env ] || cp .env.example .env
if command -v ollama >/dev/null && [ "${SKIP_MODELS:-0}" != 1 ]; then
  STARTED=""; curl -sf http://127.0.0.1:11434/api/version >/dev/null || { ollama serve >/dev/null 2>&1 & STARTED=$!; sleep 3; }
  ollama pull qwen3.5:9b; [ -z "$STARTED" ] || kill "$STARTED"
fi
echo "Ready. Start the studio with: npm start"
