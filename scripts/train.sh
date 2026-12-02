#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ -n "${PYTHON:-}" ]; then nexus_python="$PYTHON"; elif [ -x .venv/bin/python ]; then nexus_python=.venv/bin/python; else nexus_python=python3; fi
exec "$nexus_python" -m backend.app.model --corpus model-lab/datasets/robotics.txt --out data/reproduced-starter "$@"
