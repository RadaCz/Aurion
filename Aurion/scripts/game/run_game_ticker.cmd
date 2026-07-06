@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%..\.."
for %%I in ("%REPO%") do set "REPO_ABS=%%~fI"
pushd "%REPO_ABS%" >nul

REM Choose python runner.
set "PY_EXE="
set "PY_ARGS="
set "PY_VENV=%REPO_ABS%\.venv\Scripts\python.exe"
if exist "%PY_VENV%" (
  set "PY_EXE=%PY_VENV%"
) else (
  where py >nul 2>nul
  if "%errorlevel%"=="0" (
    set "PY_EXE=py"
    set "PY_ARGS=-3"
  ) else (
    where python >nul 2>nul
    if "%errorlevel%"=="0" (
      set "PY_EXE=python"
    )
  )
)

if "%PY_EXE%"=="" (
  echo [AURION] ERROR: Python not found.
  popd >nul
  exit /b 2
)

if "%~1"=="" (
  echo Usage:
  echo   %~nx0 ^<game_workdir^> [interval_sec]
  echo Example:
  echo   %~nx0 %USERPROFILE%\.aurion\aurion_data_dev\game_work 2
  echo.
  pause
  popd >nul
  exit /b 2
)

set "WORKDIR=%~1"
set "INTERVAL=%~2"
if "%INTERVAL%"=="" (
  if not "%TICK_INTERVAL_SECONDS%"=="" (
    set "INTERVAL=%TICK_INTERVAL_SECONDS%"
  ) else (
    set "INTERVAL=10"
  )
)

REM Guardrail: ticker writes proofs under WORKDIR/runs/... and repo_guard forbids repo-local workdirs.
REM If the caller accidentally passed a repo-local path (common when running from a downloaded ZIP),
REM automatically relocate to a safe user-local folder instead of crashing.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%REPO_ABS%'); $wd=[IO.Path]::GetFullPath('%WORKDIR%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "WORKDIR=%AURION_DATA_DIR%\game_work"
  echo [AURION] WARNING: repo-local WORKDIR detected; relocating ticker workdir to:
  echo [AURION]   %WORKDIR%
)

REM Bootstrap workdir from examples if empty (first run)
if not exist "%WORKDIR%" mkdir "%WORKDIR%" >nul 2>nul
if not exist "%WORKDIR%\world.json" (
  REM Single source of truth for baseline initialization:
  REM   python tools\game_tick_runner.py <workdir> --init --seed 1 --ticks 0
  echo [AURION] Bootstrapping workdir via init_workdir (seed=1)
  if "%PY_ARGS%"=="" (
    "%PY_EXE%" tools\game_tick_runner.py "%WORKDIR%" --init --seed 1 --ticks 0
  ) else (
    "%PY_EXE%" %PY_ARGS% tools\game_tick_runner.py "%WORKDIR%" --init --seed 1 --ticks 0
  )
  if not "%errorlevel%"=="0" (
    echo [AURION] ERROR: Workdir init failed.
    popd >nul
    exit /b 3
  )
)

echo Aurion Game: starting TICKER
echo   Workdir:   %WORKDIR%
echo   Interval:  %INTERVAL% sec
echo.

REM ticker_service expects positional workdir
if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m clients.ticker.ticker_service "%WORKDIR%" --interval-seconds %INTERVAL%
) else (
  "%PY_EXE%" %PY_ARGS% -m clients.ticker.ticker_service "%WORKDIR%" --interval-seconds %INTERVAL%
)
set "EC=%errorlevel%"

echo.
if not "%EC%"=="0" (
  echo Ticker exited with code %EC%.
  pause
  popd >nul
  exit /b %EC%
)

popd >nul
exit /b 0
