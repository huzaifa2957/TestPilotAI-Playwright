# One-time setup on Windows. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File e2e\scripts\setup.ps1
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$python = Join-Path $root ".venv\Scripts\python.exe"

function Step($text, [scriptblock]$run) {
    Write-Host "`n== $text" -ForegroundColor Cyan
    & $run
    if ($LASTEXITCODE -ne 0) { throw "$text failed (exit code $LASTEXITCODE)" }
}

if (-not (Test-Path $python)) { Step "Create .venv (Python 3.11)" { py -3.11 -m venv (Join-Path $root ".venv") } }
Step "Install the backend" { & $python -m pip install -q -r (Join-Path $root "backend\requirements.txt") }
Step "Install the frontend" { npm ci --prefix (Join-Path $root "frontend") }
Set-Location (Join-Path $root "e2e")
Step "Install the test framework" { npm ci }
Step "Download Chromium, Firefox and WebKit" { npx playwright install }

if (-not (Test-Path ".env")) {
    (Get-Content ".env.example") -replace "^E2E_PYTHON=.*", "E2E_PYTHON=..\.venv\Scripts\python.exe" | Set-Content ".env" -Encoding ascii
    Write-Host "`nCreated e2e\.env. Open it and replace YOUR_PASSWORD with your PostgreSQL password." -ForegroundColor Yellow
}
Write-Host "`nDone. Next: cd e2e; npm run test:visual:update; npm test; npm run report" -ForegroundColor Green
