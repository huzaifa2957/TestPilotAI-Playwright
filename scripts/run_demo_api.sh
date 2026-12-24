#!/usr/bin/env sh
# Run the demo target API (Prompt 06) on port 8001. Usage: scripts/run_demo_api.sh [port]
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${1:-8001}"
cd "$ROOT/demo_target_api"
exec python -m uvicorn app:app --host 127.0.0.1 --port "$PORT"
