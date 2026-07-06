@echo off
setlocal EnableExtensions EnableDelayedExpansion
set "PYTHONHASHSEED=0"

set "WORKDIR=%~1"
set "PROFILE=%~2"
set "MAXWALL=%~3"

if "%WORKDIR%"=="" set "WORKDIR=%AURION_BLACKOUT_WORKDIR%"
if "%WORKDIR%"=="" set "WORKDIR=%TEMP%\aurion_blackout_work"
if "%PROFILE%"=="" set "PROFILE=smoke"
if "%MAXWALL%"=="" set "MAXWALL=180"

REM Guard: refuse repo-local workdir.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%cd%'); $wd=[IO.Path]::GetFullPath('%WORKDIR%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  echo [AURION] ERROR: WORKDIR must be outside repo root.
  echo [AURION] Repo:    %cd%
  echo [AURION] Workdir: %WORKDIR%
  exit /b 2
)

echo [AURION] VERIFY_BLACKOUT
echo   workdir: %WORKDIR%
echo   profile: %PROFILE%
echo   maxwall: %MAXWALL%

python -m tools.blackout_test --profile %PROFILE% --workdir "%WORKDIR%" --reset --max-wall-seconds %MAXWALL%
exit /b %ERRORLEVEL%
