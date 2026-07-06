# A1111 Promptbook Nightly Run
# Usage: .\tools\sd\nightly.ps1 [run_id]
# Example: .\tools\sd\nightly.ps1 nightly_001

param(
    [string]$RunId = "nightly_$(Get-Date -Format 'yyyyMMdd_HHmm')",
    [switch]$Fast,
    [switch]$Smoke,
    [int]$KeepRuns = 3
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..\..")

Push-Location $RepoRoot

Write-Host "[NIGHTLY] Starting nightly asset generation run" -ForegroundColor Cyan
Write-Host "[NIGHTLY] Run ID: $RunId" -ForegroundColor Cyan
Write-Host ""

# Step 1: Run promptbook
Write-Host "[STEP 1] Running promptbook generator..." -ForegroundColor Yellow
$py = "C:\Users\Rada\AppData\Local\Programs\Python\Python310\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "[ERROR] Python not found: $py" -ForegroundColor Red
    Pop-Location
    exit 1
}

if ($Smoke) {
    Write-Host "[SMOKE MODE] Running 2 prompts per pixel category + 1 prompt per non-pixel, 2 variants (quick verification)" -ForegroundColor Cyan
    $categories = "icons_pixel,units_pixel,monsters_pixel,items_pixel,tiles_pixel,buildings,portraits,dungeon_backgrounds,ui_panels"
    $limit = 2
    $variantsMax = 2
} elseif ($Fast) {
    Write-Host "[FAST MODE] Running: icons/items/units/monsters (full), buildings (2), portraits (1), variants=4" -ForegroundColor Cyan
    $categories = "icons_pixel,units_pixel,items_pixel,monsters_pixel,buildings,portraits"
    $limit = $null
    $variantsMax = 4
} else {
    Write-Host "[FULL MODE] Running all categories (variants per promptbook, steps 24-28)" -ForegroundColor Cyan
    $categories = "icons_pixel,units_pixel,monsters_pixel,items_pixel,tiles_pixel,props_pixel,skill_icons_pixel,resource_nodes_pixel,buildings,portraits,ui_panels,dungeon_backgrounds"
    $limit = $null
    $variantsMax = $null
}

$cmdArgs = @(
    "tools\sd\run_promptbook.py"
    "--run-id"
    $RunId
    "--categories"
    $categories
    "--seed-base"
    "200000"
)

if ($variantsMax) {
    $cmdArgs += "--variants-max"
    $cmdArgs += $variantsMax.ToString()
}

if ($limit) {
    $cmdArgs += "--limit"
    $cmdArgs += $limit.ToString()
}

& $py $cmdArgs

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Promptbook generation failed (exit code: $LASTEXITCODE)" -ForegroundColor Red
    Pop-Location
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "[STEP 2] Importing assets into game..." -ForegroundColor Yellow

# Step 2: Import run
& $py tools\sd\import_run.py --run-id $RunId

if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] Import completed with warnings (exit code: $LASTEXITCODE)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[STEP 3] Cleaning up old runs (keeping last $KeepRuns per category)..." -ForegroundColor Yellow

# Step 3: Cleanup old runs
powershell -ExecutionPolicy Bypass -File tools\sd\cleanup_runs.ps1 -Keep $KeepRuns

if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] Cleanup completed with warnings (exit code: $LASTEXITCODE)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[NIGHTLY] Nightly run completed: $RunId" -ForegroundColor Green

Pop-Location
