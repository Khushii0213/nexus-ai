#!/bin/bash
# Interactive, user-initiated setup of the local instruction model.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v ollama >/dev/null && [ -x /Applications/Ollama.app/Contents/Resources/ollama ]; then
  export PATH="/Applications/Ollama.app/Contents/Resources:$PATH"
fi
if ! command -v ollama >/dev/null; then
  if ! command -v brew >/dev/null; then
    echo "Install and open Ollama from https://ollama.com/download/mac, then run this setup again."
    exit 1
  fi
  echo "This setup installs Ollama with Homebrew and downloads the Qwen chat model to your Mac."
  read -r -p "Continue? [y/N] " reply
  case "$reply" in y|Y|yes|Yes) ;; *) exit 0 ;; esac
  brew install ollama
fi
export OLLAMA_HOST=127.0.0.1:11434
if ! ollama list >/dev/null 2>&1; then
  if [ -d /Applications/Ollama.app ]; then
    open -a Ollama
  elif command -v brew >/dev/null && brew list --versions ollama >/dev/null 2>&1; then
    brew services start ollama
  else
    echo "Start ollama serve in another terminal and run this setup again."
    exit 1
  fi
  for attempt in {1..40}; do ollama list >/dev/null 2>&1 && break; sleep 1; done
fi
ollama pull "${OLLAMA_MODEL:-qwen2.5:1.5b}"
echo "Ready. Refresh NEXUS and send your question in Auto chat."
echo "Testing the downloaded chat model with a short question…"
ollama run "${OLLAMA_MODEL:-qwen2.5:1.5b}" "Answer in one sentence: What is machine learning?"
exec "./Start Nexus.command"
