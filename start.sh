#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [ ! -d ".venv" ]; then
  echo "[Setup] .venv yaratilmoqda..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

PORT="${PORT:-8000}"
HOST="${HOST:-0.0.0.0}"

echo "[Start] Soff Backend http://localhost:${PORT} manzilida ishga tushmoqda..."
exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT"
