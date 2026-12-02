#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
port="${PORT:-8012}"
url="http://127.0.0.1:$port"
ready() {
  curl -fsS --max-time 2 "$url/api/v1/health" 2>/dev/null | grep -q '"hosted_chat":true'
}
if ready; then open "$url"; exit 0; fi
if ! [ -x .venv/bin/python ]; then
  interpreter="$(command -v python3.12 || true)"
  if [ -z "$interpreter" ] && [ -x "$HOME/miniforge3/bin/python3.12" ]; then interpreter="$HOME/miniforge3/bin/python3.12"; fi
  if [ -z "$interpreter" ]; then
    echo "Install Python 3.12 for macOS, then open Start Nexus.command again."
    exit 1
  fi
  "$interpreter" -m venv .venv
fi
if ! .venv/bin/python -c 'from backend.app.main import app; import docx, openpyxl, pymupdf, uvicorn' 2>/dev/null; then
  echo "Installing the Python dependencies for this workspace."
  .venv/bin/python -m pip install -r backend/requirements.txt
fi
echo "Starting NEXUS at $url. Keep this Terminal window open while chatting."
PORT="$port" ./scripts/run.sh &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for attempt in {1..60}; do
  kill -0 "$server" 2>/dev/null || { wait "$server"; exit 1; }
  if ready; then open "$url"; break; fi
  sleep 1
done
wait "$server"
