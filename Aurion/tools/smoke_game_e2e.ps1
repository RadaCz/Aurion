param(
  [string]$BaseUrl = "http://127.0.0.1:8098",
  [string]$PlayerId = "alice",
  [string]$Workdir = "",
  [int]$ExtraTicks = 4
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Assert-True([bool]$cond, [string]$msg) {
  if (-not $cond) {
    throw "[SMOKE_E2E] FAIL: $msg"
  }
}

Write-Host "[SMOKE_E2E] base_url=$BaseUrl player_id=$PlayerId"

# 1) health
$h = Invoke-RestMethod -Method GET -Uri "$BaseUrl/api/health"
Assert-True ($h.status -eq "ok") "api/health status != ok"

# 2) game health (tick + workdir)
$gh = Invoke-RestMethod -Method GET -Uri "$BaseUrl/api/game/health"
Assert-True ($gh.status -eq "ok") "api/game/health status != ok"

$tick = [int]$gh.tick
if ([string]::IsNullOrWhiteSpace($Workdir)) {
  $Workdir = [string]$gh.workdir
}
Assert-True (-not [string]::IsNullOrWhiteSpace($Workdir)) "workdir not provided and api/game/health.workdir is empty"

Write-Host "[SMOKE_E2E] tick=$tick workdir=$Workdir"

# Use fresh request ids each run (dedupe safe)
$rid1 = "ps_${PlayerId}_${tick}_" + ([Guid]::NewGuid().ToString("N").Substring(0,8))
$rid2 = "ps_${PlayerId}_" + ($tick + 1) + "_" + ([Guid]::NewGuid().ToString("N").Substring(0,8))

# 3) enqueue FOUND_VILLAGE at current tick
$body1 = @{
  schema            = "command_v0"
  id                = "smoke_${PlayerId}_c1"
  tick              = $tick
  player_id         = $PlayerId
  client_request_id = $rid1
  type              = "FOUND_VILLAGE"
  payload           = @{ name = "A" }
} | ConvertTo-Json -Compress

$r1 = Invoke-RestMethod -Method POST -Uri "$BaseUrl/api/game/command" -ContentType "application/json" -Body $body1
Assert-True ($r1.status -eq "ok") "FOUND_VILLAGE enqueue status != ok"

# 4) enqueue EXPEDITION at tick+1
$body2 = @{
  schema            = "command_v0"
  id                = "smoke_${PlayerId}_c2"
  tick              = ($tick + 1)
  player_id         = $PlayerId
  client_request_id = $rid2
  type              = "EXPEDITION"
  payload           = @{}
} | ConvertTo-Json -Compress

$r2 = Invoke-RestMethod -Method POST -Uri "$BaseUrl/api/game/command" -ContentType "application/json" -Body $body2
Assert-True ($r2.status -eq "ok") "EXPEDITION enqueue status != ok"

Write-Host "[SMOKE_E2E] queued commands: $($r1.command_id) $($r2.command_id)"

# 5) advance ticks locally (fast path). This is the canonical deterministic path in Aurion.
$repoRoot = Split-Path -Parent $PSScriptRoot
$tickRunner = Join-Path $repoRoot "tools\game_tick_runner.py"
Assert-True (Test-Path $tickRunner) "missing tools/game_tick_runner.py"

Write-Host "[SMOKE_E2E] advancing ticks via: python $tickRunner \"$Workdir\" --ticks $ExtraTicks"
python $tickRunner "$Workdir" --ticks $ExtraTicks | Out-Null

# 6) verify village exists
$st = Invoke-RestMethod -Method GET -Uri "$BaseUrl/api/game/status?player_id=$PlayerId"
Assert-True (-not [string]::IsNullOrWhiteSpace([string]$st.village_id)) "village_id is empty after ticks"

# 7) verify expedition resolved appears in events
$ev = Invoke-RestMethod -Method GET -Uri "$BaseUrl/api/game/events?player_id=$PlayerId"
$types = @()
foreach ($e in $ev.events) { $types += [string]$e.type }
Assert-True ($types -contains "EXPEDITION_RESOLVED") "EXPEDITION_RESOLVED not found in events (types=$($types -join ', '))"

Write-Host "[SMOKE_E2E] OK village_id=$($st.village_id)"
