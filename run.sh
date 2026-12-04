#!/usr/bin/env bash
# One-command local start: builds the UI (if needed) and serves API + UI on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv; .venv/bin/pip install -q -r requirements.txt; }
if [ ! -d frontend/dist ]; then (cd frontend && npm install --silent && npx vite build); fi
cd backend && exec ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
