@echo off

REM One-command runner for Aurion Game Vertical Slice (VS1).
REM - Ensures a workdir exists (outside repo)
REM - Enables VS1 gating in workdir/world_config.json
REM - Starts the standard game stack (ticker + bot + miniapp)

setlocal EnableExtensions

set "WORKDIR=%~1"
set "EVERY=%~2"

if "%WORKDIR%"=="" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "WORKDIR=%AURION_DATA_DIR%\game_work_vs1"
)

if "%EVERY%"=="" set "EVERY=10"

pushd "%~dp0\..\.."

REM Choose python runner (same logic as scripts/game/run_game_api.cmd)
set "PY_EXE="
set "PY_ARGS="
set "PY_VENV=%~dp0.venv\Scripts\python.exe"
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
  popd
  exit /b 2
)

REM Ensure workdir + enable VS1
if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m tools.ensure_workdir --workdir "%WORKDIR%" --seed 1 --season-length 30
) else (
  "%PY_EXE%" %PY_ARGS% -m tools.ensure_workdir --workdir "%WORKDIR%" --seed 1 --season-length 30
)
if not "%errorlevel%"=="0" (
  echo [AURION] ERROR: ensure_workdir failed.
  popd
  exit /b 2
)

if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m tools.enable_vertical_slice_v1 --workdir "%WORKDIR%"
) else (
  "%PY_EXE%" %PY_ARGS% -m tools.enable_vertical_slice_v1 --workdir "%WORKDIR%"
)
if not "%errorlevel%"=="0" (
  echo [AURION] ERROR: enable_vertical_slice_v1 failed.
  popd
  exit /b 2
)

set "AURION_STACK_MODE=VS1"
call scripts\game\run_game_stack.cmd "%WORKDIR%" %EVERY%
set "AURION_STACK_MODE="

if not "%errorlevel%"=="0" (
  echo [AURION] ERROR: Game stack failed to start. Exit code: %errorlevel%
  echo [AURION] Workdir: %WORKDIR%
  echo [AURION] Hint: run `RUN.cmd game_api "%WORKDIR%"` to see API errors.
  pause
)

set "EC=%errorlevel%"
popd
exit /b %EC%
