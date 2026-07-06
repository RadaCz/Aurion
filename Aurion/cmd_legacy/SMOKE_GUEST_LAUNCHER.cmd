@echo off
setlocal
set "PS1=%~dp0tools\smoke_guest_launcher.ps1"
if not exist "%PS1%" (
  echo [SMOKE_GUEST] missing %PS1%
  exit /b 1
)
where powershell >nul 2>nul
if errorlevel 1 (
  echo [SMOKE_GUEST] powershell not found
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set code=%errorlevel%
if not "%code%"=="0" (
  echo [SMOKE_GUEST] FAIL (exit %code%)
  exit /b %code%
)
echo [SMOKE_GUEST] PASS
endlocal
