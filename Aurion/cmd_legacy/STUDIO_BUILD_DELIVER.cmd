@echo off
setlocal EnableExtensions EnableDelayedExpansion
set "PYTHONHASHSEED=0"

set "WORKDIR=%~1"
set "ORDER_ID=%~2"
set "RUN_DIR=%~3"

if "%WORKDIR%"=="" set "WORKDIR=%AURION_STUDIO_WORKDIR%"
if "%WORKDIR%"=="" set "WORKDIR=%TEMP%\aurion_studio_work"
if "%ORDER_ID%"=="" set "ORDER_ID=demo_001"
if "%RUN_DIR%"=="" set "RUN_DIR=%WORKDIR%\runs\studio_e2e_%ORDER_ID%"

REM Guard: refuse repo-local workdir.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%cd%'); $wd=[IO.Path]::GetFullPath('%WORKDIR%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  echo [AURION] ERROR: WORKDIR must be outside repo root.
  echo [AURION] Repo:    %cd%
  echo [AURION] Workdir: %WORKDIR%
  exit /b 2
)

echo [AURION] STUDIO_BUILD_DELIVER
echo   workdir: %WORKDIR%
echo   order_id: %ORDER_ID%
echo   run_dir: %RUN_DIR%

python -m studio.e2e_cli --workdir "%WORKDIR%" --order-id "%ORDER_ID%" --run-dir "%RUN_DIR%" --auto-payment
exit /b %ERRORLEVEL%
