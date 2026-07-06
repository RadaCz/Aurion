param(
  [string]$BaseUrl = "http://127.0.0.1:8098",
  [string]$Nick = "Radek",
  [int]$ScanRadius = 3
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Assert-True([bool]$cond, [string]$msg) {
  if (-not $cond) { throw "[SMOKE_GUEST] FAIL: $msg" }
}

Write-Host "[SMOKE_GUEST] base_url=$BaseUrl nick=$Nick"

# 1) Health
$health = Invoke-RestMethod -Method GET -Uri ($BaseUrl + "/api/health")
Assert-True ($health.status -eq "ok") "health.status != ok"
Write-Host "[SMOKE_GUEST] health ok"

# 2) Beta start (immediate_apply)
$betaPayload = @{
  guest = $true
  nick = $Nick
  scan_radius = $ScanRadius
  immediate_apply = $true
}
$beta = Invoke-RestMethod -Method POST -Uri ($BaseUrl + "/api/game/beta/start") -ContentType "application/json" -Body ($betaPayload | ConvertTo-Json -Depth 8)
Assert-True ($null -ne $beta.player_id) "beta.start missing player_id"
Assert-True ($null -ne $beta.session_token) "beta.start missing session_token"
Write-Host ("[SMOKE_GUEST] beta_start ok player_id={0}" -f $beta.player_id)

# 3) Register (immediate apply path => omit client_request_id)
$regPayload = @{
  session_token = $beta.session_token
  nick = $Nick
  immediate_apply = $true
}
$reg = Invoke-RestMethod -Method POST -Uri ($BaseUrl + "/api/game/register") -ContentType "application/json" -Body ($regPayload | ConvertTo-Json -Depth 8)
Assert-True ($reg.status -eq "ok") "register.status != ok"
Assert-True ($null -ne $reg.village_id) "register missing village_id"
Write-Host ("[SMOKE_GUEST] register ok village_id={0}" -f $reg.village_id)

Write-Host "[SMOKE_GUEST] PASS"
