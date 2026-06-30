#!/usr/bin/env bash
# Start multiple RQ workers for parallel ingestion (Linux/macOS)
# Usage: ./scripts/start-workers.sh [count]

set -euo pipefail

COUNT="${1:-2}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORKER_DIR="$ROOT/apps/worker"
PYTHON="$WORKER_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "Worker venv not found: $PYTHON" >&2
  exit 1
fi

if (( COUNT < 1 )); then
  echo "Count must be >= 1" >&2
  exit 1
fi

mkdir -p "$ROOT/data/logs"
echo "==> Starting $COUNT worker(s) in background..."
for (( i=1; i<=COUNT; i++ )); do
  name="kb-worker-$i"
  (
    cd "$WORKER_DIR"
    exec "$PYTHON" -m app.main --name "$name"
  ) >"$ROOT/data/logs/${name}.log" 2>&1 &
  echo "  pid $! -> $name (log: data/logs/${name}.log)"
done

echo ""
echo "Check queue status: curl http://localhost:8000/health | jq .queue"
