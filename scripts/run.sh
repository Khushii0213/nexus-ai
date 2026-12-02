#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ -n "${PYTHON:-}" ]; then nexus_python="$PYTHON"; elif [ -x .venv/bin/python ]; then nexus_python=.venv/bin/python; else nexus_python=python3; fi
if [ ! -f frontend/dist/index.html ]; then (cd frontend && npm ci --legacy-peer-deps && npm run build); fi
exec "$nexus_python" -m uvicorn backend.app.main:app --host 127.0.0.1 --port "${PORT:-8000}" --workers 1 --no-access-log
