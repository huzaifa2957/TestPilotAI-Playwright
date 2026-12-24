#!/usr/bin/env bash
# Creates the testpilot and testpilot_test databases on a LOCAL PostgreSQL (Option A).
# psql will prompt for the postgres password; it is never stored by this script.
# Usage (from the repo root):  bash scripts/db/create_local_db.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
psql -U postgres -h localhost -p 5432 -d postgres -v ON_ERROR_STOP=1 -f "$SCRIPT_DIR/init.sql"
psql -U postgres -h localhost -p 5432 -l
