param(
  [string]$Workdir = ".\studio_work",
  [int]$Port = 8099,
  # NOTE: PowerShell has a built-in read-only variable $Host.
  # Use a different name to avoid "Cannot overwrite variable Host".
  [string]$BindHost = "127.0.0.1",
  [ValidateSet('on','off')][string]$Auth = "off"
)

$ErrorActionPreference = "Stop"

if (!(Test-Path $Workdir)) {
  New-Item -ItemType Directory -Force -Path $Workdir | Out-Null
}

# Auth switch (one knob):
#   .\RUN_STUDIO.ps1 -Workdir .\studio_work -Port 8099 -Auth on|off
if ($Auth -eq "on") {
  $env:AURION_AUTH = "1"
  $authDir = Join-Path $Workdir "_auth"
  if (!(Test-Path $authDir)) { New-Item -ItemType Directory -Force -Path $authDir | Out-Null }
  $usersFile = Join-Path $authDir "users.json"
  if (!(Test-Path $usersFile)) {
    Set-Content -Path $usersFile -Encoding utf8 -Value '{"users":{}}'
  }
} else {
  $env:AURION_AUTH = "0"
}

Write-Host "Aurion Studio: starting HTTP API" -ForegroundColor Cyan
Write-Host "  Workdir: $Workdir" -ForegroundColor Cyan
if ($Auth -eq "on") {
  Write-Host "  Auth:   ENABLED" -ForegroundColor Cyan
} else {
  Write-Host "  Auth:   OFF (anonymous mode)" -ForegroundColor Cyan
}
Write-Host "  URL:     http://$BindHost`:$Port/ui/index.html" -ForegroundColor Cyan

python -m studio.http_api_cli $Workdir --host $BindHost --port $Port
