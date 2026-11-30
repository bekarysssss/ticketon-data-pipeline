# Safe, re-runnable technical run on Windows (Docker Desktop required).
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
# Options:  -Fresh        also delete containers + Airflow metadata volume (destroys run history!)
#           -ForceNewRun  trigger a new DAG run even if a successful run already exists
# By default NOTHING is deleted: datasets, SQLite DB, logs, Docker volume and run history are kept.
param([switch]$Fresh, [switch]$ForceNewRun)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force logs\evidence, reports, data\raw, data\processed, docs\screenshots | Out-Null
Start-Transcript -Path logs\evidence\run_all_output.txt -Append | Out-Null

$PY = "docker compose run --rm -T --no-deps --entrypoint python airflow"   # skips Airflow entrypoint DB check
$EX = "docker compose exec -T airflow"
$DAG = "ticketon_etl_pipeline"

function Step($t) { Write-Host "`n===== $t =====" -ForegroundColor Cyan }
# cmd merges stderr into stdout, so PowerShell never mistakes docker progress output for errors
function Run($cmd, $log = $null) {
    Write-Host "> $cmd"
    if ($log) { cmd /c "$cmd > `"$log`" 2>&1"; Get-Content $log | Out-Host }
    else { cmd /c "$cmd 2>&1" | Out-Host }
    return $LASTEXITCODE
}
function Out($cmd) { return ((cmd /c "$cmd 2>&1") | Out-String) }
function Must($cmd, $log = $null) {
    $code = Run $cmd $log
    if ($code -ne 0) { Write-Host "FAILED (exit $code): $cmd" -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }
}

Step "1. Docker check"
Must "docker version --format {{.Server.Version}}"

if ($Fresh) { Step "1b. -Fresh: removing containers and Airflow metadata volume"; Run "docker compose down -v" | Out-Null }

Step "2. Build image (cached layers reused)"
Must "docker compose build"

Step "3. Unit tests inside the container"
Must "$PY -m pytest -q -p no:cacheprovider" "logs\evidence\pytest_output.txt"

Step "4. Ticketon reachable from the container? JavaScript experiment"
Must "$PY -m src.js_evidence"

Step "5. Scraper smoke test (12 events, temp file - data/raw is NOT touched)"
Must "$PY scripts/smoke_scrape.py"

Step "6. Start Airflow (existing metadata volume and history are kept)"
Must "docker compose up -d"
$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
    Start-Sleep 10
    $out = Out "$EX airflow dags list"
    if ($out -match $DAG) { $ready = $true } else { Write-Host "waiting for Airflow to register the DAG ($i)..." }
}
if (-not $ready) { Write-Host "Airflow did not register the DAG" -ForegroundColor Red; Run "docker compose logs --tail 40 airflow" | Out-Null; Stop-Transcript | Out-Null; exit 1 }
Run "$EX airflow dags unpause $DAG" | Out-Null

Step "7. DAG runs"
$runs = Out "$EX airflow dags list-runs -d $DAG"
Write-Host $runs
$hasSuccess = $runs -match "success"
if ($hasSuccess -and -not $ForceNewRun) {
    Write-Host "A successful run already exists - not triggering a new full scrape (use -ForceNewRun to override)." -ForegroundColor Green
} else {
    $runId = "manual_run_" + (Get-Date -Format "yyyyMMdd_HHmmss")
    Must "$EX airflow dags trigger $DAG --run-id $runId"
    for ($i = 0; $i -lt 240; $i++) {
        Start-Sleep 15
        $line = ((Out "$EX airflow dags list-runs -d $DAG") -split "`n" | Where-Object { $_ -match $runId }) -join ""
        if ($line -match "success" -or $line -match "failed") { Write-Host $line; break }
    }
}
Run "$EX airflow dags list-runs -d $DAG" "logs\evidence\dag_runs.txt" | Out-Null

Step "8. Save task logs + states as evidence"
Copy-Item -Recurse -Force "logs\dag_id=$DAG" "logs\evidence\" -ErrorAction SilentlyContinue

Step "9. Verify SQLite table (read-only)"
Run "$EX python scripts/verify_db.py" | Out-Null

Step "10. Airflow UI screenshots"
Run "$EX python scripts/capture_airflow_screenshots.py" | Out-Null

Step "DONE - Airflow UI: http://localhost:8080  (admin / admin). Tell Claude: finished."
Stop-Transcript | Out-Null
