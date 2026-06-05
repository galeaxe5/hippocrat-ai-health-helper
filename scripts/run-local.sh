#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

export AIHH_DATA_DIR="${AIHH_DATA_DIR:-$ROOT_DIR/.local-data}"
export AIHH_HOST="${AIHH_HOST:-127.0.0.1}"
export AIHH_PORT="${AIHH_PORT:-8787}"

cd "$ROOT_DIR"

echo "Hippocrat AI Health Helper is starting..."
echo "URL: http://$AIHH_HOST:$AIHH_PORT"
echo "Data dir: $AIHH_DATA_DIR"
echo

exec "$PYTHON_BIN" -m backend.health_helper.server
