param(
  [string]$Key = ""
)

# Run from repo root (Aurion_RELEASE_V98_DEBT_FREE)

if ($Key -ne "") {
  $env:OPENAI_API_KEY = $Key
}

if (-not $env:OPENAI_API_KEY) {
  Write-Host "[AURION] OPENAI_API_KEY není nastaven. Pojedu OFFLINE seed+run." -ForegroundColor Yellow
} else {
  Write-Host "[AURION] OPENAI_API_KEY nastaven. Pojedu LIVE (oracle poll -> ingest -> run)." -ForegroundColor Green
}

 # Ensure dirs
New-Item -ItemType Directory -Force -Path ".\queue\backlog" | Out-Null
New-Item -ItemType Directory -Force -Path ".\queue\done" | Out-Null
New-Item -ItemType Directory -Force -Path ".\queue\failed" | Out-Null
 # Work root MUST be outside repo root (core repo guard)
 $workRoot = Join-Path (Get-Location) "..\_aurion_work_root"
 New-Item -ItemType Directory -Force -Path $workRoot | Out-Null

# Seed if empty
$items = Get-ChildItem ".\queue\backlog" -Filter "*.json" -ErrorAction SilentlyContinue
if (-not $items -or $items.Count -eq 0) {
  Write-Host "[AURION] NO_BACKLOG -> seeding 1 sample work item..." -ForegroundColor Yellow
  python -m aurion.tools.backlog_loop_cli queue $workRoot --seed-sample 1 --status
}

if ($env:OPENAI_API_KEY) {
  python -m aurion.tools.organism_live_cli queue $workRoot --max 10 --oracle-max 2
  exit $LASTEXITCODE
}

python -m aurion.tools.backlog_loop_cli queue $workRoot --max 10
exit $LASTEXITCODE
