# Run the demo target API (Prompt 06) on port 8001. Usage: scripts\run_demo_api.ps1 [-Port 8001]
param([int]$Port = 8001)
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root "demo_target_api")
python -m uvicorn app:app --host 127.0.0.1 --port $Port
