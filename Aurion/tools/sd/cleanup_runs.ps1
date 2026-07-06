# Cleanup old SD runs, keep only last N runs per category
# Usage: .\tools\sd\cleanup_runs.ps1 [-Keep 3]

param(
    [int]$Keep = 3
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..\..")
$RunsDir = Join-Path $RepoRoot "sd_runs"

if (-not (Test-Path $RunsDir)) {
    Write-Host "[CLEANUP] sd_runs directory does not exist, nothing to clean" -ForegroundColor Yellow
    exit 0
}

Write-Host "[CLEANUP] Cleaning up old runs, keeping last $Keep runs per category" -ForegroundColor Cyan

# Get all category directories
$categoryDirs = Get-ChildItem -Path $RunsDir -Directory

$totalDeleted = 0
$totalSize = 0

foreach ($categoryDir in $categoryDirs) {
    Write-Host "[CLEANUP] Processing category: $($categoryDir.Name)" -ForegroundColor Yellow
    
    # Get all run directories in this category
    $runDirs = Get-ChildItem -Path $categoryDir.FullName -Directory | Sort-Object LastWriteTime -Descending
    
    if ($runDirs.Count -le $Keep) {
        Write-Host "  [SKIP] Only $($runDirs.Count) runs found, keeping all" -ForegroundColor Gray
        continue
    }
    
    # Keep the newest N runs
    $runsToDelete = $runDirs | Select-Object -Skip $Keep
    
    foreach ($runDir in $runsToDelete) {
        $size = (Get-ChildItem -Path $runDir.FullName -Recurse -File -ErrorAction SilentlyContinue | 
                 Measure-Object -Property Length -Sum -ErrorAction SilentlyContinue).Sum
        $sizeMB = [math]::Round($size / 1MB, 2)
        
        Write-Host "  [DELETE] $($runDir.Name) ($sizeMB MB)" -ForegroundColor Red
        
        try {
            Remove-Item -Path $runDir.FullName -Recurse -Force -ErrorAction Stop
            $totalDeleted++
            $totalSize += $size
        } catch {
            Write-Host "    [ERROR] Failed to delete: $_" -ForegroundColor Red
        }
    }
}

$totalSizeMB = [math]::Round($totalSize / 1MB, 2)
Write-Host ""
Write-Host "[CLEANUP] Cleanup complete: deleted $totalDeleted runs, freed $totalSizeMB MB" -ForegroundColor Green
