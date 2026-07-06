@echo off
setlocal
REM WORLD v1 vertical slice (two-player PvP + market + alliance + season)
REM Deterministic: fixed seed unless overridden.

set "WD=%~1"
if "%WD%"=="" set "WD=%AURION_WORLD_V1_WORKDIR%"
if "%WD%"=="" set "WD=%TEMP%\aurion_world_v1_work"

REM Guard: refuse repo-local workdir.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%cd%'); $wd=[IO.Path]::GetFullPath('%WD%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  echo [AURION] ERROR: WORKDIR must be outside repo root.
  echo [AURION] Repo:    %cd%
  echo [AURION] Workdir: %WD%
  exit /b 2
)

python -m tools.aurion_cli world_v1 --workdir "%WD%" --seed 1
set "RC=%errorlevel%"
echo.
if not "%RC%"=="0" (
  echo [AURION] WORLD v1 FAILED (exit_code=%RC%).
  echo [AURION] See workdir: %WD%
  pause
  exit /b %RC%
)
echo WORLD v1 done. Report: %WD%\reports\world_v1_report.json
pause