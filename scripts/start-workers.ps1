# Start multiple RQ workers for parallel ingestion (Windows)
# Usage: powershell -ExecutionPolicy Bypass -File scripts/start-workers.ps1 [-Count 2]

param(
    [int]$Count = 2
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$WorkerDir = Join-Path $ProjectRoot "apps\worker"
$Python = Join-Path $WorkerDir ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Error "Worker venv not found: $Python`nRun pip install in apps/worker first."
}

if ($Count -lt 1) {
    Write-Error "Count must be >= 1"
}

Write-Host "==> Starting $Count worker(s) in separate windows..."
for ($i = 1; $i -le $Count; $i++) {
    $name = "kb-worker-$i"
    $cmd = "Set-Location '$WorkerDir'; & '$Python' -m app.main --name $name"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd
    Write-Host "  launched $name"
}

Write-Host ""
Write-Host "Check queue status: GET http://localhost:8000/health (see queue.workers_registered)"
