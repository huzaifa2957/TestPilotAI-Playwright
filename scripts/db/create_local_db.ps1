# Creates the testpilot and testpilot_test databases on a LOCAL PostgreSQL (Option A).
# psql will prompt for the postgres password; it is never stored by this script.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts\db\create_local_db.ps1
$ErrorActionPreference = "Stop"
$sql = Join-Path $PSScriptRoot "init.sql"
psql -U postgres -h localhost -p 5432 -d postgres -v ON_ERROR_STOP=1 -f "$sql"
if ($LASTEXITCODE -ne 0) { throw "psql failed with exit code $LASTEXITCODE" }
psql -U postgres -h localhost -p 5432 -l
